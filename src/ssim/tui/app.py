"""The app of `ssim tui`, and its screens for a run that is going. The home screen is in home.py, a new run in wizard.py, one on Modal in cloud_view.py, and the viewer in view.py."""

import contextlib
import signal
import threading
import time
from dataclasses import replace
from pathlib import Path

from rich.text import Text
from textual import app as textual_app
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, ProgressBar, RichLog, Static

from ssim.cloud import machines
from ssim.tui import cloud_jobs, hardware, jobs, looks, render, scene, terminal
from ssim.tui.cloud_view import CloudGoing
from ssim.tui.compute import ComputeDialog, Task
from ssim.tui.frame import CSS, THEME, Heading, Stripe, clock, progress, titled
from ssim.tui.help import Help, keys_of
from ssim.tui.home import Home
from ssim.tui.view import Picture, Viewer, scale_text

LIVE_S = 3.0


def expected(hours: list[list[float]] | None, device: hardware.Device) -> str:
    """How long the two runs may take, only from figures in the docs"""
    if hours is None:
        return "How long it takes couldn't be worked out."
    say = lambda low, high: f"~{clock(low * 3600)} to {clock(high * 3600)}"  # noqa: E731
    can, bare = hours
    if device.times_h100 is None:
        return f"There is no figure for this hardware. An H100 would take {say(*can)} for the can and {say(*bare)} for the bare muzzle, and this can take far longer."
    low, high = device.times_h100
    return (f"{say(can[0] * low, can[1] * high)} for the can, then {say(bare[0] * low, bare[1] * high)} for the bare muzzle. "
            "Worked out from other runs on other machines, so yours can differ.")


