"""Turn a run's 3D fields and meshes into the flow data the 3D view draws. Lengths in mm, times in ms after the bullet leaves."""

import base64
import gzip

import numpy as np
import trimesh
from scipy.ndimage import (
    binary_dilation,
    binary_fill_holes,
    distance_transform_edt,
    maximum_filter,
)

from ssim.results.run import Run, read_csv, read_field, read_slice, read_wall

VOLUME_END_MS = 5.0
# The app refuses more.
MAX_FRAMES = 100
SECTION_END_MS = 3.0
SECTION_TOP_KPA = 2500
SPEED_SCALE = 950
SEEDS = 3000
PATH_STEP = 2e-6
PATH_SPACING = 0.0011
PATH_T_MS = 1e-4
MIN_POINTS = 6
# Outside air: places tried, most paths kept, and a time unit that fits the whole run in 16 bits.
AIR_SEEDS, AIR_PATHS, AIR_T_MS = 12000, 400, 5e-4
# How much of the way in is shown, in m, and how long each path goes on after that, in s.
APPROACH, AIR_LIFE = 0.012, 0.002
# Air comes in slower than the shot's gas leaves, so its steps can be longer than PATH_STEP.
AIR_STEP = 8e-6
# Openings up to this wide are taken as closed when telling inside from outside, and air has come in once it is this deep.
OPENING_MM, DEEP_MM = 15, 4
# The front end of the can: vents and chamfers there let air back in at the muzzle end. make_case.py gives the solver the same.
FRONT_MM = 10
# Fine enough to hold the thinnest baffles, which the saved 3D fields are too coarse for.
WALL_CELL_MM = 0.4
USED_CELL_MM = 0.5
# How far back the app shows the barrel.
BARREL_FROM_MM = -48


def packed(data: bytes) -> str:
    return base64.b64encode(gzip.compress(data, 9, mtime=0)).decode()


def round_up(top: float) -> float:
    return max(float(f"{top * 1.001:.5g}"), 1e-3)


def coded(values: np.ndarray, scale: str, high: float | None) -> dict:
    """uint8: 0 is solid, 1 to 255 run from 0 to high."""
    if high is None:
        high = round_up(np.nanmax(values))
    kept = np.clip(np.nan_to_num(values), 0, high)
    at = np.log1p(kept) / np.log1p(high) if scale == "log" else kept / high
    code = np.where(np.isnan(values), 0, 1 + np.round(at * 254)).astype(np.uint8)
    return {"lo": 0, "hi": high, "scale": scale, "d": packed(code.tobytes())}


def coded_frames(frames: list, scale: str, high: float | None) -> dict:
    """`coded` with one array per frame, all on one scale."""
    if high is None:
        high = round_up(max((float(np.nanmax(f)) for f in frames if not np.isnan(f).all()), default=0.0))
    return coded(frames[0][:0], scale, high) | {"d": [coded(f, scale, high)["d"] for f in frames]}


def triangles(path, shift_mm: float = 0.0) -> np.ndarray:
    found = np.asarray(trimesh.load(path, process=False, force="mesh").triangles, dtype=float)
    return found + [0, 0, shift_mm]


def stl_bytes(tris: np.ndarray) -> bytes:
    out = np.zeros(len(tris), np.dtype([("normal", "<f4", 3), ("v", "<f4", (3, 3)), ("attribute", "<u2")]))
    out["v"] = tris
    return bytes(80) + len(tris).to_bytes(4, "little") + out.tobytes()


def section(tris: np.ndarray, y0: float = 0.0137) -> list[list[float]]:
    """Closed outlines of the cut at y0, as [x, z, x, z, ...]. Just off the axis, so the cut misses the vertices there."""
    y = tris[:, :, 1] - y0
    links: dict[tuple, list[tuple]] = {}
    for tri, side in zip(tris[(y.min(1) < 0) & (y.max(1) >= 0)], y[(y.min(1) < 0) & (y.max(1) >= 0)]):
        ends = []
        for i in range(3):
            j = (i + 1) % 3
            if (side[i] < 0) != (side[j] < 0):
                at = tri[i] + (tri[j] - tri[i]) * side[i] / (side[i] - side[j])
                ends.append((round(float(at[0]), 3) + 0.0, round(float(at[2]), 3) + 0.0))
        if len(ends) == 2 and ends[0] != ends[1]:
            links.setdefault(ends[0], []).append(ends[1])
            links.setdefault(ends[1], []).append(ends[0])
    loops = []
    for first in links:
        while links[first]:
            loop, at = [first], first
            while links[at]:
                after = links[at].pop()
                links[after].remove(at)
                if after == first:
                    break
                loop.append(after)
                at = after
            if len(loop) > 2:
                loops.append([v for point in loop for v in point])
    return loops


