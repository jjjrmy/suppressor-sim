"""Write a can run and its bare run as a `.gcsim` file: a zip of `mimetype`, manifest.json and hashed result files."""

import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import numpy as np

from ssim import EXTENSION, solver_version
from ssim.cloud.case import port_cells
from ssim.geometry.library import load_threads
from ssim.results import ADAPTER
from ssim.results.flow import flow_data, triangles, volume_used
from ssim.results.live import after_run, air_drawn_in_g, bullet_speed, gas_exit_ms, gas_slowed, gas_temperatures, live_data
from ssim.results.plane import plane_data
from ssim.results.run import Run, check_pair, read_slice
from ssim.results.score import score, volume_m3
from ssim.thermal.model import materials

MIME, FORMAT = "application/x-ssim", "ssim/1"
# The app's front figure. Runs from before it existed only have r150_a0, which the bullet flies through.
FRONT, OLD_FRONT = "r150_front", "r150_a0"
UI_PROBES = {"front": FRONT, "angle": "r150_a45", "side": "lat300_muzzle"}
EXIT_PROBES = [f"r{r}_a{a}" for r in (150, 300) for a in (0, 45, 90)]
# The bullet flies through these, so their peaks are its own pressure wave.
ON_AXIS = ("r150_a0", "r300_a0")
TRACE_END_MS, TRACE_SAMPLES = 5.0, 420
# What the clock starts from.
ZERO = {"bullet": "the bullet leaves the barrel", "kit": "the gas starts to leave the barrel"}
GRAIN_KG = 6.479891e-5
SPEED_OF_SOUND = 343
GPUS = ("H100", "A100")
# Cartridge id: the app's caliber, its default barrel thread and its loads by bullet weight in grains.
CALIBERS = {
    "9mm-luger": ("9mm", "1/2x28", {147: "147 gr subsonic", 124: "124 gr", 115: "115 gr"}),
    "300-blk": (".300 BLK", "5/8x24", {}),
    "22-lr": (".22 LR", "1/2x28", {40: "40 gr"}),
    "223-rem": ("5.56", "1/2x28", {55: "55 gr"}),
    "45-acp": (".45 ACP", ".578x28", {230: "230 gr"}),
    "32-acp": (".32 ACP", "1/2x28", {73: "73 gr"}),
    "40-sw": (".40", "9/16x24", {180: "180 gr"}),
    "10mm-auto": ("10mm", "9/16x24", {180: "180 gr"}),
}


def trace(run: Run, probe: str) -> dict:
    """Highest gauge pressure in each slice of a square-root clock, in kPa, and the peak of the whole run."""
    dp, t = run.gauge(probe) / 1e3, (run.probes["t_s"] - run.exit_time) * 1e3
    good = np.isfinite(dp)
    if not good.any() or t[good][-1] < TRACE_END_MS * (1 - 1e-6):
        raise ValueError(f"{run.path}: the run must go on for {TRACE_END_MS:g} ms after {ZERO[run.mode]}")
    dp, t = dp[good], t[good]
    if dp.max() <= 0:
        raise ValueError(f"{run.path}: no blast reached probe {probe}")
    kpa = np.interp(TRACE_END_MS * ((np.arange(TRACE_SAMPLES) + 0.5) / TRACE_SAMPLES) ** 2, t, dp)
    shown = (t >= 0) & (t < TRACE_END_MS)
    bins = np.minimum((np.sqrt(t[shown] / TRACE_END_MS) * TRACE_SAMPLES).astype(int), TRACE_SAMPLES - 1)
    highest = np.full(TRACE_SAMPLES, -np.inf)
    np.maximum.at(highest, bins, dp[shown])
    kpa = np.where(np.isfinite(highest), highest, kpa)
    return {"peak": float(f"{dp.max():.6g}"), "kPa": np.round(kpa, 4).tolist()}


def exit_probes(run: Run) -> list[str]:
    return [p for p in EXIT_PROBES if run.mode == "kit" or p not in ON_AXIS]


