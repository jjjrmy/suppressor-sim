"""Cartridge and powder files: loading, checking and turning a load into a `Shot`."""

import hashlib
from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from ssim.ballistics.bullet import Bullet
from ssim.ballistics.model import HeatLoss, Powder, Resistance, Shot
from ssim.ballistics.units import (
    FOOT,
    GRAIN,
    INCH,
    MPA,
    PSI,
    WATER_DENSITY,
    circle_area,
)

TWIST_DIRECTIONS = ("right", "left")
PROVENANCE_KINDS = ("published", "estimated", "fitted")
DATA_DIR = Path(__file__).resolve().parents[3] / "data"


@dataclass(frozen=True)
class Load:
    id: str
    bullet: Bullet
    powder_id: str
    charge: float
    overall_length: float
    test_barrel: float
    velocity: float | None
    pressure: float | None
    fitted: bool = True


@dataclass(frozen=True)
class BarrelGain:
    """How much faster a similar factory round is from a longer barrel."""

    load_id: str
    barrel: float
    reference: float
    ratio: float


@dataclass(frozen=True)
class Cartridge:
    id: str
    name: str
    path: Path
    sha256: str
    case_volume: float
    case_length: float
    max_average_pressure: float
    bore_diameter: float
    groove_diameter: float
    bore_area: float
    twist: float
    twist_direction: str
    default_barrel: float
    resistance: Resistance
    primer_gas: float
    heat: HeatLoss
    burn_rate_multiplier: float
    loads: dict[str, Load]
    gains: tuple[BarrelGain, ...] = ()

    def load(self, load_id: str) -> Load:
        if load_id not in self.loads:
            raise ValueError(f"{self.id} has no load {load_id!r}; it has {', '.join(self.loads)}")
        return self.loads[load_id]

    def chamber(self, load: Load) -> tuple[float, float]:
        """Volume behind the seated bullet, and the length from the breech to its base."""
        base_start = load.overall_length - load.bullet.length_m
        seated = max(0.0, self.case_length - base_start)
        return self.case_volume - seated * circle_area(load.bullet.diameter_m), base_start

    def shot(self, load: Load, powder: Powder, barrel_length: float | None = None,
             gradient: str = "lagrange") -> Shot:
        chamber_volume, base_start = self.chamber(load)
        return Shot(
            bullet=load.bullet, powder=replace(powder, rate=powder.rate * self.burn_rate_multiplier), charge=load.charge,
            chamber_volume=chamber_volume,
            base_start=base_start,
            barrel_length=barrel_length or load.test_barrel,
            bore_area=self.bore_area, resistance=self.resistance, heat=self.heat,
            primer_gas=self.primer_gas, gradient=gradient,
        )


@dataclass(frozen=True)
class PowderFile:
    powder: Powder
    name: str
    path: Path
    sha256: str


MOLAR_MASS_TOLERANCE = 0.005


def _read(path: Path) -> tuple[dict, str]:
    raw = path.read_bytes()
    document = yaml.safe_load(raw)
    if document.get("id") != path.stem:
        raise ValueError(f"{path.name}: id {document.get('id')!r} doesn't match the file name")
    return document, hashlib.sha256(raw).hexdigest()


def _check_provenance(where: str, values: dict, provenance: dict, sources: dict) -> None:
    """Every number needs a note saying where it came from."""
    for field in values:
        note = provenance.get(field)
        if note is None:
            raise ValueError(f"{where}: {field} has no provenance")
        if note.get("kind") not in PROVENANCE_KINDS:
            raise ValueError(f"{where}: provenance of {field} must be one of {PROVENANCE_KINDS}")
        if note["kind"] == "published" and "source" not in note:
            raise ValueError(f"{where}: {field} is marked published but names no source")
        if "source" in note and note["source"] not in sources:
            raise ValueError(f"{where}: unknown source {note['source']!r}")


def load_powder(powder_id: str, data_dir: Path = DATA_DIR) -> PowderFile:
    path = data_dir / "powders" / f"{powder_id}.yaml"
    doc, digest = _read(path)
    values = doc["thermochemistry"] | doc["burn"]
    _check_provenance(path.name, values, doc["provenance"], doc["sources"])
    powder = Powder(
        id=doc["id"],
        impetus=values["impetus_J_per_kg"],
        flame_temperature=values["flame_temperature_K"],
        covolume=values["covolume_m3_per_kg"],
        gamma=values["gamma"],
        solid_density=values["solid_density_kg_per_m3"],
        rate=values["rate_at_100MPa_per_s"],
        exponent=values["pressure_exponent"],
        deterrence=values["deterrence"],
        taper=values["grain_taper"],
    )
    if abs(powder.molar_mass / values["molar_mass_kg_per_mol"] - 1) > MOLAR_MASS_TOLERANCE:
        raise ValueError(f"{path.name}: molar mass doesn't match impetus and flame temperature")
    return PowderFile(powder=powder, name=doc["name"], path=path, sha256=digest)


