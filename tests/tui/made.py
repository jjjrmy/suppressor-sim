"""A results file with invented gas in the made-up can, to draw. Nothing here was simulated."""

import asyncio
import json
import time
import zipfile
from pathlib import Path

import numpy as np

from ssim.geometry import mesh, plain
from ssim.geometry.prep import barrel_solid
from ssim.results import flow

MUZZLE, SPEED = 11.2, 320.0
FIELDS = {"pressure": ("log", 3000.0), "temperature": ("linear", 1500.0), "density": ("log", 12.0), "mach": ("linear", 3.0), "speed": ("linear", 1200.0), "gas": ("linear", 1.0), "schlieren": ("linear", 1.0)}


def base_at(ms):
    return MUZZLE + SPEED * np.asarray(ms)


def metal(x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Where the can and the barrel are on the cut"""
    r, in_can = np.abs(x), (z >= 0) & (z <= plain.LENGTH)
    washers = np.any([(z >= a) & (z <= b) for a, b in plain.WASHERS], 0) | (z < plain.MOUNT)
    return (in_can & (((r > plain.INSIDE) & (r < plain.OUTSIDE)) | (washers & (r > plain.BORE) & (r < plain.OUTSIDE)))) | ((z < MUZZLE) & (r > 4.5) & (r < 9.5))


def gas(ms: float, x: np.ndarray, z: np.ndarray) -> dict[str, np.ndarray]:
    """Fills each chamber as the bullet passes and then drains, with a plume ahead of the can. Made up, only to look at."""
    r, front = np.abs(x), float(base_at(ms))
    inside = (r < plain.INSIDE) & (z <= plain.LENGTH)
    reach = np.clip((front + 6 - z) / 14, 0, 1) * np.where(z < MUZZLE, r < 5, np.where(z <= plain.LENGTH, inside, np.exp(-((r / (6 + 0.35 * (z - plain.LENGTH))) ** 2))))
    filled = np.where(r < 6, 1, np.clip((front - z) / 45, 0, 1))
    wave = 1 + 0.35 * np.cos((z - front) / 7) * np.exp(-r / 9)
    left = np.exp(-max(ms, 0) / 1.6) * np.exp(-np.clip(z, 0, None) / 130)
    much = reach * filled * wave * left
    return {"pressure": 2600 * much, "temperature": 293 + 900 * reach * filled * (0.6 + 0.4 * wave) * np.exp(-max(ms, 0) / 4), "density": 1.2 + 6 * much, "mach": 2.2 * reach * np.exp(-r / 7) * wave,
            "speed": 950 * reach * np.exp(-r / 8) * wave, "gas": np.clip(reach * filled, 0, 1), "schlieren": np.clip(np.abs(np.sin((z - front) / 5)) * reach * np.exp(-r / 10), 0, 1)}


def grid(times, side: float, low: float, high: float, h: float) -> dict:
    x, z = np.arange(-side + h / 2, side, h), np.arange(low + h / 2, high, h)
    X, Z = np.meshgrid(x, z, indexing="ij")
    solid = metal(X, Z)
    frames = [gas(t, X, Z) for t in times]
    return {"nx": len(x), "nz": len(z), "x0": x[0], "z0": z[0], "h": h, "times": list(times),
            "fields": {name: flow.coded(np.where(solid, np.nan, np.stack([f[name] for f in frames])), *scale) for name, scale in FIELDS.items()}}


def streamlines() -> dict:
    """Straight ones from the muzzle"""
    some, rows, n = np.random.default_rng(1), [], []
    for start, angle, turn in zip(some.uniform(0, 1.5, 250), some.uniform(-0.25, 0.25, 250), some.uniform(0, np.pi, 250)):
        s = np.arange(0, 150, 3.0)
        out = np.clip(s * np.tan(angle), -4.5, 4.5)
        rows.append(np.stack([out * np.cos(turn) / 0.01, (MUZZLE + s) / 0.01, (start + s / 600) / 1e-4, np.full(len(s), 600 / 0.05), out * np.sin(turn) / 0.01], 1))
        n.append(len(s))
    return {"n": n, "d": flow.packed(np.concatenate(rows).round().astype("<i2").tobytes())}


SPECTRUM_HZ = [500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000]


def recorded() -> dict[str, dict]:
    """What the charts show, as the files beside the flow hold it"""
    t = np.linspace(-0.15, 7, 900)
    rise = lambda at, top, fall: np.where(t > at, top * (1 - np.exp(-(t - at) / 0.05)) * np.exp(-(t - at) / fall), 0)  # noqa: E731
    blast = lambda top: (top * np.exp(-((np.arange(420) / 420 - 0.45) / 0.03) ** 2)).tolist()  # noqa: E731
    wave = lambda top: {"t0_ms": 2.0, "dt_ms": 0.01, "Pa": (top * np.sin(np.arange(700) / 30) * np.exp(-np.arange(700) / 150)).tolist()}  # noqa: E731
    probes = lambda top: {spot: {"peak": top * share, "kPa": blast(top * share)} for spot, share in (("front", 1), ("angle", 0.6), ("side", 0.2))}  # noqa: E731
    return {
        "live-can": {"t_ms": t.tolist(), "gas_g": rise(0, 0.05, 9).tolist(), "front_K": (293 + rise(0.45, 200, 3)).tolist(), "force_N": (rise(0, 400, 0.3) - rise(0.3, 150, 0.3)).tolist(),
                     "chambers": [{"name": name, "z0": 30 * i, "z1": 30 * i + 30, "kPa": rise(0.08 * i, 900 - 130 * i, 0.8 + 0.1 * i).tolist()} for i, name in enumerate(("BC", "B1", "B2", "B3", "B4"))]},
        "pressure": {"can": probes(4.0), "bare": probes(30.0)},
        "sound": {"can": {"m1": wave(60), "ear": wave(50)}, "bare": {"m1": wave(500), "ear": wave(420)}},
    }


def results_file(path: Path, planes: bool = True) -> Path:
    """`planes=False` leaves out what older files don't have: the mid-planes, the bare muzzle's flow and everything over time."""
    made = [mesh.from_solid(solid) for solid in (plain.solid(), barrel_solid(0.0, MUZZLE, 200.0, 9.0, 12.7, 19.05, (15.0, 10.0)))]
    tris = [one.vertices[one.faces] for one in made]
    times = np.round(np.concatenate([np.arange(-0.15, 1.0, 0.025), np.arange(1.0, 5.01, 0.2)]), 3)
    data = {"paths": streamlines(), "loops": {"can": flow.section(tris[0]), "barrel": flow.section(tris[1])},
            "can": flow.packed(flow.stl_bytes(tris[0])), "barrel": flow.packed(flow.stl_bytes(tris[1]))}
    x, z = np.arange(-39, 40, 2.0), np.arange(-20, 220, 2.0)
    X, Z = np.meshgrid(x, z, indexing="ij")
    kpa = np.stack([gas(t, X, Z)["pressure"] for t in times[::4]])
    data["sec"] = {"nx": len(x), "nz": len(z), "x0": -39.0, "z0": -20.0, "h": 2.0, "times": times[::4].tolist(),
                   "p": flow.packed(np.round(np.log1p(kpa) / np.log1p(flow.SECTION_TOP_KPA) * 127).clip(0, 127).astype(np.int8).tobytes())}
    speeds = [np.broadcast_to(gas(t, X, Z)["speed"].T[:, None, :], (len(z), len(x), len(x))) for t in times[::4]]
    data["vol"] = {"times": times[::4].tolist(), "max": 1200, "n": len(x), "nz": len(z), "R": 39.0, "z0": -20.0, "h": 2.0,
                   "u": [flow.coded_speed(np.stack([np.zeros_like(s), np.zeros_like(s), s]), 1200) for s in speeds]}
    if planes:
        data |= {"plane": grid(times.tolist(), 40, -48, 200, 1.0), "planeWide": grid(times.tolist(), 120, 100, 360, 2.0)}
    figures = {"front_dB": "12.3 dB", "side_dB": "18.0 dB", "in_front_dB": None, "spl_1m_dBA": 130.0, "spl_ear_dBA": 128.0, "push": "1.10×", "exit": "700 K", "peak": "2.00 MPa", "muzzle": MUZZLE, "front": plain.LENGTH, "heat": {"total_J": 40}}
    manifest = {"name": "made-up-can", "setup": {"cal": "9mm", "load": "147 gr subsonic"}, "solver": {"mode": "bullet", "bullet": {"can": {"t_ms": [-0.16, 6], "base_mm": base_at([-0.16, 6]).tolist()}}},
                "results": {"can": figures, "bare": {"spl_1m_dBA": 148.0, "spl_ear_dBA": 146.0, "push": "1.00×", "exit": "880 K"}, "flow": {"can": "results/flow-can.json"}}}
    files, results = {"results/flow-can.json": data}, manifest["results"]
    if planes:
        louder = {"hz": SPECTRUM_HZ, "dB": (120 - 2.0 * np.abs(np.arange(16) - 5)).tolist()}
        results["bare"] |= {"muzzle": MUZZLE, "front": MUZZLE, "sound": {"spectrum": louder}}
        figures |= {"sound": {"spectrum": louder | {"dB": [v - 20 for v in louder["dB"]]}},
                    "heat": {"total_J": 40, "parts": [{"name": name, "J": j} for name, j in (("BC", 15), ("B1", 12), ("B2", 8), ("B3", 5))],
                             "string": {"material": "Steel", "limit_K": 800, "rounds_per_min": 60, "shots": list(range(61)), "K": (293 + 400 * (1 - np.exp(-np.arange(61) / 30))).tolist()}}}
        manifest["solver"]["bullet"]["bare"] = manifest["solver"]["bullet"]["can"]
        results |= {"live": {"can": "results/live-can.json"}, "pressure": "results/pressure.json", "sound": "results/sound.json"}
        results["flow"]["bare"] = "results/flow-bare.json"
        files["results/flow-bare.json"] = {k: v for k, v in data.items() if k != "can"} | {"loops": {"barrel": data["loops"]["barrel"]}}
        files |= {f"results/{name}.json": one for name, one in recorded().items()}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr("manifest.json", json.dumps(manifest))
        for name, one in files.items():
            out.writestr(name, json.dumps(one))
    return path


def drive(app, steps, size=(130, 40)) -> None:
    """Runs an app without a terminal. `steps` gets its pilot, and a `wait` for something to be true."""
    async def run():
        async with app.run_test(size=size) as pilot:
            async def wait(true, seconds=30):
                end = time.monotonic() + seconds
                while not true():
                    assert time.monotonic() < end, f"it took too long on {app.screen}"
                    await pilot.pause(0.05)

            await steps(pilot, wait)

    asyncio.run(run())


def until(true, seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "it took too long"
        time.sleep(0.02)
