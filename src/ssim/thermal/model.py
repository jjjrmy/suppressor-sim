"""How hot a can gets over a string of shots.

The STL becomes rings of metal, 1 mm along the bore by 1 mm across. Each shot puts the solver's heat into the rings it
touched, less as they warm up. Between shots the heat spreads through the metal and leaves the outside by natural
convection (Churchill & Chu 1975, horizontal cylinder) and radiation.
"""

from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import numpy as np
import yaml
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

STEFAN_BOLTZMANN = 5.670374e-8
MOST_ROUNDS = 1000
CELL = 1e-3
# String lengths a reader can pick from, and the shots whose temperatures along the bore are kept for them.
COUNTS = (1, 5, 10, 15, 30, 60, 100)
KEPT = (*range(21), *range(25, 101, 5))


@dataclass(frozen=True)
class Material:
    id: str
    name: str
    density: float
    conductivity: list
    specific_heat: list
    emissivity: float
    limit_K: float
    limit_reason: str
    sources: list
    estimated: list = field(default_factory=list)
    strength: dict | None = None

    def k(self, T):
        return np.interp(T, *np.array(self.conductivity, dtype=float).T)

    def cp(self, T):
        return np.interp(T, *np.array(self.specific_heat, dtype=float).T)


@cache
def materials() -> dict[str, Material]:
    data = yaml.safe_load((Path(__file__).parent / "materials.yaml").read_text(encoding="utf-8"))
    sources = data.pop("sources")
    for name, m in data.items():
        if missing := set(m["sources"]) - set(sources):
            raise ValueError(f"materials.yaml: {name} names unknown sources {sorted(missing)}")
    return {k: Material(id=k, **v) for k, v in data.items()}


@dataclass
class Rings:
    """Rings with metal in them: middle in m, metal volume in m3, and the pairs that touch."""

    z: np.ndarray
    r: np.ndarray
    volume: np.ndarray
    pairs: np.ndarray
    # Contact area over distance for each pair, in m.
    path: np.ndarray
    # Outside area, 0 for rings inside.
    skin: np.ndarray
    diameter: float

    @property
    def outside(self) -> np.ndarray:
        return self.skin > 0


def metal(triangles: np.ndarray, size: float = CELL, columns: int = 2) -> np.ndarray:
    """Share of each ring that is metal, [z, r], from triangles in m with z along the bore, z from the lowest point."""
    d, t = size / columns, np.asarray(triangles, dtype=float)
    low, high = t.min(axis=(0, 1)), t.max(axis=(0, 1))
    n = int(np.ceil(max(np.abs(low[:2]).max(), np.abs(high[:2]).max()) / d)) + 1
    # Off the symmetry planes, so no column runs along an edge.
    centres = (np.arange(-n, n) + 0.5) * d + d * 0.0137
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    out = np.zeros((int(np.ceil((high[2] - low[2]) / size)), int(np.ceil(n * d * np.sqrt(2) / size)) + 1))
    edges = np.arange(len(out) + 1) * size
    first = np.searchsorted(centres, t[:, :, :2].min(axis=1))
    last = np.searchsorted(centres, t[:, :, :2].max(axis=1))
    for i in np.flatnonzero((np.abs(area) > 1e-18) & (last > first).all(axis=1)):
        x, y = np.meshgrid(centres[first[i, 0]:last[i, 0]], centres[first[i, 1]:last[i, 1]], indexing="ij")
        u = ((x - a[i, 0]) * (c[i, 1] - a[i, 1]) - (y - a[i, 1]) * (c[i, 0] - a[i, 0])) / area[i]
        v = ((b[i, 0] - a[i, 0]) * (y - a[i, 1]) - (b[i, 1] - a[i, 1]) * (x - a[i, 0])) / area[i]
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        if not hit.any():
            continue
        z = a[i, 2] + u[hit] * (b[i, 2] - a[i, 2]) + v[hit] * (c[i, 2] - a[i, 2]) - low[2]
        ring = (np.hypot(x[hit], y[hit]) / size).astype(int)
        # Below a face that looks up is metal, so the signed lengths under every face add up to the metal.
        length = np.clip(z[:, None] - edges[None, :-1], 0, size) * np.sign(area[i])
        np.add.at(out.T, ring, length * d * d)
    # Against the columns that fall in the ring, so the sampling error cancels.
    x, y = np.meshgrid(centres, centres)
    count = np.bincount((np.hypot(x, y) / size).astype(int).ravel(), minlength=out.shape[1])[: out.shape[1]]
    return np.clip(out / (np.maximum(count, 1) * d * d * size), 0, 1)


