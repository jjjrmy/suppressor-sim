"""`ssim pack` on tiny made-up runs: a 10 mm deep can on a 40 mm barrel, with known pressures."""

import argparse
import base64
import gzip
import hashlib
import io
import json
import struct
import zipfile
from pathlib import Path

import numpy as np
import pytest
import trimesh

from ssim.results import ADAPTER, commands, flow, score
from ssim.results.flow import flow_reader, section, solid_grid, triangles
from ssim.results.pack import EXIT_PROBES, bolt_impulse, pack
from ssim.results.run import Run, read_field, read_slice

AMBIENT = 101325.0
MUZZLE, FRONT = 0.012, 0.030
CASE = "run.stop_time = 0.006\nfield.dt = 0.00025\n"
LOADS = {"147": "147-xtp-ultimate-max", "124": "124-xtp-ultimate-max"}


def tube(path: Path, r_in: float, r_out: float, z0: float, z1: float) -> None:
    mesh = trimesh.creation.annulus(r_in, r_out, z1 - z0, sections=24)
    mesh.apply_translation([0, 0, (z0 + z1) / 2])
    path.write_bytes(mesh.export(file_type="stl"))


def write_field(path: Path, t: float, base: float, front: float, dx: float = 0.0015, n: int = 12, past: float = 0.012) -> None:
    z0 = MUZZLE - 0.009
    nz = round((front + past - z0) / dx)
    x = (np.arange(n) - n / 2 + 0.5) * dx
    values = np.zeros((4, nz, n, n))
    values[2] = 400.0
    values[3] = AMBIENT + 5e5 * np.exp(-t / 1e-3)
    solid = np.hypot(x[:, None], x) > 0.006
    values[:, :round((front - z0) / dx), solid] = np.nan
    scale = np.maximum(np.nanmax(np.abs(values), axis=(1, 2, 3)), 1e-30) / 32767
    code = np.where(np.isnan(values), -32768, np.round(values / scale[:, None, None, None])).astype("<i2")
    path.write_bytes(struct.pack("<2d3i4f4f", t, base, n, n, nz, -n * dx / 2, -n * dx / 2, z0, dx, *scale) + code.tobytes())


def write_gas(run: Path, flux) -> None:
    """Beside each 3D field, gas at 800 K that is a quarter propellant and half outside air, and flux(frame) W/m2 into three cells of wall."""
    for path in (run / "out").glob("field_*.bin"):
        head, code = path.read_bytes()[:44], np.frombuffer(path.read_bytes(), "<i2", offset=60).reshape(4, -1)
        scale = np.array([800, 0.25, 0.5, 1.2], "<f4") / 32000
        path.with_name(path.name.replace("field", "gas")).write_bytes(head + scale.tobytes() + np.where(code == -32768, code, 32000).astype("<i2").tobytes())
        frame = int(path.stem[-5:])
        # Nothing is measured before the first step, and the last cell has no wall in frame 5.
        n = 0 if frame == 0 else 2 if frame == 5 else 3
        place = np.array([[2, 0, 7], [3, 1, 7], [0, 4, 25]], "<i2")[:, :n]
        path.with_name(path.name.replace("field", "wall")).write_bytes(
            head[:16] + struct.pack("<3i4fi", 20, 20, 30, -0.010, -0.010, 0.0, 0.001, n) + np.full(n, 1e-6, "<f4").tobytes()
            + np.array(flux(frame)[:n], "<f4").tobytes() + place.tobytes())


def write_slice(path: Path, t: float, base: float, front: float, hot: float) -> None:
    n, dx = 16, 0.0015
    values = np.ones((7, n, n), "<f4")
    values[1], values[2] = AMBIENT, hot
    path.write_bytes(struct.pack("<2d5i3d", t, base, 0, 0, n - 1, 0, n - 1, -n * dx / 2, front - n * dx / 2, dx) + values.tobytes())


def make_run(path: Path, can: bool, peak: float, mode: str = "kit", load: str = "147", breech: float = 1e6, stop: float = 6e-3) -> Path:
    for folder in ("geometry", "out"):
        (path / folder).mkdir(parents=True)
    front = FRONT if can else MUZZLE
    geometry = {"muzzle_z_mm": MUZZLE * 1e3, "front_z_mm": front * 1e3, "barrel_length_mm": 406.4, "barrel_bore_mm": 9, "bore_mm": 10,
                "barrel_od_mm": 12.7, "barrel_shoulder_z_mm": 0.8, "cartridge": {"id": "9mm-luger", "load": LOADS[load]},
                "mount": {"barrel_thread": "1/2x28", "barrel_thread_length_mm": 11.2, "stack": []}}
    (path / "geometry/geometry.json").write_text(json.dumps(geometry))
    tube(path / "geometry/barrel.stl", 4.5, 6.35, -28, 12)
    if can:
        tube(path / "geometry/can.stl", 6, 9, 0, 30)
    (path / "case.inputs").write_text(CASE)
    start = 1e-3 if mode == "bullet" else 0.0
    base = lambda t: MUZZLE + 300 * (t - start) if mode == "bullet" else 0.0  # noqa: E731
    if mode == "bullet":
        (path / "handoff").mkdir()
        (path / "handoff/handoff.json").write_text(json.dumps({
            "source": {"cartridge_id": "9mm-luger", "load_id": LOADS[load], "powder_id": "p"}, "bullet": {"mass_kg": int(load) * 6.479891e-5},
            "handoff": {"x_base_m": -0.3, "v_m_per_s": 300}, "air": {"p_Pa": AMBIENT}}))
    end = stop + start
    t = np.linspace(0, end, 3001)
    names = [*EXIT_PROBES, "lat300_muzzle", "breech"]
    # A triangular blast 0.4 ms wide, highest 0.5 ms after the bullet leaves.
    blast = AMBIENT + peak * np.clip(1 - np.abs(t - start - 0.5e-3) / 0.2e-3, 0, None)
    columns = [t] + [c for n in names for c in ((np.full_like(t, AMBIENT + breech) if n == "breech" else blast), np.full_like(t, 300.0))]
    header = "t_s," + ",".join(f"p_{n},T_{n}" for n in names)
    np.savetxt(path / "out/probes.csv", np.column_stack(columns), delimiter=",", header=header, comments="", fmt="%.12g")
    rows = "".join(f"{v:.9g},{base(v):.9g}\n" for v in t[::50])
    (path / "out/diag.csv").write_text("t_s,bullet_base_m\n" + rows)
    for i, v in enumerate(np.arange(0, end + 1e-9, 2.5e-4)):
        write_field(path / f"out/field_{i:05d}.bin", v, base(v), front)
        if can:
            write_field(path / f"out/wide_{i:05d}.bin", v, base(v), front, 0.003, 20, 0.06)
        write_slice(path / f"out/slice_{i:05d}.bin", v, base(v), front, 900.0 if i == 0 else 600.0 - i)
    (path / "out/log.txt").write_text("step 1\ndone: 1 steps, 1 s\n")
    (path / "run.json").write_text(json.dumps({"name": path.name, "mode": mode, "gpu": "A100", "started": "2026-12-24T12:00:00Z", "wall_s": 100, "cost_usd": 1.5, "status": "done", "material": "ti64_lpbf"}))
    return path


