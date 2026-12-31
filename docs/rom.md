# Instant estimate

**Credit:** the chamber model at its core is adapted from Bad Idea Labs `physics-core` by [Cameron Sutcliff](https://www.cameronsutcliff.com/). See [THIRD_PARTY.md](../THIRD_PARTY.md#bad-idea-labs-physics-core).

A fast model of the gas in a can. It answers in 10 to 50 ms with `ssim rom`. **It's an estimate, and must always be labelled as one.** It uses published values only: nothing in it is fitted to our 3D runs or checked against a measured can.

```
ssim rom <geometry-folder> --load 147-xtp-ultimate-max --cartridge 9mm-luger --barrel-in 16
```

The command reads the loads from [`data/cartridges`](../data/cartridges), so loads you add or change there count straight away. The browser version uses the table in `rom/src/loads.json`, which has to be rebuilt.

| Option | What it does |
|---|---|
| `--velocity-fps 1080` | Matches your measured muzzle velocity by scaling the powder charge. Use it with your real barrel length |
| `--handoff <folder>` | Uses a finished [hand-off](handoff.md) instead of the data files |
| `--json` | Prints everything |

It needs Node.js 22 or newer. For a 3D run, `ssim ballistics handoff` takes `--velocity-fps` too.

It works on any folder made by `ssim geometry`. GunCAD Bench does not use it.

## What it does

1. **Barrel:** 1D gas flow in 40 cells, starting from the barrel model's [hand-off](handoff.md). It follows the bullet out of the bore, so the breech pressure and the push on the bolt come from real waves.
2. **Chambers:** one pressure and temperature per chamber from [`geometry.json`](geometry.md#chambers), with propellant gas and air counted separately. Gas passes the bores and side openings as orifice flow.
3. **Bullet:** while it's in a bore, only the ring around it is open.
4. **Jet:** part of the gas through one bore flies straight into the next. The share falls with distance.
5. **Side channels:** four cells in a row along the can, joined to the chambers and vents by their opening areas.
6. **Blast:** the peak power leaving the can against a bare muzzle, turned into dB by a published law for gun blast.

Left out: sound travelling and reflecting outside, baffle shapes, wall friction, powder still burning, and the bullet's own crack.

## The values it uses

| Value | Setting | Where it comes from |
|---|---|---|
| Flow through bores and openings | 0.61 of the ideal | Contraction of the flow at a sharp-edged hole |
| How far a jet carries | 6 bore diameters | Length of the core of a round jet. The share that flies on falls by 63 % over this distance |
| Blast from power | falls with distance to the power 1.1, over a scale that grows with the square root of the power | [Fansler 1998](references.md#instant-estimate), fitted to bare barrels from .30 caliber to 105 mm |
| Heat lost to the can | none | The model has the term, but no value we trust |

## How far to trust it

**Its accuracy is unknown,** so it prints no error bands.

- **Use it for the trend:** what a bigger blast chamber or a smaller bore does to the pressures and the push.
- **Don't quote its dB as a can's sound reduction.** The blast law was measured on bare barrels, and a can changes the shape of the blast as well as its power. It also gives one figure for every direction.
- **Don't use it to pick between two similar cans.** Run both in 3D.
- **Real bores aren't sharp-edged holes at rest.** Baffle shape changes the flow, and the model doesn't see it.
- **Late pressures are probably too high,** because no heat is lost.
- **Push is counted up to 5 ms** after the bullet leaves the barrel. A 3D run counts the whole run, about 7.4 ms.

## API

`src/ssim/rom/rom.mjs` is one ES module with no imports and no network use. Types are in `rom/src/index.ts`.

| Export | What it is |
|---|---|
| `estimate({ can, cartridge, load, barrel_in })` | Everything below. `can` is a parsed `geometry.json`. Throws an `Error` with a readable message |
| `loads` | Cartridges, loads and the barrel lengths each one covers |
| `withMuzzle(can, muzzle_z_mm)` | The can with another mount. Only the blast chamber changes, by its mean cross-section |
| `shotFor(cartridge, load, barrel_in)` | The gas and bullet at the hand-off |

| Result | Meaning |
|---|---|
| `blast_dB` | How far the peak blast is below a bare muzzle's |
| `push` | Push on the bolt over a bare muzzle's |
| `chamber_peaks_kPa` | Per chamber: `id`, `value`, `at_ms` |
| `blowdown_ms` | Time for the blast chamber to fall from its peak to 37 % of it. `null` when that takes over 5 ms |
| `exit_peak_g_per_s` | Highest flow out of the can |
| `trace` | 101 points over 5 ms from when the bullet leaves the barrel: `t_ms`, `chambers[].kPa`, `passages[].kPa`, `breech_kPa`, `exit_kg_per_s`, `gas_in_can_mg` |
| `notes` | What to tell the user |

Pressures are above the outside air.

## Working on it

The model is in `rom/` (TypeScript) and the command in `src/ssim/rom/`. In `rom/`, run `npm install` once.

| To | Run |
|---|---|
| Rebuild the bundle | `npm run build` |
| Test | `npm test` and `npm run typecheck` in `rom/`, `pytest tests/rom` at the top |
| Refresh the loads after barrel-model changes | `python -m ssim.rom.loads`, then build |
