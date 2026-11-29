"""Domestic Material Feasibility, Technology Gap list and a TRL *suggestion*.

Three things are kept apart on purpose:

* **Domestic chain status** (ore → concentrate → refined precursor → crystal → properties → device): what is known
  about Indonesian capability, from curated records. Unknown is shown as unknown.
* **Global knowledge**: DFT records and paper counts. Plenty of papers on SnO2 sensors does not mean Indonesia
  makes SnO2 sensors.
* **TRL band**: suggested from the global evidence ladder, capped at TRL 4 because paper counts cannot show
  validation in an operational environment. It is a prompt for a human assessment, not an assessment.
"""
from __future__ import annotations

import sqlite3

from imip.core import db
from imip.core.models import CHAIN_STAGES
from imip.normalization.formula import mass_fractions

STAGE_LABEL = {"ore": "Ore", "concentrate": "Concentrate / intermediate", "refined_precursor": "Refined precursor",
               "crystal": "Crystal / film", "functional_properties": "Functional properties", "device": "Device"}


def suggest_trl(counts: dict[str, int]) -> dict:
    comp, exp, dev = (counts.get(k) or 0 for k in ("computational", "experimental", "device"))
    reasons = [f"{comp:,} works with computational terms", f"{exp:,} with synthesis / growth terms",
               f"{dev:,} with device / prototype terms"]
    if dev >= 50 and exp >= 200:
        band, lo, hi, txt = "TRL 3–4", 3, 4, "Laboratory devices are widely reported (component validation in the lab)."
    elif dev >= 5:
        band, lo, hi, txt = "TRL 3", 3, 3, "Some device demonstrations reported; experimental proof of concept."
    elif exp >= 10:
        band, lo, hi, txt = "TRL 2–3", 2, 3, "Synthesised and characterised; few or no devices."
    elif comp > 0:
        band, lo, hi, txt = "TRL 1–2", 1, 2, "Mostly computational or conceptual."
    else:
        band, lo, hi, txt = "not enough data", None, None, "No literature counts harvested yet."
    total = comp + exp + dev
    return {"band": band, "lo": lo, "hi": hi, "summary": txt, "reasons": reasons,
            "computational_share": round(comp / total, 3) if total else None,
            "cap_note": "Capped at TRL 4: operational validation and qualification cannot be inferred from paper counts.",
            "status": "suggested — needs human assessment"}


def material_feasibility(con: sqlite3.Connection, material_id: str) -> dict | None:
    m = db.row(con.execute("SELECT * FROM material WHERE id=?", (material_id,)).fetchone())
    if not m:
        return None
    els = {e["symbol"]: e for e in db.rows(con.execute("SELECT * FROM element"))}
    fr = mass_fractions(m["formula"])
    elem_rows, dom, reagent = [], 0.0, 0.0
    for sym, f in sorted(fr.items(), key=lambda kv: -kv[1]):
        e = els.get(sym, {"supply_status": "not_in_registry", "supply_note": "", "name": sym})
        if e["supply_status"] == "domestic_geological_record":
            dom += f
        elif e["supply_status"] == "reagent_not_constrained":
            reagent += f
        stages = db.rows(con.execute("SELECT stage, status, note, source FROM chain_stage WHERE element=?", (sym,)))
        by = {s["stage"]: s for s in stages}
        elem_rows.append({"symbol": sym, "name": e.get("name"), "mass_fraction": round(f, 4),
                          "supply_status": e["supply_status"], "supply_note": e.get("supply_note", ""),
                          "chain": [{"stage": st, "label": STAGE_LABEL[st], **(by.get(st) or {"status": "not_assessed", "note": "", "source": ""})}
                                    for st in CHAIN_STAGES] if e["supply_status"] != "reagent_not_constrained" else []})
    constrained = 1 - reagent
    precursors = db.rows(con.execute(
        "SELECT p.*, e.note AS route FROM edge e JOIN precursor p ON p.id = e.src WHERE e.rel='forms' AND e.dst=?",
        (material_id,)))
    apps = db.rows(con.execute(
        """SELECT a.id, a.name, a.domain, e.works, e.works_id, e.status, e.id AS edge_id,
           (SELECT COUNT(*) FROM evidence v WHERE v.edge_id=e.id AND v.verification='human_verified') AS verified
           FROM edge e JOIN application a ON a.id=e.dst WHERE e.rel='used_in' AND e.src=? ORDER BY e.works DESC""",
        (material_id,)))
    ladder = {r["key"].rsplit(":", 1)[1]: r["count"] for r in db.rows(con.execute(
        "SELECT key, count FROM literature_signal WHERE key LIKE ?", (f"trl:{material_id}:%",)))}
    dft = db.row(con.execute(
        """SELECT COUNT(*) AS n, COUNT(DISTINCT space_group) AS polymorphs, MIN(e_above_hull_ev_atom) AS best_hull
           FROM material_record WHERE material_id=?""", (material_id,)).fetchone())

    gaps = []
    for e in elem_rows:
        if e["supply_status"] == "needs_verification":
            gaps.append({"level": "high", "text": f"{e['symbol']}: no domestic supply evidence — {e['supply_note']}"})
        for c in e["chain"]:
            if c["stage"] == "refined_precursor" and c["status"] != "evidence_found":
                gaps.append({"level": "medium", "text": f"{e['symbol']}: refined precursor at required purity — {c['status'].replace('_', ' ')}"
                             + (f" ({c['note']})" if c.get("note") else "")})
                break
    if precursors and not any(p["domestic_status"] in ("partial", "evidence_found") for p in precursors):
        gaps.append({"level": "medium", "text": "None of the listed precursors has domestic production evidence."})
    gaps.append({"level": "info", "text": "Crystal growth / thin-film facility capability (CVT, Bridgman, sputtering, PLD, MBE, MOCVD) not yet recorded."})
    if not dft["n"]:
        gaps.append({"level": "info", "text": "No DFT records harvested yet (run `imip harvest materials`)."})

    return {
        "material": m,
        "elements": elem_rows,
        "coverage": {
            "domestic_mass_fraction": round(dom, 4),
            "domestic_share_of_constrained": round(dom / constrained, 4) if constrained > 0 else None,
            "reagent_mass_fraction": round(reagent, 4),
            "basis": "Mass fraction of the formula made of elements with a domestic geological record. "
                     "Not capacity, grade, recovery or purity; oxygen/sulfur counted as unconstrained reagents.",
        },
        "precursors": precursors,
        "applications": apps,
        "global": {"dft_records": dft["n"], "polymorphs": dft["polymorphs"], "best_hull": dft["best_hull"],
                   "ladder": ladder, "trl": suggest_trl(ladder)},
        "gaps": gaps,
    }
