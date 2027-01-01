# suppressor-sim

**An open-source 3D gas-flow (CFD) solver for firearm suppressors, with the moving bullet in the simulation.** It is written in C++ on AMReX and runs on NVIDIA GPUs.

![Cutaway of a baffled suppressor with hot gas filling the chambers and the bullet just past the front cap](docs/images/hero.png)

*Gas temperature, 0.6 ms after the bullet leaves the barrel. Dark is outside air, lighter is hotter.*

Give it a can as an STL or STEP file and a cartridge load. It works out the gas flow from the last 50 mm of barrel until the can has mostly emptied. From that it gets:

- **Blast:** pressure at points around the can, and sound carried out to 1 m and the shooter's ear
- **Backpressure:** the push on the bolt face
- **Inside the can:** pressure, temperature and flow in every chamber
- **The can itself:** heat over a string of shots, and a strength screen for printed plastics

Each can is compared with a bare muzzle, using the same load and barrel.

**Anyone can run it:** in your own cloud account, from the command line or on your own GPU. See [Run it yourself](#run-it-yourself). [The terminal app](#the-terminal-app) runs cans on your own computer and shows the results in 3D. You can also use another app that supports the solver, or [build your own](#build-your-own-ui).

**On this page:** [One shot](#one-shot) · [Run it yourself](#run-it-yourself) · [Build your own UI](#build-your-own-ui) · [How it works](#how-it-works) · [The hard parts](#the-hard-parts) · [Why AMReX](#why-amrex) · [What to trust](#what-to-trust) · [Layout](#layout)

## One shot

![Animation of the bullet crossing the can, followed by hot gas](docs/images/shot.gif)

The bullet crosses this can in about half a millisecond. The gas keeps leaving for several more.

![Four moments of the shot, from the bullet in the barrel to the can emptying](docs/images/steps.png)

### Following the gas

![Animation of propellant gas and air particles moving through the can](docs/images/particles.gif)

Orange is propellant gas from the barrel, blue is the air that was in the can. The gas shoots down the bore, and each baffle peels some off into a swirl that traps it.

![Streamlines through a baffled can and a flow-through can, coloured by speed](docs/images/streamlines.png)

Streamlines show which way the gas is heading at one instant. The fast jet stays in the bore while the chambers turn slowly beside it.

*Both are traced from the solver's saved velocities on the flat cut, so they leave out movement across it. That matters more in the flow-through can, whose passages aren't the same all the way round. The particles follow the average flow, without the small-scale mixing the turbulence model adds, and how many are drawn says nothing about density.*

### One moment, four ways

The solver stores the full state of the gas, so one moment can be looked at in several ways:

![The same moment as pressure, temperature, Mach number and density change](docs/images/fields.png)

The pressure picture shows how each chamber is loaded. Mach number shows where the jet down the bore is still supersonic. The schlieren view brings out shocks and mixing, much like the optical method of the same name.

Outside the can, the same view shows the blast wave spreading:

![Blast outside a bare muzzle, a baffled can and a flow-through can](docs/images/blast.png)

*Each panel is at its own time after the bullet leaves the barrel, so compare the shapes, not how far the waves have travelled.*

All pictures here are simulated: 9mm 147 gr subsonic from a 16 in barrel, on a flat cut through the bore. [docs/images/draw.py](docs/images/draw.py) draws them from the run files.

## Run it yourself

Anyone can run this solver, with any interface or none. There are four ways to do a full 3D run, and [the terminal app](#the-terminal-app) does C and D for you:

| | Good for | You need |
|---|---|---|
| [**A. Your own simulator on Modal**](#a-your-own-simulator-on-modal) | Most people, and every app | A [Modal](https://modal.com) account with a payment method |
| [**B. The command line**](#b-the-command-line) | Changing settings or the solver itself | The same, and this repo |
| [**C. Your own NVIDIA GPU**](#c-your-own-nvidia-gpu) | No cloud | CUDA 12.2 or newer and a GPU with fast 64-bit maths, such as an A100 or H100. On Linux, or on Windows as a first try |
| [**D. Your own Mac**](#d-your-own-mac) | Trying it for free, with patience | An Apple silicon Mac. Much slower than an H100 |

A and B rent a GPU by the second, so **runs cost real money**. In our tests on an H100, a baffled can took 45 minutes and $3.58, a flow-through can 139 minutes and $11.01, and the bare muzzle each is compared with 18 minutes and $1.45. Prices can change.

You also need [uv](https://docs.astral.sh/uv/). For B, C and D, clone this repo and run `uv sync` in it.

### The terminal app

Sets up a can, runs it on your own GPU, and plays the results in 3D, all in one terminal window. For a cloud GPU, it opens [GunCAD Bench](https://guncadbench.com/simulate) in your browser.

![The results of a baffled can in the terminal app: the can cut open with the hot gas in it, charts of the pressure, and the overall score](docs/images/tui-results.png)

**Use [Ghostty](https://ghostty.org) for the best graphics** on a Mac or Linux. It draws the 3D view and the score chart as sharp images, and so do Kitty, WezTerm and iTerm2. Other terminals, such as the Mac's own Terminal, show them as coloured blocks. Make the window large: the figures need 110 columns.

With [uv](https://docs.astral.sh/uv/) installed:

```sh
git clone https://github.com/jjjrmy/suppressor-sim
cd suppressor-sim
uv sync
uv run ssim tui
```

![The home screen, with two finished runs and the places a run can happen](docs/images/tui-home.png)

1. **Pick where it computes.** The Compute panel (`c`) shows your own GPU and CPU under Local, and builds the solver for them. If a tool is missing, it gives you the command to install it. GunCAD Bench, under Remote, opens in your browser.
2. **Start a run with `n`.** It asks where to run it, which can (an STL or STEP file, or a made-up can to try it out), the shot and the level of detail. Then it checks that the bullet clears the can. Esc goes back without losing your answers.
3. **Wait for it.** The can and a bare muzzle are both run, and a finished bare muzzle with the same settings is used again. `s` stops a run, and `r` goes on from its last checkpoint.
4. **Look at the results.** Press Enter on a finished run.

![The first step of a new run: where it should run](docs/images/tui-new-run.png)

**Runs stop when you close the window**, and up to 10 minutes of work is lost.

To open a results file directly, run `uv run ssim tui my-can.gcsim`, or press `o` on the home screen. A results file from GunCAD Bench opens the same way.

| In the results | |
|---|---|
| Space | Plays and pauses |
| Arrow keys, or drag | Turn the can |
| `+` and `-`, or scroll | Zoom |
| `f` | Pressure, temperature, speed and more |
| `b` | Switches between the can and the bare muzzle |
| `1` and `2` | The next chart on the left and on the right |
| `g` | Another way to draw the pictures, if they look wrong |
| `?` | Every key, and the credits |

**On Windows,** use Windows Terminal 1.22 or newer, or WezTerm. Both can show sharp images, and there is no Ghostty for Windows. Install git and uv in PowerShell, open a new window, and then run the commands above:

```powershell
winget install Git.Git
winget install astral-sh.uv
```

The Compute panel builds the solver for your CPU or NVIDIA card, and gives you the commands for what it needs: CMake, Microsoft's free build tools and, for a card, CUDA. That is several GB, and you don't need [WSL](https://learn.microsoft.com/windows/wsl/install). Turn off sleep before a long run.

**How far this was checked:** the CPU build passes short solver tests on a Windows machine, and stops and goes on there. Nobody has run a whole can on it yet. The NVIDIA build has only been compiled on Windows, never run. If it fails, use the app inside WSL, where it is the Linux version.

### A. Your own simulator on Modal

```sh
uvx --from https://github.com/jjjrmy/suppressor-sim/releases/download/v1.15.1/gcbench_simulate-1.15.1-py3-none-any.whl gcbench-simulate install
```

This signs you in to Modal, installs the compiled solver there and prints a private link. **Anyone with the link can start runs you pay for.** Your designs, results and bill stay in your account. [runner/README.md](runner/README.md) covers updating, changing the key and removing it.

Then connect something to it:

- **An app that supports it.** [GunCAD Bench](https://guncadbench.com/simulate) does, and the printed link opens it.
- **A script.** [contract/example.py](contract/example.py) starts a run, follows it and downloads the results:

  ```sh
  python3 contract/example.py 'https://…#gcs1.…' my-can.stl
  ```

  It asks before it spends anything. The caliber, barrel and cost limit are at the top of the file.
- **Your own app.** See [Build your own UI](#build-your-own-ui).

### B. The command line

Sign in once with `uv run modal token new`. Then run the can, and a bare muzzle to compare it with:

```sh
uv run ssim geometry prep my-can.stl --cartridge 9mm-luger --load 147-xtp-ultimate-max --barrel-thread 1/2x28 --out runs/geometry/my-can
uv run ssim geometry prep --cartridge 9mm-luger --load 147-xtp-ultimate-max --barrel-thread 1/2x28 --out runs/geometry/bare

for case in my-can bare; do
  uv run ssim run --modal runs/geometry/$case --name $case-147 --max-hours 2.5 --set amr.max_grid_iterations=100 -- \
    --mode bullet --handoff data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json --gap-cells 2 \
    --base 0.032 --jet-level 5 --near-level 4 --far-level 3
done

uv run ssim pack runs/my-can-147 runs/bare-147
```

The last command writes one `.gcsim` file with the results of both. [docs/modal.md](docs/modal.md) has every command, and [docs/geometry.md](docs/geometry.md) covers adapters and STEP files. For another load, `uv run ssim ballistics handoff --help` shows how to make the hand-off file.

### C. Your own NVIDIA GPU

Build the solver, run the can and a bare muzzle, and make the results file:

```sh
# 90 is an H100, 80 an A100
cmake -S solver -B solver/build-cuda -DAMReX_GPU_BACKEND=CUDA -DCMAKE_CUDA_ARCHITECTURES=90
cmake --build solver/build-cuda -j 8

uv run ssim geometry prep my-can.stl --cartridge 9mm-luger --load 147-xtp-ultimate-max --barrel-thread 1/2x28 --out runs/geometry/my-can
uv run ssim geometry prep --cartridge 9mm-luger --load 147-xtp-ultimate-max --barrel-thread 1/2x28 --out runs/geometry/bare

for case in my-can bare; do
  uv run ssim run --local solver/build-cuda/ssim_solver runs/geometry/$case --name $case-147 --set amr.max_grid_iterations=100 -- \
    --mode bullet --handoff data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json --gap-cells 2 \
    --base 0.032 --jet-level 5 --near-level 4 --far-level 3 || break
done

uv run ssim pack runs/my-can-147 runs/bare-147
```

The last command writes one `.gcsim` file, the same kind an app gets from Modal. The solver's own files are in `runs/my-can-147/out/`, listed in [solver/README.md](solver/README.md#run). Ctrl-C stops a run, and `uv run ssim run --local <solver> --resume <name>` goes on from its last checkpoint. We have only run the solver on rented GPUs, so expect to work some things out.

**On Windows,** [the terminal app](#the-terminal-app) does all of this for you. To build by hand, install the tools in PowerShell:

```powershell
winget install Kitware.CMake
winget install --force Microsoft.VisualStudio.2022.BuildTools --override "--passive --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended --add Microsoft.VisualStudio.Component.VC.Llvm.Clang --add Microsoft.VisualStudio.Component.VC.Llvm.ClangToolset"
winget install Nvidia.CUDA --version 12.9
```

CUDA is a large download. On our test machine, which has no NVIDIA card, its installer never finished through `winget`. If that happens to you, get [CUDA 12.9 from NVIDIA](https://developer.nvidia.com/cuda-toolkit-archive) instead.

Then open **x64 Native Tools Command Prompt for VS 2022** from the Start menu, go to the `suppressor-sim` folder and build. This has only been compiled on Windows, never run:

```bat
cmake -S solver -B solver/build-cuda -G Ninja -DCMAKE_BUILD_TYPE=Release -DAMReX_GPU_BACKEND=CUDA -DCMAKE_CUDA_ARCHITECTURES=90
cmake --build solver/build-cuda -j 8
```

The solver is then `solver/build-cuda/ssim_solver.exe`. The commands above with `for` need Git Bash, which comes with git.

**Without an NVIDIA card,** the solver also runs on the CPU, much slower. Build it with one of these, and use `solver/build/ssim_solver` (`.exe` on Windows) in the commands above:

```sh
# Linux
cmake -S solver -B solver/build && cmake --build solver/build -j 8

# Windows, in any window. It needs no CUDA
cmake -S solver -B solver/build -G "Visual Studio 17 2022" -T ClangCL
cmake --build solver/build --config Release -j 8
```

### D. Your own Mac

An Apple silicon Mac can run the solver on its own GPU through Metal. It is free and needs no cloud, but it is slow.

**Know this first:**

- **How it was checked:** all 32 solver tests pass on an M2 Max. The longest run compared so far covers a can's first millisecond, and matches the CPU closely. [solver/VALIDATION.md](solver/VALIDATION.md#single-precision-and-metal) has the figures.
- **A full run takes many hours.** A can that takes an H100 50 minutes takes an M2 Max about 9 hours. Then comes the bare muzzle, which is quicker and can be used again for other cans with the same shot. An M4 Pro is about 1.5 times as fast as an M2 Max.
- **It computes in single precision,** because Metal has no double. Compare a can only with a bare muzzle run on the same build.

**1. Install the tools.** You need Xcode's command line tools (`xcode-select --install`) and [Homebrew](https://brew.sh). Then, in your clone of this repo:

```sh
brew install uv cmake adaptivecpp
uv sync
```

**2. Build the solver:**

```sh
cmake -S solver -B solver/build-metal -DAMReX_GPU_BACKEND=SYCL -DCMAKE_CXX_COMPILER=$(which acpp)
cmake --build solver/build-metal -j 8
```

**3. Check that it works.** This is one short test. The first start is slow, because the Mac compiles the GPU code then:

```sh
SSIM_SINGLE=1 SSIM_SOLVER=solver/build-metal/ssim_solver uv run python solver/tests/run_tests.py sod
```

**4. Run your can and a bare muzzle,** then make the results file:

```sh
uv run ssim geometry prep my-can.stl --cartridge 9mm-luger --load 147-xtp-ultimate-max --barrel-thread 1/2x28 --out runs/geometry/my-can
uv run ssim geometry prep --cartridge 9mm-luger --load 147-xtp-ultimate-max --barrel-thread 1/2x28 --out runs/geometry/bare

for case in my-can bare; do
  uv run ssim run --local solver/build-metal/ssim_solver runs/geometry/$case --name $case-147 --set amr.max_grid_iterations=100 -- \
    --mode bullet --handoff data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json --gap-cells 2 \
    --base 0.032 --jet-level 5 --near-level 4 --far-level 3 || break
done

uv run ssim pack runs/my-can-147 runs/bare-147
```

The last command writes one `.gcsim` file, the same kind an app gets from Modal. [GunCAD Bench](https://guncadbench.com/simulate) can open it.

- **Progress:** the command prints the time reached every minute or so. The Mac stays awake while it runs, but keep a laptop open and plugged in.
- **Stopping:** Ctrl-C stops a run. To go on from its last checkpoint, saved every 10 minutes:

  ```sh
  uv run ssim run --local solver/build-metal/ssim_solver --resume my-can-147
  ```

- **Never start a second run beside the first.** The GPU shares the Mac's memory, and running out of it has frozen the desktop.

If you finish a whole can, please [tell us](https://github.com/jjjrmy/suppressor-sim/issues) which Mac you used and how long it took.

### Without a GPU: the instant estimate

Free, and needs no cloud account. It is a rough chamber model, not a 3D run. It also needs Node.js 22 or newer.

```sh
uv run ssim geometry plain --out runs/plain    # a made-up can to try it on
uv run ssim rom runs/plain --cartridge 9mm-luger --load 147-xtp-ultimate-max
```

If you measured your muzzle velocity, add it with `--velocity-fps 1080`. [docs/rom.md](docs/rom.md) says how far to trust the estimate.

**On Windows,** install what it needs in PowerShell, open a new window, and then run the two commands above in the `suppressor-sim` folder:

```powershell
winget install Git.Git
winget install astral-sh.uv
winget install OpenJS.NodeJS.LTS
# in a new window
git clone https://github.com/jjjrmy/suppressor-sim
cd suppressor-sim
uv sync
```

`uv run ssim --help` lists every command.

## Build your own UI

A website, a desktop or phone app, or a script can use a simulator installed the [first way](#a-your-own-simulator-on-modal). Your app talks to it over HTTPS and needs none of this repo's code. The simulator runs in each user's own Modal account, so you host nothing and pay for no GPUs.

1. **Ask the user for their link.** The part after `#` is `gcs1.` and then base64url JSON: `{"a": "<address>", "k": "<key>"}`. Treat the key like a password: keep it out of logs and off your server.
2. **Send the key with every request,** as `Authorization: Bearer <key>`. Browsers can call it from any site.
3. **Check `GET /version`.** Its `contract` has to match the one in [contract/version.json](contract/version.json) that you built against.
4. **Fill your menus from [contract/data.json](contract/data.json):** calibers and loads, threads, adapters, materials, prices and limits.
5. **Start a run,** then ask `GET /library` how it is going every 20 seconds or so.
6. **Show the results** from the `.gcsim` file. It is a zip of JSON files and the can's STL, described in [docs/gcsim-format.md](docs/gcsim-format.md).

[contract/example.py](contract/example.py) does the connecting, starting, following and downloading in about 70 lines.

### Requests

| Request | What it does |
|---|---|
| `GET /version` | `contract`, `runner` (the installer's version), `solver` (its commit) and `solver_version`, the number in [contract/version.json](contract/version.json) |
| `GET /library` | `runs`, newest first, and `readings` |
| `POST /library/runs` | Starts a run and answers `{"id"}`. **This spends the user's money** |
| `POST /library/estimate` | What a run would take with each size of [port cells](#port-cells). Starts nothing |
| `GET /library/<id>/file` | The `.gcsim` of a saved run. Takes range requests. A run from before files held a [score](docs/gcsim-format.md#score) gets one added to the copy that is sent |
| `GET /library/<id>/can`, `/mount`, `/setup` | The can's STL, an uploaded adapter's STL and your `app` object, while the run goes |
| `GET /library/<id>/live`, `/live/<n>` | The [flow so far](docs/live-frames.md) while the run goes: the list of frames, and one frame |
| `GET /library/<id>/report` | Why a [failed run](#when-a-run-fails) failed, without the can. Simulators before this don't have it |
| `POST /library/<id>/cancel` | Stops a run |
| `POST /library/<id>/resume` | Goes on with a `stopped` run: `{"hours": 1}` |
| `PUT /library/<id>/share` | Shares a saved run. The body is a [shared copy](docs/gcsim-format.md#shared-copies) your app makes. Answers `{"token", "address", "at", "size"}`, which `GET /library` also gives as the run's `share`. Sharing again ends the old token |
| `DELETE /library/<id>/share` | Stops sharing it and deletes the copy |
| `GET /shared/<token>` | The shared copy. The only request that needs no key |
| `DELETE /library/<id>` | Deletes an ended run, its file and its shared copy |
| `PUT /library/files` | Adds a `.gcsim` file, sent as the body |
| `POST /library/<id>/readings` | Saves sound-meter readings: `{"place": "m1", "weight": "A", "what": "can", "shots": [131.2], "note": ""}`. `place` is `m1` (1 m) or `ear`, `weight` is `A` or `Z`, `what` is `can` or `bare` |
| `DELETE /library/readings/<id>` | Deletes a reading |

Errors come back as `{"error": "<what to tell the user>"}` with status 400, 401, 404, 413 or 500. The first request after a quiet minute takes longer, because Modal has to start a container.

### Starting a run

The body is one line of JSON, a newline, then the bytes of the can's STL (60 MB at most):

```json
{
  "setup": {
    "name": "my-can", "cal": "9mm", "load": "147 gr subsonic", "barrel": 16, "thread": "1/2x28", "threadLen": 12.7,
    "unit": "mm", "axis": "z", "flip": false, "mount": null, "material": "ti64_lpbf",
    "gpu": "H100", "hours": 1.5, "max_usd": 8
  },
  "facts": {
    "name": "my-can", "gpu": "H100",
    "setup": {"cal": "9mm", "load": "147 gr subsonic", "barrel": 16, "thread": "1/2x28", "mount": "Direct thread", "built_in": true}
  },
  "app": {}
}
```

It is spread out here to be readable. Send it without line breaks.

**`setup`** is what gets simulated:

| Field | Meaning |
|---|---|
| `cal`, `load`, `thread`, `gpu`, `material` | From `data.json`. `material` can be left out |
| `barrel`, `threadLen` | Barrel length in **inches**, and its thread length in **mm** |
| `unit`, `axis`, `flip` | The STL's unit (`mm`, `in` or `m`) and which axis the bore is on. `flip` is `true` when the end that screws on is the high end of that axis |
| `mount` | `null` when the barrel screws straight into the can. Otherwise a library adapter's ID (the part before the `:` in `data.json`), `generic:<barrel thread>:<can thread>`, or [the user's own](#an-adapter-of-the-users-own) |
| `port_mm` | Optional: 1, 0.5, 0.25 or 0.125, the size of the [cells in the can's side ports](#port-cells). Leaving it out is the same as 1 |
| `hours` | Time limit for the can's run, 0.5 to 3, or to 16 with `port_mm` under 1. A run that hits it is `stopped` and can be resumed |
| `max_usd` | Optional, at least 6: the most the can's run and its bare run may cost together at the prices in `data.json`. Resuming can cost more |
| `tilt`, `runout` | Optional, 0 to 10: bullet tilt in degrees, and how far off centre the can's front sits in mm. Only for the clearance check |

**`facts`** is what the history shows. **`app`** is any object of yours, handed back by `/setup` so another device can show the run while it goes.

### Port cells

The can has 1 mm cells, which is coarse for a narrow port in its side. `port_mm` makes them smaller there, and the run takes longer. Ask what it costs first: `POST /library/estimate` takes the same body as starting a run. `facts` and `app` can be left out, and so can `hours` and `max_usd` in the setup. It uses no GPU and can take a minute or two:

```json
{
  "gpu": "H100", "suggested_port_mm": 0.5, "why": "Ports in 2 places along the can, …",
  "bare": {"needed": true, "hours": 0.32, "hours_range": [0.24, 0.41], "usd": 1.51, "usd_range": [1.13, 1.96]},
  "values": [
    {"port_mm": 0.5, "cells": 11708416, "steps": 68277, "hours": 1.12, "hours_range": [0.84, 1.51], "usd": 5.3, "usd_range": [3.98, 7.16],
     "gpu_memory_gb": 10.0, "fits_gpu": true, "fits_time": true, "measured": true, "refused": null, "limits": {"hours": 1.75, "max_usd": 15},
     "grid": [{"cell_mm": 1, "boxes_mm": [[-32, -32, -8, 32, 32, 56]]}, {"cell_mm": 0.5, "boxes_mm": [[-24, -24, 48, 24, 24, 64]]}]}
  ],
  "ports": [{"kind": "opening", "count": 6, "width_mm": 6.0, "z_from_mm": 53.7, "z_to_mm": 60.4, "r_from_mm": 17.2, "r_to_mm": 20.0}]
}
```

- `values` has one entry for each size in `port_cells` of `data.json`. Its costs are for the can's run alone; add `bare` when it is `needed`.
- `refused` is what starting would say with these `hours` and `max_usd`, or `null`. A refused run ends as `failed` before it uses a GPU.
- `limits` are an `hours` and a `max_usd` that leave room for the top of the range, up to the most a run may have.
- `measured` is `false` where no run with cells that fine has been made, so the range is a guess.
- `grid` is where the cells are, to draw before a run. Each box is `[x0, y0, z0, x1, y1, z1]` in mm, on the solver's [axes](#axes-in-an-estimate), and its cells start at its corner. Where boxes overlap, the finest one counts. Sizes above the can's 1 mm are left out, and so are the cells around the bullet, which go away once it has left.
- `grid_bullet` is the same for the time the bullet is in the can, so it also has the finer cells where the bullet passes close to a wall, such as the baffle bores. It is optional: simulators before 1.14.0 don't send it.
- `why` is a sentence to show. The suggestion is a rule of thumb, and never finer than 0.5 mm. Finer cells can still be picked. A can without side ports gets 1, because the setting does nothing for it.

#### Axes in an estimate

`grid` and `ports` have the bore on z, +z toward the exit, and z = 0 at the can's own rear face. An adapter that sticks out behind the can is below 0. A `.gcsim` file has its z = 0 at the rear of the adapter instead, so there every z is larger by that much.

x and y come from your STL like this:

| Bore on | `flip` | x, y in the estimate |
|---|---|---|
| z | no | x, y of the STL |
| z | yes | x, −y |
| y | no | x, −z |
| y | yes | x, z |
| x | no | y, z |
| x | yes | y, −z |

They are measured from the bore, not from the STL's own zero.

An installed simulator from before this answers 405, and ignores `port_mm` when it starts a run. Only offer the setting where the estimate works.

### Following it

Each run in `GET /library` has a `state`:

| State | Meaning |
|---|---|
| `preparing`, `queued`, `running`, `waiting`, `packing`, `ready` | Under way. `live` can have `t_ms` of `stop_ms` simulated, and `cost_usd` so far, and `frames` says how much of the [flow](docs/live-frames.md) can be drawn already |
| `saved` | Done, and its file can be downloaded. `dB` is the headline figure |
| `stopped` | Ran out of time. It can be resumed. An update with a new solver cancels it |
| `failed`, `cancelled` | Ended. `reason` says why. `"report": true` means there is a [report](#when-a-run-fails) |

A run's `solver_version` is the solver it was made with. For a saved run it is the older of the can's and the bare run's. When it is lower than the one in `GET /version`, running the same setup again can give different figures. Neither field is there on an older simulator, or on a run that ended before its version was kept.

Runs go on without your app. The simulator moves a finished run into the history the next time something asks for `/library`.

### When a run fails

When the solver itself gives up, the simulator keeps two things, and a failed run can't be resumed from either:

- **A report,** until the run is deleted. `GET /library/<id>/report` gives it as JSON: the `reason`, the run's `setup`, the solver's settings (`inputs`), `solver_version`, `solver_commit`, `gpu`, and the last lines of the solver's `log`. If the numbers blew up, `cells` lists the first bad cells and their neighbours. `bare` is `true` when it was the bare muzzle's run that failed. The STL, the run's name, the adapter's name and the settings that follow the can's shape are left out. Lengths along the barrel and the place of the failure are in it, so let the user read it before they send it to anyone.
- **Its last save,** in the user's own Modal volume, with the can's STL. It is there to find the cause with. Only the newest failed run has one, for 14 days or until the run is deleted. `save` in the report has its `path` on the volume and the time it is kept `until`, or is `null`. An old one is deleted the next time something asks for `/library`.

### An adapter of the user's own

Put its STL straight after the can's in the body, and its length in bytes in `mount_bytes`, beside `setup`. The STL is binary, in mm, with the bore on z, +z toward the exit and z = 0 on the face the barrel's shoulder rests on. `setup.mount` is then an object:

```json
{
  "name": "My adapter", "registers_on": "shoulder", "barrel_thread": "1/2x28", "can_thread": "1-3/8x24",
  "dimensions": {"barrel_thread_depth_mm": 16, "seat_offset_mm": 5, "can_thread_length_mm": 11, "flange_od_mm": 38, "bore_mm": 11}
}
```

[src/ssim/geometry/fields.py](src/ssim/geometry/fields.py) lists every dimension with its limits.

### What to know before you ship

- **Licence:** everything in [`contract/`](contract/) is MIT, so any app can use it, open or closed. The rest is AGPL. An app that only sends requests to a user's simulator is a separate program, which is how GunCAD Bench works. If you hand out a changed solver, or let people use one over a network, you have to share its source. This is a summary, not legal advice.
- **What stays the same:** `contract` goes up when something here changes meaning or goes away. New fields can appear at any time, so ignore the ones you don't know.
- **Say what the figures are:** nothing has been checked against a measured suppressor. See [What to trust](#what-to-trust).
- **Show the cost first.** Say what a run can cost before it starts, and offer `max_usd`.

## How it works

```mermaid
flowchart LR
    L["Cartridge and powder"] --> B["Barrel model"]
    C["Can STL or STEP"] --> G["Geometry check,<br/>mount and barrel added"]
    B --> H["Gas state and<br/>bullet motion"]
    H --> S["3D flow solver<br/>on a GPU"]
    G --> S
    S --> P["Sound, heat<br/>and strength"]
    P --> R["One .gcsim file"]
    S --> R
```

1. **The barrel model burns the powder.** It is a fast calculation, fitted to published velocity and pressure data. It covers the shot from ignition until the bullet's base is 50 mm from the muzzle.
2. **The 3D solver takes over.** It starts from the barrel model's gas and bullet speed. In the barrel the bullet follows the barrel model's path. Once it is out, the gas pushes it.
3. **The grid follows the detail.** Space is divided into cubes, and each step works out the mass, momentum and energy passing between neighbours. Cells are 1 mm in the can, 0.25 mm in the baffle bores while the bullet passes, and much larger in the open air.
4. **Post-processing turns the flow into answers.** Pressure and velocity recorded on a surface around the can give the sound farther away. Heat into the walls gives the can's temperature over a string of shots.

![The grid around the can, and a close-up of the bullet in a baffle bore](docs/images/mesh.png)

*The solver's own grid. On the right: 1 mm, 0.5 mm and 0.25 mm cells around the bullet as it passes a baffle.*

<details>
<summary><b>The physics, for CFD readers</b></summary>

| Part | Method |
|---|---|
| Equations | 3D compressible flow, finite volume, 64-bit |
| Shocks | HLLC flux with MUSCL-Hancock, HLL in strong shocks so they stay flat; drops to first order where the gas approaches vacuum |
| Gas | Noble-Abel propellant gas mixed with ideal-gas air |
| Jet mixing | k-epsilon with Sarkar's compressibility and Abdol-Hamid's hot-jet corrections |
| Walls and bullet | Conservative cut cells, with state redistribution for small cells |
| Friction and heat | Smooth-wall laws from Spalding, van Driest and Kader; walls stay at a set temperature |
| Rifling | Bullet spin, plus an estimated drag on the gas. The grooves are too shallow for the grid |
| Far sound | Ffowcs Williams-Hawkings |
| Barrel | Lumped model after the US Army's IBHVG2 |

Details are in [solver/README.md](solver/README.md), and sources in [THIRD_PARTY.md](THIRD_PARTY.md).
</details>

## The hard parts

**The bullet moves through a fixed grid.** If cells simply switch between solid and gas, gas appears or vanishes at every switch and makes false pressure spikes. Here each cell keeps track of how much of it is open. The open part changes smoothly, and the gas the bullet pushes aside is accounted for.

![A moving bullet base drawn as stair steps and as cut cells](docs/report/fig-moving-cells.svg)

**The gap is tiny.** In the can pictured, about 0.6 mm separates the bullet from each baffle bore. That gap sets how much gas gets ahead of the bullet, so its area has to be right even though it is only two or three cells wide.

![The gap between bullet and bore at 0.25 mm cells](docs/report/fig-gap-cells.svg)

**The gas ranges from barrel pressure to near vacuum.** Behind the jet's shocks, density can fall so low that ordinary schemes give negative pressure. The solver switches to a more careful scheme in those cells.

**Mixing decides how loud the can is.** With no turbulence model, the jet's mixing depended on cell size and so did the blast figures, both in OpenFOAM and in our own solver. That is why this one has a turbulence model, tested against published jet measurements.

## Why AMReX

[AMReX](https://github.com/AMReX-Codes/amrex) is an open-source C++ framework for grids that are fine only where needed. **It is not a ready-made CFD program**, and that is the point: no open code we found could slide a bullet through a baffle bore while conserving the gas, so that part had to be written either way.

| AMReX provides | We wrote |
|---|---|
| Grid blocks at many cell sizes, and the exchange between them | The flow solver, gas model and turbulence model |
| The same C++ on a CPU or an NVIDIA GPU | Cut cells for the can and the moving bullet |
| Memory and parallel work | Wall friction, heat, spin and rifling drag |
| A permissive licence (BSD-3) | The barrel model, recording and post-processing |

AMReX has cut cells too, but builds them once, at the start of a run. Ours have to change on every step.

### Why not OpenFOAM

OpenFOAM is where this project started. Our first runs used `rhoCentralFoam` without a bullet, and we kept them as a cross-check. It is a proven, general tool. The trouble was this one job:

- **Its shock solver and its best-suited moving mesh don't go together.** Overset meshes, where a bullet carries its own grid, are the natural fit. The compressible solver that supports them, `overRhoPimpleDyMFoam`, is pressure-based. `rhoCentralFoam` is the density-based one made for shocks, and it isn't on the overset list.
- **The other route is awkward here.** `rhoCentralFoam` does support moving meshes, and there is a tutorial with a piston in a tube. A bullet passing a row of baffles would need cells added, removed and slid past each other at every bore. We found no documented case like it.
- **We saw no useful GPU path.** The add-ons we looked at speed up the pressure solve, which `rhoCentralFoam` doesn't have.

For flow through a can without a bullet, OpenFOAM is still a reasonable choice.

### The other options

| Option | Why not |
|---|---|
| **MFC** | Fast on GPUs and has moving bodies, but its ghost-cell method doesn't conserve gas at a moving wall by itself. It now has a correction, published for a 2D body at Mach 0.3. A fix at the source is [still open](https://github.com/MFlowCode/MFC/issues/1636) |
| **blastFoam** | Built for blasts, on top of OpenFOAM. Its moving mesh stretches, which doesn't suit a body crossing narrow gaps. No GPU |
| **PeleC** | Also built on AMReX, with cut cells, but its walls don't move |
| **JAX-Fluids, PyFR** | GPU research codes. Our case would have needed much of the same new work |
| **WaterLily, Trixi** (Julia) | WaterLily has moving bodies but only incompressible flow. Trixi has compressible flow but no cut cells on a GPU |
| **STAR-CCM+, Fluent, CONVERGE** | Can do this. Licences are by quote, none runs on macOS, and we couldn't change or share the code |
| **ONERA CEDRE** | Closest published work, on a 40 mm gun. Not available to the public |

This is from our survey in December 2026, not a benchmark. We didn't run every code listed. The [report](docs/report/report.md) has the longer version.

### What it cost us

- **More of the code is ours to prove.** OpenFOAM has decades of users. This solver has its own tests and few eyes on it.
- **Apple GPUs are slower.** Runs normally go to a rented NVIDIA H100. [Another build](#d-your-own-mac) runs on Apple silicon through Metal, in single precision, and takes about 10 times as long.
- **It does one job.** The bullet moves only along the bore, and the solver isn't meant for general CFD.

## What to trust

**Nothing here has been checked against a measured suppressor.** Compare cans run with the same settings. Don't read the dB as sound-meter figures.

- **Tested:** shock tubes, moving pistons, narrow gaps, pipe friction and heat, and free jets against published measurements. With a similar flux scheme and no turbulence model, bare-muzzle blast peaks came within 15% of OpenFOAM's.
- **Grid:** the check used two cell sizes. That shows the answer moves little, not that it has settled.
- **Left out:** bullet tilt and baffle strikes, powder still burning after the hand-off, flash, and most of the air the bullet pushes ahead of it in the barrel.
- **Loads:** data covers 9mm, .300 BLK, .22 LR, 5.56/.223, .32 ACP, .45 ACP, .40 S&W and 10mm.

Every check and known limit is in [solver/VALIDATION.md](solver/VALIDATION.md).

## Layout

| Path | Contents |
|---|---|
| `solver/` | The 3D solver in C++, its tests and [how it was checked](solver/VALIDATION.md) |
| `src/ssim/` | The `ssim` command and everything in Python: `geometry`, `ballistics`, `acoustics`, `thermal`, `results`, `cloud` and the terminal interface in `tui` |
| `runner/` | The download that sets the solver up in someone's own Modal account ([how it is released](runner/RELEASING.md)) |
| `contract/` | What an app needs to work with the solver, and [an example](contract/example.py) |
| `rom/` | Source of the instant estimate |
| `data/` | Cartridges, powders, threads, mounts and hand-offs |
| `reference/` | Published jet data and earlier OpenFOAM results |
| `docs/` | One page per part, the [report](docs/report/report.md) on the method, and the [references](docs/references.md) |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for reporting problems and making changes, and [AGENTS.md](AGENTS.md) for coding agents.

### Help wanted

Nobody is working on these. Open an issue before you start, so we can agree on the approach.

- **Gas burning after it leaves the barrel (flash and afterburn).** Propellant gas still holds fuel, mostly carbon monoxide and hydrogen, and can burn once it mixes with hot enough air. The solver mixes the two but never burns them, so it misses that heat, pressure and flash. It would need:
  - what is left to burn for each powder, from a published source
  - a rule for when it lights and how fast it burns, working with the k-epsilon turbulence in [Turbulence.H](solver/src/Turbulence.H), and its heat added to the gas in [Eos.H](solver/src/Eos.H) and [Solver.cpp](solver/src/Solver.cpp)
  - checks against a chemistry code such as [Cantera](https://cantera.org), and against published muzzle flash or blast measurements
  - a switch that is off by default, with results unchanged when it is off

## Credits and references

- **Bad Idea Labs `physics-core`** by [Cameron Sutcliff](https://www.cameronsutcliff.com/): the instant estimate is adapted from its chamber model.
- **[AMReX](https://github.com/AMReX-Codes/amrex)**: the grid, refinement and GPU framework the 3D solver is built on.
- **IBHVG2**, from the US Army's research laboratories: the barrel model follows its published method.
- **NASA's [Turbulence Modeling Resource](https://tmbwg.github.io/turbmodels/)**: the jet measurements the solver is tested against.
- **SAAMI, Shooters World, PIBS, Gordon's Reloading Tool, JBM Ballistics and Ballistics by the Inch**: cartridge, powder and velocity data.

### Contributors

- **[@jjjrmy](https://github.com/jjjrmy)** made suppressor-sim.
- **[@jackedtechbro](https://github.com/jackedtechbro)** added the Apple GPU build and the automatic tests.
- **[@mtullos86-coder](https://github.com/mtullos86-coder)** added the .22 LR load.

Code and data are credited in full in [THIRD_PARTY.md](THIRD_PARTY.md), and the papers are in [docs/references.md](docs/references.md). None of these projects endorses this one.

## Licence

Copyright 2026 The suppressor-sim authors. **[GNU AGPL 3.0 or later](LICENSE)**, with a [permission for NVIDIA's CUDA libraries](LICENSE-EXCEPTION.md): you may use, change and share it, but if you hand out a version, or let people use a changed one over a network, you must give them its full source under the same licence.

One part differs: [`contract/`](contract/) is under the [MIT licence](contract/LICENSE), so any program can work with the solver.

It comes with no warranty. Don't use its results to decide whether something is safe to build or fire.

---

<div align="center">

Sponsored by

<a href="https://guncadbench.com/"><img src="docs/images/sponsors/guncad-bench.png" alt="GunCAD Bench. Design. Build. Simulate." width="100%"></a>

in conjunction with

<a href="https://infolink.tech/inflk"><img src="docs/images/sponsors/inflk.png" alt="INFLK, the defense systems division of InfoLink Technology Group" width="100%"></a>

Compute partner

<a href="https://rend.ai/"><img src="docs/images/sponsors/rend.png" alt="Rend. Say the word. Rend makes it." width="100%"></a>

</div>
