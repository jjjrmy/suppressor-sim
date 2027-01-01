"""The screen of a run on Modal: the can and the bare muzzle side by side, and what it has cost so far"""

import threading
import time

from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import Screen
from textual.widgets import Footer, ProgressBar, RichLog, Static

from ssim.cloud import commands
from ssim.tui import cloud_jobs, jobs
from ssim.tui.frame import Heading, Stripe, clock, progress, titled
from ssim.tui.wizard import BAD, DIM, GOOD, WARN

STAGES = {"start": "Starting it on Modal", "modal": "On Modal", "can": "Working out sound and heat", "bare": "Working out sound and heat", "figures": "Working out sound and heat",
          "pack": "Writing the results file", "done": "Done", "stopped": "Stopped", "failed": "It didn't finish"}
STATES = {"queued": "waiting for a GPU", "running": "running", "packing": "done, being packed", "waiting": "done", "ready": "done", "unpacked": "done", "stopped": "stopped at its time limit", "failed": "failed", "cancelled": "stopped", "done": "done"}


class Part(Vertical):
    """One of the two runs"""

    DEFAULT_CSS = """
    Part { height: auto; }
    Part ProgressBar { width: 1fr; }
    Part Bar { width: 1fr; }
    Part Static { height: auto; }
    """

    def __init__(self, title: str, id: str) -> None:
        super().__init__(id=id)
        titled(self, title)

    def compose(self) -> ComposeResult:
        yield Static("", classes="state")
        yield progress()
        yield Static("", classes="figures")

    def tell(self, run: dict | None, job: cloud_jobs.CloudJob, instead: str) -> None:
        state, bar, figures = self.query_one(".state", Static), self.query_one(ProgressBar), self.query_one(".figures", Static)
        bar.display = run is not None
        if run is None:
            state.update(Content(instead).stylize(DIM))
            figures.update("")
            return
        told, going = job.watch.of(run), run["status"] == "running"
        name = told.get("state") if going else run["status"]
        text = "being downloaded" if job.fetching == run["name"] else "asking Modal…" if name is None else STATES.get(name, name)
        state.update(Content.assemble(run["name"], ": ", (text, {"done": GOOD, "failed": BAD, "stopped": WARN, "cancelled": WARN}.get(run["status"], "bold"))))
        t, end = told.get("t_ms"), told.get("end_ms")
        bar.update(progress=100 if run["status"] == "done" else 100 * t / end if t is not None and end else 0)
        rows = [("Simulated", f"{t:.2f} of {end:g} ms" if t is not None and end else "nothing yet")] if going else []
        if going and told.get("speed"):
            rows.append(("Cell-steps/s", f"{told['speed']:.2g}"))
        if going and name == "running":
            left = jobs.left_s(list(job.paces.get(run["name"], ())), end) if end else None
            rows.append(("Time left", f"~{clock(left)}" if left is not None else "not known yet"))
        rows += [("Since start" if going else "Time", clock(cloud_jobs.elapsed_s(run) if going else run.get("wall_s", 0))), ("Cost so far" if going else "Cost", f"~${cloud_jobs.spent_usd(run, told):.2f}")]
        say = lambda some: Content("   ").join([Content.assemble((f"{k} ", DIM), v) for k, v in some])  # noqa: E731
        figures.update(Content("\n").join([say(some) for some in (rows[:-2], rows[-2:]) if some]))