def solid_grid(tris: np.ndarray, low: np.ndarray, high: np.ndarray, cell: float) -> np.ndarray:
    """True at the points low + cell * (i, j, k) that are inside the part, by counting surfaces crossed along z."""
    size = np.ceil((high - low) / cell).astype(int) + 1
    # Off the round numbers parts are drawn with, so no line runs along an edge.
    x0, y0 = low[:2] + (0.0137, 0.0071)
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    first = np.maximum(np.ceil((tris[:, :, :2].min(1) - (x0, y0)) / cell).astype(int), 0)
    count = np.maximum(np.minimum(np.floor((tris[:, :, :2].max(1) - (x0, y0)) / cell).astype(int), size[:2] - 1) - first + 1, 0)
    count[np.abs(area) < 1e-12] = 0
    total = count.prod(1)
    t = np.repeat(np.arange(len(tris)), total)
    step = np.arange(len(t)) - np.repeat(np.cumsum(total) - total, total)
    i, j = first[t, 0] + step // np.maximum(count[t, 1], 1), first[t, 1] + step % np.maximum(count[t, 1], 1)
    x, y = x0 + cell * i, y0 + cell * j
    a, b, c, area = a[t], b[t], c[t], area[t]
    v = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (y - a[:, 1])) / area
    w = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (x - a[:, 0]) * (b[:, 1] - a[:, 1])) / area
    hit = (v >= 0) & (w >= 0) & (v + w <= 1)
    z = (a[:, 2] + v * (b[:, 2] - a[:, 2]) + w * (c[:, 2] - a[:, 2]))[hit]
    k = np.clip(np.ceil((z - low[2]) / cell).astype(int), 0, size[2])
    turns = np.zeros((*size[:2], size[2] + 1), np.int16)
    np.add.at(turns, (i[hit], j[hit], k), np.where(area[hit] < 0, 1, -1))
    return np.cumsum(turns[:, :, :-1], 2) > 0


def _bore_line(boxes: list, z: np.ndarray, names: tuple = ("w", "p")) -> np.ndarray:
    """Values just off the bore's axis, speed along it and pressure unless told otherwise, from the finest box of a mid-plane slice at each z."""
    found, finest = np.full((len(names), len(z)), np.nan), np.full(len(z), np.inf)
    for b in boxes:
        k, i = np.floor((z - b["z0"]) / b["dx"]).astype(int), int(np.floor((0.0005 - b["x0"]) / b["dx"]))
        if not 0 <= i < b["V"].shape[1]:
            continue
        at = np.flatnonzero((k >= 0) & (k < b["V"].shape[0]) & (b["dx"] < finest))
        found[:, at], finest[at] = [b[name][k[at], i] for name in names], b["dx"]
    return found


def flow_reader(run: Run, fields: list):
    """read_field by (time, path), carried back up the barrel to where the bullet starts.

    Older runs saved 3D flow from just behind the can only. The gas behind the bullet is one-dimensional there, so the missing
    stretch follows the last saved row, plus the change along the bore in the mid-plane slices. Before the bullet leaves, the
    gas speeds up evenly from the breech to the bullet's base.
    """
    corner, h, values = read_field(fields[0][1])
    rear = corner[2] + h / 2
    extra = int((rear + run.shift - BARREL_FROM_MM / 1e3) / h) if run.mode == "bullet" else 0
    slices = [f for f in run.files("slice") if f[0] > 0] if extra > 0 else []
    z = rear - h * np.arange(extra, 0, -1)
    lines = [_bore_line(read_slice(path)[1], np.append(z, rear)) for _, path in slices]
    length = run.handoff.get("bullet", {}).get("length_m")
    if not lines or not length or np.isnan(lines).any():
        return lambda t, path: read_field(path)
    breech = run.muzzle - run.geometry["barrel_length_mm"] / 1e3
    p_bore = run.probes.get("p_mid", run.probes["p_breech"])
    clock, base = run.diag["t_s"] - run.exit_time, run.diag["bullet_base_m"]
    pace = np.gradient(base, clock)
    shape = values.shape[2:]
    x, y = (corner[c] + h * (np.arange(n) + 0.5) for c, n in ((0, shape[1]), (1, shape[0])))
    bore = (np.hypot(y[:, None], x) < run.geometry["barrel_bore_mm"] / 2e3) & ~np.isnan(values[3, 0])
    when = np.array([0.0] + [t for t, _ in slices])
    speeds, pressures = (np.array([line[c][:-1] - line[c][-1] for line in lines]) for c in (0, 1))
    pressures = np.vstack([np.zeros(extra), pressures])

    def between(table, t):
        j = int(np.clip(np.searchsorted(when, t), 1, len(when) - 1))
        w = np.clip((t - when[j - 1]) / (when[j] - when[j - 1]), 0, 1)
        return table[j - 1] * (1 - w) + table[j] * w

    def read(t, path):
        corner, h, values = read_field(path)
        edge = np.nanmean(np.where(bore, values[:, 0], np.nan), axis=(1, 2)) if np.any(bore & ~np.isnan(values[3, 0])) else None
        at = np.interp(t, clock, base)
        if at < rear or edge is None:
            # The bullet is in the missing stretch, or covers the last saved row.
            push = np.interp(t, clock, pace)
            behind, ahead = z < at, z > at + length
            w = np.where(behind, push * (z - breech) / (at - breech), np.where(ahead, 0 if edge is None else edge[2], np.nan))
            p_behind = np.interp(t, run.probes["t_s"] - run.exit_time, p_bore)
            p = np.where(behind, p_behind, np.where(ahead, run.ambient_Pa if edge is None else edge[3], np.nan))
        else:
            even = edge[2] * ((z - breech) / (rear - breech) - 1)
            w, p = edge[2] + between(np.vstack([even, speeds]), t), edge[3] + between(pressures, t)
        row = np.full((values.shape[0], extra, *shape), np.nan, values.dtype)
        row[:, :, bore] = 0
        row[2][:, bore], row[3][:, bore] = w[:, None], p[:, None]
        row[:, np.isnan(w)] = np.nan
        return np.array([corner[0], corner[1], corner[2] - extra * h]), h, np.concatenate([row, values], axis=1)

    return read