def quieter_dB(can: Run, bare: Run, probes: list[str]) -> float:
    """Mean over the probes of how far the can's peak is below the bare one."""
    return float(np.mean([20 * np.log10(np.nanmax(bare.gauge(p)) / np.nanmax(can.gauge(p))) for p in probes]))


def bolt_impulse(run: Run, end: float) -> float:
    """Gauge pressure at the breech over time, in Pa s. The bore area cancels in the ratio."""
    t, dp = run.probes["t_s"], run.gauge("breech")
    good = np.isfinite(dp) & (t <= end)
    return float(np.trapezoid(dp[good], t[good]))


def exit_temperature(run: Run) -> float | None:
    """Hottest gas in the first cells past the exit hole, over the saved mid-plane slices."""
    radius, hottest = run.geometry["bore_mm"] / 2e3, None
    # The first slice is the starting state, not a result.
    for _, path in run.files("slice")[1:]:
        found = {}
        for b in read_slice(path)[1]:
            nz, nx = b["T"].shape
            k, x = int(np.ceil((run.exit_z - b["z0"]) / b["dx"] - 0.5)), b["x0"] + b["dx"] * (np.arange(nx) + 0.5)
            if 0 <= k < nz:
                hot = b["T"][k][(np.abs(x) < radius) & (b["V"][k] > 0)]
                if len(hot):
                    found[b["level"]] = max(found.get(b["level"], 0.0), float(hot.max()))
        if found:
            hottest = max(hottest or 0.0, found[max(found)])
    return hottest


def bullet_motion(run: Run) -> dict:
    t, base = (run.diag["t_s"] - run.exit_time) * 1e3, (run.diag["bullet_base_m"] + run.shift) * 1e3
    pick = np.unique(np.linspace(0, len(t) - 1, min(len(t), 200)).astype(int))
    motion = {"t_ms": np.round(t[pick], 5).tolist(), "base_mm": np.round(base[pick], 3).tolist()}
    return motion if run.twist_mm is None else motion | {"twist_mm": run.twist_mm}


def setup_of(run: Run, notes: list[str]) -> dict:
    g, handoff = run.geometry, run.handoff
    cartridge, load_id = run.cartridge
    if cartridge is None:
        notes.append("the run doesn't name its cartridge; the file says 9mm, 147 gr subsonic")
    elif cartridge not in CALIBERS:
        raise ValueError(f"{run.path}: the app has no caliber for {cartridge}")
    cal, usual, loads = CALIBERS[cartridge or "9mm-luger"]
    named = re.match(r"(\d+(?:\.\d+)?)-", load_id)
    grains = handoff["bullet"]["mass_kg"] / GRAIN_KG if handoff else float(named[1]) if named else None
    if cal == ".300 BLK":
        speed = handoff.get("handoff", {}).get("v_m_per_s")
        if speed is None and grains is None:
            notes.append("the run doesn't name its load; the file says Subsonic")
        slow = speed < SPEED_OF_SOUND if speed is not None else grains is None or grains >= 180
        load = "Subsonic" if slow else "Supersonic"
    else:
        nearest = min(loads, key=lambda w: abs(w - grains)) if grains else next(iter(loads))
        load = loads[nearest]
        if cartridge and grains is None:
            notes.append(f"the run doesn't name its load; the file says {load}")
        elif grains and abs(nearest - grains) > 1:
            notes.append(f"the bullet weighs {grains:.0f} gr; the app's closest load is {load}")

    threads, mount = load_threads(), g.get("mount") if isinstance(g.get("mount"), dict) else {}
    thread = mount.get("barrel_thread")
    if thread not in threads:
        near = min(abs(t.major_mm - g["barrel_od_mm"]) for t in threads.values())
        close = [t.id for t in threads.values() if abs(t.major_mm - g["barrel_od_mm"]) < near + 0.01]
        thread = usual if usual in close else close[0]
        notes.append(f"the run doesn't name a known barrel thread; the file says {thread}, from the barrel's diameter")
    shoulder = g.get("barrel_shoulder_z_mm")
    length = mount.get("barrel_thread_length_mm") or (g["muzzle_z_mm"] - shoulder if shoulder is not None else threads[thread].barrel_length_mm)
    gpu = run.info.get("gpu")
    if gpu not in GPUS:
        notes.append("the run doesn't name its GPU; the file says H100")
        gpu = "H100"
    # can.stl already holds any mount, so the barrel always screws straight into it.
    direct = {"id": f"direct:{thread}", "name": "Direct thread", "kind": "direct_thread", "barrel_thread": thread, "can_thread": thread,
              "registers_on": "shoulder", "barrel_thread_depth_mm": 0, "seat_offset_mm": 0, "can_thread_length_mm": 0, "flange_od_mm": 0,
              "bore_mm": 0, "rear_overhang_mm": 0, "rear_bore_mm": 20, "nose_length_mm": 0, "estimated": [], "published": []}
    return {"cal": cal, "load": load, "barrel": round(g["barrel_length_mm"] / 25.4, 3), "gpu": gpu, "thread": thread,
            "threadLen": round(length, 3), "mount": direct,
            # The can has 1 mm cells there when this is missing.
            **({"port_mm": port} if (port := run.info.get("port_mm") or port_cells({k: " ".join(v) for k, v in run.inputs.items()})) else {}),
            **({"material": run.info["material"]} if run.info.get("material") in materials() else {})}


