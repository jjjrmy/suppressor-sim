"""`ssim geometry ...` and `ssim mounts ...`"""

import argparse
import json
from pathlib import Path

from ssim.ballistics.data import cartridge_ids
from ssim.geometry import mesh as meshes
from ssim.geometry import plain
from ssim.geometry.clearance import DEFAULT_YAW_DEG
from ssim.geometry.library import (
    GENERIC_ADAPTERS,
    build_mount,
    form_schema,
    generic_mount,
    load_mount,
    load_threads,
    read_entries,
)
from ssim.geometry.prep import BARREL_BODY_OD_MM, inspect, prepare
from ssim.geometry.section import AXES, EXITS, read_section
from ssim.geometry.solids import mount_solid


def register(subparsers) -> None:
    geometry = subparsers.add_parser("geometry", help="turn a can file (STL or STEP) into the solver's input")
    commands = geometry.add_subparsers(dest="geometry_command", required=True)
    p = _command(commands, "inspect", _inspect, "Show what a can file (STL or STEP) holds: units, bore, mount end, bores and faults.")
    p.add_argument("can", type=Path)
    p.add_argument("--cartridge", choices=cartridge_ids(), help="also check that this cartridge's bullets clear the bores")
    p.add_argument("--load", help="check this load's bullet; default: the cartridge's worst")
    _can_arguments(p)
    _clearance_arguments(p)

    p = _command(commands, "prep", _prep, "Write can.stl, barrel.stl and geometry.json. Exits 1 without writing on an error.")
    p.add_argument("can", type=Path, nargs="?", help="leave out for a bare muzzle")
    p.add_argument("--cartridge", required=True, choices=cartridge_ids())
    p.add_argument("--load", help="check clearance for this load's bullet; default: the cartridge's worst")
    p.add_argument("--barrel-length", type=float, metavar="MM", help="breech face to muzzle; default: the cartridge's")
    p.add_argument("--barrel-thread", help="e.g. 1/2x28; default: the mount's")
    p.add_argument("--thread-length", type=float, metavar="MM", help="barrel shoulder to muzzle; default: typical for the thread")
    p.add_argument("--barrel-od", type=float, default=BARREL_BODY_OD_MM, metavar="MM", help="barrel body behind the shoulder")
    p.add_argument("--mount", action="append", default=[],
                   help="library id, generic:<barrel>:<can>, or a YAML/JSON file. Repeat from the barrel to the can; "
                        "leave out when the barrel screws straight into the can")
    p.add_argument("--seat-z", type=float, metavar="MM", help="where the mount rests on the can, from its rear face")
    p.add_argument("--muzzle-z", type=float, metavar="MM", help="put the muzzle here instead of where the stack does")
    _can_arguments(p)
    _clearance_arguments(p)
    p.add_argument("--out", type=Path, required=True)

    p = _command(commands, "section", _section, "Turn a half-section drawing (PNG, JPG or SVG) into section.stl and section.json.")
    p.add_argument("drawing", type=Path)
    p.add_argument("--length", type=float, metavar="MM", help="the can's overall length; sets the scale")
    p.add_argument("--od", type=float, metavar="MM", help="the can's outside diameter; sets the scale, or finds the axis when the length is given too")
    p.add_argument("--axis", default="auto", help=f"where the bore's center line is, with the exit to the right: {', '.join(AXES)} or a pixel row")
    p.add_argument("--exit", choices=EXITS, default="right", help="which side of the drawing the bullet leaves by")
    p.add_argument("--invert", action="store_true", help="the metal is lighter than the background")
    p.add_argument("--json", action="store_true")
    p.add_argument("--out", type=Path, required=True)

    p = _command(commands, "plain", _plain, "Write a made-up 9mm can to try the commands on: can.stl, barrel.stl and geometry.json.")
    p.add_argument("name", choices=(*plain.NAMES, "bare"), nargs="?", default="plain")
    p.add_argument("--out", type=Path, required=True)

    mounts = subparsers.add_parser("mounts", help="threads, adapters and mounts")
    commands = mounts.add_subparsers(dest="mounts_command", required=True)
    p = _command(commands, "list", _list, "List the threads and mounts.")
    p.add_argument("--json", action="store_true")
    p = _command(commands, "show", _show, "Show a mount's dimensions and where each one comes from.")
    _mount_arguments(p)
    p = _command(commands, "export", _export, "Write a mount's solid as an STL.")
    _mount_arguments(p)
    p.add_argument("--out", type=Path, required=True)
    _command(commands, "schema", _schema, "Print the JSON Schema for a custom mount.")


