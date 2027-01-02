"""Compare `ssim rom` estimates against finished 3D `.gcsim` runs and suggest coefficient updates."""

import json
import zipfile
from pathlib import Path

BASE_COEFFICIENTS = {"bore": 0.61, "front": 0.61, "side": 0.61, "carry": 6.0, "heat": 0.0}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def read_gcsim_summary(path: Path) -> dict:
    """Extract comparable scalar metrics from a `.gcsim` zip archive or unpacked JSON summary."""
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text())
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        manifest = json.loads(zf.read("manifest.json")) if "manifest.json" in names else {}
        sound = json.loads(zf.read("sound.json")) if "sound.json" in names else {}
        bare_sound = json.loads(zf.read("bare_sound.json")) if "bare_sound.json" in names else {}
        blast_dB = manifest.get("dB")
        if blast_dB is None and "spl_1m_dB" in sound and "spl_1m_dB" in bare_sound:
            blast_dB = float(bare_sound["spl_1m_dB"]) - float(sound["spl_1m_dB"])
        return {
            "name": manifest.get("name", path.stem),
            "precision": ((manifest.get("solver") or {}).get("can") or {}).get("precision", "double"),
            "blast_dB": blast_dB,
            "push": manifest.get("push"),
            "blowdown_ms": manifest.get("blowdown_ms"),
            "chamber_peaks_kPa": manifest.get("chamber_peaks_kPa", []),
        }


def compare_rom_to_cfd(rom: dict, cfd: dict) -> dict:
    """Compute ROM-minus-3D residuals and bounded coefficient suggestions for `rom/src/index.ts`."""
    rom_blast = float(rom["blast_dB"])
    cfd_blast = float(cfd["blast_dB"]) if cfd.get("blast_dB") is not None else None
    delta_blast = round(rom_blast - cfd_blast, 2) if cfd_blast is not None else None

    rom_push = float(rom["push"])
    cfd_push = float(cfd["push"]) if cfd.get("push") is not None else None
    delta_push = round(rom_push - cfd_push, 3) if cfd_push is not None else None

    rom_blow = float(rom["blowdown_ms"]) if rom.get("blowdown_ms") is not None else None
    cfd_blow = float(cfd["blowdown_ms"]) if cfd.get("blowdown_ms") is not None else None
    delta_blow = round(rom_blow - cfd_blow, 2) if (rom_blow is not None and cfd_blow is not None) else None

    rom_peaks = {c["id"]: float(c["value"]) for c in rom.get("chamber_peaks_kPa", [])}
    chamber_errors_pct: dict[str, float] = {}
    for item in cfd.get("chamber_peaks_kPa", []):
        cid = item.get("id")
        val = item.get("value", item.get("peak_kPa"))
        if cid in rom_peaks and val and float(val) > 0:
            chamber_errors_pct[cid] = round((rom_peaks[cid] - float(val)) / float(val) * 100.0, 1)

    suggested = dict(BASE_COEFFICIENTS)
    notes: list[str] = []
    if delta_blast is not None:
        step = _clamp(delta_blast * 0.012, -0.14, 0.14)
        suggested["bore"] = round(_clamp(suggested["bore"] + step, 0.45, 0.85), 3)
        suggested["front"] = round(_clamp(suggested["front"] + step * 0.8, 0.45, 0.85), 3)
        suggested["carry"] = round(_clamp(suggested["carry"] + delta_blast * 0.25, 3.0, 10.0), 2)
    if delta_blow is not None and delta_blow > 0.25:
        suggested["heat"] = round(_clamp(delta_blow * 650.0, 150.0, 3500.0), 0)
        notes.append(f"ROM stayed pressurized {delta_blow:+.2f} ms longer than 3D; try non-zero wall heat transfer.")
    if cfd.get("precision") == "single":
        notes.append("3D run used single precision; compare only with single-precision bare runs.")

    return {
        "name": cfd.get("name", "unnamed"),
        "precision": cfd.get("precision", "double"),
        "delta_blast_dB": delta_blast,
        "delta_push": delta_push,
        "delta_blowdown_ms": delta_blow,
        "chamber_peak_errors_pct": chamber_errors_pct,
        "suggested_coefficients": suggested,
        "notes": notes,
    }
