import subprocess
import sys

import numpy as np
import pytest

from ssim.cloud import case, estimate, grids, site
from ssim.geometry import plain
from ssim.geometry.mesh import frame

HAND_OFF = case.ROOT / "data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json"
OPTIONS = ["--mode", "bullet", "--handoff", str(HAND_OFF), *site.GRID]


@pytest.fixture(scope="module")
def bare(tmp_path_factory):
    folder = tmp_path_factory.mktemp("bare")
    plain.prepared(folder / "geometry", None)
    return folder


def test_the_grid_is_the_one_the_solver_makes(bare, tmp_path):
    p = case.prepare(bare / "geometry", tmp_path / "case", OPTIONS, site.SETTINGS, True)
    # From the log of a finished run of this same case.
    assert [level.cells for level in grids.levels(p)] == [32768, 262144, 817664, 3160576, 4023296, 972800]
    assert grids.levels(p)[-1].cell_m == pytest.approx(0.001)
    # That run took 18.4 minutes.
    assert estimate.of_case(tmp_path / "case")["hours"] * 60 == pytest.approx(18.4, rel=0.25)


def test_cells_for_the_bullet_go_with_it(tmp_path):
    plain.prepared(tmp_path / "geometry", "plain")
    p = case.prepare(tmp_path / "geometry", tmp_path / "case", [*OPTIONS, "--gap-cells", "2"], site.SETTINGS, True)
    gaps = [n for n in p["refine.zones"].split() if n.startswith("gap")]
    during, after = grids.levels(p), grids.levels(p, bullet_gone=True)
    assert bool(gaps) and sum(v.cells for v in during) >= sum(v.cells for v in after)
    told = estimate.of_case(tmp_path / "case")
    assert [g["cell_mm"] for g in told["grid"]] == [1] and [g["cell_mm"] for g in told["grid_bullet"]][:1] == [1]
    assert min(g["cell_mm"] for g in told["grid_bullet"]) < 1


def test_the_boxes_to_draw_hold_the_cells_they_should(bare, tmp_path):
    p = case.prepare(bare / "geometry", tmp_path / "case", OPTIONS, site.SETTINGS, True)
    for level in grids.levels(p):
        size = level.corners_m[:, 3:] - level.corners_m[:, :3]
        assert (size / level.cell_m).round().prod(axis=1).sum() == level.cells
    finest = estimate.of_case(tmp_path / "case")["grid"]
    assert [g["cell_mm"] for g in finest] == [1]
    muzzle = float(p["bullet.muzzle_z"]) * 1e3
    assert any(b[0] < 0 < b[3] and b[1] < 0 < b[4] and b[2] < muzzle < b[5] for b in finest[0]["boxes_mm"])


@pytest.mark.parametrize("bore, flip, want", [
    ((0, 0, 1), False, ["x", "y"]), ((0, 0, 1), True, ["x", "-y"]), ((0, 1, 0), False, ["x", "-z"]), ((0, 1, 0), True, ["x", "z"]),
    ((1, 0, 0), False, ["y", "z"]), ((1, 0, 0), True, ["y", "-z"])])
def test_the_axes_are_the_ones_the_readme_gives(bore, flip, want):
    turn = np.diag([1, -1, -1] if flip else [1, 1, 1]) @ frame(np.array(bore))
    assert [("-" if row.sum() < 0 else "") + "xyz"[abs(row).argmax()] for row in turn[:2]] == want


def test_the_port_cells_of_a_case_can_be_read_back():
    p = {"geometry.prob_lo": "-0.512 0 0", "geometry.prob_hi": "0.512 1 1", "amr.n_cell": "32 32 32", "refine.zones": "can port0 port1",
         "refine.can.level": "5", "refine.port0.level": "6", "refine.port1.level": "7"}
    assert case.port_cells(p) == 0.25
    assert case.port_cells(p | {"refine.zones": "can gap0"}) is None


@pytest.mark.parametrize("widths, fits, want", [
    ([], site.PORT_MM, 1), ([6], site.PORT_MM, 1), ([2.1], site.PORT_MM, 0.5), ([5, 5, 5], site.PORT_MM, 0.5), ([2.1, 5, 5], site.PORT_MM, 0.5), ([0.2], site.PORT_MM, 0.5), ([0.2], (1,), 1)])
def test_suggestions(widths, fits, want):
    pick, why = estimate.suggest([{"kind": "opening", "width_mm": w} for w in widths] + [{"kind": "sleeve", "width_mm": 0.1}], {mm: mm in fits for mm in site.PORT_MM})
    assert pick == want and (("cells across" in why) if widths else ("does nothing" in why))


def test_too_much_is_said_plainly():
    def row(**told):
        return estimate.describe(0.125, {"cells": 1, "steps": 1, "hours": 2.0, "gpu_memory_gb": 9.0} | told, "h100")

    assert estimate.too_much(row()) is None and estimate.too_much(row(), 3) is None
    assert "GPU memory" in estimate.too_much(row(gpu_memory_gb=99.0))
    assert "16 at most" in estimate.too_much(row(hours=20.0))
    assert "this run's limit" in estimate.too_much(row(), 1)
    # The ordinary cells start as they always did.
    assert estimate.too_much(row(hours=20.0) | {"port_mm": 1}, 1) is None


@pytest.mark.parametrize("bare_needed", [True, False])
@pytest.mark.parametrize("hours", [0.3, 2.0, 7.0])
def test_the_limits_it_gives_are_enough(hours, bare_needed):
    row = estimate.describe(0.25, {"cells": 1, "steps": 1, "hours": hours, "gpu_memory_gb": 9.0}, "h100")
    limits = estimate.limits(row, "h100", bare_needed)
    given, _ = site.within(limits["max_usd"], "h100", bare_needed, site.max_hours(0.25))
    assert given >= limits["hours"] - 1e-9 and limits["hours"] >= min(row["hours_range"][1], site.MAX_PORT_HOURS)


def test_the_web_part_needs_no_geometry_packages():
    """The small container that answers requests has none of them."""
    code = "import sys\nfor n in ('numpy', 'scipy', 'trimesh', 'manifold3d'): sys.modules[n] = None\nimport ssim.cloud.service"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).returncode == 0
