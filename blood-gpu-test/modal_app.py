"""Modal harness: build a compiler on CPU, compile kernels on CPU, run binaries on a GPU.

No secrets are attached to any function.
"""
import os
import subprocess
import time

import modal

APP = "blood-gpu-test"
VOL = "blood-gpu-test-vol"
HERE = os.path.dirname(os.path.abspath(__file__))

app = modal.App(APP)
vol = modal.Volume.from_name(VOL, create_if_missing=True)

LLVM_FPR = "6084F3CF814B57C1CF12EFD515CF4D18AF4F7421"

base = (
    modal.Image.from_registry("ubuntu:24.04")
    .apt_install("ca-certificates", "curl", "git", "gnupg", "jq", "xz-utils", "g++", "make",
                 "python3", "python3-pip", "time", "binutils", "zlib1g-dev", "libzstd-dev")
    .run_commands(
        "curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key -o /tmp/llvm.key",
        f"gpg --show-keys --with-colons /tmp/llvm.key | grep -q {LLVM_FPR}",
        "gpg --dearmor --yes -o /usr/share/keyrings/apt-llvm.gpg /tmp/llvm.key",
        "echo 'deb [signed-by=/usr/share/keyrings/apt-llvm.gpg] https://apt.llvm.org/noble/ llvm-toolchain-noble-23 main' > /etc/apt/sources.list.d/llvm.list",
        "apt-get update -qq && apt-get install -yqq --no-install-recommends clang-23 lld-23 llvm-23",
        "curl -fsSL https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/x86_64/3bf863cc.pub | gpg --dearmor --yes -o /usr/share/keyrings/cuda.gpg",
        "echo 'deb [signed-by=/usr/share/keyrings/cuda.gpg] https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/x86_64/ /' > /etc/apt/sources.list.d/cuda.list",
        "apt-get update -qq && apt-get install -yqq --no-install-recommends cuda-nvcc-13-2 cuda-cudart-dev-13-2 cuda-cuobjdump-13-2",
        "ls -d /usr/local/cuda*; /usr/local/cuda-13.2/bin/ptxas --version; /usr/local/cuda-13.2/bin/nvcc --version; clang-23 --version",
    )
    .apt_install("python-is-python3")
    .run_commands("apt-get install -yqq --no-install-recommends cuda-nvdisasm-13-2")
    .env({
        "PATH": "/usr/local/cuda-13.2/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "BLOOD_PTXAS": "/usr/local/cuda-13.2/bin/ptxas",
        "BLOOD_CC": "/usr/bin/clang-23",
    })
)


def _run(files: dict, script: str, limit: int) -> dict:
    os.makedirs("/work", exist_ok=True)
    for name, data in files.items():
        p = os.path.join("/work", name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    t = time.time()
    p = subprocess.Popen(["bash", "-c", script], cwd="/work", stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, errors="replace")
    timer_end = t + limit
    out = []
    import threading

    def kill():
        p.kill()

    k = threading.Timer(limit, kill)
    k.start()
    for line in p.stdout:
        print(line, end="", flush=True)
        out.append(line)
    p.wait()
    k.cancel()
    dt = time.time() - t
    print(f"[harness] exit={p.returncode} seconds={dt:.1f} timed_out={time.time() > timer_end}", flush=True)
    vol.commit()
    return {"code": p.returncode, "seconds": dt}


@app.function(image=base, cpu=8, memory=32768, timeout=1500, scaledown_window=2, volumes={"/vol": vol})
def big_cpu(files, script):
    return _run(files, script, 1440)


@app.function(image=base, cpu=4, memory=16384, timeout=900, scaledown_window=2, volumes={"/vol": vol})
def small_cpu(files, script):
    return _run(files, script, 840)


@app.function(image=base, gpu="H100", cpu=2, memory=8192, timeout=600, scaledown_window=2, volumes={"/vol": vol},
              max_containers=1)
def h100(files, script):
    return _run(files, script, 420)


@app.function(image=base, gpu=["L4", "L40S"], cpu=2, memory=8192, timeout=600, scaledown_window=2,
              volumes={"/vol": vol}, max_containers=1)
def l4(files, script):
    return _run(files, script, 420)


@app.local_entrypoint()
def main(where: str, script: str):
    files = {}
    for sub in ("blood", "cuda", "scripts"):
        root = os.path.join(HERE, sub)
        for d, _, names in os.walk(root):
            for n in names:
                p = os.path.join(d, n)
                with open(p, "rb") as f:
                    files[os.path.relpath(p, HERE)] = f.read()
    fn = {"big": big_cpu, "small": small_cpu, "h100": h100, "l4": l4}[where]
    t = time.time()
    r = fn.remote(files, f"bash /work/scripts/{script}")
    print(f"[local] where={where} script={script} result={r} wall={time.time() - t:.1f}")
