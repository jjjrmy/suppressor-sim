"""Made-up cans with flat washers, one with side ports, and an adapter with holes in its side, for tests and the contract. They are simple shapes to measure, not designs to use."""

import math
from pathlib import Path

import manifold3d as m3

from ssim.geometry import mesh
from ssim.geometry.prep import prepare
from ssim.geometry.solids import tube

LENGTH, OUTSIDE, INSIDE, BORE, MOUNT = 160.0, 20.0, 17.0, 5.1, 12.2
WASHERS = ((33.0, 36.0), (66.0, 69.0), (92.0, 95.0), (118.0, 121.0), (157.0, 160.0))
NAMES = ("plain", "vented")


def solid(name: str = "plain") -> m3.Manifold:
    """`vented` adds a thin gap through the first two washers and a hole through the front."""
    if name == "ported":
        return ported()
    if name == "reflex":
        return reflex()
    if name == "eccentric":
        return eccentric()
    if name == "monocore":
        return monocore()
    out = tube(0, LENGTH, OUTSIDE) - tube(-1, MOUNT, 5.8) - tube(-1, LENGTH + 1, BORE)
    for z0, z1 in zip((MOUNT, *(end for _, end in WASHERS)), (start for start, _ in WASHERS)):
        out -= tube(z0, z1, INSIDE)
    if name == "vented":
        for z0, z1 in WASHERS[:2]:
            out -= tube(z0 - 1, z1 + 1, 16, 14)
            out += tube(z0, z1, 17.5, BORE) ^ tube(0, 80, 1.5).rotate([90, 0, 0]).translate([0, 40, (z0 + z1) / 2])
        out -= tube(WASHERS[-1][0] - 1, LENGTH + 1, 3).translate([11, 0, 0])
    return out


# Where `ported` has its sleeve, and the width and middle of its rear ports, front slots and the holes behind them, mm.
SLEEVE, SLEEVE_R = (50.0, 140.0), (15.0, 17.5)
REAR_PORTS, SLOTS, HOLES = (6.0, 57.0), (2.0, 125.0), (5.0, (80.0, 106.0))
SLOT_LENGTH = 10.0


def ported() -> m3.Manifold:
    """A thick-walled can with a sleeve in its wall: six round ports behind, eight slots ahead and two rows of four holes to the inside.
    Outside it also has a groove and flutes, which lead nowhere."""
    out = tube(0, LENGTH, OUTSIDE) - tube(-1, MOUNT, 5.8) - tube(-1, LENGTH + 1, BORE) - tube(*SLEEVE, SLEEVE_R[1], SLEEVE_R[0])
    for z0, z1 in zip((MOUNT, *(end for _, end in WASHERS)), (start for start, _ in WASHERS)):
        out -= tube(z0, z1, 12)
    across = lambda z, r0, r1, radius, turn: tube(r0, r1, radius).rotate([0, 90, turn]).translate([0, 0, z])  # noqa: E731
    for n in range(6):
        out -= across(REAR_PORTS[1], 16, 21, REAR_PORTS[0] / 2, 60 * n + 7)
    for n in range(8):
        slot = m3.Manifold.cube([5, SLOTS[0], SLOT_LENGTH], True).translate([18.5, 0, SLOTS[1]])
        out -= slot.rotate([0, 0, 45 * n + 11])
    for z in HOLES[1]:
        for n in range(4):
            out -= across(z, 11, 16, HOLES[0] / 2, 90 * n + 20)
    out -= tube(20, 25, 21, 18.5)
    for n in range(4):
        out -= m3.Manifold.cube([3, 4, 12], True).translate([20, 0, 148]).rotate([0, 0, 90 * n])
    return out


def reflex() -> m3.Manifold:
    """Simple over-the-barrel test shape with a rear annular sleeve behind the mount plane."""
    sleeve = tube(-45.0, 0.5, OUTSIDE, 11.0) - tube(-44.0, 0.0, INSIDE, 13.0)
    return solid("plain") + sleeve


def eccentric() -> m3.Manifold:
    """Simple offset-bore test shape whose outer cavity hangs 5 mm below the bore axis."""
    offset_y = -5.0
    out = tube(0, LENGTH, OUTSIDE).translate([0, offset_y, 0])
    out -= tube(-1, MOUNT, 5.8) + tube(-1, LENGTH + 1, BORE)
    for z0, z1 in zip((MOUNT, *(end for _, end in WASHERS)), (start for start, _ in WASHERS)):
        out -= tube(z0, z1, INSIDE).translate([0, offset_y, 0])
    return out


def monocore() -> m3.Manifold:
    """Simple single-piece slotted core inside a straight tube for chamber-finder stress tests."""
    out = tube(0, LENGTH, OUTSIDE) - tube(-1, MOUNT, 5.8) - tube(-1, LENGTH + 1, BORE)
    for i, z in enumerate((30.0, 56.0, 82.0, 108.0, 134.0)):
        slot = m3.Manifold.cube([INSIDE * 1.9, INSIDE * 1.2, 18.0], True).translate([0, 0, z])
        if i % 2 == 1:
            slot = slot.rotate([0, 0, 90])
        out -= slot
    return out


# In the adapter's own frame. Both threads are drawn 0.4 mm loose, like many a file.
ADAPTER = {"barrel_thread_depth_mm": 14, "seat_offset_mm": 16, "can_thread_length_mm": 12, "flange_od_mm": 40, "bore_mm": 10,
           "rear_overhang_mm": 6, "rear_bore_mm": 20, "nose_length_mm": 10}
LOOSE = 0.2


def adapter() -> m3.Manifold:
    """From 1/2x28 to 1-1/2x8, with four holes through the side of its nose"""
    out = tube(-6, 16, 20) + tube(15.9, 28, 19.05 - LOOSE) + tube(27.9, 38, 15)
    out -= tube(-7, 39, 5) + tube(-1, 14, 6.35 + LOOSE) + tube(-7, 0, 10)
    for turn in (0, 90):
        out -= tube(-20, 20, 2).rotate([90, 0, turn]).translate([0, 0, 33])
    return out


def wide() -> m3.Manifold:
    """`plain` with a 1-1/2x8 hole at the rear for the adapter"""
    return solid() - tube(-1, 14, 19.05 + LOOSE)


def gas_mm3() -> float:
    """Volume of `plain` from the front of its mount to its front face."""
    metal = sum(z1 - z0 for z0, z1 in WASHERS)
    return math.pi * (INSIDE**2 * (LENGTH - MOUNT - metal) + BORE**2 * metal)


def write_stl(path: Path, name: str = "plain") -> Path:
    mesh.write_stl(mesh.from_solid(solid(name)), path)
    return path


def prepared(folder: Path, name: str | None = "plain"):
    """A 9mm geometry folder with one of the cans, or a bare muzzle for None."""
    folder.mkdir(parents=True, exist_ok=True)
    can = write_stl(folder / "can.stl", name) if name else None
    result = prepare(can, "9mm-luger", 406.4, barrel_thread="1/2x28", thread_length_mm=12.7)
    result.write(folder)
    return result
