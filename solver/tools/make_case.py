"""Write a solver input file for a geometry folder.

kit mode repeats the OpenFOAM kit's start: no bullet, propellant properties everywhere, the bore full of
muzzle-exit gas. bullet mode starts from a barrel-model handoff.json.
"""
import argparse
import json
import os
import re
import sys
from array import array
from math import ceil, hypot, log2
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BULLET_R = 0.00451  # used when there is no hand-off, m
KIT_GAS = {"gamma": 1.24, "R": 346.43594241666665}


def radii(stl):
    """Distance from the bore axis and z of every vertex, in m; three in a row make a triangle."""
    data = stl.read_bytes()
    n = int.from_bytes(data[80:84], "little")
    if len(data) == 84 + 50 * n:
        xyz = array("f", b"".join(data[84 + 50 * i + 12:84 + 50 * i + 48] for i in range(n)))
    else:
        xyz = [float(v) for m in re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data) for v in m]
    if not len(xyz):
        raise SystemExit(f"{stl}: no triangles found")
    return [r / 1e3 for r in map(hypot, xyz[0::3], xyz[1::3])], [z / 1e3 for z in xyz[2::3]]


def tight_bores(r, z, bullet_r, limit=0.0011):
    """[z0, z1, bore radius] wherever the can comes within `limit` of the bullet."""
    spans = []
    for i in range(0, len(r), 3):
        if max(r[i:i + 3]) < bullet_r + limit and max(z[i:i + 3]) > min(z[i:i + 3]):
            spans.append([min(z[i:i + 3]), max(z[i:i + 3]), min(r[i:i + 3])])
    out = []
    for s in sorted(spans):
        if out and s[0] <= out[-1][1] + 0.002:
            out[-1] = [out[-1][0], max(out[-1][1], s[1]), min(out[-1][2], s[2])]
        else:
            out.append(s)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("geometry", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--mode", choices=("kit", "bullet"), default="kit")
    ap.add_argument("--handoff", type=Path)
    ap.add_argument("--fine-level", type=int, default=5, help="base / 2^n in the bore and can")
    ap.add_argument("--base", type=float, default=0.024, help="coarsest cell, m")
    ap.add_argument("--core-level", type=int, default=0, help="level along the bore axis inside the can")
    ap.add_argument("--core-radius", type=float, default=0.014, help="m")
    ap.add_argument("--gap-cells", type=float, default=0, help="cells wanted between the bullet and each baffle bore")
    ap.add_argument("--port-mm", type=float, default=1, metavar="MM",
                    help="cells in the can's side ports, with coarser ones in the sleeves behind them; 1, the default, adds none")
    ap.add_argument("--turb", choices=("none", "ke"), default="ke")
    ap.add_argument("--jet-level", type=int, default=3)
    ap.add_argument("--near-level", type=int, default=2, help="level within 170 mm of the exit")
    ap.add_argument("--far-level", type=int, default=1, help="level out to the 300 mm probes")
    ap.add_argument("--path-level", type=int, default=0, help="level along the bullet's path past the exit")
    ap.add_argument("--path-length", type=float, default=0.15, help="m past the exit")
    ap.add_argument("--stop", type=float, default=7.5e-3)
    ap.add_argument("--slice-dt", type=float, default=2.5e-5, help="mid-plane output interval, s; the section view plays from these")
    ap.add_argument("--field-dt", type=float, default=4e-5, help="3D output interval, s; 0 turns it off")
    ap.add_argument("--field-dt-late", type=float, default=2.5e-4)
    ap.add_argument("--field-switch", type=float, default=1e-3, help="s after which the late interval applies")
    ap.add_argument("--field-level", type=int, default=4)
    ap.add_argument("--wide-level", type=int, default=3, help="level of the larger 3D box that follows the plume; -1 turns it off")
    ap.add_argument("--slice-dt-late", type=float, default=1e-4)
    ap.add_argument("--slice-switch", type=float, default=1.5e-3, help="s after which the late interval applies")
    yes_no = argparse.BooleanOptionalAction
    ap.add_argument("--friction", action=yes_no, help="wall friction; on in bullet mode")
    ap.add_argument("--spin", action=yes_no, help="turn the bullet as the rifling did; on with friction in bullet mode")
    ap.add_argument("--free-bullet", action=yes_no, help="let the gas change the bullet's speed after the muzzle; on in bullet mode")
    ap.add_argument("--rifling", action=yes_no, help="make the bore wall steer the gas along the grooves; on with spin")
    ap.add_argument("--wall-K", type=float, default=300, help="wall temperature, with friction; 0 means walls take no heat")
    ap.add_argument("--record", action=yes_no, help="sound surface, chambers, wall heat and live values; on in bullet mode")
    ap.add_argument("--max-wall", type=float, default=6 * 3600, help="s")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="extra input line")
    a = ap.parse_args()
    if not 0.1 <= a.port_mm <= 1:
        raise SystemExit("--port-mm must be from 0.1 to 1")
    a.friction = a.mode == "bullet" if a.friction is None else a.friction
    a.record = a.mode == "bullet" and a.friction if a.record is None else a.record
    a.spin = a.mode == "bullet" and a.friction if a.spin is None else a.spin
    if (a.spin or a.record) and not a.friction:
        raise SystemExit("--spin and --record need --friction")
    a.rifling = a.spin if a.rifling is None else a.rifling
    if a.rifling and not a.spin:
        raise SystemExit("--rifling needs --spin and a hand-off")

    g = json.loads((a.geometry / "geometry.json").read_text())
    missing = [k for k in ("muzzle_z_mm", "front_z_mm", "barrel_length_mm", "barrel_bore_mm") if g.get(k) is None]
    if missing:
        raise SystemExit(f"{a.geometry}/geometry.json: missing {', '.join(missing)}")
    muzzle = g["muzzle_z_mm"] / 1e3
    breech = muzzle - g["barrel_length_mm"] / 1e3
    has_can = (a.geometry / "can.stl").exists()
    exit_z = g["front_z_mm"] / 1e3 if has_can else muzzle
    # A joined mount can stick out behind the can's rear face.
    rear = min(0.0, (g.get("rear_z_mm") or 0) / 1e3) - 0.002
    # Every variant is meshed as far as the longest can, like the kit.
    ref = max(exit_z, muzzle + 0.1653)
    zlo = breech - 0.03
    base = a.base
    nz = 8 * ceil((ref + 0.40 - zlo) / base / 8)
    nxy = 8 * ceil(0.96 / base / 8 - 1e-9)
    half = nxy * base / 2
    rel = lambda p: os.path.relpath(p.resolve(), ROOT)

    zones = {
        "far": ("box", [-0.34, -0.34, muzzle - 0.06, 0.34, 0.34, ref + 0.34], 1),
        "near": ("sphere", [0, 0, exit_z, 0.17], a.near_level),
        "jet": ("cyl", [0.04, exit_z - 0.005, exit_z + 0.12], a.jet_level),
        # Its edge falls inside the barrel wall, where nothing flows.
        "bore": ("cyl", [max(g["barrel_bore_mm"], g.get("barrel_chamber_bore_mm") or 0) / 2e3 + 0.0008, breech - 0.004, muzzle + 0.002], a.fine_level),
    }
    # The sound surface: outside the jet, and as far out as the 4 mm cells reach.
    sound = {"radius": 0.24, "z0": min(rear, muzzle - 0.02) - 0.01, "z1": exit_z + 0.2}
    if a.far_level > 1:
        # Tighter than the box, and stretched back to the probe beside the muzzle.
        zones["blast"] = ("sphere", [0, 0, exit_z, 0.32], a.far_level)
        zones["side"] = ("cyl", [0.32, min(muzzle - 0.02, sound["z0"] - 0.008 if a.record else muzzle), exit_z], a.far_level)
    if has_can:
        can_r, can_z = radii(a.geometry / "can.stl")
        zones["can"] = ("cyl", [max(can_r) + 0.001, rear, exit_z + 0.002], a.fine_level)
    if a.path_level:
        zones["path"] = ("cyl", [0.009, exit_z - 0.005, exit_z + a.path_length], a.path_level)

    if has_can and a.core_level:
        zones["core"] = ("cyl", [a.core_radius, muzzle - 0.002, exit_z + 0.002], a.core_level)
    until_exit = []
    if has_can and a.gap_cells:
        bullet_r = BULLET_R
        if a.handoff:
            bullet_r = max(p[1] for p in json.loads(a.handoff.read_text())["bullet"]["outline_m"])
        for i, (z0, z1, r) in enumerate(tight_bores(can_r, can_z, bullet_r)):
            level = ceil(log2(base * a.gap_cells / (r - bullet_r)) - 1e-9)
            dx = base / 2 ** level
            zones[f"gap{i}"] = ("cyl", [r + 2 * dx, z0 - 4 * dx, z1 + 4 * dx, bullet_r - 3 * dx], level)
            until_exit.append(f"gap{i}")
            print(f"gap at z = {z0 * 1e3:.1f} to {z1 * 1e3:.1f} mm: {(r - bullet_r) * 1e3:.2f} mm, {(r - bullet_r) / dx:.1f} cells")
    if has_can and a.port_mm < 1:
        # Only this needs the package, so the rest still runs on plain Python. Installed, it is on the path already.
        sys.path.append(str(ROOT / "src"))
        from ssim.geometry import ports

        for i, (kind, v, cell) in enumerate(ports.zones(ports.of_folder(a.geometry), a.port_mm)):
            zones[f"port{i}"] = (kind, [float(x) / 1e3 for x in v], ceil(log2(base * 1e3 / cell) - 1e-9))
        print(f"{sum(z.startswith('port') for z in zones)} zones around ports and sleeves")
    top = max(z[2] for z in zones.values())

    s = 0.000113  # kit probes sit just off the axis
    r2 = 2 ** -0.5
    probes = {}
    for r in (0.15, 0.30):
        n = f"r{round(r * 1000)}"
        probes[n + "_a0"] = [s, s, exit_z + r]
        probes[n + "_a45"] = [r * r2 + s, s, exit_z + r * r2]
        probes[n + "_a90"] = [r + s, s, exit_z]
    # 150 mm ahead like r150_a0, but clear of the bullet and the strongest part of its wave.
    probes["r150_front"] = [0.03, s, exit_z + 0.15]
    probes["lat300_muzzle"] = [0.30 + s, s, muzzle]
    probes |= {"breech": [s, s, breech + 0.003], "mid": [s, s, breech + g["barrel_length_mm"] / 2e3],
               "muzzle": [s, s, muzzle - 0.003]}

    stl = [a.geometry / "barrel.stl"] + ([a.geometry / "can.stl"] if has_can else [])
    p = {
        "amr.n_cell": [nxy, nxy, nz], "amr.max_level": top, "amr.ref_ratio": [2] * max(top, 1), "amr.blocking_factor": 8,
        "amr.max_grid_size": 32 if has_can else 16, "amr.n_error_buf": 0, "amr.grid_eff": 0.95,
        "geometry.coord_sys": 0, "geometry.is_periodic": [0, 0, 0],
        "geometry.prob_lo": [-half, -half, zlo], "geometry.prob_hi": [half, half, zlo + nz * base],
        "solid.stl": [rel(f) for f in stl],
        "run.stop_time": a.stop, "run.slice_dt": a.slice_dt, "run.wall_limit_s": a.max_wall, "run.diag_int": 200,
        "run.plane_z": exit_z, "turb.model": a.turb, "run.out": rel(a.output.with_suffix("")),
        "refine.zones": list(zones),
    }
    for name, (kind, v, level) in zones.items():
        p[f"refine.{name}.{kind}"] = v
        p[f"refine.{name}.level"] = level
    if until_exit:
        # Only the moving bullet needs these cells, and they make the time step several times smaller.
        p |= {f"refine.{name}.until_exit": 1 for name in until_exit} | {"refine.drop_z": exit_z + 0.005}
    if a.field_dt > 0:
        # Room for the plume to spread and for the bullet's last stretch of barrel. A bare run reaches as far as a can would.
        # Just inside the cell faces, which can round to one cell more.
        r = max(zones["can"][1][0] if has_can else 0, 0.04)
        p |= {"field.box": [1e-5 - r, 1e-5 - r, min(rear, muzzle - 0.07), r - 1e-5, r - 1e-5, ref + 0.08], "field.level": a.field_level,
              "field.dt": a.field_dt, "field.dt_late": a.field_dt_late, "field.switch_time": a.field_switch}
        if a.mode == "bullet":
            p["field.gas"] = 1
            if a.record and has_can:
                p["field.wall_level"] = a.fine_level
        if a.wide_level >= 0:
            w = 0.12 - 1e-5
            p |= {"field.wide_box": [-w, -w, exit_z - 0.06, w, w, ref + 0.2], "field.wide_level": a.wide_level}
    if a.slice_dt_late:
        p |= {"run.slice_dt_late": a.slice_dt_late, "run.slice_switch": a.slice_switch}
    if a.friction:
        p |= {"wall.friction": 1, "wall.temperature": float(a.wall_K)}
    if a.record:
        p |= {f"surface.{k}": v for k, v in sound.items()} | {"record.on": 1}
        if has_can:
            # Outside air is weighed up to 10 mm behind the front face: FRONT_MM in src/ssim/results/flow.py.
            p |= {"record.rear": rear + 0.002, "record.radius": g["od_mm"] / 2e3 - 0.0005, "record.front": exit_z - 0.010}
            chambers = g.get("chambers") or []
            if chambers:
                p["record.chambers"] = [c["id"] for c in chambers]
                p["record.edges"] = [chambers[0]["z_from_mm"] / 1e3] + [c["z_to_mm"] / 1e3 for c in chambers]
                for c in chambers:
                    middle = [c["bore_mm"] / 2 + 1, 0, (c["z_from_mm"] + c["z_to_mm"]) / 2]
                    p[f"record.{c['id']}.at"] = [v / 1e3 for v in c["probe_mm"] or middle]
            else:
                print("no chambers in geometry.json: run `ssim geometry prep` again to record them")
    if a.mode == "kit":
        m = json.loads((ROOT / "reference/openfoam-kit/summary.json").read_text())["bare"]["muzzle_state"]
        p |= {"gas.gamma_air": KIT_GAS["gamma"], "gas.R_air": KIT_GAS["R"], "gas.gamma_gas": KIT_GAS["gamma"],
              "gas.R_gas": KIT_GAS["R"], "gas.p_ambient": 101325, "gas.T_ambient": 300,
              "init.regions": "bore", "init.bore.cyl": [0.0056, breech - 0.001, muzzle], "init.bore.p": m["p_Pa"],
              "init.bore.T": m["T_K"], "init.bore.Y": 1, "init.bore.w0": 0, "init.bore.w1": 320.04,
              # The solver ignores these. They tell `ssim pack` what the kit's starting gas is from.
              "case.cartridge": "9mm-luger", "case.load": "147-kit"}
    else:
        p |= {"bullet.handoff": rel(a.handoff), "bullet.muzzle_z": muzzle, "bullet.spin": int(a.spin),
              "bullet.free": int(a.free_bullet is not False)}
        if a.rifling:
            p["rifling.on"] = 1
    p["probe.names"] = list(probes)
    p |= {f"probe.{k}": v for k, v in probes.items()}

    p |= dict(kv.split("=", 1) for kv in a.set)

    a.output.parent.mkdir(parents=True, exist_ok=True)
    fmt = lambda v: f"{v:.10g}" if isinstance(v, float) else str(v)
    a.output.write_text("# Run from the repo root. Written by solver/tools/make_case.py.\n" + "".join(
        f"{k} = {' '.join(map(fmt, v)) if isinstance(v, list) else fmt(v)}\n" for k, v in p.items()))


if __name__ == "__main__":
    main()