def _bullet(bullet_id: str, doc: dict) -> Bullet:
    nose, base = doc["nose"], doc["base"]
    return Bullet(
        id=bullet_id,
        mass_kg=doc["weight_gr"] * GRAIN,
        diameter_m=doc["diameter_in"] * INCH,
        length_m=doc["length_in"] * INCH,
        nose=nose["shape"],
        nose_length_m=nose["length_in"] * INCH,
        meplat_diameter_m=nose["meplat_in"] * INCH,
        base=base["shape"],
        tail_length_m=base.get("tail_length_in", 0) * INCH,
        tail_diameter_m=base.get("tail_diameter_in", 0) * INCH,
        length_estimated=doc["length_kind"] != "published",
    )


def load_cartridge(cartridge_id: str, data_dir: Path = DATA_DIR) -> Cartridge:
    path = data_dir / "cartridges" / f"{cartridge_id}.yaml"
    doc, digest = _read(path)
    sources, dims, model = doc["sources"], doc["dimensions"], doc["model"]
    _check_provenance(path.name, dims | model, doc["provenance"], sources)
    if dims["twist_in"] <= 0 or dims["twist_direction"] not in TWIST_DIRECTIONS:
        raise ValueError(f"{path.name}: twist_in must be positive and twist_direction one of {TWIST_DIRECTIONS}")
    bullets = {}
    for key, value in doc["bullets"].items():
        if value.get("length_kind") not in PROVENANCE_KINDS:
            raise ValueError(f"{path.name}: bullet {key} must say if its length is published or estimated")
        bullets[key] = _bullet(key, value)
    loads = {}
    for item in doc["loads"]:
        if item["source"] not in sources:
            raise ValueError(f"{path.name}: load {item['id']} names an unknown source")
        velocity, pressure = item.get("velocity_fps"), item.get("pressure_psi")
        loads[item["id"]] = Load(
            id=item["id"], bullet=bullets[item["bullet"]], powder_id=item["powder"],
            charge=item["charge_gr"] * GRAIN,
            overall_length=item["overall_length_in"] * INCH,
            test_barrel=item.get("test_barrel_in", dims["test_barrel_in"]) * INCH,
            velocity=velocity and velocity * FOOT, pressure=pressure and pressure * PSI,
            fitted="excluded_from_fit" not in item,
        )
    gains = []
    for item in doc.get("barrel_gains", []):
        if item["source"] not in sources or item["load"] not in loads:
            raise ValueError(f"{path.name}: a barrel gain names an unknown source or load")
        gains.append(BarrelGain(
            item["load"], item["barrel_in"] * INCH, item["reference_in"] * INCH,
            item["velocity_fps"] / item["reference_velocity_fps"],
        ))
    return Cartridge(
        id=doc["id"], name=doc["name"], path=path, sha256=digest,
        case_volume=dims["case_capacity_grH2O"] * GRAIN / WATER_DENSITY,
        case_length=dims["case_length_in"] * INCH,
        max_average_pressure=dims["max_average_pressure_psi"] * PSI,
        bore_diameter=dims["bore_diameter_in"] * INCH,
        groove_diameter=dims["groove_diameter_in"] * INCH,
        bore_area=dims["bore_groove_area_in2"] * INCH**2,
        twist=dims["twist_in"] * INCH, twist_direction=dims["twist_direction"],
        default_barrel=dims["default_barrel_in"] * INCH,
        resistance=Resistance(
            start=model["start_pressure_MPa"] * MPA,
            engraving=model["engraving_pressure_MPa"] * MPA,
            engraving_length=model["engraving_length_mm"] / 1000,
            bore=model["bore_friction_MPa"] * MPA,
        ),
        primer_gas=model["primer_gas_mg"] * 1e-6,
        heat=HeatLoss(factor=model["heat_loss_factor"]),
        burn_rate_multiplier=model["burn_rate_multiplier"],
        loads=loads,
        gains=tuple(gains),
    )


def cartridge_ids(data_dir: Path = DATA_DIR) -> list[str]:
    return sorted(p.stem for p in (data_dir / "cartridges").glob("*.yaml"))
