"""What a run will take, from its solver input alone: cells, hours, dollars and GPU memory. Starts nothing.

The grid is worked out the way the solver makes it. The time per step and the number of steps are fitted to finished runs, see docs/modal.md.
"""

import contextlib
import io
import json
import tempfile
from math import ceil, sqrt
from pathlib import Path

from ssim.cloud import case, grids, machines, remote, site
from ssim.geometry import ports

# An H100's time per step: so much per cell, and as much per box as for this many cells.
STEP_S_PER_CELL, CELLS_PER_BOX = 2.7e-9, 40_000
SLOWER = {"h100": 1.0, "a100": 1.4}
# Without a can there are few walls to work out.
BARE_STEP = 0.87
START_S = 60
# How fast flow and sound cross a cell, over the hand-off gas's own speed of sound: while the bullet is in the can, and after.
BESIDE_BULLET, AFTER_BULLET, BARE = 8.7, 5.4, 5.6
# Finer cells keep more of a jet's speed and come in smaller boxes, so they take longer than their size alone says. By how many go in one of the can's; 8 is a guess.
FINER = {1: 1.0, 2: 1.1, 4: 1.37, 8: 1.7}
GAS_R, GAS_GAMMA = 346.4, 1.24
GB_PER_CELL = 0.85e-6
# What the solver can use of an 80 GB card, with room for the bursts when it changes grids.
GPU_GB = 70.0
# How far a finished run may be from the estimate, for each cell size. Of the two finest, only one run with 0.25 mm has been made.
SPREAD = {1: (0.75, 1.3), 0.5: (0.75, 1.35), 0.25: (0.65, 1.7), 0.125: (0.55, 2.2)}
MEASURED_MM = 0.25
# Cells wanted across the narrowest opening, and with ports in this many places or more along the can.
WANTED, MANY, WANTED_MANY = 4, 3, 6
# Half of this drew in the same outside air for three times the price. A user can still pick finer.
FINEST_SUGGESTED_MM = 0.5


def of_case(folder: Path, gpu: str = "h100") -> dict:
    """Cells, steps, hours and memory of a case folder from `case.prepare`. Only for runs with a bullet."""
    p = case.read_inputs(folder / "case.inputs")
    if "bullet.handoff" not in p:
        raise ValueError("only runs with a bullet can be estimated")
    shot = json.loads((folder / p["bullet.handoff"]).read_text())
    speed, sound = shot["handoff"]["v_m_per_s"], sqrt(GAS_GAMMA * GAS_R * shot["handoff"]["mean_gas_T_K"])
    stop, has_can = float(p["run.stop_time"]), "refine.can.level" in p
    out_s = min(stop, (float(p.get("refine.drop_z", p["bullet.muzzle_z"])) - float(p["bullet.muzzle_z"]) + shot["handoff"]["distance_to_muzzle_m"]) / speed)
    seconds = steps = 0.0
    first, later = grids.levels(p), grids.levels(p, bullet_gone=True)
    can_cell = next(level.cell_m for n, level in enumerate(first) if n == int(p["refine.can.level" if has_can else "refine.bore.level"]))
    for levels, time_s, pace in ((first, out_s, BESIDE_BULLET), (later, stop - out_s, AFTER_BULLET)) if has_can else ((first, stop, BARE),):
        finest = levels[-1].cell_m
        if pace == AFTER_BULLET:
            pace *= FINER[min(round(can_cell / finest), max(FINER))]
        n = time_s * pace * sound / finest
        cells, boxes = sum(v.cells for v in levels), sum(v.boxes for v in levels)
        steps += n
        seconds += (1 if has_can else BARE_STEP) * n * STEP_S_PER_CELL * (cells + CELLS_PER_BOX * boxes) * SLOWER[gpu]
    cells = max(sum(v.cells for v in levels) for levels in (first, later))
    return {"cells": cells, "finest_cells": later[-1].cells, "steps": round(steps), "hours": (seconds + START_S) / 3600,
            "gpu_memory_gb": round(cells * GB_PER_CELL, 1), "grid": _shown(later, can_cell), "grid_bullet": _shown(first, can_cell)}


def _shown(levels: list[grids.Level], largest: float) -> list[dict]:
    """Where the cells of the can's size and finer are, for an app to draw. Each box starts and ends on a cell's edge."""
    return [{"cell_mm": round(v.cell_m * 1e3, 6), "boxes_mm": [[round(float(x) * 1e3, 3) for x in box] for box in v.corners_m]}
            for v in levels if v.cell_m <= largest * (1 + 1e-9)]


