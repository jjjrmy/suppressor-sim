"""Which bare-muzzle run a can run is compared with."""

import hashlib
import json
import re
from pathlib import Path

from ssim import solver_version
from ssim.results.pack import FRONT, TRACE_END_MS
from ssim.results.run import Run, check_pair


def _conditions(run: Run) -> tuple:
    """Cell size, refinement and turbulence outside the can, and barrel. Peaks only compare when these agree."""
    p, g = run.inputs, run.geometry
    cells = [(float(hi) - float(lo)) / int(n) for lo, hi, n in zip(p["geometry.prob_lo"], p["geometry.prob_hi"], p["amr.n_cell"])]
    outside = [z for z in p.get("refine.zones", []) if not re.fullmatch(r"can|core|(gap|port)\d+", z)]
    return ([round(c, 9) for c in cells], {z: p[f"refine.{z}.level"] for z in outside}, p.get("turb.model"),
            g.get("barrel_bore_mm"), g.get("barrel_chamber_length_mm"), g.get("barrel_chamber_bore_mm"))


def _same_load(can: Run, bare: Run) -> bool:
    """Same cartridge and bullet weight. A run from before these were named goes with any; its gas is checked anyway."""
    (a, a_load), (b, b_load) = can.cartridge, bare.cartridge
    return (not a or not b or a == b) and (not a_load or not b_load or a_load.split("-")[0] == b_load.split("-")[0])


def _long_enough(run: Run) -> bool:
    return (run.probes["t_s"][-1] - run.exit_time) * 1e3 >= TRACE_END_MS * (1 - 1e-6)


def pair_key(case_dir: Path, version: int) -> str:
    """The same for a can run and the bare run it can be compared with: shot, length, grid outside the can, physics and solver version.

    It leaves out the solver's commit and the hashes of the data files. Both can change without changing a figure, and every
    saved bare run would have to be paid for again.
    """
    run = Run(case_dir, has_results=False)
    physics = {k: v for k, v in run.inputs.items() if k.startswith(("turb.", "wall.", "gas.")) or k == "run.stop_time"}
    source = {k: v for k, v in run.handoff.get("source", {}).items() if k != "ssim_version" and not k.endswith("_sha256")}
    same = [_conditions(run), physics, run.handoff | {"source": source}, version]
    return hashlib.sha256(json.dumps(same, sort_keys=True).encode()).hexdigest()[:16]


def pair_of(run_dir: Path) -> str | None:
    """A run's key, worked out from its files. The one it stored may be from before the key was made like this."""
    try:
        return pair_key(run_dir, solver_version(json.loads((run_dir / "run.json").read_text())))
    except (KeyError, ValueError, FileNotFoundError):
        return None


def matching_bare(can: Run, runs: Path) -> Run | None:
    """The newest finished bare run with the same load, barrel and grid. One with the can's front probe wins, then the same solver."""
    found, pair = [], pair_of(can.path) if can.info.get("pair") else None
    for path in runs.glob("*/run.json"):
        if (path.parent / "geometry/can.stl").exists() or json.loads(path.read_text()).get("status") != "done":
            continue
        try:
            bare = Run(path.parent)
            # Runs from the site name their match, so a newer can never meets a bare run without friction.
            if pair and pair_of(path.parent) != pair:
                continue
            check_pair(can, bare)
            if _conditions(bare) == _conditions(can) and _same_load(can, bare) and _long_enough(bare):
                found.append(bare)
        except (ValueError, KeyError, FileNotFoundError):
            continue
    commit = can.info.get("solver_commit")
    return max(found, key=lambda b: (f"p_{FRONT}" in b.probes, b.info.get("solver_commit") == commit, b.started), default=None)