def lead_in(run: Run, fields: list) -> list:
    """The frames up to the start of the clock: all of them with a bullet, which is still in the barrel then, else the last."""
    before = [f for f in fields if f[0] <= 1e-9]
    return before if run.mode == "bullet" else before[-1:]


def velocity(run: Run, corner: np.ndarray, h: float, values: np.ndarray, can_radius: float | None) -> tuple[dict, np.ndarray]:
    """Where a field's cells are, in mm, and its velocity without the gas beside the can."""
    nz, ny, nx = values.shape[1:]
    reach = (nx - 1) / 2 * h
    if nx != ny or np.abs(corner[:2] + nx / 2 * h).max() > h / 100:
        raise ValueError("the 3D box must be square and centred on the bore")
    speeds = values[:3]
    if can_radius:
        axis = -reach + h * np.arange(nx)
        z = corner[2] + h * (np.arange(nz) + 0.5)
        beside = (np.hypot(axis[:, None], axis) >= can_radius)[None] & (z <= run.exit_z)[:, None, None]
        speeds = np.where(beside, np.nan, speeds)
    return {"n": nx, "nz": nz, "R": round(reach * 1e3, 4), "z0": round((corner[2] + h / 2 + run.shift) * 1e3, 4), "h": round(h * 1e3, 5)}, speeds


def top_speed(frames: list) -> int:
    return max(SPEED_SCALE, int(np.ceil(max(np.nanmax(np.abs(f)) for f in frames))))


def coded_speed(frame: np.ndarray, top: int) -> str:
    code = np.round(np.sign(frame) * np.sqrt(np.abs(frame) / top) * 127)
    return packed(np.where(np.isnan(code), -128, code).astype(np.int8).tobytes())


def shown_frames(run: Run, fields: list) -> list:
    """Every saved frame up to VOLUME_END_MS, from the start of the clock or, with a bullet, the start of the run."""
    last = min(fields, key=lambda f: abs(f[0] * 1e3 - VOLUME_END_MS))[0]
    chosen = [f for f in fields if (run.mode == "bullet" or f[0] >= -1e-9) and f[0] <= last]
    if len(chosen) > MAX_FRAMES:
        chosen = [chosen[i] for i in np.linspace(0, len(chosen) - 1, MAX_FRAMES).round().astype(int)]
    return chosen


def volume(run: Run, fields: list, can_radius: float | None, read=lambda t, path: read_field(path)) -> dict:
    """Velocity on the solver's own grid at the shown frames, with the bullet's last stretch of barrel."""
    chosen, frames = shown_frames(run, fields), []
    for t, path in chosen:
        box, speeds = velocity(run, *read(t, path), can_radius)
        frames.append(speeds)
    top = top_speed(frames)
    return {"times": [round(t * 1e3, 3) + 0.0 for t, _ in chosen], "u": [coded_speed(f, top) for f in frames], "max": top, **box}


def saved_beside(fields: list, kind: str) -> list | None:
    """The files of another kind that go with these 3D fields, or None unless each has one."""
    files = [path.with_name(path.name.replace("field_", f"{kind}_")) for _, path in fields]
    return files if files and all(f.exists() for f in files) else None


def _gas_behind(run: Run, t: float, z: np.ndarray, open_: np.ndarray) -> np.ndarray:
    """Temperature, propellant gas and outside air in the barrel cells that flow_reader adds, from the mid-plane slice nearest in time."""
    boxes, names = read_slice(min(run.files("slice"), key=lambda f: abs(f[0] - t))[1])[1], ("T", "Y", "A")
    # A slice holds stale values where the bullet is.
    line = _bore_line([b | {name: np.where(b["V"] > 0, b[name], np.nan) for name in names} for b in boxes], z, names)
    # The bullet may have moved since the slice, so what it covered there takes the gas next to it.
    line = [np.interp(z, z[good], v[good]) if (good := ~np.isnan(v)).any() else v for v in line]
    return np.where(open_, np.array(line)[:, :, None, None], np.nan)