def suggest(groups: list[dict], fits: dict[float, bool]) -> tuple[float, str]:
    """The port cells to use, and why. A rule of thumb: enough cells across the narrowest opening, and more with many ports."""
    openings = [g for g in groups if g["kind"] == "opening"]
    if not openings:
        return 1, "No side ports were found, so this setting does nothing for this can."
    width, places = min(g["width_mm"] for g in openings), len(openings)
    wanted = WANTED_MANY if places >= MANY else WANTED
    offered = [mm for mm in site.PORT_MM if mm >= FINEST_SUGGESTED_MM]
    allowed = [mm for mm in offered if fits[mm]] or [1]
    enough = [mm for mm in allowed if width / mm >= wanted]
    pick = enough[0] if enough else allowed[-1]
    where = f"{places} places" if places > 1 else "one place"
    text = (f"Ports in {where} along the can, the narrowest {width:.1f} mm wide: {width / pick:.1f} cells across at {pick:g} mm. "
            f"The aim is {wanted}{', because there are ports in many places' if wanted == WANTED_MANY else ''}.")
    if not enough:
        text += " Finer ones would take too long or too much memory." if pick != offered[-1] else " You can pick finer ones, but they cost much more."
    return pick, text


def describe(mm: float, told: dict, gpu: str) -> dict:
    """One row of an estimate, with its hours and dollars as ranges, and whether a run may take that much"""
    hours = [k * told["hours"] for k in SPREAD[min(SPREAD, key=lambda k: abs(k - mm))]]
    dollars = lambda h: round(machines.cost(gpu, h * 3600), 2)  # noqa: E731
    return {"port_mm": mm, "cells": told["cells"], "steps": told["steps"], "hours": round(told["hours"], 2), "hours_range": [round(h, 2) for h in hours],
            "usd": dollars(told["hours"]), "usd_range": [dollars(h) for h in hours], "gpu_memory_gb": told["gpu_memory_gb"],
            "fits_gpu": told["gpu_memory_gb"] <= GPU_GB, "fits_time": told["hours"] <= site.max_hours(mm), "measured": mm >= MEASURED_MM}


def too_much(row: dict, hours: float | None = None) -> str | None:
    """Why a run with these port cells can't start, or None. `hours` is what its own limits leave it, when they are known."""
    mm, most = row["port_mm"], site.max_hours(row["port_mm"])
    if mm >= 1:
        return None
    if not row["fits_gpu"]:
        return f"{mm:g} mm port cells need about {row['gpu_memory_gb']:.0f} GB of GPU memory, and a run can use {GPU_GB:.0f}. Pick coarser port cells"
    if not row["fits_time"]:
        return f"{mm:g} mm port cells need about {row['hours']:.1f} hours, and a run can take {most:g} at most. Pick coarser port cells"
    if hours is not None and row["hours"] > hours:
        return f"{mm:g} mm port cells need about {row['hours']:.1f} hours (${row['usd']:.0f}), but this run's limit leaves it {hours:.1f}. Raise the limit or pick coarser port cells"
    return None


def limits(row: dict, gpu: str, bare: bool) -> dict:
    """The time limit and spending cap that leave room for the top of the range"""
    hours = min(site.max_hours(row["port_mm"]), max(site.MIN_HOURS, ceil(row["hours_range"][1] * 4) / 4))
    grace = remote.GRACE_S / 3600
    cap = machines.rate(gpu) * (hours + grace + ((site.BARE_HOURS + grace) if bare else 0))
    return {"hours": hours, "max_usd": min(site.MAX_CAP, max(site.MIN_CAP, ceil(cap)))}


def table(can: Path, options: list[str], settings: list[str], gpu: str) -> dict:
    """Every size of port cells for a can's geometry folder, the ports it has and the size to use"""
    groups = ports.of_folder(can)
    has_ports, rows, told = any(g["kind"] == "opening" for g in groups), [], {}
    with tempfile.TemporaryDirectory() as temporary:
        for mm in site.PORT_MM:
            if has_ports or not told:
                folder = Path(temporary) / f"{mm:g}"
                # The case maker prints its gaps each time.
                with contextlib.redirect_stdout(io.StringIO()):
                    case.prepare(can, folder, [*options, "--port-mm", f"{mm:g}"], settings, True)
                told = of_case(folder, gpu)
            rows.append(describe(mm if has_ports else 1, told, gpu) | {"port_mm": mm, "grid": told["grid"], "grid_bullet": told["grid_bullet"]})
    pick, why = suggest(groups, {r["port_mm"]: r["port_mm"] == 1 or not too_much(r) for r in rows})
    shown = ("kind", "count", "width_mm", "z_from_mm", "z_to_mm", "r_from_mm", "r_to_mm")
    return {"suggested_port_mm": pick, "why": why, "values": rows, "ports": [{k: g[k] for k in shown} for g in groups]}
