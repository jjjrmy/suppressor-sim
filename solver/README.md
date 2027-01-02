# Solver

3D compressible flow on a fixed, locally refined grid (AMReX), with a can and barrel from STL and a bullet that moves along the bore axis.

## Method

- **Equations:** compressible flow with a turbulence model for jet mixing. Air is an ideal gas and propellant gas is Noble-Abel, mixed by one propellant mass fraction. The no-bullet cases (`--mode kit`) copy the OpenFOAM kit instead: one ideal gas for everything.
- **Scheme:** HLLC, MUSCL-Hancock with van Leer or minmod slopes. In strong shocks it turns into HLL with minmod slopes, because HLLC lets a shock along the grid break up. `run.flux=hllc` or `hll` uses one flux everywhere. `run.scheme=rk2` uses SSP-RK2 instead, for static geometry only. A cell drops to first order where an edge state would approach vacuum.
- **Turbulence:** `turb.model=ke` is a k-epsilon model with Sarkar's compressibility correction. `none` solves plain Euler. `make_case.py` uses `ke`.
- **Walls:** each cell holds 8 x 8 x 8 sub-cells. They give its open volume and the open area of each face. Wall area comes from the difference between opposite faces, so a gas at rest stays at rest. Only the largest connected pocket in a cell is kept, so a wall thinner than a cell doesn't leak.
- **Small cells:** state redistribution with their best-connected neighbours. It conserves mass, momentum and energy.
- **Bullet:** a body of revolution. Its axial position is exact, and axial face areas are averaged over the step, so volume change equals swept volume. A cell the bullet uncovers starts from the gas behind it. What a covered cell still holds moves on to the cell ahead.
- **Bullet speed:** the barrel model sets it up to the muzzle, because it knows the friction in the bore. After that, with `bullet.free=1`, gas pressure and friction on the bullet's surface change it each step. It only moves along the bore: no tilt, no sideways drift, no contact with a baffle. Far from the exit the cells are too coarse for the drag of the air, so read its speed near the exit. Once its nose leaves the grid its speed stays constant.
- **Friction and heat:** `wall.friction=1` applies the law of the wall for smooth walls to the barrel, can and bullet. `wall.temperature` sets how hot the walls are; 0 means they take no heat. Wall temperature stays constant, which suits a single shot.
- **Spin:** the bullet turns at `2 pi v / twist` from the hand-off and drags gas with it. After the muzzle its spin stays constant.
- **Rifling:** `rifling.on=1` makes the bore wall drag on gas that crosses the grooves, using Nikuradse's rough-wall law with the groove depth as the roughness. That is an estimate, not a fit to rifled barrels. The grooves themselves are too shallow for the cells.
- **Outside air:** one more value per cell, `A`, is the mass share of air that began outside the can. It moves and mixes like the propellant share and nothing else depends on it. At the start it is 1 in the outside air and 0 in the barrel and in the can, which is everything from `record.rear` to `run.plane_z` within `record.radius`. Without `record.rear` nothing counts as the can. Gas from an `init` region or an inflow has 0 unless it sets `A`, such as `init.<name>.A = 1`.
- **Refinement:** fixed zones and one time step for all levels. Fluxes and areas at a level boundary come from the fine side.
- **Outer boundary:** `ambient` uses still outside air as the neighbour state. By linear theory a weak wave meeting it head-on passes out, and one at 45 degrees sends back about 17% of its pressure. No test with a larger domain has checked this.

## Build

```sh
cmake -S solver -B solver/build -DOpenMP_ROOT=/opt/homebrew/opt/libomp -DCMAKE_CXX_FLAGS=-mcpu=native
cmake --build solver/build -j 8
```

For an NVIDIA GPU (needs CUDA 12.2 or newer; tested on an H100):

```sh
cmake -S solver -B solver/build-cuda -DAMReX_GPU_BACKEND=CUDA -DCMAKE_CUDA_ARCHITECTURES=<80 for A100, 89 for L4 and L40S, 90 for H100>
cmake --build solver/build-cuda -j 8
```

