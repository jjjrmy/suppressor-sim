"""What stays of a run the solver gave up on: its last save with all it needs, for a while, and a small report without the can's shape.

The saves have a folder of their own, so nothing takes one for a run that can go on. Everything else of a failed run is deleted as before.
"""

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ssim.cloud import remote
from ssim.cloud.case import read_inputs

FOLDER, NOTE = "_failed", "kept.json"
# A save can be 1 GB, and Modal bills for storage.
MOST, DAYS = 1, 14
# What the solver needs to go on from a save. The CSVs in `out` have to be as long as it remembers.
WHOLE = ("case.inputs", "geometry", "handoff", "out")
OUTPUT = ("field_*.bin", "wide_*.bin", "gas_*.bin", "wall_*.bin", "slice_*.bin", "*.tmp")
# Settings that follow the can's inside, or name it.
SHAPE = ("refine.", "record.", "probe.", "field.", "solid.", "case.")
LOG_LINES = 40
CELL = "NaN cell: "
# AdaptiveCpp says this for each piece of GPU code it compiles, and hundreds of them would hide why a run failed.
NOISE = "warning: linking module flags"


def _root() -> Path:
    return remote.VOLUME / FOLDER


def stale(notes: dict[str, dict | None]) -> list[str]:
    """The saves to delete, from the note of each: those past their time and all but the newest"""
    now = datetime.now(timezone.utc).isoformat()
    good = sorted((run_id for run_id, note in notes.items() if note and note["until"] > now), key=lambda run_id: notes[run_id]["at"])
    return [run_id for run_id in notes if run_id not in good[-MOST:]]


def note(run_id: str) -> dict | None:
    try:
        return json.loads((_root() / run_id / NOTE).read_text())
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return None


def drop(run_id: str) -> None:
    shutil.rmtree(_root() / run_id, ignore_errors=True)


def tidy(gone=lambda run_id: False) -> None:
    """Delete the saves that are past their limit, and those of runs that `gone` says were deleted."""
    if not _root().exists():
        return
    notes = {f.name: None if gone(f.name) else note(f.name) for f in _root().iterdir()}
    for run_id in stale(notes):
        drop(run_id)


def keep(work: Path, info: dict, owner: str, reason: str) -> None:
    """Copy the last save from the solver's own folder. `owner` is the run the user knows, which for a bare run is the can's."""
    if not (work / "out/checkpoint/header").exists():
        return
    drop(owner)
    place, now = _root() / owner, datetime.now(timezone.utc)
    place.mkdir(parents=True)
    # First, so a copy that is cut off still has an end.
    (place / NOTE).write_text(json.dumps({"run_id": owner, "name": info["name"], "reason": reason, "at": now.isoformat(), "until": (now + timedelta(days=DAYS)).isoformat()}))
    tidy()
    (place / "run.json").write_text(json.dumps(info, indent=2))
    for name in WHOLE:
        if (work / name).is_dir():
            shutil.copytree(work / name, place / name, ignore=shutil.ignore_patterns(*OUTPUT))
        elif (work / name).exists():
            shutil.copyfile(work / name, place / name)


def report(work: Path, info: dict, result: dict, reason: str) -> dict:
    """What somebody who looks into the failure needs, without the can or its name"""
    lines = [line for line in (work / "out/log.txt").read_text(encoding="utf-8", errors="replace").splitlines() if NOISE not in line]
    # Each one is followed by the cell's own values and those of its six neighbours.
    cells = {i for at, line in enumerate(lines) if line.startswith(CELL) for i in range(at, min(at + 8, len(lines)))}
    inputs = read_inputs(work / "case.inputs")
    return {"run_id": info["run_id"], "bare": not (work / "geometry/can.stl").exists(), "reason": reason, "finished": info["finished"],
            **{k: info.get(k) for k in ("solver_version", "solver_commit", "gpu", "precision", "wall_s")},
            **{k: result.get(k) for k in ("device", "exit_code", "resumed", "cell_steps_per_s")},
            "inputs": {k: v for k, v in inputs.items() if not k.startswith(SHAPE)},
            "cells": [lines[i] for i in sorted(cells)], "log": [line for i, line in enumerate(lines) if i not in cells][-LOG_LINES:]}
