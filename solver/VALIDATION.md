# How the solver was checked

**Nothing here has been checked against a measured suppressor.** These checks compare the solver with exact solutions, textbook formulas, published jet measurements and itself.

`python3 solver/tests/run_tests.py` runs the test cases and `python3 solver/tests/jets.py` the jets. All 32 test cases pass on an NVIDIA H100 at `0f17e11`. The jets and the whole-suppressor checks were last run on `8b2b589`, before the solver followed outside air and before strong shocks were kept flat (below). Releases up to v1.8.0 use that one and call it `da2b10d`, its name before the history was cleaned. The tests both versions share give the same figures.

A few checks needed a whole suppressor. **Those designs aren't published, so you can't repeat them here.** They are marked, and only what they say about the solver is given.

## Shocks, conservation and the moving bullet

| Test | Result |
|---|---|
| Sod shock tube, density L1 error at 104 / 200 / 400 cells | 0.0050 / 0.0027 / 0.0015 |
| Sod inside a round cut-cell tube | same error as on a flat grid |
| Vacuum Riemann problem, L1 at 200 / 400 cells | 0.0126 / 0.0087, safety floors never used |
| Blast around a sphere | exactly symmetric, peaks converge |
| Closed box, cut cells, 3 levels | mass drift 2e-13, energy 2e-14 |
| Thin gas beside dense gas where slivers meet a level boundary | the lowest density stays at its first value, safety floors never used |
| Piston in a closed tube | worst mass error 5e-13 on any grid |
| Piston shock against the exact solution, finest grid | pressure 0.01% ahead, 0.03% behind; shock speed 0.5% |
| Loose piston driven from rest to 146 m/s against the exact waves, 8 / 16 / 32 cells | speed -0.18% / -0.89% / -0.10%; the gas's lost energy is within 0.6% / 0.3% / 0.2% of the piston's gain |
| Propellant gas at the start of a 9mm 147 gr run | 0.28920 g, against 0.28921 g from the barrel model. A start more than about 2% off is refused |
| Stopped and resumed run | matches an unbroken one byte for byte |

## Outside air

| Test | Result |
|---|---|
| Closed box with cut cells and 3 levels | marked air is conserved to 1e-15, and its share stays between 0 and 1 to 4e-7 |
| Air streaming through a duct against the exact amount | held 0.00%, drawn in -0.01% |
| Air sucked into a duct with low pressure against the exact flow | held -0.08%, back in at the front +0.08%, drawn in at the back -0.24% |
| The same run with other air marked | everything else is identical, byte for byte |

These are straight ducts. No intake on a real suppressor has been checked.

## The gap around the bullet

Choked flow through a 0.5 mm annulus, divided by ideal one-dimensional flow. The inlet is sharp-edged, so a value near 0.8 is expected.

| Cells across | Cell size | Flow / ideal | Against 8 cells | With friction |
|---|---|---|---|---|
| 2 | 0.25 mm | 0.765 | -4.0% | 0.757 |
| 4 | 0.125 mm | 0.788 | -1.2% | 0.779 |
| 8 | 0.0625 mm | 0.797 | | |

**`--gap-cells 2` is enough for most runs.** In a whole can (unpublished design), 3.2 and 4.2 cells across the gap gave the same pressure within 1% at 45 and 90 degrees from the exit, 1 ms into the run. On the axis they differed by 7%, mostly from timing. Those are pressures at one moment, not peaks.

## Wall friction, heat and spin

| Check | Result |
|---|---|
| Spinning cylinder in a tube against the exact flow, 7 / 13 cells across | torque -10.6% / -3.2%, swirl off by at most 11.7% / 5.2% of the surface speed |
| Pipe friction against Colebrook, 16 cells, Re 43,836 | +4.5% |
| Same, 32 cells, Re 43,355 | +9.0% |
| Same, 16 cells, Re 971,165 | -0.8% |
| Pipe heat loss against Gnielinski, gas at 345 K | -5.4% |
| Same, gas near 750 K, 16 / 32 cells | +21.1% / +24.2% |
| Recorder | wall heat equal both ways, chambers within 2.2% of probes, surface within 0.9% of peak on average |

