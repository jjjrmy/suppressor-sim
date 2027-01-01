"""The charts under the 3D picture: which ones a results file has, and how they are drawn with characters."""

from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field

import numpy as np

from ssim.tui.looks import BARE, CAN, CHAMBERS, DIM, GRID, LIMIT, PAPER, mixed

PRESSURE, SOUND, HEAT = "Pressure", "Sound", "Heat"
# pressure.json has even steps along the square root of time, up to here.
TRACE_END_MS = 5.0
# Loudness this far under the loudest band is left out.
SPECTRUM_DB = 40


@dataclass
class Line:
    name: str
    colour: int
    x: np.ndarray
    y: np.ndarray


@dataclass
class Chart:
    topic: str
    label: str
    unit: str
    lines: list[Line]
    # Charts on side 0 and side 1 can stand beside each other.
    side: int = 0
    kind: str = "line"
    x_unit: str = "ms"
    # Its time is the playback's, on the timeline's own scale with `warped`.
    timed: bool = False
    warped: bool = False
    log: bool = False
    # Names under the groups of bars
    names: list[str] = field(default_factory=list)
    low: float | None = None
    # Places along x with a name
    marks: list[tuple[float, str]] = field(default_factory=list)
    limit: tuple[float, str] | None = None
    # For a chart that changes with the moment: a number for what it shows then, and its lines.
    frame: Callable[[float], int] | None = None
    at: Callable[[int], list[Line]] | None = None


def share_of(ms: float, ends: tuple[float, float]) -> float:
    """Where a time is on the timeline, 0 to 1. The early, fast part gets more of it."""
    return float(np.clip((ms - ends[0]) / max(ends[1] - ends[0], 1e-9), 0, 1)) ** 0.5


def ms_of(share: float, ends: tuple[float, float]) -> float:
    return ends[0] + share * share * (ends[1] - ends[0])


# --- what a file has --------------------------------------------------------------------------------------------------

def _line(name: str, colour: int, x, y) -> Line | None:
    x, y = np.asarray(x, float), np.asarray(y, float)
    if x.ndim != 1 or x.shape != y.shape:
        return None
    good = np.isfinite(x) & np.isfinite(y)
    return Line(name, colour, x[good], y[good]) if good.sum() > 1 else None


def _pair(make: Callable[[str], tuple]) -> list[Line]:
    """Bare first, so the can is drawn over it"""
    found = []
    for key, name, colour in (("bare", "Bare", BARE), ("can", "Can", CAN)):
        with suppress(KeyError, TypeError, ValueError):
            found.append(_line(name, colour, *make(key)))
    return [line for line in found if line]


def tints(n: int) -> list[int]:
    at = np.linspace(0, len(CHAMBERS) - 1, n)
    return [mixed(CHAMBERS[int(v)], CHAMBERS[min(int(v) + 1, len(CHAMBERS) - 1)], v % 1) for v in at.tolist()]


def inside(live: dict, marks: list) -> Iterator[Chart]:
    """From results/live-can.json"""
    t, chambers = live["t_ms"], live.get("chambers") or []
    lines = [_line({"BC": "Blast"}.get(c["name"], c["name"]), colour, t, c["kPa"]) for c, colour in zip(chambers, tints(len(chambers)))]
    if any(lines):
        yield Chart(PRESSURE, "Inside, each chamber", "kPa", [line for line in lines if line], timed=True, warped=True, marks=marks)
    for key, label, unit, times in (("force_N", "Push on the can", "N", 1), ("gas_g", "Gas held in the can", "g", 1), ("front_K", "Gas leaving the front", "K", 1),
                                    ("air_drawn_in_g", "Outside air drawn in", "mg", 1e3), ("outside_air_g", "Outside air in the can", "mg", 1e3)):
        if live.get(key) and (line := _line("Can", CAN, t, np.array(live[key], float) * times)):
            yield Chart(PRESSURE, label, unit, [line], timed=True, warped=True, marks=marks)


def outside(pressure: dict, marks: list) -> Iterator[Chart]:
    """From results/pressure.json"""
    for key, label in (("front", "Outside, in front"), ("angle", "Outside, at 45°"), ("side", "Outside, to the side")):
        def trace(which: str, key: str = key) -> tuple:
            kpa = pressure[which][key]["kPa"]
            return TRACE_END_MS * ((np.arange(len(kpa)) + 0.5) / len(kpa)) ** 2, kpa

        if lines := _pair(trace):
            yield Chart(PRESSURE, label, "kPa", lines, side=1, timed=True, warped=True, marks=marks)


