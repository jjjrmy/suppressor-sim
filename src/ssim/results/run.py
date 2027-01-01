"""Read a finished solver run folder."""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path

import numpy as np

# Older runs lack A, the share of outside air, and v too if they had no wall friction. Newer ones without it hold NaN in v.
SLICE_FIELDS = ("V", "p", "T", "rho", "u", "w", "Y", "v", "A")
MODES = ("kit", "bullet")


def read_slice(path: Path) -> tuple[float, list[dict]]:
    """Time in s and the mid-plane boxes of every level, arrays as [z, x]."""
    data = Path(path).read_bytes()
    for count in (9, 8, 7):
        boxes = _boxes(data, count)
        if boxes is not None:
            return float(np.frombuffer(data, "<f8", 1)[0]), boxes
    raise ValueError(f"{path}: not a mid-plane file")


def _boxes(data: bytes, count: int) -> list[dict] | None:
    """The boxes if each cell holds `count` values, else None. The file doesn't say how many there are."""
    offset, boxes = 16, []
    while offset < len(data):
        if offset + 44 > len(data):
            return None
        level, i0, i1, k0, k1 = (int(v) for v in np.frombuffer(data, "<i4", 5, offset))
        x_lo, z_lo, dx = np.frombuffer(data, "<f8", 3, offset + 20)
        ni, nk = i1 - i0 + 1, k1 - k0 + 1
        if not (0 <= level < 20 and 0 < ni < 1e5 and 0 < nk < 1e5 and 0 < dx < 10) or offset + 44 + 4 * count * ni * nk > len(data):
            return None
        values = np.frombuffer(data, "<f4", count * ni * nk, offset + 44).reshape(count, nk, ni)
        offset += 44 + values.nbytes
        found = dict(zip(SLICE_FIELDS, values))
        if "v" in found and np.isnan(found["v"]).all():
            del found["v"]
        boxes.append({"level": level, "x0": x_lo + i0 * dx, "z0": z_lo + k0 * dx, "dx": dx, **found})
    return boxes


def read_time(path: Path) -> float:
    with open(path, "rb") as file:
        return float(np.frombuffer(file.read(8), "<f8")[0])


def read_field(path: Path) -> tuple[np.ndarray, float, np.ndarray]:
    """First cell's corner and the cell size in m, and u, v, w, p as [4, z, y, x]; NaN is solid."""
    data = Path(path).read_bytes()
    nx, ny, nz = np.frombuffer(data, "<i4", 3, 16)
    grid, scale = np.frombuffer(data, "<f4", 4, 28).astype(float), np.frombuffer(data, "<f4", 4, 44)
    raw = np.frombuffer(data, "<i2", 4 * int(nx) * int(ny) * int(nz), 60).reshape(4, nz, ny, nx)
    # A box edge on a cell face can round to one cell too many on the far side.
    ny, nx = (n - 1 if n % 2 and abs(grid[c] + (n - 1) / 2 * grid[3]) < grid[3] / 100 else n for c, n in ((1, ny), (0, nx)))
    raw = raw[:, :, :ny, :nx]
    return grid[:3], float(grid[3]), np.where(raw == -32768, np.float32(np.nan), raw * scale[:, None, None, None])


def read_wall(path: Path) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    """First cell's corner and the cell size in m, the cells that hold wall as [i, j, k], and the heat flux into it in W/m2."""
    data = Path(path).read_bytes()
    grid, n = np.frombuffer(data, "<f4", 4, 28).astype(float), int(np.frombuffer(data, "<i4", 1, 44)[0])
    # The wall area of each cell comes first.
    return grid[:3], float(grid[3]), np.frombuffer(data, "<i2", 3 * n, 48 + 8 * n).reshape(3, n), np.frombuffer(data, "<f4", n, 48 + 4 * n)


