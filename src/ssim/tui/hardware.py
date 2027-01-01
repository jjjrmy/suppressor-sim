"""What this computer can run the solver on, and building it for that. A new kind of GPU is one more entry in BACKENDS."""

import os
import platform
import re
import shutil
import signal
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ssim.cloud import case, local

LIBOMP = Path("/opt/homebrew/opt/libomp")
CMAKE, CUDA = (3, 25), (12, 2)
# Compute capabilities of cards with fast 64-bit maths (P100, V100, A100, H100) and of the others. A card on neither list gets no note.
FAST_64 = {"6.0", "7.0", "8.0", "9.0"}
SLOW_64 = {"6.1", "7.5", "8.6", "8.9", "12.0"}
WSL = "Needs WSL, as the solver has no Windows version"


@dataclass(frozen=True)
class Device:
    name: str
    options: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    # How many times as long as the estimate for an H100, from README.md and docs/modal.md. None when there is no figure.
    times_h100: tuple[float, float] | None = None


@dataclass(frozen=True)
class Missing:
    what: str
    fix: str


@dataclass(frozen=True)
class Backend:
    id: str
    label: str
    amrex: str
    folder: str
    detect: Callable[[], Device | None]
    missing: Callable[[], list[Missing]]
    # What to say when it isn't there.
    absent: str = ""

    @property
    def short(self) -> str:
        return self.label.partition(",")[0]

    @property
    def build(self) -> Path:
        return case.ROOT / "solver" / self.folder

    @property
    def solver(self) -> Path:
        return self.build / "ssim_solver"


def said(*command: str) -> str | None:
    """What a program prints, or None when it isn't there or fails"""
    try:
        r = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


# --- tools ------------------------------------------------------------------------------------------------------------

def _version(text: str | None) -> tuple[int, ...]:
    found = re.search(r"(\d+)\.(\d+)", text or "")
    return (int(found[1]), int(found[2])) if found else (0, 0)


def _install(brew: str, apt: str) -> str:
    if platform.system() == "Darwin":
        return f"brew install {brew}" if shutil.which("brew") else f"Install Homebrew from https://brew.sh, then: brew install {brew}"
    return f"sudo apt install {apt}" if shutil.which("apt") else f"Install {apt} with your system's package manager"


def _common() -> list[Missing]:
    found = []
    if not shutil.which("cmake"):
        found.append(Missing("CMake", _install("cmake", "cmake")))
    elif _version(said("cmake", "--version")) < CMAKE:
        found.append(Missing(f"CMake {CMAKE[0]}.{CMAKE[1]} or newer", "uv tool install cmake"))
    if not shutil.which("git"):
        found.append(Missing("git", "xcode-select --install" if platform.system() == "Darwin" else _install("git", "git")))
    return found


def _compiler() -> list[Missing]:
    if platform.system() == "Darwin":
        # /usr/bin/c++ is there without the tools too, and only says to install them.
        return [] if said("xcode-select", "-p") else [Missing("Xcode's command line tools", "xcode-select --install")]
    return [] if shutil.which("c++") or shutil.which("g++") else [Missing("A C++ compiler", _install("gcc", "g++ make"))]


def _cuda_tools() -> list[Missing]:
    nvcc = said("nvcc", "--version")
    release = re.search(r"release (\S+?),", nvcc or "")
    old = nvcc and _version(release[1] if release else nvcc) < CUDA
    return [*_common(), *_compiler(), *([] if nvcc and not old else [Missing(f"CUDA {CUDA[0]}.{CUDA[1]} or newer (nvcc)", "Get it from https://developer.nvidia.com/cuda-downloads, and put its bin folder on your PATH")])]


def _metal_tools() -> list[Missing]:
    return [*_common(), *_compiler(), *([] if shutil.which("acpp") else [Missing("AdaptiveCpp (acpp)", _install("adaptivecpp", "adaptivecpp"))])]


def _cpu_tools() -> list[Missing]:
    libomp = [Missing("OpenMP (libomp)", _install("libomp", "libomp-dev"))] if platform.system() == "Darwin" and not LIBOMP.exists() else []
    return [*_common(), *_compiler(), *libomp]


# --- devices ----------------------------------------------------------------------------------------------------------

def _nvidia() -> Device | None:
    if platform.system() == "Windows":
        return None
    lines = (said("nvidia-smi", "--query-gpu=name,compute_cap", "--format=csv,noheader") or "").splitlines()
    if not lines:
        return None
    name, _, capability = (part.strip() for part in lines[0].rpartition(","))
    if not re.fullmatch(r"\d+\.\d+", capability):
        return Device(name or lines[0].strip(), (), ("nvidia-smi didn't say which architecture this card has, so update its driver",))
    notes = []
    if capability in SLOW_64:
        notes.append("This card is slow at 64-bit maths, which this build uses, so expect long runs")
    if len(lines) > 1:
        notes.append(f"The first of {len(lines)} cards is used")
    times = (1.0, 1.0) if "H100" in name else (1.4, 1.4) if "A100" in name else None
    return Device(name, (f"-DCMAKE_CUDA_ARCHITECTURES={capability.replace('.', '')}",), tuple(notes), times)


