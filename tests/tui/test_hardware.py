"""Finding hardware and tools, with every program faked."""

import os
import platform
import shutil
import sys
import time

import pytest

from ssim.cloud import case, local
from ssim.tui import hardware

CUDA, METAL, CPU = hardware.BACKENDS


@pytest.fixture
def computer(monkeypatch):
    """`computer("Linux", {"nvidia-smi": "..."})`: a system, and what each program on it prints"""
    def be(system: str, programs: dict[str, str], machine: str = "x86_64"):
        monkeypatch.setattr(platform, "system", lambda: system)
        monkeypatch.setattr(platform, "machine", lambda: machine)
        monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}" if name in programs else None)
        monkeypatch.setattr(hardware, "said", lambda *command: programs.get(command[0]))

    return be


@pytest.mark.parametrize("line,arch,slow,times", [
    ("NVIDIA H100 80GB HBM3, 9.0", "90", False, (1.0, 1.0)), ("NVIDIA A100-SXM4-80GB, 8.0", "80", False, (1.4, 1.4)),
    ("NVIDIA GeForce RTX 4090, 8.9", "89", True, None), ("NVIDIA Future, 15.0", "150", False, None)])
def test_an_nvidia_card_sets_its_own_architecture(computer, line, arch, slow, times):
    computer("Linux", {"nvidia-smi": line})
    device = CUDA.detect()
    assert device.options == (f"-DCMAKE_CUDA_ARCHITECTURES={arch}",) and device.name == line.split(",")[0]
    assert any("slow at 64-bit" in note for note in device.notes) == slow and device.times_h100 == times
    assert hardware.commands(CUDA, device)[0] == ["cmake", "-S", "solver", "-B", "solver/build-cuda", "-DAMReX_GPU_BACKEND=CUDA", f"-DCMAKE_CUDA_ARCHITECTURES={arch}"]


def test_odd_answers_from_nvidia_smi(computer):
    computer("Linux", {"nvidia-smi": "Tesla P4, [N/A]"})
    assert CUDA.detect().options == () and "driver" in CUDA.detect().notes[0]
    computer("Linux", {"nvidia-smi": "A, 8.0\nB, 8.0"})
    assert "first of 2" in CUDA.detect().notes[-1]


def test_a_mac_with_and_without_apple_silicon(computer):
    computer("Darwin", {"sysctl": "Apple M4 Pro", "acpp": ""}, "arm64")
    device = METAL.detect()
    assert device.name == "Apple M4 Pro" and device.options == ("-DCMAKE_CXX_COMPILER=/bin/acpp",) and not device.notes
    assert hardware.commands(METAL, device)[0][4:] == ["solver/build-metal", "-DAMReX_GPU_BACKEND=SYCL", "-DCMAKE_CXX_COMPILER=/bin/acpp"]
    assert CUDA.detect() is None
    computer("Darwin", {"sysctl": "Intel(R) Core(TM) i9"})
    assert METAL.detect() is None and CPU.detect().options == ()


def test_missing_tools_come_with_a_command(computer, monkeypatch, tmp_path):
    monkeypatch.setattr(hardware, "LIBOMP", tmp_path / "none")
    computer("Darwin", {"sysctl": "Apple M4 Pro", "brew": ""}, "arm64")
    assert {m.what: m.fix for m in METAL.missing()} == {
        "CMake": "brew install cmake", "git": "xcode-select --install", "Xcode's command line tools": "xcode-select --install", "AdaptiveCpp (acpp)": "brew install adaptivecpp"}
    assert "brew install libomp" in [m.fix for m in CPU.missing()]
    computer("Darwin", {}, "arm64")
    assert "https://brew.sh" in METAL.missing()[0].fix
    tools = {"cmake": "cmake version 3.28.1", "git": "", "g++": "", "apt": ""}
    computer("Linux", tools | {"nvcc": "Cuda compilation tools, release 12.8, V12.8.93"})
    assert CUDA.missing() == CPU.missing() == []
    computer("Linux", tools | {"nvcc": "Cuda compilation tools, release 11.5, V11.5.119", "cmake": "cmake version 3.16.3"})
    assert [m.what for m in CUDA.missing()] == ["CMake 3.25 or newer", "CUDA 12.2 or newer (nvcc)"]


