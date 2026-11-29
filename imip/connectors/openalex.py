"""OpenAlex: the literature-intelligence hub (metadata only, CC0).

OpenAlex indexes metadata; it is not a licence to download full texts. Only open-access locations it reports are
ever followed, and the MVP does not fetch PDFs at all.
"""
from __future__ import annotations

from imip.config import settings
from imip.core.http import get_json

BASE = "https://api.openalex.org/works"
FIELDS = "id,doi,title,publication_year,cited_by_count,primary_location,open_access,authorships"


def _params(filter_: str, **kw) -> dict:
    p = {"filter": filter_, **kw}
    if settings.openalex_api_key:
        p["api_key"] = settings.openalex_api_key
    return p


def text_filter(query: str, *, since: int | None = None, country: str | None = None) -> str:
    f = f"title_and_abstract.search:{query}"
    if since:
        f += f",from_publication_date:{since}-01-01"
    if country:
        f += f",authorships.countries:{country}"
    return f


def count(query: str, **kw) -> int:
    j = get_json(BASE, params=_params(text_filter(query, **kw), per_page=1, select="id"), source="openalex")
    return int(j["meta"]["count"])


def per_year(query: str, **kw) -> dict[int, int]:
    j = get_json(BASE, params=_params(text_filter(query, **kw), group_by="publication_year"), source="openalex")
    return {int(g["key"]): g["count"] for g in j.get("group_by", []) if str(g["key"]).isdigit()}


def top_countries(query: str, k: int = 8, **kw) -> list[dict]:
    j = get_json(BASE, params=_params(text_filter(query, **kw), group_by="authorships.countries"), source="openalex")
    return [{"code": g["key"].rsplit("/", 1)[-1], "name": g.get("key_display_name"), "count": g["count"]}
            for g in j.get("group_by", [])[:k]]


def search(query: str, n: int = 5, **kw) -> tuple[int, list[dict]]:
    """Total number of matching works and the ``n`` most cited, in one call."""
    j = get_json(BASE, params=_params(text_filter(query, **kw), per_page=n, sort="cited_by_count:desc",
                                      select=FIELDS), source="openalex")
    return int(j["meta"]["count"]), [_work(w) for w in j.get("results", [])]


def _work(w: dict) -> dict:
    loc = w.get("primary_location") or {}
    src = (loc.get("source") or {}).get("display_name")
    oa = w.get("open_access") or {}
    countries, insts = set(), []
    for a in w.get("authorships") or []:
        countries.update(a.get("countries") or [])
        for i in a.get("institutions") or []:
            if i.get("display_name") and i["display_name"] not in insts:
                insts.append(i["display_name"])
    return {
        "openalex_id": w["id"].rsplit("/", 1)[-1], "doi": (w.get("doi") or "").replace("https://doi.org/", "") or None,
        "title": w.get("title") or "", "year": w.get("publication_year"), "cited_by": w.get("cited_by_count") or 0,
        "venue": src, "is_oa": 1 if oa.get("is_oa") else 0, "oa_url": oa.get("oa_url"),
        "countries": sorted(countries), "institutions": insts[:12],
    }
