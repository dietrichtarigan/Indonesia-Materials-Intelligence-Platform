"""One OPTIMADE client for several crystal databases.

Each provider keeps its own property names under a ``_<prefix>_`` namespace; the adapters below map them onto
``MaterialRecord`` and leave everything else in ``raw``. All of these records are DFT results
(``EvidenceType.computational``), and the functional is stored with the number.
"""
from __future__ import annotations

from typing import Callable, Iterator

from imip.connectors.base import missing
from imip.core.http import get_json
from imip.core.models import EvidenceType, MaterialRecord
from imip.normalization.formula import reduced_optimade


def _jarvis(rec: dict) -> dict:
    a = rec["attributes"]
    mbj, opt = missing(a.get("_jarvis_mbj_bandgap")), missing(a.get("_jarvis_optb88vdw_bandgap"))
    typ = a.get("_jarvis_typ") or ""
    return dict(
        external_id=a.get("_jarvis_jid") or rec["id"],
        formula=a.get("_jarvis_formula") or a.get("chemical_formula_descriptive"),
        space_group=a.get("_jarvis_spg_symbol"), space_group_number=missing(a.get("_jarvis_spg_number")),
        crystal_system=a.get("_jarvis_crys"), nsites=a.get("nsites"),
        band_gap_ev=mbj if mbj is not None else opt,
        band_gap_method="TBmBJ" if mbj is not None else ("OptB88vdW" if opt is not None else None),
        formation_energy_ev_atom=missing(a.get("_jarvis_formation_energy_peratom")),
        e_above_hull_ev_atom=missing(a.get("_jarvis_ehull")),
        magmom_muB=missing(a.get("_jarvis_magmom_outcar")),
        dimensionality="2D (monolayer)" if "Layer" in typ else "3D (bulk)",
        functional=a.get("_jarvis_func"),
        source_url=a.get("_jarvis_reference") or f"https://jarvis.nist.gov/jarvisdft",
    )


def _mp(rec: dict) -> dict:
    a = rec["attributes"]
    st = a.get("_mp_stability") or {}
    thermo = st.get("gga_gga+u_r2scan") or st.get("gga_gga+u") or (next(iter(st.values())) if st else {}) or {}
    mixing = "GGA/GGA+U/r2SCAN" if "gga_gga+u_r2scan" in st else ("GGA/GGA+U" if st else None)
    return dict(
        external_id=rec["id"], formula=a.get("chemical_formula_reduced"),
        space_group=a.get("space_group_symbol_hermann_mauguin"), space_group_number=a.get("space_group_it_number"),
        nsites=a.get("nsites"),
        formation_energy_ev_atom=thermo.get("formation_energy_per_atom"),
        e_above_hull_ev_atom=thermo.get("energy_above_hull"),
        dimensionality="3D (bulk)", functional=mixing,
        source_url=f"https://next-gen.materialsproject.org/materials/{rec['id']}",
    )


def _oqmd(rec: dict) -> dict:
    a = rec["attributes"]
    return dict(
        external_id=str(a.get("_oqmd_entry_id") or rec["id"]), formula=a.get("chemical_formula_reduced"),
        space_group=a.get("_oqmd_spacegroup") or a.get("space_group_symbol_hermann_mauguin"),
        space_group_number=a.get("space_group_it_number"), nsites=a.get("nsites"),
        band_gap_ev=missing(a.get("_oqmd_band_gap")), band_gap_method="PBE (GGA/GGA+U)",
        formation_energy_ev_atom=missing(a.get("_oqmd_delta_e")),
        e_above_hull_ev_atom=missing(a.get("_oqmd_stability")),
        dimensionality="3D (bulk)", functional="PBE (GGA/GGA+U)",
        source_url=f"https://oqmd.org/materials/entry/{a.get('_oqmd_entry_id')}" if a.get("_oqmd_entry_id")
        else "https://oqmd.org",
    )


PROVIDERS: dict[str, tuple[str, Callable[[dict], dict]]] = {
    "jarvis": ("https://jarvis.nist.gov/optimade/jarvisdft/v1/structures/", _jarvis),
    "materials_project": ("https://optimade.materialsproject.org/v1/structures", _mp),
    "oqmd": ("https://oqmd.org/optimade/structures", _oqmd),
}


def search_formula(provider: str, formula: str, *, page_limit: int = 50, max_pages: int = 3) -> Iterator[MaterialRecord]:
    """All records whose reduced formula equals ``formula`` (every polymorph, every dimensionality)."""
    url, adapt = PROVIDERS[provider]
    reduced = reduced_optimade(formula)
    params: dict | None = {"filter": f'chemical_formula_reduced="{reduced}"', "page_limit": page_limit}
    for _ in range(max_pages):
        page = get_json(url, params=params, source=f"optimade_{provider}")
        for rec in page.get("data", []):
            m = adapt(rec)
            m["formula"] = m.get("formula") or reduced
            slim = {k: v for k, v in rec.get("attributes", {}).items()
                    if k not in ("cartesian_site_positions", "species", "species_at_sites", "elements")}
            yield MaterialRecord(source=provider, reduced_formula=reduced, evidence_type=EvidenceType.computational,
                                 raw={"id": rec.get("id"), "attributes": slim}, **m)
        nxt = (page.get("links") or {}).get("next")
        nxt = nxt.get("href") if isinstance(nxt, dict) else nxt
        if not nxt:
            break
        url, params = nxt, None
