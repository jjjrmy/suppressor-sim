"""The 3D picture, and the screen that plays a results file around it."""

from pathlib import Path

import numpy as np
from PIL import Image
from rich.color import Color
from rich.style import Style
from rich.text import Text
from textual import events, on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Button, Digits, Footer, Select, Static

from ssim.tui import render, scene
from ssim.tui.charts import ms_of, share_of
from ssim.tui.drawn import Drawn
from ssim.tui.frame import Heading, Stripe, titled
from ssim.tui.looks import BARE, CAN, DIM, KNOB, PLAYED, WARM, css
from ssim.tui.panels import SIZES, Charts, Pick, Plot, Tap
from ssim.tui.render import PARTICLES, View
from ssim.tui.spider import Spider

# One pass takes this long. The early, fast part gets more of it.
PLAY_S, HOLD_S, TICK_S = 12.0, 1.0, 1 / 15
SPEEDS = {0.25: "¼× speed", 0.5: "½× speed", 1.0: "1× speed", 2.0: "2× speed", 4.0: "4× speed"}
# Narrower than this, the figures wait for their key, and lower than this the charts do.
FIGURES_FROM, CHARTS_FROM = 110, 20
# The headline needs this much to stand beside the controls.
HEADLINE_FROM = 98
STRIPE_FROM = 30
OWN_VIEW = "Own view"


class Picture(Drawn):
    """The can and its gas, which the mouse turns"""

    DEFAULT_CSS = "Picture { width: 1fr; height: 1fr; background: $stage; }"

    def __init__(self, **options) -> None:
        super().__init__(**options)
        self.scene: scene.Scene | None = None
        self.renderer: render.Renderer | None = None
        self.view, self.field, self.ms = View(), "pressure", 0.0
        self._drag: tuple[int, int] | None = None

    @property
    def ready(self) -> bool:
        return self.renderer is not None

    def make(self, wide: int, tall: int, smooth: bool) -> Image.Image:
        return self.renderer.draw(self.view, self.ms, self.field, wide, tall, smooth)

    def show(self, found: scene.Scene, renderer: render.Renderer) -> None:
        self.scene, self.renderer = found, renderer
        if self.field not in found.choices:
            self.field = found.fields[0]
        self.ask()

    class Looked(Message):
        """It is seen from somewhere else"""

    def look(self, view: View) -> None:
        self.view = view
        self.ask(moved=True)
        self.post_message(self.Looked())

    # --- mouse ---

    def on_mouse_down(self, event: events.MouseDown) -> None:
        # Closes an open list.
        self.screen.set_focus(None)
        self._drag = event.screen_x, event.screen_y
        self.capture_mouse()

    def on_mouse_up(self) -> None:
        self._drag = None
        self.release_mouse()

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if self._drag is None:
            return
        across, down = event.screen_x - self._drag[0], event.screen_y - self._drag[1]
        self._drag = event.screen_x, event.screen_y
        self.look(self.view.moved(-across * 1.5, down * 3) if event.shift or event.button == 3 else self.view.turned(-across * 1.5, down * 3))

    def on_mouse_scroll_up(self) -> None:
        self.look(self.view.zoomed(1.12))

    def on_mouse_scroll_down(self) -> None:
        self.look(self.view.zoomed(1 / 1.12))


# --- around it --------------------------------------------------------------------------------------------------------

def number(value: float, unit: str) -> str:
    if unit == "%":
        return f"{value * 100:.0f}"
    return "0" if value < 1e-9 else f"{value:.2g}" if value < 9.95 else f"{float(f'{value:.2g}'):,.0f}"


