"""Turn any can STL or STEP file, a cartridge, a barrel and a mount stack into the solver's input folder."""

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import manifold3d as m3
import numpy as np

from ssim.ballistics.bullet import Bullet
from ssim.ballistics.data import Cartridge, load_cartridge
from ssim.geometry import mesh as meshes
from ssim.geometry.chambers import segment
from ssim.geometry.clearance import Runout, add_worst_case, barrel_joint, mount_joints
from ssim.geometry.library import (
    DATA_DIR,
    Mount,
    Thread,
    find_thread,
    generic_mount,
    load_mount,
    load_threads,
)
from ssim.geometry.mesh import GeometryError, Mesh, Profile
from ssim.geometry.solids import SEAL_OVERLAP, barrel_solid, mount_solid, tube

CLEARANCE_WARN_MM = 0.5
BARREL_BODY_OD_MM = 19.05
# SAAMI gives thread lengths by class; every other cartridge here is a pistol round.
CARTRIDGE_CLASS = {"22-lr": "rimfire", "223-rem": "rifle", "300-blk": "rifle"}
AXES = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1), "-x": (-1, 0, 0), "-y": (0, -1, 0), "-z": (0, 0, -1)}


@dataclass(frozen=True)
class Issue:
    level: str  # "error" stops the export, "warning" doesn't
    code: str
    message: str


@dataclass
class Can:
    """The uploaded can in the solver's frame: mm, bore on Z, +Z toward the exit, rear face at z = 0."""
    mesh: Mesh
    profile: Profile
    units: str
    units_sure: bool
    source_axis: list[float]
    mount_end_sure: bool
    rear_hole_mm: float
    front_hole_mm: float
    solids: int | None = None
    issues: list[Issue] = field(default_factory=list)

    @property
    def length(self) -> float:
        return float(self.mesh.vertices[:, 2].max())

    @property
    def od(self) -> float:
        return 2 * float(np.linalg.norm(self.mesh.vertices[:, :2], axis=1).max())


@dataclass
class Prepared:
    geometry: dict
    can: Mesh | None
    barrel: Mesh
    issues: list[Issue]

    @property
    def ok(self) -> bool:
        return not any(i.level == "error" for i in self.issues)

    def write(self, folder: Path) -> dict:
        folder.mkdir(parents=True, exist_ok=True)
        checks = {"barrel": meshes.mesh_check(meshes.write_stl(self.barrel, folder / "barrel.stl"))}
        if self.can is not None:
            checks["can"] = meshes.mesh_check(meshes.write_stl(self.can, folder / "can.stl"))
        elif (folder / "can.stl").exists():
            raise GeometryError(f"{folder} already holds a can.stl from another run; use an empty folder for a bare muzzle")
        self.geometry["mesh_check"] = checks
        (folder / "geometry.json").write_text(json.dumps(self.geometry, indent=2, allow_nan=False) + "\n")
        return checks


def _end_hole(profile: Profile, rear: bool, depth: float = 4.0) -> float:
    n = max(2, int(depth / profile.dz))
    part = profile.r[:n] if rear else profile.r[-n:]
    part = part[np.isfinite(part)]
    return float(np.median(part)) if len(part) else math.inf


def _parse_axis(axis) -> np.ndarray | None:
    if axis is None or axis == "auto":
        return None
    if isinstance(axis, str) and axis in AXES:
        return np.array(AXES[axis], dtype=float)
    try:
        values = [float(v) for v in (axis.split(",") if isinstance(axis, str) else axis)]
    except ValueError:
        values = []
    if len(values) != 3 or not np.linalg.norm(values):
        raise ValueError("the axis must be auto, x, y, z, -x, -y, -z or three numbers like 0,0.1,1")
    return np.array(values)


