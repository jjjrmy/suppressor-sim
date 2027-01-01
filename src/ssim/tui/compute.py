"""The places a run can happen, how each is doing, and the one thing to do about it. On the home screen, or in a dialog where there is no room."""

import threading
from collections import deque
from dataclasses import dataclass, field

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.content import Content
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from ssim.cloud import local, machines
from ssim.tui import cloud_jobs, hardware
from ssim.tui.frame import Lines, group, titled
from ssim.tui.looks import BAD, DIM, GOOD, WAIT, WARM, css

STATES = {"ready": ("Ready", GOOD), "old": ("Build again", WAIT), "none": ("Not built", WAIT), "absent": ("Not here", DIM)}
SIGNED = {None: ("Looking…", DIM), True: ("Ready", GOOD), False: ("Not signed in", WAIT)}


@dataclass
class Task:
    """A build or a sign-in. It belongs to the app, so it goes on when the screen changes."""
    place: str
    stop: local.Stop = field(default_factory=local.Stop)
    lines: deque = field(default_factory=lambda: deque(maxlen=500))
    count: int = 0
    over: bool = False
    good: bool = False

    def start(self, backend: hardware.Backend | None) -> None:
        threading.Thread(target=self._run, args=(backend,), name="set up", daemon=True).start()

    def tell(self, line: str) -> None:
        self.lines.append(line)
        self.count += 1

    def _run(self, backend: hardware.Backend | None) -> None:
        why = ""
        try:
            self.good = hardware.build(backend, backend.detect(), self.tell, self.stop) if backend else hardware.run(cloud_jobs.SIGN, self.tell, self.stop)
        except OSError as error:
            why = f" {error}"
        if not self.good:
            self.tell("Stopped" if self.stop.asked else ("The build failed." if backend else "Signing in didn't work.") + why)
        self.over = True


