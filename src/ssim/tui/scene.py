"""What the viewer draws, read from a .gcsim file or a run folder. Lengths in mm, times in ms after the bullet leaves the barrel."""

import base64
import gzip
import json
import zipfile
from collections import OrderedDict
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np

from ssim.results import flow, plane, score
from ssim.results.live import live_data
from ssim.results.run import Run, read_slice, read_time
from ssim.tui import charts
from ssim.tui.charts import Chart

AIR_K, AIR_DENSITY = 293.0, 1.2
# Name: label, title, unit, and the value of still outside air, which is drawn clear.
FIELDS = {
    "pressure": ("Pressure", "Pressure above outside air", "kPa", 0.0),
    "temperature": ("Temperature", "Gas temperature", "K", AIR_K),
    "density": ("Density", "Gas density", "kg/m³", AIR_DENSITY),
    "mach": ("Mach", "Mach number", "", 0.0),
    "speed": ("Speed", "Gas speed", "m/s", 0.0),
    "gas": ("Propellant gas", "Share of propellant gas", "%", 0.0),
    "outside_air": ("Outside air", "Share of outside air", "%", 0.0),
    "schlieren": ("Schlieren", "How sharply density changes", "", 0.0),
}
# A folder's slices are laid on cells of this size, and its plume is shown this far to the sides and ahead.
CELL_MM, SIDE_MM, AHEAD_MM = 0.5, 60, 150
# Until the bullet has left, a run that is going has no time 0.
NO_BULLET_YET = "before"


def unpack(text: str, kind=np.uint8) -> np.ndarray:
    return np.frombuffer(gzip.decompress(base64.b64decode(text)), kind)


@dataclass
class Scale:
    """A field's code is 1 to 255 along this, with 0 for no gas."""
    hi: float
    log: bool = False

    def value(self, x):
        return (self.hi + 1) ** x - 1 if self.log else self.hi * x

    def place(self, value):
        value = np.clip(np.nan_to_num(value), 0, self.hi)
        return np.log1p(value) / np.log1p(self.hi) if self.log else value / self.hi

    def code(self, value: np.ndarray) -> np.ndarray:
        return np.where(np.isnan(value), 0, 1 + np.round(self.place(value) * 254)).astype(np.uint8)


@dataclass
class Layer:
    """One grid on the cut, over time. `frame(n)` gives its codes as [x, z]; x0 and z0 are the grid's corner."""
    times: np.ndarray
    x0: float
    z0: float
    h: float
    frame: Callable[[int], np.ndarray]

    def at(self, ms: float) -> int:
        return int(np.abs(self.times - ms).argmin())


@dataclass
class Gas:
    scale: Scale
    # Coarse first, so finer ones go on top.
    layers: list[Layer]


@dataclass
class Paths:
    """Streamlines one after another: rows of time, x, y, z and speed, and where each path starts"""
    rows: np.ndarray
    starts: np.ndarray

    def at(self, ms: float) -> tuple[np.ndarray, np.ndarray]:
        """Where the bits of gas that move at this moment are, [n, xyz], and their speed"""
        t, ends = self.rows[:, 0], np.append(self.starts[1:], len(self.rows))
        # Times rise within a path, so adding the path's number keeps them all in order.
        span = float(t.max() - t.min()) + 1
        keys = (t - t.min()) + np.repeat(np.arange(len(self.starts)), ends - self.starts) * span
        i = np.searchsorted(keys, ms - t.min() + np.arange(len(self.starts)) * span, "right") - 1
        on = (i >= self.starts) & (i < ends - 1)
        i = i[on]
        share = ((ms - t[i]) / np.maximum(t[i + 1] - t[i], 1e-9))[:, None]
        now = self.rows[i] * (1 - share) + self.rows[i + 1] * share
        return now[:, 1:4], now[:, 4]