def open_can(path: Path, units: str = "auto", axis=None, mount_end: str = "auto", thread: Thread | None = None) -> Can:
    """Read, repair and stand up the can. `thread` is the can's mount thread, used to tell the ends apart.

    A given axis points toward the exit when `mount_end` is "auto" and the ends can't be told apart.
    """
    if units != "auto" and units not in meshes.UNITS:
        raise ValueError(f"units must be auto, {', '.join(meshes.UNITS)}")
    if mount_end not in ("auto", "rear", "front"):
        raise ValueError("mount end must be auto, rear (low end of the bore axis) or front")
    issues = []
    part = meshes.read_part(Path(path), None if units == "auto" else units)
    raw = meshes.repair(part)
    given = _parse_axis(axis)
    bore = meshes.find_axis(raw, given)
    rotation = meshes.frame(bore.direction)
    turned = raw.moved(rotation)
    size = turned.size
    guess, sure = meshes.find_units(size[2], bore.radius, float(size[:2].max()))
    if part.units is not None:
        units, sure = part.units, not sure or guess == "mm"
        if not sure:
            issues.append(Issue("warning", "units_unsure", f"the file says {units}, which makes the suppressor {size[2]:.4g} mm long. Check --units"))
    elif units == "auto":
        units = guess
        if not sure:
            issues.append(Issue("warning", "units_unsure",
                                f"the units look like {units} ({size[2] * meshes.UNITS[units]:.0f} mm long), but check them"))
    scale = meshes.UNITS[units] if part.units is None else 1.0
    center = (rotation @ bore.point)[:2]
    can = turned.moved(np.eye(3), (-center[0] * scale, -center[1] * scale, -turned.vertices[:, 2].min() * scale), scale)
    for note in raw.notes:
        issues.append(Issue("warning", "repaired", f"can file: {note}"))
    loose = meshes.outer_pieces(raw)
    if loose > 1:
        issues.append(Issue("warning", "separate_pieces", f"the suppressor is {loose} pieces that don't touch. Check that they all belong to it"))
    profile = meshes.bore_profile(can)
    rear, front = _end_hole(profile, True), _end_hole(profile, False)

    flip, end_sure = front > rear * 1.03, abs(front - rear) > 0.6
    if thread is not None and thread.fits_hole(rear) != thread.fits_hole(front):
        flip, end_sure = thread.fits_hole(front), True
    if mount_end != "auto":
        flip, end_sure = mount_end == "front", True
    elif not end_sure:
        flip = flip and given is None
        issues.append(Issue("warning", "mount_end_unsure",
                            "both ends have similar holes, so check which end mounts (--mount-end)"))
    direction = bore.direction
    if flip:
        can = can.moved(np.diag([1.0, -1.0, -1.0]), (0, 0, can.vertices[:, 2].max()))
        profile = meshes.bore_profile(can)
        rear, front, direction = front, rear, -direction
    return Can(can, profile, units, sure, [round(float(v) + 0.0, 6) for v in direction], end_sure, 2 * rear, 2 * front, part.solids, issues)


def _seat_z(can: Can, flange_radius: float) -> float:
    """Where a part of this radius, pushed in from the rear, comes to rest on the can."""
    z = can.profile.first_below(flange_radius - 0.05, stop=can.length * 0.5)
    if z is None:
        raise GeometryError(f"nothing in the rear half of the suppressor stops a {2 * flange_radius:.1f} mm shoulder; give the seat with --seat-z")
    return z


def _hole_after(can: Can, z: float, length: float) -> tuple[float, float]:
    """Typical and largest clear radius of the threaded hole that starts at z."""
    k = np.arange(z + min(1.0, length / 4), z + max(length * 0.8, 1.5), can.profile.dz)
    r = can.profile.at(k)
    r = r[np.isfinite(r)]
    return float(np.median(r)), float(r.max())