class Compute(VerticalScroll, can_focus=False):
    DEFAULT_CSS = """
    Compute #places { height: auto; }
    Compute #about { height: auto; margin-top: 1; }
    Compute #do { margin-top: 1; }
    Compute #log { height: 1fr; min-height: 6; margin-top: 1; }
    """

    class Looked(Message):
        """Something may have changed"""

    def __init__(self, place: str | None = None, **more) -> None:
        super().__init__(**more)
        self.place, self.told, self.seen = place, 0, None

    def compose(self) -> ComposeResult:
        yield Lines(Option("Looking…", id="looking"), id="places")
        yield Static("", id="about")
        yield Button("", id="do", variant="primary", compact=True)
        yield RichLog(id="log", wrap=True, min_width=20, max_lines=1000)

    def on_mount(self) -> None:
        self.query_one("#do").display = self.query_one(RichLog).display = False
        self.set_interval(0.3, self._tick)
        if self.app.found:
            self.fill()
        self.look()

    @work(thread=True, exclusive=True, group="look")
    def look(self) -> None:
        self.app.look()
        self.app.tell(self.fill)
        self.app.signed = cloud_jobs.signed_in()
        self.app.tell(self.fill)

    def fill(self) -> None:
        local = [(b.id, b.short, *STATES[state]) for b, _, state, _ in sorted(self.app.found, key=lambda one: one[1] is None)]
        line = lambda key, name, said, colour: Option(Content.assemble((f"{name:<14}", "bold" if said != "Not here" else css(DIM)), (f"● {said}", css(colour))), id=key)  # noqa: E731
        options = [group("Local", first=True), *(line(*row) for row in local), group("Remote"), line("modal", "Modal", *SIGNED[self.app.signed])]
        kept, places = self.place or (self.app.backend.id if self.app.backend else "modal"), self.query_one("#places", OptionList)
        with self.prevent(OptionList.OptionHighlighted):
            places.clear_options()
            places.add_options(options)
            places.highlighted = next((n for n, option in enumerate(options) if option.id == kept), len(options) - 1)
        self.place = options[places.highlighted].id
        self._about()
        self.post_message(self.Looked())

    @on(OptionList.OptionHighlighted, "#places")
    def moved(self, event: OptionList.OptionHighlighted) -> None:
        if event.option.id != "looking":
            self.place = event.option.id
            self._about()

    def _about(self) -> None:
        if not self.app.found:
            return
        lines, button = self._modal_says() if self.place == "modal" else self._backend_says()
        if (task := self.app.setting_up) and not task.over and task.place == self.place:
            lines, button = ["Waiting for your browser…" if self.place == "modal" else "Building. You can do other things meanwhile."], "Stop"
        self.query_one("#about", Static).update(Content("\n").join(Content.assemble(*line) if isinstance(line, tuple) else Content(line) for line in lines))
        do = self.query_one("#do", Button)
        do.label, do.display = button, bool(button)
        self.query_one(RichLog).display = bool(task and task.place == self.place and not task.good)

    def _modal_says(self) -> tuple[list, str]:
        lines = [f"H100, ~${machines.rate('h100'):.2f} an hour, billed to your Modal account.", ""]
        if self.app.signed is not False:
            return [*lines, "You see the price before a run starts."], ""
        return [*lines, ("Make an account at ", Content.from_markup("[@click=app.visit('https://modal.com')]modal.com[/]"), " with a payment method, then sign in. Your browser opens for it.")], "Sign in"

    def _backend_says(self) -> tuple[list, str]:
        backend, device, state, _ = next(one for one in self.app.found if one[0].id == self.place)
        if device is None:
            return [backend.absent], ""
        lines = [device.name, *device.notes, ""]
        if state == "ready":
            return [*lines, *(["The first run is slow to start, because the Mac compiles the GPU code then."] if backend.id == "metal" else [])], ""
        if lacks := self.app.lacks.get(backend.id):
            return [*lines, "Some tools are missing. Run this in another window:", *(((lack.fix, css(WARM)),) for lack in lacks)], "Check again"
        if state == "old":
            return [*lines, "What is built here is out of date. Building takes some minutes."], "Build again"
        return [*lines, "Has to be built once. That takes some minutes and downloads what it needs."], "Build"

    @on(Button.Pressed, "#do")
    @on(OptionList.OptionSelected, "#places")
    def act(self, event: Message) -> None:
        event.stop()
        task, place = self.app.setting_up, self.place
        if not self.query_one("#do").display:
            return
        if task and not task.over:
            # Only its button stops it, or a second Enter would.
            if task.place == place and isinstance(event, Button.Pressed):
                task.stop()
            elif task.place != place:
                self.app.notify("One at a time", severity="warning")
        elif self.app.lacks.get(place):
            self.look()
        elif place == "modal" or self.app.can_start(needs_solver=False):
            if place != "modal":
                self.app.chosen = place
            self.app.setting_up = Task(place)
            self.app.setting_up.start(self.app.backend if place != "modal" else None)
            self._tick()

    def _tick(self) -> None:
        task, log = self.app.setting_up, self.query_one(RichLog)
        if task is None or self.seen == (task, True):
            return
        if self.seen is None or self.seen[0] is not task:
            self.seen, self.told = (task, False), 0
            log.clear()
            self._about()
        over = task.over
        if new := min(task.count - self.told, len(task.lines)):
            lines = list(task.lines)[-new:]
            self.told = task.count
            for n, line in enumerate(lines):
                log.write(Text(line, css(BAD) if over and not task.good and n == len(lines) - 1 else ""))
        if over:
            self.seen = task, True
            self._about()
            self.look()


class ComputeDialog(ModalScreen[None]):
    BINDINGS = [Binding("escape", "dismiss", "Back")]
    AUTO_FOCUS = "#places"
    DEFAULT_CSS = """
    ComputeDialog { align: center middle; }
    ComputeDialog > Vertical { width: 64; }
    ComputeDialog Compute { height: auto; max-height: 100%; }
    ComputeDialog Compute #log { height: 8; }
    """

    def __init__(self, place: str | None = None) -> None:
        super().__init__()
        self.place = place

    def compose(self) -> ComposeResult:
        with titled(Vertical(classes="dialog"), "Compute"):
            yield Compute(self.place)
            yield Button("Close", id="close", compact=True)

    @on(Button.Pressed, "#close")
    def close(self) -> None:
        self.dismiss()