def heard(waves: dict, results: dict) -> Iterator[Chart]:
    """From results/sound.json and the manifest"""
    for spot, label in (("m1", "Sound wave at 1 m"), ("ear", "Sound wave at the ear")):
        def wave(which: str, spot: str = spot) -> tuple:
            one = waves[which][spot]
            return one["t0_ms"] + one["dt_ms"] * np.arange(len(one["Pa"])), one["Pa"]

        if lines := _pair(wave):
            yield Chart(SOUND, label, "Pa", lines, timed=True)
    bands = {which: ((results.get(which) or {}).get("sound") or {}).get("spectrum") or {} for which in ("can", "bare")}
    lines = _pair(lambda which: (bands[which]["hz"], bands[which]["dB"]))[::-1]
    lines = [line for line in lines if np.array_equal(line.x, lines[0].x)]
    if lines:
        names = [f"{f / 1000:.3g}k" if f >= 1000 else f"{f:g}" for f in lines[0].x]
        yield Chart(SOUND, "Loudness by pitch at 1 m", "dB", lines, side=1, kind="bars", x_unit="Hz", names=names, low=max(line.y.max() for line in lines) - SPECTRUM_DB)


def warmed(heat: dict) -> Iterator[Chart]:
    if parts := heat.get("parts"):
        yield Chart(HEAT, "Heat into each part, one shot", "J", [Line("Can", CAN, np.arange(len(parts)), np.array([p["J"] for p in parts], float))], kind="bars", x_unit="",
                    names=[{"BC": "Blast"}.get(p["name"], p["name"]) for p in parts], low=0.0)
    with suppress(KeyError, TypeError, ValueError):
        string = heat["string"]
        if line := _line(string.get("material") or "Can", CAN, string["shots"], string["K"]):
            limit = (float(string["limit_K"]), "Limit") if string.get("limit_K") else None
            yield Chart(HEAT, "Hottest part, shot after shot", "K", [line], side=1, x_unit="shots", limit=limit)


@dataclass
class Bore:
    """Pressure on the bore's axis at each saved moment, [time, z]"""
    times: np.ndarray
    z: np.ndarray
    kPa: np.ndarray

    def at(self, ms: float) -> int:
        return int(np.abs(self.times - ms).argmin())


def along_bore(can: Bore, bare: Bore | None, muzzle: float, front: float) -> Chart:
    """One picture for each saved moment. The two runs are matched by time."""
    def lines(n: int) -> list[Line]:
        found = [_line("Can", CAN, can.z, can.kPa[n])]
        if bare:
            found.insert(0, _line("Bare", BARE, bare.z, bare.kPa[bare.at(can.times[n])]))
        return [line for line in found if line]

    top = max(float(np.nanmax(one.kPa)) for one in (can, bare) if one)
    low, high = max(float(can.z[0]), muzzle - 30), min(float(can.z[-1]), front + 40)
    whole = [Line("", CAN, np.array([low, high]), np.array([0.0, top]))]
    return Chart(PRESSURE, "Along the bore, now", "kPa", whole, x_unit="mm", log=True, marks=[(muzzle, "Muzzle"), (front, "Exit")], frame=can.at, at=lines)


# --- drawing ----------------------------------------------------------------------------------------------------------

def say(value: float) -> str:
    """Three figures are enough to read"""
    return "0" if abs(value) < 5e-4 else f"{float(f'{value:.3g}'):,.0f}" if abs(value) >= 100 else f"{value:.3g}"


def ticks(low: float, high: float, n: int) -> list[float]:
    """Round figures between two values, about n of them"""
    rough = max(high - low, 1e-12) / max(n, 1)
    ten = 10 ** np.floor(np.log10(rough))
    step = next(m for m in (1, 2, 5, 10) if m * ten >= rough * 0.999) * ten
    return (np.arange(np.ceil(low / step - 1e-9), np.floor(high / step + 1e-9) + 1) * step + 0.0).tolist()


TIMES = (0, 0.1, 0.25, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10)
DECADES = (0, 10, 100, 1_000, 10_000, 100_000)


