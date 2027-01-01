"""Solver test cases: python3 run_tests.py [name ...]

SSIM_SOLVER picks another binary than build/ssim_solver, and SSIM_SINGLE=1 says it was built in single precision.
"""
import csv
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

try:
    import resource
except ImportError:  # Windows
    resource = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
from slices import FIELDS, GAS, axis_line, read_field, read_slice, read_wall  # noqa: E402

EXE = Path(os.environ.get("SSIM_SOLVER", HERE.parent / "build" / "ssim_solver")).resolve()
OUT = HERE.parent / "runs" / "tests"
G, R = 1.4, 287.05


def rounding(bound):
    """The bound on what should be conserved to rounding. Single precision held 4e-5 at worst, so 1e-4 is its bound in every check."""
    return 1e-4 if os.environ.get("SSIM_SINGLE") else bound


RESULTS = []


def run(name, most_bytes=None, **args):
    """`most_bytes` makes writing any larger file fail, as on a full disk."""
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("slice_*.bin"):
        f.unlink()
    cmd = [str(EXE)]
    defaults = {"amr.max_level": 0, "amr.blocking_factor": 8, "amr.max_grid_size": 32, "amr.v": 0,
                "run.out": out, "run.diag_int": 20, "run.slice_dt": 1e9, "geometry.coord_sys": 0,
                "amrex.v": 0}
    if sys.platform == "darwin":
        # macOS goes through all reserved memory each time the GPU gets work, and AMReX reserves 3/8 of the Mac's.
        defaults["amrex.the_arena_init_size"] = 2**28
    for k, v in (defaults | {k.replace("__", "."): v for k, v in args.items()}).items():
        # AMReX gives a backslash a meaning of its own.
        v = v.as_posix() if isinstance(v, Path) else v
        cmd.append(f"{k}=" + (" ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)))
    # Python ignores the signal for a file that got too large, and so has the solver to: then the write fails instead.
    full = {"restore_signals": False, "preexec_fn": lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (most_bytes, most_bytes))}
    log = subprocess.run(cmd, capture_output=True, text=True, cwd=out, **(full if most_bytes else {}))
    (out / "log.txt").write_text(log.stdout + log.stderr)
    if log.returncode:
        raise RuntimeError(f"{name} failed:\n" + (log.stdout + log.stderr)[-1500:])
    with open(out / "diag.csv") as f:
        rows = list(csv.DictReader(f))
    diag = {k: np.array([float(r[k]) for r in rows]) for k in rows[0]}
    return out, diag


def last_slice(out):
    return sorted(out.glob("slice_*.bin"))[-1]


def check(name, ok, detail):
    RESULTS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)


def exact_riemann(l, r, x_over_t, g=G):
    """Exact (rho, u, p) for left/right (rho, u, p), including a vacuum in the middle."""
    (rl, ul, pl), (rr, ur, pr) = l, r
    cl, cr = np.sqrt(g * pl / rl), np.sqrt(g * pr / rr)
    s = np.asarray(x_over_t, float)
    rho, u, p = (np.empty_like(s) for _ in range(3))

    def fan(rk, uk, pk, ck, sg):
        c = 2 / (g + 1) * (ck + sg * (g - 1) / 2 * (uk - s))
        c = np.maximum(c, 0)
        return rk * (c / ck) ** (2 / (g - 1)), s + sg * c, pk * (c / ck) ** (2 * g / (g - 1))

    if ur - ul >= 2 * (cl + cr) / (g - 1):
        a, b = fan(rl, ul, pl, cl, 1), fan(rr, ur, pr, cr, -1)
        hl, tl = ul - cl, ul + 2 * cl / (g - 1)
        tr, hr = ur - 2 * cr / (g - 1), ur + cr
        for out, k in ((rho, 0), (u, 1), (p, 2)):
            out[:] = np.select([s < hl, s < tl, s < tr, s < hr], [l[k], a[k], 0 if k != 1 else s, b[k]], r[k])
        return rho, u, p

    def f(ps, rk, pk, ck):
        if ps > pk:
            return (ps - pk) * np.sqrt(2 / ((g + 1) * rk) / (ps + (g - 1) / (g + 1) * pk))
        return 2 * ck / (g - 1) * ((ps / pk) ** ((g - 1) / (2 * g)) - 1)

    lo, hi = 1e-12 * min(pl, pr), 100 * max(pl, pr)
    for _ in range(200):
        pm = 0.5 * (lo + hi)
        lo, hi = (pm, hi) if f(pm, rl, pl, cl) + f(pm, rr, pr, cr) + ur - ul < 0 else (lo, pm)
    us = 0.5 * (ul + ur) + 0.5 * (f(pm, rr, pr, cr) - f(pm, rl, pl, cl))
    for side, (rk, uk, pk), ck, sg in ((s <= us, l, cl, 1), (s > us, r, cr, -1)):
        if pm > pk:
            q = pm / pk
            a = (g - 1) / (g + 1)
            rs, sh = rk * (q + a) / (a * q + 1), uk - sg * ck * np.sqrt((g + 1) / (2 * g) * q + (g - 1) / (2 * g))
            outside = sg * (s - sh) < 0
            vals = [np.where(outside, a_, b_) for a_, b_ in ((rk, rs), (uk, us), (pk, pm))]
        else:
            rs, cs = rk * (pm / pk) ** (1 / g), ck * (pm / pk) ** ((g - 1) / (2 * g))
            ff = fan(rk, uk, pk, ck, sg)
            head, tail = sg * (s - (uk - sg * ck)) < 0, sg * (s - (us - sg * cs)) > 0
            vals = [np.where(head, a_, np.where(tail, b_, c_))
                    for a_, b_, c_ in ((rk, rs, ff[0]), (uk, us, ff[1]), (pk, pm, ff[2]))]
        for out, v in zip((rho, u, p), vals):
            out[side] = v[side]
    return rho, u, p


def shock_tube(name, n, left, right, t, scheme="hancock", tube=False, limiter="vanleer"):
    w = 8 / n
    args = dict(amr__n_cell=[8, 8, n], geometry__prob_lo=[-w / 2, -w / 2, 0], geometry__prob_hi=[w / 2, w / 2, 1],
                geometry__is_periodic=[1, 1, 0], bc__lo=["wall", "wall", "outflow"], bc__hi=["wall", "wall", "outflow"])
    if tube:
        args.update(solid__tubes="t", solid__t=[0.0401, 9, -1, 9], amr__n_cell=[16, 16, n],
                    geometry__prob_lo=[-8 / n, -8 / n, 0], geometry__prob_hi=[8 / n, 8 / n, 1], geometry__is_periodic=[0, 0, 0])
    regs = {}
    for k, (rho, u, p), z0, z1 in (("a", left, -9, 0.5), ("b", right, 0.5, 9)):
        regs.update({f"init.{k}.box": [-9, -9, z0, 9, 9, z1], f"init.{k}.rho": rho, f"init.{k}.w": u, f"init.{k}.p": p})
    out, diag = run(name, **args, **regs, init__regions=["a", "b"], run__stop_time=t, run__scheme=scheme,
                    run__limiter=limiter, gas__p_ambient=1.0, gas__T_ambient=1.0, run__p_min=1e-12, run__rho_min=1e-12)
    _, _, q = axis_line(last_slice(out))
    rho, u, p = exact_riemann(left, right, (q["z"] - 0.5) / t)
    return np.mean(abs(q["rho"] - rho)), diag, q, (rho, u, p)


def test_sod():
    left, right = (1.0, 0.0, 1.0), (0.125, 0.0, 0.1)
    e = [shock_tube(f"sod_{n}", n, left, right, 0.2)[0] for n in (104, 200, 400)]
    check("Sod, density L1 error at 104/200/400 cells", e[1] < 0.006 and e[2] < 0.65 * e[1], "%.5f %.5f %.5f" % tuple(e))
    r = shock_tube("sod_rk2", 200, left, right, 0.2, scheme="rk2")[0]
    check("Sod with SSP-RK2", r < 0.006, "%.5f" % r)
    c = shock_tube("sod_tube", 200, left, right, 0.2, tube=True)[0]
    check("Sod inside a round cut-cell tube, 16 cells across", c < 1.3 * e[1], "%.5f (flat grid %.5f)" % (c, e[1]))


