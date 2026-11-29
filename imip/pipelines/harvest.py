"""Harvest pipelines B (materials) and C/D (literature signals + candidate evidence).

Both are resumable: work already stored is skipped unless ``refresh=True``, and a provider's daily quota stops
the run cleanly (``BudgetExceeded``) with what was collected so far committed.
"""
from __future__ import annotations

import sqlite3
from typing import Callable

from imip import PARSER_VERSION
from imip.connectors import materials_project, openalex, optimade
from imip.core import db
from imip.core.http import BudgetExceeded, HttpError
from imip.core.models import now_iso
from imip.pipelines.seed import material_queries, research_topics

Log = Callable[[str], None]


def _start(con, pipeline: str) -> int:
    cur = con.execute("INSERT INTO ingest_log (pipeline, started_at, status, parser_version) VALUES (?,?,?,?)",
                      (pipeline, now_iso(), "running", PARSER_VERSION))
    con.commit()
    return cur.lastrowid


def _finish(con, log_id: int, n: int, status: str, msg: str = "") -> None:
    con.execute("UPDATE ingest_log SET finished_at=?, n_records=?, status=?, message=? WHERE id=?",
                (now_iso(), n, status, msg, log_id))
    con.commit()


# ------------------------------------------------------------------ B. materials (OPTIMADE + MP)

def materials(con: sqlite3.Connection, log: Log = print, refresh: bool = False,
              providers: tuple[str, ...] = ("jarvis", "materials_project", "oqmd")) -> int:
    log_id = _start(con, "materials")
    n, errors = 0, []
    for m in db.rows(con.execute("SELECT id, formula FROM material ORDER BY id")):
        for prov in providers:
            have = con.execute("SELECT COUNT(*) FROM material_record WHERE material_id=? AND source=?",
                               (m["id"], prov)).fetchone()[0]
            if have and not refresh:
                continue
            try:
                recs = list(optimade.search_formula(prov, m["formula"]))
            except HttpError as e:
                errors.append(f"{prov}/{m['formula']}: {e}")
                log(f"  ! {prov} {m['formula']}: {e}")
                continue
            for r in recs:
                _store_record(con, m["id"], r)
            con.commit()
            n += len(recs)
            log(f"  {m['formula']:<9} {prov:<18} {len(recs):>4} records")
        if materials_project.available():
            try:
                recs = list(materials_project.search_formula(m["formula"]))
                for r in recs:  # native API rows replace the OPTIMADE rows of the same mp-id (adds band gap)
                    _store_record(con, m["id"], r)
                con.commit()
                n += len(recs)
                log(f"  {m['formula']:<9} {'mp native api':<18} {len(recs):>4} records")
            except HttpError as e:
                errors.append(f"mp-api/{m['formula']}: {e}")
    _finish(con, log_id, n, "ok" if not errors else "partial", "; ".join(errors)[:2000])
    return n


def _store_record(con, material_id: str, r) -> None:
    d = r.model_dump(mode="json")
    d["material_id"] = material_id
    d["evidence_type"] = r.evidence_type.value
    d.pop("reduced_formula", None)
    db.upsert(con, "material_record", d, conflict="source,external_id")


# ------------------------------------------------------------------ C/D. literature (OpenAlex)

TRL_STAGES = {
    "computational": '("first-principles" OR "density functional" OR DFT OR "ab initio")',
    "experimental": '(synthesized OR synthesis OR "thin film" OR deposited OR "single crystal" OR grown)',
    "device": '(device OR prototype)',
}


