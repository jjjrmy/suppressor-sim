# Hand-off contract

The barrel model writes two files, and the solver reads them. This page is the **single source of truth** for that interface. Any change goes through both owners (`ballistics` and `solver`), updates this page and raises `schema_version`.

- `handoff.json`: everything the solver needs to start and to move the bullet
- `history.csv`: the full in-bore time history, for plots and checks

Schema version: **2**. Version 2 added the rifling twist. The solver still reads version 1, but can't spin its bullet.

Coupling: **one-way in the bore, two-way after it.** Up to the last `motion` sample the solver moves the bullet along the prescribed path. From there the solver's own gas pushes it, using `bullet.mass_kg` (`bullet.free=1`, on in `make_case.py`). `bullet.free=0` keeps the last velocity, as every run before this did. No field changed, so the version stays 2.

## Conventions

- **Units are SI** everywhere: m, s, kg, Pa, K. Every numeric field name ends in its unit. Geometry files stay in mm, so the solver converts them.
- **Position `x`** is measured along the bore axis **from the muzzle plane**, positive toward the exit. Inside the bore, `x` is negative. The hand-off therefore doesn't depend on which can is fitted. To place it in the geometry frame:

  `z_mm = muzzle_z_mm + 1000 * x_m`

- The **breech face** is at `x = -barrel_length_m`. Barrel length is measured from the breech face to the muzzle, so it includes the chamber.
- **Bullet position** means the position of its **base**, unless a field says `nose`.
- **Time** `t = 0` is ignition in the barrel model. Solver time is `t - handoff.t_s`.
- **Pressures are absolute.**
- **Paths** are relative to `handoff.json`. Neither file contains absolute paths or secrets.
- Arrays in one block all have the same length, with `x_m` or `t_s` strictly increasing.
- JSON has no NaN or infinity. Unknown optional values are `null`.

## `handoff.json`

### Top level

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | int | `2` |
| `source` | object | What produced the file |
| `barrel` | object | Bore geometry |
| `bullet` | object | Shape and mass |
| `gas` | object | Propellant gas properties |
| `air` | object | Air properties and ambient state |
| `handoff` | object | The hand-off instant |
| `behind` | object | Gas profile from breech to bullet base |
| `ahead` | object | Air profile from bullet nose to muzzle |
| `motion` | object | Bullet motion after the hand-off |
| `history_file` | string | `"history.csv"` |

### `source`

| Field | Meaning |
|---|---|
| `ssim_version` | Version of the `ssim` package |
| `cartridge_id`, `load_id`, `powder_id` | Ids from the data files |
| `cartridge_sha256`, `powder_sha256` | Hashes of the data files used |
| `charge_scale` | Only with `--velocity-fps`: how far the powder charge was scaled to match the measured velocity |
| `gradient_model` | `"lagrange"` or `"pidduck_kent"` |

### `barrel`

| Field | Meaning |
|---|---|
| `barrel_length_m` | Breech face to muzzle |
| `bore_diameter_m`, `groove_diameter_m` | From the cartridge file |
| `bore_area_m2` | Effective area the model uses to push the bullet |
| `twist_m_per_turn` | Barrel length for one full turn of the rifling, positive |
| `twist_direction` | `"right"` or `"left"`. A right-hand twist turns the bullet clockwise seen from the breech, which is positive rotation about `x` |

### `bullet`

| Field | Meaning |
|---|---|
| `mass_kg` | |
| `diameter_m`, `length_m` | |
| `outline_m` | `[[s, r], ...]`: the outline as a body of revolution |

In `outline_m`, `s` is the distance forward from the base and `r` is the radius. `s` never decreases, so two points with the same `s` make a flat step. The first point is `[0, 0]` and the last is at `s = length_m`. A hollow point is closed over as a flat tip, because its cavity can't be written this way.

### `gas`

The propellant gas follows the Noble–Abel equation of state with constant properties:

`p * (1/rho - b) = R * T`

| Field | Meaning |
|---|---|
| `gamma` | Ratio of specific heats |
| `R_J_per_kgK` | Specific gas constant |
| `covolume_m3_per_kg` | `b` above |

### `air`

Air is an ideal gas.

| Field | Meaning |
|---|---|
| `gamma`, `R_J_per_kgK` | |
| `p_Pa`, `T_K`, `rho_kg_per_m3` | Ambient state, also used outside the barrel |

### `handoff`

The hand-off happens when the bullet's **base** is `distance_to_muzzle_m` before the muzzle. The distance is configurable, and the default is **0.050 m**.

| Field | Meaning |
|---|---|
| `t_s` | Barrel-model time of the hand-off |
| `distance_to_muzzle_m` | Positive |
| `x_base_m` | Equal to `-distance_to_muzzle_m` |
| `v_m_per_s` | Bullet velocity |
| `breech_pressure_Pa`, `base_pressure_Pa` | |
| `mean_gas_T_K` | |
| `burnt_fraction` | 0 to 1 |
| `gas_mass_kg` | Propellant gas in the barrel, without unburnt powder |

### `behind`

The gas profile between the breech face and the bullet base, from the Lagrange or Pidduck–Kent gradient.

| Field | Meaning |
|---|---|
| `x_m` | From `-barrel_length_m` to `handoff.x_base_m`, both ends included |
| `rho_kg_per_m3`, `u_m_per_s`, `p_Pa`, `T_K` | Gas state at each station |
| `area_m2` | Flow area the model assumes at each station |