**Heat from hot gas is good to about 25%.** The heat test first failed at +34% and +37%. The gas had only travelled a short way, so Gnielinski's short-pipe factor was then added to the reference value. The pass limit is 25%, and the hot cases sit just inside it.

## Jets

**The turbulence model** is k-epsilon with two published corrections: Sarkar's for compressibility, and Abdol-Hamid's for hot jets, which strengthens mixing where total temperature changes quickly. All constants are the published ones; none were fitted by us. The hot-jet correction was itself calibrated by its authors on Seiner's Mach 2 jets, the same ones used below. So for those rows the table shows that it is built in correctly, not that it predicts other jets.

9 mm nozzle, 12 cells across. Distance from the nozzle, in diameters, where centreline speed falls to a fraction of exit speed (difference from the measurement):

| Jet | 0.95 | 0.9 | 0.8 | 0.7 | 0.6 | 0.5 |
|---|---|---|---|---|---|---|
| Mach 0.51, unheated | 8.6 (**+20%**) | 9.0 (+11%) | 9.8 (+1%) | 10.6 (-5%) | 11.8 (-10%) | 13.4 (-14%) |
| Mach 0.98, unheated | 9.6 (+11%) | 10.3 (+5%) | 11.3 (0%) | 12.4 (-3%) | 13.8 (-6%) | 15.7 (-11%) |
| Mach 2, 314 K | 13.7 (+10%) | 14.7 (+3%) | 16.5 (-3%) | 18.4 (-7%) | | |
| Mach 2, 755 K | 11.2 (+9%) | 11.9 (+2%) | 13.1 (-3%) | 14.5 (-5%) | 16.2 (-6%) | 18.6 (-6%) |
| Mach 2, 1116 K, 24 cells | 10.9 (+13%) | 11.4 (+5%) | 12.3 (-2%) | 13.6 (-4%) | 15.1 (-5%) | 17.1 (-5%) |
| Mach 2, 1116 K | 10.4 (+7%) | 11.0 (+2%) | 12.1 (-4%) | 13.3 (-6%) | 14.9 (-6%) | 16.9 (-6%) |

Doubling the cells in the hottest jet moves its points by 0.5 D at most. Temperatures are total temperatures. Blank: the jet doesn't slow that far within the measured range.

| Mach disk | Solver | Crist, 0.645 sqrt(pressure ratio) |
|---|---|---|
| Pressure ratio 10 | 1.96 D | 2.05 D (-5%) |
| Pressure ratio 30 | 3.62 D | 3.55 D (+2%) |

**27 of 28 points are within the ±15% limit,** and all 6 of the 24-cell repeat. The miss is the end of the core in the slowest jet. Georgiadis et al. report the same error, cores too long and then decay too fast, as typical of standard two-equation models. Muzzle jets are hot and supersonic, where the match is within 13%.

Without the hot-jet correction the 1116 K jet is up to 31% off. Muzzle gas is hotter than any of these jets and comes as a short pulse, so that part is an extrapolation. These jets were run with slip walls.

The papers behind these figures are in [docs/references.md](../docs/references.md).

## Does the answer depend on the grid?

**It changes little between the two grids tried, which doesn't prove it has settled.** One can (unpublished design) and a bare muzzle were run without a bullet at 1.0 and 0.75 mm:

- How much quieter the can was changed by 0.7 dB around the exit and 1.0 dB to the side. The limit was 3 dB.
- **Single points are less settled than the mean.** Straight ahead at 300 mm it still moved 4.9 dB, so don't quote that point alone.
- Bare peaks to the side still rose about 12% per step, can peaks at 45 degrees up to 20%, and can peaks straight ahead about 30%.
- An earlier pair, with 3 to 24 mm cells in the outside air, did not settle. Blast figures need fine cells out there too.

The solver refuses to start if a zone that should be fine was left coarse.

