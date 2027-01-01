"""The chart of the four measures behind the overall score."""

from PIL import Image, ImageDraw
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Static

from ssim.tui import terminal
from ssim.tui.drawn import Drawn
from ssim.tui.looks import BACK, CAN, DIM, GRID, css, mixed

COLUMNS, ROWS, FINE = 18, 9, 4
# Clockwise from the top
MEASURES = (("quiet", "Quiet"), ("bolt_push", "Bolt push"), ("size", "Size"), ("exit_gas", "Exit gas"))
TOWARDS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def _rgb(colour: int) -> tuple[int, int, int]:
    return colour >> 16, colour >> 8 & 255, colour & 255


def drawing(scores: tuple[int | None, ...], wide: int, tall: int) -> Image.Image:
    """Drawn larger and made smaller, for smooth edges"""
    image = Image.new("RGB", (wide * FINE, tall * FINE), _rgb(BACK))
    draw, cell = ImageDraw.Draw(image), wide / COLUMNS
    # Never thinner than half a character, which is all that half blocks can show.
    thin = max(cell * 0.12, min(cell, 2)) * FINE
    x0, y0, far = wide * FINE / 2, tall * FINE / 2, min(wide, tall) * FINE / 2 - thin * 2
    at = lambda shares: [(x0 + x * far * share, y0 + y * far * share) for (x, y), share in zip(TOWARDS, shares)]  # noqa: E731
    points = at([(s or 0) / 100 for s in scores])
    if None not in scores:
        draw.polygon(points, fill=_rgb(mixed(BACK, CAN, 0.35)))
    line = lambda ends, colour, width: draw.line(ends, fill=_rgb(colour), width=round(width), joint="curve")  # noqa: E731
    # Half blocks have no room for more than the outline.
    roomy = cell > 4
    for ring in (0.25, 0.5, 0.75, 1.0) if roomy else (1.0,):
        corners = at([ring] * 4)
        line([*corners, *corners[:2]], mixed(GRID, DIM, 0.5 if ring == 1 else 0.1), thin)
    for n in (0, 1) if roomy else ():
        line([at([1] * 4)[n], at([1] * 4)[n + 2]], mixed(GRID, DIM, 0.1), thin)
    for n in range(4):
        if None not in (scores[n], scores[(n + 1) % 4]):
            line([points[n], points[(n + 1) % 4]], CAN, thin * 1.5)
    for score, (x, y) in zip(scores, points):
        if score is not None and roomy:
            draw.ellipse((x - thin * 2, y - thin * 2, x + thin * 2, y + thin * 2), fill=_rgb(CAN))
    return image.reduce(FINE)


def figure(key: str, one: dict | None) -> str:
    """What the score was worked out from"""
    if one is None:
        return "no figure"
    return {"quiet": lambda: f"{one['dB']:g} dB(A) at the ear", "bolt_push": lambda: f"{one['ratio']:.2f}× bare",
            "size": lambda: f"{one['length_mm']:.0f} mm, {one['mass_g']} g", "exit_gas": lambda: f"{one['K']:.0f} K, bare {one['bare_K']:.0f} K"}[key]()


class Chart(Drawn):
    pictures = terminal.CHART
    scores: tuple[int | None, ...] = ()

    @property
    def ready(self) -> bool:
        return bool(self.scores)

    def make(self, wide: int, tall: int, smooth: bool) -> Image.Image:
        return drawing(self.scores, wide, tall)


class Spider(Vertical):
    """The chart with its names around it, and under it each measure with its figure"""

    DEFAULT_CSS = f"""
    Spider {{ height: auto; display: none; }}
    Spider Static {{ color: $dim; text-align: center; }}
    Spider Horizontal {{ height: {ROWS}; }}
    Spider Chart {{ width: {COLUMNS}; height: {ROWS}; background: $paper; }}
    Spider Horizontal Static {{ width: 1fr; height: {ROWS}; padding-top: {ROWS // 2 - 1}; }}
    Spider #measures {{ text-align: left; margin-top: 1; }}
    """

    def compose(self) -> ComposeResult:
        yield Static("", id="quiet")
        with Horizontal():
            yield Static("", id="exit_gas")
            yield Chart()
            yield Static("", id="bolt_push")
        yield Static("", id="size")
        yield Static("", id="measures")

    def show(self, score: dict) -> None:
        self.display = True
        text, chart = Text(), self.query_one(Chart)
        measures = score["measures"]
        for key, name in MEASURES:
            said = str(measures[key]["score"]) if measures[key] else "–"
            self.query_one(f"#{key}", Static).update(f"{name}{chr(10) if key in ('bolt_push', 'exit_gas') else ' '}{said}")
            text.append(f"{name:<10}", css(DIM)).append(f"{said:>3}", f"bold {css(CAN)}").append(f"  {figure(key, measures[key])}\n", css(0xEEF1F6))
        self.query_one("#measures", Static).update(text)
        chart.scores = tuple(measures[key]["score"] if measures[key] else None for key, _ in MEASURES)
        chart.again()
