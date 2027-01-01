"""A new run, one question at a time: where it runs, the can, the shot, the detail, and a last look before it starts."""

import json
import re
import threading
from pathlib import Path

from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.message import Message
from textual.screen import ModalScreen, Screen
from textual.suggester import Suggester
from textual.widgets import Button, ContentSwitcher, Footer, Input, Label, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from ssim import EXTENSION, OLD_EXTENSION
from ssim.cloud import commands, local, machines
from ssim.tui import cloud_jobs, hardware, jobs
from ssim.tui.frame import Heading, Lines, Stripe, clock, group, titled

STEPS = (("where", "Where"), ("can", "Can"), ("shot", "Shot"), ("detail", "Detail"), ("review", "Review"))
QUESTIONS = {
    "where": ("Where should it run?", "Local is this computer. Remote is a faster GPU, rented from Modal by the second."),
    "can": ("Which can?", "Type a path to an STL or STEP file, or pick one below. Tab completes it."),
    "shot": ("What is it shot with?", "The usual setup for the cartridge is filled in. Enter on a line changes it."),
    "detail": ("Any details to change?", "These are the settings of the guide in README.md. Most runs need no change."),
    "review": ("Ready?", "The can is checked first. Nothing runs before you start it."),
}
GOOD, WARN, BAD, DIM, KEY = "$text-success", "$text-warning", "$text-error", "$foreground-muted", "$text-accent"
KINDS = (".stl", ".step", ".stp")
HUB = "1-3/8x24"
FIRST = "9mm-luger"
PORTS = {1: "1 mm, like the rest of the can", 0.5: "0.5 mm, takes longer", 0.25: "0.25 mm, takes much longer", 0.125: "0.125 mm, may not fit or finish"}
UNITS = {"auto": "found from its size", "mm": "mm", "in": "inches", "cm": "cm", "m": "m"}
ENDS = {"auto": "found from its holes", "rear": "the low end of its axis", "front": "the high end of its axis"}


def usd(low: float, high: float) -> str:
    return f"~${low:.2f} to ${high:.2f}"


# --- pieces -----------------------------------------------------------------------------------------------------------

class FilePath(Suggester):
    """Completes the path of a file or a folder on the way to it"""

    def __init__(self, kinds: tuple[str, ...] = ()) -> None:
        super().__init__(use_cache=False, case_sensitive=True)
        self.kinds = kinds or KINDS

    async def get_suggestion(self, value: str) -> str | None:
        found = entries(value, self.kinds) if value else []
        return f"{value[:value.rfind('/') + 1]}{found[0].name}{'/' if found[0].is_dir() else ''}" if found else None


def entries(value: str, kinds: tuple[str, ...] = KINDS) -> list[Path]:
    """The files of these kinds, then the folders, that what is typed can still become"""
    folder, _, start = value.rpartition("/")
    try:
        found = sorted(p for p in Path(f"{folder}/" if "/" in value else ".").expanduser().iterdir() if p.name.startswith(start) and not p.name.startswith("."))
        return [p for p in found if p.suffix.lower() in kinds and p.is_file()] + [p for p in found if p.is_dir()]
    except (OSError, RuntimeError):
        return []


class PathInput(Input):
    BINDINGS = [Binding("tab", "complete", "Complete", show=False), Binding("down", "app.focus_next", show=False)]

    def action_complete(self) -> None:
        before, self.cursor_position = self.value, len(self.value)
        self.action_cursor_right()
        if self.value == before:
            self.screen.focus_next()


class Choose(ModalScreen[str]):
    """Pick one from a list that gets shorter as you type"""

    BINDINGS = [Binding("escape", "leave", "Back"), Binding("down", "move(1)", show=False, priority=True), Binding("up", "move(-1)", show=False, priority=True)]
    DEFAULT_CSS = """
    Choose { align: center middle; }
    Choose > Vertical { width: 84; }
    Choose OptionList, Choose OptionList:focus { height: auto; max-height: 16; margin-top: 1; }
    Choose OptionList > .option-list--option-highlighted { background: $primary; color: $on-hot; text-style: bold; }
    """

    def __init__(self, question: str, choices: dict[str, str], now: str) -> None:
        super().__init__()
        self.question, self.choices, self.now = question, choices, now

    def compose(self) -> ComposeResult:
        with titled(Vertical(classes="dialog"), self.question):
            yield Input(placeholder="Type to search", id="search", compact=True)
            yield Lines(id="choices")

    def on_mount(self) -> None:
        self.found("")
        self.query_one("#search").focus()

    def found(self, typed: str) -> None:
        box, words = self.query_one(OptionList), typed.lower().split()
        fits = [k for k, text in self.choices.items() if all(w in f"{k} {text}".lower() for w in words)]
        box.clear_options()
        box.add_options([Option(Content(self.choices[k]), id=k) for k in fits])
        if fits:
            box.highlighted = fits.index(self.now) if self.now in fits else 0

    @on(Input.Changed)
    def typed(self, event: Input.Changed) -> None:
        self.found(event.value)

    def action_move(self, by: int) -> None:
        box = self.query_one(OptionList)
        box.action_cursor_down() if by > 0 else box.action_cursor_up()

    @on(Input.Submitted)
    def submitted(self) -> None:
        box = self.query_one(OptionList)
        if box.highlighted is not None:
            self.dismiss(box.get_option_at_index(box.highlighted).id)

    @on(OptionList.OptionSelected)
    def picked(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)

    def action_leave(self) -> None:
        self.dismiss(None)