def _check_hole(can: Can, thread: Thread, z: float, length: float, threads: dict[str, Thread]) -> tuple[list[Issue], float | None]:
    """Does the can's hole match the thread? Also gives the radius of a seal when the hole is drawn oversize."""
    typical, largest = _hole_after(can, z, length)
    if not thread.fits_hole(typical):
        # A shoulder that misses its thread slides on to the first baffle, so look at the opening too.
        opening = [t.id for t in threads.values() if t.fits_hole(can.rear_hole_mm / 2) and t.major_mm > thread.major_mm]
        near = [t.id for t in threads.values() if t.fits_hole(typical)]
        if z > 1 and opening:
            hint = f" The rear opening fits {', '.join(opening)}, so pick a mount for that thread."
        else:
            hint = f" It fits {', '.join(near)}." if near else ""
        return [Issue("error", "thread_mismatch",
                      f"the suppressor's hole is {2 * typical:.1f} mm wide where {thread.id} should screw in "
                      f"({thread.internal_minor_mm:.1f} to {thread.major_mm:.1f} mm).{hint}")], None
    if typical <= thread.major_mm / 2 - SEAL_OVERLAP:
        return [], None
    return [Issue("warning", "thread_sealed", f"the suppressor's {thread.id} hole is drawn at clearance size, so the thread gap was filled")], \
        min(largest, thread.major_mm / 2 + 0.6) + SEAL_OVERLAP


def _fill_threads(mount: Mount, solid: m3.Manifold, thread_length: float) -> tuple[list[m3.Manifold], list[Issue]]:
    """Rings that close both threads of a mount from a file, in its own frame.

    A generated mount overlaps what it screws into. A drawn thread has clearance, or a helix that leaves a channel, and gas would leak through.
    """
    hole, issues = mount.barrel_thread, []
    engaged = min(thread_length, mount.barrel_thread_depth_mm)
    profile = meshes.bore_profile(meshes.from_solid(solid))
    r = profile.at(np.arange(min(1.0, engaged / 4), max(engaged * 0.8, 1.5), profile.dz))
    r = r[np.isfinite(r)]
    typical = float(np.median(r)) if len(r) else math.inf
    if not hole.fits_hole(typical):
        found = f"{2 * typical:.1f} mm wide" if math.isfinite(typical) else "open"
        issues.append(Issue("error", "thread_mismatch", f"the hole in {mount.name} is {found} where {hole.id} should screw in "
                                                        f"({hole.internal_minor_mm:.1f} to {hole.major_mm:.1f} mm)"))
    male, seat = mount.can_thread, mount.seat_offset_mm
    return [tube(0, engaged, hole.major_mm / 2 + 0.6, hole.major_mm / 2 - 0.3),
            tube(seat, seat + mount.can_thread_length_mm, male.major_mm / 2 + 0.6, male.external_minor_mm / 2 - 0.3)], issues


def _union(parts: list[m3.Manifold], can: Can | None, issues: list[Issue]) -> Mesh | None:
    added = m3.Manifold.batch_boolean(parts, m3.OpType.Add) if parts else None
    if can is None:
        return meshes.from_solid(added) if added is not None else None
    if added is None:
        return can.mesh
    solid = meshes.to_solid(can.mesh)
    if solid is not None:
        joined = solid + added
        if joined.status() == m3.Error.NoError and joined.volume() > 0:
            return meshes.from_solid(joined)
    # The solver takes overlapping closed bodies as one solid, so keeping them side by side is still correct.
    issues.append(Issue("warning", "not_merged", "the suppressor isn't a clean solid, so the mount is an overlapping body in can.stl"))
    extra = meshes.from_solid(added)
    return Mesh(np.vstack([can.mesh.vertices, extra.vertices]), np.vstack([can.mesh.faces, extra.faces + len(can.mesh.vertices)]))


