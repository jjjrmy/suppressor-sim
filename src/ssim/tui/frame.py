"""What every screen shares: the theme, the stripe and the name at the top, panels, lists, and how times are said."""

from datetime import datetime
from functools import lru_cache

import numpy as np
from rich.color import Color
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual.app import ComposeResult
from textual.color import Gradient
from textual.containers import Horizontal
from textual.content import Content
from textual.strip import Strip
from textual.theme import Theme
from textual.visual import visualize
from textual.widget import Widget
from textual.widgets import OptionList, ProgressBar, Static
from textual.widgets.option_list import Option

from ssim.tui import render
from ssim.tui.looks import BACK, BAD, DIM, GOOD, HOT, INK, LINE, ON_HOT, RAISED, TINT, WAIT, WARM, css, mixed
from ssim.tui.panels import Tap

NAME = "suppressor-sim"
THEME = Theme("gas", primary=css(HOT), secondary=css(WARM), accent=css(WARM), warning=css(WAIT), error=css(BAD), success=css(GOOD), foreground=css(INK),
              background=css(BACK), surface=css(BACK), panel=css(RAISED), variables={
                  "foreground-muted": css(DIM), "text-muted": css(DIM), "text-disabled": css(mixed(DIM, BACK, 0.35)),
                  "block-cursor-background": css(HOT), "block-cursor-foreground": css(ON_HOT), "block-cursor-blurred-background": css(mixed(RAISED, LINE, 0.5)),
                  "block-cursor-blurred-foreground": css(INK), "block-cursor-blurred-text-style": "none", "block-hover-background": css(RAISED),
                  "border": css(HOT), "border-blurred": css(LINE), "button-color-foreground": css(ON_HOT), "button-focus-text-style": "bold",
                  "footer-background": css(RAISED), "footer-foreground": css(DIM), "footer-description-foreground": css(DIM), "footer-key-foreground": css(WARM),
                  "input-selection-background": css(mixed(BACK, HOT, 0.45)), "input-cursor-background": css(HOT), "input-cursor-foreground": css(ON_HOT),
                  "link-color": css(WARM), "link-color-hover": css(ON_HOT), "link-background-hover": css(HOT),
                  "scrollbar": css(LINE), "scrollbar-hover": css(DIM), "scrollbar-active": css(HOT), "scrollbar-background": css(BACK), "screen-selection-background": css(TINT)})

CSS = """
.panel { border: round $line; border-title-color: $accent; border-title-style: bold; border-subtitle-color: $dim; padding: 0 1; }
.dialog { max-width: 95%; height: auto; max-height: 90%; padding: 1 2; background: $background; border: round $primary; }
* { scrollbar-size-vertical: 1; }
.-low Heading { margin: 0; }

Button, Button.-style-default, Button.-textual-compact { min-width: 0; height: 1; padding: 0 2; background: $panel; color: $foreground; text-style: none; }
Button.-style-default.-primary, Button.-style-default.-success, Button.-style-default.-warning { background: $tint; color: $accent; text-style: bold; }
Button.-style-default.-error { background: $panel; color: $error; }
Tap, Tap.-style-default, Tap.-textual-compact { padding: 0; }
Button.-style-default:hover { background: $line; color: $foreground; }
Button.-style-default:focus { background: $primary; color: $on-hot; text-style: bold; background-tint: $primary 0%; }

OptionList, OptionList:focus { border: none; padding: 0; background: $background; background-tint: $foreground 0%; }
Pick > SelectOverlay, Pick > SelectOverlay:focus { border: round $primary; }
RichLog, RichLog:focus { background: $background; background-tint: $foreground 0%; color: $dim; }
DataTable, DataTable:focus { background: $background; background-tint: $foreground 0%; }
DataTable > .datatable--header, DataTable:focus > .datatable--header { background: $background; background-tint: $foreground 0%; color: $dim; text-style: none; }
Input.-textual-compact { background: $panel; padding: 0 1; }
Input.-textual-compact:focus { background: $tint; background-tint: $foreground 0%; }
ProgressBar Bar > .bar--bar, ProgressBar Bar > .bar--complete { background: $line; }
ProgressBar PercentageStatus { color: $accent; text-style: bold; }
Toast { background: $panel; }
Toast.-information { border-left: outer $accent; }
"""


def clock(seconds: float) -> str:
    """Rounded to what a reader needs"""
    minutes = seconds / 60
    return f"{seconds:.0f} s" if seconds < 60 else f"{minutes:.0f} min" if minutes < 90 else f"{minutes / 60:.1f} h"


def day(when: str | None) -> str:
    return f"{datetime.fromisoformat(when).astimezone():%Y-%m-%d}" if when else ""


# --- the colours of the gas -------------------------------------------------------------------------------------------

@lru_cache(maxsize=32)
def rainbow(n: int) -> list[Color]:
    """The pressure scale in this many steps, without its darkest ends"""
    return [Color.from_rgb(*rgb) for rgb in render.ramp("pressure", np.linspace(0.1, 0.94, n)).round().astype(int).tolist()]


@lru_cache(maxsize=32)
def embers(n: int, *stops: int) -> list[Color]:
    """From the first colour through the others in this many steps"""
    at = np.linspace(0, len(stops) - 1, n)
    return [Color.parse(css(mixed(stops[int(x)], stops[min(int(x) + 1, len(stops) - 1)], x % 1))) for x in at.tolist()]


