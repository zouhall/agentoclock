"""Turn durations to percentiles."""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional


def percentile(sorted_vals: List[float], q: float) -> Optional[float]:
    """Linear interpolation between closest ranks. q in [0, 100]."""
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * q / 100
    lo, hi = math.floor(k), math.ceil(k)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def summarize(seconds: Iterable[float]) -> Dict[str, Optional[float]]:
    mins = sorted(s / 60 for s in seconds)
    out: Dict[str, Optional[float]] = {"turns": len(mins)}
    for q in (50, 75, 90, 99):
        v = percentile(mins, q)
        out[f"p{q}_min"] = None if v is None else round(v, 1)
    out["over_60_min_share"] = round(sum(m > 60 for m in mins) / len(mins), 3) if mins else None
    return out
