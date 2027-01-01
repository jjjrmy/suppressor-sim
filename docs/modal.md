# Running on Modal

`ssim run --modal` runs a solver case on a rented GPU and brings the results back to `runs/<name>/`.

## Setup

Sign in once with `uv run modal token new`, which opens Modal in your browser. Or set `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET` in the environment (Modal: Settings, API Tokens), and keep them out of files.

## Run a case

```sh
# From a folder `ssim geometry prep` wrote. Options after -- go to solver/tools/make_case.py.
ssim run --modal runs/my-can --name my-can-147 --gpu h100 --max-hours 6 -- \
  --mode bullet --handoff data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json --gap-cells 2

# From a finished solver input file, with its grid unchanged.
ssim run --modal solver/runs/g3-bare.inputs --name g3-bare
```

| Command | What it does |
|---|---|
| `ssim run --modal ... --detach` | Starts the run and returns. Without `--detach` it waits, and Ctrl-C leaves the run going |
| `ssim fetch <name>` | Waits for a run and downloads its results; `--now` takes what there is, `--fields no` skips the 3D output |
| `ssim run --modal --resume <name>` | Continues a stopped run from its checkpoint, on either GPU |
| `ssim stop <name>` | Cancels a run. It can be resumed from its last checkpoint until `ssim runs` has listed it |
| `ssim runs` | Pending runs on Modal and the finished runs in the local folder. `--json` is for other programs |
| `ssim runs pull <id>` | Downloads a finished run's `.gcsim` into the folder, checks it, then deletes the run from Modal |
| `ssim runs cancel <id>` | Same as `ssim stop`, by run id or name |
| `ssim runs discard <id>` | Deletes an ended run from Modal without keeping it |
| `ssim runs confirm <id> <sha256>` | Says the `.gcsim` is on this machine, so Modal can delete the run. For files downloaded another way |
| `ssim spend` | Estimated spend, and what is still running |
| `ssim pack <can run> <bare run>` | Writes a [`.gcsim` file](gcsim-format.md). Both runs must reach 5 ms after the bullet leaves the barrel |

`--max-hours` (default 6, at most 23.5) stops the run with a checkpoint. 

Each solver version gets its own app on Modal. Once a run is collected and no other is going, those apps are removed; the next run makes a new one.

