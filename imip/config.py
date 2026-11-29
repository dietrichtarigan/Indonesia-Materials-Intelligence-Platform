"""Settings read from the environment (and an optional .env file in the repo root)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path(os.environ.get("IMIP_DATA_DIR", ROOT / "data"))
    db_path: Path = Path(os.environ.get("IMIP_DB", ROOT / "data" / "imip.sqlite"))
    seed_dir: Path = ROOT / "imip" / "seed"
    static_dir: Path = ROOT / "imip" / "static"
    # Optional keys. Everything in the MVP works without them.
    openalex_api_key: str = os.environ.get("OPENALEX_API_KEY", "")
    mp_api_key: str = os.environ.get("MP_API_KEY", "")
    # Polite pacing between calls to the same host (seconds).
    min_interval_s: float = float(os.environ.get("IMIP_MIN_INTERVAL_S", "0.25"))
    user_agent: str = "IMIP/0.1 (research prototype; +https://github.com/dietrichtarigan/Indonesia-Materials-Intelligence-Platform)"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"


settings = Settings()
