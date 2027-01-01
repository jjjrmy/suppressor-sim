# Credits: third-party code and data

## Bad Idea Labs `physics-core`

The instant estimate (`ssim rom`) started from this project by **[Cameron Sutcliff](https://www.cameronsutcliff.com/)**: its chain of chambers and its flow between them. Thank you.

| Ours | Adapted from |
|---|---|
| `rom/src/gas.ts` | Orifice flow and discharge coefficient in `src/transient-1d.ts` and `src/data/catalog.ts` |
| `rom/src/model.ts` | The chamber chain in `src/transient-1d.ts`. The 1D barrel, the bullet, the two gases, the jet through the bores and the side channels are ours |

`src/ssim/rom/rom.mjs` is built from these files.

## Library

The solver is built on [AMReX](https://github.com/AMReX-Codes/amrex) 26.12 (BSD-3-Clause). Its notice is in [runner/licenses/AMReX.txt](runner/licenses/AMReX.txt). On a GPU it also uses NVIDIA's CUDA runtime libraries, under NVIDIA's own terms ([LICENSE-EXCEPTION.md](LICENSE-EXCEPTION.md)).

`src/ssim/cloud/grids.py` works out the grid of a run before it starts. It follows AMReX's clustering (`AMReX_Cluster.cpp` and `AMReX_AmrMesh.cpp`), rewritten in Python.

The Metal build for Apple GPUs is compiled with [AdaptiveCpp](https://github.com/AdaptiveCpp/AdaptiveCpp) (BSD-2-Clause) and needs its runtime to run. You install it yourself; none of it is in this repository. [solver/patches/amrex-adaptivecpp.patch](solver/patches/amrex-adaptivecpp.patch) changes AMReX for that build only. It contains lines of AMReX's code around ours and is under AMReX's licence, BSD-3-Clause. So does [solver/patches/amrex-cuda-windows.patch](solver/patches/amrex-cuda-windows.patch), for the NVIDIA build on Windows only.

The Python and TypeScript packages it installs keep their own licences. They are listed in `pyproject.toml` and `rom/package.json`.

## Data

| Source | Used for |
|---|---|
| SAAMI Z299.1, Z299.3 and Z299.4 | Chambers, bores and maximum pressures |
| SAAMI Z299.6-2025 | Microphone positions and thread tolerances |
| Shooters World load data | Charges, velocities and pressures the barrel model is fitted to |
| Lovex Reloading Guide (Explosia) | .32 ACP charges, velocities and pressures |
| XXL Reloading | .32 ACP case volume |
| PIBS propellant table (Unlicense) | Starting values for powders |
| Gordon's Reloading Tool community data (CC0) | 9mm case volume |
| JBM Ballistics | Bullet lengths |
| Ballistics by the Inch | Velocity against barrel length |

The exact page behind each number is in its file under `data/`.

## Logos

The GunCAD Bench, INFLK and Rend logos in `docs/images/sponsors/` belong to their owners. They are not covered by this repository's licence.

## Published methods

See [docs/references.md](docs/references.md).
