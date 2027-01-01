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
# Says which Visual Studio is installed, and is always here when one is.
VSWHERE = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio/Installer/vswhere.exe")
PARTS = tuple(f"Microsoft.VisualStudio.Component.VC.{part}" for part in ("Tools.x86.x64", "Llvm.Clang", "Llvm.ClangToolset"))
# With --force it also adds the parts to build tools that are there without them.
STUDIO = ('winget install --force Microsoft.VisualStudio.2022.BuildTools --override "--passive --wait '
          f'--add Microsoft.VisualStudio.Workload.VCTools --includeRecommended {" ".join(f"--add {part}" for part in PARTS[1:])}"')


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
        return self.build / ("ssim_solver.exe" if sys.platform == "win32" else "ssim_solver")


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


def _windows_path() -> None:
    """Take up the folders that installers have put on the PATH since this program started, which Windows only gives to new windows."""
    if sys.platform != "win32":
        return
    import winreg

    have = os.environ["PATH"].split(os.pathsep)
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"), (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as opened:
                listed = winreg.ExpandEnvironmentStrings(winreg.QueryValueEx(opened, "Path")[0])
        except OSError:
            continue
        have += [folder for folder in listed.split(os.pathsep) if folder and folder not in have]
    os.environ["PATH"] = os.pathsep.join(have)


def _studio() -> Path | None:
    """The folder of a Visual Studio 2022 that has all the parts the solver needs"""
    found = said(str(VSWHERE), "-products", "*", "-version", "[17.14,18.0)", "-latest", "-property", "installationPath", "-requires", *PARTS)
    return Path(found.splitlines()[0]) if found else None


def _install(brew: str, apt: str, winget: str) -> str:
    if platform.system() == "Windows":
        return f"winget install {winget}"
    if platform.system() == "Darwin":
        return f"brew install {brew}" if shutil.which("brew") else f"Install Homebrew from https://brew.sh, then: brew install {brew}"
    return f"sudo apt install {apt}" if shutil.which("apt") else f"Install {apt} with your system's package manager"


def _common() -> list[Missing]:
    _windows_path()
    found = []
    if not shutil.which("cmake"):
        found.append(Missing("CMake", _install("cmake", "cmake", "Kitware.CMake")))
    elif _version(said("cmake", "--version")) < CMAKE:
        found.append(Missing(f"CMake {CMAKE[0]}.{CMAKE[1]} or newer", "uv tool install cmake"))
    if not shutil.which("git"):
        found.append(Missing("git", "xcode-select --install" if platform.system() == "Darwin" else _install("git", "git", "Git.Git")))
    return found


def _compiler() -> list[Missing]:
    if platform.system() == "Windows":
        return [] if _studio() else [Missing("Visual Studio 2022's build tools, with Clang", STUDIO)]
    if platform.system() == "Darwin":
        # /usr/bin/c++ is there without the tools too, and only says to install them.
        return [] if said("xcode-select", "-p") else [Missing("Xcode's command line tools", "xcode-select --install")]
    return [] if shutil.which("c++") or shutil.which("g++") else [Missing("A C++ compiler", _install("gcc", "g++ make", ""))]


def _cuda_tools() -> list[Missing]:
    found = [*_common(), *_compiler()]
    nvcc = said("nvcc", "--version")
    release = re.search(r"release (\S+?),", nvcc or "")
    if not nvcc or _version(release[1] if release else nvcc) < CUDA:
        # Later ones have no support for the GTX 10 cards.
        get = "winget install Nvidia.CUDA --version 12.9" if platform.system() == "Windows" else "Get it from https://developer.nvidia.com/cuda-downloads, and put its bin folder on your PATH"
        found.append(Missing(f"CUDA {CUDA[0]}.{CUDA[1]} or newer (nvcc)", get))
    return found


def _metal_tools() -> list[Missing]:
    return [*_common(), *_compiler(), *([] if shutil.which("acpp") else [Missing("AdaptiveCpp (acpp)", _install("adaptivecpp", "adaptivecpp", ""))])]


def _cpu_tools() -> list[Missing]:
    libomp = [Missing("OpenMP (libomp)", _install("libomp", "libomp-dev", ""))] if platform.system() == "Darwin" and not LIBOMP.exists() else []
    return [*_common(), *_compiler(), *libomp]


# --- devices ----------------------------------------------------------------------------------------------------------

def _nvidia() -> Device | None:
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


def _windows_cpu() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except (ImportError, OSError):
        return platform.processor()


def _cpu() -> Device | None:
    if platform.system() == "Windows":
        return Device(_windows_cpu() or "CPU") if platform.machine() == "AMD64" else None
    options = (f"-DOpenMP_ROOT={LIBOMP}", "-DCMAKE_CXX_FLAGS=-mcpu=native") if platform.system() == "Darwin" and platform.machine() == "arm64" else ()
    name = said("sysctl", "-n", "machdep.cpu.brand_string") if platform.system() == "Darwin" else platform.processor() or platform.machine()
    return Device(name or "CPU", options)


# Best first: the first one found is suggested.
BACKENDS = (
    Backend("cuda", "NVIDIA GPU", "CUDA", "build-cuda", _nvidia, _cuda_tools, "No NVIDIA GPU found (nvidia-smi doesn't answer)"),
    Backend("metal", "Apple GPU, through Metal", "SYCL", "build-metal", _metal, _metal_tools, "Needs a Mac with Apple silicon"),
    Backend("cpu", "CPU", "NONE", "build", _cpu, _cpu_tools, "Needs a 64-bit Intel or AMD processor"),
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
    which = []
    if platform.system() == "Windows":
        # Visual Studio's own compiler can't build AMReX with OpenMP, and with CUDA AMReX is only tried with Ninja.
        kind += ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release"] if backend.amrex == "CUDA" else ["-G", "Visual Studio 17 2022", "-T", "ClangCL"]
        which = ["--config", "Release"]
    return [["cmake", "-S", "solver", "-B", folder, *kind, *device.options],
            ["cmake", "--build", folder, *which, "-j", str(min(8, os.cpu_count() or 1))]]


def _studio_settings() -> dict[str, str]:
    """What the x64 Native Tools Command Prompt sets. Ninja and nvcc only find the compiler with it."""
    script = f"{_studio()}\\VC\\Auxiliary\\Build\\vcvars64.bat"
    # With /u the answer is in UTF-16, and so keeps every letter of a path.
    r = subprocess.run(f'cmd /u /s /c ""{script}" >nul && set"', capture_output=True, encoding="utf-16-le", errors="replace", timeout=120)
    # In capitals as in os.environ, or Path and PATH would both be there.
    return {name.upper(): value for name, _, value in (line.partition("=") for line in r.stdout.splitlines()) if name and value}


def run(command: list[str], tell: Callable[[str], None], stop: local.Stop, settings: dict[str, str] | None = None) -> bool:
    """Run a command in the repo, passing on each line. `stop` ends it and what it started."""
    # Python on Windows would use an old character set for a pipe and for files.
    process = subprocess.Popen(command, cwd=case.ROOT, env=os.environ | (settings or {}) | {"PYTHONUTF8": "1"}, encoding="utf-8", errors="replace", bufsize=1,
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
    settings = _studio_settings() if sys.platform == "win32" and backend.amrex == "CUDA" else None
    for command in commands(backend, device):
        tell(f"$ {subprocess.list2cmdline(command)}")
        if not run(command, tell, stop, settings):
            return False
    return True