def test_vacuum():
    e = []
    for n in (200, 400):
        err, diag, q, _ = shock_tube(f"vacuum_{n}", n, (1.0, -8.0, 0.4), (1.0, 8.0, 0.4), 0.04)
        e.append(err)
    check("Vacuum Riemann problem, density L1 at 200/400 cells", e[1] < 0.75 * e[0] and e[0] < 0.03 and np.isfinite(q["p"]).all(),
          "%.5f %.5f, lowest density %.1e, floor used %d times" % (*e, q["rho"].min(), diag["fixes"][-1]))
    err, diag, q, _ = shock_tube("strong", 400, (1000.0, 0.0, 1000.0), (1.0, 0.0, 0.01), 0.008)
    check("1e5 pressure ratio stays positive", np.isfinite(q["p"]).all() and diag["fixes"][-1] == 0,
          "L1 %.4f of 1000, floor used %d times" % (err, diag["fixes"][-1]))


def sphere_case(n, name="sphere", **kw):
    h = 0.1
    return run(f"{name}_{n}", amr__n_cell=[n] * 3, geometry__prob_lo=[-h] * 3, geometry__prob_hi=[h] * 3,
               geometry__is_periodic=[0, 0, 0], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3,
               solid__spheres="s", solid__s=[0, 0, 0.03, 0.025], init__regions="b", init__b__sphere=[0, 0, -0.04, 0.02],
               init__b__p=2e6, init__b__T=1500, run__stop_time=3e-4,
               probe__names=["front", "xp", "xm", "yp", "ym", "back"], probe__front=[1e-4, 1e-4, 0.0],
               probe__xp=[0.0401, 1e-4, 0.03], probe__xm=[-0.0401, 1e-4, 0.03], probe__yp=[1e-4, 0.0401, 0.03],
               probe__ym=[1e-4, -0.0401, 0.03], probe__back=[1e-4, 1e-4, 0.07], **kw)


def probes(out):
    a = np.genfromtxt(out / "probes.csv", delimiter=",", names=True)
    return {n: a[n] for n in a.dtype.names}


def test_sphere():
    runs = {n: sphere_case(n) for n in (32, 64, 96)}
    p = {n: probes(o) for n, (o, _) in runs.items()}
    peak = {n: [q[f"p_{k}"].max() / 1e5 for k in ("front", "xp", "back")] for n, q in p.items()}
    sym = max(np.max(abs(p[64]["p_xp"] / p[64][k] - 1)) for k in ("p_xm", "p_yp", "p_ym"))
    check("Blast around a cut-cell sphere is symmetric", sym < 1e-6, "largest mismatch %.1e" % sym)
    d1 = max(abs(a / b - 1) for a, b in zip(peak[32], peak[96]))
    d2 = max(abs(a / b - 1) for a, b in zip(peak[64], peak[96]))
    check("Sphere blast peaks converge (32/64/96 cells)", d2 < d1 and d2 < 0.12,
          "front/side/back bar: " + "; ".join("%d: %.2f %.2f %.2f" % (n, *v) for n, v in peak.items()))


def test_standing_shock():
    """A Mach 6 shock standing along the grid stays flat after a small bump in the gas ahead has crossed it. HLLC alone breaks it up."""
    p, T, m = 1e5, 300, 6
    u, jump, squeeze = m * np.sqrt(G * R * T), 1 + 2 * G / (G + 1) * (m**2 - 1), (G + 1) * m**2 / ((G - 1) * m**2 + 2)
    args = dict(amr__n_cell=[32, 32, 64], geometry__prob_lo=[-0.016, -0.016, 0], geometry__prob_hi=[0.016, 0.016, 0.064], geometry__is_periodic=[1, 1, 0],
                bc__lo=["ambient", "ambient", "inflow"], bc__hi=["ambient", "ambient", "outflow"], inflow__p=p, inflow__T=T, inflow__w=u, inflow__radius=1,
                init__regions=["ahead", "bump", "behind"], init__ahead__box=[-1, -1, -1, 1, 1, 0.032], init__ahead__p=p, init__ahead__T=T, init__ahead__w=u,
                init__bump__sphere=[0.003, 0.005, 0.02, 0.004], init__bump__p=p, init__bump__T=T * 0.99, init__bump__w=u,
                init__behind__box=[-1, -1, 0.032, 1, 1, 1], init__behind__p=p * jump, init__behind__T=T * jump / squeeze, init__behind__w=u / squeeze,
                run__stop_time=1.5e-3)
    sideways, uneven = {}, {}
    for flux in ("hybrid", "hllc", "hll"):
        out, _ = run(f"standing_{flux}", **args, run__flux=flux)
        boxes = read_slice(last_slice(out))[2]
        sideways[flux] = max(np.abs(b["u"]).max() for b in boxes) / u
        rows = {}
        for b in boxes:
            for k, row in enumerate(b["p"]):
                rows.setdefault(round(b["z0"] / b["dx"]) + k, []).append(row)
        uneven[flux] = max(np.ptp(np.concatenate(r)) for r in rows.values()) / (p * jump)
    check("A strong shock along the grid stays flat", max(sideways["hybrid"], uneven["hybrid"]) < 0.01 < sideways["hllc"],
          "sideways speed over the flow's, and unevenness of the pressure: " + ", ".join("%s %.1e and %.1e" % (k, sideways[k], uneven[k]) for k in sideways))


def test_closed_box():
    out, d = sphere_case(32, "closed_box", amr__max_level=2, refine__zones=["a", "b"], refine__a__sphere=[0, 0, 0, 0.07],
                         refine__a__level=1, refine__b__box=[-0.03, -0.03, -0.05, 0.03, 0.02, 0.05], refine__b__level=2)
    m, e = (np.ptp(d[k]) / d[k][0] for k in ("mass_kg", "energy_J"))
    check("Closed box with cut cells and 3 levels keeps mass and energy", m < rounding(1e-11) and e < rounding(1e-11) and d["fixes"][-1] == 0,
          "relative drift: mass %.1e, energy %.1e" % (m, e))


def test_thin_gas():
    """Gas at rest around a sphere that a level boundary crosses, thin on the coarse side and in the first row of small cells. What slivers take
    from cells on the other level must not empty the thin ones."""
    edge = 0.01875
    _, d = run("thin_gas", amr__n_cell=[64] * 3, amr__max_level=1, amr__blocking_factor=4, geometry__prob_lo=[-0.1] * 3, geometry__prob_hi=[0.1] * 3,
               geometry__is_periodic=[0, 0, 0], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, refine__zones="a", refine__a__box=[-1, -1, -1, 1, 0.0125, 1],
               refine__a__level=1, solid__spheres="s", solid__s=[0.001, 0.0007, 0.003, 0.037], init__regions="a",
               init__a__box=[-1, edge - 0.0015625, -1, 1, 1, 1], init__a__p=101325, init__a__T=6000, run__stop_time=1, run__max_step=100, run__diag_int=1)
    lowest = d["rho_min"].min() / d["rho_min"][0]
    check("Thin gas beside dense gas at a level boundary keeps its density", d["fixes"][-1] == 0 and lowest > 0.999,
          "lowest density over the lowest at the start %.4f, %d cells repaired" % (lowest, d["fixes"][-1]))


