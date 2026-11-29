"""Command line: ``imip init | harvest materials|literature|all | status | serve``."""
from __future__ import annotations

import argparse
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from imip.config import settings
from imip.core import db


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="imip", description="Indonesia Materials Intelligence Platform")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="create the database and load the curated seed (safe to re-run)")
    h = sub.add_parser("harvest", help="pull data from external sources")
    h.add_argument("what", choices=["materials", "literature", "all"])
    h.add_argument("--refresh", action="store_true", help="re-fetch what is already stored")
    h.add_argument("--with-indonesia", action="store_true", help="also count Indonesian-affiliated works per link")
    sub.add_parser("status", help="counts and the last pipeline runs")
    s = sub.add_parser("serve", help="run the dashboard")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8002)
    a = ap.parse_args(argv)

    if a.cmd == "init":
        from imip.pipelines import seed
        with db.session() as con:
            n = seed.run(con)
        print(f"database {settings.db_path}")
        for k, v in n.items():
            print(f"  {k:<11} {v}")
        return 0

    if a.cmd == "harvest":
        from imip.pipelines import harvest
        with db.session() as con:
            db.init(con)
            if a.what in ("materials", "all"):
                print("materials (OPTIMADE: JARVIS, Materials Project, OQMD)")
                print(f"  {harvest.materials(con, refresh=a.refresh)} records")
            if a.what in ("literature", "all"):
                print("literature (OpenAlex)")
                print(f"  {harvest.literature(con, refresh=a.refresh, with_indonesia=a.with_indonesia)} searches")
        return 0

    if a.cmd == "status":
        with db.session() as con:
            db.init(con)
            for t in ("deposit", "resource_estimate", "element", "precursor", "material", "material_record",
                      "application", "edge", "publication", "evidence", "literature_signal"):
                print(f"  {t:<18} {con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>6}")
            for r in db.rows(con.execute("SELECT * FROM ingest_log ORDER BY id DESC LIMIT 6")):
                print(f"  {r['started_at']}  {r['pipeline']:<11} {r['status']:<8} n={r['n_records']}  {r['message'] or ''}"[:160])
        return 0

    if a.cmd == "serve":
        import uvicorn
        print(f"IMIP on http://{a.host}:{a.port}")
        uvicorn.run("imip.api:app", host=a.host, port=a.port, log_level="warning")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