def _command(commands, name: str, run, text: str) -> argparse.ArgumentParser:
    parser = commands.add_parser(name, help=text, description=text)
    parser.set_defaults(run=run)
    return parser


def _can_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--units", choices=("auto", *meshes.UNITS), default="auto")
    p.add_argument("--axis", default="auto", help="bore direction in the file: auto, x, y, z, -z or x,y,z")
    p.add_argument("--mount-end", choices=("auto", "rear", "front"), default="auto",
                   help="which end of the bore axis mounts: its low end (rear) or its high end (front)")
    p.add_argument("--json", action="store_true", help="print the full report as JSON")


def _clearance_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--runout", type=float, metavar="MM",
                   help="how far off centre the front of the can sits, per side; default: typical for the mount")
    p.add_argument("--yaw", type=float, metavar="DEG", help=f"bullet tilt as it leaves the muzzle; default: {DEFAULT_YAW_DEG}")


def _print_clearance(spots: list[dict], clearance: dict | None) -> None:
    for spot in spots:
        print(f"  {spot['where']:<24} z = {spot['z_mm']:7.2f}  {spot['diameter_mm']:6.2f} mm  centered "
              f"{spot['clearance_per_side_mm']:+.2f}, worst case {spot['worst_gap_per_side_mm']:+.2f} mm per side  {spot['verdict']}")
    if clearance:
        print(f"  worst case: {clearance['verdict']}, with {clearance['yaw_deg']:g} deg of tilt on {clearance['bullet']} "
              f"and {clearance['runout_at_front_mm']:.2f} mm of runout at the front")


def _print_chambers(report: dict) -> None:
    for c in report["chambers"]:
        print(f"  {c['id']:<16} z = {c['z_from_mm']:.1f} to {c['z_to_mm']:.1f} mm, {c['volume_mm3'] / 1000:.1f} cm3, then a {c['bore_mm']:.2f} mm bore")
    for p in report["chamber_passages"]:
        print(f"  side passage     {p['volume_mm3'] / 1000:.1f} cm3, joins {', '.join(p['connects'])}")


def _mount_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("mount")
    p.add_argument("--barrel-thread", help="needed when the mount comes in several")


def _inspect(args) -> int:
    report = inspect(args.can, args.units, args.axis, args.mount_end, args.cartridge, args.load, args.runout, args.yaw)
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    print(f"{report['file']}: {report['length_mm']} x {report['od_mm']} mm, units {report['units']}"
          f"{'' if report['units_sure'] else ' (unsure)'}")
    print(f"  exit direction   {report['exit_direction']}")
    print(f"  holes            rear {report['rear_hole_mm']} mm, front {report['front_hole_mm']} mm")
    print(f"  mounts by        {report['suggested_mount'] or 'unknown'}")
    for name, seat in report["mount_candidates"].items():
        print(f"  {name + ' seat':<16} z = {seat['seat_z_mm']} mm, hole {seat['hole_mm']} mm, fits {', '.join(seat['threads']) or 'no known thread'}")
    for bore in report["bores"]:
        print(f"  bore             z = {bore['z_mm']} mm, {bore['diameter_mm']} mm")
    _print_clearance(report["bore_clearance"] or [], report["clearance"])
    _print_chambers(report)
    for note in report["notes"]:
        print(f"  note: {note}")
    return 0


def _plain(args) -> int:
    plain.prepared(args.out, None if args.name == "bare" else args.name)
    print(f"wrote {args.out}")
    return 0