def samples(can: Run, bare: Run, peak: dict | None, tris: int, notes: list[str]) -> tuple[dict, dict]:
    end = min(can.probes["t_s"][-1] - can.exit_time, bare.probes["t_s"][-1] - bare.exit_time)
    push = [bolt_impulse(r, r.exit_time + end) for r in (can, bare)]
    if push[1] <= 0:
        raise ValueError(f"{bare.path}: no push on the bolt in this run")
    hot = [exit_temperature(r) for r in (can, bare)]
    place = lambda r: {"muzzle": round((r.muzzle + r.shift) * 1e3, 3), "front": round((r.exit_z + r.shift) * 1e3, 3)}  # noqa: E731
    a = {"key": "can", "tris": tris, **place(can), "pins": [], "push": f"{push[0] / push[1]:.2f}×",
         "front_dB": f"{quieter_dB(can, bare, exit_probes(can)):.1f} dB", "side_dB": f"{quieter_dB(can, bare, [UI_PROBES['side']]):.1f} dB"}
    a["len"] = a["front"]
    b = {"key": "bare", "len": 0, **place(bare), "pins": [], "push": "1.00×"}
    a["in_front_dB"], a["in_front_note"] = in_front(can, bare)
    for sample, value, run in ((a, hot[0], can), (b, hot[1], bare)):
        sample |= {k: run.info.get(k) for k in ("gpu", "wall_s", "cost_usd")}
        if value is None:
            notes.append(f"{run.path.resolve().name}: no slices reach the exit, so there is no exit gas temperature")
        else:
            sample["exit"] = f"{value:.0f} K"
    if "exit" in a:
        a["pins"].append([a["len"], 0, f"Exit gas {a['exit']}", f"Bare muzzle {b['exit']}" if "exit" in b else ""])
    if peak:
        a["peak"] = f"{peak['Pa'] / 1e6:.2f} MPa"
        when = f"{abs(peak['t']) * 1e3:.2f} ms {'before' if peak['t'] < 0 else 'after'} {ZERO[can.mode]}"
        a["pins"].append([round((peak["z"] + can.shift) * 1e3, 1), 0, f"Peak {a['peak']}", when, 128])
    return a, b


def in_front(can: Run, bare: Run) -> tuple[str | None, str | None]:
    """How much quieter the one spot in front is, or why there is no figure."""
    probe = ui_probes(can, bare)["front"]
    if can.mode == "bullet" and probe in ON_AXIS:
        return None, "The bullet flew through this run's front probe, so the probe measured the bullet's own pressure wave, not the shot"
    if any(run.mode == "bullet" and beside_bullet(run, probe) for run in (can, bare)):
        return None, "The loudest moment in front was the bullet passing the probe, so it shows the bullet's own pressure wave, not the shot"
    return f"{quieter_dB(can, bare, [probe]):.1f} dB", None