def literature(con: sqlite3.Connection, log: Log = print, refresh: bool = False, top_n: int = 3,
               with_indonesia: bool = False) -> int:
    """Material->application link counts (+ top cited works as pending evidence), TRL ladder counts and
    research-topic trends. About 60 OpenAlex searches for the seed; set OPENALEX_API_KEY for more headroom."""
    log_id = _start(con, "literature")
    calls = 0
    mq = material_queries()
    apps = {a["id"]: a for a in db.rows(con.execute("SELECT * FROM application"))}
    mats = {m["id"]: m for m in db.rows(con.execute("SELECT * FROM material"))}
    try:
        # 1. material -> application links
        for e in db.rows(con.execute("SELECT * FROM edge WHERE rel='used_in' ORDER BY slice, src, dst")):
            if e["works"] is not None and not refresh:
                continue
            q = f"{mq[e['src']]} AND {apps[e['dst']]['query']}"
            total, works = openalex.search(q, n=top_n)
            calls += 1
            n_id = None
            if with_indonesia:
                n_id = openalex.count(q, country="ID")
                calls += 1
            status = e["status"] if e["status"] in ("verified", "rejected") else ("literature_signal" if total else "candidate")
            con.execute("UPDATE edge SET works=?, works_id=?, status=?, evidence_type=CASE WHEN status='verified' "
                        "THEN evidence_type ELSE ? END WHERE id=?",
                        (total, n_id, status, "literature_signal" if total else "hypothesis", e["id"]))
            mat, app = mats[e["src"]], apps[e["dst"]]
            for w in works:
                _store_work(con, w)
                con.execute(
                    """INSERT OR IGNORE INTO evidence (subject_type, subject_id, edge_id, claim, evidence_type, source_db,
                       source_id, doi, source_text, extraction_method, created_at)
                       VALUES ('edge', ?, ?, ?, 'literature_signal', 'openalex', ?, ?, ?, 'openalex_title_abstract_search', ?)""",
                    (e["src"], e["id"], f"{mat['formula']} is studied for {app['name'].lower()}", w["openalex_id"],
                     w["doi"], w["title"], now_iso()))
            con.commit()
            log(f"  {mat['formula']:<9} → {app['name']:<34} {total:>7,} works")

        # 2. evidence ladder per material (feeds the TRL suggestion)
        for mid, m in mats.items():
            for stage, sq in TRL_STAGES.items():
                key = f"trl:{mid}:{stage}"
                if not refresh and con.execute("SELECT 1 FROM literature_signal WHERE key=?", (key,)).fetchone():
                    continue
                q = f"{mq[mid]} AND {sq}"
                c = openalex.count(q)
                calls += 1
                db.upsert(con, "literature_signal", {"key": key, "kind": "trl", "label": f"{m['formula']} · {stage}",
                                                    "query": q, "count": c, "retrieved_at": now_iso()}, conflict="key")
                con.commit()
            log(f"  {m['formula']:<9} evidence ladder done")

        # 3. research-topic trends (world and Indonesia)
        for t in research_topics():
            key = f"topic:{t['key']}"
            if not refresh and con.execute("SELECT 1 FROM literature_signal WHERE key=?", (key,)).fetchone():
                continue
            py = openalex.per_year(t["query"])
            py_id = openalex.per_year(t["query"], country="ID")
            calls += 2
            db.upsert(con, "literature_signal", {
                "key": key, "kind": "topic", "label": t["label"], "query": t["query"], "count": sum(py.values()),
                "count_id": sum(py_id.values()), "per_year": {str(k): v for k, v in sorted(py.items())},
                "per_year_id": {str(k): v for k, v in sorted(py_id.items())},
                "top_countries": {"domain": t["domain"]}, "retrieved_at": now_iso()}, conflict="key")
            con.commit()
            log(f"  topic {t['label']:<28} {sum(py.values()):>8,} works · Indonesia {sum(py_id.values()):,}")
    except BudgetExceeded as e:
        _finish(con, log_id, calls, "paused", str(e))
        log(f"  paused: {e}")
        return calls
    except HttpError as e:
        _finish(con, log_id, calls, "error", str(e))
        raise
    _finish(con, log_id, calls, "ok")
    return calls


def _store_work(con, w: dict) -> None:
    db.upsert(con, "publication", {**w, "retrieved_at": now_iso()}, conflict="openalex_id")