def _prep(args) -> int:
    result = prepare(
        args.can, args.cartridge, args.barrel_length, args.mount, args.barrel_thread, args.thread_length, args.load,
        args.units, args.axis, args.mount_end, args.seat_z, args.muzzle_z, args.barrel_od,
        args.runout, args.yaw)
    checks = result.write(args.out) if result.ok else None
    if args.json:
        print(json.dumps({"ok": result.ok, "issues": [vars(i) for i in result.issues], "geometry": result.geometry}, indent=2))
        return 0 if result.ok else 1
    g = result.geometry
    print(f"muzzle z = {g['muzzle_z_mm']} mm, barrel shoulder z = {g['barrel_shoulder_z_mm']} mm, front z = {g['front_z_mm']} mm")
    for part in g["mount"]["stack"]:
        print(f"  {part['id']}: {part['barrel_thread']} to {part['can_thread']}, z = {part['barrel_seat_z_mm']} to {part['front_z_mm']} mm")
    _print_clearance(g["bore_clearance"], g["clearance"])
    _print_chambers(g)
    if g["estimated"]:
        print(f"  estimated: {', '.join(g['estimated'])}")
    for issue in result.issues:
        print(f"{issue.level}: {issue.message}")
    if checks:
        print(f"wrote {args.out}: " + ", ".join(f"{k}.stl {c['triangles']} triangles, {c['open_edges']} open edges" for k, c in checks.items()))
    return 0 if result.ok else 1


def _section(args) -> int:
    section = read_section(args.drawing, args.length, args.od, args.axis, args.exit, args.invert)
    check = section.write(args.out)
    if args.json:
        print((args.out / "section.json").read_text(), end="")
        return 0
    print(f"{args.drawing.name}: {section.length_mm:.2f} mm long, {section.od_mm:.2f} mm wide, {section.bore_mm:.2f} mm bore, "
          f"{section.mm_per_pixel:.3f} mm per pixel")
    for note in section.notes:
        print(f"warning: {note}")
    print(f"wrote {args.out}: section.stl {check['triangles']} triangles, {check['open_edges']} open edges, and section.json")
    return 0


def _rows() -> list[dict]:
    threads = load_threads()
    rows = []
    for pair in GENERIC_ADAPTERS:
        m = generic_mount(threads[pair[0]], threads[pair[1]])
        rows.append((m, [pair[0]]))
    for thread in threads.values():
        if thread.major_mm < 20:
            rows.append((generic_mount(thread, threads["1-3/8x24"]), [thread.id]))
    for doc in read_entries().values():
        variants = [build_mount(doc, threads, t) for t in doc["barrel_threads"]]
        rows.append((variants[0], [v.barrel_thread.id for v in variants]))
    return [{
        "id": m.id, "name": m.name, "brand": m.brand, "part_number": m.part_number, "kind": m.kind, "barrel_threads": offered,
        "can_thread": m.can_thread.id, "added_length_mm": round(m.seat_offset_mm, 2),
        "sourced": sorted(k for k, v in m.provenance.items() if not v.get("estimate")), "estimated": m.estimated,
    } for m, offered in rows]


def _list(args) -> int:
    threads, rows = load_threads(), _rows()
    if args.json:
        print(json.dumps({"threads": [vars(t) for t in threads.values()], "mounts": rows}, indent=2))
        return 0
    print("Threads")
    for t in threads.values():
        print(f"  {t.id:<12} {t.major_mm:6.2f} x {t.pitch_mm:.3f} mm  {'left ' if t.left_hand else 'right'}  {t.typical_use}")
    print("\nMounts (sourced/all dimensions)")
    for r in rows:
        total = len(r["sourced"]) + len(r["estimated"])
        print(f"  {r['id']:<34} {', '.join(r['barrel_threads'])} to {r['can_thread']}  {len(r['sourced'])}/{total}  {r['name']}")
    return 0


def _show(args) -> int:
    m = load_mount(args.mount, args.barrel_thread)
    print(f"{m.name} ({m.id}), {m.barrel_thread.id} to {m.can_thread.id}")
    values = dict(m.dimensions) | {f"device.{k}": v for k, v in (m.device or {}).items()}
    for name, value in values.items():
        origin = m.provenance.get(name, {})
        if origin.get("estimate"):
            text = f"estimate: {origin['note']}"
        elif origin:
            text = f"{origin.get('note', '')} [{m.sources[origin['source']]['url']}]".strip()
        else:
            text = "default"
        print(f"  {name:<26} {value:>8g}  {text}")
    if m.note:
        print(f"  {m.note}")
    return 0


def _export(args) -> int:
    solid = meshes.from_solid(mount_solid(load_mount(args.mount, args.barrel_thread)))
    check = meshes.mesh_check(meshes.write_stl(solid, args.out))
    print(f"wrote {args.out}: {check['triangles']} triangles, {check['open_edges']} open edges")
    return 0


def _schema(args) -> int:
    print(json.dumps(form_schema(), indent=2))
    return 0
