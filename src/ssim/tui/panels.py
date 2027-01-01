"""What stands around the 3D picture: dropdowns, and the panel of charts."""

from functools import lru_cache

import numpy as np
from rich.color import Color
from rich.segment import Segment
from rich.style import Style
from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.geometry import Region
from textual.message import Message
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Button, Select, Tab, Tabs

from ssim.tui import charts
from ssim.tui.charts import Chart, Drawn
from ssim.tui.looks import GRID, NOW, PAPER, TEXT

# A chart beside another one gets at least this many columns.
CHART_WIDE = 50
SIZES = ("usual", "large", "hidden")


class Pick(Select, inherit_bindings=False):
    """A dropdown in one row. Only enter opens it, so space and the arrows stay with the picture."""

    BINDINGS = [Binding("enter", "show_overlay", "Open the list", show=False)]
    DEFAULT_CSS = """
    Pick { height: 1; }
    Pick > SelectCurrent, Pick.-textual-compact > SelectCurrent { height: 1; padding: 0 1; background: $panel; }
    Pick .arrow { color: $accent; }
    Pick:hover > SelectCurrent { background: $line; }
    Pick:focus > SelectCurrent, Pick.-expanded > SelectCurrent { background: $primary; background-tint: $primary 0%; }
    Pick:focus > SelectCurrent Static#label, Pick.-expanded > SelectCurrent Static#label, Pick:focus .arrow, Pick.-expanded .arrow { color: $on-hot; }
    Pick > SelectOverlay, Pick > SelectOverlay:focus { width: auto; min-width: 100%; max-height: 14; border: round $primary; background: $background; }
    """

    def __init__(self, options=(), **more) -> None:
        super().__init__(options, compact=True, **more)

    def choose(self, value) -> None:
        """Show this as picked without telling anyone"""
        if self.value != value:
            with self.prevent(Select.Changed):
                self.value = value


class Tap(Button):
    """A button in one row"""

    DEFAULT_CSS = """
    Tap, Tap.-style-default, Tap.-textual-compact { width: auto; min-width: 0; height: 1; padding: 0; text-style: none; }
    """

    def __init__(self, label: str, **more) -> None:
        super().__init__(label, compact=True, **more)


@lru_cache(maxsize=4096)
def _style(ink: int, back: int) -> Style:
    return Style(color=Color.from_rgb(ink >> 16, ink >> 8 & 255, ink & 255), bgcolor=Color.from_rgb(back >> 16, back >> 8 & 255, back & 255))


