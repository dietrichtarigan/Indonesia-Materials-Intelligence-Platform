"""FastAPI backend: read-only views over the knowledge base plus the evidence-review write path."""
from __future__ import annotations

from collections import Counter
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from imip import __version__
from imip.analysis.feasibility import material_feasibility
from imip.analysis.graph import value_chain
from imip.config import settings
from imip.core import db
from imip.core.models import now_iso

app = FastAPI(title="IMIP", version=__version__, docs_url="/api/docs", redoc_url=None)


def con():
    c = db.connect()
    db.init(c)
    return c


@app.middleware("http")
async def headers(request, call_next):
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/") or request.url.path in ("/", "/app.js", "/app.css", "/charts.js"):
        r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/", response_class=HTMLResponse)
def index():
    return FileResponse(settings.static_dir / "index.html")


# ------------------------------------------------------------------ overview

@app.get("/api/overview")
def overview():
    c = con()
    try:
        one = lambda q, *a: c.execute(q, a).fetchone()[0]
        kpis = {
            "deposits": one("SELECT COUNT(*) FROM deposit"),
            "elements_domestic": one("SELECT COUNT(*) FROM element WHERE supply_status='domestic_geological_record'"),
            "materials": one("SELECT COUNT(*) FROM material"),
            "dft_records": one("SELECT COUNT(*) FROM material_record"),
            "links": one("SELECT COUNT(*) FROM edge"),
            "publications": one("SELECT COUNT(*) FROM publication"),
            "evidence_pending": one("SELECT COUNT(*) FROM evidence WHERE verification='pending'"),
            "evidence_verified": one("SELECT COUNT(*) FROM evidence WHERE verification='human_verified'"),
            "resources_imported": one("SELECT COUNT(*) FROM resource_estimate WHERE status != 'pending_import'"),
            "resources_pending": one("SELECT COUNT(*) FROM resource_estimate WHERE status = 'pending_import'"),
        }
        edges = db.rows(c.execute("SELECT status, evidence_type, slice FROM edge"))
        slices = {}
        for s in ("sn", "nico", "frontier"):
            es = [e for e in edges if e["slice"] == s]
            slices[s] = dict(Counter(e["status"] for e in es))
        stages = db.rows(c.execute("SELECT * FROM chain_stage ORDER BY slice, element, id"))
        logs = db.rows(c.execute("SELECT * FROM ingest_log ORDER BY id DESC LIMIT 8"))
        sources = db.rows(c.execute("SELECT * FROM source ORDER BY kind, id"))
        evid = dict(Counter(r["evidence_type"] for r in db.rows(c.execute("SELECT evidence_type FROM edge"))))
        recs = dict(Counter(r["source"] for r in db.rows(c.execute("SELECT source FROM material_record"))))
        return {"kpis": kpis, "slices": slices, "stages": stages, "ingest": logs, "sources": sources,
                "edge_evidence": evid, "records_by_source": recs, "version": __version__}
    finally:
        c.close()


# ------------------------------------------------------------------ geology

@app.get("/api/deposits")
def deposits():
    c = con()
    try:
        deps = db.rows(c.execute("SELECT * FROM deposit ORDER BY slice, name"))
        res = db.rows(c.execute("SELECT * FROM resource_estimate ORDER BY deposit_id, commodity, category"))
        for d in deps:
            d["resources"] = [r for r in res if r["deposit_id"] == d["id"]]
        els = db.rows(c.execute("SELECT * FROM element ORDER BY z"))
        return {"deposits": deps, "elements": els}
    finally:
        c.close()


# ------------------------------------------------------------------ graph

@app.get("/api/graph")
def graph(slice: Optional[str] = None):
    c = con()
    try:
        return value_chain(c, slice or None)
    finally:
        c.close()


# ------------------------------------------------------------------ materials

@app.get("/api/materials")
def materials():
    c = con()
    try:
        ms = db.rows(c.execute(
            """SELECT m.*, COUNT(r.id) AS records, COUNT(DISTINCT r.space_group) AS polymorphs,
               MIN(r.e_above_hull_ev_atom) AS best_hull,
               (SELECT SUM(works) FROM edge e WHERE e.src=m.id AND e.rel='used_in') AS works
               FROM material m LEFT JOIN material_record r ON r.material_id=m.id GROUP BY m.id ORDER BY m.id"""))
        return ms
    finally:
        c.close()