class OpenFile(ModalScreen[Path]):
    """Pick a results file or a run's folder"""

    KINDS = (EXTENSION, OLD_EXTENSION)
    BINDINGS = [Binding("escape", "leave", "Back")]
    DEFAULT_CSS = """
    OpenFile { align: center middle; }
    OpenFile > Vertical { width: 84; }
    OpenFile Lines { height: auto; max-height: 14; margin-top: 1; }
    OpenFile #wrong { height: auto; color: $text-warning; }
    """

    def compose(self) -> ComposeResult:
        with titled(Vertical(classes="dialog"), "Open results"):
            yield PathInput(placeholder=f"~/results/my-can{EXTENSION}", id="file", suggester=FilePath(self.KINDS), compact=True)
            yield Static("", id="wrong")
            yield Lines(id="files")

    def on_mount(self) -> None:
        self.typed()

    @on(Input.Changed)
    def typed(self) -> None:
        self.found = entries(self.query_one(Input).value, self.KINDS)[:200]
        self.query_one("#wrong", Static).update("")
        box = self.query_one(Lines)
        box.clear_options()
        box.add_options([Option(Content(f"{p.name}/").stylize(DIM) if p.is_dir() else Content(p.name)) for p in self.found])

    @on(Input.Submitted)
    def given(self) -> None:
        path = Path(self.query_one(Input).value.strip()).expanduser()
        if self.query_one(Input).value.strip() and (path.is_file() or (path / "run.json").is_file()):
            self.dismiss(path.absolute())
        else:
            self.query_one("#wrong", Static).update("There is no such results file")

    @on(OptionList.OptionSelected)
    def picked(self, event: OptionList.OptionSelected) -> None:
        path, box = self.found[event.option_index], self.query_one(Input)
        if path.is_file() or (path / "run.json").is_file():
            self.dismiss(path.absolute())
        else:
            box.value = f"{box.value[:box.value.rfind('/') + 1]}{path.name}/"
            box.focus()
            box.cursor_position = len(box.value)

    def action_leave(self) -> None:
        self.dismiss(None)


class Choice(Static, can_focus=True):
    """A line with an answer. Enter opens the list it is from."""

    BINDINGS = [Binding("enter", "open", "Change", key_display="enter")]
    DEFAULT_CSS = """
    Choice { height: auto; padding: 0 1; }
    Choice:focus { background: $block-cursor-background; color: $block-cursor-foreground; text-style: bold; }
    """

    class Changed(Message):
        def __init__(self, choice: "Choice") -> None:
            super().__init__()
            self.choice = choice

        @property
        def control(self) -> "Choice":
            return self.choice

    def __init__(self, label: str, id: str) -> None:
        super().__init__(id=id)
        self.label, self.choices, self.value = label, {}, ""

    def fill(self, choices: dict[str, str], value: str) -> None:
        self.choices, self.value = choices, value if value in choices else next(iter(choices), "")
        self._paint()

    def _paint(self) -> None:
        name, now = f"{self.label:<20}", self.choices.get(self.value, "")
        self.update(Content(name + now) if self.has_focus else Content.assemble((name, DIM), now))

    def watch_has_focus(self, has_focus: bool) -> None:
        super().watch_has_focus(has_focus)
        self._paint()

    def on_click(self) -> None:
        self.action_open()

    @work
    async def action_open(self) -> None:
        picked = await self.app.push_screen_wait(Choose(self.label, self.choices, self.value))
        if picked is not None and picked != self.value:
            self.fill(self.choices, picked)
            self.post_message(self.Changed(self))


# --- the wizard -------------------------------------------------------------------------------------------------------

