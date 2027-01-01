# The contract

What another program needs to set up runs, start them and read their results. How to use it is in [Build your own UI](../README.md#build-your-own-ui). An app can keep a copy of this folder and needs nothing else from this repo, which is how GunCAD Bench does it.

**This folder is under the [MIT licence](LICENSE)**, unlike the rest of the repo, so any program may copy it, open or closed. Such a program should download the solver's installer from this repo and talk to it over the network, not build the solver's code in.

| File | What it is |
|---|---|
| `version.json` | `contract` goes up when something here changes meaning or goes away. New optional fields don't raise it. `format` is the `.gcsim` format. `solver_version` goes up when the same setup can give different figures |
| `data.json` | Threads, adapters, calibers with their loads and bullet outlines, materials, GPU prices, time limits, the sizes of port cells (`port_cells`), and the scales and shares of the [score](../docs/gcsim-format.md#score) (`score`) |
| `example.py` | Starts a run, follows it and downloads the results |
| `chambers/` | Two made-up cans and the chambers `ssim.geometry.chambers` finds in them. A copy of the method has to agree: volumes within 1%, ends within 0.1 mm, bores within 0.02 mm, openings within 5% |

The `.gcsim` format is in [gcsim-format.md](../docs/gcsim-format.md).

`ssim contract` writes `version.json`, `data.json` and `chambers/`. Run it after a change in `data/`, the materials, the loads or the prices; a test fails until then. This page is kept by hand.

To update Bench: `node scripts/sim-contract.mjs <this repo>` in its own repo.

Fields in a `.gcsim` file are only ever added, so every reader has to ignore the ones it doesn't know.

A file is out of date when `solver.can.solver_version` or `solver.bare.solver_version` in its manifest is lower than `solver_version` here. Files without the field are version 1, or 2 when their `solver_commit` is `694a9fd`.

`solver.can.precision` and `solver.bare.precision` are `single` when the run came from a single-precision build of the solver, such as the one for Apple GPUs. A file without the field is `double`. Figures from the two are close but not the same, so compare a file only with files of its own precision.
