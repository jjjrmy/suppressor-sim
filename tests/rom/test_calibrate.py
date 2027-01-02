"""Tests for ROM-vs-3D `.gcsim` calibration residual reporting."""

import json
import zipfile

from ssim.rom.calibrate import compare_rom_to_cfd, read_gcsim_summary


def test_read_gcsim_zip_and_compare(tmp_path):
    archive = tmp_path / "sample.gcsim"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("manifest.json", json.dumps({
            "name": "plain-9mm",
            "solver": {"can": {"precision": "double"}},
            "push": 1.35,
            "blowdown_ms": 2.0,
            "chamber_peaks_kPa": [{"id": "c0", "value": 4000.0}],
        }))
        zf.writestr("sound.json", json.dumps({"spl_1m_dB": 130.0}))
        zf.writestr("bare_sound.json", json.dumps({"spl_1m_dB": 151.0}))

    cfd = read_gcsim_summary(archive)
    assert cfd["blast_dB"] == 21.0

    rom = {
        "blast_dB": 24.5,
        "push": 1.45,
        "blowdown_ms": 3.2,
        "chamber_peaks_kPa": [{"id": "c0", "value": 4400.0}],
    }
    report = compare_rom_to_cfd(rom, cfd)
    assert report["delta_blast_dB"] == 3.5
    assert report["chamber_peak_errors_pct"]["c0"] == 10.0
    assert report["suggested_coefficients"]["bore"] > 0.61
    assert report["suggested_coefficients"]["heat"] > 0.0


def test_rom_cli_compare_flag_outputs_calibration_json(tmp_path, capsys):
    from ssim.cli import main
    from ssim.geometry import plain

    geom_dir = tmp_path / "plain"
    plain.prepared(geom_dir, "plain")

    archive = tmp_path / "ref.gcsim"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("manifest.json", json.dumps({
            "name": "plain-ref",
            "solver": {"can": {"precision": "double"}},
            "push": 1.4,
            "blowdown_ms": 2.2,
            "chamber_peaks_kPa": [],
        }))
        zf.writestr("sound.json", json.dumps({"spl_1m_dB": 130.0}))
        zf.writestr("bare_sound.json", json.dumps({"spl_1m_dB": 151.0}))

    rc = main(["rom", str(geom_dir), "--cartridge", "9mm-luger", "--load", "147-xtp-ultimate-max", "--compare", str(archive), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert "calibration" in payload
    assert payload["calibration"]["name"] == "plain-ref"
    assert "suggested_coefficients" in payload["calibration"]