## Against OpenFOAM

Early runs without a bullet or a turbulence model were compared with `rhoCentralFoam`. The bare-muzzle data is in `reference/openfoam-kit/`.

- **Bare muzzle: agrees.** With a similar flux scheme, peaks are within 15% at every probe and arrivals within 4%. Bolt impulse is 143.1 mN s against 142.1.
- **Bare muzzle, straight ahead: differs with our usual flux.** OpenFOAM's first blast at 150 mm is 34.5 kPa, against 13 to 15 kPa here. Its jet lacks the normal shock that forms about 30 mm from the muzzle.
- **With a can (unpublished design): does not agree.** The 3 dB target was missed by a wide margin. Without a turbulence model, how fast the jet mixes is a side effect of the numerics. Halving the cells moved our own answer by 13 dB with one flux scheme and by less than 1 dB with another. Neither code's dB could be trusted there, which is why the turbulence model was added.

## Strong shocks along the grid

Up to solver version 2, a strong shock lying along the grid broke up into fingers. This is a known fault of the HLLC flux called the carbuncle (Quirk, 1994). It showed at the normal shock in front of a bare muzzle. From version 3 the flux turns into HLL, and the slopes into minmod, only where the pressure across a cell more than doubles.

- **Test:** a Mach 6 shock stands along the grid while a small bump passes through it. The pressure along it stays even to 0.003%. With HLLC alone it is uneven by 74%.
- **Bare muzzle, no bullet, against two other codes at 0.2 ms.** All start from the same gas. OpenFOAM and SU2 ran in 2D around the axis.

| | Distance to the normal shock | Unevenness of the speed behind it |
|---|---|---|
| This solver, version 2 (HLLC), 1 mm | 27.8 mm | 205 m/s |
| This solver, version 3, 1 mm | 27.8 mm | 18 m/s |
| OpenFOAM `rhoCentralFoam`, 0.5 mm | 28.8 mm | 3 m/s |
| OpenFOAM `rhoCentralFoam`, 0.25 mm | 26.8 mm | 10 m/s |
| SU2 with HLLC, 0.5 mm | 28.8 mm | 194 m/s |

- **Effect on a real shot from a bare muzzle:** the first peaks 150 mm from the muzzle at 45 degrees and to the side moved by less than 0.1 dB, and those at 300 mm by up to 0.3 dB. The effect inside a suppressor hasn't been measured.
- **Straight ahead is still uncertain.** On the axis at 150 mm without a bullet, the peak in the first 0.6 ms is 16 kPa here, 25 kPa with HLL everywhere and 32 kPa in OpenFOAM.

## Single precision and Metal

The Metal build for Apple GPUs computes in single precision, because Metal has no double. `-DAMReX_PRECISION=SINGLE` gives a CPU build the same arithmetic. Both were run on an Apple M4 Pro (macOS 27.3, AdaptiveCpp 26.10.0) with `SSIM_SINGLE=1`, which bounds the seven checks that expect double-precision rounding at 1e-4 instead. The worst of them measured 4e-5. **All 30 test cases of that version pass in both.** `gas_and_walls` and `needles` came later. All 32 pass on Metal on an Apple M2 Max (macOS 27.2, the same AdaptiveCpp), where `gas_and_walls` allows the wall areas a difference of 1e-6 after a restart, because a GPU adds them up in a different order each run.

With these changes the double-precision build is unchanged: `fingerprint.py` gives the same three hashes as before, and the CUDA build passes all 30 test cases on an NVIDIA H100.

Fifteen test cases print the same line on all three. The rest:

