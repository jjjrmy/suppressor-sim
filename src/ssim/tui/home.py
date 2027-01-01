"""The home screen: what to do, the runs, and where they run."""

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Static

from ssim import SOLVER_VERSION, __version__
from ssim.tui import cloud_jobs, jobs
from ssim.tui.compute import STATES, Compute
from ssim.tui.frame import CAN, Can, Logo, Stripe, brand, clock, day, graph, titled
from ssim.tui.looks import BAD, DIM, GOOD, WAIT, WARM, css
from ssim.tui.view import Viewer
from ssim.tui.wizard import OpenFile, Wizard

TAGLINE, VERSIONS = "Gas flow through a suppressor, in 3D", f"TUI {__version__}  ·  Solver {SOLVER_VERSION}"
CHOICES = (("n", "New run", "new"), ("o", "Open results", "file"), ("?", "Help", "help"), ("q", "Quit", "quit"))


class Choice(Static, can_focus=True):
    """A line of the menu"""

    BINDINGS = [Binding("enter", "choose", "Choose", show=False), Binding("down,right", "app.focus_next", show=False), Binding("up,left", "app.focus_previous", show=False)]

    def __init__(self, key: str, name: str, action: str) -> None:
        super().__init__(Content.assemble((f"{key}  ", "bold"), (name, "bold")), id=f"do-{action}", classes="choice")
        self.key, self.said, self.does = key, name, action

    def _paint(self) -> None:
        self.update(Content.assemble((f"{self.key}  ", "bold" if self.has_focus else f"bold {css(WARM)}"), (self.said, "bold")))

    def on_mount(self) -> None:
        self._paint()

    def watch_has_focus(self, has_focus: bool) -> None:
        super().watch_has_focus(has_focus)
        self._paint()

    async def on_click(self) -> None:
        await self.action_choose()

    async def action_choose(self) -> None:
        await self.screen.run_action(self.does)


class Sponsors(Static):
    def on_click(self) -> None:
        self.app.action_help()


class Runs(DataTable):
    """Up from its first line goes to the menu."""

    BINDINGS = [Binding("enter", "select_cursor", "Open", key_display="enter")]

    def action_cursor_up(self) -> None:
        if self.cursor_row > 0:
            super().action_cursor_up()
        elif self.screen.query_one("#menu").display:
            self.screen.focus_previous()