def tube_stl(path, needles=None, sides=96):
    """A tube in m. `needles` splits its upright edges with triangles that have no area seen from above ("upright"), or are one float off that ("nearly")."""
    f, tris = np.float32, []
    at = lambda r, k: tuple(f(r * g(2 * np.pi * (k % sides + 0.3) / sides)) for g in (np.cos, np.sin))  # noqa: E731
    low, middle, high = f(0.0083), f(0.0251), f(0.0557)
    for r, out in ((0.0183, 1), (0.0061, -1)):
        for k in range(sides):
            a, b = at(r, k), at(r, k + 1)
            wall = [((*a, low), (*b, low), (*b, high))]
            if needles:
                m = a if needles == "upright" else (np.nextafter(a[0], f(1)), np.nextafter(a[1], f(-1)))
                wall += [((*a, low), (*b, high), (*m, middle)), ((*m, middle), (*b, high), (*a, high)), ((*a, low), (*m, middle), (*a, high))]
            else:
                wall.append(((*a, low), (*b, high), (*a, high)))
            tris += [t[::out] for t in wall]
    for k in range(sides):
        a, b, c, d = at(0.0183, k), at(0.0183, k + 1), at(0.0061, k + 1), at(0.0061, k)
        for z, up in ((high, 1), (low, -1)):
            tris += [t[::up] for t in (((*a, z), (*b, z), (*c, z)), ((*a, z), (*c, z), (*d, z)))]
    data = np.zeros(len(tris), [("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    data["v"] = tris
    path.write_bytes(bytes(80) + np.uint32(len(tris)).tobytes() + data.tobytes())


def test_needles():
    """Upright triangles as thin as a line, which a combined multiply-add once turned into walls."""
    OUT.mkdir(parents=True, exist_ok=True)
    mass, warned = {}, []
    for kind in (None, "upright", "nearly"):
        name = f"needles_{kind or 'none'}"
        tube_stl(OUT / f"{name}.stl", kind)
        out, d = run(name, amr__n_cell=[32, 32, 32], geometry__prob_lo=[-0.032, -0.032, 0], geometry__prob_hi=[0.032, 0.032, 0.064],
                     geometry__is_periodic=[0, 0, 0], solid__stl=OUT / f"{name}.stl", run__max_step=1, run__stop_time=1)
        mass[kind] = d["mass_kg"][0]
        warned += [name] if "sample lines" in (out / "log.txt").read_text() else []
    off = max(abs(m / mass[None] - 1) for m in mass.values())
    check("Upright needles in a mesh change nothing", not warned and off < rounding(1e-9), "mass around the tube off by %.1e, bad lines in: %s" % (off, warned or "none"))


def test_restart():
    """A stopped and resumed run has to reproduce an unbroken one bit for bit, turbulence and bullet included."""
    args = dict(amr__n_cell=[16, 16, 48], amr__max_level=1, geometry__prob_lo=[-0.012, -0.012, 0], geometry__prob_hi=[0.012, 0.012, 0.072],
                geometry__is_periodic=[0, 0, 0], refine__zones="z", refine__z__box=[-0.006, -0.006, 0.01, 0.006, 0.006, 0.05], refine__z__level=1,
                solid__tubes="t", solid__t=[0.0051, 9, 0.04, 0.045], init__regions="a", init__a__cyl=[0.0045, -1, 0.02], init__a__p=3e6,
                init__a__T=900, init__a__w=300, turb__model="ke", bullet__outline_s=[0, 0, 0.01, 0.01], bullet__outline_r=[0, 0.0045, 0.0045, 0],
                bullet__t=[0, 1], bullet__z=[0.02, 320.02], bullet__v=[320, 320], probe__names="p", probe__p=[1e-4, 1e-4, 0.06], run__stop_time=5e-5)
    whole, _ = run("restart_whole", **args)
    parts, _ = run("restart_parts", **args, run__max_step=60)
    keep = sorted(parts.glob("slice_*.bin"))
    head = (parts / "checkpoint/header").read_bytes()
    try:
        if resource:
            run("restart_parts", most_bytes=500_000, **args, run__restart=1, run__checkpoint_wall_s=1e-9)
        else:
            # Windows has no limit for the size of a file, but it doesn't let the solver replace one that is open.
            (parts / "checkpoint.tmp").mkdir(exist_ok=True)
            with open(parts / "checkpoint.tmp/held", "w"):
                run("restart_parts", **args, run__restart=1, run__checkpoint_wall_s=1e-9)
        told = "it went on"
    except RuntimeError as error:
        told = str(error)
    kept = ("VisMF" if resource else "ssim_solver: ") in told and (parts / "checkpoint/header").read_bytes() == head
    check("A checkpoint that can't be written stops the run and leaves the last one", kept,
          "the last one is untouched" if kept else told[-300:])
    # As if it died halfway through swapping checkpoints.
    (parts / "checkpoint").rename(parts / "checkpoint.old")
    # A checkpoint after every step, so they are swapped many times.
    parts, d = run("restart_parts", **args, run__restart=1, run__checkpoint_wall_s=1e-9)
    a, b = ((o / "probes.csv").read_bytes() == (whole / "probes.csv").read_bytes() for o in (parts, whole))
    same = a and b and last_slice(parts).read_bytes() == last_slice(whole).read_bytes()
    check("Restart reproduces an unbroken run exactly", same, "%d steps, stopped at 60, %d slices before the stop" % (d["step"][-1], len(keep)))


def test_nan():
    """A run whose numbers are lost says where, and its last checkpoint stays."""
    args = dict(amr__n_cell=[16, 16, 48], amr__max_level=1, geometry__prob_lo=[-0.012, -0.012, 0], geometry__prob_hi=[0.012, 0.012, 0.072],
                geometry__is_periodic=[0, 0, 0], refine__zones="z", refine__z__box=[-0.006, -0.006, 0.03, 0.006, 0.006, 0.05], refine__z__level=1,
                init__regions="a", init__a__sphere=[0, 0, 0.04, 0.002], run__stop_time=5e-5)

    def told(name, **more):
        try:
            run(name, **args, **more)
        except RuntimeError:
            pass
        log = (OUT / name / "log.txt").read_text()
        said = re.search(r"^ssim_solver: NaN in the solution at (\S+) ms, step (\d+), x (\S+) y (\S+) z (\S+) mm, level (\d) \((\S+) mm cells\), in( \w+)+$", log, re.M)
        return log, said, [float(v) for v in said.groups()[:-1]] if said else None

    # Gas at 0 K is infinitely dense. The air is below p_min, so the floored cells use up the list of run.debug_cells first.
    log, said, at = told("nan_place", init__a__p=1e5, init__a__T=0, run__debug_cells=1, run__p_min=2e5)
    near = bool(at) and abs(at[2]) < 4 and abs(at[3]) < 4 and abs(at[4] - 40) < 4 and at[5:] == [1, 0.75]
    cells, floored = (len(re.findall(f"^{what}: ", log, re.M)) for what in ("NaN cell", "floored"))
    check("A NaN is reported with its place, and its cells after many floored ones", near and 0 < cells <= 4 and floored == 12,
          "%d cells, %d floored, %s" % (cells, floored, said[0] if said else log[-300:]))
    hot = dict(init__a__p=3e6, init__a__T=900, init__a__Y=1)
    out, _ = run("nan_late", **args, **hot, run__max_step=3)
    head = (out / "checkpoint/header").read_bytes()
    # No gas has this gamma, so the first step after the restart fails.
    log, said, at = told("nan_late", **hot, run__restart=1, gas__gamma_gas=1, run__checkpoint_wall_s=1e-9)
    kept = (out / "checkpoint/header").read_bytes() == head
    check("The last checkpoint stays", bool(at) and at[1] == 3 and kept, said[0] if said else log[-300:])


def table(path):
    with open(path) as f:
        rows = list(csv.DictReader(line for line in f if line[0] != "#"))
    return {k: np.array([r[k] if k == "part" else float(r[k]) for r in rows]) for k in rows[0]}


def test_records():
    """Hot gas in a short tube in a closed box: the recorded heat, chambers and sound surface agree with the rest, also after a restart."""
    args = dict(amr__n_cell=[32, 32, 48], amr__max_level=1, geometry__prob_lo=[-0.032, -0.032, 0], geometry__prob_hi=[0.032, 0.032, 0.096],
                geometry__is_periodic=[0, 0, 0], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, refine__zones="z", refine__z__cyl=[0.017, 0.02, 0.076],
                refine__z__level=1, solid__tubes="t", solid__t=[0.0113, 0.0147, 0.024, 0.072], init__regions="a", init__a__cyl=[0.0112, 0.03, 0.06],
                init__a__p=1.5e6, init__a__T=1500, init__a__Y=1, turb__model="ke", wall__friction=1, wall__temperature=300,
                bullet__outline_s=[0, 0, 0.01, 0.01], bullet__outline_r=[0, 0.0045, 0.0045, 0], bullet__t=[0, 1], bullet__z=[0.03, 200.03],
                bullet__v=[200, 200], bullet__spin_rad_per_s=8000, run__plane_z=0.072, run__diag_int=1, run__stop_time=8e-5,
                record__on=1, record__dt=2e-6, record__rear=0.024, record__radius=0.013, record__chambers=["one", "two"], record__edges=[0.024, 0.048, 0.072],
                record__one__at=[0.008, 1e-4, 0.036], record__two__at=[0.008, 1e-4, 0.060], surface__radius=0.024, surface__z0=0.012, surface__z1=0.088,
                surface__spacing=0.004, surface__dt=2e-6, probe__names=["one", "two", "side"], probe__one=[0.008, 1e-4, 0.036],
                probe__two=[0.008, 1e-4, 0.060], probe__side=[0.0239, 0.0021, 0.05])
    whole, d = run("records_whole", **args)
    run("records_parts", **args, run__max_step=100)
    parts, _ = run("records_parts", **args, run__restart=1)
    files = ["surface.bin", "exit.csv", "live.csv", "chambers.csv", "heat.csv", last_slice(whole).name]
    differ = [f for f in files if (whole / f).read_bytes() != (parts / f).read_bytes()]
    # The shot's gas dyed as outside air too: only the dye may change.
    dyed, e = run("records_dyed", **args, init__a__A=1)
    dye = ("can_outside_air_kg", "front_outside_air_kg_s")
    lives = [table(o / "live.csv") for o in (whole, dyed)]
    moved = [f for f in ("probes.csv", "surface.bin", "exit.csv", "chambers.csv", "heat.csv", "wall_heat.csv") if (whole / f).read_bytes() != (dyed / f).read_bytes()]
    moved += [k for k in lives[0] if k not in dye and not np.array_equal(lives[0][k], lives[1][k])]
    moved += [k for k in d if k != "outside_air_kg" and not np.array_equal(d[k], e[k])]
    moved += [k for a, b in zip(*(read_slice(last_slice(o))[2] for o in (whole, dyed))) for k in FIELDS if k != "A" and not np.array_equal(a[k], b[k])]
    more = lives[1][dye[0]][-1] - lives[0][dye[0]][-1]
    check("What is dyed as outside air changes nothing else", not moved and more > 0, "%.1e kg more dye in the tube, different besides: %s" % (more, moved or "nothing"))
    bins, again = table(whole / "wall_heat.csv"), table(parts / "wall_heat.csv")
    heat = bins["energy_J"].sum()
    dt = np.diff(d["t_s"], prepend=0)
    seen = float(np.sum(d["wall_heat_W"] * dt))
    lost = d["energy_J"][0] - d["energy_J"][-1]
    area = 2 * np.pi * ((0.0113 + 0.0147) * 0.048 + 0.0147**2 - 0.0113**2)
    probes, rooms, q = table(whole / "probes.csv"), table(whole / "chambers.csv"), table(whole / "heat.csv")
    late = probes["t_s"] > 2e-5
    column = lambda n: next(v for k, v in probes.items() if k.startswith(n) or k.endswith(n))
    room = max(np.abs(np.interp(probes["t_s"], rooms["t_s"], rooms["p_" + n]) / column(n) - 1)[late].mean() for n in ("one", "two"))
    raw = (whole / "surface.bin").read_bytes()
    n = int(np.frombuffer(raw, "<i4", 1, 8)[0])
    points = np.frombuffer(raw, "<f4", 7 * n, 12).reshape(n, 7)
    frames = np.frombuffer(raw, np.dtype([("t", "<f8"), ("v", "<f2", (n, 4))]), offset=12 + 28 * n)
    near = np.argmin(np.hypot(np.hypot(points[:, 0] - 0.0239, points[:, 1] - 0.0021), points[:, 2] - 0.05))
    heard, felt = 10.0 * frames["v"][:, near, 0], np.interp(frames["t"], probes["t_s"], column("side")) - 101325
    # The probe reads one cell and the surface blends eight, so a sharp front differs for a moment.
    sound = np.abs(heard - felt).mean() / np.abs(felt).max()
    size = points[:, 6].sum() / (2 * np.pi * 0.024 * (0.076 + 0.024)) - 1
    ok = (not differ and np.allclose(bins["energy_J"], again["energy_J"], rtol=1e-6, atol=1e-9) and abs(heat / seen - 1) < 0.02
          and abs(bins["area_m2"].sum() / area - 1) < 0.03 and room < 0.05 and sound < 0.05 and abs(size) < 1e-4)
    check("Recorded tables and sound surface agree with the flow", ok,
          "wall heat %.3f J in bins, %.3f J from the log, gas lost %.3f J (with the bullet's work); wall area %+.1f%%; chambers off the probes %.1f%%; "
          "surface off the probe by %.1f%% of the peak on average, area %+.4f%%; different after a restart: %s; peak heat %.0f W" % (
              heat, seen, lost, 100 * (bins["area_m2"].sum() / area - 1), 100 * room, 100 * sound, 100 * size, differ or "nothing", q["q_one"].max()))


def test_gas_and_walls():
    """The 3D gas is the slices' gas, the wall flux adds up to the recorder's heat, and saving them changes nothing else, also after a restart."""
    every = 2e-5
    args = dict(amr__n_cell=[32, 32, 48], amr__max_level=1, geometry__prob_lo=[-0.032, -0.032, 0], geometry__prob_hi=[0.032, 0.032, 0.096],
                geometry__is_periodic=[0, 0, 0], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, refine__zones="z", refine__z__cyl=[0.017, 0.02, 0.076],
                refine__z__level=1, solid__tubes="t", solid__t=[0.0113, 0.0147, 0.024, 0.072], init__regions="a", init__a__cyl=[0.0112, 0.03, 0.06],
                init__a__p=1.5e6, init__a__T=1500, init__a__Y=1, turb__model="ke", wall__friction=1, wall__temperature=300,
                bullet__outline_s=[0, 0, 0.01, 0.01], bullet__outline_r=[0, 0.0045, 0.0045, 0], bullet__t=[0, 1], bullet__z=[0.03, 200.03],
                bullet__v=[200, 200], run__plane_z=0.072, run__stop_time=8e-5, run__slice_dt=every,
                # Every step, so there is a row for each 3D frame.
                record__on=1, record__dt=1e-9, record__rear=0.024, record__radius=0.013,
                field__box=[-0.0159, -0.0159, 0.0201, 0.0159, 0.0159, 0.0759], field__level=1, field__dt=every)
    # On cells twice as large as the walls' own, to check that finer ones are added up.
    more = dict(field__gas=1, field__wall_level=0)
    plain, _ = run("gas_off", **args)
    whole, _ = run("gas_on", **args, **more)
    run("gas_parts", **args, **more, run__max_step=60)
    parts, _ = run("gas_parts", **args, **more, run__restart=1)
    names = lambda out, kind: [f.name for f in sorted(out.glob(f"{kind}_*.bin"))]
    same = ("probes.csv", "diag.csv", "wall_heat.csv", *names(plain, "slice"), *names(plain, "field"))
    differ = [f for f in same if (plain / f).read_bytes() != (whole / f).read_bytes()]
    # A GPU adds up the live values in another order each run, so their last digit can differ.
    lives = [table(o / "live.csv") for o in (plain, whole, parts)]
    differ += ["live.csv " + k for o in lives[1:] for k in lives[0]
               if len(o[k]) != len(lives[0][k]) or np.abs(o[k] - lives[0][k]).max() > 1e-12 * np.abs(lives[0][k]).max()]
    differ += [f for f in names(whole, "gas") if (whole / f).read_bytes() != (parts / f).read_bytes()]
    live, slices = lives[1], {read_slice(f)[0]: read_slice(f)[2] for f in whole.glob("slice_*.bin")}
    count = len(names(whole, "field"))
    lined_up = count == 5 and count == len(names(whole, "gas")) == len(names(whole, "wall")) == len(names(parts, "wall")) and not names(plain, "gas")
    off, sums, compared = 0, [], 0
    for n in range(count):
        file = whole / f"gas_{n:05d}.bin"
        t, base, (x0, y0, z0), dx, gas = read_field(file, GAS)
        head, scale = file.read_bytes()[:44], np.frombuffer(file.read_bytes(), "<f4", 4, 44)
        when, _, h, cells, area, flux = read_wall(whole / f"wall_{n:05d}.bin")
        lined_up &= head == (whole / f"field_{n:05d}.bin").read_bytes()[:44] and when == t and t in slices
        row = round(-y0 / dx)
        for b in slices.get(t, []):
            if b["lev"] != 1:
                continue
            x, z = (np.round((b[a] - low) / dx).astype(int) + np.arange(m) for a, low, m in (("x0", x0, b["V"].shape[1]), ("z0", z0, b["V"].shape[0])))
            i, k = (np.flatnonzero((v >= 0) & (v < m)) for v, m in ((x, gas["T"].shape[2]), (z, gas["T"].shape[0])))
            here, open_ = np.ix_(k, i), b["V"][np.ix_(k, i)] > 0
            for name, step in zip(GAS, scale):
                saved = gas[name][np.ix_(z[k], [row], x[i])][:, 0]
                lined_up &= bool((np.isfinite(saved) == open_).all())
                # In steps of the 16-bit code; rounding makes half a step.
                off = max(off, float(np.abs(saved - b[name][here])[open_].max(initial=0) / step))
            compared += int(open_.sum())
        again = read_wall(parts / f"wall_{n:05d}.bin")
        # Areas are added up in any order too, which shows in the last digit in single precision.
        lined_up &= np.array_equal(again[3], cells) and np.allclose(again[4], area, rtol=1e-6, atol=0) and np.allclose(again[5], flux, rtol=1e-5, atol=1)
        if n:
            at = int(np.argmin(np.abs(live["t_s"] - t)))
            sums.append(float((area.astype(float) * flux).sum()) / live["can_heat_W"][at] - 1)
        else:
            lined_up &= len(area) == 0
        lined_up &= abs(h - 0.002) < 1e-8
    check("Saved gas and wall flux agree with the slices and the recorder", not differ and lined_up and compared > 1000 and off < 0.6 and max(map(abs, sums)) < 1e-5,
          "%d cells off the slices by at most %.2f of a step, flux times area off the recorded heat by %s, frames line up: %s, different without them or after a restart: %s"
          % (compared, off, " ".join("%.1e" % v for v in sums), bool(lined_up), differ or "nothing"))


def test_dye():
    """The dye that marks outside air: none is lost or made between levels and cut cells, and air that is all dyed stays so."""
    args = dict(amr__max_level=2, refine__zones=["a", "b"], refine__a__sphere=[0, 0, 0, 0.07], refine__a__level=1,
                refine__b__box=[-0.03, -0.03, -0.05, 0.03, 0.02, 0.05], refine__b__level=2, turb__model="ke", wall__friction=1)
    out, d = sphere_case(32, "dye", **args)
    share = np.concatenate([b["A"][b["V"] > 0] for b in read_slice(last_slice(out))[2]])
    drift = np.ptp(d["outside_air_kg"]) / d["outside_air_kg"][0]
    _, e = sphere_case(32, "dye_all", **args, init__b__A=1)
    whole = np.abs(e["outside_air_kg"] / e["mass_kg"] - 1).max()
    check("Outside air is conserved and stays between none and all", drift < rounding(1e-11) and whole < rounding(1e-11) and share.min() > -1e-3 and share.max() < 1.001 and share.min() < 0.5,
          "drift %.1e, all dyed off by %.1e, share on the mid-plane %.2e to 1%+.1e" % (drift, whole, share.min(), share.max() - 1))


def test_outside_air():
    """Air drawn into a straight duct at known rates: the recorder's balance gives what came in at the back, not at the front."""
    side, rear, front, p0, T0 = 0.004, 0.016, 0.048, 101325.0, 300.0
    rho0, area = p0 / R / T0, side**2
    # No walls, so no friction, and the finer cells span the front plane.
    duct = dict(amr__n_cell=[8, 8, 128], amr__max_level=1, geometry__prob_lo=[-side / 2, -side / 2, 0], geometry__prob_hi=[side / 2, side / 2, 0.064],
                geometry__is_periodic=[0, 0, 0], bc__hi=["wall", "wall", "outflow"], refine__zones="z", refine__z__box=[-1, -1, 0.040, 1, 1, 0.056],
                refine__z__level=1, wall__friction=1, run__plane_z=front, record__on=1, record__dt=2e-6, record__rear=rear, record__radius=0.003,
                gas__p_ambient=p0, gas__T_ambient=T0)

    def balance(out):
        live = table(out / "live.csv")
        t, flow, held = live["t_s"], live["front_outside_air_kg_s"], live["can_outside_air_kg"]
        return t[-1], held[-1], np.trapezoid(np.r_[0, flow], np.r_[0, t])

    # A steady stream sweeps through, long enough to leave at the front again.
    w = 100.0
    out, _ = run("air_through", **duct, bc__lo=["wall", "wall", "inflow"], inflow__p=p0, inflow__T=T0, inflow__w=w, inflow__A=1, inflow__radius=1,
                 init__regions=["all", "can"], init__all__box=[-1, -1, -1, 1, 1, 1], init__all__w=w, init__all__A=1,
                 init__can__box=[-1, -1, rear, 1, 1, front], init__can__w=w, run__stop_time=6e-4)
    t, held, left = balance(out)
    through = held / (rho0 * area * (front - rear)) - 1, (held + left) / (rho0 * area * w * t) - 1
    # Low pressure inside draws in the same at both ends, until the waves get back there.
    low = (0.5 * rho0, 0.0, 0.5 * p0)
    out, _ = run("air_sucked", **duct, bc__lo=["wall", "wall", "ambient"], init__regions="can", init__can__box=[-1, -1, rear, 1, 1, front],
                 init__can__p=low[2], init__can__T=T0, run__stop_time=7e-5)
    t, held, left = balance(out)
    rho, u, _ = (v[0] for v in exact_riemann((rho0, 0.0, p0), low, np.zeros(1)))
    want = rho * u * area * t
    sucked = held / want / 2 - 1, -left / want - 1, (held + left) / want - 1
    check("Outside air drawn into a duct against exact flows", max(map(abs, through)) < 0.02 and max(map(abs, sucked)) < 0.03,
          "stream: held %+.2f%%, drawn in %+.2f%%; low pressure: held %+.2f%%, back in at the front %+.2f%%, drawn in at the back %+.2f%%"
          % tuple(100 * v for v in (*through, *sucked)))


def test_nose_crossing():
    """The bullet's flat nose and base cross into a finer level and out again without upsetting the last slivers of gas."""
    parts, ok = [], True
    for n in (40, 44, 48):
        _, d = run(f"nose_{n}", amr__n_cell=[16, 16, n], amr__max_level=2, geometry__prob_lo=[-0.012, -0.012, 0],
                   geometry__prob_hi=[0.012, 0.012, 0.0015 * n], geometry__is_periodic=[0, 0, 0], amr__blocking_factor=4,
                   bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, refine__zones=["a", "b"], refine__a__cyl=[0.007, 0.028, 0.044], refine__a__level=1,
                   refine__b__cyl=[0.007, 0.033, 0.039], refine__b__level=2, solid__tubes="t", solid__t=[0.0051, 9, -1, 9],
                   init__regions="g", init__g__cyl=[0.0052, -1, 0.02], init__g__p=3e6, init__g__T=900, init__g__w=300, turb__model="ke",
                   bullet__outline_s=[0, 0, 0.01, 0.01], bullet__outline_r=[0, 0.0045, 0.0045, 0],
                   bullet__t=[0, 1], bullet__z=[0.0125, 320.0125], bullet__v=[320, 320], run__stop_time=1e-4)
        drift = np.abs(d["mass_kg"] / d["mass_kg"][0] - 1).max()
        ok = ok and d["fixes"][-1] == 0 and drift < rounding(1e-12)
        parts.append("%.1e and %d fixes" % (drift, d["fixes"][-1]))
    check("Bullet nose crosses level boundaries (3 grid offsets)", ok, "mass drift " + ", ".join(parts))


def test_shoulder():
    """A tapered bullet passes a tight ring at a level boundary, where the two levels measure the last slivers differently."""
    parts, ok = [], True
    for end in (0.0336, 0.0351):
        _, d = run("shoulder", amr__n_cell=[16, 16, 40], amr__max_level=2, amr__blocking_factor=4, geometry__prob_lo=[-0.012, -0.012, 0],
                   geometry__prob_hi=[0.012, 0.012, 0.06], geometry__is_periodic=[0, 0, 0], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3,
                   refine__zones=["a", "b"], refine__a__cyl=[0.008, 0.024, 0.046], refine__a__level=1, refine__b__cyl=[0.008, end, 0.042],
                   refine__b__level=2, solid__tubes=["t", "r"], solid__t=[0.0066, 9, -1, 9], solid__r=[0.00485, 9, 0.03, 0.038],
                   init__regions="g", init__g__cyl=[0.0067, -1, 0.02], init__g__p=3e6, init__g__T=900, init__g__w=300, turb__model="ke",
                   bullet__outline_s=[0, 0, 0.006, 0.009, 0.012, 0.012], bullet__outline_r=[0, 0.0045, 0.0045, 0.0038, 0.002, 0],
                   bullet__t=[0, 1], bullet__z=[0.0165, 320.0165], bullet__v=[320, 320], run__stop_time=7e-5)
        drift = np.abs(d["mass_kg"] / d["mass_kg"][0] - 1).max()
        ok = ok and d["fixes"][-1] == 0 and drift < rounding(1e-12)
        parts.append("%.1e and %d fixes" % (drift, d["fixes"][-1]))
    check("Bullet shoulder in a tight ring at a level boundary", ok, "mass drift " + ", ".join(parts))


def test_drop_zones():
    """Cells that are only needed around the bullet go away once it has passed, also across a restart."""
    args = dict(amr__n_cell=[16, 16, 48], amr__max_level=2, geometry__prob_lo=[-0.012, -0.012, 0], geometry__prob_hi=[0.012, 0.012, 0.072],
                geometry__is_periodic=[0, 0, 0], refine__zones=["z", "ring"], refine__z__box=[-0.006, -0.006, 0.01, 0.006, 0.006, 0.05],
                refine__z__level=1, refine__ring__cyl=[0.0058, 0.02, 0.028, 0.004], refine__ring__level=2, refine__ring__until_exit=1,
                solid__tubes="t", solid__t=[0.0051, 9, 0.02, 0.045], init__regions="a", init__a__cyl=[0.0045, -1, 0.02], init__a__p=3e6,
                init__a__T=900, init__a__w=300, turb__model="ke", bullet__outline_s=[0, 0, 0.01, 0.01], bullet__outline_r=[0, 0.0045, 0.0045, 0],
                bullet__t=[0, 1], bullet__z=[0.02, 320.02], bullet__v=[320, 320], probe__names="p", probe__p=[1e-4, 1e-4, 0.06], run__stop_time=9e-5)
    kept, a = run("drop_kept", **args)
    whole, b = run("drop_whole", **args, refine__drop_z=0.03)
    line = [l for l in (whole / "log.txt").read_text().splitlines() if l.startswith("bullet out")][0]
    step, change = int(line.split("step ")[1].split(",")[0]), float(line.split()[-1])
    parts, _ = run("drop_parts", **args, refine__drop_z=0.03, run__max_step=step + 20)
    parts, _ = run("drop_parts", **args, refine__drop_z=0.03, run__restart=1)
    same = (parts / "probes.csv").read_bytes() == (whole / "probes.csv").read_bytes()
    p, q = (np.genfromtxt(o / "probes.csv", delimiter=",", names=True) for o in (kept, whole))
    peak = q["p_p"].max() / p["p_p"].max() - 1
    check("Bullet-only cells are dropped after it passes", same and abs(change) < 1e-3 and abs(peak) < 0.02 and b["step"][-1] < a["step"][-1],
          "mass %+.1e, peak at the probe %+.2f%%, %d steps instead of %d, restart after the drop %s"
          % (change, 100 * peak, b["step"][-1], a["step"][-1], "identical" if same else "DIFFERS"))


def test_zones():
    """A long thin zone gets its finest level along its whole length, and a run that can't manage that refuses to start."""
    args = dict(amr__n_cell=[16, 16, 32], amr__max_level=4, geometry__prob_lo=[-0.256, -0.256, 0], geometry__prob_hi=[0.256, 0.256, 1.024],
                amr__n_error_buf=0, amr__grid_eff=0.7, geometry__is_periodic=[0, 0, 0], refine__zones=["ball", "bore"],
                refine__ball__sphere=[0, 0, 0.9, 0.05], refine__ball__level=4, refine__bore__cyl=[0.0053, 0.1, 0.9], refine__bore__level=4,
                run__max_step=1, run__stop_time=1e-3)
    out, _ = run("zones", **args)
    z = np.arange(0.101, 0.9, 0.002)
    fine = np.zeros(len(z), bool)
    for b in read_slice(last_slice(out))[2]:
        nz, nx = b["V"].shape
        if b["lev"] == 4 and b["x0"] < 1e-3 < b["x0"] + nx * b["dx"]:
            fine |= (z > b["z0"]) & (z < b["z0"] + nz * b["dx"])
    try:
        run("zones_short", **args, amr__max_grid_iterations=4)
        refused = False
    except RuntimeError as e:
        refused = "refinement zones" in str(e)
    check("Long thin zone is refined along its whole length", fine.all() and refused,
          "finest cells along %.0f%% of it, unfinished grid %s" % (100 * fine.mean(), "refused" if refused else "ACCEPTED"))


def piston(name, n, travel, speed, length=0.02, stop=None, closed=True):
    """A 9.02 mm flat piston in a 9 mm bore, n cells per 9.6 mm."""
    dx = 0.0096 / n
    nz = 8 * round(0.1152 / dx / 8)
    return run(name, amr__n_cell=[2 * n if n < 8 else n + (-n) % 8] * 2 + [nz],
               geometry__prob_lo=[-dx * (n + (-n) % 8) / 2] * 2 + [0], geometry__prob_hi=[dx * (n + (-n) % 8) / 2] * 2 + [nz * dx],
               geometry__is_periodic=[0, 0, 0], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3,
               solid__tubes="t", solid__t=[0.0045, 9, -1, 9],
               bullet__outline_s=[0, 0, length, length], bullet__outline_r=[0, 0.00451, 0.00451, 0],
               bullet__t=[0, 1], bullet__z=[0.03, 0.03 + speed], bullet__v=[speed, speed],
               run__stop_time=stop or travel / speed, run__plane_z=0.04 + travel / 2, run__cfl=0.5)


def test_piston_mass():
    err, pv = [], []
    for n in (8, 16, 24):
        out, d = piston(f"piston_{n}", n, 0.015, 60.0)
        err.append(np.max(abs(d["mass_kg"] / d["mass_kg"][0] - 1)))
        _, base, q = axis_line(last_slice(out))
        ahead, L1, L0 = q["z"] > base + 0.021, 0.1152 - base - 0.02, 0.1152 - 0.05
        pv.append(q["p"][ahead].mean() / 101325 / (L0 / L1) ** G - 1)
    check("Piston in a closed tube keeps mass (8/16/24 cells)", max(err) < rounding(1e-11), "relative error %.1e %.1e %.1e" % tuple(err))
    check("Piston compression against pV^1.4", abs(pv[-1]) < 0.05, "mean pressure off by " + " ".join("%.2f%%" % (100 * v) for v in pv))


def test_piston_shock():
    w, T, p0 = 320.0, 300.0, 101325.0
    c, rho0 = np.sqrt(G * R * T), p0 / R / T
    k = (G + 1) / 4 * w
    S = k + np.sqrt(k * k + c * c)
    p_front, p_back = p0 + rho0 * S * w, p0 * (1 - (G - 1) / 2 * w / c) ** (2 * G / (G - 1))
    rows = []
    for n in (8, 16, 32):
        t = 6e-5
        out, d = piston(f"piston_shock_{n}", n, 0, w, stop=t)
        _, base, q = axis_line(last_slice(out))
        nose = base + 0.02
        z, p = q["z"], q["p"]
        zs = 0.05 + S * t
        mid = (z > nose + 0.2 * (zs - nose)) & (z < nose + 0.8 * (zs - nose))
        cross = z[(z > nose) & (p > 0.5 * (p0 + p_front))].max() + 0.5 * (z[1] - z[0])
        # Behind the base the gas is uniform between the base and the tail of the rarefaction.
        tail = 0.03 + (w - (c - (G - 1) / 2 * w)) * t
        back = (z < base - 0.0008) & (z > max(tail, 0.03) if tail < base else True) & (z > base - 0.004)
        rows.append((p[mid].mean() / p_front - 1, (cross - 0.05) / (zs - 0.05) - 1, p[back].mean() / p_back - 1,
                     np.ptp(p[back]) / p_back))
    detail = "; ".join("ahead %+.2f%%, shock speed %+.2f%%, behind %+.2f%% (ripple %.1f%%)" % tuple(100 * v for v in r) for r in rows)
    r = rows[-1]
    check("Piston shock against the exact solution (8/16/32 cells)",
          abs(r[0]) < 0.01 and abs(r[1]) < 0.015 and abs(r[2]) < 0.05, detail)


def test_free_piston():
    """High pressure drives a loose piston from rest: its speed against the exact simple waves, and its energy against the gas's."""
    p1, T1, p0, T0, m = 1e6, 600.0, 101325.0, 300.0, 2e-5
    c1, c0, rho0, area = np.sqrt(G * R * T1), np.sqrt(G * R * T0), p0 / R / T0, np.pi * 0.0045**2
    rows = []
    for n in (8, 16, 32):
        dx = 0.0096 / n
        nz = 8 * round(0.1152 / dx / 8)
        out, d = run(f"free_piston_{n}", amr__n_cell=[2 * n if n < 8 else n + (-n) % 8] * 2 + [nz],
                     geometry__prob_lo=[-dx * (n + (-n) % 8) / 2] * 2 + [0], geometry__prob_hi=[dx * (n + (-n) % 8) / 2] * 2 + [nz * dx],
                     geometry__is_periodic=[0, 0, 0], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, solid__tubes="t", solid__t=[0.0045, 9, -1, 9],
                     bullet__outline_s=[0, 0, 0.02, 0.02], bullet__outline_r=[0, 0.00451, 0.00451, 0], bullet__t=[-1, 0], bullet__z=[0.04, 0.04],
                     bullet__v=[0, 0], bullet__free=1, bullet__mass=m, init__regions="a", init__a__cyl=[0.0046, -1, 0.05], init__a__p=p1, init__a__T=T1,
                     gas__T_ambient=T0, run__stop_time=7e-5, run__diag_int=1, run__cfl=0.5)
        t = np.linspace(0, d["t_s"][-1], 20001)
        v = 0.0
        for dt in np.diff(t):
            k = (G + 1) / 4 * v
            ahead = p0 + rho0 * v * (k + np.sqrt(k * k + c0 * c0))
            v += dt * area / m * (p1 * (1 - (G - 1) / 2 * v / c1) ** (2 * G / (G - 1)) - ahead)
        moving = 0.5 * m * d["bullet_speed_m_per_s"] ** 2
        rows.append((d["bullet_speed_m_per_s"][-1] / v - 1, (d["energy_J"][0] - d["energy_J"][-1]) / moving[-1] - 1))
    check("Loose piston driven by gas against the exact solution (8/16/32 cells)", abs(rows[-1][0]) < 0.01 and abs(rows[-1][1]) < 0.01,
          "ends at %.1f m/s; " % v + "; ".join("speed %+.2f%%, energy the gas lost %+.2f%%" % tuple(100 * x for x in r) for r in rows))


def test_free_restart():
    """A loose bullet in a rubbing gas comes out of a stop and restart with the same speed, bit for bit, and without `free` nothing changes."""
    args = dict(amr__n_cell=[16, 16, 48], amr__max_level=1, geometry__prob_lo=[-0.012, -0.012, 0], geometry__prob_hi=[0.012, 0.012, 0.072],
                geometry__is_periodic=[0, 0, 0], refine__zones="z", refine__z__box=[-0.006, -0.006, 0.01, 0.006, 0.006, 0.05], refine__z__level=1,
                solid__tubes="t", solid__t=[0.0051, 9, 0.04, 0.045], init__regions="a", init__a__cyl=[0.0045, -1, 0.02], init__a__p=3e6,
                init__a__T=900, init__a__w=300, turb__model="ke", wall__friction=1, bullet__outline_s=[0, 0, 0.01, 0.01],
                bullet__outline_r=[0, 0.0045, 0.0045, 0], bullet__t=[-1, 1e-5], bullet__z=[-299.9832, 0.0232], bullet__v=[300, 300],
                bullet__mass=1e-4, run__diag_int=1, run__stop_time=5e-5)
    whole, d = run("free_whole", **args, bullet__free=1)
    run("free_parts", **args, bullet__free=1, run__max_step=60)
    parts, _ = run("free_parts", **args, bullet__free=1, run__restart=1)
    same = all((parts / f).read_bytes() == (whole / f).read_bytes() for f in ("probes.csv", "diag.csv")) and (
        last_slice(parts).read_bytes() == last_slice(whole).read_bytes())
    v, dt = d["bullet_speed_m_per_s"], np.diff(d["t_s"], prepend=0)
    # The push in each row covers the step that ends there; the first step after the release only sets the speed.
    summed = v[0] + np.sum(d["bullet_push_N"] * dt) / 1e-4
    check("Loose bullet restarts exactly and gains what the gas pushes", same and abs(v[-1] - v[0]) > 1 and abs(summed / v[-1] - 1) < 1e-6 and len(v) > 61,
          "%.2f to %.2f m/s over %d steps, stopped at 60, restart %s" % (v[0], v[-1], len(v) - 1, "the same" if same else "DIFFERENT"))


def test_couette():
    """A cylinder spinning in a fixed tube drags the gas round; at low Reynolds number the steady flow is known exactly."""
    r1, r2, surface, mu, rows = 0.004, 0.008, 100.0, 0.12, []
    for n in (32, 64):
        _, d = run(f"couette_{n}", amr__n_cell=[n, n, 8], geometry__prob_lo=[-0.0096, -0.0096, 0], geometry__prob_hi=[0.0096, 0.0096, 0.1536 / n],
                   geometry__is_periodic=[0, 0, 1], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, solid__tubes="t", solid__t=[r2, 9, -1, 9],
                   bullet__outline_s=[0, 0, 2, 2], bullet__outline_r=[0, r1, r1, 0], bullet__t=[0, 1], bullet__z=[-1, -1], bullet__v=[0, 0],
                   bullet__spin_rad_per_s=surface / r1, wall__friction=1, wall__viscosity=mu, run__stop_time=1.2e-4, run__diag_int=50,
                   field__box=[-0.0096, -0.0096, 0, 0.0096, 0.0096, 0.1536 / n], field__level=0, field__dt=6e-5)
        out = OUT / f"couette_{n}"
        _, _, (x0, y0, _), dx, f = read_field(sorted(out.glob("field_*.bin"))[-1])
        y, x = np.meshgrid(y0 + dx * np.arange(f["u"].shape[1]), x0 + dx * np.arange(f["u"].shape[2]), indexing="ij")
        x, y = x - round((x.min() + x.max()) / 2, 6), y - round((y.min() + y.max()) / 2, 6)
        r = np.hypot(x, y)
        swirl = (x * f["v"][2] - y * f["u"][2]) / r
        inside = (r > r1 + dx) & (r < r2 - dx) & np.isfinite(swirl)
        exact = surface / r1 * r1**2 / (r2**2 - r1**2) * (r2**2 / r - r)
        torque = 4 * np.pi * mu * surface / r1 * r1**2 * r2**2 / (r2**2 - r1**2) * 0.1536 / n
        t = -d["bullet_torque_Nm"]
        # The last step is cut short, which skews its reading.
        rows.append((np.abs(swirl - exact)[inside].max() / surface, t[-2] / torque - 1, t[-2] / t[len(t) // 2] - 1))
    check("Spinning cylinder in a tube against the exact laminar flow (7/13 cells across the gap)",
          rows[1][0] < 0.07 and abs(rows[1][1]) < 0.05 and abs(rows[1][1]) < abs(rows[0][1]) and abs(rows[1][2]) < 0.02,
          "; ".join("swirl off by at most %.1f%% of the surface speed, torque %+.1f%% (still changing %+.1f%%)" % tuple(100 * v for v in q) for q in rows))


def test_pipe():
    """Gas coasting through an endless smooth pipe slows down as Colebrook's friction factor says."""
    rows, D, L = [], 0.009, 0.0045
    for n, p in ((16, 101325), (32, 101325), (16, 2e6)):
        m, dx = n + 8, D / n
        nz = 8 * round(L / dx / 8)
        _, d = run(f"pipe_{n}_{p:.0f}", amr__n_cell=[m, m, nz], geometry__prob_lo=[-m * dx / 2] * 2 + [0], geometry__prob_hi=[m * dx / 2] * 2 + [nz * dx],
                   geometry__is_periodic=[0, 0, 1], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, solid__tubes="t", solid__t=[D / 2, 9, -1, 9],
                   init__regions="a", init__a__box=[-1, -1, -1, 1, 1, 1], init__a__p=p, init__a__T=300, init__a__w=100, turb__model="ke",
                   wall__friction=1, run__stop_time=2.5e-3, run__diag_int=500)
        area, length = np.pi * D**2 / 4, nz * dx
        rho, u = d["mass_kg"][-1] / area / length, d["mz_Ns"][-1] / d["mass_kg"][-1]
        got = 8 * d["wall_friction_N"][-1] / (np.pi * D * length) / (rho * u**2)
        T = p / rho / R
        re = rho * u * D / (1.458e-6 * T**1.5 / (T + 110.4))
        f = 0.02
        for _ in range(30):
            f = (-2 * np.log10(2.51 / re / np.sqrt(f))) ** -2
        lost = (d["mz_Ns"][-2] - d["mz_Ns"][-1]) / (d["t_s"][-1] - d["t_s"][-2]) / np.mean(d["wall_friction_N"][-2:])
        rows.append((n, re, got, f, got / f - 1, lost))
    check("Smooth pipe friction against Colebrook", all(abs(r[4]) < 0.15 and abs(r[5] - 1) < 0.01 for r in rows),
          "; ".join("%d cells, Re %.0f: %.4f, not %.4f (%+.1f%%)" % (*r[:4], 100 * r[4]) for r in rows))


def test_rifling():
    """Gas coasting through a rifled pipe turns the way the grooves do, never faster than they lead it, and loses only what the wall takes."""
    D, L, n = 0.009, 0.0045, 16
    m, dx, rows = n + 8, D / n, []
    nz = 8 * round(L / dx / 8)
    for way in (0, 1, -1):
        out, d = run(f"rifling_{way}", amr__n_cell=[m, m, nz], geometry__prob_lo=[-m * dx / 2] * 2 + [0], geometry__prob_hi=[m * dx / 2] * 2 + [nz * dx],
                     geometry__is_periodic=[0, 0, 1], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, solid__tubes="t", solid__t=[D / 2, 9, -1, 9],
                     init__regions="a", init__a__box=[-1, -1, -1, 1, 1, 1], init__a__p=2e6, init__a__T=300, init__a__w=100, turb__model="ke",
                     wall__friction=1, run__stop_time=4e-3, run__diag_int=500, rifling__twist=way * 2 * np.pi / 0.254,
                     rifling__depth=1.143e-4 * abs(way), rifling__radius=D / 2, rifling__z0=-1, rifling__z1=1)
        b = read_slice(last_slice(out))[2][0]
        x = b["x0"] + dx * (np.arange(b["w"].shape[1]) + 0.5)
        k, open_ = b["w"].shape[0] // 2, b["V"][b["V"].shape[0] // 2] >= 0.99
        # On y = 0 the swirl is v, which turns with the grooves where x > 0 and against them where x < 0.
        turn = np.where(open_, b["v"][k] * np.sign(x), 0) / np.maximum(b["w"][k] * 2 * np.pi / 0.254 * np.abs(x), 1e-9)
        rows.append((way, turn[open_].min(), turn[open_].max(), d["mz_Ns"][-1] / d["mass_kg"][-1], d["mass_kg"][-1] / d["mass_kg"][0] - 1))
    plain, right, left = rows
    check("Rifling turns the gas with the grooves", abs(plain[2]) < 1e-3 and 0.05 < right[2] < 1.05 and abs(right[2] + left[1]) < 0.02
          and right[3] < plain[3] * 1.001 and max(abs(r[4]) for r in rows) < rounding(1e-12),
          "; ".join("twist %+d: turning %.3f to %.3f of the grooves' rate, %.2f m/s left, mass %+.0e" % r for r in rows))


def test_pipe_heat():
    """Hot gas coasting through a cold smooth pipe loses heat as Gnielinski's correlation says, with his factor for a short pipe."""
    rows, D, L = [], 0.009, 0.0045
    for n, p, T0 in ((16, 101325, 360), (16, 2e6, 1000), (32, 2e6, 1000)):
        m, dx = n + 8, D / n
        nz = 8 * round(L / dx / 8)
        _, d = run(f"heat_{n}_{T0}", amr__n_cell=[m, m, nz], geometry__prob_lo=[-m * dx / 2] * 2 + [0], geometry__prob_hi=[m * dx / 2] * 2 + [nz * dx],
                   geometry__is_periodic=[0, 0, 1], bc__lo=["wall"] * 3, bc__hi=["wall"] * 3, solid__tubes="t", solid__t=[D / 2, 9, -1, 9],
                   init__regions="a", init__a__box=[-1, -1, -1, 1, 1, 1], init__a__p=p, init__a__T=T0, init__a__w=200 if T0 > 500 else 100,
                   turb__model="ke", wall__friction=1, wall__temperature=300, run__stop_time=1.5e-3, run__diag_int=250)
        area, length = np.pi * D**2 / 4, nz * dx
        mass, u = d["mass_kg"][-2], d["mz_Ns"][-2] / d["mass_kg"][-2]
        cp = 3.5 * R
        T = (d["energy_J"][-2] / mass - u**2 / 2) / (2.5 * R)
        mu = 1.458e-6 * T**1.5 / (T + 110.4)
        re = mass / area / length * u * D / mu
        f = (0.79 * np.log(re) - 1.64) ** -2 / 8
        nu = f * (re - 1000) * 0.7 / (1 + 12.7 * np.sqrt(f) * (0.7 ** (2 / 3) - 1))
        gone = np.sum(d["mz_Ns"][1:-1] / d["mass_kg"][1:-1] * np.diff(d["t_s"][:-1]))
        nu *= 1 + (D / gone) ** (2 / 3)
        want = nu * mu * cp / 0.7 / D * (T + 0.445 * u**2 / cp - 300) * np.pi * D * length
        lost = (d["energy_J"][-3] - d["energy_J"][-2]) / (d["t_s"][-2] - d["t_s"][-3]) / np.mean(d["wall_heat_W"][-3:-1])
        rows.append((n, re, T, d["wall_heat_W"][-2], want, d["wall_heat_W"][-2] / want - 1, lost))
    check("Smooth pipe heat loss against Gnielinski", all(abs(r[5]) < 0.25 and abs(r[6] - 1) < 0.01 for r in rows),
          "; ".join("%d cells, Re %.0f, gas %.0f K: %.1f W, not %.1f (%+.1f%%), energy lost / heat %.4f" % (*r[:5], 100 * r[5], r[6]) for r in rows))


def gap_flow(level, name="gap", **more):
    """Quarter model: mass flow over the ideal choked flow, with 2^level cells across the annulus."""
    p0, T0 = 1e6, 600.0
    ideal = np.pi * (0.0051**2 - 0.0046**2) * p0 * np.sqrt(G / R / T0) * (2 / (G + 1)) ** ((G + 1) / 2 / (G - 1))
    _, d = run(f"{name}_{2**level}", amr__n_cell=[16, 16, 48], amr__max_level=level, amr__max_grid_size=16,
               amr__n_error_buf=0, amr__grid_eff=0.95, geometry__prob_lo=[0, 0, 0], geometry__prob_hi=[0.008, 0.008, 0.024],
               geometry__is_periodic=[0, 0, 0], bc__lo=["wall", "wall", "ambient"], bc__hi=["wall", "wall", "outflow"],
               gas__p_ambient=p0, gas__T_ambient=T0, init__regions="lo", init__lo__box=[-1, -1, 0.014, 1, 1, 1],
               init__lo__p=5e4, init__lo__T=300, solid__tubes="t", solid__t=[0.0051, 9, 0.011, 0.014],
               bullet__outline_s=[0, 0, 0.010, 0.010], bullet__outline_r=[0, 0.0046, 0.0046, 0],
               bullet__t=[0, 1], bullet__z=[0.005, 0.005], bullet__v=[0, 0], refine__zones="ring",
               refine__ring__cyl=[0.0056, 0.0095, 0.0155, 0.0043], refine__ring__level=level,
               run__stop_time=4e-5, run__plane_z=0.012, run__diag_int=5, **more)
    t, flow = d["t_s"], d["plane_flow_kg_per_s"] * 4 / ideal
    return [flow[(t > a) & (t <= b)].mean() for a, b in ((2e-5, 3e-5), (3e-5, 4.1e-5))]


def test_gap():
    flows = [gap_flow(level) for level in (1, 2, 3)]
    cd = [f[1] for f in flows]
    steady = max(abs(b / a - 1) for a, b in flows)
    check("Choked 0.5 mm annulus at 2/4/8 cells, flow over ideal",
          0.6 < min(cd) and max(cd) < 1.02 and steady < 0.02 and abs(cd[1] / cd[2] - 1) < abs(cd[0] / cd[2] - 1),
          "%.4f %.4f %.4f (vs 8 cells: %+.1f%%, %+.1f%%); change over the last 10 us: " % (*cd, 100 * (cd[0] / cd[2] - 1), 100 * (cd[1] / cd[2] - 1))
          + " ".join("%+.2f%%" % (100 * (b / a - 1)) for a, b in flows))


def test_gap_friction():
    """Friction has to lower the flow through the same annulus."""
    parts, ok = [], True
    for level in (1, 2):
        free, rubbed = gap_flow(level, "gap_free")[1], gap_flow(level, "gap_rub", wall__friction=1, turb__model="ke")[1]
        ok = ok and 0.5 < rubbed < free
        parts.append("%d cells %.3f, without friction %.3f" % (2**level, rubbed, free))
    check("Friction lowers the flow through a 0.5 mm annulus", ok, "; ".join(parts))


if __name__ == "__main__":
    tests = {k[5:]: v for k, v in list(globals().items()) if k.startswith("test_")}
    for name in sys.argv[1:] or tests:
        tests[name]()
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(not all(RESULTS))
