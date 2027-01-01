"""3D bullet-in-can suppressor simulator."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ssim")
except PackageNotFoundError:  # copied into a container without being installed
    __version__ = "source"

# Goes up by one when the same setup can give different figures: a change in the solver, the barrel model, the barrel's shape
# or how a figure is worked out. Every run keeps it, so a viewer can tell when a file is out of date.
# 1: before December 27, 2026. 2: the load's chamber and right starting gas, exact wall pressure for propellant gas.
# 3: strong shocks along the grid no longer break up into fingers.
# 4: where small cells meet larger ones beside a wall, a nearly empty cell is no longer drained.
SOLVER_VERSION = 4


def solver_version(info: dict) -> int:
    """SOLVER_VERSION as it was when a run started. Runs from before it was kept are 1, except on the first solver with 2's fixes."""
    return info.get("solver_version") or (2 if info.get("solver_commit") == "694a9fd" else 1)


# Results files were named .ssim up to December 27, 2026. What is inside didn't change, so both names open.
EXTENSION, OLD_EXTENSION = ".gcsim", ".ssim"