@app.get("/api/materials/{mid}")
def material(mid: str):
    c = con()
    try:
        m = db.row(c.execute("SELECT * FROM material WHERE id=?", (mid,)).fetchone())
        if not m:
            raise HTTPException(404, "unknown material")
        recs = db.rows(c.execute(
            """SELECT id, source, external_id, formula, space_group, space_group_number, crystal_system, nsites,
               band_gap_ev, band_gap_method, formation_energy_ev_atom, e_above_hull_ev_atom, magmom_muB,
               dimensionality, functional, evidence_type, source_url, retrieved_at
               FROM material_record WHERE material_id=?
               ORDER BY e_above_hull_ev_atom IS NULL, e_above_hull_ev_atom, source""", (mid,)))
        return {"material": m, "records": recs}
    finally:
        c.close()


@app.get("/api/feasibility/{mid}")
def feasibility(mid: str):
    c = con()
    try:
        f = material_feasibility(c, mid)
        if not f:
            raise HTTPException(404, "unknown material")
        return f
    finally:
        c.close()


# ------------------------------------------------------------------ literature

@app.get("/api/trends")
def trends():
    c = con()
    try:
        topics = db.rows(c.execute("SELECT * FROM literature_signal WHERE kind='topic' ORDER BY count DESC"))
        links = db.rows(c.execute(
            """SELECT e.id, e.src, m.formula, e.dst, a.name AS application, a.domain, e.works, e.works_id, e.status, e.slice
               FROM edge e JOIN material m ON m.id=e.src JOIN application a ON a.id=e.dst
               WHERE e.rel='used_in' ORDER BY e.works DESC"""))
        pubs = db.rows(c.execute("SELECT * FROM publication ORDER BY cited_by DESC LIMIT 60"))
        return {"topics": topics, "links": links, "publications": pubs}
    finally:
        c.close()


class Review(BaseModel):
    verification: Literal["human_verified", "rejected", "pending"]
    evidence_type: Optional[Literal["experimental", "device_demo", "computational", "literature_signal", "industrial"]] = None
    note: str = ""


@app.get("/api/evidence")
def evidence(status: str = "pending", limit: int = 100):
    c = con()
    try:
        return db.rows(c.execute(
            """SELECT v.*, p.title, p.year, p.cited_by, p.venue, p.is_oa, p.oa_url, p.countries,
               a.name AS application, m.formula
               FROM evidence v LEFT JOIN publication p ON p.openalex_id=v.source_id
               LEFT JOIN edge e ON e.id=v.edge_id LEFT JOIN application a ON a.id=e.dst
               LEFT JOIN material m ON m.id=e.src
               WHERE v.verification=? ORDER BY p.cited_by DESC LIMIT ?""", (status, limit)))
    finally:
        c.close()


@app.post("/api/evidence/{eid}")
def review(eid: int, r: Review):
    c = con()
    try:
        v = db.row(c.execute("SELECT * FROM evidence WHERE id=?", (eid,)).fetchone())
        if not v:
            raise HTTPException(404, "unknown evidence")
        et = r.evidence_type or v["evidence_type"]
        c.execute("UPDATE evidence SET verification=?, evidence_type=?, reviewed_at=?, review_note=? WHERE id=?",
                  (r.verification, et, now_iso(), r.note, eid))
        if v["edge_id"]:
            n_ok = c.execute("SELECT COUNT(*) FROM evidence WHERE edge_id=? AND verification='human_verified'",
                             (v["edge_id"],)).fetchone()[0]
            e = db.row(c.execute("SELECT works FROM edge WHERE id=?", (v["edge_id"],)).fetchone())
            if n_ok:
                best = c.execute("""SELECT evidence_type FROM evidence WHERE edge_id=? AND verification='human_verified'
                                    ORDER BY CASE evidence_type WHEN 'industrial' THEN 0 WHEN 'device_demo' THEN 1
                                    WHEN 'experimental' THEN 2 WHEN 'computational' THEN 3 ELSE 4 END LIMIT 1""",
                                 (v["edge_id"],)).fetchone()[0]
                c.execute("UPDATE edge SET status='verified', evidence_type=? WHERE id=?", (best, v["edge_id"]))
            else:
                st = "literature_signal" if (e and e["works"]) else "candidate"
                c.execute("UPDATE edge SET status=?, evidence_type=? WHERE id=?",
                          (st, "literature_signal" if st == "literature_signal" else "hypothesis", v["edge_id"]))
        c.commit()
        return {"ok": True}
    finally:
        c.close()


app.mount("/", StaticFiles(directory=settings.static_dir), name="static")