def ring_volumes(share: np.ndarray, size: float = CELL) -> np.ndarray:
    return share * np.pi * size**3 * (2 * np.arange(share.shape[1]) + 1)


def rings(triangles: np.ndarray, size: float = CELL) -> Rings:
    share, low = metal(triangles, size), float(np.asarray(triangles)[:, :, 2].min())
    volume = ring_volumes(share, size)
    k, j = np.indices(volume.shape)
    solid = share > 0.02
    index = np.where(solid, np.cumsum(solid.ravel()).reshape(solid.shape) - 1, -1)
    pairs, path = [], []
    for here, there, contact in (
        (np.s_[:-1, :], np.s_[1:, :], np.pi * size * (2 * j[:-1] + 1)),
        (np.s_[:, :-1], np.s_[:, 1:], 2 * np.pi * size * (j[:, :-1] + 1)),
    ):
        both = solid[here] & solid[there]
        pairs.append(np.column_stack([index[here][both], index[there][both]]))
        path.append((np.minimum(share[here], share[there]) * contact)[both])
    outer = np.where(solid.any(axis=1), solid.shape[1] - 1 - np.argmax(solid[:, ::-1], axis=1), -1)
    radius = np.maximum((outer + 1) * size, 0)
    skin = np.zeros(volume.shape)
    rows = np.flatnonzero(outer >= 0)
    skin[rows, outer[rows]] = 2 * np.pi * radius[rows] * size
    return Rings((k[solid] + 0.5) * size + low, (j[solid] + 0.5) * size, volume[solid], np.vstack(pairs), np.concatenate(path),
                 skin[solid], float(2 * np.median(radius[rows])))


def outside_loss(T: np.ndarray, diameter: float, emissivity: float, ambient: float) -> np.ndarray:
    """Heat transfer coefficient of the outside in W/m2 K: still air plus radiation."""
    rise = np.maximum(T - ambient, 1e-3)
    film = (T + ambient) / 2
    nu = 1.458e-6 * film**1.5 / (film + 110.4) / (101325 / (287.05 * film))
    k = 2.64638e-3 * film**1.5 / (film + 245.4 * 10 ** (-12 / film))
    pr = nu * 101325 / (287.05 * film) * 1005 / k
    ra = 9.80665 * rise * diameter**3 / (film * nu**2) * pr
    air = k / diameter * (0.6 + 0.387 * ra ** (1 / 6) / (1 + (0.559 / pr) ** (9 / 16)) ** (8 / 27)) ** 2
    return air + emissivity * STEFAN_BOLTZMANN * (T**2 + ambient**2) * (T + ambient)


@dataclass
class ShotHeat:
    """Heat into each ring from one shot at `wall` K, and how much less it is per K of extra warmth."""

    energy: np.ndarray
    per_K: np.ndarray
    wall: float


def on_rings(body: Rings, z, r, energy, per_K, wall: float) -> ShotHeat:
    """Move heat found at (z, r) to the nearest ring of metal."""
    near = cKDTree(np.column_stack([body.z, body.r])).query(np.column_stack([z, r]))[1]
    n = len(body.z)
    return ShotHeat(np.bincount(near, energy, n), np.bincount(near, per_K, n), wall)


class Heating:
    def __init__(self, body: Rings, material: Material, ambient: float = 293.15, start: float | None = None):
        self.body, self.material, self.ambient = body, material, ambient
        self.T = np.full(len(body.z), start or ambient)
        self.time = 0.0

    def shot(self, heat: ShotHeat) -> None:
        capacity = self.body.volume * self.material.density * self.material.cp(self.T)
        # Implicit, so a thin ring can't pass the gas temperature.
        self.T += (heat.energy - heat.per_K * (self.T - heat.wall)) / (capacity + heat.per_K)

    def rest(self, seconds: float, steps: int) -> None:
        b, m, dt = self.body, self.material, seconds / steps
        i, j = b.pairs.T
        n = len(self.T)
        for _ in range(steps):
            capacity = b.volume * m.density * m.cp(self.T) / dt
            link = m.k((self.T[i] + self.T[j]) / 2) * b.path
            out = b.skin * outside_loss(self.T, b.diameter, m.emissivity, self.ambient)
            off = coo_matrix((np.concatenate([-link, -link]), (np.concatenate([i, j]), np.concatenate([j, i]))), (n, n))
            total = capacity + out + np.bincount(i, link, n) + np.bincount(j, link, n)
            self.T = splu((off + diags(total)).tocsc()).solve(capacity * self.T + out * self.ambient)
        self.time += seconds