class Drawn:
    """A chart as characters with their colours. The last row has the figures under it. `focus` is the line that stands out."""

    def __init__(self, chart: Chart, width: int, height: int, ends: tuple[float, float], frame: int = 0, focus: int | None = None) -> None:
        self.chart, self.ends, self.focus = chart, ends, focus
        self.text = np.full((height, width), " ", "<U1")
        self.ink, self.back = np.full((height, width), DIM), np.full((height, width), PAPER)
        lines = chart.at(frame) if chart.at else chart.lines
        rows = height - 1
        if chart.warped:
            self.low, self.high = ends
        else:
            self.low, self.high = (min(float(line.x[0]) for line in chart.lines), max(float(line.x[-1]) for line in chart.lines))
        seen = [line.y[(line.x >= self.low) & (line.x <= self.high)] for line in chart.lines]
        values = np.concatenate([*seen, [chart.limit[0]] if chart.limit else []])
        values = values if len(values) else np.zeros(1)
        top, low = float(values.max()), float(values.min())
        if chart.low is not None:
            low = chart.low
        elif low >= 0 and low < 0.5 * top:
            low = 0.0
        span = (top - low) or abs(top) or 1.0
        self.y_low, self.y_high = (low if low == 0 or chart.low is not None else low - 0.05 * span), top + 0.05 * span
        if self.y_low < 0 < self.y_high and rows > 2:
            # Zero gets the middle of a row, so a line at rest lies on it and next to nothing doesn't look like less.
            under = round(-self.y_low / (self.y_high - self.y_low) * (rows - 1))
            step = max(self.y_high / max(rows - 1 - under, 1), -self.y_low / under if under else 0)
            self.y_low, self.y_high = -under * step, max(rows - 1 - under, 1) * step
        marks = [v for v in DECADES if v <= self.y_high] if chart.log else ticks(self.y_low, self.y_high, max(2, rows // 3))
        self.left = max([len(say(v)) for v in marks] + [3]) + 1
        self.across, self.rows = width - self.left - 1, rows
        if self.across < 8 or rows < 2:
            self.across = 0
            return
        taken = -2
        for value in marks:
            row = int(self._place(value) + 0.5)
            self._put(row, self.left, "─" * self.across, GRID)
            if taken < 0 or taken - row >= 2:
                self._put(row, self.left - 1 - len(say(value)), say(value), DIM)
                taken = row
        for at, name in chart.marks:
            if self.low < at < self.high:
                column = self.column(at)
                self.text[:rows, column], self.ink[:rows, column] = "│", GRID
        if chart.limit:
            self._put(int(self._place(chart.limit[0]) + 0.5), self.left, "╌" * self.across, LIMIT)
        self._bars(lines) if chart.kind == "bars" else self._lines(lines)
        for at, name in chart.marks:
            self._name(self.column(at) + 1, name) if self.low < at < self.high else None
        self._below()

    def _name(self, column: int, name: str) -> None:
        """At the top, where the lines leave room for it"""
        for row in range(min(2, self.rows)):
            if column + len(name) < self.left + self.across and set(self.text[row, column:column + len(name) + 1].tolist()) <= {" ", "─"}:
                return self._put(row, column, name, DIM)

    def _put(self, row: int, column: int, text: str, ink: int) -> None:
        self.text[row, column:column + len(text)], self.ink[row, column:column + len(text)] = list(text), ink

    def _down(self, value):
        """0 at the top, 1 at the bottom"""
        if self.chart.log:
            return 1 - np.log1p(np.maximum(value, 0)) / np.log1p(self.y_high)
        return (self.y_high - value) / (self.y_high - self.y_low)

    def _place(self, value):
        """The row a value is in the middle of, with a fraction"""
        return np.clip(self._down(value), 0, 1) * (self.rows - 1)

    def _along(self, x):
        """0 at the left, 1 at the right"""
        share = (np.asarray(x, float) - self.low) / max(self.high - self.low, 1e-12)
        return np.sign(share) * np.sqrt(np.abs(share)) if self.chart.warped else share

    def column(self, x: float) -> int:
        return self.left + int(np.clip(self._along(x) * self.across, 0, self.across - 1))

    def value_at(self, column: int) -> float:
        share = float(np.clip((column - self.left + 0.5) / max(self.across, 1), 0, 1))
        return self.low + (share * share if self.chart.warped else share) * (self.high - self.low)

    def _lines(self, lines: list[Line]) -> None:
        """Box-drawing characters, because a terminal sets braille dots too far apart to read as a line.

        Unbroken lines. The one in focus goes on top, and the others step back."""
        order = list(range(len(lines)))
        if self.focus is not None:
            order.append(order.pop(self.focus))
        for n in order:
            colour = lines[n].colour if self.focus in (None, n) else mixed(lines[n].colour, PAPER, 0.5)
            before = None
            for column, row in enumerate(self._rows(lines[n]), self.left):
                if row is None:
                    before = None
                    continue
                if before is None or before == row:
                    self.text[row, column] = "─"
                else:
                    up, high, low = row < before, min(row, before), max(row, before)
                    self.text[high + 1:low, column] = "│"
                    self.text[high, column], self.text[low, column] = "╭╯" if up else "╮╰"
                    self.ink[high:low + 1, column] = colour
                self.ink[row, column], before = colour, row

    def _rows(self, line: Line) -> list[int | None]:
        """The row of a line in each column. A column with a peak shows the peak."""
        x, y = self._along(line.x) * self.across, self._place(line.y)
        middle = np.interp(np.arange(self.across) + 0.5, x, y, np.nan, np.nan)
        high, low = middle.copy(), middle.copy()
        on = (x >= 0) & (x < self.across)
        np.fmin.at(high, x[on].astype(int), y[on])
        np.fmax.at(low, x[on].astype(int), y[on])
        around = np.where(np.isfinite(middle), middle, (high + low) / 2)
        found = np.where(around - high >= low - around, high, low)
        return [None if np.isnan(v) else int(v + 0.5) for v in found.tolist()]

    def _bars(self, lines: list[Line]) -> None:
        groups = len(lines[0].y)
        room = self.across / groups
        wide = int(np.clip((int(room) - 1) // len(lines), 1, 4))
        for i in range(groups):
            left = self.left + int(i * room) + max(0, int(room) - wide * len(lines)) // 2
            for k, line in enumerate(lines):
                # Up to the middle of the row that a line at this value would be in
                tall = int(round((self.rows - 0.5 - float(self._place(line.y[i]))) * 8)) if line.y[i] > self.y_low else 0
                at = slice(left + k * wide, min(left + (k + 1) * wide, self.left + self.across))
                full, part = divmod(tall, 8)
                self.text[self.rows - full:self.rows, at], self.back[self.rows - full:self.rows, at] = " ", line.colour
                if part:
                    self.text[self.rows - full - 1, at], self.ink[self.rows - full - 1, at] = " ▁▂▃▄▅▆▇"[part], line.colour

    def _below(self) -> None:
        """Figures or names under the chart, as many as fit"""
        chart, end = self.chart, self.left + self.across
        unit = f" {chart.x_unit}" if chart.x_unit else ""
        if chart.kind == "bars":
            room = self.across / len(chart.names)
            places = [(self.left + int((i + 0.5) * room), name) for i, name in enumerate(chart.names)]
        else:
            found = [t for t in TIMES if self.low <= t <= self.high] if chart.warped else ticks(self.low, self.high, max(2, self.across // 12))
            places = [(self.column(t), f"{t:g}") for t in found]
        room = end - len(unit)
        self._put(self.rows, room, unit, DIM)
        free = 0
        for column, name in places:
            start = max(self.left, column - len(name) // 2) if chart.kind != "bars" else max(self.left, column - (len(name) + 1) // 2 + (len(name) % 2))
            if start >= free and start + len(name) <= room:
                self._put(self.rows, start, name, DIM)
                free = start + len(name) + 1


def first_focus(chart: Chart) -> int | None:
    """With more than two lines one has to stand out: at first the one that goes highest."""
    return int(np.argmax([line.y.max() for line in chart.lines])) if chart.kind == "line" and len(chart.lines) > 2 else None


def legend(chart: Chart, lines: list[Line], ms: float, width: int, rows: int = 1) -> list[list[tuple[str, int]]]:
    """Rows of what the colours mean, with the figures at this moment as far as they fit"""
    def one(line: Line, much: int) -> str:
        now = f" {say(float(np.interp(ms, line.x, line.y)))}" if line.x[0] <= ms <= line.x[-1] else " –"
        peak = f"peak {say(float(line.y[np.abs(line.y).argmax()]))}"
        if chart.timed:
            return ["", now, f"{now}, {peak}"][much]
        return f", {peak}" if much and chart.kind == "line" and not chart.at else ""

    extra = [(f"╌ {chart.limit[1]} {say(chart.limit[0])}", LIMIT)] if chart.limit else []
    for much in (2, 1, 0):
        found, used = [[(chart.unit, DIM)]], len(chart.unit)
        for text, ink in [(f"■ {line.name}{one(line, much)}", line.colour) for line in lines] + extra:
            if used + 2 + len(text) > width:
                found.append([])
                used = -2
            found[-1].append((text, ink))
            used += 2 + len(text)
        if len(found) <= rows:
            break
    return found[:rows]
