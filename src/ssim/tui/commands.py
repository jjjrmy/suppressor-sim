"""`ssim tui`. Textual is only imported when it starts."""

import sys
from pathlib import Path


def register(subparsers) -> None:
    p = subparsers.add_parser("tui", help="run cans on this computer and look at results in 3D, in the terminal", description=(
        "Find this computer's GPU, build the solver for it, run a can and its bare muzzle, and play the results in 3D."))
    p.add_argument("path", type=Path, nargs="?", help="a .gcsim file or a run folder to open right away")
    p.add_argument("--graphics", choices=("auto", "kitty", "iterm", "sixel", "blocks"), default="auto", help="how to draw the 3D view; default: what the terminal says it can do")
    p.set_defaults(run=_tui)


def _tui(args) -> int:
    try:
        from ssim.tui.app import App
    except ModuleNotFoundError as error:
        if (error.name or "").split(".")[0] not in ("textual", "rich"):
            raise
        raise ValueError("ssim tui needs Textual. Run `uv sync` in this repo to install it") from error
    from dataclasses import replace

    from ssim.tui import terminal

    if args.path and not args.path.expanduser().exists():
        raise FileNotFoundError(f"{args.path} not found")
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("ssim tui needs a terminal window")
    found = terminal.ask()
    return App(args.path, found if args.graphics == "auto" else replace(found, kind=args.graphics)).go()