def _stack(mounts: list[Mount], barrel_thread: Thread, barrel_length: float) -> tuple[list[float], list[Issue]]:
    """Each mount's barrel seat, measured from the barrel shoulder, plus the seat on the can at the end."""
    issues, seats, thread, male = [], [0.0], barrel_thread, barrel_length
    for i, mount in enumerate(mounts):
        previous = "the barrel" if i == 0 else mounts[i - 1].id
        if not mount.barrel_thread.mates(thread):
            issues.append(Issue("error", "thread_mismatch", f"{mount.id} takes {mount.barrel_thread.id}, but {previous} has {thread.id}"))
        spare = male - mount.barrel_thread_depth_mm
        if mount.registers_on == "muzzle":
            # The part stops at its tip, so a longer thread holds its shoulder off the mount.
            seats[-1] += max(0.0, spare)
        elif spare > 0.01:
            issues.append(Issue("error", "thread_too_long",
                                f"the {male:.1f} mm thread of {previous} bottoms out in {mount.id}, which is "
                                f"{mount.barrel_thread_depth_mm:.1f} mm deep, so the shoulder can't seat"))
        seats.append(seats[-1] + mount.seat_offset_mm)
        thread, male = mount.can_thread, mount.can_thread_length_mm
    return seats, issues


def bullets_of(cartridge: Cartridge, load_id: str | None = None) -> list[Bullet]:
    loads = [cartridge.load(load_id)] if load_id else list(cartridge.loads.values())
    return list({load.bullet.id: load.bullet for load in loads}.values())


def _worst_case_issue(summary: dict | None) -> list[Issue]:
    if summary is None or summary["verdict"] == "pass" or summary["centered_gap_per_side_mm"] <= 0:
        return []
    gap, at = summary["worst_gap_per_side_mm"], f"{summary['worst_at']} (z = {summary['worst_z_mm']:.1f} mm)"
    causes = f"{summary['yaw_deg']:g} degrees of bullet tilt and {summary['runout_at_front_mm']:.2f} mm of runout at the front"
    if summary["verdict"] == "fail":
        return [Issue("warning", "worst_case_contact", f"the bullet could touch {at} with {causes}: {-gap:.2f} mm too little room")]
    return [Issue("warning", "worst_case_tight", f"only {gap:.2f} mm is left at {at} with {causes}")]


def _chambers(solid: Mesh, profile: Profile, muzzle_z: float, mount_front: float, plugs: list[tuple[float, float]]) -> dict:
    """The gas volumes ahead of the muzzle. A bore that starts at the muzzle belongs to the mount."""
    spots = meshes.tight_spots(profile, muzzle_z + 2 * profile.dz) if muzzle_z < profile.z(len(profile.r) - 1) else []
    bores = [s for s in spots if s["z_mm"] >= mount_front and s["from_mm"] > muzzle_z + 1]
    chambers, passages = segment(solid, profile, muzzle_z, bores, plugs)
    return {"chambers": chambers, "chamber_passages": passages}


def _centered(spots: list[dict], bullet_radius: float) -> None:
    """The gap for a bullet dead on the axis."""
    for spot in spots:
        gap = spot["diameter_mm"] / 2 - bullet_radius
        spot["clearance_per_side_mm"] = round(gap, 3)
        spot["status"] = "contact" if gap <= 0 else "tight" if gap < CLEARANCE_WARN_MM - 5e-4 else "ok"


