"""Load the curated YAML (sources, geology, pathways) into the database. Safe to re-run: human reviews,
literature counts and harvested records are kept."""
from __future__ import annotations

import sqlite3

import yaml

from imip.config import settings
from imip.core import db
from imip.core.models import Application, Deposit, ElementSupply, Material, Precursor, ResourceEstimate
from imip.normalization.formula import elements, reduced_optimade


def node_type(node_id: str) -> str:
    for prefix, t in (("DEP-", "deposit"), ("MIN-", "mineral"), ("el:", "element"), ("PRE-", "precursor"),
                      ("IMKG-MAT-", "material"), ("APP-", "application")):
        if node_id.startswith(prefix):
            return t
    raise ValueError(f"unknown node id {node_id!r}")


def _load(name: str):
    return yaml.safe_load((settings.seed_dir / name).read_text(encoding="utf-8"))


def _edge(con: sqlite3.Connection, src: str, rel: str, dst: str, slice_: str, note: str = "",
          status: str = "candidate", evidence_type: str = "hypothesis") -> None:
    con.execute(
        """INSERT INTO edge (src, src_type, rel, dst, dst_type, slice, status, evidence_type, note)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(src, rel, dst) DO UPDATE SET slice=excluded.slice, note=excluded.note""",
        (src, node_type(src), rel, dst, node_type(dst), slice_, status, evidence_type, note))


def run(con: sqlite3.Connection) -> dict:
    db.init(con)
    n = {}
    for s in _load("sources.yaml"):
        db.upsert(con, "source", s, conflict="id")
    n["sources"] = len(_load("sources.yaml"))

    geo = _load("geology.yaml")
    for d in geo["deposits"]:
        dep = Deposit(**d)
        db.upsert(con, "deposit", dep.model_dump(), conflict="id")
    con.execute("DELETE FROM resource_estimate WHERE status = 'pending_import'")
    for r in geo["resources"]:
        est = ResourceEstimate(**r)
        db.upsert(con, "resource_estimate", est.model_dump(mode="json"))
    for e in geo["elements"]:
        db.upsert(con, "element", ElementSupply(**e).model_dump(), conflict="symbol")
    for c in geo["chain_stages"]:
        db.upsert(con, "chain_stage", c, conflict="slice,element,stage")
    minerals = {m["id"]: m for m in geo["minerals"]}
    for d in geo["deposits"]:
        for m in d.get("minerals", []):
            _edge(con, d["id"], "hosts", m, d["slice"], status="curated", evidence_type="geological_record")
            for el in minerals[m]["elements"]:
                _edge(con, m, "contains", f"el:{el}", d["slice"], minerals[m].get("note", ""),
                      status="curated", evidence_type="geological_record")
    n.update(deposits=len(geo["deposits"]), resources=len(geo["resources"]), elements=len(geo["elements"]))

    pw = _load("pathways.yaml")
    for p in pw["precursors"]:
        db.upsert(con, "precursor", Precursor(**p).model_dump(), conflict="id")
    for m in pw["materials"]:
        m.pop("query")
        mat = Material(**m).model_dump()
        mat.update(reduced_formula=reduced_optimade(mat["formula"]), elements=elements(mat["formula"]))
        db.upsert(con, "material", mat, conflict="id")
        con.execute("UPDATE material SET notes = ? WHERE id = ?", (mat["notes"], mat["id"]))
    for a in pw["applications"]:
        db.upsert(con, "application", Application(**a).model_dump(), conflict="id")
    for e in pw["edges"]:
        _edge(con, e["src"], e["rel"], e["dst"], e["slice"], e.get("note", ""))
    n.update(precursors=len(pw["precursors"]), materials=len(pw["materials"]), edges=len(pw["edges"]))
    return n



def material_queries() -> dict[str, str]:
    return {m["id"]: m["query"] for m in _load("pathways.yaml")["materials"]}


def minerals() -> dict[str, dict]:
    return {m["id"]: m for m in _load("geology.yaml")["minerals"]}


def research_topics() -> list[dict]:
    return _load("pathways.yaml")["research_topics"]