@pytest.fixture(scope="module", params=["kit", "bullet"])
def packed(request, tmp_path_factory):
    root = tmp_path_factory.mktemp(request.param)
    can = make_run(root / "my-can", True, 1e3, request.param, breech=1.2e6)
    bare = make_run(root / "bare", False, 1e4, request.param)
    data, manifest = pack(Run(can), Run(bare))
    return data, manifest, zipfile.ZipFile(io.BytesIO(data)), request.param


def unpacked(text: str, kind=np.int8) -> np.ndarray:
    return np.frombuffer(gzip.decompress(base64.b64decode(text)), kind)


def test_zip_layout_and_hashes(packed):
    data, manifest, z, _ = packed
    assert data[30:38] == b"mimetype" and data[38:56] == b"application/x-ssim"
    names = z.namelist()
    assert names[:2] == ["mimetype", "manifest.json"] and set(names[2:]) == set(manifest["files"])
    assert z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
    assert json.loads(z.read("manifest.json")) == manifest
    for name, entry in manifest["files"].items():
        body = z.read(name)
        assert entry == {"size": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def test_manifest_passes_the_app_rules(packed):
    _, m, _, mode = packed
    assert m["format"] == "ssim/1" and m["sample_data"] is False and m["name"] == "my-can"
    assert m["started"] == "2026-12-24T12:00:00.000Z"
    s = m["setup"]
    assert (s["cal"], s["load"], s["barrel"], s["thread"], s["threadLen"], s["gpu"]) == ("9mm", "147 gr subsonic", 16, "1/2x28", 11.2, "A100")
    assert s["material"] == "ti64_lpbf"
    assert s["mount"]["kind"] == "direct_thread" and s["mount"]["registers_on"] == "shoulder" and s["mount"]["estimated"] == []
    assert m["can"]["unit"] == "mm" and m["can"]["can_thread"] == m["can"]["read_thread"] == "1/2x28"
    for sample in (m["results"]["can"], m["results"]["bare"]):
        assert all(-1e4 <= sample[k] <= 1e4 for k in ("len", "muzzle", "front"))
        assert all(isinstance(sample[k], str) and len(sample[k]) < 200 for k in ("push", "exit"))
        assert len(sample["pins"]) < 10 and all(isinstance(p[2], str) and isinstance(p[3], str) for p in sample["pins"])
    assert ("bullet" in m["solver"]) == (mode == "bullet") and m["solver"]["can"]["solver_version"] == m["solver"]["bare"]["solver_version"] == 1


def test_flow_passes_the_app_rules(packed):
    _, m, z, mode = packed
    for run in ("can", "bare"):
        flow = json.loads(z.read(m["results"]["flow"][run]))
        v, s, paths = flow["vol"], flow["sec"], flow["paths"]
        # With a bullet, the flow starts while it is still in the barrel.
        first = -1 if mode == "bullet" else 0
        assert np.allclose(v["times"], np.arange(first, 5.01, 0.25)) and len(v["u"]) == len(v["times"])
        for text in v["u"]:
            u = unpacked(text).reshape(3, v["nz"], v["n"], v["n"])
            speed = (u[2][u[2] != -128] / 127) ** 2 * v["max"]
            assert np.allclose(speed, 400, rtol=0.02)
        p = unpacked(s["p"]).reshape(len(s["times"]), s["nx"], s["nz"])
        assert s["times"][0] == first and s["times"][-1] == 3
        middle = 2501 ** (p[s["times"].index(0), s["nx"] // 2, 2] / 127) - 1
        assert middle == pytest.approx(500 * (np.exp(-1) if mode == "bullet" else 1), rel=0.05)
        rows = unpacked(paths["d"], "<i2").reshape(-1, 5)
        assert len(rows) == sum(paths["n"]) > 0 and min(paths["n"]) >= 6
        assert rows[:, 2].min() >= first * 1e4 and rows[:, 2].max() <= 30000
        assert np.allclose(rows[:, 3] / 20, 400, atol=1)
        # The gas fills the round bore, so paths spread as far in y as in x, and none is in the metal.
        assert np.ptp(rows[:, 4]) == pytest.approx(np.ptp(rows[:, 0]), rel=0.1) and np.ptp(rows[:, 4]) > 600
        along, off = rows[:, 1] / 100, np.hypot(rows[:, 0], rows[:, 4]) / 100
        assert off[along < 11.5].max() < 4.5 + 0.6
        assert ("wide" in flow) == (run == "can")
        if run == "can":
            w = flow["wide"]
            assert w["times"] == v["times"] and w["R"] > 3 * v["R"] and w["h"] == 3 and w["z0"] + w["nz"] * w["h"] > v["z0"] + v["nz"] * v["h"] + 40
            assert unpacked(w["u"][0]).size == 3 * w["nz"] * w["n"] ** 2
        assert len(flow["barrel"]) and ("can" in flow) == (run == "can")
        assert bool(flow["loops"]["can"]) == (run == "can")


def test_fills_in_the_barrel_behind_the_bullet(tmp_path):
    run = make_run(tmp_path / "run", True, 1e3, "bullet")
    handoff = json.loads((run / "handoff/handoff.json").read_text())
    handoff["bullet"]["length_m"] = 0.015
    (run / "handoff/handoff.json").write_text(json.dumps(handoff))
    rear, dx, nx, nz = MUZZLE - 0.00825, 0.0015, 16, 80
    z, breech = -0.09 + dx * (np.arange(nz) + 0.5), MUZZLE - 0.4064
    for path in (run / "out").glob("slice_*.bin"):
        t = struct.unpack("<d", path.read_bytes()[:8])[0]
        values = np.ones((7, nz, nx), "<f4")
        # Even up to when the bullet leaves, then steeper.
        change = 400 / (rear - breech) if t < 1.1e-3 else 2000
        values[4] = values[5] = (400 + change * (z - rear))[:, None]
        path.write_bytes(struct.pack("<2d5i3d", t, 0, 0, 0, nx - 1, 0, nz - 1, -nx * dx / 2, -0.09, dx) + values.tobytes())
    run = Run(run)
    fields = run.files("field")
    read = flow_reader(run, fields)

    def bore(i):
        corner, h, values = read(*fields[i])
        return corner[2] + h * (np.arange(values.shape[1]) + 0.5), values[2, :, 6, 6], values[2, :, 6, 0]

    # As the bullet leaves, the gas still speeds up evenly from the breech.
    at, along, metal = bore(4)
    assert at[0] == pytest.approx(-0.048, abs=0.0015) and np.isnan(metal[at < rear - dx]).all()
    gone = at < rear - dx / 2
    assert np.allclose(along[gone], 400 * (at[gone] - breech) / (rear - breech), rtol=0.01)
    # Later the change along the bore comes from the slices.
    at, along, _ = bore(8)
    assert np.allclose(along[gone], 400 + 2000 * (at[gone] - rear), rtol=0.01)
    # With the bullet 25 mm behind the muzzle, the gas behind it moves with it.
    run.diag["bullet_base_m"] = run.diag["bullet_base_m"] + 0.05
    read = flow_reader(run, fields)
    at, along, _ = bore(3)
    base = np.interp(fields[3][0], run.diag["t_s"] - run.exit_time, run.diag["bullet_base_m"])
    behind = at < base
    assert behind.any() and np.allclose(along[behind], 300 * (at[behind] - breech) / (base - breech), rtol=0.02)
    assert np.isnan(along[(at > base) & (at < base + 0.015)]).all()


def test_gas_in_3d_and_heat_into_the_walls(tmp_path):
    can, bare = make_run(tmp_path / "can", True, 1e3, "bullet"), make_run(tmp_path / "bare", False, 1e4, "bullet")
    (can / "case.inputs").write_text(CASE + "record.rear = 0\n")
    handoff = json.loads((can / "handoff/handoff.json").read_text())
    handoff["bullet"]["length_m"] = 0.015
    dx, nx, nz = 0.0015, 16, 80
    for run in (can, bare):
        (run / "handoff/handoff.json").write_text(json.dumps(handoff))
        for path in (run / "out").glob("slice_*.bin"):
            values = np.ones((9, nz, nx), "<f4")
            values[1], values[2], values[8] = AMBIENT, 1200, 0
            # Where the bullet is, a slice holds nothing of use.
            values[0, 40:44], values[2, 40:44] = 0, 9e9
            path.write_bytes(path.read_bytes()[:16] + struct.pack("<5i3d", 0, 0, nx - 1, 0, nz - 1, -nx * dx / 2, -0.09, dx) + values.tobytes())

    def flows():
        data, m = pack(Run(can), Run(bare))
        z = zipfile.ZipFile(io.BytesIO(data))
        return [json.loads(z.read(m["results"]["flow"][k])) for k in ("can", "bare")]

    before = flows()
    assert all("gas" not in f["vol"] and "wall_heat" not in f for f in before)
    write_gas(can, lambda frame: [1e6 * frame, -5e3, 2e7])
    write_gas(bare, lambda frame: [1e6, 1e6, 1e6])
    after = flows()
    heat = after[0]["wall_heat"]
    for old, new, names in zip(before, after, ({"temperature", "gas", "outside_air"}, {"temperature", "gas"})):
        v = new["vol"]
        shape = v["nz"], v["n"], v["n"]
        assert set(v["gas"]) == names and all(len(f["d"]) == len(v["times"]) and (f["lo"], f["scale"]) == (0, "linear") for f in v["gas"].values())
        z = v["z0"] + v["h"] * np.arange(v["nz"])
        rear, axis = 1000 * (MUZZLE - 0.009), v["h"] * (np.arange(v["n"]) - (v["n"] - 1) / 2)
        r = np.hypot(axis[:, None], axis)
        for n in range(len(v["times"])):
            solid = unpacked(v["u"][n]).reshape(3, *shape)[2] == -128
            code = {k: unpacked(f["d"][n], np.uint8).reshape(shape) for k, f in v["gas"].items()}
            assert all(((c == 0) == solid).all() for c in code.values())
            kelvin = (code["temperature"] - 1.0) / 254 * v["gas"]["temperature"]["hi"]
            assert v["z0"] < -46 and np.allclose(kelvin[(z > rear)[:, None, None] & ~solid], 800, atol=4)
            # Behind the saved box it is what the slices hold.
            assert np.allclose(kelvin[(z < rear)[:, None, None] & ~solid], 1200, atol=4) and set(code["gas"][(z < rear)[:, None, None] & ~solid]) == {255}
            if "outside_air" in code:
                held = (z > 14)[:, None, None] & (z < 26)[:, None, None] & (r < 5)
                assert set(code["outside_air"][held]) == {128} and set(code["outside_air"][z > 34].ravel()) == {1}
        # Nothing else in the file changes.
        del v["gas"]
        assert {k: w for k, w in new.items() if k != "wall_heat"} == old
    assert "wall_heat" not in after[1] and heat["times"] == after[0]["vol"]["times"]
    assert (heat["n"], heat["h"], heat["x0"], heat["y0"], heat["z0"], heat["scale"]) == (3, 1, -9.5, -9.5, 0.5, "log")
    # In order of z, then y, then x.
    assert unpacked(heat["cells"], "<i2").reshape(3, 3).tolist() == [[2, 0, 7], [3, 1, 7], [0, 4, 25]]
    code = np.stack([unpacked(d, np.uint8) for d in heat["d"]])
    assert not code[0].any() and code[5, 2] == 0 and (code[1:, 1] == 1).all()
    assert np.allclose((heat["hi"] + 1) ** ((code[1:, 0] - 1.0) / 254) - 1, 1e3 * np.arange(1, len(code)), rtol=0.03)

    # With a frame missing there is none of it.
    (can / "out/gas_00003.bin").unlink()
    (can / "out/wall_00003.bin").unlink()
    assert flows()[0] == before[0]


def test_mid_plane_fields(packed):
    _, m, z, mode = packed
    for run in ("can", "bare"):
        plane = json.loads(z.read(m["results"]["flow"][run]))["plane"]
        shape = len(plane["times"]), plane["nx"], plane["nz"]
        assert plane["times"][0] == (-1 if mode == "bullet" else 0) and np.allclose(np.diff(plane["times"]), 0.25) and plane["times"][-1] == pytest.approx(5) and plane["h"] == 1.5
        if mode == "bullet":
            assert plane["z0"] == pytest.approx(-48, abs=1.5)
        far = json.loads(z.read(m["results"]["flow"][run]))["planeWide"]
        assert far["times"] == plane["times"] and far["h"] == 2 and far["x0"] == -119 and far["nx"] == 120
        # Both start at the same place along the bore.
        assert far["z0"] - far["h"] / 2 == pytest.approx(plane["z0"] - plane["h"] / 2, abs=0.01)
        assert all(far["fields"][k]["hi"] == f["hi"] and unpacked(far["fields"][k]["d"], np.uint8).size == len(far["times"]) * 120 * far["nz"] for k, f in plane["fields"].items())

        def values(name):
            f = plane["fields"][name]
            c = unpacked(f["d"], np.uint8).reshape(shape)
            x = np.where(c == 0, np.nan, (c - 1.0) / 254)
            return (f["hi"] + 1) ** x - 1 if f["scale"] == "log" else f["lo"] + (f["hi"] - f["lo"]) * x

        # The made-up slices hold 1 for everything but pressure, which is ambient, and temperature.
        assert np.nanmax(values("temperature")) == pytest.approx(900, rel=0.01)
        assert np.nanmean(values("mach")) == pytest.approx((2 / (1.4 * AMBIENT)) ** 0.5, rel=0.01)
        assert np.nanmean(values("speed")) == pytest.approx(2**0.5, rel=0.01) and np.nanmean(values("density")) == pytest.approx(1, rel=0.01)
        assert np.nanmax(values("schlieren")) == 0 and np.nanmax(values("pressure")) == pytest.approx(0, abs=1e-3) and np.nanmin(values("gas")) == 1


def test_readouts_sound_and_heat(tmp_path):
    can, bare = make_run(tmp_path / "can", True, 1e3, "bullet"), make_run(tmp_path / "bare", False, 1e4, "bullet")
    _, m = pack(Run(can), Run(bare))
    assert not {"live", "sound"} & set(m["results"]) and "heat" not in m["results"]["can"]

    g = json.loads((can / "geometry/geometry.json").read_text()) | {"rear_z_mm": -2.0}
    (can / "geometry/geometry.json").write_text(json.dumps(g))
    t = np.linspace(0, 7e-3, 4000)

    def table(name, header, *columns):
        np.savetxt(can / f"out/{name}.csv", np.column_stack([t, *columns]), delimiter=",", header=f"t_s,{header}", comments="", fmt="%.9g")

    on = np.ones_like(t)
    table("live", "can_p_max_Pa,can_gas_kg", AMBIENT + 3e6 * on, 1.5e-4 * on)
    table("chambers", "p_BC,p_B1", AMBIENT + 2e5 * (t > 2e-3), AMBIENT * on)
    table("exit", "mdot_kg_s,momentum_N,gas_mdot_kg_s", on, on, np.clip(t - 1.5e-3, 0, None))
    (can / "out/chambers.json").write_text(json.dumps({"chambers": [{"name": "BC", "z0_m": 0.012, "z1_m": 0.02}, {"name": "B1", "z0_m": 0.02, "z1_m": 0.03}]}))
    sound = {"spl_1m_dB": 150.1, "spl_1m_dBA": 140.2, "spl_ear_dB": None, "spl_ear_dBA": None, "reaches_1m_ms": 2.9, "crack_1m_dBA": None,
             "spectrum": {"hz": [500, 630], "dB": [100, 101]}, "traces": {"m1": {"t0_ms": 0, "dt_ms": 0.01, "Pa": [0, 1]}}}
    for run in (can, bare):
        (run / "post").mkdir()
        (run / "post/sound.json").write_text(json.dumps(sound))
        (run / "post/heat.json").write_text(json.dumps({"total_J": 900, "parts": [{"name": "BC", "J": 900}]}))
    data, m = pack(Run(can), Run(bare))
    z, r = zipfile.ZipFile(io.BytesIO(data)), m["results"]
    live = json.loads(z.read(r["live"]["can"]))
    assert len(live["t_ms"]) == 1500 and live["t_ms"][0] == -1 and set(live) == {"t_ms", "chambers", "peak_kPa", "gas_g"}
    assert live["peak_kPa"][5] == pytest.approx(3000) and live["gas_g"][5] == pytest.approx(0.15)
    first, second = live["chambers"]
    assert (first["name"], first["z0"], first["z1"], second["z1"]) == ("BC", 14, 22, 32)
    at = int(np.searchsorted(live["t_ms"], 1.01))
    assert first["kPa"][at - 10] == pytest.approx(0, abs=1e-6) and first["kPa"][at] == pytest.approx(200)
    assert r["can"]["gas_exit_ms"] == pytest.approx(0.555, abs=0.003) and "gas_exit_ms" not in r["bare"]
    assert r["can"]["spl_1m_dBA"] == 140.2 and r["bare"]["spl_ear_dBA"] is None and r["can"]["heat"]["total_J"] == 900 and "heat" not in r["bare"]
    assert set(r["can"]["sound"]) == {"reaches_1m_ms", "crack_1m_dBA", "spectrum"}
    assert json.loads(z.read(r["sound"]))["bare"]["m1"]["Pa"] == [0, 1] and {r["sound"], r["live"]["can"]} <= set(m["files"])


def test_gas_and_bullet_figures(tmp_path, monkeypatch):
    can, bare = make_run(tmp_path / "can", True, 1e3, "bullet"), make_run(tmp_path / "bare", False, 1e4, "bullet")
    t = np.linspace(0, 7e-3, 1401)
    for run, push, speed in ((can, 30.0, 301.5), (bare, 40.0, 303.0)):
        rows = np.column_stack([t, np.ones_like(t), push * (t > 1e-3), np.ones_like(t)])
        np.savetxt(run / "out/exit.csv", rows, delimiter=",", header="t_s,mdot_kg_s,momentum_N,gas_mdot_kg_s", comments="")
        log = (run / "out/diag.csv").read_text().splitlines()
        (run / "out/diag.csv").write_text("\n".join([log[0] + ",bullet_speed_m_per_s"] + [f"{row},{300 if n < 9 else speed}" for n, row in enumerate(log[1:])]) + "\n")
    np.savetxt(can / "out/chambers.csv", np.column_stack([t, AMBIENT + 1.5e5 * (t > 1e-3)]), delimiter=",", header="t_s,p_BC", comments="")

    def halved(path):
        corner, h, values = read_field(path)
        z = corner[2] + h * (np.arange(values.shape[1]) + 0.5)
        # Up to the middle of the inside, from 12 to 30 mm, the gas gets past half the blast chamber's 150 kPa.
        values[3] = np.where(np.isnan(values[3]), np.nan, AMBIENT + np.where(z < 0.021, 8e4, 7e4)[:, None, None])
        return corner, h, values

    monkeypatch.setattr(flow, "read_field", halved)
    held = pack(Run(can), Run(bare))[1]["results"]
    assert held["can"]["gas_slowed"] == pytest.approx(0.25, abs=1e-3) and held["can"]["volume_used"] == pytest.approx(0.5, abs=0.03)
    # Both runs kept the bullet at the barrel model's speed, so there is no speed to show.
    assert not any("speed_m_s" in held[k] for k in ("can", "bare")) and "muzzle_K" not in held["can"]

    (can / "case.inputs").write_text(CASE + "bullet.free = 1\n")
    with pytest.raises(ValueError, match="bullet.free"):
        pack(Run(can), Run(bare))
    (bare / "case.inputs").write_text(CASE + "bullet.free = 1\n")
    free = pack(Run(can), Run(bare))[1]["results"]
    assert (free["can"]["speed_m_s"], free["bare"]["speed_m_s"]) == (301.5, 303.0)


@pytest.mark.parametrize("count, swirl", [(7, None), (8, 7), (9, 7), (9, np.nan)])
def test_reads_slices_with_and_without_swirl(tmp_path, count, swirl):
    values = np.arange(count, dtype="<f4")
    values[7:8] = swirl or 0
    box = struct.pack("<5i3d", 5, 2, 9, 0, 11, -0.008, 0.0, 0.001) + np.repeat(values, 96).tobytes()
    path = tmp_path / "slice.bin"
    path.write_bytes(struct.pack("<2d", 1e-3, 0) + box * 7)
    t, boxes = read_slice(path)
    assert t == 1e-3 and len(boxes) == 7 and boxes[6]["Y"].shape == (12, 8) and boxes[6]["Y"][0, 0] == 6
    assert ("v" in boxes[0]) == (swirl == 7) and ("A" in boxes[0]) == (count == 9) and boxes[6].get("A", np.array([8]))[0].max() == 8


def test_outside_air_figures(tmp_path):
    can, bare = make_run(tmp_path / "can", True, 1e3), make_run(tmp_path / "bare", False, 1e4)
    n, dx = 48, 0.0015
    for run in (can, bare):
        for path in (run / "out").glob("slice_*.bin"):
            values = np.ones((9, n, n), "<f4")
            values[1], values[7], values[8] = AMBIENT, np.nan, 0.5
            path.write_bytes(path.read_bytes()[:16] + struct.pack("<5i3d", 0, 0, n - 1, 0, n - 1, -n * dx / 2, FRONT - n * dx / 2, dx) + values.tobytes())
    t = np.linspace(1e-6, 6e-3, 2000)

    # 2 mg/ms come in at the back and half of it leaves at the front.
    def table(columns, *values):
        np.savetxt(can / "out/live.csv", np.column_stack([t, *values]), delimiter=",", header=f"t_s,{columns}", comments="", fmt="%.9g")

    table("can_outside_air_kg,front_outside_air_kg_s", 1e-3 * t, np.full_like(t, 1e-3))
    with zipfile.ZipFile(io.BytesIO(pack(Run(can), Run(bare))[0])) as z:
        assert "outside_air" not in json.loads(z.read("results/flow-can.json"))["plane"]["fields"]
    (can / "case.inputs").write_text(CASE + "record.rear = 0\n")
    data, m = pack(Run(can), Run(bare))
    z = zipfile.ZipFile(io.BytesIO(data))
    flows = {k: json.loads(z.read(m["results"]["flow"][k])) for k in ("can", "bare")}
    assert "outside_air" not in flows["bare"]["plane"]["fields"] and "air_paths" not in flows["bare"]
    for part in ("plane", "planeWide"):
        plane = flows["can"][part]
        field = plane["fields"]["outside_air"]
        code = unpacked(field["d"], np.uint8).reshape(-1, plane["nx"], plane["nz"])[0]
        x, along = plane["x0"] + plane["h"] * np.arange(plane["nx"]), plane["z0"] + plane["h"] * np.arange(plane["nz"])
        inside = (np.abs(x) < 5.5)[:, None] & (along > 14) & (along < 26)
        around = (np.abs(x) > 9.5)[:, None] | (along < -1) | (along > 31)
        # 128 is a half, 1 is none and 0 is beyond the saved slices.
        assert (field["lo"], field["hi"], field["scale"]) == (0, 1, "linear") and inside.any() and set(code[inside]) == {128} and set(code[around]) <= {0, 1}
    live = json.loads(z.read(m["results"]["live"]["can"]))
    assert live["outside_air_g"][-1] == pytest.approx(6e-3, rel=1e-3) and np.allclose(live["air_drawn_in_g"], 2 * np.array(live["t_ms"]) * 1e-3, rtol=1e-3, atol=1e-6)
    assert m["results"]["can"]["air_drawn_in_g"] == pytest.approx(0.012) and "air_drawn_in_g" not in m["results"]["bare"]


def vented(path: Path, flow_at, end: float) -> Run:
    """A 60 mm can, 24 mm across, open all round from 26 to 32 mm and at a 10 mm hole in its front. flow_at(t, r, z) gives m/s outward and along."""
    run = make_run(path, True, 1e3, stop=end)
    g = json.loads((run / "geometry/geometry.json").read_text()) | {"front_z_mm": 60}
    (run / "geometry/geometry.json").write_text(json.dumps(g))
    parts = [(6, 12, 0, 3), (10, 12, 3, 26), (10, 12, 32, 57), (5, 12, 57, 60)]
    meshes = []
    for r_in, r_out, z0, z1 in parts:
        tube(run / "part.stl", r_in, r_out, z0, z1)
        meshes.append(trimesh.load(run / "part.stl"))
    (run / "geometry/can.stl").write_bytes(trimesh.util.concatenate(meshes).export(file_type="stl"))
    for old in (run / "out").glob("*_*.bin"):
        old.unlink()
    n, nz, dx, z0 = 40, 130, 0.001, -0.03
    x, z = dx * (np.arange(n) - n / 2 + 0.5), z0 + dx * (np.arange(nz) + 0.5)
    r = np.hypot(x[:, None], x)[None].repeat(nz, 0) * 1e3
    along = np.broadcast_to(z[:, None, None] * 1e3, r.shape)
    metal = np.any([(r > a) & (r < b) & (along > c) & (along < d) for a, b, c, d in (*parts, (4.5, 6.35, -28, 12))], axis=0)
    for i, t in enumerate(np.arange(0, end + 1e-9, 1e-4)):
        out, forward = flow_at(t * 1e3, r, along)
        values = np.stack([out * x / r * 1e3, out * x[:, None] / r * 1e3, forward, np.full(r.shape, AMBIENT)])
        values[:, metal] = np.nan
        scale = np.maximum(np.nanmax(np.abs(values), axis=(1, 2, 3)), 1e-30) / 32767
        code = np.where(np.isnan(values), -32768, np.round(values / scale[:, None, None, None])).astype("<i2")
        (run / f"out/field_{i:05d}.bin").write_bytes(struct.pack("<2d3i4f4f", t, 0, n, n, nz, -n * dx / 2, -n * dx / 2, z0, dx, *scale) + code.tobytes())
    return Run(run)


def through_the_side(inward, forward):
    return lambda t, r, z: (np.where((z > 26) & (z < 32) & (r > 4), -inward, 0.0), np.where((z > 26) & (r < 5), forward, 0.0))


def through_the_front(turns_ms):
    """Out of the front, and back in from turns_ms on."""
    return lambda t, r, z: (np.zeros_like(r), np.where((z > 14) & (r < 5), 60.0 if t < turns_ms else -60.0, 0.0))


@pytest.mark.parametrize("flow_at, end, came_in, front", [
    (through_the_side(40.0, 40.0), 2e-3, True, 0),
    (through_the_side(-40.0, 0.0), 1e-3, False, None),
    (through_the_front(0), 0.6e-3, True, 1),
    # What left comes back after 1 ms, and what the hole draws in up to then is the can's own.
    (through_the_front(0.5), 0.95e-3, False, None),
    (through_the_front(0.5), 1.4e-3, True, 1),
])
def test_paths_of_outside_air(tmp_path, flow_at, end, came_in, front):
    run = vented(tmp_path / "can", flow_at, end)
    air = flow.air_paths(run, run.files("field"), seeds=1500)
    rows = unpacked(air["d"], "<i2").reshape(-1, 5)
    assert len(rows) == sum(air["n"]) and len(air["front"]) == len(air["n"])
    assert bool(air["n"]) == came_in and set(air["front"]) <= {front} and (came_in or air["left_out"] == 0)
    if came_in:
        first = np.r_[0, np.cumsum(air["n"])[:-1]]
        r, z = np.hypot(rows[:, 0], rows[:, 4]) / 100, rows[:, 1] / 100
        # Each starts outside, at most 12 mm before it comes in, and none runs through metal.
        assert ((r[first] > 9.5) & (r[first] < 25) if front == 0 else (z[first] > 56) & (z[first] < 73)).all()
        assert not ((r > 10.6) & (r < 11.4) & (z > 4) & (z < 25)).any() and rows[:, 2].max() * air["t_unit_ms"] <= end * 1e3 + 0.01


def test_leaves_out_air_from_beyond_the_saved_flow(tmp_path):
    run = vented(tmp_path / "can", through_the_front(0), 2.5e-3)
    air = flow.air_paths(run, run.files("field"), seeds=1500)
    # In 2.5 ms the air at the hole has come 150 mm, and the box ends 40 mm ahead of it.
    assert air["left_out"] > len(air["n"]) > 0


def test_traces_and_figures(packed):
    _, m, z, _ = packed
    pressure = json.loads(z.read(m["results"]["pressure"]))
    for run, peak in (("can", 1.0), ("bare", 10.0)):
        for probe in ("front", "angle", "side"):
            t = pressure[run][probe]
            assert t["peak"] == pytest.approx(peak, rel=0.02) and len(t["kPa"]) == 420
            at = 5 * ((int(np.argmax(t["kPa"])) + 0.5) / 420) ** 2
            assert at == pytest.approx(0.5, abs=0.02) and max(t["kPa"]) == pytest.approx(t["peak"], rel=1e-3)
    can, bare = m["results"]["can"], m["results"]["bare"]
    assert can["front_dB"] == can["side_dB"] == "20.0 dB"
    assert (can["push"], bare["push"]) == ("1.20×", "1.00×")
    assert can["exit"] == bare["exit"] == "599 K"
    assert "front_dB" not in bare and "peak" not in bare
    assert (can["gpu"], can["wall_s"], can["cost_usd"], bare["cost_usd"]) == ("A100", 100, 1.5, 1.5)


def test_score():
    can = {"spl_ear_dBA": 129.0, "push": "1.25×", "len": 175, "exit": "747 K", "heat": {"strings": {"ti64": {"mass_kg": 4430 * 1e-4}}}}
    bare, setup = {"spl_ear_dBA": 144.0, "exit": "1000 K"}, {"cal": "9mm"}
    density = score.materials()["pa6cf"].density
    found = score.score({"can": can, "bare": bare}, setup)
    weight = score.materials()["ti64"].density
    assert found["measures"]["quiet"] == {"score": 50, "dB": 15.0} and found["measures"]["bolt_push"] == {"score": 75, "ratio": 1.25}
    assert found["measures"]["size"]["mass_g"] == round(443 / weight * density) and found["measures"]["size"]["material"] == "pa6cf"
    assert found["measures"]["exit_gas"] == {"score": 60, "K": 747.0, "bare_K": 1000.0}
    assert found["overall"] == round(sum(score.SHARES[k] * one["score"] for k, one in found["measures"].items()))
    assert score.score({"can": can, "bare": bare}, {"cal": ".22 LR", "material": "ti64"})["measures"]["size"]["mass_g"] == 443
    del can["spl_ear_dBA"]
    found = score.score({"can": can, "bare": bare}, setup)
    assert found["overall"] is None and found["measures"]["quiet"] is None and found["measures"]["size"]


def test_bolt_impulse(tmp_path):
    assert bolt_impulse(Run(make_run(tmp_path / "a", False, 1e3)), 5e-3) == pytest.approx(5000)


def test_section_of_a_tube(tmp_path):
    tube(tmp_path / "t.stl", 5, 8, 0, 20)
    loops = section(np.asarray(trimesh.load(tmp_path / "t.stl").triangles))
    assert len(loops) == 2
    x, z = np.abs(np.array(loops[0]).reshape(-1, 2)).T
    assert x.min() == pytest.approx(5, abs=0.1) and x.max() == pytest.approx(8, abs=0.1) and np.ptp(z) == pytest.approx(20)


def test_solid_grid_of_a_tube(tmp_path):
    tube(tmp_path / "t.stl", 5, 8, 2, 20)
    grid = solid_grid(triangles(tmp_path / "t.stl"), np.array([-10.0, -10, 0]), np.array([10.0, 10, 25]), 0.5)
    at = lambda x, y, z: grid[round((x + 10) * 2), round((y + 10) * 2), round(z * 2)]  # noqa: E731
    assert at(6.5, 0, 10) and at(0, -6.5, 19.5) and at(6.5, 0, 2.5)
    assert not at(0, 0, 10) and not at(9, 0, 10) and not at(6.5, 0, 1) and not at(6.5, 0, 21)


@pytest.fixture
def pair(tmp_path):
    return make_run(tmp_path / "can", True, 1e3), make_run(tmp_path / "bare", False, 1e4)


def refuses(can, bare, text):
    with pytest.raises(ValueError, match=text):
        pack(Run(can), Run(bare))


@pytest.mark.parametrize("log", ["step 1\n", "STOPPED EARLY at 0.001 s\ndone: 1 steps, 1 s\n", "STOPPED EARLY at 0.001 s\ndone: 1 steps, 1 s\nstep 2\n"])
def test_refuses_an_unfinished_run(pair, log):
    (pair[1] / "out/log.txt").write_text(log)
    refuses(*pair, "did not finish")


def test_without_a_log_the_last_time_decides(pair):
    (pair[0] / "out/log.txt").unlink()
    Run(pair[0]).check_finished()
    (pair[0] / "case.inputs").write_text("run.stop_time = 0.0075\n")
    refuses(*pair, "did not finish")


def test_refuses_mismatched_runs(pair, tmp_path):
    refuses(pair[1], pair[0], "no geometry/can.stl")
    refuses(pair[0], make_run(tmp_path / "bullet", False, 1e4, "bullet"), "kit run")
    can = make_run(tmp_path / "can-124", True, 1e3, "bullet", load="124")
    refuses(can, tmp_path / "bullet", "load id")
    refuses(make_run(tmp_path / "short", True, 1e3, stop=3e-3), pair[1], "5 ms after the gas")


def test_precision_is_kept_and_never_mixed(pair):
    assert Run(pair[0]).precision == "double"
    for run in pair:
        (run / "out/log.txt").write_text("precision: single\nstep 1\ndone: 1 steps, 1 s\n")
    _, m = pack(Run(pair[0]), Run(pair[1]))
    assert m["solver"]["can"]["precision"] == m["solver"]["bare"]["precision"] == "single"
    info = json.loads((pair[1] / "run.json").read_text())
    (pair[1] / "run.json").write_text(json.dumps(info | {"precision": "double"}))
    refuses(*pair, "differ in precision: single with the can, double bare")


def test_works_without_run_json(pair):
    (pair[0] / "run.json").unlink()
    (pair[1] / "run.json").write_text("{}")
    _, m = pack(Run(pair[0]), Run(pair[1]), "Mine")
    assert m["name"] == "Mine" and m["setup"]["gpu"] == "H100" and any("GPU" in n for n in m["solver"]["notes"])


def test_command(pair, tmp_path, capsys):
    parser = argparse.ArgumentParser()
    commands.register(parser.add_subparsers())
    args = parser.parse_args(["pack", str(pair[0]), str(pair[1]), "-o", str(tmp_path / "x.gcsim")])
    assert args.run(args) == 0 and (tmp_path / "x.gcsim").stat().st_size > 1000
    assert "20.0 dB" in capsys.readouterr().out


@pytest.mark.parametrize("mode, quieter", [("kit", "10.0 dB"), ("bullet", "20.0 dB")])
def test_exit_figure_leaves_out_the_bullets_path(tmp_path, mode, quieter):
    can = make_run(tmp_path / "can", True, 1e3, mode)
    bare = make_run(tmp_path / "bare", False, 1e4, mode)
    path = can / "out/probes.csv"
    lines = path.read_text().splitlines()
    names, rows = lines[0].split(","), np.array([[float(v) for v in line.split(",")] for line in lines[1:]])
    for probe, factor in (("r150_a0", 10**1.5), ("r300_a0", 10**1.5)):
        i = names.index(f"p_{probe}")
        rows[:, i] = AMBIENT + (rows[:, i] - AMBIENT) * factor
    np.savetxt(path, rows, delimiter=",", header=lines[0], comments="", fmt="%.12g")
    _, manifest = pack(Run(can), Run(bare))
    assert manifest["results"]["can"]["front_dB"] == quieter


def add_front_probe(run: Path, peak: float) -> None:
    path = run / "out/probes.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0] + ",p_r150_front,T_r150_front", *(f"{line},{AMBIENT + (peak if i == 1000 else 1)},300" for i, line in enumerate(lines[1:]))]))


def test_front_figure_uses_the_probe_beside_the_bullets_path(tmp_path):
    can, bare = make_run(tmp_path / "can", True, 1e3, "bullet"), make_run(tmp_path / "bare", False, 1e4, "bullet")
    add_front_probe(can, 2500)

    def front():
        data, m = pack(Run(can), Run(bare))
        return json.loads(zipfile.ZipFile(io.BytesIO(data)).read("results/pressure.json"))["can"]["front"]["peak"], m["solver"], m["results"]["can"]

    peak, solver, figures = front()
    assert peak == pytest.approx(1, rel=0.01) and solver["front_probe"] == "r150_a0" and any("front figure is on the bullet's path" in n for n in solver["notes"])
    assert figures["in_front_dB"] is None and "flew through" in figures["in_front_note"] and len(figures["in_front_note"]) < 200
    add_front_probe(bare, 9000)
    peak, solver, figures = front()
    assert peak == pytest.approx(2.501, rel=0.01) and solver["front_probe"] == "r150_front" and not any("front figure" in n for n in solver["notes"])
    assert figures["in_front_dB"] == "11.1 dB" and figures["in_front_note"] is None
    # The peak at 2.33 ms now falls as the bullet goes by.
    base = MUZZLE + 300 * (7e-3 / 3 - 1e-3)
    handoff = json.loads((can / "handoff/handoff.json").read_text())
    handoff["bullet"]["length_m"] = 0.015
    (can / "handoff/handoff.json").write_text(json.dumps(handoff))
    (can / "case.inputs").write_text(CASE + f"\nprobe.r150_front = 0.03 0 {base + 0.01}\n")
    _, _, figures = front()
    assert figures["in_front_dB"] is None and "bullet passing" in figures["in_front_note"]


def test_drops_a_spare_cell_beside_the_box(tmp_path):
    grid = lambda n: struct.pack("<2d3i4f4f", 0, 0, n, n, 2, -0.004, -0.004, 0, 0.002, 1, 1, 1, 1) + np.zeros((4, 2, n, n), "<i2").tobytes()  # noqa: E731
    for n in (4, 5):
        (tmp_path / "field.bin").write_bytes(grid(n))
        assert read_field(tmp_path / "field.bin")[2].shape == (4, 2, 4, 4)


@pytest.mark.parametrize("mode, words", [("kit", "the gas starts to leave the barrel"), ("bullet", "the bullet leaves the barrel")])
def test_peak_callout_fits_the_mode(tmp_path, mode, words):
    _, m = pack(Run(make_run(tmp_path / "can", True, 1e3, mode)), Run(make_run(tmp_path / "bare", False, 1e4, mode)))
    [pin] = [p for p in m["results"]["can"]["pins"] if p[2].startswith("Peak")]
    assert pin[3].endswith(words)


def test_case_names_the_load_and_the_can(tmp_path):
    can, bare = make_run(tmp_path / "can", True, 1e3), make_run(tmp_path / "bare", False, 1e4)
    path = can / "geometry/geometry.json"
    g = json.loads(path.read_text())
    del g["cartridge"]
    path.write_text(json.dumps(g | {"source": {"file": "My Can v2.stl"}}))
    (can / "case.inputs").write_text(CASE + "case.cartridge = 9mm-luger\ncase.load = 147-kit\n")
    _, m = pack(Run(can), Run(bare))
    assert (m["setup"]["cal"], m["setup"]["load"], m["setup"]["thread"], m["can"]["read_thread"]) == ("9mm", "147 gr subsonic", "1/2x28", "1/2x28")
    assert m["can"]["name"] == "My Can v2.stl" and m["can"]["file"] == "can/My-Can-v2.stl" and m["solver"]["notes"] == []
    path.write_text(json.dumps(g))
    (can / "run.json").write_text(json.dumps(json.loads((can / "run.json").read_text()) | {"case": "my-can"}))
    assert pack(Run(can), Run(bare))[1]["can"]["name"] == "my-can.stl"


def test_the_solver_version_says_which_figures_are_out_of_date():
    from ssim.results.pack import solver_version

    assert solver_version({"solver_version": 7, "solver_commit": "abc1234"}) == 7
    assert [solver_version({"solver_commit": c}) for c in ("694a9fd", "0a9cdbd")] == [2, 1] and solver_version({}) == 1


def test_an_uploaded_adapter_goes_along(tmp_path):
    can, bare = make_run(tmp_path / "can", True, 1e3), make_run(tmp_path / "bare", False, 2e3)
    plain = pack(Run(can), Run(bare))[1]
    assert "mount_file" not in plain["setup"] and "mount_z_mm" not in plain["setup"]
    path = can / "geometry/geometry.json"
    geometry = json.loads(path.read_text())
    geometry["rear_z_mm"] = -22
    geometry["mount"]["stack"] = [{"id": "uploaded-adapter", "name": "My: brake/1", "barrel_thread": "1/2x28", "can_thread": "1-1/2x8", "can_seat_z_mm": 0,
                                   "barrel_seat_z_mm": -16, "can_thread_length_mm": 12}]
    path.write_text(json.dumps(geometry))
    (can / ADAPTER).write_bytes(b"as it came")
    data, manifest = pack(Run(can), Run(bare))
    setup, name = manifest["setup"], "mount/My-brake-1.stl"
    assert (setup["mount_file"], setup["mount_z_mm"], setup["mount"]["kind"]) == (name, 6, "direct_thread") and manifest["can"]["built_in"]
    assert zipfile.ZipFile(io.BytesIO(data)).read(name) == b"as it came" and manifest["files"][name]["size"] == 10
    assert manifest["solver"]["mounts"] == ["My: brake/1"]