def brand() -> Text:
    """The app's, in the logo's two colours"""
    first, last = NAME.split("-")
    return Text.assemble((first, f"bold {css(INK)}"), (f"-{last}", f"bold {css(HOT)}"))


BARS = "▁▂▃▄▅▆▇"


def graph(values: list[float]) -> Text:
    """A small pressure graph in one line"""
    most, text = max(values, default=0), Text()
    for value in values if most > 0 else ():
        at = round(max(value, 0) / most * (len(BARS) - 1))
        text.append(BARS[at], Style(color=rainbow(len(BARS))[at]))
    return text


def progress() -> ProgressBar:
    return ProgressBar(total=100, show_eta=False, gradient=Gradient.from_colors(css(HOT), css(WARM)))


class Stripe(Widget):
    """The thin line at the top of each screen"""

    DEFAULT_CSS = "Stripe { height: 1; dock: top; }"

    def render_line(self, y: int) -> Strip:
        back = self.rich_style
        return Strip([Segment("▔", back + Style(color=colour)) for colour in embers(max(self.size.width, 1), HOT, LINE)], self.size.width)


LETTERS = {"S": ("▄▀▀", "▀▀▄", "▀▀ "), "U": ("█ █", "█ █", "▀▀▀"), "P": ("█▀▄", "█▀ ", "▀  "), "R": ("█▀▄", "█▀▄", "▀ ▀"), "E": ("█▀▀", "█▀▀", "▀▀▀"),
           "O": ("█▀█", "█ █", "▀▀▀"), "I": ("█", "█", "▀"), "M": ("█▄ ▄█", "█ ▀ █", "▀   ▀"), "-": ("  ", "▀▀", "  ")}


# Where the logo's second colour starts
SIM = 40


class Logo(Widget):
    DEFAULT_CSS = "Logo { width: 54; height: 3; }"

    def render_line(self, y: int) -> Strip:
        row, back = " ".join(LETTERS[letter][y] for letter in NAME.upper()), self.rich_style
        return Strip([Segment(part, back + Style(color=colour)) for part, colour in zip(row, [Color.parse(css(INK))] * SIM + [Color.parse(css(HOT))] * (len(row) - SIM))], len(row)).adjust_cell_length(self.size.width, back)


CAN = (
    r"           .============================================.        ",
    r"           |@@@@@@@@/%%%%%%/######/******/++++++/==-----|        ",
    r"===========|@@@@@@@/%%%%%%/######/******/++++++/===-----|   .  : ",
    r"@@@@@@@@@@@@@@@@@@@%%%%%%%#######*******+++++++====----- :[###>  ",
    r"===========|@@@@@@@\%%%%%%\######\******\++++++\===-----|   .  : ",
    r"           |@@@@@@@@\%%%%%%\######\******\++++++\==-----|        ",
    r"           '============================================'        ",
)


class Can(Widget):
    """A can cut open, the gas in it from hot to cool, and the bullet on its way out"""

    DEFAULT_CSS = f"Can {{ width: {len(CAN[0])}; height: {len(CAN)}; }}"

    def render_line(self, y: int) -> Strip:
        if y >= len(CAN):
            return Strip.blank(self.size.width, self.rich_style)
        row, colours, back, ends = CAN[y], embers(len(CAN[0]), HOT, WARM, LINE), self.rich_style, (11, 56)
        parts = []
        for x, letter in enumerate(row):
            inside, bullet = ends[0] < x < ends[1] or y == 3, y == 3 and x > ends[1] + 1
            wall = not bullet and (letter in "/\\|'" or (letter in "=." and (y in (0, 6) or x < ends[0])))
            colour = css(INK) if bullet and letter != ":" else css(DIM) if wall else colours[x] if inside else css(DIM)
            parts.append(Segment(letter, back + Style(color=colour)))
        return Strip(parts, len(row)).adjust_cell_length(self.size.width, back)


class Heading(Horizontal):
    """The way home, the screen's name, and the app's at the far end"""

    DEFAULT_CSS = """
    Heading { height: 1; margin: 1 0; padding: 0 2; }
    Heading #home { width: 10; margin-right: 2; }
    Heading #title { width: 1fr; text-style: bold; text-overflow: ellipsis; text-wrap: nowrap; }
    Heading #brand { width: auto; }
    """

    def __init__(self, title: str = "") -> None:
        super().__init__()
        self.text = title

    def compose(self) -> ComposeResult:
        home = Tap("‹ Home", id="home")
        # Or Enter would lead home wherever nothing else has been picked.
        home.can_focus = False
        yield home
        yield Static(Content(self.text), id="title")
        yield Static(brand(), id="brand")


# --- panels and lists -------------------------------------------------------------------------------------------------

def titled(widget: Widget, title: str) -> Widget:
    """In a rounded panel"""
    widget.border_title = Content(title)
    return widget.add_class("panel")


def group(name: str, first: bool = False) -> Option:
    """A heading in a list"""
    return Option(Content(f"{'' if first else chr(10)}{name}").stylize("bold $accent"), disabled=True)


class Lines(OptionList):
    """The line with the cursor is all in one colour, since others can't be read on orange."""

    def _get_option_render(self, option, style):
        if not (self.has_focus and self.highlighted is not None and self.options[self.highlighted] is option):
            return super()._get_option_render(option, style)
        usual = self._get_visual(option)
        option._visual = visualize(self, Content(getattr(option.prompt, "plain", str(option.prompt))))
        try:
            return super()._get_option_render(option, style)
        finally:
            option._visual = usual
