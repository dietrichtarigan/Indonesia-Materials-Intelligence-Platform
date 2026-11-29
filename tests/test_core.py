import pytest

from imip.analysis.feasibility import material_feasibility, suggest_trl
from imip.core import db
from imip.core.models import ResourceEstimate
from imip.normalization.formula import elements, mass_fractions, parse, reduced_optimade
from imip.pipelines import seed


def test_parse_hydrate_and_parentheses():
    assert parse("SnCl4·5H2O") == {"Sn": 1, "Cl": 4, "H": 10, "O": 5}
    assert parse("Ni(NO3)2·6H2O") == {"Ni": 1, "N": 2, "O": 12, "H": 12}
    assert parse("Fe0.5Ni0.5O") == {"Fe": 0.5, "Ni": 0.5, "O": 1}


def test_reduced_formula_matches_optimade_convention():
    assert reduced_optimade("SnO2") == "O2Sn"
    assert reduced_optimade("Sn2O4") == "O2Sn"
    assert reduced_optimade("NiFe2O4") == "Fe2NiO4"
    assert elements("Fe3GaTe2") == ["Fe", "Ga", "Te"]


def test_mass_fractions_sum_to_one():
    f = mass_fractions("SnO2")
    assert abs(sum(f.values()) - 1) < 1e-9
    assert 0.78 < f["Sn"] < 0.79


def test_resource_quantity_needs_unit():
    with pytest.raises(ValueError):
        ResourceEstimate(deposit_id="X", commodity="tin", category="resource", basis="ore", quantity=1.0, source="s")


def test_trl_is_capped_and_marked_as_suggestion():
    t = suggest_trl({"computational": 10_000, "experimental": 50_000, "device": 20_000})
    assert t["hi"] <= 4 and "human" in t["status"]
    assert suggest_trl({"computational": 3})["band"] == "TRL 1–2"


@pytest.fixture()
def con(tmp_path):
    c = db.connect(tmp_path / "t.sqlite")
    seed.run(c)
    yield c
    c.close()


def test_seed_is_idempotent_and_never_invents_resource_figures(con):
    n1 = con.execute("SELECT COUNT(*) FROM edge").fetchone()[0]
    seed.run(con)
    assert con.execute("SELECT COUNT(*) FROM edge").fetchone()[0] == n1
    assert con.execute("SELECT COUNT(*) FROM resource_estimate WHERE quantity IS NOT NULL").fetchone()[0] == 0
    # every hand-written process/application link starts as a hypothesis
    assert con.execute("SELECT COUNT(*) FROM edge WHERE rel IN ('forms','used_in') AND evidence_type != 'hypothesis'").fetchone()[0] == 0


def test_feasibility_flags_unverified_supply(con):
    f = material_feasibility(con, "IMKG-MAT-000010")  # Fe3GaTe2
    syms = {e["symbol"]: e["supply_status"] for e in f["elements"]}
    assert syms["Ga"] == syms["Te"] == "needs_verification"
    assert any(g["level"] == "high" and g["text"].startswith("Ga") for g in f["gaps"])
    sno2 = material_feasibility(con, "IMKG-MAT-000001")
    assert sno2["coverage"]["domestic_mass_fraction"] == pytest.approx(0.788, abs=0.01)
