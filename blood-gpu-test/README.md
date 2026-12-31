# Blood GPU kernels against CUDA C++

Two f64 grid kernels, each written in Blood and in CUDA C++ with the same algorithm, order of operations and memory layout:

- **Heat:** a 3D 7-point stencil.
- **Euler:** a 3D compressible flow step, second-order MUSCL with a van Leer limiter and HLLC.

They were made to test [anomalyco/blood#11844](https://github.com/anomalyco/blood/pull/11844) at commit `324484f4`. They are small test programs, not a port of this repo's solver.

## Results on an H100

Median ms per step at 256³, FMA off. With FMA off, Blood and CUDA C++ gave bit-identical results.

| Kernel | Blood | CUDA C++ (nvcc) | CUDA C++ (clang 23) |
|---|---:|---:|---:|
| Heat | 0.103 | 0.103 | not run |
| Euler, smooth flow everywhere | 11.69 | 7.92 | 11.67 |
| Euler, pressure ball in still gas | 18.69 | 6.57 | 18.78 |

Ubuntu 24.04, clang 23.1.8, CUDA 13.2.86, driver 620.70.10.

## Where to look

`asm/` has the LLVM IR, PTX and `ptxas -v` output for `sm_90a`, so neither problem needs a GPU to look at.

**`fast_math: true` doesn't fuse f64 operations**

- `heat_fast.ptx` (Blood, `fast_math: true`) has no `fma.f64`. `cuda_heat_fma.ptx` (nvcc, `-fmad=true`) has 2.
- `scripts/clang_contract.sh` is a workaround, used through `BLOOD_NVPTX_CC`. It adds LLVM's `contract` flag to the f64 arithmetic in the `.ll`. The result is `heat_fma.ptx`.

**The slope limiter loses its branch**

The limiter is `if a*b > 0 { a*b / (a+b) } else { 0 }`, in `blood/euler/kernel.blood` and `cuda/euler.cu`.

| File in `asm/` | What it is |
|---|---|
| `euler_wrap` | Blood. The branch is gone, and the division always runs |
| `clangcuda_euler_nofma` | The CUDA C++ source built with clang. Same problem |
| `cuda_euler_nofma` | The CUDA C++ source built with nvcc. The branch is kept |
| `euler_keep` | Blood with the branch kept through `@ptx`: 10.51 ms on the ball, 12.99 ms on the smooth flow |
| `euler_branch` | Blood with clang flags that keep the branch (`scripts/clang_branch.sh`): 12.45 and 14.62 ms |

With the branch kept, Blood is still about 1.6 times slower than nvcc. That part isn't explained. `euler_keep` uses 252 registers and `cuda_euler_nofma` 122, which may be why.

## Run it

It runs on [Modal](https://modal.com), which rents GPUs by the second. The Starter plan includes $30 of compute a month, but Modal wants a payment method on file before it gives you a GPU. All our runs together came to $0.34.

You need [uv](https://docs.astral.sh/uv/). Sign in once with `uvx modal setup`. Then, from this folder and in this order:

```sh
scripts/run_modal.sh big 01_build_compiler.sh    # builds the compiler, on a CPU
scripts/run_modal.sh small 02_compile.sh         # every variant of both kernels, on a CPU
scripts/run_modal.sh h100 04_time.sh             # checks the results, then times them
python3 scripts/summarize.py logs/04_time.txt
```

For the limiter variants:

```sh
scripts/run_modal.sh small 02d_gap.sh
scripts/run_modal.sh h100 05_gap_time.sh
python3 scripts/summarize.py logs/05_gap_time.txt
```

- **Another commit:** change `COMMIT` in `scripts/01_build_compiler.sh`.
- **Get the new compiler output:** `uvx modal volume get blood-gpu-test-vol asm`
- **Clean up:** `uvx modal volume delete blood-gpu-test-vol`

`run_modal.sh` was simplified for this branch and hasn't been run in this form. The scripts it starts are the ones we used.
