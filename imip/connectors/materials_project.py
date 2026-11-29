"""Materials Project native API (band gaps, magnetism). Optional: needs ``MP_API_KEY`` in .env.

The OPTIMADE endpoint already gives MP structures and hull energies without a key; this adds the electronic and
magnetic summary fields that OPTIMADE does not expose.
"""
from __future__ import annotations

from typing import Iterator

from imip.config import settings
from imip.core.http import get_json
from imip.core.models import EvidenceType, MaterialRecord
from imip.normalization.formula import reduced_optimade

URL = "https://api.materialsproject.org/materials/summary/"
FIELDS = ("material_id,formula_pretty,symmetry,nsites,band_gap,formation_energy_per_atom,energy_above_hull,"
          "total_magnetization,is_magnetic,ordering")


def available() -> bool:
    return bool(settings.mp_api_key)


def search_formula(formula: str, limit: int = 100) -> Iterator[MaterialRecord]:
    j = get_json(URL, params={"formula": formula, "_fields": FIELDS, "_limit": limit},
                 headers={"X-API-KEY": settings.mp_api_key}, source="materials_project_api")
    for d in j.get("data", []):
        sym = d.get("symmetry") or {}
        yield MaterialRecord(
            source="materials_project", external_id=d["material_id"], formula=d.get("formula_pretty") or formula,
            reduced_formula=reduced_optimade(formula), space_group=sym.get("symbol"),
            space_group_number=sym.get("number"), crystal_system=(sym.get("crystal_system") or "").lower() or None,
            nsites=d.get("nsites"), band_gap_ev=d.get("band_gap"), band_gap_method="GGA/GGA+U (MP)",
            formation_energy_ev_atom=d.get("formation_energy_per_atom"),
            e_above_hull_ev_atom=d.get("energy_above_hull"), magmom_muB=d.get("total_magnetization"),
            dimensionality="3D (bulk)", functional="GGA/GGA+U", evidence_type=EvidenceType.computational,
            source_url=f"https://next-gen.materialsproject.org/materials/{d['material_id']}", raw=d)