**Spending:** nothing stops runs at a total. `ssim spend` shows the total so far: the ledger or Modal's metered cost before credits, whichever is higher. The most a run can cost is `--max-hours` plus 15 minutes. If Modal has to start a run again, it only gets the time that is left, and `ssim run` or `ssim fetch` stops a run that goes past its limit. What ends a run that never gets going is under [If a run doesn't start](#if-a-run-doesnt-start).

## Time and cost

Measured on an H100, 9mm 147 gr, 16 in barrel, 7.5 ms, 1 mm cells in the can, 9 to 11 million cells:

| Run | No bullet | With the bullet |
|---|---|---|
| Bare muzzle | 15 min, $1.19 | 18 min, $1.45 |
| A baffled can | 30 min, $2.37 | 45 min, $3.58 |
| A flow-through can | 86 min, $6.78 | 139 min, $11.01 |

The H100 does 2.0 to 2.9e8 cell-steps/s and the 80 GB A100 about 2.0e8, for about the same cost per run. Modal's own figure is about 3% higher. All of this was measured before the solver followed outside air, which takes a ninth value per cell. Expect somewhat more time and GPU memory; how much hasn't been measured. Use these settings, the same for the can and its bare run:

```sh
ssim run --modal runs/my-can --name my-run --max-hours 2.5 --set amr.max_grid_iterations=100 -- \
  --mode bullet --handoff data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json --gap-cells 2 \
  --base 0.032 --jet-level 5 --near-level 4 --far-level 3
```

On a later solver version the same three runs with the bullet took 18, 34 and 37 minutes. A can with ports in its side took 30 minutes for 7 ms. The [estimate](#what-a-run-will-take) is fitted to these.

For no bullet, use `--mode kit` and leave out `--handoff` and `--gap-cells`. Without `amr.max_grid_iterations`, older solver versions can leave part of the barrel on a coarse grid, and gas leaks through its wall.

### Finer cells in side ports

A narrow port is only two or three 1 mm cells wide, and that can hide what flows through it. `--port-mm 0.5`, `0.25` or `0.125` after the `--` puts finer cells in the can's [ports](geometry.md#ports) and in the sleeves behind them. The default, 1, changes nothing. The run still pairs with the ordinary bare run.

This was tried on one can, with 0.5 mm cells in a zone placed by hand: the air drawn in through its front ports between 3 and 5 ms went from 0.5 to 1.2 cm³. A run with 0.25 mm cells in the zones the program places itself went to 4.7 ms. By then both had drawn in the same 30 mg of outside air, and from 4 ms on their front ports took in about as much, 0.4 and 0.5 cm³. The finer one had more small swirls in the front ports while gas was still pouring out of them, between 0.5 and 2 ms: 1.8 cm³ went back in against 0.4, beside more than 30 going out. So 0.5 mm was fine enough for the outside air on that can. Nothing has been run with 0.125 mm.

### What a run will take

```sh
ssim estimate runs/my-can --set amr.max_grid_iterations=100 -- \
  --mode bullet --handoff data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json --gap-cells 2 \
  --base 0.032 --jet-level 5 --near-level 4 --far-level 3
```

It prints the ports it found, and for each `--port-mm` the cells, steps, hours, dollars and GPU memory. It starts nothing and uses no GPU.

- **Cells** come from making the same grid the solver will. They matched the solver's own logs exactly in nine runs.
- **Steps** follow the smallest cells. While the bullet is in the can those are the 0.25 mm ones beside it, and after that the port cells.
- **Time and memory** are fitted to finished runs on an H100, and came within 10% of six of them. Those are the runs it was fitted to, so expect more on another can. The A100 is taken as 1.4 times slower. Runs with 0.25 and 0.125 mm have a much wider range, because only one run with 0.25 mm has been made, 8% slower than its estimate.
- **The suggestion** is a rule of thumb: 4 cells across the narrowest opening, or 6 when there are ports in three or more places along the can. It never suggests finer than 0.5 mm, because 0.25 mm drew in the same outside air for about three times the price. Finer cells can still be picked.

`ssim run` refuses port cells that wouldn't fit the GPU or finish within `--max-hours`. Runs from an app may take 3 hours, or 16 with finer port cells. One that hits its limit stops with a checkpoint and can go on.

## Run history

This is about runs started from the command line. Runs started from an app are kept by the service in `src/ssim/cloud/`, and `ssim runs` leaves them to it.

The history is a folder of `.gcsim` files on this machine: `~/SilentLab/runs`, or the folder in `SILENTLAB_RUNS`. `ssim runs` reads each file's manifest, so there is no index to keep in step. Modal holds only what isn't confirmed on this machine yet.

1. When a can run finishes, its container packs the `.gcsim` with a matching bare run. That is the newest finished one on Modal with the same load, barrel, bullet or no bullet, and grid outside the can. A run from GunCAD Bench also needs the same physics and solver version. If there is none, the run waits and is packed when one finishes. The command line never starts a bare run for you. GunCAD Bench does.
2. `ssim run` or `ssim runs pull` downloads the file into the folder.
3. Once a file with the same `run_id` and `content_sha256` is in the folder, everything Modal holds for that run is deleted: the `.gcsim`, 3D output, probes and checkpoint. `ssim runs` also does this for a file that got there another way.

Until step 3 the run stays on Modal and can be downloaded again. `ssim runs pull` brings only the `.gcsim`. Use `ssim fetch` first if you want the raw output too.

- **States:** `queued`, `running`, `packing`, `ready`, `waiting` (needs a bare run), `unpacked` (couldn't be packed, with the reason), `stopped` (hit `--max-hours`, can be resumed), `failed`, `cancelled`. Each unconfirmed run is one small file in `_pending/` on the volume.
- **Failed and cancelled runs** are deleted once `ssim runs` has listed them with the reason. If the solver itself gave up after its first checkpoint, a copy of that checkpoint stays in `_failed/<run id>` on the volume, with the case, the log and the CSVs. Only the newest failed run has one. `ssim runs` lists it and deletes it after 14 days, and `ssim runs discard <id>` deletes it at once. `waiting`, `unpacked` and `stopped` runs stay until you discard them.
- **Bare runs stay cached on Modal**, because later can runs are paired with them. They are shared inputs, not results.
- **Runs without a `run_id`** in `run.json`, from before this, are never deleted automatically.

### Shared runs

This is for runs started from an app. `PUT /library/<id>/share` stores a [shared copy](gcsim-format.md#shared-copies) in the run's folder on the volume and gives back a random token. `GET /shared/<token>` serves that copy without the key, and nothing else.

- Nothing is shared until an app asks for it.
- A share ends when the app turns it off, when the run is shared again or deleted, and when its results file is replaced. Copies people already downloaded stay with them.
- Each download starts the small web container and counts toward the account's Modal bill. It never starts a GPU.
- The address holds the Modal workspace's name. An app that wants to keep that private has to put something of its own in between.

### What a `.gcsim` takes from the run

- **Front figure:** the probe `r150_front`, 150 mm ahead of the exit and 30 mm off the bullet's path. Runs from before it existed fall back to `r150_a0`, which the bullet flies through; `solver.front_probe` says which was used. The can run and its bare run both need the new probe, so bare runs from before it have to be run again once.
- **Cartridge and load:** from the hand-off, or from `case.cartridge` and `case.load` in the inputs. The no-bullet start is always the 9mm 147 gr kit gas.
- **Barrel thread and can name:** `mount.barrel_thread` and `source.file` in `geometry.json`, which `ssim geometry prep` writes.

### For the web app

- **Matching a file to its run:** every `.gcsim` manifest has `run_id` and `content_sha256`. The latter is SHA-256 of the UTF-8 lines `<run_id>`, then `<sha256>  <path>` (two spaces) for each entry of `files` in path order, each ending in a newline. `ssim runs --json` also gives the whole file's `size` and `sha256`, for pending runs that are ready and for finished ones.

## How it works

- The image holds the solver built twice, with CUDA for the A100 and H100 and for CPU. The first run after a change in `solver/` rebuilds it, which takes one to two minutes. It is always the committed solver: uncommitted edits are left out. `run.json` records the commit, and a resumed run uses the same one.
- Each run is a self-contained folder: `case.inputs`, `geometry/`, `handoff/`, `out/` and `run.json`. It is uploaded to the Modal Volume `ssim-runs`.
- The solver writes to the container's disk. New results are copied to the volume every two minutes, and the solver writes a checkpoint every ten. If Modal takes the machine away, the run starts again from the last one.
- For a run started from an app, a second process in the same container turns each saved 3D field into a small [live frame](live-frames.md). It runs at the lowest CPU priority, and if it fails the run goes on without it. New frames go to the volume with the results, or up to every 30 seconds in between. They sit in the run's own folder, so they are deleted with its raw output.
- Checkpoints stay on the volume. Everything else in `out/` is downloaded.
- For geometry folders the grid uses `amr.max_grid_size=128` and `amr.grid_eff=0.7`. A GPU wants few large boxes: with 0.95 the same case has 1048 boxes instead of 127 and takes 3.8 times longer per step.

## If a run doesn't start

Modal keeps retrying a container that fails to start, and bills for it. Cancelling doesn't end that: Modal goes on trying, and a cancelled run whose container starts later still runs. So three things guard a run:

- **A check first:** `ssim run --modal` starts the solver's image on a cheap machine without a GPU. If that fails, no GPU is rented. GunCAD Bench prepares each new run on that image, which does the same. A run that goes on from its checkpoint there skips it.
- **A stop mark:** whatever stops a run also leaves a small file for it in `_stopped/` on the volume. If its container still starts later, it sees the file and quits before it does any work.
- **A watchdog:** a tiny function on Modal beside each run. It works with every app closed and costs under a cent per hour.

What the watchdog does:

- **Not started after 20 minutes:** it stops the run and notes why. This also stops a run that is only waiting for a free GPU. Start it again later.
- **The container keeps failing to start:** it stops the whole app on Modal, because nothing else ends the tries. It does so at least a minute after the run was stopped, by you or by the watchdog, and only when no other run is going or being prepared. It may need longer to be sure, and the tries go on until then. Results stay on the volume. `ssim run --modal` puts the app back by itself. In GunCAD Bench, press Repair, or Connect again in the browser.
- **Still going past its time limit:** it stops the run about 35 minutes after the limit. Normally the run has stopped itself long before.

If the watchdog can't be started, the run is stopped too. One try at starting may take 5 minutes at most. A run that has a checkpoint can go on from it afterwards.

`ssim fetch` says after ten minutes that a run hasn't started. `modal app logs ssim-<solver commit>` shows whether the container fails, and `ssim stop <name>` stops it without waiting for the 20 minutes.

As a hard cap on your bill, set a monthly budget for your workspace at [modal.com/settings/usage](https://modal.com/settings/usage).
