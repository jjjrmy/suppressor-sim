"""`ssim ballistics ...`"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ssim.ballistics import fit as fitting
from ssim.ballistics import handoff
from ssim.ballistics.data import DATA_DIR, cartridge_ids, load_cartridge, load_powder
from ssim.ballistics.gradient import MODELS
from ssim.ballistics.model import simulate
from ssim.ballistics.units import FOOT, INCH, PSI


def register(subparsers) -> None:
    root = subparsers.add_parser("ballistics", help="barrel model: loads, calibration and solver hand-off")
    commands = root.add_subparsers(dest="ballistics_command", required=True)

    def command(name: str, run, text: str) -> argparse.ArgumentParser:
        parser = commands.add_parser(name, help=text, description=text)
        parser.add_argument("--data", type=Path, default=DATA_DIR, help="folder with cartridges/ and powders/")
        parser.set_defaults(run=run)
        return parser

    command("list", _list, "List cartridges and their loads.")

    p = command("run", _run, "Fire one load and print the result.")
    _load_arguments(p)

    p = command("check", _check, "Compare the model with every published load. Exits 1 if one is out of limits.")
    p.add_argument("cartridge", nargs="*")

    p = command("fit", _fit, "Fit powders and cartridges to published loads, and to measurements if given.")
    p.add_argument("cartridge", nargs="*", help="default: all. Cartridges that share a powder are fitted together")
    p.add_argument("--chronograph", type=Path, help="CSV: load_id, barrel_length_in, velocity_fps (one cartridge only)")
    p.add_argument("--trace", action="append", default=[], metavar="LOAD,BARREL_IN,CSV",
                   help="pressure trace CSV: t_s, pressure_Pa (one cartridge only)")
    p.add_argument("--write", action="store_true", help="write the fitted numbers into the data files")

    p = command("handoff", _handoff, "Write handoff.json and history.csv for the solver.")
    _load_arguments(p)
    p.add_argument("--distance-mm", type=float, default=handoff.DEFAULT_DISTANCE * 1000,
                   help="bullet base to muzzle at the hand-off")
    p.add_argument("--velocity-fps", type=float, help="your measured muzzle velocity; the charge is scaled to match it")
    p.add_argument("--ahead", choices=handoff.AHEAD_MODELS, default="ambient",
                   help="air between the bullet and the muzzle: still (ambient, the default), or already pushed by the bullet "
                        "(piston_shock, which needs a --distance-mm of about 200)")
    p.add_argument("--twist-in", type=float, help="inches per turn of the rifling; default: the cartridge's")
    p.add_argument("--out", type=Path, required=True)


def _load_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("cartridge")
    parser.add_argument("load")
    parser.add_argument("--barrel-in", type=float, help="default: the cartridge's default barrel")
    parser.add_argument("--gradient", choices=MODELS, default=MODELS[0])


def _open(args):
    cartridge = load_cartridge(args.cartridge, args.data)
    load = cartridge.load(args.load)
    barrel = args.barrel_in * INCH if args.barrel_in else cartridge.default_barrel
    return cartridge, load, load_powder(load.powder_id, args.data), barrel


def _list(args) -> int:
    for cartridge_id in cartridge_ids(args.data):
        cartridge = load_cartridge(cartridge_id, args.data)
        print(f"{cartridge.id}  ({cartridge.name})")
        for load in cartridge.loads.values():
            print(f"  {load.id}")
    return 0


def _run(args) -> int:
    cartridge, load, powder, barrel = _open(args)
    r = simulate(cartridge.shot(load, powder.powder, barrel_length=barrel, gradient=args.gradient))
    print(f"{cartridge.name} {load.id}, {barrel / INCH:g} in barrel")
    print(f"  muzzle velocity    {r.muzzle_velocity:7.1f} m/s  ({r.muzzle_velocity / FOOT:.0f} ft/s)")
    print(f"  peak pressure      {r.peak_pressure / 1e6:7.1f} MPa  ({r.peak_pressure / PSI:.0f} psi)")
    print(f"  base pressure out  {r.base_pressure[-1] / 1e6:7.2f} MPa")
    print(f"  gas temperature    {r.temperature[-1]:7.0f} K")
    print(f"  powder burnt       {r.burnt[-1]:7.1%}")
    print(f"  barrel time        {r.t[-1] * 1000:7.2f} ms")
    return 0


def _table(rows: list[fitting.Row]) -> bool:
    print(f"{'cartridge':<11}{'load':<26}{'ft/s':>12}{'error':>8}{'psi':>16}{'error':>8}")
    good = True
    for row in rows:
        o, r = row.observation, row.result
        if o.gain is not None:
            print(f"{o.cartridge.id:<11}{o.load.id:<26}{'gain':>5} {fitting.barrel_gain(r, o.gain):.3f}/{o.gain.ratio:.3f}"
                  f"{row.gain_error:+8.1%}")
            continue
        line = f"{o.cartridge.id:<11}{o.load.id:<26}"
        if o.velocity is not None:
            line += f"{r.muzzle_velocity / FOOT:6.0f}/{o.velocity / FOOT:<5.0f}{row.velocity_error:+8.1%}"
        if o.pressure is not None:
            line += f"{r.peak_pressure / PSI:10.0f}/{o.pressure / PSI:<5.0f}{row.pressure_error:+8.1%}"
        if not row.within_limits:
            line += "  OUT" if o.load.fitted else "  OUT (excluded from the fit)"
            good = good and not o.load.fitted
        print(line)
    return good


def _powders(observations, data: Path):
    return [load_powder(p, data) for p in sorted({o.load.powder_id for o in observations})]


def _check(args) -> int:
    observations = []
    for cartridge_id in args.cartridge or cartridge_ids(args.data):
        observations += fitting.published(load_cartridge(cartridge_id, args.data))
    return 0 if _table(fitting.evaluate(observations, _powders(observations, args.data))) else 1


def _groups(ids: list[str], data: Path) -> list[list[str]]:
    """Cartridges linked by a shared powder."""
    groups: list[tuple[set[str], list[str]]] = []
    for cartridge_id in ids:
        powders = {load.powder_id for load in load_cartridge(cartridge_id, data).loads.values()}
        members = [cartridge_id]
        for group in [g for g in groups if g[0] & powders]:
            groups.remove(group)
            powders |= group[0]
            members = group[1] + members
        groups.append((powders, members))
    return [members for _, members in groups]


def _fit_group(job) -> tuple[list[str], fitting.Fit]:
    ids, data, extra = job
    cartridges = [load_cartridge(c, data) for c in ids]
    observations = [o for c in cartridges for o in fitting.published(c, fitted_only=True)] + extra
    powders = _powders(observations, data)
    return ids, fitting.fit(observations, powders, fitting.default_parameters(cartridges, powders))


def _measured(args) -> list[fitting.Observation]:
    if not (args.chronograph or args.trace):
        return []
    if len(args.cartridge) != 1:
        raise ValueError("name exactly one cartridge when fitting measurements")
    cartridge = load_cartridge(args.cartridge[0], args.data)
    out = []
    if args.chronograph:
        for load_id, barrel, velocity, sigma in fitting.read_chronograph(args.chronograph):
            out.append(fitting.Observation(cartridge, cartridge.load(load_id), barrel, velocity, velocity_sigma=sigma))
    for item in args.trace:
        load_id, barrel, path = item.split(",", 2)
        trace = fitting.read_trace(Path(path))
        out.append(fitting.Observation(cartridge, cartridge.load(load_id), float(barrel) * INCH, trace=trace))
    return out


def _fit(args) -> int:
    measured = _measured(args)
    groups = _groups(args.cartridge or cartridge_ids(args.data), args.data)
    good = True
    with ProcessPoolExecutor() as pool:
        for ids, result in pool.map(_fit_group, [(g, args.data, measured) for g in groups]):
            good = _table(result.rows) and good
            by_owner: dict[str, dict[str, float]] = {}
            for (owner, field), value in result.values.items():
                by_owner.setdefault(owner, {})[field] = value
            for owner, values in by_owner.items():
                print(f"  {owner}: " + ", ".join(f"{k} {v:.4g}" for k, v in values.items()))
                if args.write:
                    folder = "cartridges" if owner in ids else "powders"
                    fitting.write_values(args.data / folder / f"{owner}.yaml", values)
    return 0 if good else 1


def _handoff(args) -> int:
    cartridge, load, powder, barrel = _open(args)
    if args.velocity_fps:
        load = handoff.at_velocity(cartridge, load, powder, barrel, args.velocity_fps * FOOT, args.gradient)
    document, result = handoff.build(
        cartridge, load, powder, barrel, args.distance_mm / 1000, args.ahead, args.gradient,
        args.twist_in and args.twist_in * INCH,
    )
    path = handoff.write(args.out, document, result)
    print(f"{path}: {result.muzzle_velocity:.1f} m/s ({result.muzzle_velocity / FOOT:.0f} ft/s) at the muzzle")
    return 0