class Plot(Widget):
    """One chart. Keeps its drawing, and while it plays only the line at the moment and the figures change."""

    DEFAULT_CSS = "Plot { width: 1fr; height: 1fr; background: $paper; }"

    class Sought(Message):
        """Someone clicked on a time"""

        def __init__(self, ms: float) -> None:
            super().__init__()
            self.ms = ms

    def __init__(self, **more) -> None:
        super().__init__(**more)
        self.chart: Chart | None = None
        self.ends, self.ms, self.frame = (0.0, 1.0), 0.0, 0
        self.drawn: Drawn | None = None
        self.times_drawn = 0
        self._legend: list = []
        self._held = False
        self._picked: dict[str, int] = {}

    def show(self, chart: Chart, ends: tuple[float, float]) -> None:
        if chart is not self.chart or ends != self.ends:
            self.chart, self.ends = chart, ends
            self._draw()

    @property
    def focus_on(self) -> int | None:
        """The line that stands out, when there are too many to all do so"""
        return self._picked.get(self.chart.label, charts.first_focus(self.chart))

    def highlight(self, line: int | None = None) -> None:
        """One line, or the next one"""
        if self.chart and (now := self.focus_on) is not None:
            self._picked[self.chart.label] = (now + 1 if line is None else line) % len(self.chart.lines)
            self._draw()

    def on_resize(self) -> None:
        self._draw()

    @property
    def _top(self) -> int:
        """Rows of the legend"""
        return 2 if len(self.chart.lines) > 4 and self.size.height >= 9 else 1

    def _draw(self) -> None:
        self.drawn = None
        width, height = self.size
        if self.chart and width >= 12 and height >= 4:
            self.frame = self.chart.frame(self.ms) if self.chart.frame else 0
            self.drawn = Drawn(self.chart, width, height - self._top, self.ends, self.frame, self.focus_on)
            self.times_drawn += 1
            self._legend = self._said()
        self.refresh()

    def _said(self) -> list:
        lines = self.chart.at(self.frame) if self.chart.at else self.chart.lines
        return charts.legend(self.chart, lines, self.ms, self.size.width - 1, self._top)

    def _entries(self, y: int) -> list[tuple[int | None, int, str, int]]:
        """A row of the legend: which line each entry is, where it starts, its text and its colour"""
        found, at, n = [], 1, sum(len(row) for row in self._legend[:y]) - 1
        for text, ink in self._legend[y] if y < len(self._legend) else []:
            found.append((n if 0 <= n < len(self.chart.lines) else None, at, text, ink))
            at, n = at + len(text) + 2, n + 1
        return found

    def _now(self) -> int | None:
        """The column of this moment"""
        return self.drawn.column(self.ms) if self.chart.timed and self.drawn.across and self.drawn.low <= self.ms <= self.drawn.high else None

    def move(self, ms: float) -> None:
        if not self.drawn:
            self.ms = ms
            return
        before = self._now()
        self.ms = ms
        if self.chart.frame:
            if self.chart.frame(ms) != self.frame:
                self._draw()
            return
        after, stale = self._now(), []
        if after != before:
            stale = [Region(column, self._top, 1, self.size.height - self._top) for column in (before, after) if column is not None]
        if self.chart.timed and (said := self._said()) != self._legend:
            self._legend = said
            stale.append(Region(0, 0, self.size.width, self._top))
        if stale:
            self.refresh(*stale)

    def render_line(self, y: int) -> Strip:
        width, plain = self.size.width, _style(TEXT, PAPER)
        if not self.drawn:
            return Strip([Segment(" " * width, plain)], width)
        if y < self._top:
            parts, lit = [Segment(" ", plain)], self.focus_on
            for n, _, text, ink in self._entries(y):
                parts += [Segment(text, _style(ink, NOW if n == lit and n is not None else PAPER)), Segment("  ", plain)]
            return Strip(parts).adjust_cell_length(width, plain)
        drawn, row, now = self.drawn, y - self._top, self._now()
        if row >= len(drawn.text):
            return Strip([Segment(" " * width, plain)], width)
        text, ink, back = drawn.text[row], drawn.ink[row], drawn.back[row]
        if now is not None and row < drawn.rows:
            text, ink, back = text.copy(), ink.copy(), back.copy()
            back[now] = NOW
            if text[now] == " " or ink[now] == GRID:
                text[now], ink[now] = "│", TEXT
        edges = [0, *(np.flatnonzero((np.diff(ink) != 0) | (np.diff(back) != 0)) + 1).tolist(), len(text)]
        return Strip([Segment("".join(text[a:b]), _style(int(ink[a]), int(back[a]))) for a, b in zip(edges, edges[1:])], len(text))

    def on_mouse_down(self, event: events.MouseDown) -> None:
        if not self.drawn:
            return
        if event.y < self._top:
            for n, at, text, _ in self._entries(event.y):
                if n is not None and at <= event.x < at + len(text):
                    self.highlight(n)
        elif self.chart.timed:
            self._held = True
            self.capture_mouse()
            self._seek(event.x)

    def on_mouse_up(self) -> None:
        self._held = False
        self.release_mouse()

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if self._held:
            self._seek(event.x)

    def _seek(self, x: int) -> None:
        if self.drawn:
            self.post_message(self.Sought(self.drawn.value_at(x)))


class Graph(Vertical):
    """A chart with the dropdown that picks it"""

    DEFAULT_CSS = "Graph { width: 1fr; } Graph Pick { width: 34; margin: 0 1; }"

    def compose(self) -> ComposeResult:
        yield Pick([("", "")], allow_blank=False)
        yield Plot()

    def offer(self, listed: list[Chart], label: str | None, ends: tuple[float, float]) -> None:
        self.listed, self.ends = listed, ends
        self.display = bool(listed)
        if not listed:
            return
        pick, chosen = self.query_one(Pick), next((c for c in listed if c.label == label), listed[0])
        with pick.prevent(Select.Changed):
            pick.set_options([(c.label, c.label) for c in listed])
            pick.value = chosen.label
        self.query_one(Plot).show(chosen, ends)


