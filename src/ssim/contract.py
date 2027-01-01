"""`ssim contract`: everything another program needs to set up runs and read their results, in one versioned folder.

GunCAD Bench keeps a pinned copy. contract/README.md says what each file is.
"""

import json
import tempfile
from pathlib import Path

import yaml

from ssim import EXTENSION, SOLVER_VERSION
from ssim.ballistics.data import load_cartridge
from ssim.ballistics.units import GRAIN
from ssim.cloud import site, spend
from ssim.geometry import clearance, plain
from ssim.results import score
from ssim.results.pack import FORMAT

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "contract"
# Goes up when something a reader or the run service relies on changes or goes away. New optional fields don't count.
VERSION = 1
FRACTIONS = {"1/2": "½", "5/8": "⅝", "3/8": "⅜", "3/4": "¾"}
MOUNT_DEFAULTS = {"rear_overhang_mm": 0, "rear_bore_mm": 20, "nose_length_mm": 0}


def _yaml(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text())


def _label(thread: str) -> str:
    if thread == "1-3/8x24":
        return "1⅜×24 HUB"
    whole, thread = ("1", thread[2:]) if thread.startswith("1-") else ("", thread)
    for plain, sign in FRACTIONS.items():
        if thread.startswith(plain):
            thread = sign + thread[len(plain):]
    return whole + thread.replace("x", "×", 1).removesuffix("LH") + (" left-hand" if thread.endswith("LH") else "")


def threads() -> list[dict]:
    return [{"id": t["id"], "label": _label(t["id"]), "major_mm": t.get("major_mm") or t["major_in"] * 25.4,
             "pitch_mm": t.get("pitch_mm") or 25.4 / t["tpi"], "barrel_length_mm": t["barrel_length"]["mm"],
             "estimate": bool(t["barrel_length"].get("estimate")),
             "by_class": {k: v["mm"] for k, v in (t["barrel_length"].get("by_class") or {}).items()}}
            for t in _yaml("data/threads/threads.yaml")["threads"]]


def mounts() -> list[dict]:
    """One entry for each mount and barrel thread it comes in."""
    out = []
    for path in sorted((ROOT / "data/mounts").glob("*.yaml")):
        m = yaml.safe_load(path.read_text())
        for barrel, change in m["barrel_threads"].items():
            change = change or {}
            origin = (m.get("provenance") or {}) | (change.get("provenance") or {})
            own = m["dimensions"] | (change.get("dimensions") or {})
            device = m["device"] | (change.get("device") or {}) if m.get("device") else None
            used = [*own, *(f"device.{k}" for k in device or {})]
            published = [k for k in used if k in origin and not origin[k].get("estimate")]
            sources = m.get("sources") or {}
            cited = [sources[k] for k in dict.fromkeys(origin[k].get("source") for k in published) if k in sources]
            out.append({
                "id": f"{m['id']}:{barrel}", "name": m["name"], "brand": m.get("brand"), "kind": m["kind"], "barrel_thread": barrel,
                "can_thread": m["can_thread"], "registers_on": m.get("registers_on", "shoulder"), **MOUNT_DEFAULTS, **own,
                **({"device": device} if device else {}),
                "estimated": [k for k in used if origin.get(k, {}).get("estimate")], "published": published,
                "sources": [{"title": s["title"], "url": s["url"]} for s in cited or list(sources.values())[:1]],
                "notes": {k: origin[k]["note"] for k in used if origin.get(k, {}).get("note")},
            })
    return out


def loads() -> dict:
    """Every caliber and load a run can be started with, and the outlines of the bullets those can mean, in mm from the base."""
    out = {}
    for cal, (cartridge, names) in site.LOADS.items():
        bullets = {load.bullet.id: load.bullet for load in load_cartridge(cartridge).loads.values()}
        out[cal] = {"loads": list(names), "bullets": [
            {"id": b.id, "gr": round(b.mass_kg / GRAIN), "com": round(clearance.center_of_mass_m(b.outline()) * 1e3, 4),
             "outline": [[round(s * 1e3, 4), round(r * 1e3, 4)] for s, r in b.outline() if r > 0]} for b in bullets.values()]}
    return out


def data() -> dict:
    return {
        "threads": threads(), "mounts": mounts(), "loads": loads(),
        "materials": [{"id": k, "name": v["name"]} for k, v in _yaml("src/ssim/thermal/materials.yaml").items() if "density" in v],
        "gpus": {name: {"usd_per_hour": round(spend.rate(name.lower()), 3)} for name in ("H100", "A100")},
        "hours": {"min": site.MIN_HOURS, "max": site.MAX_HOURS, "bare": site.BARE_HOURS},
        "cap": {"min_usd": site.MIN_CAP},
        "port_cells": {"mm": list(site.PORT_MM), "default": 1, "hours_max": site.MAX_PORT_HOURS},
        "score": score.scales(),
    }


def files() -> dict[str, str]:
    """The generated files by name. The rest of the folder is written by hand."""
    version = {"contract": VERSION, "format": FORMAT, "extension": EXTENSION, "solver_version": SOLVER_VERSION}
    return {"version.json": json.dumps(version, indent=2) + "\n", "data.json": json.dumps(data(), ensure_ascii=False, indent=1) + "\n"}


def write(out: Path = OUT) -> None:
    for name, text in files().items():
        (out / name).write_text(text)
    for name in plain.NAMES:
        with tempfile.TemporaryDirectory() as tmp:
            plain.prepared(Path(tmp), name)
            (out / "chambers").mkdir(exist_ok=True)
            for made in ("can.stl", "geometry.json"):
                (out / "chambers" / f"{name}{Path(made).suffix}").write_bytes((Path(tmp) / made).read_bytes())


def _run(args) -> int:
    write()
    print(f"wrote {OUT}")
    return 0


def register(subparsers) -> None:
    parser = subparsers.add_parser("contract", help="write the contract folder other programs copy")
    parser.set_defaults(run=_run)