class Home(Screen):
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (96, "-wide"), (124, "-wider")]
    VERTICAL_BREAKPOINTS = [(0, "-low"), (28, "-tall"), (38, "-high")]
    BINDINGS = [
        Binding("enter", "open", "Open", priority=False),
        Binding("n", "new", "New run"),
        Binding("r", "resume", "Go on"),
        Binding("p", "pack", "Pack"),
        Binding("c", "compute", "Compute"),
        Binding("u", "update", "Refresh", show=False),
        Binding("o", "file", "Open results", show=False),
        Binding("q", "quit", "Quit"),
    ]
    AUTO_FOCUS = "#runs"
    CSS = """
    Home #small { height: 1; padding: 0 2; display: none; text-wrap: nowrap; }
    Home Logo { width: 1fr; margin: 1 0 0 0; padding: 0 3; }
    Home { layers: default above; }
    Home Can { display: none; position: absolute; layer: above; }
    Home #tagline { margin: 1 0 0 0; padding: 0 3; height: 1; color: $dim; }
    Home #front { height: 1; margin: 1 2 0 2; }
    Home #menu { width: 1fr; height: 1; layout: horizontal; }
    Home .choice { width: auto; height: 1; padding: 0 2; margin-right: 1; }
    Home .choice:hover { background: $panel; }
    Home #do-new { background: $tint; }
    Home .choice:focus, Home #do-new:focus { background: $primary; color: $on-hot; }
    Home #runs > .datatable--cursor { background: $panel; color: $foreground; }
    Home #runs:focus > .datatable--cursor { background: $tint; color: $accent; text-style: bold; }
    Home #below { height: 1fr; margin: 1 2 0 2; }
    Home #panel { width: 1fr; height: 1fr; }
    Home #runs { height: 1fr; overflow-x: hidden; }
    Home #none { height: 1fr; content-align: center middle; text-align: center; color: $dim; }
    Home #where { width: 44; height: 1fr; margin-left: 2; padding: 0 2; }
    Home #here { height: 1; text-wrap: nowrap; padding: 0 3; color: $dim; display: none; }
    Home #sponsors { height: 1; padding: 0 3; color: $dim; text-align: center; }
    Home #sponsors:hover { color: $accent; }

    Home.-high #front { margin: 2 2 0 2; }
    Home.-high #panel, Home.-high #where { padding: 1 2; }
    Home.-high #sponsors { margin: 1 0 0 0; }

    Home.-narrow #where, Home.-wide #where, Home.-low #where { display: none; }
    Home.-narrow #here, Home.-wide #here, Home.-low #here { display: block; }
    Home.-wider #where { display: block; }
    Home.-wider #here { display: none; }

    Home.-low Logo, Home.-narrow Logo, Home.-low #tagline, Home.-narrow #tagline, Home.-low #sponsors, Home.-narrow #sponsors { display: none; }
    Home.-low #small, Home.-narrow #small { display: block; }
    Home.-low #front, Home.-narrow #front { margin: 1 1 0 1; }
    Home.-low .choice, Home.-narrow .choice { padding: 0 1; margin: 0; }
    Home.-low #below, Home.-narrow #below { height: 1fr; margin: 1 1 0 1; }
    Home.-low #here, Home.-narrow #here { padding: 0 2; }
    """

    def compose(self) -> ComposeResult:
        yield Stripe()
        yield Static(brand().append(f"   {VERSIONS}", css(DIM)), id="small")
        yield Can()
        yield Logo()
        yield Static(f"{TAGLINE}  ·  {VERSIONS}", id="tagline")
        with Horizontal(id="front"):
            with Vertical(id="menu"):
                for one in CHOICES:
                    yield Choice(*one)
        with Horizontal(id="below"):
            with titled(Vertical(id="panel"), "Runs"):
                yield Runs(id="runs", cursor_type="row", cursor_foreground_priority="renderable")
                yield Static("No runs yet\n\nPress n to start one, or o to open a results file", id="none")
            yield titled(Compute(id="where"), "Compute")
        yield Static("Looking at this computer…", id="here")
        yield Sponsors("Sponsored by GunCAD Bench with INFLK · Compute by Rend", id="sponsors")
        yield Footer()

    def on_mount(self) -> None:
        self.rows: list[jobs.Listed] = []
        # By the file it was read from, so nothing is read twice.
        self.seen: dict[tuple, jobs.Glance] = {}
        self.keys: dict[str, tuple] = {}
        self.roomy: bool | None = None
        self.query_one("#none").display = False
        self.set_interval(1.0, self._going)

    def on_screen_resume(self) -> None:
        self.action_update()

    def action_update(self) -> None:
        self.load()
        self.query_one(Compute).look()

    @on(Compute.Looked)
    def _here(self) -> None:
        """What is ready, in one line for a small window"""
        places = [(device.name if device and backend.id != "cpu" else backend.label.split(",")[0], state) for backend, device, state, _ in self.app.found if device]
        line = Text()
        for name, state in [*places, *([("Modal", "ready")] if self.app.signed else [])]:
            said, colour = STATES[state]
            line.append("   " if line else "").append("● ", css(colour)).append(name, "bold").append(f" {said.lower()}", css(colour))
        self.query_one("#here", Static).update(line)

    # --- runs ---

    @work(thread=True, exclusive=True, group="load")
    def load(self) -> None:
        rows = jobs.listed()
        names = {row.name for row in rows}
        rows = [row for row in cloud_jobs.being_sent() if row.name not in names] + rows
        self.app.tell(self._loaded, rows)
        for row in rows:
            try:
                key = jobs.glance_key(row)
            except OSError:
                continue
            if key not in self.seen:
                self.seen[key] = jobs.glance(row)
            if self.keys.get(row.name) != key:
                self.keys[row.name] = key
                self.app.tell(self._glanced, row.name)

    def _loaded(self, rows: list[jobs.Listed]) -> None:
        self.rows = rows
        self._fill()
        table = self.query_one(Runs)
        table.display, self.query_one("#none").display = bool(rows), not rows
        if not rows and self.focused in (None, table):
            self.query_one("#do-new").focus()

    def _fill(self) -> None:
        """The table, with the columns there is room for"""
        table, kept = self.query_one(Runs), self._picked()
        self.roomy, longest = self._roomy(), 26 if self.query_one("#panel").size.width >= 78 else 18
        table.clear(columns=True)
        for name in ("Name", "Status", "Result", "1 m dBA", *(("Ear dBA",) if self.roomy else ()), "Pressure", *(("Ran on", "Started") if self.roomy else ())):
            table.add_column(Text(name), width=jobs.GLANCE if name == "Pressure" else None, key=name)
        for row in self.rows:
            run, seen = row.run, self._seen(row)
            ear = (self._level(seen.at_ear),) if self.roomy else ()
            more = (Text(str(run.get("gpu", "")), css(DIM)), Text(day(run.get("started")), css(DIM))) if self.roomy else ()
            table.add_row(Text(row.name if len(row.name) <= longest else f"{row.name[:longest - 1]}…", "bold"), *self._told(row), self._level(seen.at_1m), *ear, self._graph(row), *more)
        if kept and (at := next((i for i, r in enumerate(self.rows) if r.name == kept.name), None)) is not None:
            table.move_cursor(row=at)

    def _roomy(self) -> bool:
        return self.query_one("#panel").size.width >= 113

    def _seen(self, row: jobs.Listed) -> jobs.Glance:
        return self.seen.get(self.keys.get(row.name)) or jobs.Glance()

    def _level(self, level: float | None) -> Text:
        return Text(f"{level:.1f}" if level is not None else "", justify="right")

    def _graph(self, row: jobs.Listed) -> Text:
        return graph(self._seen(row).pressure)

    def _told(self, row: jobs.Listed) -> tuple[Text, Text]:
        """A run's status and what came of it"""
        status, _, more = row.status.partition(", ")
        job, colour = self.app.job, {"running": WAIT, "on Modal": WAIT, "being started on Modal": WAIT, "done on Modal": WAIT, "failed": BAD, "didn't start on Modal": BAD}.get(status, DIM)
        if status in ("done", "results file"):
            status, colour = "finished", GOOD
            more = self._seen(row).quieter or ("results file" if row.packed else "not packed yet" if row.can else "bare muzzle")
        elif row.modal and row.run.get("status") == "running":
            told = self.app.watch.of(row.run)
            if told.get("ended"):
                status, more = "ended on Modal", "Enter downloads it"
            elif told.get("t_ms") is not None and told.get("end_ms"):
                status, more = f"on Modal, {100 * told['t_ms'] / told['end_ms']:.0f}%", f"~${cloud_jobs.spent_usd(row.run, told):.2f} so far"
            elif told.get("state") == "queued":
                more = "waiting for a GPU"
        elif status == "running" and job and not job.over and job.now.folder == row.folder and job.now.t_ms is not None and job.now.end_ms:
            left = jobs.left_s(list(job.now.samples), job.now.end_ms)
            status, more = f"running {100 * job.now.t_ms / job.now.end_ms:.0f}%", f"~{clock(left)} left" if left is not None else ""
        return Text.assemble(("● ", css(colour)), (status, css(colour))), Text(more)

    def _glanced(self, name: str) -> None:
        for at, row in enumerate(self.rows):
            if row.name == name:
                self._say(at, row)
                for column, text in {"1 m dBA": self._level(self._seen(row).at_1m), "Ear dBA": self._level(self._seen(row).at_ear), "Pressure": self._graph(row)}.items():
                    if column != "Ear dBA" or self.roomy:
                        self.query_one(Runs).update_cell(self._key(at), column, text)

    def _key(self, at: int):
        return self.query_one(Runs).ordered_rows[at].key

    def _say(self, at: int, row: jobs.Listed) -> None:
        table = self.query_one(Runs)
        for column, text in zip(("Status", "Result"), self._told(row)):
            if table.get_cell(self._key(at), column) != text:
                table.update_cell(self._key(at), column, text, update_width=True)

    def _picked(self) -> jobs.Listed | None:
        at = self.query_one(Runs).cursor_row
        return self.rows[at] if 0 <= at < len(self.rows) else None

    def _going(self) -> None:
        job = self.app.job
        for at, row in enumerate(self.rows):
            on_modal = row.modal and row.run.get("status") == "running"
            if on_modal:
                self.app.watch.need()
            if on_modal or (job and row.folder in (job.folder, job.now.folder)):
                self._say(at, row)
        going = job and not job.over and job.now.t_ms is not None
        self.query_one("#panel").border_subtitle = Content(f"{job.now.folder.name} is going, {job.now.t_ms:.2f} of {job.now.end_ms:g} ms") if going else ""

    def on_resize(self) -> None:
        self.call_after_refresh(self._fit)

    def _fit(self) -> None:
        can = self.query_one(Can)
        can.display = self.size.width >= 140 and self.size.height >= 28
        can.styles.offset = self.size.width - len(CAN[0]) - 3, 2
        if self.roomy is not None and self.roomy != self._roomy():
            self._fill()

    # --- what to do ---

    @on(DataTable.RowSelected)
    def action_open(self) -> None:
        row = self._picked()
        if not row:
            return
        job = self.app.job
        if job and not job.over and row.folder in (job.folder, job.now.folder):
            self.app.show_job()
        elif row.to_follow or (not row.run and not row.packed):
            self.app.follow(cloud_jobs.can_of(row))
        elif row.packed or any(row.folder.glob("out/slice_*.bin")):
            self.app.push_screen(Viewer(row.packed or row.folder))
        else:
            self.app.notify(f"{row.name} has nothing to show yet", severity="warning")

    def action_new(self) -> None:
        self.app.push_screen(Wizard())

    @work
    async def action_file(self) -> None:
        if path := await self.app.push_screen_wait(OpenFile()):
            self.app.push_screen(Viewer(path))

    def action_resume(self) -> None:
        row = self._picked()
        if row and row.modal and not row.to_follow and cloud_jobs.unfinished(cloud_jobs.can_of(row)):
            self.app.resume_cloud(cloud_jobs.can_of(row))
        elif row and not row.goes_on:
            self.app.notify(f"{row.name} can't go on here: {row.status}", severity="warning")
        elif row and self.app.can_start(needs_solver=False):
            self.app.begin(jobs.job_for(row))

    def action_pack(self) -> None:
        row = self._picked()
        if not row or not self.app.can_start(needs_solver=False):
            return
        if row.packs:
            self.app.begin(jobs.Job(row.folder))
        else:
            self.app.notify(f"{row.name} already has a results file" if row.packed else "Pick a can's run that is done", severity="warning")

    def action_compute(self) -> None:
        if self.query_one("#where").display and self.query_one("#where").size.height:
            self.query_one("#places").focus()
        else:
            self.app.show_compute()

    def action_help(self) -> None:
        self.app.action_help()

    def action_quit(self) -> None:
        self.app.action_quit()
