"""Polite HTTP client with retries, per-host pacing and a write-once raw data lake.

Every successful JSON response is stored under ``data/raw/<source>/<YYYY-MM-DD>/<sha256>.json`` together with the
request URL and retrieval time. Files are never overwritten: if a provider changes a number, both versions remain.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from imip.config import settings

_last: dict[str, float] = {}


class HttpError(RuntimeError):
    pass


class BudgetExceeded(HttpError):
    """The provider's daily quota is used up: stop the pipeline instead of retrying."""


def get_json(url: str, *, params: dict | None = None, source: str, headers: dict | None = None,
             retries: int = 4, timeout: float = 40.0) -> dict:
    host = urlparse(url).netloc
    h = {"User-Agent": settings.user_agent, "Accept": "application/json", **(headers or {})}
    err: Exception | None = None
    for attempt in range(retries):
        wait = settings.min_interval_s - (time.monotonic() - _last.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers=h) as c:
                r = c.get(url, params=params)
            _last[host] = time.monotonic()
            if r.status_code == 429:
                ra = r.headers.get("Retry-After", "")
                if (ra.isdigit() and int(ra) > 60) or "budget" in r.text.lower() or "limit" in r.text.lower():
                    raise BudgetExceeded(f"{host}: daily limit reached (Retry-After {ra or '?'} s). "
                                         "Add an API key in .env or resume tomorrow.")
            if r.status_code in (429, 500, 502, 503, 504):
                raise HttpError(f"HTTP {r.status_code} from {host}")
            if r.status_code >= 400:
                raise HttpError(f"HTTP {r.status_code} from {host}: {r.text[:200]}")
            data = r.json()
            _archive(source, str(r.url), data)
            return data
        except BudgetExceeded:
            raise
        except (httpx.HTTPError, HttpError, ValueError) as e:
            err = e
            if isinstance(e, HttpError) and "HTTP 4" in str(e) and "429" not in str(e):
                break
            time.sleep(min(2 ** attempt, 20))
    raise HttpError(f"{url}: {err}")


def _archive(source: str, url: str, data: dict) -> None:
    body = json.dumps(data, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256((url + body).encode()).hexdigest()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    d = settings.raw_dir / source / day
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{digest[:24]}.json"
    if not f.exists():
        f.write_text(json.dumps({"url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
                                 "sha256": digest, "data": data}, ensure_ascii=False), encoding="utf-8")