def scale_text(field: str, gas: scene.Gas | None, width: int) -> Text:
    """The colour scale with its figures under it"""
    width = max(24, min(width, 64))
    if field == PARTICLES:
        title, unit, scale = "Gas speed", "m/s", scene.Scale(render.PARTICLE_TOP)
    else:
        (_, title, unit, _), scale = scene.FIELDS[field], gas.scale
    text = Text(f"{title}, {unit}\n" if unit else f"{title}\n")
    for r, g, b in render.ramp(field, np.linspace(0, 1, width)).round().astype(int).tolist():
        text.append("█", Style(color=Color.from_rgb(r, g, b)))
    marks = [" "] * (width + 8)
    for n in range(5):
        said = ("None", "", "", "", "Sharp")[n] if field == "schlieren" else number(scale.value(n / 4), unit)
        at = min(max(0, round(n / 4 * (width - 1)) - len(said) // 2), len(marks) - len(said))
        marks[at:at + len(said)] = said
    return text.append("\n" + "".join(marks).rstrip(), css(DIM))


def figures_text(rows: list[tuple[str, str, str | None, str]], width: int) -> Text:
    """The figures in groups, each in one or two columns"""
    text, last = Text(), None
    for name, can, bare, group in rows:
        if group != last:
            last = group
            text.append(f"\n{group:{width - 18}}", f"bold {css(WARM)}").append(f"{'Can':>9}{'Bare':>9}\n" if bare is not None else "\n", css(DIM))
        end = [(f"{can:>9}", css(CAN)), (f"{bare:>9}", css(BARE))] if bare is not None else [(f"{can:>18}", "")]
        text.append(f"{name:{width - 18}}", css(DIM))
        for said, style in end:
            text.append(said, css(DIM) if said.strip() == scene.NO_FIGURE else style)
        text.append("\n")
    return text


def presets(found: scene.Scene) -> dict[str, View]:
    """Places to look from"""
    middle = (found.rear - render.BARREL_MM * 0.4 + found.front + 32) / 2
    return {
        "Angled": View(), "Side on": View(0, 0), "From ahead": View(52, 16), "From behind": View(-52, 16),
        "Close, muzzle": View(0, 10, 3.2, found.muzzle + 18 - middle), "Close, exit": View(0, 10, 3.2, found.front - middle),
    }


class Timeline(Static):
    """Where the playback is. A click goes there, and one on the sign at its start plays or pauses."""

    room, held = 1, False

    def set(self, share: float, text: str, playing: bool) -> None:
        room = max(10, self.size.width - len(text) - 6)
        at = round(share * (room - 1))
        self.room = room
        self.update(Text.assemble(("▶ " if playing else "II", "bold"), ("━" * at, css(PLAYED)), ("●", f"bold {css(KNOB)}"), ("─" * (room - 1 - at), "dim"), "  ", text))

    def _go(self, x: int) -> None:
        self.screen.seek(float(np.clip((x - 3) / max(self.room - 1, 1), 0, 1)))

    def on_mouse_down(self, event: events.MouseDown) -> None:
        if event.x < 3:
            self.screen.action_play()
        elif event.x < self.room + 3:
            self.held = True
            self.capture_mouse()
            self._go(event.x)

    def on_mouse_up(self) -> None:
        self.held = False
        self.release_mouse()

    def on_mouse_move(self, event: events.MouseMove) -> None:
        if self.held:
            self._go(event.x)


class Viewer(Screen):
    """Plays one results file or run folder"""

    BINDINGS = [
        Binding("space", "play", "Play/pause"),
        Binding("escape", "back", "Back"),
        Binding("question_mark", "app.help", "Help"),
        Binding("f", "field(1)", "Field"),
        Binding("F", "field(-1)", "Field back", show=False),
        Binding("b", "bare", "Can/bare"),
        Binding("c", "tab(1)", "Charts"),
        Binding("C", "tab(-1)", "Charts back", show=False),
        Binding("1", "chart(0)", "Next chart", key_display="1 2"),
        Binding("2", "chart(1)", "Next chart beside it", show=False),
        Binding("h", "highlight", "Highlight"),
        Binding("v", "chart_size", "Chart size"),
        Binding("i", "figures", "Figures"),
        Binding("s", "speed(1)", "Speed"),
        Binding("S", "speed(-1)", "Speed back", show=False),
        Binding("p", "preset", "View"),
        Binding("left", "turn(-6,0)", "Turn", key_display="←↑↓→"),
        Binding("right", "turn(6,0)", "Turn", show=False),
        Binding("up", "turn(0,5)", "Turn", show=False),
        Binding("down", "turn(0,-5)", "Turn", show=False),
        Binding("plus,equals_sign", "zoom(1.2)", "Zoom", key_display="+ -"),
        Binding("minus", "zoom(0.8333)", "Zoom", show=False),
        Binding("shift+left", "move(-8,0)", "Move", key_display="⇧ arrows"),
        Binding("shift+right", "move(8,0)", "Move", show=False),
        Binding("shift+up", "move(0,5)", "Move", show=False),
        Binding("shift+down", "move(0,-5)", "Move", show=False),
        Binding("full_stop", "step(1)", "Frame", key_display=", ."),
        Binding("comma", "step(-1)", "Frame", show=False),
        Binding("0", "reset", "Reset view"),
        Binding("g", "pictures", "Graphics"),
    ]
    AUTO_FOCUS = ""
    CSS = """
    Viewer Heading { margin: 0; }
    Viewer.-tall Heading { margin: 0 0 1 0; }
    #stage { width: 1fr; }
    #controls { height: 1; }
    #controls > * { margin-right: 1; }
    #play { width: 8; }
    #field { width: 18; }
    #speed { width: 12; }
    #preset { width: 17; }
    #which { width: 8; }
    #headline { width: 1fr; height: 1; text-align: right; text-wrap: nowrap; color: $accent; }
    #figures { margin-right: 0; }
    #under { height: 3; padding: 0 1; background: $paper; }
    #side { width: 44; padding: 0 2; }
    #overall { height: 3; margin-bottom: 1; }
    #hero { width: auto; color: $accent; }
    #of { width: auto; margin: 2 0 0 1; color: $dim; }
    #label { color: $dim; }
    Timeline { height: 1; padding: 0 1; background: $paper; }
    """

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path, self.playing, self.share, self.held, self.speed = path, False, 0.0, 0.0, 1.0
        self.scene: scene.Scene | None = None
        self.renderers: dict[bool, render.Renderer] = {}
        # Until the user says otherwise, the size of the window decides.
        self.figures_wanted: bool | None = None

    def compose(self) -> ComposeResult:
        yield Stripe()
        yield Heading(self.path.name)
        with Horizontal():
            with Vertical(id="stage"):
                with Horizontal(id="controls"):
                    yield Tap("Play", id="play")
                    yield Pick([("Field", "")], id="field", allow_blank=False)
                    yield Pick([("Can", False), ("Bare", True)], id="which", allow_blank=False)
                    yield Pick([(said, speed) for speed, said in SPEEDS.items()], value=1.0, id="speed", allow_blank=False)
                    yield Pick([("Angled", "Angled")], id="preset", allow_blank=False)
                    yield Static("", id="headline")
                    yield Tap("Figures", id="figures")
                yield Picture(id="picture")
                yield Static("Opening…", id="under")
                yield Timeline(id="timeline")
                yield Charts(id="charts")
            with titled(VerticalScroll(id="side", can_focus=False), "Figures"):
                yield Static("", id="label")
                with Horizontal(id="overall"):
                    yield Digits("", id="hero")
                    yield Static("/ 100", id="of")
                yield Spider(id="spider")
                yield Static("", id="rest")
        yield Footer()

    def on_mount(self) -> None:
        self.picture, self.charts = self.query_one(Picture), self.query_one(Charts)
        self.charts.display = False
        self.query_one("#controls").display = False
        self.set_interval(TICK_S, self._tick)
        self._arrange()
        self.open()

    @work(thread=True)
    def open(self) -> None:
        try:
            found = scene.load(self.path)
            renderer = render.Renderer(found)
            found.gas(found.fields[0])
        except Exception as error:
            self.app.call_from_thread(self._failed, f"Can't open {self.path.name}: {error}")
            return
        self.app.call_from_thread(self._opened, found, renderer)

    def _failed(self, text: str) -> None:
        self.query_one("#under", Static).update(Text(text))

    def _opened(self, found: scene.Scene, renderer: render.Renderer) -> None:
        self.scene, self.renderers[False] = found, renderer
        self.query_one("#controls").display = True
        self.query_one("#which").display = found.bare is not None
        self.picture.show(found, renderer)
        self._figures()
        self._offer()
        self._offer_views()
        self.charts.show(found.charts, self._ends())
        self._arrange()
        self.playing = len(found.times) > 1
        # Starts as the bullet leaves the barrel.
        self.seek(self._share(0.0))
        self.refresh_bindings()

    def _figures(self) -> None:
        found, rows = self.scene, list(self.scene.figures)
        self.query_one("#title", Static).update(Content(found.name))
        hero = self.query_one("#hero", Digits)
        text = Text()
        overall = found.score["overall"] if found.score else None
        self.query_one("#overall").display = overall is not None
        if rows and rows[0][1] != scene.NO_FIGURE:
            self.query_one("#headline", Static).update(f"{rows[0][1]} quieter")
        if found.score:
            self.query_one("#label", Static).update("Overall score" if overall is not None else "No overall score: a figure is missing")
            hero.update(str(overall))
            self.query_one(Spider).show(found.score)
        text.append_text(figures_text(rows, 37))
        for note in found.notes:
            text.append(f"\n{note}.", f"italic {css(DIM)}")
        self.query_one("#rest", Static).update(text)

    def _legend(self) -> None:
        field = self.picture.field
        gas = None if field == PARTICLES else self.picture.scene.gas(field)
        self.query_one("#under", Static).update(scale_text(field, gas, self.picture.size.width - 4))

    def _offer(self) -> None:
        """The fields of the run on show"""
        pick = self.query_one("#field", Pick)
        with pick.prevent(Select.Changed):
            pick.set_options([(render.label(f), f) for f in self.picture.scene.choices])
            pick.value = self.picture.field
        self._legend()

    @on(Picture.Looked)
    def _offer_views(self) -> None:
        """One of the presets, or the user's own once it was turned"""
        if not self.scene:
            return
        known, pick = presets(self.scene), self.query_one("#preset", Pick)
        now = next((name for name, view in known.items() if view == self.picture.view), OWN_VIEW)
        if now != pick.value or len(known) > len(pick._options):
            with pick.prevent(Select.Changed):
                pick.set_options([(name, name) for name in [*known, *([OWN_VIEW] if now == OWN_VIEW else [])]])
                pick.value = now

    # --- room ---

    def _arrange(self) -> None:
        """Gives the picture what the other parts can spare"""
        width, height = self.app.size
        self.query_one(Stripe).display = height >= STRIPE_FROM
        side = width >= FIGURES_FROM if self.figures_wanted is None else self.figures_wanted
        self.query_one("#side").display = side
        self.query_one("#headline").display, self.query_one("#headline").visible = width >= HEADLINE_FROM, not side
        room = {"usual": int(np.clip(round(height * 0.33), 7, 16)), "large": max(7, round(height * 0.55)), "hidden": 1}
        low = self.charts.wanted == "usual" and height < CHARTS_FROM
        self.charts.styles.height = 1 if low else room[self.charts.wanted]

    def action_figures(self) -> None:
        self.figures_wanted = not self.query_one("#side").display
        self._arrange()

    def action_chart_size(self) -> None:
        self.charts.resize(SIZES[(SIZES.index(self.charts.wanted) + 1) % len(SIZES)])

    @on(Charts.Sized)
    def _charts_sized(self) -> None:
        self._arrange()

    def on_resize(self) -> None:
        self._arrange()

    @on(Picture.Resized)
    def _fit(self) -> None:
        if self.scene:
            self._legend()
            self.call_after_refresh(self.seek, self.share)

    # --- time ---

    def _ends(self) -> tuple[float, float]:
        return float(self.scene.times[0]), float(self.scene.times[-1])

    def _ms(self, share: float) -> float:
        return ms_of(share, self._ends())

    def _share(self, ms: float) -> float:
        return share_of(ms, self._ends())

    def seek(self, share: float) -> None:
        if not self.scene:
            return
        self.share, self.held = share, 0.0
        before = self.picture.ms
        self.picture.ms = self.picture.renderer.moment(self._ms(share), self.picture.field)
        if self.picture.ms != before or self.picture._image is None:
            self.picture.ask()
        ms = self.picture.ms
        clock = f"{ms:6.2f} ms on the solver's clock" if self.scene.clock else f"{ms:6.2f} ms  {self.picture.scene.where(ms)}"
        self.query_one(Timeline).set(share, clock, self.playing)
        self.charts.move(ms)
        play, label = self.query_one("#play", Tap), "Pause" if self.playing else "Play"
        if str(play.label) != label:
            play.label = label

    def _tick(self) -> None:
        if not (self.playing and self.scene and self.app.screen is self):
            return
        if self.share >= 1:
            self.held += TICK_S
            if self.held >= HOLD_S:
                self.seek(0.0)
            return
        self.seek(min(1.0, self.share + self.speed * TICK_S / PLAY_S))

    def action_play(self) -> None:
        self.playing = not self.playing
        self.seek(0.0 if self.playing and self.share >= 1 else self.share)

    def action_step(self, by: int) -> None:
        if self.scene:
            self.playing = False
            at = int(np.abs(self.scene.times - self._ms(self.share)).argmin())
            self.seek(self._share(float(self.scene.times[int(np.clip(at + by, 0, len(self.scene.times) - 1))])))

    def action_speed(self, by: int) -> None:
        speeds = list(SPEEDS)
        self.speed = speeds[(speeds.index(self.speed) + by) % len(speeds)]
        self.query_one("#speed", Pick).choose(self.speed)

    @on(Plot.Sought)
    def _sought(self, event: Plot.Sought) -> None:
        self.seek(self._share(event.ms))

    # --- what is shown ---

    def check_action(self, action: str, parameters: tuple) -> bool | None:
        """Leaves out keys for what this file lacks. While a list is open, all keys belong to it."""
        if any(pick.expanded for pick in self.query(Pick)):
            return False
        if action == "bare":
            return bool(self.scene and self.scene.bare)
        if action in ("tab", "chart", "chart_size", "highlight"):
            return bool(self.scene and self.scene.charts)
        return True

    @on(Button.Pressed, "#play")
    def _play_pressed(self) -> None:
        self.action_play()

    @on(Button.Pressed, "#figures")
    def _figures_pressed(self) -> None:
        self.action_figures()

    @on(Select.Changed)
    def _picked(self, event: Select.Changed) -> None:
        value = event.select.value
        if not self.scene or value != event.value:
            return
        if event.select.id == "field" and value != self.picture.field and value in self.picture.scene.choices:
            self._show_field(value)
        elif event.select.id == "speed":
            self.speed = value
        elif event.select.id == "which" and value != (self.picture.scene is self.scene.bare):
            self.swap(value)
        elif event.select.id == "preset" and value in (known := presets(self.scene)) and self.picture.view != known[value]:
            self.picture.look(known[value])

    def _show_field(self, field: str) -> None:
        self.picture.field = field
        self.query_one("#field", Pick).choose(field)
        self._legend()
        self.picture._image = None
        self.seek(self.share)

    def action_field(self, by: int) -> None:
        if self.scene:
            choices = self.picture.scene.choices
            self._show_field(choices[(choices.index(self.picture.field) + by) % len(choices)])

    def action_bare(self) -> None:
        self.swap(self.picture.scene is not self.scene.bare)

    @work(thread=True, exclusive=True, group="swap")
    def swap(self, bare: bool) -> None:
        """Between the can and the bare muzzle"""
        found = self.scene.bare if bare else self.scene
        try:
            if bare not in self.renderers:
                self.renderers[bare] = render.Renderer(found)
            found.gas(self.picture.field if self.picture.field in found.fields else found.fields[0])
        except (ValueError, KeyError, OSError, IndexError) as error:
            self.app.call_from_thread(self.app.notify, f"Can't show this run: {error}", severity="warning")
            bare, found = False, self.scene
        self.app.call_from_thread(self._swapped, bare, found)

    def _swapped(self, bare: bool, found: scene.Scene) -> None:
        self.query_one("#which", Pick).choose(bare)
        self.picture.show(found, self.renderers[bare])
        self._offer()
        self.picture._image = None
        self.seek(self.share)

    def action_tab(self, by: int) -> None:
        self.charts.turn(by)

    def action_highlight(self) -> None:
        self.charts.highlight()

    def action_chart(self, place: int) -> None:
        self.charts.next_chart(place)

    def action_turn(self, yaw: int, pitch: int) -> None:
        self.picture.look(self.picture.view.turned(yaw, pitch))

    def action_zoom(self, by: float) -> None:
        self.picture.look(self.picture.view.zoomed(by))

    def action_move(self, along: int, up: int) -> None:
        self.picture.look(self.picture.view.moved(along / self.picture.view.zoom, up / self.picture.view.zoom))

    def action_reset(self) -> None:
        self.picture.look(View())

    def action_preset(self) -> None:
        if self.scene:
            known, now = presets(self.scene), self.query_one("#preset", Pick).value
            names = list(known)
            self.picture.look(known[names[(names.index(now) + 1) % len(names) if now in names else 0]])

    def action_pictures(self) -> None:
        for one in self.query(Drawn):
            one.clear()
        self.app.next_pictures()
        self.picture.again()

    def action_back(self) -> None:
        self.app.close_viewer()

    def on_screen_suspend(self) -> None:
        for one in self.query(Drawn):
            one.clear()

    def on_screen_resume(self) -> None:
        if self.scene:
            self.picture.again()
