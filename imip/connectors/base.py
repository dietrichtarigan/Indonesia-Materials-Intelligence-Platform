"""Helpers shared by connectors."""
from __future__ import annotations

SENTINELS = {-99999, -9999, "na", "NA", "", None}


def missing(v):
    """Providers encode 'not computed' as -99999, 'na' or empty; return None for those."""
    if isinstance(v, (list, dict)):
        return v or None
    if v in SENTINELS:
        return None
    try:
        return float(v) if not isinstance(v, int) or isinstance(v, bool) else v
    except (TypeError, ValueError):
        return None
