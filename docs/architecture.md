# Architecture

## Pieces

```
data/cartridges/*.yaml ─┐
                        ├─> barrel model ─> handoff.json + history.csv ─┐
data/powders/*.yaml ────┘    (Python)                                   ├─> solver ─> results
can.stl, barrel.stl, geometry.json ─────────────────────────────────────┘  (C++/AMReX)
```

| Piece | Path | Job |
|---|---|---|
| Barrel model | `src/ssim/ballistics/` | Lumped interior ballistics: from ignition to the bullet leaving the muzzle |
| Solver | `solver/` | 3D compressible flow around the moving bullet and through the can |
| CLI and jobs | `src/ssim/` | Runs the pieces: a local executor first, Modal later |

The coupling is **one-way in the bore and two-way after it.** The barrel model prescribes the bullet's motion up to the muzzle, because it knows the bore friction. From there the solver's gas pushes the bullet.

## Decisions

- **3D only.** Test cases run in the same 3D code. There is no separate 2D solver.
- **Conservative cut cells.** The grid is fixed and tracks the solid fraction of each cell, so gas can't leak through the 0.5–1 mm gap between bullet and baffle. The can is cut once from its STL. The bullet is a body of revolution moving along the axis, so its cut cells are computed from its shape at every step.
- **AMReX** (BSD-3, C++) provides 3D cut cells from STL, state redistribution for tiny cells, grid refinement and CUDA. It has no public moving-body code, so the moving bullet is ours to build.
- **64-bit arithmetic.** Production runs need GPUs with fast fp64, such as the H100 or A100. The L4, L40S and RTX cards are slow at it.
- **CPU on the Mac.** The Mac is for development and coarse runs. AMReX has no Metal backend of its own, so the Metal build goes through SYCL.
- **Our own barrel model.** No open code or data covers pistol and rifle powders well. It is fitted to published load data, and the fitter also accepts measured data for later.
- **Calibers are data.** Adding one means adding files, not code.

## Input contracts

Field names carry their unit as a suffix.

### Geometry

`ssim geometry prep` writes this folder from a can file. `ssim geometry plain` writes one for a made-up can.

| File | Contents |
|---|---|
| `can.stl` | The can's solid, watertight. Absent for a bare muzzle |
| `barrel.stl` | The barrel: closed breech, open muzzle |
| `geometry.json` | Stations, parameters and mesh checks |

Units are **mm**. The axis is Z, with **+Z toward the exit** and **z = 0 at the can's rear face**. These `geometry.json` fields matter to every consumer:

| Field | Meaning |
|---|---|
| `muzzle_z_mm` | Muzzle plane |
| `front_z_mm` | Front face of the can (the muzzle plane when bare) |
| `barrel_length_mm` | Breech face to muzzle plane |
| `barrel_bore_mm` | Bore diameter of the barrel in the STL |
| `barrel_chamber_length_mm`, `barrel_chamber_bore_mm` | The chamber in the STL: a straight tube from the breech face to the seated bullet's base |
| `bore_mm` | Bore diameter of the can |
| `location_in_fluid_mm` | A point known to be in the gas |
| `files` | File names, relative to `geometry.json`. `can` is `null` when bare |

The inner breech face is at `muzzle_z_mm - barrel_length_mm`. The STL runs a few mm further back because it includes the breech plug.

### Cartridge file: `data/cartridges/<id>.yaml`

- **Bullet:** diameter, length, mass, nose (round, ogive, flat or hollow point, with its parameters) and base (flat or boat-tail)
- **Bore:** bore diameter, groove diameter and twist
- **Case:** case capacity, SAAMI maximum average pressure and a default barrel length
- **Loads:** for each load, the powder id, charge, published velocity, published pressure and source

A cartridge with several bullets lists each one, and each load names its bullet.

### Powder file: `data/powders/<id>.yaml`

- **Thermochemistry:** impetus, flame temperature, covolume, γ and molar mass
- **Burn law:** Vieille `a` and `n`, or a form-function geometry
- **Provenance for every number:** `published`, `estimated`, or `fitted` with the data it was fitted to

The `ballistics` side owns the exact YAML schema for both files. The solver never reads them. Everything it needs is in the hand-off.

### Hand-off

See [handoff.md](handoff.md). It is the single source of truth for that interface.

## Jobs and results

Job specs and results are **self-contained**: relative paths only, no secrets, and a record of the inputs and versions that produced them. A job should run the same way on this machine and on a rented one.

## Ownership

| Owner | Paths |
|---|---|
| `ballistics` | `src/ssim/ballistics/`, `data/`, `docs/measurements.md` |
| `solver` | `solver/`, `reference/` |

A change to `docs/handoff.md` needs both owners to agree.

## Known risks

- **Newly opened cells behind the bullet.** The rule for filling them is the classic source of false pressure in moving-body codes, so it is tested before anything depends on it.
- **The gap needs enough cells.** At 0.25 mm, a 0.5 mm gap is only 2 cells across. A gap study decides whether local refinement is needed.
- **Powder data.** No open lab data exists, so absolute pressure and temperature stay uncertain until there are measurements.