def along_bore(body: Rings, T: np.ndarray, step: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Highest temperature of the inner and the outer rings in each stretch of `step` rows of z. NaN where there is no such metal."""
    rows, row = np.unique(body.z, return_inverse=True)
    groups = row // step
    n = groups.max() + 1
    found = np.full((2, n), -np.inf)
    for k, here in enumerate((~body.outside, body.outside)):
        np.maximum.at(found[k], groups[here], T[here])
    found[np.isinf(found)] = np.nan
    return np.array([rows[k * step:(k + 1) * step].mean() for k in range(n)]), found[0], found[1]


def string(body: Rings, heat: ShotHeat, material: Material, rounds_per_min: float, rounds: int, ambient: float = 293.15,
           cool_s: float = 600.0) -> dict:
    """Fire `rounds` evenly, then let it cool. Also finds the round that reaches the limit, by firing on if it has to.
    `longer` holds the same string up to the last of COUNTS."""
    if rounds_per_min <= 0 or rounds < 1:
        raise ValueError("the rate of fire and the number of rounds must be positive")
    gap = 60 / rounds_per_min
    steps = int(np.clip(np.ceil(gap / 2), 1, 12))
    outside, weight = body.outside, body.volume / body.volume.sum()
    model, curve, limit_round = Heating(body, material, ambient), [], None
    by_shot = [along_bore(body, model.T, 2)]
    longer, last = [(ambient, ambient)], max(COUNTS)
    kept = {0: by_shot[0]}

    def note():
        curve.append((model.time, model.T.max(), model.T[outside].max(), float(model.T @ weight)))

    note()
    previous, settled, at_end, highest = 0.0, False, None, model.T
    for n in range(1, max(rounds, MOST_ROUNDS) + 1):
        model.shot(heat)
        highest = np.maximum(highest, model.T) if n <= rounds else highest
        top = float(model.T.max())
        if limit_round is None and top >= material.limit_K:
            limit_round = n
        if n <= rounds:
            note()
            by_shot.append(along_bore(body, model.T, 2))
        if n <= last:
            longer.append((top, float(model.T[outside].max())))
        if n in KEPT:
            kept[n] = along_bore(body, model.T, 2)
        if n == rounds:
            at_end = Heating(body, material, ambient)
            at_end.T, at_end.time = model.T.copy(), model.time
        # Later rounds only matter for finding the limit.
        settled = n > 5 and top - previous < 1e-3
        if n >= max(rounds, last) and (limit_round is not None or settled):
            break
        previous = top
        model.rest(gap, steps)
    model = at_end
    for _ in range(40):
        model.rest(cool_s / 40, 1)
        note()
    shots = np.array(curve[: rounds + 1])
    pick = np.unique(np.linspace(0, len(curve) - 1, 300).astype(int))
    t, hottest, skin, mean = np.array(curve)[pick].T
    where = int(np.argmax(highest))
    at, inner, outer = along_bore(body, highest)
    return {
        "material": material.id, "rounds": rounds, "rounds_per_min": rounds_per_min, "ambient_K": ambient,
        "limit_K": material.limit_K, "limit_reason": material.limit_reason, "limit_round": limit_round, "limit_searched": n,
        "heat_per_shot_J": float(heat.energy.sum()), "mass_kg": float(body.volume.sum() * material.density),
        "peak_K": float(highest.max()), "peak_outside_K": float(highest[outside].max()),
        "peak_at_mm": [float(body.z[where] * 1e3), float(body.r[where] * 1e3)],
        # Just after each shot, from the cold start.
        "shot_K": shots[:, 1], "shot_outside_K": shots[:, 2],
        "t_s": t, "hottest_K": hottest, "outside_K": skin, "mean_K": mean,
        "along": {"z_mm": at * 1e3, "inside_K": inner, "outside_K": outer},
        # From before the first shot to just after the last.
        "by_shot": {"z_mm": by_shot[0][0] * 1e3, "inside_K": [b[1] for b in by_shot], "outside_K": [b[2] for b in by_shot]},
        "longer": {"K": [a for a, _ in longer], "outside_K": [b for _, b in longer], "by_shot": {
            "shots": list(kept), "z_mm": by_shot[0][0] * 1e3, "inside_K": [b[1] for b in kept.values()], "outside_K": [b[2] for b in kept.values()]}},
    }
