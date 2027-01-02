"""`ssim rom ...`"""

import json
import shutil
import subprocess
import warnings
from pathlib import Path

from ssim.ballistics.data import cartridge_ids, load_cartridge, load_powder
from ssim.ballistics.handoff import at_velocity, build
from ssim.ballistics.units import FOOT, INCH
from ssim.rom.calibrate import compare_rom_to_cfd, read_gcsim_summary
from ssim.rom.inputs import can_of, shot_of_handoff

RUNNER = Path(__file__).with_name("cli.mjs")
SHAPE = ("front_z_mm", "rear_z_mm", "od_mm", "max_od_mm")


def estimate(geometry: dict, cartridge: str, load: str, barrel_in: float, handoff: dict | None = None) -> dict:
    """The same numbers the app shows: both run the bundled model."""
    node = shutil.which("node")
    if node is None:
        raise ValueError("the estimate runs in Node.js; install version 22 or newer from https://nodejs.org and try again")
    can = can_of(geometry) | {k: geometry[k] for k in SHAPE if geometry.get(k) is not None}
    setup = {"can": can, "cartridge": cartridge, "load": load, "barrel_in": barrel_in}
    if handoff:
        setup["shot"] = shot_of_handoff(handoff)
    done = subprocess.run([node, str(RUNNER)], input=json.dumps(setup), capture_output=True, text=True, check=False)
    if done.returncode:
        raise ValueError(f"the estimate failed: {done.stderr.strip()}")
    result = json.loads(done.stdout)
    if "error" in result:
        raise ValueError(result["error"])
    return result


def register(subparsers) -> None:
    p = subparsers.add_parser("rom", help="instant estimate of a can, no 3D run",
                              description="Estimate chamber pressures, push on the bolt and dB in a moment. "
                                          "Not a simulation result. Needs Node.js 22 or newer.")
    p.add_argument("geometry", type=Path, help="folder or geometry.json from `ssim geometry prep`")
    p.add_argument("--cartridge", choices=cartridge_ids(), help="default: the geometry's")
    p.add_argument("--load", help="default: the geometry's")
    p.add_argument("--barrel-in", type=float, help="default: the geometry's barrel length")
    p.add_argument("--handoff", type=Path, help="folder or handoff.json to use instead of the load's data file")
    p.add_argument("--velocity-fps", type=float, help="your measured muzzle velocity; the charge is scaled to match it")
    p.add_argument("--compare", type=Path, help="compare the estimate against a finished .gcsim archive or JSON summary")
    p.add_argument("--json", action="store_true", help="print everything, with the traces")
    p.set_defaults(run=_run)


def _open(path: Path, name: str) -> dict:
    return json.loads((path / name if path.is_dir() else path).read_text())


def _shoot(cartridge_id: str, load_id: str, barrel: float, velocity_fps: float | None) -> dict:
    """A hand-off straight from the data files, so added and edited loads count."""
    cartridge = load_cartridge(cartridge_id)
    load = cartridge.load(load_id)
    powder = load_powder(load.powder_id)
    if velocity_fps:
        load = at_velocity(cartridge, load, powder, barrel, velocity_fps * FOOT)
    with warnings.catch_warnings():
        # Unburnt powder at the hand-off is expected in short barrels.
        warnings.simplefilter("ignore")
        return build(cartridge, load, powder, barrel, ahead="ambient")[0]


def _run(args) -> int:
    geometry = _open(args.geometry, "geometry.json")
    handoff = _open(args.handoff, "handoff.json") if args.handoff else None
    source, named = (handoff or {}).get("source", {}), geometry.get("cartridge") or {}
    cartridge = source.get("cartridge_id") or args.cartridge or named.get("id")
    load = source.get("load_id") or args.load or named.get("load")
    if not cartridge or not load:
        raise ValueError("give --cartridge and --load")
    if handoff and args.velocity_fps:
        raise ValueError("--velocity-fps can't change a finished hand-off; give it to `ssim ballistics handoff` instead")
    barrel = args.barrel_in or geometry["barrel_length_mm"] / 1e3 / INCH
    r = estimate(geometry, cartridge, load, barrel, handoff or _shoot(cartridge, load, barrel * INCH, args.velocity_fps))
    comparison = compare_rom_to_cfd(r, read_gcsim_summary(args.compare)) if args.compare else None
    if args.json:
        if comparison is not None:
            r = dict(r, calibration=comparison)
        print(json.dumps(r, indent=1))
        return 0

    print(f"ESTIMATE, unchecked and not a 3D run: {cartridge} {load}, {barrel:.1f} in barrel, "
          f"{r['muzzle_velocity_m_per_s'] / FOOT:.0f} ft/s")
    print(f"  peak blast                 {r['blast_dB']:.0f} dB below bare")
    print(f"  push on the bolt           {r['push']:.2f} x bare")
    print("  blowdown time              " + (f"{r['blowdown_ms']:.1f} ms" if r["blowdown_ms"] else "over 5 ms"))
    print(f"  peak flow out of the can   {r['exit_peak_g_per_s']:.0f} g/s")
    print("  chamber peaks              " + ", ".join(f"{c['id']} {c['value']:.0f}" for c in r["chamber_peaks_kPa"]) + " kPa")
    if comparison is not None:
        coeffs = comparison["suggested_coefficients"]
        print(f"  vs 3D ({comparison['name']})     blast {comparison['delta_blast_dB']:+.2f} dB, "
              f"push {comparison['delta_push']:+.3f}" if comparison["delta_blast_dB"] is not None and comparison["delta_push"] is not None
              else f"  vs 3D ({comparison['name']})     blast {comparison['delta_blast_dB']} dB")
        print(f"  suggested coeffs           bore={coeffs['bore']}, front={coeffs['front']}, carry={coeffs['carry']}, heat={coeffs['heat']}")
    for note in r["notes"]:
        print(f"  note: {note}")
    return 0
