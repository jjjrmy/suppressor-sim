"""Run history. Finished runs are the .gcsim files in one local folder; the rest are pending records on Modal."""

import contextlib
import hashlib
import io
import json
import os
import secrets
import zipfile
from pathlib import Path

from ssim import EXTENSION, OLD_EXTENSION
from ssim.cloud.remote import PENDING, RESULT, sha256
from ssim.results.pack import content_hash

FOLDER_ENV = "SILENTLAB_RUNS"


def folder() -> Path:
    return Path(os.environ.get(FOLDER_ENV) or "~/SilentLab/runs").expanduser()


def new_id() -> str:
    return secrets.token_hex(4)


def summary(path: Path) -> dict:
    """What the list shows, from a file's manifest."""
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read("manifest.json"))
    run, setup, can = m["solver"]["can"], m["setup"], m["results"]["can"]
    return {"id": m["run_id"], "name": m["name"], "can": run.get("case") or m["can"]["name"], "mode": m["solver"]["mode"],
            "setup": {k: setup[k] for k in ("cal", "load", "barrel", "thread")}, "gpu": run.get("gpu"), "started": m["started"],
            "wall_s": run.get("wall_s"), "cost_usd": run.get("cost_usd"), "front_dB": can["front_dB"], "side_dB": can["side_dB"],
            "push": can["push"], "content_sha256": m["content_sha256"], "file": str(path), "size": path.stat().st_size, "sha256": sha256(path)}


def finished() -> list[dict]:
    """Every readable results file with a run id in the folder, newest first."""
    found = []
    for path in (p for p in folder().glob("*") if p.suffix in (EXTENSION, OLD_EXTENSION)):
        try:
            found.append(summary(path))
        except (KeyError, TypeError, ValueError, OSError, zipfile.BadZipFile):
            continue
    return sorted(found, key=lambda e: e["started"], reverse=True)


def intact(path: Path, run_id: str, content_sha256: str) -> bool:
    """Whether a file is that run's, with every part as it was packed."""
    try:
        with zipfile.ZipFile(path) as z:
            m = json.loads(z.read("manifest.json"))
            parts = all(hashlib.sha256(z.read(f)).hexdigest() == e["sha256"] for f, e in m["files"].items())
        return parts and m["run_id"] == run_id and content_hash(m) == m["content_sha256"] == content_sha256
    except (KeyError, TypeError, ValueError, OSError, zipfile.BadZipFile):
        return False


def pending() -> list[dict]:
    """Runs on Modal that aren't confirmed here yet, newest first."""
    import modal

    from ssim.cloud.app import volume

    try:
        files = [e.path for e in volume.iterdir(f"/{PENDING}", recursive=False) if e.path.endswith(".json")]
    except (FileNotFoundError, modal.exception.NotFoundError):
        return []
    records = []
    for path in files:
        try:
            records.append(json.loads(b"".join(volume.read_file(path))))
        except (FileNotFoundError, modal.exception.NotFoundError):
            continue
    return sorted(records, key=lambda r: r["started"], reverse=True)


def find(key: str) -> dict:
    """A pending run by id or name."""
    for record in pending():
        if key in (record["run_id"], record["name"]):
            return record
    for entry in finished():
        if key in (entry["id"], entry["name"]):
            raise ValueError(f"{key} is already here: {entry['file']}")
    raise ValueError(f"no run {key} on Modal. `ssim runs` lists them")


def put(record: dict) -> None:
    from ssim.cloud.app import volume

    with volume.batch_upload(force=True) as batch:
        batch.put_file(io.BytesIO(json.dumps(record).encode()), f"/{PENDING}/{record['run_id']}.json")


def pull(record: dict) -> Path:
    """Download a packed run into the folder, confirm it, and delete it from Modal."""
    from ssim.cloud.app import volume

    if record["state"] != "ready":
        raise ValueError(f"{record['name']} isn't ready to download: {record.get('reason') or record['state']}")
    folder().mkdir(parents=True, exist_ok=True)
    target = folder() / f"{record['name']}-{record['run_id']}{EXTENSION}"
    part = target.with_name(target.name + ".part")
    try:
        with open(part, "wb") as f:
            for chunk in volume.read_file(f"{record['name']}/{RESULT}"):
                f.write(chunk)
        if not intact(part, record["run_id"], record["content_sha256"]):
            raise ValueError("it doesn't match its hash")
    except Exception as error:
        part.unlink(missing_ok=True)
        raise ValueError(f"the download of {record['name']} failed ({error}). Modal still has it: ssim runs pull {record['run_id']}") from error
    part.replace(target)
    confirm(record["run_id"], record["content_sha256"])
    return target


def confirm(run_id: str, content_sha256: str) -> None:
    """The run's results file is on the user's machine, so Modal can let go of it. """
    record = next((r for r in pending() if r["run_id"] == run_id), None)
    if record is None:
        raise ValueError(f"Modal has no unconfirmed run {run_id}")
    if record["state"] != "ready" or record["content_sha256"] != content_sha256:
        raise ValueError(f"run {run_id} isn't confirmed: the hash is not the one Modal has. Nothing was deleted")
    clear(record)


def confirm_local(records: list[dict]) -> list[dict]:
    """Confirm the ready runs whose file is already in the folder; returns the rest."""
    here, rest = finished(), []
    for record in records:
        files = [e["file"] for e in here if e["id"] == record["run_id"]] if record["state"] == "ready" else []
        if any(intact(Path(f), record["run_id"], record["content_sha256"]) for f in files):
            clear(record)
        else:
            rest.append(record)
    return rest


def kept() -> dict[str, dict]:
    """The last saves of failed runs that Modal still holds, by run id. Deletes those past their limit."""
    import modal

    from ssim.cloud import failed
    from ssim.cloud.app import volume

    notes = {}
    with contextlib.suppress(FileNotFoundError, modal.exception.NotFoundError):
        for entry in volume.iterdir(f"/{failed.FOLDER}", recursive=False):
            run_id = Path(entry.path).name
            notes[run_id] = None
            with contextlib.suppress(FileNotFoundError, modal.exception.NotFoundError, ValueError):
                notes[run_id] = json.loads(b"".join(volume.read_file(f"{failed.FOLDER}/{run_id}/{failed.NOTE}")))
    for run_id in failed.stale(notes):
        drop(run_id)
        del notes[run_id]
    return notes


def drop(run_id: str) -> None:
    """Delete a failed run's last save."""
    import modal

    from ssim.cloud import failed
    from ssim.cloud.app import volume

    with contextlib.suppress(FileNotFoundError, modal.exception.NotFoundError):
        volume.remove_file(f"{failed.FOLDER}/{run_id}", recursive=True)


def clear(record: dict) -> None:
    """Delete everything Modal holds for one run. The record goes last, so a cut-off delete can be repeated."""
    import modal

    from ssim.cloud.app import volume

    if not record["name"].strip("/. ") or record["name"] == PENDING:
        raise ValueError(f"not deleting {record['name']!r}")
    for path, whole in ((record["name"], True), (f"{PENDING}/{record['run_id']}.json", False)):
        try:
            volume.remove_file(path, recursive=whole)
        except (FileNotFoundError, modal.exception.NotFoundError):
            continue