def _metal() -> Device | None:
    name = said("sysctl", "-n", "machdep.cpu.brand_string") if platform.system() == "Darwin" else None
    if not name or not name.startswith("Apple"):
        return None
    return Device(name, (f"-DCMAKE_CXX_COMPILER={shutil.which('acpp') or 'acpp'}",), times_h100=(5, 10))


def _cpu() -> Device | None:
    if platform.system() == "Windows":
        return None
    options = (f"-DOpenMP_ROOT={LIBOMP}", "-DCMAKE_CXX_FLAGS=-mcpu=native") if platform.system() == "Darwin" and platform.machine() == "arm64" else ()
    name = said("sysctl", "-n", "machdep.cpu.brand_string") if platform.system() == "Darwin" else platform.processor() or platform.machine()
    return Device(name or "CPU", options)


# Best first: the first one found is suggested.
BACKENDS = (
    Backend("cuda", "NVIDIA GPU", "CUDA", "build-cuda", _nvidia, _cuda_tools, WSL if sys.platform == "win32" else "No NVIDIA GPU found (nvidia-smi doesn't answer)"),
    Backend("metal", "Apple GPU, through Metal", "SYCL", "build-metal", _metal, _metal_tools, "Needs a Mac with Apple silicon"),
    Backend("cpu", "CPU", "NONE", "build", _cpu, _cpu_tools, WSL),
)


# --- builds -----------------------------------------------------------------------------------------------------------

def _newest(paths) -> float:
    return max((p.stat().st_mtime for p in paths), default=0.0)


def state(backend: Backend, device: Device) -> tuple[str, str]:
    """`ready`, `old` or `none`, and what to say about it"""
    solver, cache = backend.solver, backend.build / "CMakeCache.txt"
    if not solver.is_file():
        return "none", "Not built yet"
    text = cache.read_text(errors="replace") if cache.exists() else ""
    built = re.search(r"^AMReX_GPU_BACKEND:\w+=(\w+)", text, re.M)
    if not built or built[1] != backend.amrex:
        return "old", "Built for something else, so build it again"
    arch = next((o.split("=")[1] for o in device.options if "CUDA_ARCH" in o), None)
    had = re.search(r"^CMAKE_CUDA_ARCHITECTURES:\w+=(\S+)", text, re.M)
    if arch and had and arch not in re.split(r"\D+", had[1]):
        return "old", "Built for another card, so build it again"
    source = case.ROOT / "solver"
    # CMake touches this each time it reads CMakeLists.txt again.
    checked = backend.build / "CMakeFiles/cmake.check_cache"
    if solver.stat().st_mtime < _newest((source / "src").glob("*")) or (checked.exists() and checked.stat().st_mtime < (source / "CMakeLists.txt").stat().st_mtime):
        return "old", "The solver's source is newer than this build, so build it again"
    return "ready", "Ready"


def commands(backend: Backend, device: Device) -> list[list[str]]:
    """What README.md says to type, from the repo's root"""
    folder = f"solver/{backend.folder}"
    kind = [f"-DAMReX_GPU_BACKEND={backend.amrex}"] if backend.amrex != "NONE" else []
    return [["cmake", "-S", "solver", "-B", folder, *kind, *device.options],
            ["cmake", "--build", folder, "-j", str(min(8, os.cpu_count() or 1))]]


def run(command: list[str], tell: Callable[[str], None], stop: local.Stop) -> bool:
    """Run a command in the repo, passing on each line. `stop` ends it and what it started."""
    # Python on Windows would use an old character set for a pipe and for files.
    process = subprocess.Popen(command, cwd=case.ROOT, env=os.environ | {"PYTHONUTF8": "1"}, encoding="utf-8", errors="replace", bufsize=1,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, process_group=0)
    whole = local.tree(process) if sys.platform == "win32" else _Group(process)
    stop.watch(whole)
    try:
        for line in process.stdout:
            tell(line.rstrip("\n"))
        return process.wait() == 0 and not stop.asked
    finally:
        whole.kill()
        process.wait()


@dataclass
class _Group:
    process: subprocess.Popen

    def kill(self) -> None:
        if self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGKILL)


def build(backend: Backend, device: Device, tell: Callable[[str], None], stop: local.Stop) -> bool:
    for command in commands(backend, device):
        tell(f"$ {' '.join(command)}")
        if not run(command, tell, stop):
            return False
    return True