def check_bores(solid: Mesh, muzzle_z: float, bullet_radius: float, mounts: list[tuple[Mount, float]],
                profile: Profile | None = None) -> tuple[list[dict], list[Issue]]:
    """Clearance per side at every tight spot the bullet passes after leaving the barrel."""
    profile = profile or meshes.bore_profile(solid)
    spots, issues, baffle = [], [], 0
    front = profile.z(len(profile.r) - 1)
    ends = [(m.id, z + m.front_mm) for m, z in mounts]
    found = meshes.tight_spots(profile, muzzle_z + 2 * profile.dz) if muzzle_z < front else []
    if muzzle_z < front:
        # A mount bore can be wider than the baffles and still deserves a line of its own.
        for name, end in ends:
            inside = profile.r[int(max(0, (muzzle_z - profile.z0) / profile.dz + 2)):int(max(0, (end - profile.z0) / profile.dz))]
            if len(inside) and np.isfinite(inside).any():
                k = int(np.argmin(inside)) + int(max(0, (muzzle_z - profile.z0) / profile.dz + 2))
                if not spots or abs(spots[-1]["z_mm"] - profile.z(k)) > 0.01:
                    spots.append({"where": name, "z_mm": round(profile.z(k), 2), "diameter_mm": round(2 * float(profile.r[k]), 3)})
    mount_front = max((end for _, end in ends), default=-math.inf)
    for spot in found:
        if spot["z_mm"] < mount_front:
            continue
        baffle += 1
        spots.append({"where": f"bore {baffle}", "z_mm": round(spot["z_mm"], 2), "diameter_mm": round(2 * spot["radius"], 3)})
    _centered(spots, bullet_radius)
    for spot in spots:
        gap = spot["clearance_per_side_mm"]
        at = f"{spot['where']} (z = {spot['z_mm']:.1f} mm, {spot['diameter_mm']:.2f} mm wide)"
        if spot["status"] == "contact":
            issues.append(Issue("error", "bullet_contact", f"the {2 * bullet_radius:.2f} mm bullet hits {at}"))
        elif spot["status"] == "tight":
            issues.append(Issue("warning", "tight_bore", f"only {gap:.2f} mm per side at {at}; aim for {CLEARANCE_WARN_MM} mm"))
    return spots, issues


