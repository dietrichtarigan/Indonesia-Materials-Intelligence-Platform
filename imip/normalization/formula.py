"""Formula normalisation without heavy dependencies.

``pymatgen.Composition`` is used when installed (``pip install -e .[materials]``); otherwise a small parser handles
parentheses and hydrate dots (``SnCl4·5H2O``). Formula identity is *not* material identity: SnO2 rutile and SnO2
fluorite share a reduced formula but are different crystals, so records are grouped by formula and then kept apart
by space group.
"""
from __future__ import annotations

import re
from functools import reduce
from math import gcd

_TOKEN = re.compile(r"([A-Z][a-z]?)(\d*\.?\d*)|(\()|(\))(\d*\.?\d*)")

# Standard atomic weights (IUPAC 2021, abridged to the elements this platform tracks).
ATOMIC_MASS = {
    "H": 1.008, "Li": 6.94, "C": 12.011, "N": 14.007, "O": 15.999, "Na": 22.990, "Mg": 24.305, "Al": 26.982,
    "Si": 28.085, "P": 30.974, "S": 32.06, "Cl": 35.45, "K": 39.098, "Ca": 40.078, "Ti": 47.867, "V": 50.942,
    "Cr": 51.996, "Mn": 54.938, "Fe": 55.845, "Co": 58.933, "Ni": 58.693, "Cu": 63.546, "Zn": 65.38,
    "Ga": 69.723, "Ge": 72.630, "As": 74.922, "Se": 78.971, "Y": 88.906, "Zr": 91.224, "Nb": 92.906,
    "Mo": 95.95, "In": 114.82, "Sn": 118.71, "Sb": 121.76, "Te": 127.60, "La": 138.91, "Ce": 140.12,
    "Nd": 144.24, "W": 183.84, "Pt": 195.08, "Au": 196.97, "Bi": 208.98,
}


def parse(formula: str) -> dict[str, float]:
    """'SnCl4·5H2O' -> {'Sn': 1, 'Cl': 4, 'H': 10, 'O': 5}."""
    out: dict[str, float] = {}
    for part in re.split(r"[·•*]",formula.replace(" ", "")):
        m = re.match(r"^(\d+)(.*)$", part)
        mult, body = (float(m.group(1)), m.group(2)) if m else (1.0, part)
        for el, n in _parse_group(body).items():
            out[el] = out.get(el, 0.0) + n * mult
    if not out:
        raise ValueError(f"cannot parse formula {formula!r}")
    return out


def _parse_group(s: str) -> dict[str, float]:
    stack: list[dict[str, float]] = [{}]
    pos = 0
    for m in _TOKEN.finditer(s):
        if m.start() != pos:
            raise ValueError(f"cannot parse formula {s!r} near {s[pos:]!r}")
        pos = m.end()
        if m.group(1):
            stack[-1][m.group(1)] = stack[-1].get(m.group(1), 0.0) + float(m.group(2) or 1)
        elif m.group(3):
            stack.append({})
        else:
            grp = stack.pop()
            k = float(m.group(5) or 1)
            for el, n in grp.items():
                stack[-1][el] = stack[-1].get(el, 0.0) + n * k
    if pos != len(s) or len(stack) != 1:
        raise ValueError(f"cannot parse formula {s!r}")
    return stack[0]


def elements(formula: str) -> list[str]:
    return sorted(parse(formula))


def reduced_optimade(formula: str) -> str:
    """OPTIMADE ``chemical_formula_reduced``: elements alphabetical, integer counts divided by their gcd."""
    comp = parse(formula)
    if any(abs(n - round(n)) > 1e-6 for n in comp.values()):
        raise ValueError(f"non-integer composition in {formula!r}")
    ints = {el: int(round(n)) for el, n in comp.items()}
    g = reduce(gcd, ints.values())
    return "".join(f"{el}{'' if ints[el] // g == 1 else ints[el] // g}" for el in sorted(ints))


def mass_fractions(formula: str) -> dict[str, float]:
    comp = parse(formula)
    missing = [el for el in comp if el not in ATOMIC_MASS]
    if missing:
        raise KeyError(f"no atomic mass for {missing}")
    total = sum(ATOMIC_MASS[el] * n for el, n in comp.items())
    return {el: ATOMIC_MASS[el] * n / total for el, n in comp.items()}