class Ask(ModalScreen[bool]):
    """A question with two answers"""

    BINDINGS = [Binding("escape", "no", "No")]
    DEFAULT_CSS = """
    Ask { align: center middle; }
    Ask > Vertical { width: 68; }
    Ask Horizontal { height: auto; margin-top: 1; align-horizontal: right; }
    Ask Button { margin-left: 2; }
    """

    def __init__(self, question: str, yes: str, no: str, title: str = "Are you sure?") -> None:
        super().__init__()
        self.question, self.yes, self.no, self.asks = question, yes, no, title

    def compose(self) -> ComposeResult:
        with titled(Vertical(classes="dialog"), self.asks):
            yield Static(Text(self.question))
            with Horizontal():
                yield Button(self.no, id="no", variant="primary", compact=True)
                yield Button(self.yes, id="yes", variant="error", compact=True)

    def on_mount(self) -> None:
        self.query_one("#no").focus()

    @on(Button.Pressed)
    def answered(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_no(self) -> None:
        self.dismiss(False)


# --- a run that is going ----------------------------------------------------------------------------------------------

STAGES = {"can": "The can", "bare": "The bare muzzle", "figures": "Working out sound and heat", "pack": "Writing the results file",
          "done": "Done", "stopped": "Stopped", "failed": "It didn't finish"}


class Going(Screen):
    BINDINGS = [Binding("s", "stop", "Stop"), Binding("r", "resume", "Go on"), Binding("v", "view", "Open results"), Binding("f", "field", "Field"), Binding("escape", "back", "Runs")]

    def __init__(self, job: jobs.Job) -> None:
        super().__init__()
        self.job, self.lines, self.shown, self.looked = job, 0, None, 0.0

    def compose(self) -> ComposeResult:
        yield Stripe()
        yield Heading(self.job.folder.name)
        with titled(Vertical(id="progress"), "Progress"):
            yield Static("", id="stage")
            yield progress()
            yield Static("", id="figures")
        with Horizontal(id="both"):
            with titled(Vertical(id="live"), "The gas now"):
                yield Picture(id="picture")
                yield Static("The gas shows here once the solver has saved some", id="under")
            yield titled(RichLog(id="log", wrap=False, max_lines=1000), "Solver")
        yield Footer()

    def on_mount(self) -> None:
        self.set_interval(0.5, self._tick)
        self._tick()

    def _tick(self) -> None:
        now = self.job.now
        name = f"{STAGES[now.stage]}{f': {now.folder.name}' if now.stage in ('can', 'bare') else ''}"
        said = now.message if now.stage == "stopped" else f"{name}. {now.message}" if now.message else name
        self.query_one("#stage", Static).update(Text(said, {"failed": f"bold {looks.css(looks.BAD)}", "stopped": f"bold {looks.css(looks.WAIT)}", "done": f"bold {looks.css(looks.GOOD)}"}.get(now.stage, "bold")))
        running = now.stage in ("can", "bare")
        if running:
            self.query_one(ProgressBar).update(progress=100 * (now.t_ms or 0) / now.end_ms if now.end_ms else 0)
        elif now.stage == "done":
            self.query_one(ProgressBar).update(progress=100)
        self.query_one("#figures", Static).update(self._figures(now) if running else "")
        log = self.query_one(RichLog)
        if new := now.lines - self.lines:
            for line in list(now.log)[-new:]:
                log.write(Text(line))
            self.lines = now.lines
        if running and time.monotonic() - self.looked > LIVE_S and self.app.screen is self:
            self.looked = time.monotonic()
            self.look(now.folder)

    def _figures(self, now: jobs.Progress) -> Text:
        left = jobs.left_s(list(now.samples), now.end_ms)
        saved = now.checkpoint_s()
        rows = [("Simulated", f"{now.t_ms:.3f} of {now.end_ms:g} ms" if now.t_ms is not None else "starting"), ("Time so far", clock(now.elapsed_s)),
                ("Time left", f"~{clock(left)} at this pace" if left is not None else "not known yet"),
                ("Speed", f"{now.speed:.2g} cell-steps/s" if now.speed else "…"), ("Checkpoint", f"{clock(saved)} ago" if saved is not None else "none yet, every 10 min")]
        text = Text()
        for name, value in rows:
            text.append(f"{name} ", looks.css(looks.DIM)).append(f"{value}    ")
        return text

    @work(thread=True, exclusive=True, group="live")
    def look(self, folder: Path) -> None:
        """The newest moment the solver has saved"""
        before = self.shown if self.shown and self.shown[0] == folder else None
        try:
            newest = sum(1 for _ in folder.glob("out/slice_*.bin"))
            if not newest or (before and before[1] == newest):
                return
            found = scene.from_folder(folder, newest_only=True, like=before[2] if before else None)
            renderer = before[3] if before else render.Renderer(found)
            # Only the shape is kept in there, and this is the same one.
            renderer.scene = found
            self.app.call_from_thread(self._look, (folder, newest, found, renderer))
        except (ValueError, OSError, KeyError, IndexError, RuntimeError):
            # The solver may be halfway through a file. The next look is soon.
            return

    def _look(self, shown: tuple) -> None:
        self.shown, found = shown, shown[2]
        picture = self.query_one(Picture)
        picture.ms = float(found.times[-1])
        picture.show(found, shown[3])
        self._legend()

    def _legend(self) -> None:
        picture, found = self.query_one(Picture), self.shown[2]
        text = scale_text(picture.field, found.gas(picture.field), picture.size.width - 4)
        self.query_one("#under", Static).update(text.append(f"\nAt {picture.ms:.3f} ms{' on the solver clock' if found.clock else ' after the bullet left'}. Unfinished, so don't rely on it.", looks.css(looks.DIM)))

    def action_field(self) -> None:
        if self.shown:
            picture, fields = self.query_one(Picture), self.shown[2].fields
            picture.field = fields[(fields.index(picture.field) + 1) % len(fields)]
            self._legend()
            picture.ask()

    @work
    async def action_stop(self) -> None:
        if not self.job.over and await self.app.push_screen_wait(Ask(f"Stop this run? {self.app.loss()}", "Stop it", "Keep running", "Stop this run")):
            self.job.stop()

    def action_resume(self) -> None:
        if self.job.over and self.job.now.stage != "done" and self.app.can_start(needs_solver=False):
            self.app.pop_screen()
            self.app.begin(jobs.Job(self.job.folder))

    def action_view(self) -> None:
        if self.job.packed:
            self.app.push_screen(Viewer(self.job.packed))

    def action_back(self) -> None:
        self.dismiss()

    def on_screen_suspend(self) -> None:
        self.query_one(Picture).clear()

    def on_screen_resume(self) -> None:
        if self.shown:
            self.query_one(Picture).again()


# --- the app ----------------------------------------------------------------------------------------------------------

class App(textual_app.App[None]):
    TITLE = "suppressor-sim"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding("ctrl+q", "quit", "Quit", show=False, priority=True), Binding("home", "home", "Home", show=False), Binding("question_mark", "help", "Help")]
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (110, "-wide")]
    VERTICAL_BREAKPOINTS = [(0, "-low"), (30, "-tall")]
    CSS = CSS + """
    #about, #stage, #figures { height: auto; }
    Going #progress { height: auto; margin: 0 1; }
    Going ProgressBar, Going ProgressBar Bar { width: 1fr; }
    Going.-tall #figures, Going.-tall ProgressBar { margin: 1 0 0 0; }
    Going #both { height: 1fr; margin: 0 1; }
    Going #live { width: 3fr; padding: 0; }
    Going #log { width: 2fr; height: 1fr; margin: 0; }
    Going #under { height: 4; padding: 0 1; background: $paper; }
    """

    def __init__(self, path: Path | None = None, found: terminal.Terminal | None = None) -> None:
        super().__init__()
        self.register_theme(THEME)
        self.theme = THEME.name
        self.path, self.terminal = path, found or terminal.Terminal()
        self.job: jobs.Job | None = None
        self.worker: threading.Thread | None = None
        # A build or a sign-in that was started from here.
        self.setting_up: Task | None = None
        self.signed: bool | None = None
        self.lacks: dict[str, list[hardware.Missing]] = {}
        self.found: list = []
        # Runs on Modal that are followed here, by the can's name.
        self.clouds: dict[str, cloud_jobs.CloudJob] = {}
        self.watch = cloud_jobs.Watch()
        # The backend the user picked, over the one suggested.
        self.chosen: str | None = None

    def get_css_variables(self) -> dict[str, str]:
        return super().get_css_variables() | looks.VARIABLES

    def go(self) -> int:
        """Run until the user leaves. No solver outlives this, however it ends."""
        before = {}

        def leave(*_) -> None:
            self._end()
            # Not a main loop any more when the window is gone, so the next one ends it at once.
            self.exit()

        for name in ("SIGTERM", "SIGHUP"):
            if hasattr(signal, name):
                before[name] = signal.signal(getattr(signal, name), leave)
        try:
            self.run()
        finally:
            self._end()
            if self.worker:
                self.worker.join(20)
            for name, handler in before.items():
                signal.signal(getattr(signal, name), handler)
        if self.job and self.job.now.stage == "stopped":
            print(f"{self.job.folder.name}: {self.job.now.message}. Go on with it: uv run ssim tui")
        for job in self._on_modal():
            print(f"{job.name} goes on at Modal and costs money until it ends. Follow, stop or download it: uv run ssim tui")
        return self.return_code or 0

    def _end(self) -> None:
        for stop in (self.setting_up.stop if self.setting_up else None, self.job.stop if self.job else None, self.watch.stop, *(job.stop for job in self.clouds.values())):
            if stop:
                stop()

    def on_unmount(self) -> None:
        # After the last drawing, and before the terminal gets its old screen back.
        if self._driver and (gone := terminal.cleared(self.terminal.kind)):
            self._driver.write(gone)

    def on_mount(self) -> None:
        self.push_screen(Home())
        if self.path:
            self.push_screen(Viewer(self.path))

    # --- hardware ---

    def look(self) -> list:
        """Each backend with its device, if it is here, and its build. Takes a moment, so it is for a thread."""
        found = []
        for backend in hardware.BACKENDS:
            device = backend.detect()
            found.append((backend, device, *(hardware.state(backend, device) if device else ("absent", backend.absent))))
        self.lacks = {backend.id: backend.missing() for backend, device, state, _ in found if device and state != "ready"}
        self.found = found
        return found

    @property
    def building(self) -> bool:
        return bool(self.setting_up and not self.setting_up.over and self.setting_up.place != "modal")

    @property
    def backend(self) -> hardware.Backend | None:
        here = [b for b, device, _, _ in self.found if device]
        return next((b for b in here if b.id == self.chosen), here[0] if here else None)

    @property
    def ready(self) -> hardware.Backend | None:
        return next((b for b, _, state, _ in self.found if b is self.backend and state == "ready"), None)

    # --- runs ---

    def can_start(self, needs_solver: bool = True) -> bool:
        why = None
        if self.job and not self.job.over:
            why = f"{self.job.folder.name} is still going. Only one run at a time"
        elif self.building:
            why = "The solver is being built"
        elif other := jobs.busy_run():
            why = f"{other} is running in another window. Only one run at a time"
        elif needs_solver and not self.ready:
            why = "Nothing here is ready to run it. Press c on the home screen"
        if why:
            self.notify(why, severity="warning")
        return why is None

    def begin(self, job: jobs.Job) -> None:
        self.job = job
        self.worker = threading.Thread(target=job.run, name="run", daemon=True)
        self.worker.start()
        self.show_job()

    def show_job(self) -> None:
        self.push_screen(Going(self.job))

    def show_compute(self, place: str | None = None) -> None:
        self.push_screen(ComputeDialog(place))

    def follow(self, name: str) -> None:
        """Show a run on Modal, and go on following it in the background. Starts nothing there."""
        job = self.clouds.get(name)
        if job is None or job.over:
            job = self.clouds[name] = cloud_jobs.CloudJob(name, self.watch)
            threading.Thread(target=job.run, name=f"modal {name}", daemon=True).start()
        self.push_screen(CloudGoing(job))

    def _on_modal(self) -> list[cloud_jobs.CloudJob]:
        return [job for job in self.clouds.values() if cloud_jobs.still_going(job)]

    @work(exclusive=True, group="resume")
    async def resume_cloud(self, name: str) -> None:
        """Go on with what hasn't finished on Modal, after a yes to what it can cost"""
        runs, hours = cloud_jobs.unfinished(name), cloud_jobs.GUIDE_HOURS
        if not runs:
            self.notify(f"{name} has nothing to go on with on Modal", severity="warning")
            return
        most = sum(cloud_jobs.most_usd(run["gpu"].lower(), [hours]) for run in runs)
        rate = machines.rate(runs[0]["gpu"].lower())
        said = (f"Go on with {' and '.join(run['name'] for run in runs)} on Modal? This costs real money, paid by your Modal account: ~${rate:.2f} an hour{' for each' if len(runs) > 1 else ''}, "
                f"and at most ${most:.2f} with a limit of {hours:g} hours.\n\nIt goes on from its last checkpoint, or starts over without one.")
        if not await self.push_screen_wait(Ask(said, "Go on and pay", "Not now", "Go on, on Modal")):
            return
        try:
            cloud_jobs.launch(cloud_jobs.again(name, hours))
        except (ValueError, OSError) as error:
            self.notify(str(error), severity="error")
            return
        if isinstance(self.screen, CloudGoing):
            self.pop_screen()
        self.follow(name)

    def loss(self) -> str:
        """What stopping now costs"""
        now = self.job.now
        if now.stage not in ("can", "bare"):
            return "This step starts over next time."
        saved = now.checkpoint_s()
        if saved is None:
            return "It has no checkpoint yet, so it would start over."
        return f"It can go on later from its last checkpoint, {clock(saved)} ago."

    def tell(self, call, *args) -> None:
        """Call something on the screen from a thread, unless the app is closing"""
        with contextlib.suppress(Exception):
            self.call_from_thread(call, *args)

    def action_help(self) -> None:
        self.push_screen(Help(keys_of(self.screen)))

    def next_pictures(self) -> None:
        kinds = terminal.KINDS
        kind = kinds[(kinds.index(self.terminal.kind) + 1) % len(kinds)]
        self.terminal = replace(self.terminal, kind=kind)
        self.notify(f"Drawing with {terminal.NAMES[kind]}", timeout=2)

    def action_visit(self, url: str) -> None:
        if url.startswith("https://"):
            self.open_url(url)

    def close_viewer(self) -> None:
        self.pop_screen()

    @on(Button.Pressed, "#home")
    @work(exclusive=True, group="home")
    async def action_home(self) -> None:
        if isinstance(self.screen, ModalScreen):
            return
        for screen in reversed(self.screen_stack):
            if (ask := getattr(screen, "leaving", lambda: None)()) and not await self.push_screen_wait(Ask(*ask)):
                return
        while not isinstance(self.screen, Home):
            self.pop_screen()

    @work
    async def action_quit(self) -> None:
        if isinstance(self.screen, Ask):
            return
        elsewhere = "".join(f"\n\n{job.name} goes on at Modal, and costs money until it ends." for job in self._on_modal())
        if self.job and not self.job.over:
            if not await self.push_screen_wait(Ask(f"A run is going. Quitting stops it. {self.loss()}{elsewhere}", "Stop it and quit", "Keep running", "Quit")):
                return
        elif self.building and not await self.push_screen_wait(Ask("The solver is being built. Quitting stops that.", "Stop it and quit", "Keep building", "Quit")):
            return
        elif away := self._on_modal():
            most = sum(p.get("max_usd", 0) for job in away for p in job.parts() if p["status"] == "running")
            said = (f"{' and '.join(job.name for job in away)} will go on at Modal after you quit, and costs money until it ends{f', at most ${most:.2f}' if most else ''}.\n\n"
                    "Open this again to follow, stop or download it. Do look in again: Modal bills for a machine that fails to start until somebody stops it.")
            if not await self.push_screen_wait(Ask(said, "Quit, let it go on", "Stay", "Quit")):
                return
        self._end()
        self.exit()