| Test | Double, H100 | Single, CPU | Single, Metal |
|---|---|---|---|
| Blast around a sphere, largest mismatch between mirrored probes | 0 | 4.4e-7 | 3.9e-7 |
| Strong shock along the grid, unevenness of the pressure | 2.7e-5 | 6.2e-6 | 1.6e-5 |
| Closed box, cut cells, 3 levels: mass / energy drift | 9e-16 / 0 | 9e-6 / 1e-6 | 2e-7 / 2e-7 |
| The same box: drift of the marked air / error when all air is marked | 1e-15 / 0 | 1e-5 / 0 | 2e-7 / 5e-8 |
| Air streaming through a duct: held / drawn in | 0.00% / -0.01% | -0.01% / -0.02% | -0.01% / -0.02% |
| Piston in a closed tube, worst mass error | 1e-15 | 8e-6 | 4e-6 |
| Bullet nose across level boundaries, mass drift | 0 | 4e-7 | 8e-6 |
| Bullet shoulder in a tight ring, mass drift | 3e-15 | 4e-7 | 1.4e-6 |
| Rifling case, mass change | 6e-15 | up to 4e-5 | 2e-5 |
| Loose piston, finest grid: gas energy lost against the piston's gain | -0.15% | -0.08% | -0.15% |
| Gap, flow / ideal at 2 / 4 / 8 cells | 0.7651 / 0.7879 / 0.7973 | 0.7646 / 0.7875 / 0.7973 | 0.7646 / 0.7875 / 0.7973 |
| Recorder: chambers off the probes / surface off the probe | 2.2% / 0.9% | 1.8% / 0.9% | 1.8% / 0.9% |

The pipe tests and the strong-pressure-ratio test differ only in a last digit that isn't a result (a Reynolds number, an energy ratio of 0.9997 to 1.0000, an L1 error of 0.5447 against 0.5448).

The fingerprint's bullet case (a barrel from STL, the hand-off, two gases, turbulence, the bullet leaving the muzzle, 3 levels) was also run on Metal against the double-precision CPU build, with its probe moved 0.5 mm off a cell face. The probe's pressure stayed within 2.8e-6 of the double-precision trace over all 700 steps, and the peak within 7e-7.

**A whole can has not been run to the end in single precision.** One was started on Metal and in double precision on the CPU, and both were stopped early: the made-up can from `ssim geometry plain` with a 9mm bullet, 6 levels down to 0.75 mm cells, 2.2M cells, set to run 7.5 ms. Over the first 1.04 ms, which both reached and in which the bullet leaves the can, the two agree:

- the bullet's position within 1 µm and its speed within 1e-5,
- total mass and energy within 1e-7,
- the pressure peak at the muzzle within 4e-6, and the peak in each of the five chambers within 0.25%,
- the blast peaks at the three probes 150 mm out within 0.03%, and every probe's trace within 5% of its largest over-pressure so far (within 1% until 0.9 ms).

The blast had not reached the probes at 300 mm, and the blow-down after it was not compared. At the speeds measured, with both running on the one machine, the full 7.5 ms would take about 2.4 hours on Metal (1.3e7 cell-steps per second) and about 11 hours on the CPU with 8 threads (2.8e6).

What to know before trusting a single-precision run:

- **A probe exactly on a cell face can read the cell on the other side.** In that bullet case it did before the probe was moved, and the trace then differed by up to 24% while the blast front passed, though the flow was the same. Put probes inside cells.
- **Sums are less exact.** The closed-box drift on the CPU, 9e-6, is probably the diagnostic's own sum: the same case on Metal, where that sum is taken in pairs, holds 2e-7.
- **Metal does not follow strict rounding rules.** A test shader returned 1 for `(1e8 + 1) - 1e8`, where the CPU returns 0, and no compiler option used here changed that. It is the likeliest reason the moving-bullet cases drift more on Metal than on the CPU, but that was not traced.
- **The clock is double precision in every build.** Late in a run a single-precision clock cannot hold a step of tens of nanoseconds, and the outputs would land at the wrong times.
- **Three tolerances are wider in single precision,** because the double-precision ones round away: ties between neighbouring cells count as equal within 1e-5 instead of 1e-12, the nudge that moves a sample point off a mesh edge is 100 times larger (at most 2 µm), and the slice's row above the axis is found 1 µm up instead of 1 nm.
- **Where the bullet covers part of a cell is still measured in double precision,** on the host in the Metal build. In single precision that measurement was too coarse, and the time step of the gap test collapsed. The recorder's sums are added on the host for the same build, in double, because a GPU adds them in a different order each run.
- **One case at a time on the GPU.** A second case started beside the test cases ran the GPU out of memory, stopped one of them and froze the desktop, which shares that memory.
- `jets.py` and the grid study were not run in single precision, and a whole can only for its first 1.04 ms.