- Each station satisfies the Noble–Abel equation above.
- `u` is 0 at the breech and equals the bullet velocity at the base.
- `rho` is the gas phase only. Integrating `rho * area` over `x` gives `gas_mass_kg`.
- `area_m2` differs between the chamber and the bore: pistol chambers come out narrower, a .223 chamber wider. `ssim geometry prep` cuts the same chamber into `barrel.stl`. The solver reports the mass it actually starts with next to `gas_mass_kg`, and stops if they differ by more than about 2%.
- Unburnt powder at the hand-off is ignored. The barrel model warns when `burnt_fraction` is below 0.99.

### `ahead`

**The precursor is understated at the default 50 mm.** The air ahead starts still, and the solver only builds up the pushed column over the last 50 mm. A real one fills the barrel ahead of the bullet, at 3.5 to 4.5 bar for 9mm. `--ahead piston_shock --distance-mm 200` has it, at a higher run cost. The default is `ambient`, because at 50 mm the pushed column has already left the muzzle with most loads.

The air between the bullet nose and the muzzle, including any precursor shock.

| Field | Meaning |
|---|---|
| `model` | `"ambient"` (air at rest) or `"piston_shock"` |
| `x_m` | From the nose position to `0`, both ends included |
| `rho_kg_per_m3`, `u_m_per_s`, `p_Pa`, `T_K` | Air state at each station |

If the nose is already at or past the muzzle at the hand-off, all of these arrays are empty and the solver uses the ambient state. A shock that has already left the muzzle can't be represented, so the barrel model must raise an error and ask for a larger `distance_to_muzzle_m`.

### `motion`

| Field | Meaning |
|---|---|
| `t_s` | Barrel-model time. The first value is `handoff.t_s` |
| `x_base_m` | The first value is `handoff.x_base_m`, the last is `0` (base at the muzzle) |
| `v_m_per_s` | Bullet velocity |

Between samples, use a cubic Hermite interpolation of `x_base_m` with `v_m_per_s` as its slope. After the last sample the gas decides, or with `bullet.free=0` the bullet keeps the **last velocity, constant**.

The bullet's spin follows from the twist, in rad/s: `2 * pi * v / twist_m_per_turn`, negative for a left-hand twist. After the muzzle it stays constant, because air slows it far too little to matter within a few milliseconds.

## `history.csv`

Comma-separated, with one header row. It covers ignition to the base reaching the muzzle, with at least one row at the hand-off instant.

| Column | Meaning |
|---|---|
| `t_s` | Time since ignition |
| `x_base_m` | Bullet base position, from the muzzle |
| `v_m_per_s` | Bullet velocity |
| `breech_pressure_Pa` | |
| `base_pressure_Pa` | |
| `mean_gas_T_K` | |
| `burnt_fraction` | 0 to 1 |

## Bullet and bore overlap

A real bullet is engraved by the rifling, so its diameter is slightly larger than the smooth bore in `barrel.stl` (8.917 mm in the examples). While any part of the bullet's bearing surface is in the bore, the solver treats that part as **sealing the bore**: no gas passes it. The hand-off always carries the true, unengraved outline.

## Example

Shape only. The numbers are placeholders, not model output, and the arrays are shortened.

```json
{
  "schema_version": 2,
  "source": {
    "ssim_version": "0.1.0",
    "cartridge_id": "example",
    "load_id": "example-load",
    "powder_id": "example-powder",
    "cartridge_sha256": "…",
    "powder_sha256": "…",
    "gradient_model": "lagrange"
  },
  "barrel": {
    "barrel_length_m": 0.4,
    "bore_diameter_m": 0.009,
    "groove_diameter_m": 0.009,
    "bore_area_m2": 6.36e-5,
    "twist_m_per_turn": 0.254,
    "twist_direction": "right"
  },
  "bullet": {
    "mass_kg": 0.01,
    "diameter_m": 0.009,
    "length_m": 0.016,
    "outline_m": [[0, 0], [0, 0.0045], [0.01, 0.0045], [0.016, 0]]
  },
  "gas": { "gamma": 1.25, "R_J_per_kgK": 350, "covolume_m3_per_kg": 0.001 },
  "air": {
    "gamma": 1.4,
    "R_J_per_kgK": 287,
    "p_Pa": 101325,
    "T_K": 293.15,
    "rho_kg_per_m3": 1.204
  },
  "handoff": {
    "t_s": 0.001,
    "distance_to_muzzle_m": 0.05,
    "x_base_m": -0.05,
    "v_m_per_s": 300,
    "breech_pressure_Pa": 1.0e7,
    "base_pressure_Pa": 0.9e7,
    "mean_gas_T_K": 1500,
    "burnt_fraction": 1.0,
    "gas_mass_kg": 0.0003
  },
  "behind": {
    "x_m": [-0.4, -0.05],
    "rho_kg_per_m3": [0, 0],
    "u_m_per_s": [0, 300],
    "p_Pa": [0, 0],
    "T_K": [0, 0],
    "area_m2": [0, 0]
  },
  "ahead": {
    "model": "ambient",
    "x_m": [-0.034, 0],
    "rho_kg_per_m3": [1.204, 1.204],
    "u_m_per_s": [0, 0],
    "p_Pa": [101325, 101325],
    "T_K": [293.15, 293.15]
  },
  "motion": {
    "t_s": [0.001, 0.00116],
    "x_base_m": [-0.05, 0],
    "v_m_per_s": [300, 305]
  },
  "history_file": "history.csv"
}
```