class Wizard(Screen):
    BINDINGS = [Binding("escape", "back", "Back"), Binding("ctrl+n", "next", "Next"), Binding("c", "again", "Check again"), Binding("l", "log", "Log"),
                Binding("down", "app.focus_next", show=False), Binding("up", "app.focus_previous", show=False)]
    CSS = """
    Wizard #steps { height: 1; margin: 0 0 1 0; padding: 0 2; }
    Wizard.-low #steps { margin: 1 0 0 0; padding: 0 1; }
    Wizard .step { width: auto; padding: 0 1; color: $dim; }
    Wizard .step.-done { color: $text-success; }
    Wizard .step.-now { background: $tint; color: $accent; text-style: bold; }
    Wizard .between { width: 2; margin: 0 1; color: $line; }
    Wizard #middle { height: 1fr; margin: 0 1; }
    Wizard.-tall #middle { max-height: 30; }
    Wizard #answers { width: 1fr; height: 1fr; }
    Wizard .answer { height: 1fr; }
    Wizard.-tall #answers, Wizard.-tall #so-far { padding: 1 2; }
    Wizard .help { color: $dim; margin: 0 1 1 1; }
    Wizard OptionList, Wizard OptionList:focus { height: auto; max-height: 100%; }
    Wizard OptionList > .option-list--option { padding: 0 1; }
    Wizard #cans { height: 1fr; min-height: 4; margin-top: 1; }
    Wizard #about-where, Wizard #facts, Wizard #check, Wizard #plan { height: auto; margin: 1 1 0 1; }
    Wizard .field { height: 1; }
    Wizard .field Label { width: 20; margin-left: 1; color: $dim; }
    Wizard .field Input { width: 1fr; max-width: 50; }
    Wizard #log { height: 8; margin: 1 1 0 1; display: none; }
    Wizard #log.-shown { display: block; }
    Wizard #so-far { width: 52; height: 1fr; display: none; }
    Wizard.-wide #so-far { display: block; }
    Wizard #move { height: 1; margin: 1 0; padding: 0 2; }
    Wizard.-low #move { margin: 0; }
    Wizard #problem { width: 1fr; height: 1; margin-left: 1; color: $text-warning; text-overflow: ellipsis; text-wrap: nowrap; }
    Wizard #move Button { margin-right: 1; }
    """

    def compose(self) -> ComposeResult:
        from ssim.ballistics.data import cartridge_ids, load_cartridge
        from ssim.geometry.library import load_threads

        self.cartridges = {c: load_cartridge(c) for c in cartridge_ids()}
        self.threads = {t: one for t, one in load_threads().items() if one.major_mm < 20}
        yield Stripe()
        yield Heading("New run")
        with Horizontal(id="steps"):
            for n, (key, _) in enumerate(STEPS):
                if n:
                    yield Static("──", classes="between")
                yield Static("", id=f"step-{key}", classes="step")
        with Horizontal(id="middle"):
            with titled(ContentSwitcher(initial="ask-where", id="answers"), QUESTIONS["where"][0]):
                for key, _ in STEPS:
                    with VerticalScroll(id=f"ask-{key}", classes="answer", can_focus=False):
                        yield Static(QUESTIONS[key][1], classes="help")
                        yield from getattr(self, f"_ask_{key}")()
            yield titled(Static("", id="so-far"), "So far")
        with Horizontal(id="move"):
            yield Button("Back", id="back", compact=True)
            yield Button("Next", id="next", variant="primary", compact=True)
            yield Static("", id="problem")
        yield Footer()

    def _ask_where(self) -> ComposeResult:
        yield Lines(Option("Looking at this computer…", id="looking", disabled=True), id="places")
        yield Static("", id="about-where")

    def _ask_can(self) -> ComposeResult:
        yield PathInput(placeholder="~/cans/my-can.stl", id="path", suggester=FilePath(), compact=True)
        yield Static("", id="facts")
        yield Lines(id="cans")

    def _ask_shot(self) -> ComposeResult:
        yield Choice("Cartridge", "cartridge")
        yield Choice("Load", "load")
        with Horizontal(classes="field"):
            yield Label("Barrel length, in")
            yield Input(type="number", id="barrel", compact=True)
        yield Choice("Barrel thread", "thread")

    def _ask_detail(self) -> ComposeResult:
        yield Choice("Adapter", "mount")
        yield Choice("Cells in side ports", "port")
        yield Choice("The file is in", "units")
        yield Choice("End that screws on", "end")
        yield Choice("GPU on Modal", "machine")

    def _ask_review(self) -> ComposeResult:
        with Horizontal(classes="field"):
            yield Label("Name")
            yield Input(id="name", max_length=70, compact=True)
        with Horizontal(classes="field", id="limit-line"):
            yield Label("Time limit, hours")
            yield Input(f"{cloud_jobs.GUIDE_HOURS:g}", type="number", id="limit", compact=True)
        yield Static("", id="check")
        yield Static("", id="plan")
        yield RichLog(id="log", wrap=True, highlight=False)

    def on_mount(self) -> None:
        self.at, self.where, self.signed = 0, None, None
        # None is the made-up can, once `made_up` says so.
        self.can: Path | None = None
        self.made_up, self.read, self.facts, self.reading = False, None, None, None
        self.named = ""
        self.checked: jobs.Checked | None = None
        self.key: tuple | None = None
        self.checking: local.Stop | None = None
        self.one_check = threading.Lock()
        self.started = False
        # A button ignores keys while it shows that it was pressed, which would lose a quick second Enter.
        self.query_one("#next", Button).active_effect_duration = self.query_one("#back", Button).active_effect_duration = 0
        self.query_one("#cartridge", Choice).fill({i: c.name for i, c in self.cartridges.items()}, FIRST)
        self.query_one("#port", Choice).fill({f"{k:g}": v for k, v in PORTS.items()}, "1")
        self.query_one("#units", Choice).fill(UNITS, "auto")
        self.query_one("#end", Choice).fill(ENDS, "auto")
        self.query_one("#machine", Choice).fill({k: f"{v}, ~${machines.rate(k):.2f} an hour" for k, v in cloud_jobs.MACHINES.items()}, "h100")
        self._usual()
        self._list_cans("")
        self.show(0)

    def on_screen_resume(self) -> None:
        # It may have been built or signed in to meanwhile.
        if self.at == 0:
            self.look()

    def leaving(self) -> tuple[str, str, str, str] | None:
        return ("Leave this new run? What you filled in is lost.", "Leave", "Stay", "Leave the new run") if self.at else None

    def on_unmount(self) -> None:
        for stop in (self.reading, self.checking):
            if stop:
                stop()

    # --- moving ---

    def show(self, at: int) -> None:
        self.at, key = at, STEPS[at][0]
        for n, (name, _) in enumerate(STEPS):
            step = self.query_one(f"#step-{name}", Static).set_class(n < at, "-done").set_class(n == at, "-now")
            step.update(Content(f"{'✓' if n < at else n + 1} {STEPS[n][1]}"))
        answers = self.query_one(ContentSwitcher)
        answers.current, answers.border_title = f"ask-{key}", QUESTIONS[key][0]
        self.say("")
        made_up = self.made_up
        self.query_one("#units").display = self.query_one("#end").display = not made_up
        self.query_one("#machine").display = self.query_one("#limit-line").display = self.where == "modal"
        if key == "detail":
            self._adapters()
        if key == "review":
            self._review()
        self._button()
        self._so_far()
        self.query_one({"where": "#places", "can": "#next" if self._can_known() else "#path", "review": "#name"}.get(key, "#next")).focus()
        self.refresh_bindings()

    def say(self, problem: str) -> None:
        self.query_one("#problem", Static).update(Content(problem))

    def check_action(self, action: str, parameters: tuple) -> bool:
        return {"again": getattr(self, "at", 0) in (0, 4), "log": getattr(self, "at", 0) == 4}.get(action, True)

    def action_back(self) -> None:
        if self.at:
            self.show(self.at - 1)
        else:
            self.dismiss()

    @on(Button.Pressed, "#back")
    def back(self) -> None:
        self.action_back()

    @on(Button.Pressed, "#next")
    def action_next(self) -> None:
        key = STEPS[self.at][0]
        if key == "review":
            # Only its own button, so that no shortcut can spend money.
            if self.focused is self.query_one("#next"):
                self.start()
            else:
                self.query_one("#next").focus()
            return
        problem = getattr(self, f"_problem_{key}", lambda: "")()
        if problem:
            self.say(problem)
        else:
            self.show(self.at + 1)

    def action_again(self) -> None:
        if self.at == 0:
            self.look()
        elif not self.checking:
            self.key = None
            self._review()

    def action_log(self) -> None:
        self.query_one("#log").toggle_class("-shown")

    # --- where ---

    @work(thread=True, exclusive=True, group="look")
    def look(self) -> None:
        self.app.look()
        busy, signed = jobs.busy_run(), cloud_jobs.signed_in()
        self.app.tell(self._looked, busy, signed)

    def _looked(self, busy: str | None, signed: bool) -> None:
        self.busy, self.signed = busy, signed
        places, options = self.query_one("#places", OptionList), [group("Local", first=True)]
        for backend, device, state, said in sorted(self.app.found, key=lambda one: one[1] is None):
            if device is None:
                options.append(Option(Content.assemble(("○ ", DIM), (f"{backend.short}\n  {backend.absent}", DIM)), id=backend.id, disabled=True))
                continue
            ready = state == "ready" and not busy
            told = f"{busy} is running. Only one run at a time here" if busy else said if state == "ready" else f"{said}. Enter shows how"
            options.append(Option(Content.assemble(("● ", GOOD if ready else WARN), (backend.short, "bold"), f"\n  {device.name}. ", (told, GOOD if ready else WARN)), id=backend.id))
        options.append(group("Remote"))
        options.append(Option(Content.assemble(("● ", GOOD if signed else WARN), ("Modal", "bold"), "\n  H100. ", ("Ready" if signed else "Not signed in", GOOD if signed else WARN)), id="modal"))
        now = self._place()
        kept = (now if now != "looking" else None) or self.where or (self.app.backend.id if self.app.backend else "modal")
        places.clear_options()
        places.add_options(options)
        places.highlighted = next((n for n, o in enumerate(options) if o.id == kept and not o.disabled), len(options) - 1)
        self._about()

    @on(OptionList.OptionHighlighted, "#places")
    def _about(self) -> None:
        place, about = self._place(), self.query_one("#about-where", Static)
        if place == "modal" and self.signed is False:
            about.update(Content("Press Enter to sign in. You only do it once."))
        elif place == "modal":
            about.update(Content.assemble((f"An H100 with its CPU and memory is ~${machines.rate('h100'):.2f} an hour. You see an estimate and set a limit before anything starts. "
                                           "The run goes on if you close this.", DIM)))
        else:
            notes = next((d.notes for b, d, _, _ in self.app.found if b.id == place and d), ())
            about.update(Content("\n".join(notes)).stylize(DIM))

    def _place(self) -> str | None:
        places = self.query_one("#places", OptionList)
        return places.get_option_at_index(places.highlighted).id if places.highlighted is not None else None

    @on(OptionList.OptionSelected, "#places")
    def place_picked(self) -> None:
        self.action_next()

    def _problem_where(self) -> str:
        place = self._place()
        if place in (None, "looking"):
            return "Still looking"
        if place == "modal":
            if not self.signed:
                self._set_up("modal")
                return "Sign in to Modal first"
        else:
            if self.busy:
                return f"{self.busy} is still running"
            self.app.chosen = place
            if not self.app.ready:
                self._set_up(place)
                return "Build it first, or pick Modal"
        self.where = place
        return ""

    def _set_up(self, place: str) -> None:
        self.app.show_compute(place)

    # --- can ---

    def _list_cans(self, typed: str) -> None:
        box = self.query_one("#cans", OptionList)
        self.cans: list[Path | None] = []
        options = []

        def add(path: Path | None, text: Content) -> None:
            self.cans.append(path)
            options.append(Option(text))

        if not typed:
            add(None, Content.assemble("Made-up can", ("  to try this out", DIM)))
            for path in recent():
                add(path, Content.assemble(path.name, (f"  used before, in {short(path.parent)}", DIM)))
        # The commands run from the repo's folder, which may be another one.
        whole = self.can is not None and self.can.is_file()
        for path in (p.absolute() for p in entries(typed[:typed.rfind("/") + 1] if whole else typed)[:200]):
            if path not in self.cans:
                add(path, Content(f"{path.name}/").stylize(DIM) if path.is_dir() else Content.assemble(path.name, ("  here" if not typed else "", DIM)))
        box.clear_options()
        box.add_options(options)
        box.highlighted = self.cans.index(self.can) if whole and self.can in self.cans else 0 if options else None

    @on(OptionList.OptionSelected, "#cans")
    def can_picked(self, event: OptionList.OptionSelected) -> None:
        path, box = self.cans[event.option_index], self.query_one("#path", Input)
        if path is None:
            from ssim.geometry import plain

            self.made_up, self.can, box.value = True, None, ""
            self._facts(f"A made-up 9mm can, {2 * plain.OUTSIDE:g} mm wide and {plain.LENGTH:g} mm long", [])
            self._suggest_name()
            self.query_one("#next").focus()
        elif path.is_dir():
            typed = box.value
            box.value = f"{typed[:typed.rfind('/') + 1]}{path.name}/"
            box.focus()
            box.cursor_position = len(box.value)
        else:
            box.value = short(path)
            self._read(path)

    @on(Input.Changed, "#path")
    def path_typed(self, event: Input.Changed) -> None:
        if not event.value and self.made_up:
            self._list_cans("")
            return
        path = Path(event.value.strip()).expanduser().absolute() if event.value.strip() else None
        self.made_up = False
        if path != self.can:
            self.can, self.read = path, None
            self.query_one("#facts", Static).update("")
        self._list_cans(event.value)
        self._so_far()

    @on(Input.Submitted, "#path")
    def path_given(self) -> None:
        box = self.query_one("#path", Input)
        if self._can_known():
            self.action_next()
        elif self.can and self.can.is_dir():
            box.value = box.value.rstrip("/") + "/"
            box.cursor_position = len(box.value)
        elif self.can and self.can.is_file():
            if not self.reading:
                self._read(self.can)
        else:
            self.say("There is no such file")

    def _can_known(self) -> bool:
        return self.made_up or (self.can is not None and self.read == self.can and self.facts is not None)

    def _read(self, path: Path) -> None:
        self.say("")
        if self.reading:
            self.reading()
        if path.suffix.lower() not in KINDS:
            self.query_one("#facts", Static).update(Content("This isn't an STL or STEP file").stylize(BAD))
            return
        self.can, self.read, self.facts, self.reading = path, None, None, local.Stop()
        self.query_one("#facts", Static).update(Content("Reading it…").stylize(DIM))
        self.inspect(path, self.reading)

    @work(thread=True, group="read")
    def inspect(self, path: Path, stop: local.Stop) -> None:
        lines: list[str] = []
        try:
            good = hardware.run([*jobs.SSIM, "geometry", "inspect", str(path), "--json"], lines.append, stop)
            facts, problem = (json.loads("\n".join(lines[next(i for i, line in enumerate(lines) if line.startswith("{")):])), "") if good else (None, lines[-1] if lines else "It can't be read")
        except (OSError, ValueError, StopIteration) as error:
            facts, problem = None, str(error) or "It can't be read"
        if not stop.asked:
            self.app.tell(self._is_read, path, facts, problem.removeprefix("error: "))

    def _is_read(self, path: Path, facts: dict | None, problem: str) -> None:
        self.reading = None
        if path != self.can:
            return
        self.read, self.facts = path, facts
        if facts is None:
            self.query_one("#facts", Static).update(Content(problem).stylize(BAD))
            return
        fits = {"hub": "takes a HUB adapter", "direct": "screws straight onto the barrel"}.get(facts["suggested_mount"], "its thread wasn't recognised")
        narrowest = min((b["diameter_mm"] for b in facts["bores"]), default=None)
        self._facts(f"{facts['od_mm']:g} mm wide and {facts['length_mm']:g} mm long, {fits}" + (f", narrowest bore {narrowest:g} mm" if narrowest else ""), facts["notes"])
        # Another can has other holes.
        for name in ("units", "end"):
            self.query_one(f"#{name}", Choice).fill(self.query_one(f"#{name}", Choice).choices, "auto")
        self.query_one("#mount", Choice).value = ""
        self._suggest_name()
        self._so_far()
        if self.at == 1:
            self.query_one("#next").focus()

    def _facts(self, text: str, notes: list[str]) -> None:
        # The notes are written for the command line.
        notes = [n.replace("Check --units", "Check the units under Detail").replace(" (--mount-end)", " under Detail") for n in notes]
        self.fact = text
        self.query_one("#facts", Static).update(Content("\n").join([Content(text).stylize(GOOD), *(Content(n).stylize(WARN) for n in notes)]))
        self._so_far()

    def _problem_can(self) -> str:
        if self._can_known():
            return ""
        if self.reading:
            return "Still reading the file"
        if self.can and self.can.is_file() and self.read != self.can:
            self._read(self.can)
            return "Reading the file"
        return "This file can't be used" if self.can and self.read == self.can else "Pick a can's file, or the made-up can"

    # --- shot ---

    def _usual(self) -> None:
        """What a cartridge usually comes with"""
        from ssim.results.pack import CALIBERS

        picked = self.query_one("#cartridge", Choice).value
        cartridge = self.cartridges[picked]
        loads = {i: i + (f", {one.velocity / 0.3048:.0f} fps from a {one.test_barrel / 0.0254:g} in barrel" if one.velocity else "") for i, one in cartridge.loads.items()}
        self.query_one("#load", Choice).fill(loads, "147-xtp-ultimate-max" if picked == FIRST else "")
        self.query_one("#barrel", Input).value = f"{cartridge.default_barrel / 0.0254:g}"
        self.query_one("#thread", Choice).fill({t: f"{t}, {one.typical_use}" for t, one in self.threads.items()}, CALIBERS[picked][1] if picked in CALIBERS else "1/2x28")
        self._suggest_name()

    @on(Choice.Changed)
    def chosen(self, event: Choice.Changed) -> None:
        if event.choice.id == "cartridge":
            self._usual()
        self._suggest_name()
        self._so_far()

    @on(Input.Changed, "#barrel")
    def barrel_typed(self) -> None:
        self._so_far()

    @on(Input.Submitted, "#barrel")
    def barrel_given(self) -> None:
        self.action_next()

    def _number(self, name: str) -> float:
        try:
            return float(self.query_one(f"#{name}", Input).value)
        except ValueError:
            return 0.0

    def _problem_shot(self) -> str:
        return "" if 1 <= self._number("barrel") <= 40 else "Give a barrel length from 1 to 40 inches"

    # --- detail ---

    def _adapters(self) -> None:
        """Those for the barrel's thread. A can with a HUB thread can't do without one."""
        from ssim.geometry.commands import _rows

        box, thread = self.query_one("#mount", Choice), self.query_one("#thread", Choice).value
        found = {"none": "none, the can screws onto the barrel"} | {row["id"]: f"{row['name']}, to {row['can_thread']}" for row in _rows() if thread in row["barrel_threads"]}
        hub = not self.made_up and self.facts and self.facts["suggested_mount"] == "hub"
        usual = f"generic:{thread}:{HUB}" if hub else "none"
        box.fill(found, box.value if box.value in found else usual if usual in found else "none")

    # --- review ---

    def _suggest_name(self) -> None:
        """Follows the can and the load until the user types another"""
        box = self.query_one("#name", Input)
        if box.value != self.named:
            return
        can = "made-up" if self.made_up or not self.can else self.can.stem
        weight = self.query_one("#load", Choice).value.split("-")[0]
        name = re.sub(r"[^\w.-]+", "-", f"{can}-{weight}", flags=re.ASCII).strip("-._")[:60] or "can"
        self.named, n = name, 2
        while _taken(self.named):
            self.named, n = f"{name}-{n}", n + 1
        box.value = self.named

    def setup(self) -> jobs.Setup:
        value = lambda name: self.query_one(f"#{name}", Choice).value  # noqa: E731
        mount = value("mount")
        units, end = ("auto", "auto") if self.made_up else (value("units"), value("end"))
        return jobs.Setup(None if self.made_up else self.can, value("cartridge"), value("load"), value("thread"), self._number("barrel"), self.query_one("#name", Input).value.strip(),
                          None if mount in ("", "none") else mount, float(value("port")), units, end)

    def machine(self) -> str:
        return self.query_one("#machine", Choice).value if self.where == "modal" else "h100"

    def _review(self) -> None:
        """Check it, unless nothing has changed since the last time"""
        self._suggest_name()
        setup = self.setup()
        given = tuple(v for k, v in vars(setup).items() if k != "name")
        key = (given, self.can.stat().st_mtime_ns if self.can and self.can.exists() else 0, self.where, self.machine())
        if key == self.key and (self.checking or self.checked):
            self._reviewed()
            return
        if self.checking:
            self.checking()
        self.key, self.checked, self.checking, self.trouble = key, None, local.Stop(), ""
        self.query_one(RichLog).clear()
        self._reviewed()
        backend = next((b for b in hardware.BACKENDS if b.id == self.where), None)
        self.check(setup, key, self.checking, backend is None or backend.amrex != "NONE", "single" if backend and backend.amrex == "SYCL" else "double", self.machine())

    @work(thread=True, group="check")
    def check(self, setup: jobs.Setup, key: tuple, stop: local.Stop, gpu: bool, precision: str, machine: str) -> None:
        log = self.query_one(RichLog)
        # One that was stopped may still be tidying up in the same folder.
        with self.one_check:
            if stop.asked:
                return
            try:
                found, problem = jobs.check(setup, gpu, lambda line: self.app.tell(log.write, line), stop, machine, precision), ""
            except (ValueError, OSError, KeyError) as error:
                found, problem = None, str(error)
        if not stop.asked:
            self.app.tell(self._is_checked, key, found, problem)

    def _is_checked(self, key: tuple, found: jobs.Checked | None, problem: str) -> None:
        if key != self.key:
            return
        self.checking = None
        self.checked = found
        self.trouble = problem
        if found and found.ok and self.where == "modal" and found.hours:
            box = self.query_one("#limit", Input)
            if self._number("limit") < found.hours[0][1] and box.value == f"{cloud_jobs.GUIDE_HOURS:g}":
                from math import ceil

                box.value = f"{min(cloud_jobs.MOST_HOURS, ceil(found.hours[0][1] * 2) / 2):g}"
        self._reviewed()
        if self.at == 4 and not (found and found.ok):
            # Away from the name, where c and l are only letters.
            self.query_one("#back").focus()
        elif self.at == 4 and self.where != "modal":
            self.query_one("#next").focus()

    def cost(self) -> tuple[float, float] | None:
        """What the runs are estimated to cost, lowest and highest"""
        rows = self.checked.rows if self.checked else None
        if not rows:
            return None
        rows = rows[:1] if self.checked.bare else rows
        return sum(r["usd_range"][0] for r in rows), sum(r["usd_range"][1] for r in rows)

    def most(self) -> float:
        return cloud_jobs.most_usd(self.machine(), cloud_jobs.limits(self._number("limit"), self.checked.bare is None))

    def _reviewed(self) -> None:
        box, plan = self.query_one("#check", Static), self.query_one("#plan", Static)
        checked = self.checked
        plan.update("")
        if self.checking:
            box.update(Content("Checking the can and the bullet's way through it…").stylize(DIM))
        elif not checked or not checked.ok:
            errors = [n.removeprefix("error: ") for n in (checked.notes if checked else []) if n.startswith("error: ")]
            said = "\n".join(errors[:3]) + (f"\nand {len(errors) - 3} more" if len(errors) > 3 else "") or self.trouble or "Press l to see why"
            box.update(Content.assemble(("This can't run as it is. Go back to change it\n", BAD), said))
        else:
            box.update(self._clearance(checked.notes))
            plan.update(self._plan(checked))
        self._button()
        self._so_far()

    def _clearance(self, notes: list[str]) -> Content:
        worst = next((n.removeprefix("worst case: ") for n in notes if n.startswith("worst case: ")), "")
        verdict, _, conditions = worst.partition(", ")
        style = {"pass": GOOD, "tight": WARN}.get(verdict, BAD)
        text = {"pass": "The bullet clears the can", "tight": "The bullet clears the can, but it is tight", "fail": "The bullet could touch the can"}.get(verdict, "The can was read")
        warnings = [n.removeprefix("warning: ") for n in notes if n.startswith("warning: ")]
        return Content("\n").join([Content.assemble((text, style), (f", {conditions}" if conditions and not warnings else "", DIM)), *(Content(w[:1].upper() + w[1:]).stylize(WARN) for w in warnings[:4])])

    def _plan(self, checked: jobs.Checked) -> Content:
        from ssim.tui.app import expected

        parts: list = [("Runs   ", DIM), "the can, then the bare muzzle" if self.where != "modal" else "the can and the bare muzzle, each on its own GPU once one is free"]
        if checked.bare:
            parts[1] = f"the can. The finished bare run {checked.bare} is used again"
        if self.where != "modal":
            device = next((d for b, d, _, _ in self.app.found if b.id == self.where), None)
            return Content.assemble(*parts, ("\nTime   ", DIM), expected(checked.hours, device) if device else "")
        cost = self.cost()
        if cost is None:
            return Content.assemble(*parts, ("\nThe cost couldn't be worked out, so this can't be started from here", BAD))
        hours, name = checked.hours, cloud_jobs.MACHINES[self.machine()].split(",")[0]
        times = [f"~{clock(low * 3600)} to {clock(high * 3600)}" for low, high in hours]
        parts += [("\nTime   ", DIM), f"{times[0]} for the can" + ("" if checked.bare else f", {times[1]} for the bare muzzle"),
                  ("\nCost   ", DIM), (usd(*cost), "bold"), f" in all, at ~${machines.rate(self.machine()):.2f} an hour for an {name}"]
        basis = (f"\nEstimated as `ssim estimate` does, at Modal's list prices of {machines.PRICES_FROM}. Yours can differ", DIM)
        if problem := self._limit_problem():
            return Content.assemble(*parts, basis, (f"\n{problem}", WARN))
        parts += [("\nLimit  ", DIM), f"at most ${self.most():.2f}, if {'it reaches its' if checked.bare else 'both reach their'} limit and take 15 min to save", basis]
        if hours[0][1] > self._number("limit"):
            parts.append(("\nThe can may need more time than that. It then stops with a checkpoint, and going on costs more", WARN))
        if local.commit().endswith("-edited"):
            parts.append(("\nModal gets the last committed solver, without your changes to it", WARN))
        return Content.assemble(*parts)

    def _limit_problem(self) -> str:
        from ssim.cloud import estimate

        try:
            cloud_jobs.check_hours(self._number("limit"))
        except ValueError as error:
            return str(error)
        row = self.checked.rows[0]
        return (estimate.too_much(row, self._number("limit")) or "") if row["port_mm"] < 1 else ""

    @on(Input.Changed, "#limit")
    def limit_typed(self) -> None:
        if self.checked and self.checked.ok:
            self._reviewed()

    @on(Input.Changed, "#name")
    def name_typed(self) -> None:
        self._so_far()

    @on(Input.Submitted, "#name")
    @on(Input.Submitted, "#limit")
    def line_given(self, event: Input.Submitted) -> None:
        limit = self.query_one("#limit")
        (limit if event.input.id == "name" and self.where == "modal" else self.query_one("#next")).focus()

    def _button(self) -> None:
        button, cost = self.query_one("#next", Button), None
        button.label, button.variant = "Next", "primary"
        if STEPS[self.at][0] == "review":
            button.label, button.variant = "Start", "success"
            if self.where == "modal":
                cost = self.cost()
                button.label, button.variant = f"Start on Modal, {usd(*cost)}…" if cost else "Start on Modal…", "warning"
        button.refresh(layout=True)

    def start(self) -> None:
        setup, problem = self.setup(), ""
        if self.started:
            return
        try:
            jobs.check_name(setup.name)
        except ValueError as error:
            problem = str(error).replace("--name", "The name")
        if self.checking:
            problem = "Still checking"
        elif not self.checked or not self.checked.ok:
            problem = "This can't run as it is"
        elif self.where == "modal" and self.cost() is None:
            problem = "The cost isn't known"
        elif self.where == "modal":
            problem = problem or self._limit_problem()
        if problem:
            self.say(problem)
        elif self.where == "modal":
            self._confirm(setup)
        elif self.app.can_start():
            try:
                folder = jobs.create(setup, self.checked, self.app.backend)
            except (ValueError, OSError) as error:
                self.say(str(error))
                return
            self._remember()
            self.started = True
            self.app.pop_screen()
            self.app.begin(jobs.Job(folder))

    @work(exclusive=True, group="confirm")
    async def _confirm(self, setup: jobs.Setup) -> None:
        from ssim.tui.app import Ask

        hours, machine, runs = self._number("limit"), self.machine(), "1 run" if self.checked.bare else "2 runs"
        name = cloud_jobs.MACHINES[machine].split(",")[0]
        said = (f"Start {runs} on Modal? This costs real money, paid by your Modal account.\n\nEstimated: {usd(*self.cost())} on an {name}\nAt most: ${self.most():.2f}, at the limit you set")
        if not await self.app.push_screen_wait(Ask(said, "Start and pay", "Not now", "Start on Modal")) or self.started:
            return
        self.started = True
        try:
            plan = cloud_jobs.new(setup, self.checked, machine, hours)
            cloud_jobs.launch(plan)
        except (ValueError, OSError) as error:
            self.started = False
            self.say(str(error))
            return
        self._remember()
        self.app.pop_screen()
        self.app.follow(setup.name)

    def _remember(self) -> None:
        if self.can:
            remember(self.can)

    # --- so far ---

    def _so_far(self) -> None:
        if not hasattr(self, "fact") and self.made_up:
            return
        value = lambda name: self.query_one(f"#{name}", Choice)  # noqa: E731
        rows = []
        if self.at > 0:
            backend = next((b.short for b in hardware.BACKENDS if b.id == self.where), "")
            rows.append(("Where", f"Remote, Modal {cloud_jobs.MACHINES[self.machine()].split(',')[0]}" if self.where == "modal" else f"Local, {backend}"))
        if self._can_known():
            rows.append(("Can", f"{'made-up can' if self.made_up else self.can.name}\n{self.fact}"))
        if self.at > 1:
            rows += [("Cartridge", value("cartridge").choices[value("cartridge").value]), ("Load", value("load").value), ("Barrel", f"{self._number('barrel'):g} in, {value('thread').value}")]
        if self.at > 2 and value("mount").choices:
            rows.append(("Adapter", value("mount").choices[value("mount").value]))
            if value("port").value != "1":
                rows.append(("Side ports", f"{value('port').value} mm cells"))
        self.query_one("#so-far", Static).update(Content("\n\n").join([Content.assemble((name, DIM), f"\n{text}") for name, text in rows]))


# --- cans used before -------------------------------------------------------------------------------------------------

def short(path: Path) -> str:
    """With ~ for the home folder"""
    path = path.expanduser().absolute()
    return f"~/{path.relative_to(Path.home())}" if path.is_relative_to(Path.home()) else str(path)


def _recent_file() -> Path:
    return commands.RUNS / "geometry/recent-cans.json"


def recent() -> list[Path]:
    try:
        return [p for p in map(Path, json.loads(_recent_file().read_text())) if p.is_file()][:8]
    except (OSError, ValueError, TypeError):
        return []


def remember(can: Path) -> None:
    can = can.absolute()
    _recent_file().parent.mkdir(parents=True, exist_ok=True)
    _recent_file().write_text(json.dumps([str(can), *(str(p) for p in recent() if p != can)][:8]))


def _taken(name: str) -> bool:
    try:
        jobs.check_name(name)
    except ValueError:
        return True
    return False