def prepare(can_path: Path | None, cartridge_id: str, barrel_length_mm: float | None = None, mounts: list | None = None,
            barrel_thread: str | dict | None = None, thread_length_mm: float | None = None, load_id: str | None = None,
            units: str = "auto", axis=None, mount_end: str = "auto", seat_z: float | None = None, muzzle_z: float | None = None,
            barrel_od_mm: float = BARREL_BODY_OD_MM, runout_mm: float | None = None, yaw_deg: float | None = None,
            data_dir: Path = DATA_DIR) -> Prepared:
    """`mounts` run from the barrel to the can. With none, the barrel screws straight into the can.

    `runout_mm` is how far off centre the front of the can sits, per side.
    """
    threads = load_threads(data_dir)
    cartridge = load_cartridge(cartridge_id, data_dir)
    length = barrel_length_mm or cartridge.default_barrel * 1000
    chosen: list[Mount] = []
    if mounts and can_path is None:
        raise ValueError("a mount needs a suppressor; leave it out for a bare muzzle")
    for ref in mounts or []:
        want = barrel_thread if not chosen else chosen[-1].can_thread.id
        if want not in threads and not isinstance(want, dict):
            want = find_thread(want, threads).id if want is not None else None
        chosen.append(load_mount(ref, want, data_dir))
    if barrel_thread is None and not chosen:
        raise ValueError("give the barrel thread (--barrel-thread) or a mount")
    thread = find_thread(barrel_thread, threads) if barrel_thread is not None else chosen[0].barrel_thread
    typical_length, guessed = thread.length_for(CARTRIDGE_CLASS.get(cartridge.id, "pistol"))
    thread_length = thread_length_mm or typical_length
    if not 3 <= thread_length <= 60:
        raise ValueError("the barrel's thread length must be 3 to 60 mm")
    if length <= thread_length + 20:
        raise ValueError(f"a {length:.0f} mm barrel is too short")
    estimated = [] if thread_length_mm else [
        f"barrel thread length ({'a guess' if guessed else 'the SAAMI drawing'}, not this barrel)"]

    bore = 1000 * math.sqrt(4 * cartridge.bore_area / math.pi)
    # The barrel model's chamber: a straight tube as long and as big as the space behind the seated bullet.
    chamber_load = load_id or next(iter(cartridge.loads))
    volume, seat = cartridge.chamber(cartridge.load(chamber_load))
    chamber = (1000 * seat, 1000 * math.sqrt(4 * volume / seat / math.pi))
    if not load_id and len(cartridge.loads) > 1:
        estimated.append(f"chamber (for the {chamber_load} load)")
    issues = []
    wall = (thread.external_minor_mm - 1000 * cartridge.groove_diameter) / 2
    if wall < 0.8:
        issues.append(Issue("error" if wall <= 0 else "warning", "thin_barrel",
                            f"a {thread.id} thread leaves {max(wall, 0):.2f} mm of barrel wall over a {cartridge.name} bore"))
    seats, stack_issues = _stack(chosen, thread, thread_length)
    issues += stack_issues

    can, parts, placed = None, [], []
    if can_path is not None:
        can_thread = chosen[-1].can_thread if chosen else thread
        can = open_can(can_path, units, axis, mount_end, can_thread)
        issues += can.issues
        if seat_z is None:
            flange = max(chosen[-1].flange_od_mm if chosen else barrel_od_mm, can_thread.major_mm + 0.5) / 2
            seat_z = _seat_z(can, flange)
        engaged = chosen[-1].can_thread_length_mm if chosen else thread_length
        hole_issues, seal = _check_hole(can, can_thread, seat_z, engaged, threads)
        issues += hole_issues
        if seal:
            parts.append(tube(seat_z, seat_z + engaged, seal, can_thread.major_mm / 2 - 0.3))
    shoulder = (seat_z or 0.0) - seats[-1]
    if muzzle_z is not None:
        moved = muzzle_z - thread_length - shoulder
        if can is not None and abs(moved) > 0.05:
            issues.append(Issue("warning", "muzzle_override", f"the muzzle was moved {moved:+.1f} mm from where the stack puts it"))
        shoulder += moved
    muzzle = shoulder + thread_length
    for mount, offset in zip(chosen, seats):
        at = (seat_z or 0.0) - seats[-1] + offset
        made = mount_solid(mount)
        parts.append(made.translate([0, 0, at]))
        if mount.stl:
            rings, thread_issues = _fill_threads(mount, made, thread_length if not placed else placed[-1][0].can_thread_length_mm)
            parts += [ring.translate([0, 0, at]) for ring in rings]
            issues += thread_issues
        placed.append((mount, at))
        estimated += [f"{mount.id}: {name}" for name in mount.estimated]
    if chosen and can is not None:
        last, at = placed[-1]
        nose = last.nose_od_mm if last.nose_length_mm else last.can_thread.external_minor_mm
        tip, reach = (last.device["od_mm"] if last.device else nose) / 2, at + last.front_mm
        blocked = can.profile.first_below(tip - 0.05, start=seat_z + 1.0, stop=reach - 0.1)
        if blocked is not None and not last.stl:
            issues.append(Issue("warning", "mount_overlap", f"{last.id} reaches {reach - blocked:.1f} mm into the suppressor's first "
                                                            "wall, so it may not fit"))
    if can is not None and muzzle >= can.length:
        issues.append(Issue("error", "muzzle_outside", "the muzzle ends up past the front of the suppressor"))

    solid = _union(parts, can, issues)
    front = can.length if can is not None else muzzle
    rear = min(0.0, float(solid.vertices[:, 2].min())) if solid is not None else None
    bullets = bullets_of(cartridge, load_id)
    radius = max(b.diameter_m for b in bullets) * 500
    spots, bore_issues, volumes = [], [], {"chambers": [], "chamber_passages": []}
    if solid is not None:
        profile = meshes.bore_profile(solid) if parts else can.profile
        spots, bore_issues = check_bores(solid, muzzle, radius, placed, profile)
        if muzzle < front:
            volumes = _chambers(solid, profile, muzzle, max((z + m.front_mm for m, z in placed), default=-math.inf),
                                [(muzzle, thread.major_mm / 2), (shoulder, max(barrel_od_mm, thread.major_mm) / 2)])
    issues += bore_issues
    first = chosen[0] if chosen else None
    joints = [barrel_joint(thread, shoulder, min(barrel_od_mm, first.flange_od_mm) if first else barrel_od_mm,
                           on_muzzle=first is not None and first.registers_on == "muzzle")]
    joints_before = {}
    for mount, at in placed:
        added = mount_joints(mount, at)
        # The device screws to the barrel itself, so its bore sits behind the lock.
        joints_before[mount.id] = len(joints)
        joints += added
    clearance = add_worst_case(spots, bullets, Runout(tuple(joints)), yaw_deg, runout_mm, front, joints_before)
    issues += _worst_case_issue(clearance)
    if clearance:
        estimated += ["bullet yaw"] if yaw_deg is None else []
        estimated += ["mount runout"] if runout_mm is None else []
    if can is not None and not spots:
        issues.append(Issue("error", "no_bore", "found no bore ahead of the muzzle"))
    barrel = meshes.from_solid(barrel_solid(shoulder, muzzle, length, bore, thread.major_mm, barrel_od_mm, chamber))

    r3 = lambda v: None if v is None else round(float(v), 3)  # noqa: E731
    bores = [s["diameter_mm"] for s in spots if s["where"].startswith("bore ")] or [s["diameter_mm"] for s in spots]
    geometry = {
        "style": "uploaded" if can is not None else "bare", "units": "mm",
        "od_mm": r3(can.od if can else thread.major_mm), "length_mm": r3(can.length if can else 0),
        "bore_mm": r3(min(bores) if bores else bore),
        "muzzle_z_mm": r3(muzzle), "front_z_mm": r3(front), "rear_z_mm": r3(rear if rear is not None else shoulder),
        "barrel_length_mm": r3(length), "barrel_bore_mm": r3(bore), "barrel_od_mm": r3(thread.major_mm),
        "barrel_body_od_mm": r3(max(barrel_od_mm, thread.major_mm)), "barrel_shoulder_z_mm": r3(shoulder),
        "barrel_chamber_length_mm": r3(chamber[0]), "barrel_chamber_bore_mm": r3(chamber[1]),
        "location_in_fluid_mm": [7.31, 27.13, round(front + 21.7, 2)],
        "cartridge": {"id": cartridge.id, "bullet_diameter_mm": r3(2 * radius), "load": load_id},
        "mount": {
            "barrel_thread": thread.id, "barrel_thread_length_mm": r3(thread_length), "can_seat_z_mm": r3(seat_z),
            "stack": [{
                "id": m.id, "name": m.name, "kind": m.kind, "barrel_thread": m.barrel_thread.id, "can_thread": m.can_thread.id,
                "barrel_seat_z_mm": r3(z), "can_seat_z_mm": r3(z + m.seat_offset_mm), "front_z_mm": r3(z + m.front_mm),
                "bore_mm": r3(m.device["bore_mm"] if m.device else m.bore_mm), "estimated": m.estimated,
                **({"can_thread_length_mm": r3(m.can_thread_length_mm)} if m.stl else {}),
            } for m, z in placed],
        },
        "bore_clearance": spots, "clearance": clearance, **volumes,
        "estimated": estimated,
        "files": {"can": "can.stl" if solid is not None else None, "barrel": "barrel.stl"},
    }
    if can is not None:
        geometry["source"] = {
            "file": Path(can_path).name, "sha256": hashlib.sha256(Path(can_path).read_bytes()).hexdigest(),
            "units": can.units, "units_sure": can.units_sure, "exit_direction": can.source_axis,
            "mount_end_sure": can.mount_end_sure, "solids": can.solids,
        }
    geometry["warnings"] = [i.message for i in issues if i.level == "warning"]
    return Prepared(geometry, solid, barrel, issues)