def _in_can(run: Run, corner: np.ndarray, h: float, shape: tuple) -> np.ndarray:
    """Cells [z, y, x] that reach into the can's inside."""
    low, _, held, _ = can_inside(run)
    held = maximum_filter(held, 2 * round(h * 1e3 / USED_CELL_MM / 2) + 1)
    # Behind the can's rear face is no inside, though a corner beside the barrel can look like it.
    held[:, :, :max(0, round((triangles(run.can_stl)[..., 2].min() - low[2]) / USED_CELL_MM))] = False
    at = [np.rint(((corner[c] + h * (np.arange(n) + 0.5)) * 1e3 - low[c]) / USED_CELL_MM).astype(int) for c, n in enumerate(shape[::-1])]
    there = [(k >= 0) & (k < n) for k, n in zip(at, held.shape)]
    found = held[np.ix_(*(np.clip(k, 0, n - 1) for k, n in zip(at, held.shape)))] & (there[0][:, None, None] & there[1][:, None] & there[2])
    return found.transpose(2, 1, 0)


def volume_gas(run: Run, fields: list, can_radius: float | None, nz: int, read=lambda t, path: read_field(path)) -> dict | None:
    """What the gas is, in the cells and frames of `volume`, which is nz cells long. None for runs that didn't save it."""
    chosen = shown_frames(run, fields)
    files = saved_beside(chosen, "gas")
    if files is None:
        return None
    # Without record.rear the solver couldn't tell the can's own air from the air around it.
    names, inside = ["temperature", "gas"], None
    if can_radius and "record.rear" in run.inputs:
        names.append("outside_air")
    frames: dict[str, list] = {name: [] for name in names}
    for (t, path), file in zip(chosen, files):
        corner, h, values = read_field(file)
        if extra := nz - values.shape[1]:
            corner, _, flow = read(t, path)
            values = np.concatenate([_gas_behind(run, t, corner[2] + h * (np.arange(extra) + 0.5), ~np.isnan(flow[2, :extra])), values[:3]], axis=1)
        _, shown = velocity(run, corner, h, values, can_radius)
        if "outside_air" in names:
            inside = _in_can(run, corner, h, shown.shape[1:]) if inside is None else inside
            shown = np.stack([shown[0], shown[1], np.where(np.isnan(shown[2]), np.nan, shown[2] * inside)])
        for name, one in zip(names, shown):
            # Half precision is plenty for one byte per cell.
            frames[name].append(one.astype(np.float16))
    return {name: coded_frames(of, "linear", None if name == "temperature" else 1) for name, of in frames.items()}


def wall_heat(run: Run, fields: list) -> dict | None:
    """Heat going into the can's walls in kW/m2 at the frames of `volume`, for the cells that hold wall. None for runs that didn't save it."""
    chosen = shown_frames(run, fields)
    files = saved_beside(chosen, "wall") if run.can_stl else None
    if files is None:
        return None
    walls = [read_wall(f) for f in files]
    corner, h = walls[0][:2]
    size = 1 + max(int(place.max(initial=0)) for _, _, place, _ in walls)
    numbers = [np.ravel_multi_index(place[::-1].astype(int), (size,) * 3) for _, _, place, _ in walls]
    cells = np.unique(np.concatenate(numbers))
    if not len(cells):
        return None
    frames = []
    for at, (*_, flux) in zip(numbers, walls):
        frames.append(np.full(len(cells), np.nan))
        frames[-1][np.searchsorted(cells, at)] = flux / 1e3
    first = corner + h / 2 + [0, 0, run.shift]
    place = np.stack(np.unravel_index(cells, (size,) * 3)[::-1]).astype("<i2")
    return {"n": len(cells), "h": round(h * 1e3, 5), **{f"{c}0": round(v * 1e3, 4) for c, v in zip("xyz", first)}, "cells": packed(place.tobytes()),
            "times": [round(t * 1e3, 3) + 0.0 for t, _ in chosen], **coded_frames(frames, "log", None)}


