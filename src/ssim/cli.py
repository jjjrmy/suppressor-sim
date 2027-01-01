import argparse
import sys
from collections.abc import Sequence

from ssim import __version__, contract
from ssim.acoustics import commands as acoustics
from ssim.ballistics import commands as ballistics
from ssim.cloud import commands as cloud
from ssim.geometry import commands as geometry
from ssim.results import commands as results
from ssim.rom import commands as rom
from ssim.tui import commands as tui


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ssim",
        description="3D bullet-in-can suppressor simulator.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")
    ballistics.register(subparsers)
    geometry.register(subparsers)
    cloud.register(subparsers)
    results.register(subparsers)
    rom.register(subparsers)
    acoustics.register(subparsers)
    contract.register(subparsers)
    tui.register(subparsers)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        return args.run(args)
    except (ValueError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