## Known limits

- **Absolute suppressed dB is uncertain.** Compare cans with each other, run with the same settings.
- **Turbulence:** the model gives the average jet, not single eddies, and was calibrated on steady jets. Muzzle flow is a short pulse. LES would need the large eddies resolved, and 6 to 24 cells across a 9 mm bore is too few.
- **Smooth walls.** Printed or fouled walls have more friction and take more heat.
- **Constant wall temperature.** This suits a single shot.
- **Rifling grooves aren't in the grid.** They are about 0.1 mm deep, far below the cell size. Their drag on the gas is added instead, as an estimate. On a bare barrel with 2 mm cells it moved every blast peak by 0.01 dB or less. Engraving, bore friction and the energy of the spin are already in the fitted barrel model.
- **Cell size** is usually 1 mm in the can and 0.25 mm in the gaps, so nothing finer is resolved.
- **The bullet only moves along the bore:** no tilt, sideways drift or contact with a baffle. No chronograph has checked its speed.
- **Air drag on the bullet is too high in coarse cells:** 10 N in one run 300 mm past the muzzle, where about 2 N is right. `ssim pack` reads its speed 50 mm past the exit for that reason, where the error is about 0.1 m/s.
- **Heat per chamber** is split at the middle of each bore, so with coned baffles both faces of a cone count partly toward the neighbour. Chamber pressure is an average within 2 mm of its probe point.
- **Outside air drawn in** has its own list of limits in [gcsim-format.md](../docs/gcsim-format.md#outside-air). The main ones: intakes need fine cells, leaks count too, and a can that isn't round reads too high.
- **Mass, over 1 ms:** total mass falls by about 5e-8 kg, which fits still air leaving through the open boundary. A closed box loses nothing. Another 1.7e-8 kg of propellant gas, 0.006%, goes missing around when the fine cells in the baffle bores are dropped. That cause is not traced.

## Speed

| | Cell-steps per second |
|---|---|
| Apple M2 Max, 8 threads | 7e6 to 1.0e7 |
| H100, no bullet | 2.2e8 to 3.2e8 |
| H100, bullet and fine baffle bores | 1.5e8 |
| Apple M4 Pro, 12 threads, bullet in the barrel, 1.9M / 18M cells | 1.1e7 / 1.5e7 |
| Apple M4 Pro through Metal, same cases with `amr.max_grid_size=128 amr.grid_eff=0.7`, 2.2M / 23M cells | 1.4e7 / 3.0e7 |
| Apple M4 Pro through Metal, 1.9M cells in the usual 32-cell boxes | 2.6e6 |
| Apple M2 Max through Metal, bullet in the barrel and first chamber, 10M cells in 128-cell boxes, other apps using the GPU too | 1.5e7 |

The M4 Pro rows were measured before the solver followed outside air, which added a ninth value per cell. They are the first 300 steps (60 on the larger grid) of a 9mm bullet case on the made-up can from `ssim geometry plain`, with friction, heat and recording on. **Metal needs the larger boxes, and small cases are faster on the CPU:** the 30 test cases took 85 minutes on Metal against 22 on the CPU in single precision, run side by side, and the gap test alone 36 minutes against 3. The host measuring the bullet's cells on one thread every step is the likely cause there; it was not timed. On the M2 Max the 32 cases took 103 minutes on Metal.

The M4 Pro's Metal figures were measured with AMReX's usual memory reserve, which slows Metal down ([README.md](README.md)). The M2 Max's were measured with a small one.

Not tested: several GPUs at once, and other GPUs beyond a short speed check.