def test_a_program_that_is_not_there():
    assert hardware.said("no-such-program-here") is None and hardware.said(sys.executable, "-c", "raise SystemExit(1)") is None


def test_which_build_can_be_used(tmp_path, monkeypatch):
    monkeypatch.setattr(case, "ROOT", tmp_path)
    source, build = tmp_path / "solver/src", CUDA.build
    source.mkdir(parents=True)
    build.mkdir(parents=True)
    (source / "main.cpp").touch()
    (tmp_path / "solver/CMakeLists.txt").touch()
    device = hardware.Device("card", ("-DCMAKE_CUDA_ARCHITECTURES=90",))
    assert hardware.state(CUDA, device)[0] == "none"
    CUDA.solver.touch()
    cache = build / "CMakeCache.txt"
    cache.write_text("AMReX_GPU_BACKEND:STRING=CUDA\nCMAKE_CUDA_ARCHITECTURES:STRING=80;90\n")
    assert hardware.state(CUDA, device) == ("ready", "Ready")
    assert "another card" in hardware.state(CUDA, hardware.Device("card", ("-DCMAKE_CUDA_ARCHITECTURES=89",)))[1]
    newer = CUDA.solver.stat().st_mtime + 10
    os.utime(source / "main.cpp", (newer, newer))
    assert "newer than this build" in hardware.state(CUDA, device)[1]
    cache.write_text("AMReX_GPU_BACKEND:STRING=NONE\n")
    assert hardware.state(CUDA, device)[0] == "old"


def test_a_build_passes_on_its_lines_and_stops_at_a_failure(monkeypatch):
    lines, stop = [], local.Stop()
    monkeypatch.setattr(hardware, "commands", lambda *_: [[sys.executable, "-c", "print('one'); raise SystemExit(3)"], [sys.executable, "-c", "print('two')"]])
    assert not hardware.build(CPU, hardware.Device("x"), lines.append, stop) and lines[1:] == ["one"]


@pytest.mark.parametrize("before", [True, False])
def test_stopping_a_build_ends_all_it_started(monkeypatch, before):
    # The second program holds on to the output, so reading it only ends once that one is gone too.
    second = "import time; print('up', flush=True); time.sleep(90)"
    monkeypatch.setattr(hardware, "commands", lambda *_: [[sys.executable, "-c", f"import subprocess, sys; subprocess.run([sys.executable, '-c', {second!r}], stdout=sys.stdout)"]])
    lines, stop, began = [], local.Stop(), time.monotonic()
    if before:
        stop()
    assert not hardware.build(CPU, hardware.Device("x"), lambda line: (lines.append(line), line == "up" and stop()), stop)
    assert time.monotonic() - began < 60 and (before or lines[1:] == ["up"])


def test_a_program_may_say_any_letter():
    lines = []
    assert hardware.run([sys.executable, "-c", "print('1⅜ → ü')"], lines.append, local.Stop()) and lines == ["1⅜ → ü"]


def test_windows_builds_with_visual_studio(computer):
    studio = {str(hardware.VSWHERE): "C:\\Studio"}
    computer("Windows", {"cmake": "cmake version 4.4.4", "git": "", "nvidia-smi": "NVIDIA GeForce RTX 4090, 8.9", **studio}, "AMD64")
    device = CPU.detect()
    assert device.name and METAL.detect() is None and CPU.missing() == []
    assert [m.fix for m in CUDA.missing()] == ["winget install Nvidia.CUDA --version 12.9"]
    assert hardware.commands(CUDA, CUDA.detect())[0][4:] == [
        "solver/build-cuda", "-DAMReX_GPU_BACKEND=CUDA", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_CUDA_ARCHITECTURES=89"]
    configure, build = hardware.commands(CPU, device)
    assert configure == ["cmake", "-S", "solver", "-B", "solver/build", "-G", "Visual Studio 17 2022", "-T", "ClangCL"]
    assert build[:5] == ["cmake", "--build", "solver/build", "--config", "Release"]
    computer("Windows", {}, "AMD64")
    assert [m.fix.split(" --override")[0] for m in CPU.missing()] == [
        "winget install Kitware.CMake", "winget install Git.Git", "winget install --force Microsoft.VisualStudio.2022.BuildTools"]
    computer("Windows", {}, "ARM64")
    assert CPU.detect() is None
