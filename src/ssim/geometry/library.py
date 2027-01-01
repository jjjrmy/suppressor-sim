"""Threads and mounts: loading, checking, the form schema and generic parts.

Mount frame: s = 0 is the face the barrel shoulder rests on, +s points toward the exit, mm.
"""

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ssim.geometry.fields import FIELDS, REGISTERS, check_fields

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
INCH = 25.4
KINDS = ("adapter", "hub_direct", "hub_qd", "direct_thread")
MIN_WALL = 1.2


@dataclass(frozen=True)
class Thread:
    id: str
    name: str
    major_mm: float
    pitch_mm: float
    left_hand: bool
    barrel_length_mm: float
    estimate: bool = True
    length_by_class: dict = field(default_factory=dict)
    aliases: tuple[str, ...] = ()
    typical_use: str = ""
    source: str = ""

    @property
    def internal_minor_mm(self) -> float:
        """Basic minor diameter of the female thread (ASME B1.1 and ISO 68-1 share the profile)."""
        return self.major_mm - 1.082532 * self.pitch_mm

    @property
    def external_minor_mm(self) -> float:
        return self.major_mm - 1.226869 * self.pitch_mm

    def length_for(self, cartridge_class: str | None) -> tuple[float, bool]:
        """Typical shoulder-to-muzzle length for a cartridge class, and whether it is an estimate."""
        entry = self.length_by_class.get(cartridge_class)
        return (entry["mm"], bool(entry.get("estimate"))) if entry else (self.barrel_length_mm, self.estimate)

    @property
    def longest_mm(self) -> float:
        return max([self.barrel_length_mm, *(e["mm"] for e in self.length_by_class.values())])

    def mates(self, other: "Thread") -> bool:
        return (abs(self.major_mm - other.major_mm) < 0.05 and abs(self.pitch_mm - other.pitch_mm) < 0.01
                and self.left_hand == other.left_hand)

    def fits_hole(self, radius: float) -> bool:
        """Could a hole of this radius be the female thread, drawn at any size from tap drill to clearance?"""
        return self.internal_minor_mm / 2 - 0.6 <= radius <= self.major_mm / 2 + 0.6


DEVICE_FIELDS = {
    "length_mm": ("Device length", 10, 120, None, True, "Barrel seat to the tip"),
    "od_mm": ("Device OD", 12, 45, None, True, "Largest diameter"),
    "bore_mm": ("Device bore", 5, 25, None, True, "Bore the bullet passes"),
    "slot_count": ("Slots", 0, 12, 0, False, "Slots or gaps between prongs"),
    "slot_width_mm": ("Slot width", 0, 15, 0.0, False, ""),
    "slot_length_mm": ("Slot length", 0, 80, 0.0, False, "Measured back from the tip"),
}


@dataclass(frozen=True)
class Mount:
    id: str
    name: str
    kind: str
    barrel_thread: Thread
    can_thread: Thread
    dimensions: dict
    brand: str | None = None
    part_number: str | None = None
    internal_steps: tuple[dict, ...] = ()
    device: dict | None = None
    stl: Path | None = None
    stl_units: str | None = None
    provenance: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    note: str = ""
    registers_on: str = "shoulder"

    def __getattr__(self, name: str):
        if name in FIELDS:
            return self.dimensions[name]
        raise AttributeError(name)

    @property
    def front_mm(self) -> float:
        end = self.seat_offset_mm + self.can_thread_length_mm + self.nose_length_mm
        return max(end, self.device["length_mm"]) if self.device else end

    @property
    def estimated(self) -> list[str]:
        return sorted(k for k, v in self.provenance.items() if v.get("estimate"))


def _key(text: str) -> str:
    text = re.sub(r"(?<=\d)(?=[½⅝⅜¾])", "-", text.strip().lower()).replace("×", "x").replace("½", "1/2").replace("⅝", "5/8").replace("⅜", "3/8").replace("¾", "3/4")
    text = re.sub(r"^1[\s-]+(?=\d/\d)", "1-", text)
    text = re.sub(r"(?<=[\d.])\s*(?:x|-)\s*(?=[\d.]+\s*(?:lh|rh)?$)", "x", text)
    return re.sub(r"\s+|rh$|^m(?=\d)", "", text)