On Windows ([what to install](../README.md#c-your-own-nvidia-gpu)), the CPU build needs Visual Studio 2022 with its own Clang, because Microsoft's compiler can't build AMReX with OpenMP. The NVIDIA build goes through Ninja, in the x64 Native Tools Command Prompt. A whole run was reported on a Windows PC with an NVIDIA card:

```bat
cmake -S solver -B solver/build -G "Visual Studio 17 2022" -T ClangCL
cmake --build solver/build --config Release -j 8

cmake -S solver -B solver/build-cuda -G Ninja -DCMAKE_BUILD_TYPE=Release -DAMReX_GPU_BACKEND=CUDA -DCMAKE_CUDA_ARCHITECTURES=90
cmake --build solver/build-cuda -j 8
```

For an Apple silicon GPU through Metal ([step-by-step guide](../README.md#d-your-own-mac); tried on an M4 Pro with macOS 27.3 and an M2 Max with macOS 27.2, both with AdaptiveCpp 26.10.0):

```sh
brew install cmake adaptivecpp
cmake -S solver -B solver/build-metal -DAMReX_GPU_BACKEND=SYCL -DCMAKE_CXX_COMPILER=$(which acpp)
cmake --build solver/build-metal -j 8
```

[AdaptiveCpp](https://adaptivecpp.github.io/) is the compiler here: it turns each kernel into a Metal shader the first time it runs and keeps the result, so a case's first run starts slowly. The binary needs AdaptiveCpp installed to run. AMReX's GPU code for this route is written for Intel's compiler, so `patches/amrex-adaptivecpp.patch` is applied to AMReX in this build only.

**Metal has no double precision, so this build computes in single precision.** Mass is kept to between 1e-7 and 1e-5 instead of 1e-12, and figures differ from the CPU and CUDA builds in their last digits. Put probes inside cells, not on their faces. [VALIDATION.md](VALIDATION.md) says what was checked. `-DAMReX_PRECISION=SINGLE` gives a CPU build the same arithmetic, which tells a rounding difference from a GPU one.

GPUs want fewer, bigger boxes than CPUs: add `--set amr.max_grid_size=128 --set amr.grid_eff=0.7` to `make_case.py`. On Metal that made a 2M-cell case five times faster.

**On Metal, add `amrex.the_arena_init_size=268435456` to the command.** AMReX reserves 3/8 of the Mac's memory at the start, and macOS goes through all of it each time the GPU gets work. On an M2 Max with 64 GB, the smallest test case did about 80 steps in 20 minutes without this setting and all 207 in 2.3 seconds with it. `ssim run --local`, `ssim tui` and `tests/run_tests.py` add it themselves.

## Run

From the repo root:

```sh
uv run ssim geometry plain bare --out runs/bare
python3 solver/tools/make_case.py runs/bare solver/runs/kit-bare.inputs
python3 solver/tools/run_cases.py solver/runs/kit-bare.inputs
```

`make_case.py --mode bullet --handoff <handoff.json>` starts from the barrel model instead, with friction, heat, spin, rifling and recording on. `--no-friction`, `--no-spin`, `--no-free-bullet`, `--no-rifling`, `--no-record` and `--wall-K 0` (heat only) turn them off. The geometry folder needs `barrel.stl`, `geometry.json` with `muzzle_z_mm`, `front_z_mm`, `barrel_length_mm` and `barrel_bore_mm`, and `can.stl` unless it's a bare muzzle. An STL with holes is refused; a few bad sample lines only print a warning. Unknown settings and values are refused too.

The OpenFOAM kit's own barrel was a plain 9.0 mm tube, so this one isn't an exact match for it.

`--port-mm 0.25` puts finer cells in a can's side ports and coarser ones in the sleeves behind them, as zones named `port0`, `port1` and so on. [docs/modal.md](../docs/modal.md#finer-cells-in-side-ports) has what is known about it. Only this option needs the Python package.

Useful options: `--fine-level` sets the cell size in the bore and can, `--core-level` refines the bullet's path inside the can, and `--gap-cells 4` refines each baffle bore until 4 cells fit between it and the bullet.

For blast figures, refine the outside air as well: `--base 0.024 --jet-level 5 --near-level 4 --far-level 3` is the finer of the two grids in the grid study (21 to 24 M cells). Two grids 1.33 times apart show the answer moves little; they don't prove it has converged. The defaults are too coarse there.

A checkpoint is written to `<run.out>/checkpoint` every 10 minutes (`run.checkpoint_wall_s`) and when a run stops early. Add `run.restart=1` to continue from it; the result is identical to an unbroken run. A finished run deletes its checkpoint. The last whole checkpoint stays until a new one is complete, so a crash or a full disk can't cost both. A checkpoint from a solver version with fewer values per cell is refused. A file that can't be written stops the run.

If the numbers blow up, the run stops with `NaN in the solution` and the time, the step, the place in mm, the level and its cell size, and which values were lost: `rho` density, `mx my mz` momentum, `E` energy, `Y` share of propellant gas, `k eps` turbulence, `air` share of outside air. The log lists the first few such cells and their neighbours just before. The last checkpoint stays.

Results go to the folder in `run.out`:

| File | Content |
|---|---|
| `probes.csv` | Pressure and temperature at each probe, every step |
| `diag.csv` | Mass, energy, extremes, bullet position, speed and push, flow through `run.plane_z`, outside air in the whole domain |
| `slice_*.bin` | Mid-plane fields at full resolution, 9 values per cell. The 8th is swirl in m/s, NaN without friction, and the 9th is the share of outside air. Older files have the first 7, or 8 with friction |
| `field_*.bin` | Velocity and pressure in 3D over the can region, 16-bit |
| `wide_*.bin` | The same at the same times, over a larger box with coarser cells, for the plume. Only with `field.wide_box` and `field.wide_level` |
| `gas_*.bin` | The gas in the cells of `field_*.bin` at the same times, in the same layout: temperature (K), propellant gas share, outside air share and density (kg/m³) in place of velocity and pressure. Only with `field.gas=1` |
| `wall_*.bin` | Heat going into the can's walls at those times, for the cells of level `field.wall_level` that hold wall. Layout below. Only with `field.gas=1`, `record.on=1` and `record.rear` |
| `surface.bin` | Pressure and velocity on a closed cylinder around the can, every 5 us, for working out sound farther away. Layout: top of `src/Surface.cpp` |
| `live.csv` | Every 5 us: peak pressure and propellant mass in the can, gas temperature at the exit, force on the can, heat into it, bullet position, outside air in the can behind `record.front` (kg) and its flow forward through that plane (kg/s, minus is rearward). `make_case.py` puts the plane 10 mm behind the front face, and it is `run.plane_z` if not set. What the two are for: [Outside air](../docs/gcsim-format.md#outside-air) |
| `exit.csv` | Mass, momentum and energy flow through the exit |
| `chambers.csv`, `heat.csv` | Pressure in each chamber (average within 2 mm of its probe point) and heat flow into its walls |
| `wall_heat.csv` | Heat taken by each 1 mm ring of wall, in J, so far |
| `chambers.json` | Chamber limits, probe points and wall area |

The last five need `record.on=1`. The chambers come from `ssim geometry prep`. Heat is split between chambers at the middle of each bore, so with coned baffles both faces of a cone count partly toward the neighbour.

The log says what set each time step: the place, its cell size, and the step the gas would have allowed without mixing and viscosity.

`make_case.py` sets `field.gas=1` for bullet runs that save 3D fields; `--set field.gas=0` turns it off. Each `gas_*.bin` is as large as its `field_*.bin`.

A `wall_*.bin` file is little-endian and holds, in this order:

- float64 time in s and z of the bullet's base in m; int32 cells along x, y and z of the box; float32 x, y, z of the first cell's corner and the cell size, in m. `field_*.bin` begins with the same 44 bytes
- int32 `n`, how many cells hold wall. It is 0 at the start of a run, where there is no time step to measure over
- float32 wall area in m² for each of them, then float32 heat flux in W/m² for each, minus where the wall warms the gas
- int16 x index of each, then y, then z, counted from 0 in the box

Finer cells are added up, so a flux is an average over the wall in its cell. The bullet and the barrel are left out. Area times flux adds up to `can_heat_W` in `live.csv`, because both cover the same cells: from `record.rear` to `run.plane_z` and out to `record.radius`. `make_case.py` sets that radius half a millimetre inside the can's largest one, so its outer skin can be missing in places.

`tools/slices.py` reads the slice, field, gas and wall formats. `run.slice_dt_late` and `run.slice_switch` write slices less often later in the run. `field.dt`, `field.switch_time` and `field.dt_late` set how often 3D fields are written.

## Tests

`python3 solver/tests/run_tests.py [name ...]` runs `sod`, `vacuum`, `sphere`, `standing_shock`, `closed_box`, `needles`, `restart`, `nose_crossing`, `shoulder`, `drop_zones`, `zones`, `piston_mass`, `piston_shock`, `gap`, `gap_friction`, `couette`, `pipe`, `pipe_heat`, `rifling`, `free_piston`, `free_restart`, `records`, `gas_and_walls`, `dye` and `outside_air`.

`SSIM_SOLVER=<binary>` runs them with another binary than `solver/build/ssim_solver`. Add `SSIM_SINGLE=1` for a single-precision build, which loosens the seven checks that expect rounding in double precision.

`python3 solver/tests/jets.py --jobs 2` compares free jets with published measurements (hours). `uv run python solver/tests/fingerprint.py <binary>` hashes three short runs, to show that a refactor changed nothing.
