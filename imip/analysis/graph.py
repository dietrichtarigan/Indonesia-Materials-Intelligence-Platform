"""Value-chain graph: Deposit → Mineral → Element → Precursor → Material → Application."""
from __future__ import annotations

import sqlite3

from imip.core import db

LAYERS = ["deposit", "mineral", "element", "precursor", "material", "application"]


def value_chain(con: sqlite3.Connection, slice_: str | None = None) -> dict:
    q = "SELECT * FROM edge WHERE status != 'rejected'"
    args: tuple = ()
    if slice_:
        q += " AND slice = ?"
        args = (slice_,)
    edges = db.rows(con.execute(q, args))
    ids = {e["src"] for e in edges} | {e["dst"] for e in edges}

    labels: dict[str, dict] = {}
    for d in db.rows(con.execute("SELECT id, name, province, slice FROM deposit")):
        labels[d["id"]] = {"label": d["name"].split(" (")[0], "sub": d["province"]}
    from imip.pipelines.seed import minerals
    for mid, m in minerals().items():
        labels[mid] = {"label": m["name"].split(" (")[0], "sub": m["formula"]}
    for e in db.rows(con.execute("SELECT symbol, name, supply_status FROM element")):
        labels[f"el:{e['symbol']}"] = {"label": e["symbol"], "sub": e["name"], "status": e["supply_status"]}
    for p in db.rows(con.execute("SELECT id, formula, name, domestic_status FROM precursor")):
        labels[p["id"]] = {"label": p["formula"], "sub": p["name"], "status": p["domestic_status"]}
    for m in db.rows(con.execute("SELECT id, formula, family FROM material")):
        labels[m["id"]] = {"label": m["formula"], "sub": m["family"]}
    for a in db.rows(con.execute("SELECT id, name, domain FROM application")):
        labels[a["id"]] = {"label": a["name"], "sub": a["domain"]}

    def ntype(i: str) -> str:
        from imip.pipelines.seed import node_type
        return node_type(i)

    nodes = [{"id": i, "type": ntype(i), "layer": LAYERS.index(ntype(i)), **labels.get(i, {"label": i, "sub": ""})}
             for i in ids]
    nodes.sort(key=lambda n: (n["layer"], n["label"]))
    return {"layers": LAYERS, "nodes": nodes,
            "edges": [{k: e[k] for k in ("id", "src", "dst", "rel", "status", "evidence_type", "works", "note", "slice")}
                      for e in edges]}