def read_inputs(path: Path) -> dict[str, list[str]]:
    pairs = (line.split("#")[0].split("=", 1) for line in path.read_text(encoding="utf-8").splitlines())
    return {p[0].strip(): p[1].split() for p in pairs if len(p) == 2}


def read_csv(path: Path) -> dict[str, np.ndarray]:
    lines = path.read_text().splitlines()
    names = lines[0].split(",") if lines else []
    # A stopped run can end in half a line.
    rows = [line.split(",") for line in lines[1:] if line.count(",") == len(names) - 1]
    if not rows:
        raise ValueError(f"{path}: no rows in it")
    table = np.array(rows, dtype=float)
    # A restarted run writes some times twice.
    table = table[np.unique(table[:, names.index("t_s")], return_index=True)[1]]
    return dict(zip(names, table.T))


def _json(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


@dataclass
class Run:
    path: Path
    # A run in progress has inputs but no results yet.
    has_results: bool = True

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        needed = ("case.inputs", "geometry/geometry.json", "geometry/barrel.stl", *(["out/probes.csv"] if self.has_results else []))
        missing = [f for f in needed if not (self.path / f).exists()]
        if missing:
            raise FileNotFoundError(f"{self.path}: not a run folder, missing {', '.join(missing)}")
        self.inputs = read_inputs(self.path / "case.inputs")
        self.geometry = _json(self.path / "geometry/geometry.json")
        self.handoff = _json(self.path / "handoff/handoff.json")
        self.info = _json(self.path / "run.json")
        self.mode = self.info.get("mode") or ("bullet" if self.handoff or "bullet.handoff" in self.inputs else "kit")
        if self.mode not in MODES:
            raise ValueError(f"{self.path}: unknown mode {self.mode!r}")

    @property
    def can_stl(self) -> Path | None:
        path = self.path / "geometry/can.stl"
        return path if path.exists() else None

    @property
    def cartridge(self) -> tuple[str | None, str]:
        """Cartridge and load ids: from the hand-off, else the case, else geometry prep."""
        source, named = self.handoff.get("source", {}), self.geometry.get("cartridge") or {}
        case = {k: self.inputs.get(f"case.{k}", [None])[0] for k in ("cartridge", "load")}
        if case["cartridge"]:
            named = {"id": case["cartridge"], "load": case["load"]}
        return source.get("cartridge_id") or named.get("id"), source.get("load_id") or named.get("load") or ""

    @cached_property
    def probes(self) -> dict[str, np.ndarray]:
        return read_csv(self.path / "out/probes.csv")

    @cached_property
    def diag(self) -> dict[str, np.ndarray]:
        return read_csv(self.path / "out/diag.csv")

    @cached_property
    def ambient_Pa(self) -> float:
        given = self.inputs.get("gas.p_ambient")
        return float(given[0]) if given else self.handoff.get("air", {}).get("p_Pa", 101325.0)

    def gauge(self, probe: str) -> np.ndarray:
        """Pressure above ambient in Pa; NaN while the bullet covers the probe."""
        if f"p_{probe}" not in self.probes:
            raise ValueError(f"{self.path}: probes.csv has no probe {probe}")
        return self.probes[f"p_{probe}"] - self.ambient_Pa

    def files(self, kind: str) -> list[tuple[float, Path]]:
        """Output files with their time in s after the bullet's base leaves the barrel."""
        found = [(read_time(p) - self.exit_time, p) for p in self.path.glob(f"out/{kind}_*.bin")]
        return sorted(found)

    @cached_property
    def exit_time(self) -> float:
        """Solver time when the bullet's base passes the muzzle. A kit run starts there."""
        if self.mode == "kit":
            return 0.0
        t, base = self.diag["t_s"], self.diag["bullet_base_m"]
        ahead = np.flatnonzero(base >= self.muzzle)
        if not len(ahead) or ahead[0] == 0:
            raise ValueError(f"{self.path}: the bullet doesn't leave the barrel during the run")
        i = ahead[0]
        return float(np.interp(self.muzzle, base[i - 1:i + 1], t[i - 1:i + 1]))

    @property
    def muzzle(self) -> float:
        return self.geometry["muzzle_z_mm"] / 1e3

    @property
    def exit_z(self) -> float:
        return self.geometry["front_z_mm"] / 1e3 if self.can_stl else self.muzzle

    @property
    def shift(self) -> float:
        """Added to z so the rear of can.stl, which can include a mount, sits at 0."""
        return max(0.0, -(self.geometry.get("rear_z_mm") or 0.0) / 1e3) if self.can_stl else 0.0

    @property
    def twist_mm(self) -> float | None:
        """How far the bullet travels per turn, minus for left-hand twist. None for runs that didn't turn it."""
        barrel = self.handoff.get("barrel", {})
        if self.inputs.get("bullet.spin", ["0"])[0] != "1" or not barrel.get("twist_m_per_turn"):
            return None
        return round(barrel["twist_m_per_turn"] * 1e3 * (1 if barrel["twist_direction"] == "right" else -1), 2)

    @property
    def precision(self) -> str:
        """`single` or `double`, as the solver was built. A run started by hand has it only in its log, and older runs were all double."""
        log = self.path / "out/log.txt"
        said = re.search(r"^precision: (\w+)", log.read_text(errors="replace"), re.M) if log.exists() else None
        return self.info.get("precision") or (said[1] if said else "double")

    def check_finished(self) -> None:
        log, status = self.path / "out/log.txt", self.info.get("status", "done")
        if log.exists():
            text = log.read_text(errors="replace")
            # A resumed run's log goes on after the part that ran out of time, so only its last part counts.
            *parts, rest = re.split(r"^done:.*$", text, flags=re.M)
            done = parts and "STOPPED EARLY" not in parts[-1] and not re.search(r"^step ", rest, re.M)
        else:
            done = self.probes["t_s"][-1] >= float(self.inputs["run.stop_time"][0]) * (1 - 1e-6)
        if not done or status != "done":
            raise ValueError(f"{self.path}: this run did not finish")

    @property
    def started(self) -> datetime:
        try:
            when = datetime.fromisoformat(self.info["started"])
        except (KeyError, TypeError, ValueError):
            when = datetime.fromtimestamp(min(p.stat().st_mtime for p in (self.path / "out").iterdir()), UTC)
        return (when if when.tzinfo else when.astimezone()).astimezone(UTC)


def check_pair(can: Run, bare: Run) -> None:
    if can.can_stl is None:
        raise ValueError(f"{can.path}: no geometry/can.stl; the can run comes first, then the bare one")
    if bare.can_stl is not None:
        raise ValueError(f"{bare.path}: has a can; the second run must be a bare muzzle")
    if can.mode != bare.mode:
        raise ValueError(f"the runs differ: {can.path} is a {can.mode} run and {bare.path} is a {bare.mode} run")
    for run in (can, bare):
        run.check_finished()
    same = {"barrel length": lambda r: r.geometry["barrel_length_mm"], "outside pressure": lambda r: r.ambient_Pa,
            "precision": lambda r: r.precision}
    if can.mode == "kit":
        for key in sorted(k for k in can.inputs | bare.inputs if re.match(r"gas\.|init\.bore\.(?!cyl)", k)):
            same[key] = lambda r, key=key: r.inputs.get(key)
    else:
        for key in ("load_id", "powder_id"):
            same[key.replace("_", " ")] = lambda r, key=key: r.handoff.get("source", {}).get(key)
        same["bullet.free"] = lambda r: r.inputs.get("bullet.free", ["0"])
        same["hand-off position"] = lambda r: r.handoff.get("handoff", {}).get("x_base_m")
    for name, value in same.items():
        if value(can) != value(bare):
            raise ValueError(f"the runs differ in {name}: {value(can)} with the can, {value(bare)} bare")
