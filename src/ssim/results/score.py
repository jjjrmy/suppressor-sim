"""Four measures of a can from 0 to 100 and one overall score, the same in every program that shows them. docs/gcsim-format.md describes it for them."""

import io
import json
import math
import re
import zipfile
from pathlib import Path

import numpy as np

from ssim.thermal.model import materials

# Goes up when the same figures can give another score.
VERSION = 1
SHARES = {"quiet": 0.40, "bolt_push": 0.30, "size": 0.15, "exit_gas": 0.15}
# What gives 0 and what gives 100. Quiet is in dB(A) at the ear, and little is left to quieten on a .22.
QUIET_DB = {"default": (0, 30), ".22 LR": (0, 10), "5.56": (0, 35), ".300 BLK": (0, 35)}
PUSH = (2.0, 1.0)
LENGTH_MM, MASS_G = (250, 100), (600, 75)
# The share of its heat above this air temperature that the gas has lost, next to the bare muzzle's.
COOLED, AIR_K = (0.0, 0.6), 293.15
DEFAULT_MATERIAL = "pa6cf"


def scales() -> dict:
    """For contract/data.json"""
    return {"version": VERSION, "shares": SHARES, "air_K": AIR_K, "default_material": DEFAULT_MATERIAL,
            "scales": {"quiet_dB": {k: list(v) for k, v in QUIET_DB.items()}, "bolt_push": list(PUSH), "length_mm": list(LENGTH_MM), "mass_g": list(MASS_G), "cooled": list(COOLED)}}


def _on(scale: tuple[float, float], value: float) -> float:
    none, full = scale
    return 100 * min(1.0, max(0.0, (value - none) / (full - none)))


def _number(text) -> float | None:
    found = re.match(r"-?\d+(\.\d+)?", str(text)) if text is not None else None
    return float(found[0]) if found else None


def volume_m3(triangles: np.ndarray, step: float = 0.5) -> float | None:
    """Of the metal in a mesh in mm, n by 3 corners by 3, along columns this many mm apart. Bodies that overlap count once. None for a mesh with holes."""
    t = np.asarray(triangles, float)
    low = t.min(axis=(0, 1))
    a, b, c = ((t[:, n] - low) / step for n in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    # Off the symmetry planes and the diagonals, so no column runs along an edge.
    x0, y0 = 0.5137, 0.4761
    first = np.ceil(np.minimum(np.minimum(a, b), c)[:, :2] - (x0, y0)).astype(int)
    last = np.floor(np.maximum(np.maximum(a, b), c)[:, :2] - (x0, y0)).astype(int) + 1
    wide = int(last[:, 1].max()) + 1
    columns, heights, signs = [np.zeros(0, int)], [np.zeros(0)], [np.zeros(0)]
    for i in np.flatnonzero((np.abs(area) > 1e-12) & (last > first).all(axis=1)):
        n, m = np.meshgrid(np.arange(first[i, 0], last[i, 0]), np.arange(first[i, 1], last[i, 1]), indexing="ij")
        x, y = n + x0 - a[i, 0], m + y0 - a[i, 1]
        u = (x * (c[i, 1] - a[i, 1]) - y * (c[i, 0] - a[i, 0])) / area[i]
        v = ((b[i, 0] - a[i, 0]) * y - (b[i, 1] - a[i, 1]) * x) / area[i]
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        columns.append((n * wide + m)[hit])
        heights.append(a[i, 2] + u[hit] * (b[i, 2] - a[i, 2]) + v[hit] * (c[i, 2] - a[i, 2]))
        signs.append(np.full(int(hit.sum()), -np.sign(area[i])))
    column, height, sign = (np.concatenate(one) for one in (columns, heights, signs))
    order = np.lexsort((height, column))
    column, height, inside = column[order], height[order], np.cumsum(sign[order])
    same = column[1:] == column[:-1]
    # Every column has to come out of the metal again.
    if not len(column) or np.count_nonzero(inside[:-1][~same]) > 0.001 * (1 + np.count_nonzero(~same)):
        return None
    return float(np.diff(height)[same & (inside[:-1] != 0)].sum()) * step**3 * 1e-9


def _whole(value: float) -> int:
    """Halves go up, as they do in JavaScript, so that every app shows the same number."""
    return math.floor(value + 0.5)


def _mass_kg(can: dict, material: str, volume_m3: float | None) -> float | None:
    """Any material's weight gives the volume of metal, when the run has heat figures."""
    for name, string in ((can.get("heat") or {}).get("strings") or {}).items():
        if name in materials() and string.get("mass_kg"):
            volume_m3 = string["mass_kg"] / materials()[name].density
            break
    return volume_m3 * materials()[material].density if volume_m3 else None


def score(results: dict, setup: dict, volume_m3: float | None = None) -> dict:
    """From a manifest's `results` and `setup`. A measure without its figures is None, and then so is the overall score."""
    can, bare = results["can"], results["bare"]
    found: dict[str, tuple[float, dict] | None] = dict.fromkeys(SHARES)
    ears = can.get("spl_ear_dBA"), bare.get("spl_ear_dBA")
    if None not in ears:
        quieter = ears[1] - ears[0]
        found["quiet"] = _on(QUIET_DB.get(setup.get("cal"), QUIET_DB["default"]), quieter), {"dB": round(quieter, 1)}
    if (push := _number(can.get("push"))) is not None:
        found["bolt_push"] = _on(PUSH, push), {"ratio": push}
    material = setup.get("material") if setup.get("material") in materials() else DEFAULT_MATERIAL
    length, mass = can.get("len") or can.get("front"), _mass_kg(can, material, volume_m3)
    if length and mass:
        found["size"] = (_on(LENGTH_MM, length) + _on(MASS_G, mass * 1e3)) / 2, {"length_mm": round(length, 1), "mass_g": _whole(mass * 1e3), "material": material}
    gas, open_gas = _number(can.get("exit")), _number(bare.get("exit"))
    if gas is not None and open_gas is not None and open_gas > AIR_K:
        found["exit_gas"] = _on(COOLED, (open_gas - gas) / (open_gas - AIR_K)), {"K": gas, "bare_K": open_gas}
    whole = all(found.values())
    return {"version": VERSION, "overall": _whole(sum(SHARES[k] * one[0] for k, one in found.items())) if whole else None,
            "measures": {k: {"score": _whole(one[0]), **one[1]} if one else None for k, one in found.items()}}


def of_file(path: Path) -> dict | None:
    """For a results file from before there were scores. None when it can't have one, such as a shared copy without its can."""
    import trimesh

    try:
        with zipfile.ZipFile(path) as z:
            manifest = json.loads(z.read("manifest.json"))
            results, metal = manifest["results"], None
            if not (results["can"].get("heat") or {}).get("strings"):
                stl = io.BytesIO(z.read(manifest["can"]["file"]))
                metal = volume_m3(trimesh.load(stl, file_type="stl", process=False, force="mesh").triangles)
        return score(results, manifest["setup"], metal)
    except (KeyError, TypeError, AttributeError, ValueError, zipfile.BadZipFile):
        return None