def on_cut(values: np.ndarray) -> np.ndarray:
    """Pressure on y = 0 as [x, z]."""
    # y = 0 is a cell face, so average the two rows beside it where both hold gas.
    a, b = values[3, :, (values.shape[2] - 1) // 2], values[3, :, values.shape[2] // 2]
    return np.where(np.isnan(a), b, np.where(np.isnan(b), a, (a + b) / 2)).T


def mid_plane(run: Run, fields: list, read=lambda t, path: read_field(path)) -> dict:
    """Gauge pressure as [time, x, z] on y = 0, up to the end of the section view."""
    kept = lead_in(run, fields) + [f for f in fields if 1e-9 < f[0] <= SECTION_END_MS / 1e3 + 1e-5]
    if len(kept) < 2:
        raise ValueError(f"{run.path}: fewer than two 3D field files in the first {SECTION_END_MS:g} ms")
    planes = []
    for t, path in kept:
        corner, h, values = read(t, path)
        planes.append(on_cut(values))
    p = np.stack(planes)
    return {"t": np.array([t for t, _ in kept]), "x0": corner[0] + h / 2, "z0": corner[2] + h / 2, "h": h, "p": p - run.ambient_Pa}


def pressure_section(plane: dict, shift: float) -> dict:
    kpa, gas = np.nan_to_num(plane["p"] / 1e3), ~np.isnan(plane["p"])
    # Cells behind thin walls take their neighbours' value so the picture can be smoothed; the part is drawn on top.
    for _ in range(3):
        total, count = np.zeros_like(kpa), np.zeros(kpa.shape, int)
        for axis, step in ((1, 1), (1, -1), (2, 1), (2, -1)):
            near = np.roll(gas, step, axis)
            total += np.roll(kpa, step, axis) * near
            count += near
        new = ~gas & (count > 0)
        kpa[new] = total[new] / count[new]
        gas |= new
    code = np.sign(kpa) * np.log10(1 + np.abs(kpa)) / np.log10(1 + SECTION_TOP_KPA) * 127
    _, nx, nz = kpa.shape
    return {"nx": nx, "nz": nz, "x0": round(plane["x0"] * 1e3, 4), "z0": round((plane["z0"] + shift) * 1e3, 4),
            "h": round(plane["h"] * 1e3, 5), "times": [round(t * 1e3, 3) for t in plane["t"].tolist()],
            "p": packed(np.clip(np.round(code), -127, 127).astype(np.int8).tobytes())}


class Tracer:
    """The saved 3D flow, read at any place and time between its frames, and the walls that paths slide along. Lengths in m, times in s."""

    def __init__(self, run: Run, kept: list, reader, wide: list = ()):
        self.t, read = np.array([f[0] for f in kept]), [reader(t, path) for t, path in kept]
        self.near = self._grid(read)
        # The plume beyond the detailed box, for runs that saved it.
        beyond = {t: path for t, path in wide}
        self.outer = self._grid([read_field(beyond[t]) for t, _ in kept]) if wide and all(t in beyond for t, _ in kept) else None
        self.shift = run.shift
        _, gas, first, h = self.near
        self.low, self.cell = first - h / 2, WALL_CELL_MM / 1e3
        high = self.low + h * np.array(gas.shape[1:])
        self.wall = np.any([solid_grid(triangles(p), self.low * 1e3, high * 1e3, WALL_CELL_MM) for p in part_files(run)], axis=0)

    @staticmethod
    def _grid(read):
        # [component, time, x, y, z]
        flow = np.stack([values[:3] for *_, values in read], 1).transpose(0, 1, 4, 3, 2)
        return np.nan_to_num(flow), ~np.isnan(flow[0]), np.asarray(read[0][0]) + read[0][1] / 2, read[0][1]

    def in_wall(self, at):
        return self.wall[tuple(np.clip(np.rint((at - self.low[:, None]) / self.cell).astype(int), 0, np.array(self.wall.shape)[:, None] - 1))]

    @staticmethod
    def within(of, at):
        _, gas, first, h = of
        return np.all((at >= (first - h / 2)[:, None]) & (at <= (first - h / 2 + h * np.array(gas.shape[1:]))[:, None]), axis=0)

    def inside(self, at):
        return np.any([self.within(g, at) for g in (self.near, self.outer) if g], axis=0) & (np.abs(at[2] + self.shift) < 0.32)

    def velocity(self, at, when):
        total = self._blend(self.near, at, when)
        out = ~self.within(self.near, at)
        if self.outer and out.any():
            total[:, out] = self._blend(self.outer, at[:, out], when[out])
        return total

    def _blend(self, of, at, when):
        flow, gas, first, h = of
        spot = np.vstack([np.interp(when, self.t, np.arange(len(self.t))), (at - first[:, None]) / h])
        spot = np.clip(spot, 0, np.array(gas.shape)[:, None] - 1.001)
        whole = spot.astype(int)
        part = spot - whole
        total, weight = np.zeros((3, at.shape[1])), np.zeros(at.shape[1])
        for corner in np.ndindex(2, 2, 2, 2):
            near = tuple(i + c for i, c in zip(whole, corner))
            w = gas[near] * np.prod([v if c else 1 - v for v, c in zip(part, corner)], axis=0)
            total += flow[(slice(None), *near)] * w
            weight += w
        return total / np.maximum(weight, 1e-6)

    def _go(self, at, move):
        """As far along the move as there is no wall, and what is left of the move."""
        steps = int(np.ceil(np.linalg.norm(move, axis=0).max() / self.cell)) + 1
        free, part = np.ones(at.shape[1], bool), np.zeros(at.shape[1])
        for k in range(1, steps + 1):
            free &= ~self.in_wall(at + move * k / steps)
            part[free] = k / steps
        return at + move * part, move * (1 - part)

    def _slide(self, at, move):
        at, left = self._go(at, move)
        b = np.flatnonzero(np.any(left != 0, axis=0))
        if len(b):
            reach = 2 * self.cell * np.eye(3)
            out = np.stack([self.in_wall(at[:, b] - e[:, None]).astype(float) - self.in_wall(at[:, b] + e[:, None]) for e in reach])
            out /= np.maximum(np.linalg.norm(out, axis=0), 1e-9)
            at[:, b], _ = self._go(at[:, b], left[:, b] - np.minimum((left[:, b] * out).sum(0), 0) * out)
        return at

    def step(self, at, when, now, dt):
        """Where the gas at `at`, moving at `now`, is `dt` later, or earlier when dt is negative."""
        return self._slide(at, dt * self.velocity(at + now * dt / 2, when + dt / 2))

    def follow(self, at, start, end: float, life, dt: float = PATH_STEP) -> tuple[np.ndarray, np.ndarray]:
        """Points in each path, and the rows of all of them, path after path: x and z in m, time in s, speed in m/s, y in m."""
        at, when, last, alive = at.copy(), start.copy(), np.full(at.shape, 9.0), self.inside(at) & ~self.in_wall(at)
        owner, rows = [], []
        while alive.any():
            a = np.flatnonzero(alive)
            now = self.velocity(at[:, a], when[a])
            far = np.linalg.norm(at[:, a] - last[:, a], axis=0) > PATH_SPACING
            b = a[far]
            owner.append(b)
            rows.append(np.stack([at[0, b], at[2, b], when[b], np.linalg.norm(now[:, far], axis=0), at[1, b]], 1))
            last[:, b] = at[:, b]
            at[:, a] = self.step(at[:, a], when[a], now, dt)
            when[a] += dt
            alive[a] = self.inside(at[:, a]) & (when[a] < end) & (when[a] - start[a] < life[a])
        if not owner:
            return np.zeros(len(start), int), np.zeros((0, 5))
        owner, rows = np.concatenate(owner), np.concatenate(rows)
        return np.bincount(owner, minlength=len(start)), rows[np.argsort(owner, kind="stable")]


def part_files(run: Run) -> list:
    return [run.path / "geometry/barrel.stl", *([run.can_stl] if run.can_stl else [])]


def path_rows(counts: np.ndarray, rows: np.ndarray, keep: np.ndarray, shift: float, t_unit_ms: float = PATH_T_MS) -> dict:
    """The kept paths as int16: x and z in 0.01 mm, t in t_unit_ms, speed in 0.05 m/s, y in 0.01 mm."""
    rows = rows[np.repeat(keep, counts)]
    code = np.stack([rows[:, 0] * 1e5, (rows[:, 1] + shift) * 1e5, rows[:, 2] * round(1e3 / t_unit_ms), rows[:, 3] * 20, rows[:, 4] * 1e5], 1)
    return {"n": counts[keep].tolist(), "d": packed(np.clip(np.round(code), -32000, 32000).astype("<i2").tobytes())}


def gas_paths(run: Run, fields: list, seeds: int = SEEDS, reader=lambda t, path: read_field(path), wide: list = ()) -> dict:
    """Follow gas through the changing 3D flow, as path_rows."""
    kept = lead_in(run, fields) + [f for f in fields if 1e-9 < f[0] <= SECTION_END_MS / 1e3 + 1e-5]
    tracer = Tracer(run, kept, reader, wide)
    (flow, gas, first, h), outer, t = tracer.near, tracer.outer, tracer.t
    size, end = gas.shape, min(t[-1], SECTION_END_MS / 1e3)
    rng = np.random.default_rng(4)
    # Half the seeds come up the bore over time, half start where gas already moves.
    n = seeds // 2
    r, turn = 0.93 * run.geometry["barrel_bore_mm"] / 2e3 * np.sqrt(rng.random(n)), 2 * np.pi * rng.random(n)
    at = np.stack([r * np.cos(turn), r * np.sin(turn), np.full(n, first[2] + h)])
    start = np.sort(t[0] + rng.random(n) ** 1.35 * (end * 0.92 - t[0]))
    i = (rng.random(400 * n) ** 1.3 * size[0] * 0.95).astype(int)
    spots = np.stack([rng.integers(0, m, len(i)) for m in size[1:]])
    speed = np.linalg.norm(flow[(slice(None), i, *spots)], axis=0) * ~tracer.in_wall(first[:, None] + h * spots)
    moving = np.flatnonzero((rng.random(len(i)) < np.clip((speed - 12) / 90, 0, 1)))[:seeds - n]
    at = np.hstack([at, first[:, None] + h * spots[:, moving]])
    start = np.r_[start, t[i[moving]]]
    if outer:
        moves, _, corner, wide_h = outer
        i = (rng.random(400 * n) ** 1.3 * size[0] * 0.95).astype(int)
        spots = np.stack([rng.integers(0, m, len(i)) for m in moves.shape[2:]])
        places = corner[:, None] + wide_h * spots
        speed = np.linalg.norm(moves[(slice(None), i, *spots)], axis=0) * ~tracer.within(tracer.near, places)
        moving = np.flatnonzero(rng.random(len(i)) < np.clip((speed - 12) / 90, 0, 1))[:seeds // 3]
        at, start = np.hstack([at, places[:, moving]]), np.r_[start, t[i[moving]]]
    counts, rows = tracer.follow(at, start, end, np.where(np.arange(len(start)) < n, 0.0011, 0.0005))
    return path_rows(counts, rows, counts >= MIN_POINTS, run.shift)


def can_inside(run: Run) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Where the can's inside is, on a grid of USED_CELL_MM: its first point in mm, the metal, the inside, and the inside well clear of any opening.

    A ball too big for the openings is rolled over the outside, and what it can't reach is inside. Unlike volume_used's slices, that
    also closes openings in the side.
    """
    can, cell = triangles(run.can_stl), USED_CELL_MM
    ball = max(OPENING_MM, run.geometry["bore_mm"] + 3) / 2
    low, high = can.min((0, 1)) - ball - 2, can.max((0, 1)) + ball + 2
    solid = np.any([solid_grid(triangles(p), low, high, cell) for p in part_files(run)], axis=0)
    # Where the ball's centre can get to from the outside; a chamber may have room for it too, but no way in.
    shut_out = binary_fill_holes(distance_transform_edt(~solid) * cell <= ball)
    inside = (distance_transform_edt(shut_out) * cell > ball) & ~solid
    near = binary_dilation(~inside & ~solid, np.ones((3, 3, 3)), round(DEEP_MM / cell), mask=~solid)
    return low, solid, inside, inside & ~near


def air_paths(run: Run, fields: list, reader=lambda t, path: read_field(path), wide: list = (), seeds: int = AIR_SEEDS) -> dict | None:
    """Follow air that began outside the can and came in: path_rows, whether each came in at the front end, and how many were left out.

    Seeds sit on the surface that closes the can's openings, picked by how much flows in there and then. Each is traced back to the start
    of the run. One that was ever in the can or the barrel is no outside air, and one that comes from beyond the saved flow is left out.
    The rest are followed forward from just before they came in. None when there is no telling the can's inside from the outside.
    """
    low, solid, held, deep = can_inside(run)
    if not deep.any():
        return None
    tracer = Tracer(run, lead_in(run, fields) + [f for f in fields if f[0] > 1e-9], reader, wide)
    t, cell, rng = tracer.t, USED_CELL_MM / 1e3, np.random.default_rng(5)
    out = ~held & ~solid

    def lies_in(mask, at):
        k = np.rint((at * 1e3 - low[:, None]) / USED_CELL_MM).astype(int)
        there = np.all((k >= 0) & (k < np.array(mask.shape)[:, None]), axis=0)
        there[there] = mask[tuple(k[:, there])]
        return there

    def was_in(at):
        bore = (np.hypot(at[0], at[1]) < run.geometry["barrel_bore_mm"] / 2e3) & (at[2] < run.muzzle)
        return lies_in(held, at) | bore

    places, ways = [], []
    for axis in range(3):
        a, b = (tuple(cut if c == axis else slice(None) for c in range(3)) for cut in (slice(None, -1), slice(1, None)))
        for way, faces in ((1, out[a] & held[b]), (-1, held[a] & out[b])):
            spots = np.argwhere(faces).T.astype(float)
            # A quarter cell to the outside of the face.
            spots[axis] += 0.5 - 0.25 * way
            places.append(low[:, None] / 1e3 + cell * spots)
            ways.append(way * np.repeat(np.eye(3)[:, [axis]], spots.shape[1], 1))
    places, ways = np.hstack(places), np.hstack(ways)
    inflow = np.array([np.maximum((tracer.velocity(places, np.full(places.shape[1], when)) * ways).sum(0), 0) for when in t])
    # Each frame stands for half the time to its neighbours, and a seed starts anywhere in that time.
    edges = np.r_[t[0], (t[1:] + t[:-1]) / 2, t[-1]]
    total = np.cumsum(inflow * np.diff(edges)[:, None])
    nothing = {"n": [], "d": packed(b""), "t_unit_ms": AIR_T_MS, "front": [], "left_out": 0}
    if total[-1] <= 0:
        return nothing
    frame, face = np.unravel_index(np.searchsorted(total, rng.random(seeds) * total[-1], side="right"), inflow.shape)
    entry = edges[frame] + rng.random(seeds) * np.diff(edges)[frame]

    at, when, gone = places[:, face], entry.copy(), np.zeros(seeds)
    began, start = at.copy(), entry.copy()
    front = at[2] > run.exit_z - FRONT_MM / 1e3
    settled, lost = np.zeros(seeds, bool), np.zeros(seeds, bool)
    a = np.flatnonzero(~was_in(at) & ~tracer.in_wall(at))
    while len(a):
        dt = np.minimum(AIR_STEP, when[a] - t[0])
        before = at[:, a]
        at[:, a] = tracer.step(before, when[a], tracer.velocity(before, when[a]), -dt)
        when[a] -= dt
        gone[a] += np.linalg.norm(at[:, a] - before, axis=0)
        close = a[gone[a] <= APPROACH]
        began[:, close], start[close] = at[:, close], when[close]
        inside, there = was_in(at[:, a]), tracer.inside(at[:, a])
        lost[a[~there]] = True
        settled[a[there & ~inside & (when[a] <= t[0] + 1e-12)]] = True
        a = a[there & ~inside & (when[a] > t[0] + 1e-12)]

    found = np.flatnonzero(settled | lost)
    if not len(found):
        return nothing
    counts, rows = tracer.follow(began[:, found], start[found], t[-1], entry[found] - start[found] + AIR_LIFE, AIR_STEP)
    owner = np.repeat(np.arange(len(found)), counts)
    came_in = np.bincount(owner[lies_in(deep, rows[:, [0, 4, 1]].T)], minlength=len(found)) > 0
    came_in &= counts >= MIN_POINTS
    # The seeds are in random order, so the first ones are a fair pick.
    keep = came_in & settled[found]
    keep &= np.cumsum(keep) <= AIR_PATHS
    return path_rows(counts, rows, keep, run.shift, AIR_T_MS) | {
        "t_unit_ms": AIR_T_MS, "front": front[found][keep].astype(int).tolist(), "left_out": int((came_in & lost[found]).sum())}


def can_peak(run: Run, fields: list, can_radius: float) -> dict | None:
    """Highest absolute pressure between the muzzle and the exit in any 3D frame, and where and when."""
    best = None
    for t, path in fields:
        corner, h, values = read_field(path)
        x, y, z = (c + h * (np.arange(n) + 0.5) for c, n in zip(corner, values.shape[:0:-1]))
        inside = (np.hypot(y[:, None], x) < can_radius)[None] & ((z > run.muzzle) & (z < run.exit_z))[:, None, None]
        p = np.where(inside & ~np.isnan(values[3]), values[3], -np.inf)
        at = np.unravel_index(np.argmax(p), p.shape)
        if np.isfinite(p[at]) and (best is None or p[at] > best["Pa"]):
            best = {"Pa": float(p[at]), "t": t, "z": float(z[at[0]])}
    return best


def volume_used(run: Run, fields: list) -> float | None:
    """Share of the space inside the can that reaches half the blast chamber's highest pressure, or None without its record."""
    path = run.path / "out/chambers.csv"
    if run.can_stl is None or not path.exists():
        return None
    chambers = read_csv(path)
    first = next(k for k in chambers if k.startswith("p_"))
    # The 3D frames are further apart than the record, so both peaks come from the same moments.
    level = max(np.interp([t + run.exit_time for t, _ in fields], chambers["t_s"], chambers[first])) - run.ambient_Pa
    top = None
    for _, file in fields:
        corner, h, values = read_field(file)
        top = values[3] if top is None else np.fmax(top, values[3])
    low, size = corner * 1e3 + USED_CELL_MM / 2, np.array(top.shape[::-1]) * h * 1e3
    solid = solid_grid(triangles(run.can_stl), low, low + size - USED_CELL_MM - 1e-6, USED_CELL_MM)
    z = low[2] + USED_CELL_MM * np.arange(solid.shape[2])
    # Openings in the shell face forward or back, so in a slice across the bore the inside is what metal surrounds.
    inside = np.stack([binary_fill_holes(solid[:, :, k]) for k in range(len(z))], 2) & ~solid & (z > run.muzzle * 1e3) & (z < run.exit_z * 1e3)
    i, j, k = ((n * USED_CELL_MM / (h * 1e3) + 1e-9).astype(int) for n in np.nonzero(inside))
    peak = top[k, j, i] - run.ambient_Pa
    peak = peak[~np.isnan(peak)]
    return round(float((peak >= level / 2).mean()), 3) if len(peak) and level > 0 else None


def flow_data(run: Run) -> tuple[dict, dict | None]:
    """The flow entry for a results file, and the peak in the can."""
    fields = run.files("field")
    if not fields:
        raise FileNotFoundError(f"{run.path}: no 3D field files; run the solver with field.dt set")
    shift = run.shift * 1e3
    barrel = triangles(run.path / "geometry/barrel.stl", shift)
    can = triangles(run.can_stl, shift) if run.can_stl else None
    radius = float(np.hypot(can[..., 0], can[..., 1]).max()) / 1e3 if can is not None else None
    read = flow_reader(run, fields)
    plane = mid_plane(run, fields, read)
    data = {
        "vol": volume(run, fields, radius, read), "sec": pressure_section(plane, run.shift),
        "paths": gas_paths(run, fields, reader=read, wide=run.files("wide")),
        "loops": {"can": section(can) if can is not None else [], "barrel": section(barrel)},
        "barrel": packed(stl_bytes(barrel)),
    }
    if wide := run.files("wide"):
        data["wide"] = volume(run, wide, radius)
    if (gas := volume_gas(run, fields, radius, data["vol"]["nz"], read)) is not None:
        data["vol"]["gas"] = gas
    if (heat := wall_heat(run, fields)) is not None:
        data["wall_heat"] = heat
    if can is not None:
        data["can"] = packed(stl_bytes(can))
        if (air := air_paths(run, fields, read, run.files("wide"))) is not None:
            data["air_paths"] = air
    return data, can_peak(run, fields, radius) if radius else None