def beside_bullet(run: Run, probe: str) -> bool:
    """Whether the probe peaks while the bullet goes by, from half a length before its nose arrives until its base is past."""
    length, at = run.handoff["bullet"].get("length_m"), run.inputs.get(f"probe.{probe}")
    if not length or not at:
        return False
    peak = run.probes["t_s"][np.nanargmax(run.gauge(probe))]
    base = np.interp(peak, run.diag["t_s"], run.diag["bullet_base_m"])
    return base <= float(at[2]) <= base + 1.5 * length


def ui_probes(can: Run, bare: Run) -> dict[str, str]:
    """The probe behind each of the app's figures. Both runs have to have it."""
    both = all(f"p_{FRONT}" in run.probes for run in (can, bare))
    return UI_PROBES if both else UI_PROBES | {"front": OLD_FRONT}


def can_name(run: Run) -> str:
    """The can's own file name, or the case's when geometry prep didn't record one."""
    named = (run.geometry.get("source") or {}).get("file")
    if not named:
        named = f"{run.info['case']}.stl" if run.info.get("case") else "can.stl"
    return Path(named).name[-199:]


def check_peaks(run: Run, probes: dict[str, str], notes: list[str]) -> None:
    for name in dict.fromkeys([*probes.values(), *EXIT_PROBES]):
        dp = run.gauge(name)
        at = run.probes["t_s"][np.nanargmax(dp)] - run.exit_time
        if not 0 <= at * 1e3 <= TRACE_END_MS:
            notes.append(f"{run.path.resolve().name}: the peak at {name} is at {at * 1e3:.2f} ms, outside the 0 to {TRACE_END_MS:g} ms the app draws")
        if np.isnan(dp).any():
            notes.append(f"{run.path.resolve().name}: the bullet passes through {name}, so its peak can be the bullet's own pressure wave")


def content_hash(manifest: dict) -> str:
    """SHA-256 of the lines `run_id`, then `<sha256>  <path>` for each result file in path order."""
    lines = [manifest["run_id"], *(f"{entry['sha256']}  {path}" for path, entry in sorted(manifest["files"].items()))]
    return hashlib.sha256("".join(f"{line}\n" for line in lines).encode()).hexdigest()


def run_id_of(run: Run) -> str:
    """The run's id. Runs from before there were ids get one that stays the same each time."""
    return run.info.get("run_id") or hashlib.sha256(f"{run.path.resolve().name} {run.started.isoformat()}".encode()).hexdigest()[:8]


