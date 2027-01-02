"""Tests for ShushIndex score and MIL-STD-1474E LIAeq100ms hazard helpers."""

import pytest

from ssim.acoustics.hazard import describe_hazard, liaeq100ms_shot_budget, shush_score


def test_shush_score_bounds_and_midpoint():
    assert shush_score(0.005) == 100.0
    assert shush_score(200.0) == 0.0
    assert shush_score(10.0) == pytest.approx(29.1, abs=0.1)


def test_liaeq100ms_monotonic_shot_budget():
    quiet = describe_hazard(85.0)
    loud = describe_hazard(105.0)
    assert quiet["kind"] == "liaeq100ms_proxy"
    assert liaeq100ms_shot_budget(85.0) == pytest.approx(1000.0, rel=1e-6)
    assert quiet["daily_shot_budget_1474E"] > loud["daily_shot_budget_1474E"]
    assert quiet["shush_scale_proxy"] > loud["shush_scale_proxy"]