class Charts(Vertical):
    """Tabs of charts. Two stand beside each other when there is room."""

    DEFAULT_CSS = """
    Charts { height: 14; background: $paper; }
    Charts > #charts-bar { height: 1; }
    Charts Tabs { width: 1fr; height: 1; }
    Charts Tabs Underline { display: none; }
    Charts Tab { color: $dim; }
    Charts Tab.-active { background: $primary; color: $on-hot; text-style: bold; }
    Charts Tap { margin-left: 1; }
    """

    class Sized(Message):
        """The panel should get another size"""

    def __init__(self, **more) -> None:
        super().__init__(**more)
        self.found: list[Chart] = []
        self.topics: list[str] = []
        self.ends, self.ms = (0.0, 1.0), 0.0
        self.topic, self.two, self.wanted = "", False, "usual"
        # The chart picked last, by topic and side
        self.chosen: dict[tuple[str, int], str] = {}

    def compose(self) -> ComposeResult:
        with Horizontal(id="charts-bar"):
            tabs = Tabs()
            # The screen's keys change tabs, and the arrows turn the picture.
            tabs.can_focus = False
            yield tabs
            yield Tap("Larger", id="larger")
            yield Tap("Hide", id="hide")
        with Horizontal():
            yield Graph(id="first")
            yield Graph(id="second")

    def show(self, found: list[Chart], ends: tuple[float, float]) -> None:
        self.found, self.ends = found, ends
        self.topics = list(dict.fromkeys(c.topic for c in found))
        self.display = bool(found)
        if found:
            self.topic = self.topics[0]
            for topic in self.topics:
                self.query_one(Tabs).add_tab(Tab(topic, id=topic.lower()))
            self.fill()

    def sides(self) -> list[list[Chart]]:
        """The charts each place can show"""
        here = [c for c in self.found if c.topic == self.topic]
        apart = [[c for c in here if c.side == side] for side in (0, 1)]
        return apart if self.two and all(apart) else [here, []]

    def graphs(self) -> list[Graph]:
        return [self.query_one("#first", Graph), self.query_one("#second", Graph)]

    def fill(self) -> None:
        for n, (graph, listed) in enumerate(zip(self.graphs(), self.sides())):
            graph.offer(listed, self.chosen.get((self.topic, n)), self.ends)
        self.move(self.ms)

    def on_resize(self, event: events.Resize) -> None:
        if (two := event.size.width >= 2 * CHART_WIDE) != self.two:
            self.two = two
            self.fill()

    def move(self, ms: float) -> None:
        self.ms = ms
        if self.display and self.wanted != "hidden":
            for graph in self.graphs():
                if graph.display:
                    graph.query_one(Plot).move(ms)

    def resize(self, wanted: str) -> None:
        self.wanted = wanted
        self.query_one("#larger", Tap).label = "Smaller" if wanted == "large" else "Larger"
        self.query_one("#hide", Tap).label = "Show" if wanted == "hidden" else "Hide"
        self.query_one("#larger", Tap).display = wanted != "hidden"
        self.move(self.ms)
        self.post_message(self.Sized())

    # --- picking ---

    def turn(self, by: int) -> None:
        """To another tab"""
        if self.wanted == "hidden":
            self.resize("usual")
        elif self.topics:
            # Now and not when the tabs report it, so the next press counts from here.
            self.topic = self.topics[(self.topics.index(self.topic) + by) % len(self.topics)]
            self.query_one(Tabs).active = self.topic.lower()
            self.fill()

    def highlight(self) -> None:
        for graph in self.graphs():
            if graph.display:
                graph.query_one(Plot).highlight()

    def next_chart(self, place: int) -> None:
        listed = self.sides()[place]
        if self.wanted == "hidden":
            self.resize("usual")
        elif listed:
            labels = [c.label for c in listed]
            now = self.graphs()[place].query_one(Pick).value
            self.chosen[self.topic, place] = labels[(labels.index(now) + 1) % len(labels)]
            self.fill()

    @on(Tabs.TabActivated)
    def _topic_picked(self, event: Tabs.TabActivated) -> None:
        event.stop()
        topic = next((t for t in self.topics if t.lower() == self.query_one(Tabs).active), None)
        if topic and topic != self.topic:
            self.topic = topic
            self.fill()
            if self.wanted == "hidden":
                self.resize("usual")

    @on(Select.Changed)
    def _chart_picked(self, event: Select.Changed) -> None:
        event.stop()
        place = [g.query_one(Pick) for g in self.graphs()].index(event.select)
        if event.select.value in [c.label for c in self.sides()[place]] and self.chosen.get((self.topic, place)) != event.select.value:
            self.chosen[self.topic, place] = event.select.value
            self.fill()

    @on(Button.Pressed)
    def _sized(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "hide":
            self.resize("usual" if self.wanted == "hidden" else "hidden")
        else:
            self.resize("usual" if self.wanted == "large" else "large")