@dataclass
class Scene:
    name: str
    can: np.ndarray | None
    barrel: np.ndarray
    can_loops: list
    barrel_loops: list
    fields: list[str]
    gas: Callable[[str], Gas]
    times: np.ndarray
    muzzle: float
    front: float
    # Time and z of the bullet's base, and its outline as (distance from the base, radius).
    bullet: tuple[np.ndarray, np.ndarray] | None = None
    outline: np.ndarray | None = None
    paths: Paths | None = None
    # Headline first. Each is a label, the can's figure, the bare muzzle's or None when it has none, and the group it is in.
    figures: list[tuple[str, str, str | None, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # From results/score.py, when there is a bare run to compare with
    score: dict | None = None
    # When these times don't start with the bullet leaving
    clock: str = ""
    charts: list[Chart] = field(default_factory=list)
    # The same shot without the can
    bare: "Scene | None" = None
    # For a bare muzzle, so the picture stays where it was with the can
    framed_as: "Scene | None" = None

    @property
    def choices(self) -> list[str]:
        """What can be shown, by name"""
        return [*self.fields, *(["particles"] if self.paths else [])]

    @property
    def radius(self) -> float:
        if self.framed_as:
            return self.framed_as.radius
        part = self.can if self.can is not None and len(self.can) else self.barrel
        return float(np.hypot(part[..., 0], part[..., 1]).max())

    @property
    def rear(self) -> float:
        if self.framed_as:
            return self.framed_as.rear
        return float(self.can[..., 2].min()) if self.can is not None and len(self.can) else self.muzzle - 40

    def base(self, ms: float) -> float | None:
        return None if self.bullet is None else float(np.interp(ms, *self.bullet))

    def where(self, ms: float) -> str:
        """Where the bullet is, in words"""
        base = self.base(ms)
        if base is None:
            return "No bullet in this run"
        if base < self.muzzle:
            return "Bullet in the barrel"
        return "Bullet in the can" if self.can is not None and base < self.front else "Bullet is out"


def _triangles(data: bytes) -> np.ndarray:
    """From a binary STL"""
    n = int.from_bytes(data[80:84], "little")
    rows = np.frombuffer(data, np.dtype([("normal", "<f4", 3), ("v", "<f4", (3, 3)), ("attribute", "<u2")]), n, 84)
    return rows["v"].astype(float)


# --- results files ----------------------------------------------------------------------------------------------------

def _packed_layer(grid: dict, codes: Callable[[], np.ndarray]) -> Layer:
    found: list[np.ndarray] = []

    def frame(n: int) -> np.ndarray:
        if not found:
            found.append(codes())
        return found[0][n]

    return Layer(np.array(grid["times"], float), grid["x0"] - grid["h"] / 2, grid["z0"] - grid["h"] / 2, grid["h"], frame)


def _plane_gas(data: dict, name: str) -> Gas:
    layers, scale = [], None
    for key in ("planeWide", "plane"):
        grid = data.get(key)
        if grid and name in grid["fields"]:
            one = grid["fields"][name]
            scale = Scale(one["hi"], one["scale"] == "log")
            layers.append(_packed_layer(grid, lambda d=one["d"], g=grid: unpack(d).reshape(-1, g["nx"], g["nz"])))
    return Gas(scale, layers)


def _old_gas(data: dict, name: str) -> Gas:
    """From the coarser fields that every file has, for files without a mid-plane"""
    if name == "pressure":
        grid = data["sec"]
        return Gas(Scale(flow.SECTION_TOP_KPA, True), [_packed_layer(grid, lambda: (1 + np.maximum(unpack(grid["p"], np.int8), 0) * 2).astype(np.uint8).reshape(-1, grid["nx"], grid["nz"]))])
    vol = data["vol"]
    n, nz, top = vol["n"], vol["nz"], vol["max"]
    scale = Scale(top)

    def frame(i: int) -> np.ndarray:
        u = unpack(vol["u"][i], np.int8).reshape(3, nz, n, n)[:, :, n // 2, :].astype(float)
        speed = np.where(u[0] == -128, np.nan, np.sqrt((((u / 127) ** 2 * top) ** 2).sum(0)))
        return scale.code(speed).T

    grid = {"times": vol["times"], "x0": -vol["R"], "z0": vol["z0"], "h": vol["h"]}
    return Gas(scale, [Layer(np.array(grid["times"], float), grid["x0"] - grid["h"] / 2, grid["z0"] - grid["h"] / 2, grid["h"], frame)])


def _paths(data: dict) -> Paths | None:
    told = data.get("paths")
    if not told or not told["n"]:
        return None
    rows = unpack(told["d"], "<i2").reshape(-1, 5) * np.array([0.01, 0.01, 1e-4, 0.05, 0.01])
    return Paths(rows[:, [2, 0, 4, 1, 3]], np.cumsum([0, *told["n"][:-1]]))


NO_FIGURE = "–"


def figures(results: dict) -> list[tuple[str, str, str | None, str]]:
    """What a file has no figure for gets a dash, so a hole never looks like a zero."""
    can, bare = results["can"], results.get("bare") or {}

    def say(sample: dict, key: str, how: str = "{}") -> str:
        value = sample.get(key)
        return NO_FIGURE if value in (None, "") else how.format(value)

    def both(label: str, key: str, how: str = "{}") -> tuple:
        return label, say(can, key, how), say(bare, key, how)

    quieter, loud, shot, inside = "Quieter than bare", "Peak level, dB(A)", "The shot", "In the can"
    return [
        ("At the exit", say(can, "front_dB"), None, quieter),
        ("To the side", say(can, "side_dB"), None, quieter),
        ("In front", say(can, "in_front_dB"), None, quieter),
        (*both("At 1 m", "spl_1m_dBA", "{:.1f}"), loud),
        (*both("At the ear", "spl_ear_dBA", "{:.1f}"), loud),
        (*both("Bullet, m/s", "speed_m_s", "{:.0f}"), shot),
        (*both("Push on the bolt", "push"), shot),
        (*both("Gas at the exit", "exit"), shot),
        ("Highest pressure", say(can, "peak"), None, inside),
        ("Gas comes out at", say(can, "gas_exit_ms", "{:.2f} ms"), None, inside),
        ("Heat from one shot", say(can.get("heat") or {}, "total_J", "{:.0f} J"), None, inside),
    ]


def _outline(cartridge_id: str | None, grains: float | None) -> np.ndarray | None:
    """The bullet's shape from data/. A results file only says its caliber and weight."""
    from ssim.ballistics.data import load_cartridge
    from ssim.results.pack import GRAIN_KG

    if not cartridge_id:
        return None
    bullets = [load.bullet for load in load_cartridge(cartridge_id).loads.values()]
    nearest = min(bullets, key=lambda b: abs(b.mass_kg / GRAIN_KG - grains)) if grains else bullets[0]
    return np.array(nearest.outline(10)) * 1e3


def _setup_outline(setup: dict) -> np.ndarray | None:
    from ssim.results.pack import CALIBERS

    weight = (setup.get("load") or "").split(" ")[0]
    return _outline(next((k for k, v in CALIBERS.items() if v[0] == setup.get("cal")), None), float(weight) if weight.isdigit() else None)


def _gas_of(data: dict) -> tuple[list[str], Callable[[str], Gas]]:
    """A flow's fields, and what unpacks one"""
    has_plane = "plane" in data
    fields = [f for f in FIELDS if f in data["plane"]["fields"]] if has_plane else ["pressure", "speed"]
    made: dict[str, Gas] = {}

    def gas(name: str) -> Gas:
        # Only the field on show stays unpacked, and where the gas is, which most of them need: a fine one takes a lot of memory.
        if name not in made:
            for old in made.keys() - {"gas"} if name != "gas" else ():
                del made[old]
            made[name] = _plane_gas(data, name) if has_plane else _old_gas(data, name)
        return made[name]

    return fields, gas


def _bore(data: dict) -> charts.Bore:
    """Pressure along the axis, from the finest cut a flow has"""
    gas = _plane_gas(data, "pressure") if "plane" in data else _old_gas(data, "pressure")
    layer = gas.layers[-1]
    found = []
    for n in range(len(layer.times)):
        codes = layer.frame(n)
        middle = min(max(round(-layer.x0 / layer.h), 1), len(codes) - 1)
        found.append(codes[middle - 1:middle + 1].max(0))
    codes = np.stack(found)
    return charts.Bore(layer.times, layer.z0 + layer.h * (np.arange(codes.shape[1]) + 0.5), np.where(codes == 0, np.nan, gas.scale.value((codes - 1.0) / 254)))


def _charts(manifest: dict, read: Callable[[str], dict], can: dict, bare: dict | None) -> list[Chart]:
    """Every chart this file has the figures for. Files differ in what they hold, so each part may be missing."""
    results, found = manifest["results"], []
    sample, marks = results["can"], []
    missing = (KeyError, TypeError, ValueError, AttributeError, IndexError)
    with suppress(*missing):
        motion = manifest["solver"]["bullet"]["can"]
        marks = [(0.0, "Exits barrel"), (float(np.interp(sample["front"], motion["base_mm"], motion["t_ms"])), "Exits can")]
    for make in (lambda: charts.inside(read(results["live"]["can"]), marks),
                 lambda: [charts.along_bore(_bore(can), _bore(bare) if bare else None, sample["muzzle"], sample["front"])],
                 lambda: charts.outside(read(results["pressure"]), marks),
                 lambda: charts.heard(read(results["sound"]) if results.get("sound") else {}, results),
                 lambda: charts.warmed(sample["heat"])):
        with suppress(*missing):
            for one in make():
                found.append(one)
    return found


def from_file(path: Path) -> Scene:
    try:
        with zipfile.ZipFile(path) as z:
            read = lambda name: json.loads(z.read(name))  # noqa: E731
            manifest = read("manifest.json")
            data, bare = read(manifest["results"]["flow"]["can"]), None
            with suppress(KeyError, json.JSONDecodeError):
                bare = read(manifest["results"]["flow"]["bare"])
            drawn = _charts(manifest, read, data, bare)
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as error:
        raise ValueError(f"{path} isn't a results file this can read ({type(error).__name__})") from error

    outline, results = _setup_outline(manifest["setup"]), manifest["results"]

    def scene(which: str, data: dict, can: np.ndarray | None, **more) -> Scene:
        fields, gas = _gas_of(data)
        sample, motion = results[which], manifest["solver"].get("bullet", {}).get(which)
        return Scene(
            manifest["name"], can, _triangles(unpack(data["barrel"]).tobytes()), data["loops"].get("can", []) if can is not None else [], data["loops"]["barrel"],
            fields, gas, np.array((data["plane"] if "plane" in data else data["sec"])["times"], float), sample["muzzle"], results["can"]["front"],
            (np.array(motion["t_ms"]), np.array(motion["base_mm"])) if motion else None, outline if motion else None, _paths(data), **more)

    found = scene("can", data, _triangles(unpack(data["can"]).tobytes()), figures=figures(results), charts=drawn)
    found.score = results.get("score")
    if not found.score or found.score["version"] != score.VERSION:
        found.score = score.score(results, manifest["setup"], score.volume_m3(found.can))
    if bare:
        with suppress(KeyError, TypeError, ValueError):
            found.bare = scene("bare", bare, None, framed_as=found)
    return found


# --- run folders ------------------------------------------------------------------------------------------------------

class Slices:
    """The solver's own mid-plane files, read one at a time as they are asked for"""
    KEPT = 40

    def __init__(self, run: Run, files: list[tuple[float, Path]]) -> None:
        self.run, self.files, self.kept = run, files, OrderedDict()
        half, low, high = SIDE_MM / 1e3, run.muzzle - 0.048, run.exit_z + AHEAD_MM / 1e3
        h = CELL_MM / 1e3
        self.x, self.z = h * (np.arange(-round(half / h), round(half / h)) + 0.5), low + h * (np.arange(round((high - low) / h)) + 0.5)

    def values(self, name: str, n: int) -> np.ndarray:
        out = np.full((1, len(self.x), len(self.z)), np.nan, np.float32)
        plane.lay(self.run, self.files[n][1], [name], [(self.x, self.z)], [out])
        return out[0]

    def gas(self, name: str) -> Gas:
        kind, top = plane.FIELDS[name]
        if top is None:
            some = np.unique(np.linspace(0, len(self.files) - 1, 8).round().astype(int))
            top = flow.round_up(max(float(np.nanmax(self.values(name, n))) for n in some))
        scale = Scale(top, kind == "log")

        def frame(n: int) -> np.ndarray:
            if (name, n) not in self.kept:
                self.kept[name, n] = scale.code(self.values(name, n))
                if len(self.kept) > self.KEPT:
                    self.kept.popitem(last=False)
            return self.kept[name, n]

        h = CELL_MM
        return Gas(scale, [Layer(np.array([t for t, _ in self.files]) * 1e3, self.x[0] * 1e3 - h / 2, (self.z[0] + self.run.shift) * 1e3 - h / 2, h, frame)])


class _Going(Run):
    """A run that may still be going: its clock is the solver's until the bullet has left."""

    @cached_property
    def exit_time(self) -> float:
        try:
            return super().exit_time
        except (ValueError, OSError):
            return 0.0

    def files(self, kind: str) -> list[tuple[float, Path]]:
        # One that was only just opened holds no time yet.
        found = [p for p in self.path.glob(f"out/{kind}_*.bin") if p.stat().st_size > 60]
        return sorted((read_time(p) - self.exit_time, p) for p in found)


def from_folder(folder: Path, newest_only: bool = False, like: Scene | None = None) -> Scene:
    """Straight from the solver's files. There is nothing to compare with a bare muzzle until it is packed. `like` is an earlier look at the same run."""
    run = _Going(folder, has_results=False)
    files = run.files("slice")
    if newest_only:
        # The solver writes straight to the final name, so the last one may be half there.
        files = next(([f] for f in reversed(files) if _whole(f[1])), [])
    if not files:
        raise ValueError(f"{folder.name} has no gas to show yet")
    left = run.exit_time > 0 or run.mode == "kit"
    slices, shift = Slices(run, files), run.shift * 1e3
    made: dict[str, Gas] = {}

    def gas(name: str) -> Gas:
        if name not in made:
            made[name] = slices.gas(name)
        return made[name]

    if like:
        shape = like.can, like.barrel, like.can_loops, like.barrel_loops
    else:
        can, barrel = flow.triangles(run.can_stl, shift) if run.can_stl else None, flow.triangles(run.path / "geometry/barrel.stl", shift)
        shape = can, barrel, flow.section(can) if can is not None else [], flow.section(barrel)
    motion, outline = None, None
    if run.mode == "bullet":
        try:
            motion = (run.diag["t_s"] - run.exit_time) * 1e3, run.diag["bullet_base_m"] * 1e3 + shift
        except (ValueError, OSError, KeyError):
            motion = None
        drawn = run.handoff.get("bullet", {}).get("outline_m")
        outline = np.array(drawn) * 1e3 if drawn else _outline(run.cartridge[0], None)
    live = []
    if not newest_only:
        # The solver may be halfway through a row.
        with suppress(OSError, ValueError, KeyError, IndexError, TypeError):
            live = list(charts.inside(live_data(run) or {}, []))
    return Scene(folder.name, *shape, list(plane.FIELDS), gas,
                 np.array([t for t, _ in files]) * 1e3, (run.muzzle + run.shift) * 1e3, (run.exit_z + run.shift) * 1e3, motion, outline, None, [],
                 ["Not packed yet, so there are no figures to compare"], "" if left else NO_BULLET_YET, live)


def _whole(path: Path) -> bool:
    try:
        read_slice(path)
    except (ValueError, OSError):
        return False
    return True


def load(path: Path) -> Scene:
    path = Path(path).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"{path} not found")
    return from_folder(path) if path.is_dir() else from_file(path)