def inspect(can_path: Path, units: str = "auto", axis=None, mount_end: str = "auto", cartridge_id: str | None = None,
            load_id: str | None = None, runout_mm: float | None = None, yaw_deg: float | None = None,
            data_dir: Path = DATA_DIR) -> dict:
    """What the file is, before a mount is chosen. A cartridge adds the bullet clearance, for a typical mount of the suggested kind."""
    if cartridge_id is None and (load_id or runout_mm is not None or yaw_deg is not None):
        raise ValueError("a load, runout or yaw needs a cartridge")
    can = open_can(can_path, units, axis, mount_end)
    threads = load_threads(data_dir)
    seats = {}
    for name, radius in (("hub", 18.0), ("barrel", BARREL_BODY_OD_MM / 2)):
        try:
            z = _seat_z(can, radius)
        except GeometryError:
            continue
        typical, _ = _hole_after(can, z, 10.0)
        seats[name] = {"seat_z_mm": round(z, 2), "hole_mm": round(2 * typical, 2),
                       "threads": [t.id for t in threads.values() if t.fits_hole(typical)]}
    start = min((s["seat_z_mm"] for s in seats.values()), default=0.0)
    hub = "1-3/8x24" in seats.get("hub", {}).get("threads", ())
    direct = any(threads[t].major_mm < 20 for t in seats.get("barrel", {}).get("threads", ()))
    bores = meshes.tight_spots(can.profile, start)
    spots, clearance = None, None
    seat = seats.get("hub" if hub else "barrel", {}).get("seat_z_mm", 0.0)
    if hub:
        mount = generic_mount(threads["1/2x28"], threads["1-3/8x24"])
        at = seat - mount.seat_offset_mm
        muzzle = at + mount.barrel_thread.length_for("pistol")[0]
        # The mount isn't in the mesh, so its thread plugs the hole.
        front, plugs = at + mount.front_mm, [(at + mount.front_mm, mount.can_thread.major_mm / 2)]
        volumes = _chambers(can.mesh, can.profile, max(muzzle, front), front, plugs)
    else:
        fits = [threads[t] for t in seats.get("barrel", {}).get("threads", ()) if threads[t].major_mm < 20]
        thread = fits[0] if fits else threads["1/2x28"]
        muzzle = seat + thread.length_for("pistol")[0]
        volumes = _chambers(can.mesh, can.profile, muzzle, -math.inf, [(muzzle, thread.major_mm / 2), (seat, BARREL_BODY_OD_MM / 2)])
    if cartridge_id is not None:
        # The first run of tight bore at the seat is the threaded hole itself.
        ahead = [s for s in bores if s["from_mm"] > seat + 1]
        spots = [{"where": f"bore {i}", "z_mm": round(s["z_mm"], 2), "diameter_mm": round(2 * s["radius"], 3)} for i, s in enumerate(ahead, 1)]
        bullets = bullets_of(load_cartridge(cartridge_id, data_dir), load_id)
        _centered(spots, max(b.diameter_m for b in bullets) * 500)
        if hub:
            joints = [barrel_joint(mount.barrel_thread, at, BARREL_BODY_OD_MM), *mount_joints(mount, at)]
        else:
            joints = [barrel_joint(thread, seat, BARREL_BODY_OD_MM)]
        clearance = add_worst_case(spots, bullets, Runout(tuple(joints)), yaw_deg, runout_mm, can.length)
    return {
        "file": Path(can_path).name, "units": can.units, "units_sure": can.units_sure, "exit_direction": can.source_axis,
        "mount_end_sure": can.mount_end_sure, "solids": can.solids, "length_mm": round(can.length, 2), "od_mm": round(can.od, 2),
        "rear_hole_mm": round(can.rear_hole_mm, 2), "front_hole_mm": round(can.front_hole_mm, 2), "mount_candidates": seats,
        "suggested_mount": "hub" if hub else "direct" if direct else None,
        "bores": [{"z_mm": round(s["z_mm"], 2), "diameter_mm": round(2 * s["radius"], 2)}
                  for s in bores],
        "bore_clearance": spots, "clearance": clearance, **volumes,
        "mesh_check": meshes.mesh_check(can.mesh), "notes": [i.message for i in can.issues],
    }
