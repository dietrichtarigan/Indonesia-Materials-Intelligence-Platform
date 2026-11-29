"""Data contracts for the Indonesia Materials Knowledge Graph (IMKG).

Two rules from the blueprint are enforced here rather than left to convention:

1. Every fact carries its provenance (source, id, retrieval date) and an ``EvidenceType`` so that geology,
   DFT predictions, experiments, device demonstrations and hypotheses are never mixed in one number.
2. Quantities for mineral resources keep their *basis* (ore, concentrate, contained metal, refined metal) and
   *category* (occurrence, resource, reserve, production) separately: 1 Mt of ore is not 1 Mt of nickel.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class EvidenceType(str, Enum):
    geological_record = "geological_record"      # survey / Neraca / USGS statistics
    computational = "computational"              # DFT or other calculation (never "measured")
    experimental = "experimental"                # synthesis + characterisation reported in a paper
    device_demo = "device_demo"                  # prototype device reported in a paper
    industrial = "industrial"                    # production / qualification data
    literature_signal = "literature_signal"      # bibliometric count: research activity, not proof
    hypothesis = "hypothesis"                    # candidate pathway, no evidence attached yet


class Verification(str, Enum):
    pending = "pending"
    human_verified = "human_verified"
    rejected = "rejected"


class EdgeStatus(str, Enum):
    curated = "curated"                          # hand-curated geological link; figures pending import
    candidate = "candidate"                      # hypothesis only
    literature_signal = "literature_signal"      # papers exist on the link (global, not domestic)
    verified = "verified"                        # a human verified at least one supporting record
    rejected = "rejected"


class ResourceCategory(str, Enum):
    occurrence = "occurrence"
    resource = "resource"
    reserve = "reserve"
    mine_production = "mine_production"
    refined_production = "refined_production"


class QuantityBasis(str, Enum):
    ore = "ore"
    concentrate = "concentrate"
    contained_metal = "contained_metal"
    refined_metal = "refined_metal"


class StageStatus(str, Enum):
    evidence_found = "evidence_found"
    partial = "partial"
    no_evidence = "no_evidence"
    not_assessed = "not_assessed"


CHAIN_STAGES = ["ore", "concentrate", "refined_precursor", "crystal", "functional_properties", "device"]


class Provenance(BaseModel):
    source_database: str
    source_id: Optional[str] = None
    source_url: Optional[str] = None
    retrieved_at: str = Field(default_factory=now_iso)
    extraction_method: str = "api"
    parser_version: Optional[str] = None


# ---------------------------------------------------------------- seed entities (curated YAML)

class Deposit(BaseModel):
    id: str
    name: str
    province: str
    lat: float
    lon: float
    location_precision: str = "regional (approximate)"
    deposit_type: str
    commodities: list[str]
    minerals: list[str] = []
    slice: str
    notes: str = ""
    source: str


class ResourceEstimate(BaseModel):
    deposit_id: str
    commodity: str
    category: ResourceCategory
    basis: QuantityBasis
    quantity: Optional[float] = None
    quantity_unit: Optional[str] = None
    grade: Optional[float] = None
    grade_unit: Optional[str] = None
    classification: Optional[str] = None
    year: Optional[int] = None
    status: str = "pending_import"
    source: str
    source_ref: str = ""

    @model_validator(mode="after")
    def unit_with_quantity(self):
        if self.quantity is not None and not self.quantity_unit:
            raise ValueError("a quantity needs a unit")
        if self.grade is not None and not self.grade_unit:
            raise ValueError("a grade needs a unit")
        return self


class ElementSupply(BaseModel):
    symbol: str
    name: str
    z: int
    mass: float
    supply_status: str  # domestic_geological_record | needs_verification | reagent_not_constrained
    supply_note: str = ""
    supply_source: str = ""


class Precursor(BaseModel):
    id: str
    formula: str
    name: str
    elements: list[str]
    grade_required: str = ""
    domestic_status: str = "not_assessed"
    notes: str = ""


class Material(BaseModel):
    id: str  # IMKG-MAT-000001
    formula: str
    name: str
    family: str
    dimensionality: str = "3D"
    slice: str
    notes: str = ""


class Application(BaseModel):
    id: str
    name: str
    domain: str
    query: str  # OpenAlex search phrase used to measure research activity


class Edge(BaseModel):
    src: str
    rel: str
    dst: str
    slice: str
    note: str = ""


# ---------------------------------------------------------------- connector contract

class MaterialRecord(BaseModel):
    """What every materials connector returns. Provider-specific fields stay in ``raw``."""
    source: str
    external_id: str
    formula: str
    reduced_formula: str
    space_group: Optional[str] = None
    space_group_number: Optional[int] = None
    crystal_system: Optional[str] = None
    nsites: Optional[int] = None
    band_gap_ev: Optional[float] = None
    band_gap_method: Optional[str] = None
    formation_energy_ev_atom: Optional[float] = None
    e_above_hull_ev_atom: Optional[float] = None
    magmom_muB: Optional[float] = None
    dimensionality: Optional[str] = None
    functional: Optional[str] = None
    evidence_type: EvidenceType = EvidenceType.computational
    source_url: str
    retrieved_at: str = Field(default_factory=now_iso)
    raw: dict[str, Any] = {}


class Assertion(BaseModel):
    """An extracted claim. Lives in the evidence table until a human verifies it."""
    subject_type: str
    subject_id: str
    claim: str
    evidence_type: EvidenceType
    source_db: str
    source_id: str
    doi: Optional[str] = None
    source_text: str
    extraction_method: str
    confidence: Optional[float] = None
    verification: Verification = Verification.pending
    edge_id: Optional[int] = None
