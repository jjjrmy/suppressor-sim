"""Auditory hazard score helpers compatible with ShushIndex and MIL-STD-1474E LIAeq100ms."""

import math

AHAAH_OCCASIONAL_LIMIT_ARU = 500.0
# MIL-STD-1474E Table B-I daily equal-energy anchor: 85 dBA LIAeq100ms allows ~1000 shots/day.
MIL1474E_REF_LIAEQ_DBA = 85.0
MIL1474E_REF_SHOTS = 1000.0


def shush_score(warned_aru: float) -> float:
    """ShushIndex 0..100 score from warned AHAAH auditory risk units (higher = lower hazard)."""
    if not math.isfinite(warned_aru) or warned_aru <= 0.0:
        return 100.0
    shots = AHAAH_OCCASIONAL_LIMIT_ARU / warned_aru
    return round(max(0.0, min(100.0, 10.0 * math.log(shots) - 10.0)), 1)


def liaeq100ms_shot_budget(liaeq100ms_dBA: float) -> float:
    """MIL-STD-1474E equal-energy daily shot allowance from LIAeq100ms_dBA (not ARL AHAAH)."""
    if not math.isfinite(liaeq100ms_dBA):
        return 0.0
    return float(MIL1474E_REF_SHOTS * 10.0 ** ((MIL1474E_REF_LIAEQ_DBA - liaeq100ms_dBA) / 10.0))


def describe_hazard(liaeq100ms_dBA: float) -> dict:
    """Proxy hazard summary from LIAeq100ms_dBA; explicitly distinct from measured ARL AHAAH."""
    shots = liaeq100ms_shot_budget(liaeq100ms_dBA)
    proxy_score = round(max(0.0, min(100.0, 10.0 * math.log(max(shots, 1e-6)) - 10.0)), 1)
    return {
        "kind": "liaeq100ms_proxy",
        "LIAeq100ms_dBA": round(float(liaeq100ms_dBA), 2),
        "daily_shot_budget_1474E": round(shots, 2),
        "shush_scale_proxy": proxy_score,
        "note": "Derived from MIL-STD-1474E LIAeq100ms energy, not ARL AHAAH waveform integration.",
    }
