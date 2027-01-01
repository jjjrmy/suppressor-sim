# The `.gcsim` file

One can run and the bare run it is compared with. `ssim pack` writes it, on Modal at the end of a run or locally from a run folder. The code is in `src/ssim/results/`.

Files from before December 27, 2026 end in `.ssim`. Only the name changed.

It is a zip holding `mimetype` (first, uncompressed, `application/x-ssim`), `manifest.json`, the can's STL and the files below. Lengths are in mm from the can's rear face, with z along the bore. Times are in ms from when the bullet leaves the barrel, or from when the gas does in a run with no bullet (`solver.mode` is `bullet` or `kit`).

"Packed" means base64 of gzip.

## Manifest

| Field | What it is |
|---|---|
| `run_id`, `content_sha256` | The run's ID, and a hash over it and every file |
| `setup.material` | The material picked when the run was set up, an id from `src/ssim/thermal/materials.yaml`. Missing when none was picked. It only sets what the app shows first: the heat figures cover every material |
| `setup.port_mm` | Size of the cells in the can's side ports in mm: 0.5, 0.25 or 0.125. Missing when they were 1 mm like the rest of the can, or the can has no ports |
| `setup.mount` | Always a direct thread, because the can's STL already holds any adapter. `solver.mounts` names what was joined to it |
| `setup.mount_file` | Path of the STL of an adapter the user uploaded, as it came: mm, bore on z, z = 0 where the barrel's shoulder rests. It is also part of the can's STL, so don't draw both. Missing otherwise |
| `setup.mount_z_mm` | Where that adapter's z = 0 is in this file's z |
| `results.can.front_dB` | Headline figure: how much quieter than bare, averaged over the exit probes. Bullet runs leave out the two probes on the bullet's path |
| `results.can.in_front_dB` | The same for the one spot in front, `"8.1 dB"`, or `null` when there is no valid figure |
| `results.can.in_front_note` | Why `in_front_dB` is `null`, otherwise `null` |
| `results.can.side_dB` | The same for the spot 300 mm to the side of the muzzle |
| `results.score` | The [score](#score) |
| `results.can.gpu`, `wall_s`, `cost_usd` | What this run ran on, how long it took, and its cost in dollars at Modal's list prices, before credits |
| `results.bare.gpu`, `wall_s`, `cost_usd` | The same for the bare run. Several files can share one bare run, so don't add it up across files |
| `results.can.spl_1m_dB`, `spl_1m_dBA`, `spl_ear_dB`, `spl_ear_dBA` | Peak level 1 m from the muzzle (MIL-STD-1474E) and at the shooter's ear, as numbers. The same four are in `results.bare`. `null` when there is no valid figure |
| `results.can.sound` | The rest of the [sound figures](#sound). Also in `results.bare` |
| `results.can.heat` | [Heat into the can](#heat) |
| `results.can.gas_exit_ms` | When propellant gas first leaves the can: its flow through the exit reaches 1% of its highest |
| `results.can.gas_slowed` | How much less push (momentum plus pressure) the gas leaves the front with than from the bare muzzle, 0 to 1, over the time both runs cover |
| `results.can.volume_used` | Share of the space inside that at some moment reaches half the blast chamber's highest pressure, 0 to 1. Half is our choice, so use it to compare designs |
| `results.can.air_drawn_in_g` | [Outside air](#outside-air) drawn in by the end of the run anywhere but at the front end, in g. Missing in runs that didn't follow it |
| `results.can.muzzle_K`, `results.can.end_cap_K` | Hottest gas at the muzzle once the bullet is out, and leaving the front cap |
| `results.can.speed_m_s`, `results.bare.speed_m_s` | The bullet's speed when its base is 50 mm past the exit. Only when the gas moved it (`bullet.free`) |
| `results.live.can`, `results.sound` | Paths of the files below, when the run has them |
| `solver.can`, `solver.bare` | The same again with run ID, name, start, end and solver commit |
| `solver.can.solver_version`, `solver.bare.solver_version` | A number that goes up when the same setup can give different figures, as it was when the run started. Lower than the newest means the file is out of date. What each number changed is in `src/ssim/__init__.py` |
| `solver.can.precision`, `solver.bare.precision` | `single` or `double`: the floating-point numbers the solver was built with. Missing means `double`. A file is never made from one of each |
| `solver.front_probe` | The probe behind the `front` pressure trace. `r150_a0` is on the bullet's path |
| `solver.notes` | Anything a reader should know about the figures |

`gpu`, `wall_s` and `cost_usd` are `null` when the run doesn't record them.

## Shared copies

An app makes one to share a run. The simulator stores it, serves it to whoever has its token and never makes one itself.

- `shared` is `true` in the manifest, and missing in every other file.
- There is no STL file, no `can.file`, no `setup.mount_file` and no `setup.mount_z_mm`. The simulator refuses a copy that has one.
- `can` in `results/flow-can.json` is **the whole suppressor, only moved along z**, so leaving out the STL alone hides nothing. An app has to tell people that, or put a coarser model there. GunCAD Bench shares the whole one and says so.
- With a coarser model, `loops.can` has to follow it. `plane` shows where the metal is to within one cell, which can be as small as 0.125 mm, so make its cells larger too. `wall_heat` does the same in 3D: leave it out. `vol` shows it in cells of its own size, in `u` and in `gas`.
- `run_id` is the copy's own, and `content_sha256` goes with it. Leave out anything a viewer doesn't need: file names, costs, the names in `solver` and its notes.

## `results/flow-can.json` and `results/flow-bare.json`

### `paths`: gas streamlines in 3D

Each path follows one bit of gas through the changing flow over the first 3 ms. Paths stay out of the metal, to within about half a millimetre.

- `n`: points in each path, in order
- `d`: packed little-endian int16, five values per point, path after path

| Value | Meaning | Unit |
|---|---|---|
| 0 | x | 0.01 mm |
| 1 | z | 0.01 mm |
| 2 | time | 0.0001 ms |
| 3 | speed | 0.05 m/s |
| 4 | y | 0.01 mm |

y comes last because files packed before it existed hold 0 there: their paths are flat, on y = 0. Points are at least 1.1 mm apart.

### `air_paths`: outside air that came in

Paths of air that began outside the can and came in, from up to 12 mm before it did to 2 ms after. Only in `flow-can.json`. They come from the saved 3D flow alone, so any run with 3D fields can have them. Files packed before they existed don't, and nor does a can whose inside can't be told from the outside.

- `n`, `d`: as in `paths`, with the same five values, but **time is in `t_unit_ms`**. In 0.0001 ms, 16 bits end at 3.2 ms, and air can come in later
- `t_unit_ms`: 0.0005
- `front`: one per path. 1 if it came in within 10 mm of the front face, 0 if anywhere else. Air is often sucked back in at the muzzle end, through the exit or vents beside it, and that says nothing about an intake
- `left_out`: paths that came in from beyond the saved flow, so nobody can tell whether they are outside air or the shot's own gas coming back. They aren't in `n`

An empty `n` with `left_out` 0 means none was found to come in.

How a path gets in here:

- **Inside** is what a 15 mm ball rolling over the can and barrel can't reach, or one 3 mm wider than the bore if that is more. So openings up to that size count as closed, in the side too. A path has come in once it is 4 mm deep, which leaves out air that only skims a groove or a recess.
- **Seeds** sit on the surface that closes the openings, over the whole run, picked by how much flows in at that place and time. No opening is favoured.
- **Each seed is traced back** to the start of the run. If it was ever in the can or the barrel, it is dropped: it is the shot's gas, or air the can held.

What they don't show:

- **The number of paths isn't an amount.** Within one file it goes roughly with the volume that came in, but at most 400 are kept and some are left out. Don't compare it between files. `air_drawn_in_g` is the amount.
- **They follow the average flow,** so they leave out air that only mixes in. The solver's own figures below include that.
- **The saved flow has 2 mm cells,** so an opening narrower than that is blurred, and a thin stream may be missed.
- **Frames are 0.25 ms apart after 3 ms** (1 ms in older runs), and the flow is taken to change evenly between them, so a faster change is missed. In one can where air came back in at 6.7 to 7 ms, leaving out every other late frame changed the number of paths by 9% or less. That doesn't check each path.

### `vol`: velocity in 3D

- `times`: one per frame, up to 100. Every saved frame up to 5 ms, not evenly spaced. A run with a bullet starts below 0, with the bullet still in the barrel. Runs from before Dec 25 only saved 3D flow from 20 mm behind the muzzle; `ssim pack` fills in the bore behind that from the mid-plane slices, for the picture only: use the times
- `u`: one packed int8 array per frame, `[3][nz][n][n]` for x, y, z velocity, then z, y, x position. −128 is solid; otherwise the speed is `sign(c) · (c / 127)² · max` in m/s
- `n`, `nz`, `h`: cells across, cells along, cell size
- `R`, `z0`: x and y run from −R to R, and z starts at z0, at cell centres

Runs since 25 December 2026 save a frame every 0.05 ms for the first 3 ms, then every 0.25 ms. Earlier ones have 0.04 ms up to about 0.85 ms with the bullet or 1 ms without it, then 0.25 ms.

#### `vol.gas`: what the gas is

`temperature`, `gas` and `outside_air` in the same cells and frames as `vol`, for drawing the gas as a solid. They mean what they do in [`plane`](#plane-and-planewide-the-gas-on-the-cut-through-the-bore), and `outside_air` is there in the same cases. Missing in runs that didn't save it.

- Each has `lo`, `hi`, `scale` and `d`. `d` is a list with one packed uint8 array per frame, `[nz][n][n]` for z, y, x position
- Code 0 is solid, or beside the can: the same cells as −128 in `u`. Other codes are read as in `plane`
- `temperature` has its own `hi`, so its colours differ a little from those of `plane` unless you use one scale for both
- Where `ssim pack` fills in the bore behind the saved 3D flow, these come from the mid-plane slice nearest in time, the same across the bore. For the picture only, like `u` there
- `outside_air` is 0 in cells that don't reach the can's inside

### `wall_heat`: heat going into the can's walls

How much heat the walls take at each moment, so they can light up as hot gas hits them. Only in `flow-can.json`, and missing in runs that didn't save it.

- `n`: cells that hold wall
- `h`: cell size in mm. It is the can's own cell size, 1 mm unless the run was set up otherwise
- `x0`, `y0`, `z0`: centre of cell 0, 0, 0 in mm
- `cells`: packed little-endian int16, `[3][n]`: all x indices, then all y, then all z. A cell's centre is at `x0 + h · i`, and so on
- `times`: the same as in `vol`
- `lo`, `hi`, `scale`, `d`: the flux in **kW/m²**. `d` is a list with one packed uint8 array of `n` per frame. The scale is `log`, read as in `plane`

Code 0 means no figure: the first frame of a run, or a cell without wall in that frame. Code 1 is no heat. Walls that give heat back to colder gas are stored as that too.

- **It is an average over the wall in each cell.** A thin baffle can have both faces in one cell, so the figure can't tell them apart.
- **Don't add it up to get a total.** The file doesn't hold each cell's wall area. Use `results.can.heat`.
- **The outer skin can have gaps,** because the solver measures out to half a millimetre inside the largest diameter.
- **It comes from a wall law and a wall that stays at one temperature.** Nothing here is checked against a measured can.

### `wide`: the plume farther out

The same fields as `vol`, at the same times, over a larger box with coarser cells. Use it outside `vol` only. Missing in runs that didn't save it.

### `plane` and `planeWide`: the gas on the cut through the bore

On y = 0, at the solver's finest cells and over the same box as `vol`, reaching back to 48 mm behind the muzzle in a run with a bullet. Missing when the run saved no mid-plane files. `planeWide` has the same layout, times and scales in 2 mm cells, out to 120 mm each side and 200 mm past the exit, and as far back as `plane`. Use it outside `plane` only. Files from before 26 December 2026 don't have it, and in files from before 1 January 2027 it starts 60 mm behind the exit. Runs since then save a frame every 0.025 ms for the first 1.5 ms of the run, then every 0.1 ms. Earlier ones have one every 0.25 ms.

- `nx`, `nz`, `h`, `x0`, `z0`: cells across, cells along, cell size, and the centre of the first cell. The can and bare runs can have different cells
- `times`: one per frame, not evenly spaced. A run with a bullet starts below 0, like `vol`; others can start just before 0
- `fields`: each has `lo`, `hi`, `scale` and `d`, packed uint8 `[time][nx][nz]`

| Field | What it is | Scale |
|---|---|---|
| `pressure` | kPa above the outside air. Anything below it is stored as 0 | log |
| `temperature` | K | linear |
| `density` | kg/m³ | log |
| `mach` | Speed over the local speed of sound | linear |
| `speed` | m/s. Runs without wall friction leave out the part across the cut | linear |
| `gas` | Share of propellant gas, 0 to 1 | linear |
| `schlieren` | How sharply density changes, 0 to 1: `1 − exp(−g / 0.15)`, where g is the relative change per mm | linear |
| `outside_air` | Share, by mass, of air that began outside the can, 0 to 1. Always 0 outside the can. Only for a can, and only in runs that followed it (see [Outside air](#outside-air)) | linear |

Code 0 is solid. Otherwise `x = (c − 1) / 254`, and the value is `lo + (hi − lo) · x` for `linear` or `(hi + 1)^x − 1` for `log`.

### The rest

- `sec`: gauge pressure on y = 0 as packed int8 `[time][nx][nz]`, `kPa = 2501^(|c| / 127) − 1` with the sign of c
- `loops`: outlines of the can and barrel cut near y = 0, as `[x, z, x, z, …]`
- `barrel`, `can`: packed STL

## Sound

`results.can.sound` and `results.bare.sound`:

| Field | What it is |
|---|---|
| `reaches_1m_ms` | When the sound gets to the 1 m spot |
| `spectrum` | `{ "hz": [500, … 16000], "dB": […] }`, third-octave bands at 1 m |
| `crack_1m_dBA`, `jet_1m_dBA` | Bullet crack and jet noise at 1 m. `null` when there is none, such as the crack of a subsonic bullet |

`results/sound.json` holds the pressure over time, by run (`can`, `bare`) and spot (`m1`, `ear`): `t0_ms`, `dt_ms` and `Pa`, sound pressure on an even clock.

## Heat

`results.can.heat`:

| Field | What it is |
|---|---|
| `total_J` | Heat into the can from one shot |
| `parts` | `[{ "name": "B1", "J": 210 }]` |
| `string` | `{ "material": "Inconel 718", "limit_K": 980, "rounds_per_min": 60, "shots": [0, 1, …], "K": [293, …] }`, the hottest part after each shot |

## Score

`results.score` puts four measures of the can on a scale from 0 to 100, higher is better, and weighs them into one overall score. Missing in older files. The run service works it out for the ones it keeps, a little after it first lists them, adds it to the copies it sends, and lists it as `score` in `GET /library`: `{version, overall, quiet, bolt_push, size, exit_gas}`, with `null` for a missing figure. The scales and shares are also in `contract/data.json` under `score`, so an app can work it out for such a file.

| Measure | Share | 0 | 100 | Worked out from |
|---|---|---|---|---|
| `quiet` | 40% | 0 dB | 30 dB. 10 dB for .22 LR, 35 dB for 5.56 and .300 BLK | `bare.spl_ear_dBA` minus `can.spl_ear_dBA` |
| `bolt_push` | 30% | 2.00× | 1.00× | `can.push` |
| `size` | 15% | 250 mm, 600 g | 100 mm, 75 g | The mean of a score for `can.len` and one for the weight |
| `exit_gas` | 15% | The same as bare | 60% cooler | (`bare.exit` − `can.exit`) / (`bare.exit` − 293.15 K) |

- **Between the ends** a score is a straight line, and beyond them it stays at 0 or 100.
- **The weight** is in `setup.material`, or in `pa6cf` when none was picked. `heat.strings[m].mass_kg` of any material divided by its density is the can's volume of metal. In a run without heat figures `ssim` measures the metal in the can's STL, with overlapping bodies counted once. An app that can't do that should treat `size` as missing.
- **The fields:** `version`, `overall` and `measures`. Each measure has a whole `score` and the figures behind it: `dB`; `ratio`; `length_mm`, `mass_g` and `material`; `K` and `bare_K`.
- **Rounding:** `overall` comes from the scores before they are rounded. Scores and grams are then rounded to whole numbers, halves up, as `Math.round` does.
- **Missing figures:** a measure without its figures is `null`, and then so is `overall`. Don't count it as 0.
- **`version`** goes up when the same figures can give another score. Work it out again for a file with another version.
- **Compare scores** only between runs with the same cartridge, load, barrel and cell sizes. The ends are our choice, based on runs in .22 LR and 9mm. For the rifle cartridges they are a guess.

## `results/live-can.json`

The can over time. Any of the series can be missing.

| Field | What it is |
|---|---|
| `t_ms` | One time per sample, rising, not evenly spaced. It starts before 0 in bullet runs |
| `peak_kPa` | Highest pressure anywhere in the can, above the outside air |
| `gas_g` | Propellant gas held in the can |
| `front_K` | Temperature of the gas flowing out at the front cap. The outside air's while nothing flows out |
| `force_N` | Force on the can, plus toward the target |
| `outside_air_g` | [Outside air](#outside-air) in the can, up to 10 mm behind its front face |
| `air_drawn_in_g` | Outside air that has come in anywhere but at the front end, less what went back out that way |
| `chambers` | `[{ "name": "BC", "z0": 14, "z1": 44, "kPa": […] }]` from the back: `BC`, then `B1` … `Bn`. Average pressure above the outside air, one value per time |

Bullet travel is in `solver.bullet`, for `can` and `bare`: `t_ms`, `base_mm` (z of the bullet's base) and `twist_mm`, how far it travels per turn. A minus means left-hand twist. `twist_mm` is missing when the run didn't spin the bullet.

## Outside air

The solver marks all air that is outside the can at the start and follows it as it moves and mixes. The can's own air, the air in the barrel and the propellant aren't marked, so none of them counts when it leaves and comes back.

`air_drawn_in_g` is the figure that says whether intakes work. It is worked out from two records: what the can gained, plus what left through a plane 10 mm behind the front face. So air sucked back in at the muzzle end doesn't count, and air that came in and was blown out the front does. The plane lies that far back because front vents often open on a slanted edge. In `results.can` it is the value at the end of the run, so compare runs of the same length.

Before reading anything into it:

- **Compare the can with the same can, its intakes plugged.** Every way in but the front end counts, leaks at the barrel and the rear included.
- **It isn't checked against a measured can.** Nothing in this file is.
- **It is a net figure.** Air that comes in at one intake and leaves by another cancels out, and the curve can fall.
- **A run ends about 7.5 ms after it starts.** Air drawn in later isn't in it.
- **Narrow intakes and throats need fine cells.** With only a few across, the flow through them is a rough guess.
- **An intake in the last 10 mm doesn't count,** and `outside_air_g` leaves out the air there.
- **The inside is taken as round here,** half a millimetre smaller than the can's largest diameter. Air in flutes, flats or a recess counts as inside, so the figure is too high for such a can. `air_paths` and `outside_air` use the can's real shape.
- **The flow through the plane is read every 5 µs,** from the solver's own fluxes, and added up. What happens between two readings is missed.

`outside_air` shows the cut at y = 0 only. Air from an intake at another angle shows up where it crosses that cut, or not at all.

## Files the pack reads

Besides what the solver writes to `out/`, sound and heat come from two optional files in the run folder, written after the run:

- `post/sound.json`: the four `spl_…` figures and the fields of `sound`, all at the top level, plus `traces`: `{ "m1": { "t0_ms", "dt_ms", "Pa" }, "ear": { … } }`
- `post/heat.json`: the fields of `heat`

Their times are already in ms after the bullet leaves the barrel.

## `results/pressure.json`

`can` and `bare`, each with `front`, `angle` and `side`: `peak` in kPa over the whole run and 420 samples `kPa` on a square-root clock over 5 ms.