class CloudGoing(Screen):
    BINDINGS = [Binding("s", "stop", "Stop"), Binding("r", "resume", "Go on"), Binding("v", "view", "Open results"), Binding("escape", "back", "Runs")]
    CSS = """
    CloudGoing #stage { height: auto; padding: 0 2; }
    CloudGoing #trouble { height: auto; padding: 0 2; color: $text-warning; }
    CloudGoing #parts { height: auto; margin: 0 1; layout: vertical; }
    CloudGoing.-wide #parts { layout: horizontal; }
    CloudGoing.-wide Part { width: 1fr; height: 7; }
    CloudGoing.-wide.-tall Part { height: 9; padding: 1 2; }
    CloudGoing.-tall #parts, CloudGoing.-tall #log { margin: 1 1 0 1; }
    CloudGoing #total { height: auto; padding: 0 2; }
    CloudGoing #log { height: 1fr; min-height: 3; margin: 0 1; }
    CloudGoing.-low #log { border: none; min-height: 1; }
    """

    def __init__(self, job: cloud_jobs.CloudJob) -> None:
        super().__init__()
        self.job, self.lines = job, 0

    def compose(self) -> ComposeResult:
        yield Stripe()
        yield Heading(f"{self.job.name}, on Modal")
        yield Static("", id="stage")
        yield Static("", id="trouble")
        with Horizontal(id="parts"):
            yield Part("The can", "part-can")
            yield Part("The bare muzzle", "part-bare")
        yield Static("", id="total")
        yield titled(RichLog(id="log", wrap=False, max_lines=1000), "What happened")
        yield Footer()

    def on_mount(self) -> None:
        self.set_interval(0.5, self._tick)
        self._tick()

    def _tick(self) -> None:
        job, now, parts = self.job, self.job.now, self.job.parts()
        stage = "Stopping it on Modal" if job.cancelling else STAGES[now.stage]
        said = now.message if now.stage == "stopped" else f"{stage}. {now.message}" if now.message else stage
        self.query_one("#stage", Static).update(Content(said).stylize({"failed": BAD, "stopped": WARN, "done": GOOD}.get(now.stage, "bold")))
        trouble = job.trouble if not job.over else ""
        if not trouble and now.stage == "modal" and job.watch.problem:
            trouble = f"Modal can't be reached now. The run goes on there, and this keeps asking. {job.watch.problem}"
        self.query_one("#trouble", Static).update(Content(trouble))
        by = {("bare" if p["name"] != job.name or not (commands.RUNS / p["name"] / "geometry/can.stl").exists() else "can"): p for p in parts}
        self.query_one("#part-can", Part).tell(by.get("can"), job, "waiting to be started" if now.stage == "start" else "not part of this run")
        self.query_one("#part-bare", Part).tell(by.get("bare"), job, "waiting to be started" if now.stage == "start" else "a finished bare run is used for the comparison" if "can" in by and not job.missing else "none was started")
        self.query_one("#total", Static).update(self._total(parts))
        log = self.query_one(RichLog)
        if new := now.lines - self.lines:
            for line in list(now.log)[-new:]:
                log.write(Content(line))
            self.lines = now.lines

    def _total(self, parts: list[dict]) -> Content:
        if not parts:
            return Content("")
        going = [p for p in parts if p["status"] == "running"]
        spent = sum(cloud_jobs.spent_usd(p, self.job.watch.of(p)) for p in parts)
        text = [("In all ", DIM), f"~${spent:.2f}{' so far' if going else ''}"]
        if going:
            most = sum(p.get("cost_usd", 0) + (p.get("max_usd", 0) if p in going else 0) for p in parts)
            at = self.job.watch.at
            text += [f", at most ${most:.2f}", (f". Modal was asked {clock(time.time() - at)} ago" if at else "", DIM),
                     ("\nClosing this doesn't stop it: it goes on at Modal and costs money until it ends", DIM)]
        return Content.assemble(*text)

    @work
    async def action_stop(self) -> None:
        from ssim.tui.app import Ask

        if self.job.cancelling or not cloud_jobs.still_going(self.job):
            self.app.notify("Nothing of it is going on Modal now", severity="warning")
            return
        said = "Stop it on Modal? It then costs nothing more.\n\nWhat it has saved stays there, so it can go on later from its last checkpoint, one every 10 min. Listing it with `ssim runs` deletes that."
        if await self.app.push_screen_wait(Ask(said, "Stop it", "Keep running", "Stop on Modal")):
            threading.Thread(target=self.job.cancel, name="cancel", daemon=True).start()

    def action_resume(self) -> None:
        if self.job.over and self.job.now.stage != "done":
            self.app.resume_cloud(self.job.name)

    def action_view(self) -> None:
        from ssim.tui.view import Viewer

        if self.job.packed:
            self.app.push_screen(Viewer(self.job.packed))

    def action_back(self) -> None:
        self.dismiss()