def pack(can: Run, bare: Run, name: str | None = None) -> tuple[bytes, dict]:
    """The file's bytes and its manifest."""
    check_pair(can, bare)
    notes: list[str] = []
    setup = setup_of(can, notes)
    probes = ui_probes(can, bare)
    pressure = {k: {ui: trace(run, probe) for ui, probe in probes.items()} for k, run in (("can", can), ("bare", bare))}
    for run in (can, bare):
        check_peaks(run, probes, notes)
    if can.mode == "bullet":
        notes.append("the exit figure leaves out the two probes on the bullet's path")
        if probes["front"] == OLD_FRONT:
            notes.append("the front figure is on the bullet's path, so it mostly shows the bullet's own wave")
    (can_flow, peak), (bare_flow, _) = flow_data(can), flow_data(bare)
    for flow, run in ((can_flow, can), (bare_flow, bare)):
        plane = plane_data(run)
        if plane:
            flow["plane"], flow["planeWide"] = plane
    stl = can.can_stl.read_bytes()
    a, b = samples(can, bare, peak, len(triangles(can.can_stl)), notes)

    name = (name or can.info.get("title") or can.info.get("name") or can.path.resolve().name)[:199]
    source = can_name(can)
    can_file = "can/" + (re.sub(r"[^\w.-]+", "-", source, flags=re.ASCII) or "can.stl")
    mount = can.geometry.get("mount")
    dump = lambda v: json.dumps(v, separators=(",", ":"), allow_nan=False).encode()  # noqa: E731
    files = {can_file: stl, "results/flow-can.json": dump(can_flow), "results/flow-bare.json": dump(bare_flow),
             "results/pressure.json": dump(pressure)}
    if (can.path / ADAPTER).exists():
        # setup.mount stays a direct thread, since can.stl holds the adapter too.
        piece = mount["stack"][-1]
        path = "mount/" + (re.sub(r"[^\w.-]+", "-", piece["name"], flags=re.ASCII).strip("-.") or "adapter") + ".stl"
        files[path] = (can.path / ADAPTER).read_bytes()
        setup |= {"mount_file": path, "mount_z_mm": round(piece["barrel_seat_z_mm"] + can.shift * 1e3, 3)}
    extra: dict = {}
    live = live_data(can)
    if live:
        files["results/live-can.json"] = dump(live)
        extra["live"] = {"can": "results/live-can.json"}
    leaves = gas_exit_ms(can)
    if leaves is not None:
        a["gas_exit_ms"] = leaves
    end = min(r.probes["t_s"][-1] - r.exit_time for r in (can, bare))
    more = {"gas_slowed": gas_slowed(can, bare, end), "volume_used": volume_used(can, can.files("field")), "speed_m_s": bullet_speed(can),
            "air_drawn_in_g": air_drawn_in_g(can)}
    a |= {k: v for k, v in more.items() if v is not None} | gas_temperatures(can)
    if (speed := bullet_speed(bare)) is not None:
        b["speed_m_s"] = speed
    traces = {}
    for key, sample, run in (("can", a, can), ("bare", b, bare)):
        figures, trace_of = after_run(run)
        sample |= figures
        if trace_of:
            traces[key] = trace_of
    if traces:
        files["results/sound.json"] = dump(traces)
        extra["sound"] = "results/sound.json"
    extra["score"] = score({"can": a, "bare": b}, setup, volume_m3(np.asarray(triangles(can.can_stl), float).reshape(-1, 3, 3)))
    named = isinstance(mount, dict) and mount.get("barrel_thread") == setup["thread"]
    solver = {"mode": can.mode, "notes": notes,
              "mounts": [m["name"] for m in mount.get("stack", [])] if isinstance(mount, dict) else [],
              "front_probe": probes["front"],
              **{k: {"run_id": run_id_of(r), **{f: r.info[f] for f in ("name", "case", "gpu", "started", "finished", "wall_s", "cost_usd", "solver_commit") if f in r.info},
                      "solver_version": solver_version(r.info), "precision": r.precision}
                 for k, r in (("can", can), ("bare", bare))}}
    if can.mode == "bullet":
        solver["bullet"] = {"can": bullet_motion(can), "bare": bullet_motion(bare)}
    manifest = {
        "format": FORMAT, "run_id": run_id_of(can), "name": name, "started": can.started.isoformat(timespec="milliseconds").replace("+00:00", "Z"), "sample_data": False,
        "can": {"file": can_file, "name": source, "unit": "mm", "flip": False, "can_thread": setup["thread"],
                "read_thread": setup["thread"] if named else None, "built_in": True},
        "setup": setup,
        "results": {"same_shape": True, "can": a, "bare": b, "pressure": "results/pressure.json",
                    "flow": {"can": "results/flow-can.json", "bare": "results/flow-bare.json"}, **extra},
        "solver": solver,
        "files": {k: {"size": len(v), "sha256": hashlib.sha256(v).hexdigest()} for k, v in files.items()},
    }
    manifest["content_sha256"] = content_hash(manifest)
    return zipped(manifest, files), manifest


def zipped(manifest: dict, files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), MIME, zipfile.ZIP_STORED)
        body = json.dumps(manifest, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
        for path, data in {"manifest.json": body, **files}.items():
            z.writestr(zipfile.ZipInfo(path), data, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def write(can_dir: Path, bare_dir: Path, out: Path | None = None, name: str | None = None) -> tuple[Path, dict]:
    data, manifest = pack(Run(can_dir), Run(bare_dir), name)
    out = Path(out or f"{Path(can_dir).resolve().name}{EXTENSION}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return out, manifest
