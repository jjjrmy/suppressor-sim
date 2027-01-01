"""A GitHub issue for a run the solver gave up on, filled in for the user to check and send. Issues are public, so nothing in it names the can, the run, a person or a folder."""

import getpass
import platform
import re
from pathlib import Path
from urllib.parse import quote, urlencode

from ssim import __version__, solver_version
from ssim.cloud import case, failed, local, remote
from ssim.tui.help import REPO

MOST = 7000
# To the end of the line, because folders can have spaces in their names.
PATHS = re.compile(r"""(?:[A-Za-z]:|[^\s\\:"']*)\\.*|(?<![A-Za-z])[A-Za-z]:/.*|~[\w.-]*/.*|(?<!\w)\.{1,2}/.*|(?<![\w.])/\S.*|/(?:Users|home|root|Volumes|mnt|media|tmp|private|var|opt|usr)/.*""")
# The solver's own files too, but not units such as cell-steps/s.
RELATIVE = re.compile(r"""(?:[^\s/"']+/){2,}[^\s"']*|[^\s/"']+/[^\s/"']*\.[A-Za-z]\w*""")
# Plain words of the solver, which as a name say nothing about a can.
WORDS = {"can", "bare"}


def _names(folder: Path, run: dict) -> set[str]:
    """What the user called things. A bare muzzle's run is named after its can's."""
    try:
        user = getpass.getuser()
    except (OSError, KeyError, ImportError):
        user = ""
    found = {folder.name, Path.home().name, user, *(str(run.get(k) or "") for k in ("name", "case", "title", "run_id"))}
    found |= {name.removesuffix("-bare") for name in found}
    for name in list(found):
        try:
            found.add(str(case.load(folder.parent / name).get("case") or "") if name else "")
        except (OSError, ValueError):
            continue
    found |= {Path(name).stem for name in found if name.lower().endswith((".stl", ".step", ".stp"))}
    # Shorter ones would take the solver's x, V1 and the like out of its numbers.
    return {name for name in found if len(name) > 2 and name.lower() not in WORDS}


def scrub(text: str, names: set[str]) -> str:
    text = RELATIVE.sub("[path]", PATHS.sub("[path]", text))
    for name in sorted(names, key=len, reverse=True):
        # A run's name has dashes where the file's has spaces.
        if parts := [re.escape(part) for part in re.split(r"[\W_]+", name) if part]:
            text = re.sub(rf"(?<![^\W_]){r'[\W_]+'.join(parts)}(?![^\W_])", "[name]", text, flags=re.I)
    return text


def plain(reason: str) -> str:
    """The first words of an error, without its figures"""
    # A solver that was killed says nothing, and its last line is only its progress.
    if re.match(r"step \d", reason):
        return "no message from the solver"
    said = re.sub(r"^.*?\bAbort(?:ed)?(?:::\d+::|:)\s*", "", reason)
    return re.split(r"[,;(]|\.\s|(?:\s+at)?\W+\d", said)[0].strip(" .:!") or "no message from the solver"


def _config(folder: Path, bare: bool) -> str:
    from ssim.results.run import Run

    whose = f"Run: {'bare muzzle' if bare else 'suppressor'}"
    try:
        made = Run(folder, has_results=False)
        (cartridge, load), length, cells = made.cartridge, made.geometry.get("barrel_length_mm"), case.port_cells(case.read_inputs(folder / "case.inputs"))
    except (OSError, ValueError, KeyError):
        return whose
    return "\n".join([f"Caliber: {cartridge}", f"Load: {load}", f"Barrel: {length / 25.4:.4g} in" if length else "Barrel: unknown", f"Port cells: {f'{cells:g} mm' if cells else 'none'}", whose])


def _system(run: dict) -> str:
    system = f"macOS {platform.mac_ver()[0]}" if platform.system() == "Darwin" else f"{platform.system()} {platform.release()}"
    return f"{run.get('gpu')}, {system}, terminal app"


def url(folder: Path) -> str:
    run = case.load(folder)
    names = _names(folder, run)
    reason = remote.reason(scrub(local.last_words(folder), names))
    told = failed.report(folder, {"run_id": None, "finished": None} | run, {}, reason)
    cells, log = ([scrub(line, names) for line in told[k]] for k in ("cells", "log"))
    fields = {"template": "bug.yml", "title": f"Simulation failed: {plain(reason)}", "config": _config(folder, told["bare"]), "error": "",
              "version": f"solver {solver_version(run)}, commit {run.get('solver_commit')}, simulator {__version__}", "system": _system(run)}
    while True:
        fields["error"] = "\n".join([reason, *cells, *log])
        made = f"{REPO}/issues/new?{urlencode(fields, quote_via=quote)}"
        if len(made) < MOST or not (log or cells):
            return made
        if log:
            log.pop(0)
        else:
            cells.pop()