def load_threads(data_dir: Path = DATA_DIR) -> dict[str, Thread]:
    path = data_dir / "threads" / "threads.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    threads = {}
    for item in doc["threads"]:
        if item["source"] not in doc["sources"]:
            raise ValueError(f"{path.name}: thread {item['id']} names an unknown source")
        length = item["barrel_length"]
        by_class = length.get("by_class", {})
        if any(not e.get("estimate") and e.get("source") not in doc["sources"] for e in (length, *by_class.values())):
            raise ValueError(f"{path.name}: barrel length of {item['id']} needs a source or estimate: true")
        threads[item["id"]] = Thread(
            id=item["id"], name=item["name"],
            major_mm=item["major_mm"] if "major_mm" in item else item["major_in"] * INCH,
            pitch_mm=item["pitch_mm"] if "pitch_mm" in item else INCH / item["tpi"],
            left_hand=item["hand"] == "left", barrel_length_mm=length["mm"], estimate=bool(length.get("estimate")),
            length_by_class=by_class,
            aliases=tuple(item.get("aliases", ())), typical_use=item.get("typical_use", ""),
            source=doc["sources"][item["source"]]["url"],
        )
    return threads


def find_thread(ref: str | dict, threads: dict[str, Thread]) -> Thread:
    if isinstance(ref, dict):
        try:
            major, pitch = float(ref["major_mm"]), float(ref["pitch_mm"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("a custom thread needs major_mm and pitch_mm") from None
        if not (5 <= major <= 60 and 0.3 <= pitch <= 4):
            raise ValueError(f"custom thread {major:g} x {pitch:g} mm is out of range")
        left = ref.get("hand", "right") == "left"
        name = f"M{major:g}x{pitch:g}{' LH' if left else ''}"
        return Thread(id=name, name=name, major_mm=major, pitch_mm=pitch, left_hand=left,
                      barrel_length_mm=float(ref.get("barrel_length_mm", 12.7)))
    wanted = _key(str(ref))
    for thread in threads.values():
        if wanted in map(_key, (thread.id, thread.name, *thread.aliases)):
            return thread
    raise ValueError(f"unknown thread {ref!r}; known: {', '.join(threads)}")


def build_mount(doc: dict, threads: dict[str, Thread], barrel_thread: str | dict | None = None,
                base: Path | None = None, custom: bool = False) -> Mount:
    """Check one entry and pick its variant for `barrel_thread`. `custom` entries need no provenance."""
    where = doc.get("id") or "custom mount"
    for name in ("id", "name", "kind", "can_thread", "barrel_threads", "dimensions"):
        if not doc.get(name):
            raise ValueError(f"{where}: {name} is missing")
    if doc["kind"] not in KINDS:
        raise ValueError(f"{where}: kind must be one of {', '.join(KINDS)}")

    if doc.get("registers_on", "shoulder") not in REGISTERS:
        raise ValueError(f"{where}: registers_on must be one of {', '.join(REGISTERS)}")

    offered = doc["barrel_threads"]
    if isinstance(offered, list):
        variants = [(find_thread(ref, threads), {}) for ref in offered]
    else:
        variants = [(find_thread(ref, threads), change or {}) for ref, change in offered.items()]
    if barrel_thread is None:
        if len(variants) > 1:
            raise ValueError(f"{where}: comes in {', '.join(t.id for t, _ in variants)}; choose the barrel thread")
        thread, change = variants[0]
    else:
        wanted = find_thread(barrel_thread, threads)
        match = [v for v in variants if v[0].mates(wanted)]
        if not match:
            raise ValueError(f"{where}: not offered in {wanted.id}, only {', '.join(t.id for t, _ in variants)}")
        thread, change = match[0]

    provenance = copy.deepcopy(doc.get("provenance", {})) | change.get("provenance", {})
    given = doc["dimensions"] | change.get("dimensions", {})
    dims = check_fields(where, given, FIELDS)
    device = doc.get("device")
    if device:
        device_given = device | change.get("device", {})
        given = given | {f"device.{k}": v for k, v in device_given.items()}
        device = check_fields(f"{where} device", device_given, DEVICE_FIELDS)
    if not custom:
        for name in (*given, "barrel_threads", "can_thread"):
            origin = provenance.get(name)
            if origin is None:
                raise ValueError(f"{where}: {name} has no provenance")
            if origin.get("estimate"):
                if not origin.get("note"):
                    raise ValueError(f"{where}: the estimate for {name} must say how it was made")
            elif origin.get("source") not in doc.get("sources", {}):
                raise ValueError(f"{where}: {name} needs a known source or estimate: true")

    can_thread = find_thread(doc["can_thread"], threads)
    steps = tuple(doc.get("internal_steps", ()))
    for step in steps:
        if not (step["from_mm"] < step["to_mm"] and 0 < step["diameter_mm"] < 60):
            raise ValueError(f"{where}: bad internal step {step}")
    dims.setdefault("nose_od_mm", round(can_thread.external_minor_mm - 0.4, 3))
    stl = doc.get("stl")
    if stl is not None:
        stl = Path(stl)
        stl = stl if stl.is_absolute() or base is None else base / stl
    mount = Mount(
        id=doc["id"], name=doc["name"], kind=doc["kind"], barrel_thread=thread, can_thread=can_thread, dimensions=dims,
        brand=doc.get("brand"), part_number=doc.get("part_number"), internal_steps=steps, device=device, stl=stl,
        stl_units=doc.get("stl_units"), provenance=provenance, sources=doc.get("sources", {}), note=doc.get("note", ""),
        registers_on=doc.get("registers_on", "shoulder"),
    )
    if stl is None:
        _check_walls(where, mount)
    return mount


def _check_walls(where: str, m: Mount) -> None:
    if m.seat_offset_mm + m.rear_overhang_mm < 0:
        raise ValueError(f"{where}: the can seat is behind the back of the mount")
    if m.bore_mm > m.can_thread.external_minor_mm - 1:
        raise ValueError(f"{where}: a {m.bore_mm:g} mm bore leaves no wall inside {m.can_thread.id}")
    if m.device:
        if m.device["bore_mm"] >= m.device["od_mm"] - 2:
            raise ValueError(f"{where}: the device bore leaves no wall")
        if m.barrel_thread_depth_mm >= m.device["length_mm"]:
            raise ValueError(f"{where}: the device thread is deeper than the device")
        if m.device["slot_length_mm"] > m.device["length_mm"] - m.barrel_thread_depth_mm:
            raise ValueError(f"{where}: the device slots reach its thread")
        return
    nested = m.barrel_thread_depth_mm > m.seat_offset_mm + 0.01
    if nested and m.barrel_thread.major_mm > m.can_thread.external_minor_mm - 1:
        raise ValueError(f"{where}: the {m.barrel_thread.id} hole doesn't fit inside the {m.can_thread.id} thread")
    if m.barrel_thread_depth_mm > m.front_mm + 0.01:
        raise ValueError(f"{where}: the barrel thread is deeper than the mount")


def generic_mount(barrel: Thread, can: Thread) -> Mount:
    """A plain adapter between any two threads. Every number is a rule of thumb."""
    if barrel.mates(can):
        raise ValueError(f"no adapter is needed from {barrel.id} to {can.id}")
    hub = can.id == "1-3/8x24"
    if barrel.major_mm > 30:
        raise ValueError(f"{barrel.id} is a can thread, not a barrel thread")
    depth = barrel.longest_mm + 0.25
    can_length = 10.92 if hub else can.barrel_length_mm
    bore = round(min(barrel.internal_minor_mm, can.external_minor_mm - 2 * MIN_WALL), 2)
    if barrel.major_mm <= can.external_minor_mm - 2 * MIN_WALL:
        seat = 5.08
        nose = max(0.0, depth - seat - can_length)
    else:
        seat, nose = depth + 2.0, 0.0
    flange = 38.1 if hub else round(max(barrel.major_mm, can.major_mm) + 6, 1)
    dims = {"barrel_thread_depth_mm": depth, "seat_offset_mm": seat, "can_thread_length_mm": can_length,
            "flange_od_mm": flange, "bore_mm": bore, "nose_length_mm": nose}
    rules = {
        "barrel_thread_depth_mm": "The typical barrel thread length plus 0.25 mm",
        "seat_offset_mm": "A 0.2 in flange, like Ecco Machine's HUB parts, when the barrel thread nests inside the can thread; else the threads sit end to end",
        "can_thread_length_mm": "0.43 in for HUB, the length Ecco Machine publishes; else the thread's typical length",
        "flange_od_mm": "1.5 in for HUB, else 6 mm over the larger thread",
        "bore_mm": "Drilled through at the barrel thread's root, less if the male thread's wall would be under 1.2 mm",
        "nose_length_mm": "Only as long as the barrel thread needs",
    }
    return build_mount({
        "id": f"generic:{barrel.id}:{can.id}", "name": f"Generic {barrel.name} to {can.name}",
        "kind": "hub_direct" if hub else "adapter", "barrel_threads": [barrel.id], "can_thread": can.id,
        "dimensions": dims, "provenance": {k: {"estimate": True, "note": v} for k, v in rules.items()},
    }, {barrel.id: barrel, can.id: can}, custom=True)


# Pairs worth listing. Any other pair of library threads also works by id.
GENERIC_ADAPTERS = (
    ("1/2x28", "5/8x24"), ("1/2x28", "3/4x16"), ("1/2x28", "M13.5x1LH"), ("M13.5x1LH", "1/2x28"), ("M14x1LH", "1/2x28"),
    ("M14x1LH", "5/8x24"), ("1/2x36", "1/2x28"), ("1/2x36", "5/8x24"), ("3/8x24", "1/2x28"), ("5/8x32", "5/8x24"),
    ("M15x1", "5/8x24"), ("M18x1", "5/8x24"), ("5/8x24", "3/4x16"),
)


def read_entries(data_dir: Path = DATA_DIR) -> dict[str, dict]:
    entries = {}
    for path in sorted((data_dir / "mounts").glob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        if doc.get("id") != path.stem:
            raise ValueError(f"{path.name}: id {doc.get('id')!r} doesn't match the file name")
        entries[doc["id"]] = doc
    return entries


def _with_base(doc: dict, data_dir: Path) -> dict:
    """An entry may start from a library mount and replace the numbers someone has measured."""
    if not isinstance(doc, dict):
        raise ValueError("a custom mount must be a set of named fields")
    if "base" not in doc:
        return doc
    entries = read_entries(data_dir)
    if doc["base"] not in entries:
        raise ValueError(f"unknown base mount {doc['base']!r}")
    out = copy.deepcopy(entries[doc["base"]])
    measured = {"source": "user", "note": "Entered by the user"}
    out.setdefault("sources", {})["user"] = {"title": "Entered by the user", "url": "-"}
    changes = {k: doc.get(k) or {} for k in ("dimensions", "device")}
    if changes["device"] and not out.get("device"):
        raise ValueError(f"{doc['base']} has no muzzle device")
    variants = [out] + [v for v in out["barrel_threads"].values() if v]
    for i, variant in enumerate(variants):
        for group, values in changes.items():
            if values and (i == 0 or group in variant):
                variant[group] = variant.get(group, {}) | values
    out["provenance"] |= {k: measured for k in changes["dimensions"]} | {f"device.{k}": measured for k in changes["device"]}
    out["id"], out["name"] = doc.get("id", f"{doc['base']}-measured"), doc.get("name", f"{out['name']} (measured)")
    return out


def load_mount(ref: str | Path | dict, barrel_thread: str | dict | None = None, data_dir: Path = DATA_DIR) -> Mount:
    """`ref` is a library id, `generic:<barrel>:<can>`, a YAML/JSON file, or an entry as a dict."""
    threads = load_threads(data_dir)
    if isinstance(ref, dict):
        return build_mount(_with_base(ref, data_dir), threads, barrel_thread, custom=True)
    text = str(ref)
    if text.startswith("generic:"):
        parts = text.split(":")
        if len(parts) != 3:
            raise ValueError("a generic mount is generic:<barrel thread>:<can thread>, e.g. generic:1/2x28:1-3/8x24")
        mount = generic_mount(find_thread(parts[1], threads), find_thread(parts[2], threads))
        if barrel_thread is not None and not mount.barrel_thread.mates(find_thread(barrel_thread, threads)):
            raise ValueError(f"{text} doesn't fit a {barrel_thread} thread")
        return mount
    if Path(text).suffix in (".yaml", ".yml", ".json"):
        path = Path(text)
        return build_mount(_with_base(yaml.safe_load(path.read_text(encoding="utf-8")), data_dir), threads, barrel_thread, base=path.parent, custom=True)
    entries = read_entries(data_dir)
    if text not in entries:
        raise ValueError(f"unknown mount {text!r}; see `ssim mounts list`")
    return build_mount(entries[text], threads, barrel_thread)


def form_schema(data_dir: Path = DATA_DIR) -> dict:
    """JSON Schema for a custom mount. The UI builds its form from this."""
    ids = list(load_threads(data_dir))
    thread = {"oneOf": [
        {"type": "string", "enum": ids},
        {"type": "object", "title": "Custom thread", "required": ["major_mm", "pitch_mm"], "properties": {
            "major_mm": {"type": "number", "minimum": 5, "maximum": 60},
            "pitch_mm": {"type": "number", "minimum": 0.3, "maximum": 4},
            "hand": {"enum": ["right", "left"], "default": "right"},
            "barrel_length_mm": {"type": "number", "default": 12.7}}},
    ]}

    def group(table: dict) -> dict:
        properties = {}
        for name, (title, low, high, default, _, text) in table.items():
            properties[name] = {"type": "number", "title": title, "minimum": low, "maximum": high, "unit": "mm"}
            if not name.endswith("_mm"):
                properties[name].pop("unit")
            if text:
                properties[name]["description"] = text
            if default is not None:
                properties[name]["default"] = default
        return {"type": "object", "properties": properties, "additionalProperties": False,
                "required": [k for k, v in table.items() if v[4]]}

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Custom mount", "type": "object",
        "required": ["id", "name", "kind", "barrel_threads", "can_thread", "dimensions"],
        "description": "To correct a library mount instead, send only base (its id) and the dimensions or device fields that change.",
        "properties": {
            "id": {"type": "string"}, "name": {"type": "string"}, "kind": {"enum": list(KINDS)},
            "barrel_threads": {"type": "array", "minItems": 1, "items": thread},
            "can_thread": thread,
            "registers_on": {"enum": list(REGISTERS), "default": "shoulder",
                             "description": "What stops the barrel: its shoulder on the back of the mount, or its muzzle inside"},
            "dimensions": group(FIELDS),
            "device": group(DEVICE_FIELDS) | {"title": "Muzzle device the mount locks onto"},
            "internal_steps": {"type": "array", "items": {
                "type": "object", "required": ["from_mm", "to_mm", "diameter_mm"], "properties": {
                    "from_mm": {"type": "number"}, "to_mm": {"type": "number"},
                    "diameter_mm": {"type": "number"},
                    "end_diameter_mm": {"type": "number", "description": "Different from diameter_mm for a taper"}}}},
            "stl": {"type": "string", "description": "An STL or STEP file to use instead of the generated solid. "
                    "Bore on Z, +Z toward the exit, z = 0 on the face the barrel shoulder rests on"},
            "stl_units": {"enum": ["mm", "in"], "description": "Default: mm for an STL, and what the file states for STEP"},
        },
    }
