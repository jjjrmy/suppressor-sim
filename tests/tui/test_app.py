"""The screens, without a terminal, and the whole program in a made-up one."""

import asyncio
import os
import subprocess
import sys
import time
from dataclasses import replace

import pytest
from made import until
from textual.widgets import Static

from ssim.cloud import commands, local
from ssim.tui import hardware, jobs, terminal
from ssim.tui.app import App, Ask, Going, Home
from ssim.tui.help import Help
from ssim.tui.view import Viewer


def drive(app, steps, size=(130, 40)):
    async def run():
        async with app.run_test(size=size) as pilot:
            async def wait(true, seconds=30):
                end = time.monotonic() + seconds
                while not true():
                    assert time.monotonic() < end, f"it took too long on {app.screen}"
                    await pilot.pause(0.05)

            await steps(pilot, wait)

    asyncio.run(run())


def said(screen, name) -> str:
    return str(screen.query_one(name, Static).content)


def test_the_viewer_plays_turns_and_changes_fields(results):
    app = App(results)

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Viewer) and app.screen.scene and app.screen.picture._strips)
        screen = app.screen
        picture = screen.picture
        assert screen.playing and picture.field == "pressure" and screen.query_one("#hero").value.isdigit() and "Overall score" in said(screen, "#label")
        begun = screen.share
        await wait(lambda: screen.share > begun)
        await pilot.press("space")
        assert not screen.playing
        before, seen = picture.view, picture._image
        await pilot.press("left", "plus", "shift+up")
        assert picture.view.yaw == before.yaw - 6 and picture.view.zoom > 1 and picture.view.up != 0
        await wait(lambda: picture._image is not seen)
        await pilot.press("0", "f")
        assert picture.view == before and picture.field == "temperature" and "temperature" in said(screen, "#under")
        ms = picture.ms
        await pilot.press("full_stop")
        assert picture.ms > ms
        await pilot.press("g")
        assert app.terminal.kind == terminal.KINDS[(terminal.KINDS.index("blocks") + 1) % len(terminal.KINDS)]
        await pilot.resize_terminal(70, 20)
        await pilot.press("escape")
        await wait(lambda: isinstance(app.screen, Home))

    drive(app, steps)


def test_a_file_that_is_no_results_file(backend, tmp_path):
    broken = tmp_path / "broken.gcsim"
    broken.write_text("no")
    app = App(broken)

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Viewer) and "Can't open broken.gcsim" in said(app.screen, "#under"))
        await pilot.press("space", "f", "left", "escape")

    drive(app, steps)


def test_a_run_from_the_list_to_its_results(can_run):
    can_run()
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Home) and app.screen.rows)
        await pilot.press("r")
        await wait(lambda: app.job and app.job.now.stage == "done")
        assert isinstance(app.screen, Going)
        await pilot.press("v")
        await wait(lambda: isinstance(app.screen, Viewer) and "Opening" not in said(app.screen, "#under"))

    drive(app, steps)
    assert (commands.RUNS / "can.gcsim").exists()


def test_quitting_asks_and_stops_the_solver(can_run):
    folder = can_run("slow")
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Home) and app.screen.rows)
        app.begin(jobs.Job(folder))
        await wait(lambda: (folder / "out/checkpoint/header").exists() and app.screen.shown)
        await pilot.press("escape")
        await wait(lambda: isinstance(app.screen, Home))
        await pilot.press("n")
        await wait(lambda: getattr(app.screen, "busy", None) == "can")
        await pilot.press("enter")
        await wait(lambda: "still running" in said(app.screen, "#problem"))
        assert app.screen.at == 0, "only one run at a time"
        await pilot.press("escape")
        await wait(lambda: isinstance(app.screen, Home))
        await pilot.press("q")
        await wait(lambda: isinstance(app.screen, Ask))
        assert "last checkpoint" in app.screen.question
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Home))
        assert local.busy(folder)
        await pilot.press("ctrl+q")
        await wait(lambda: isinstance(app.screen, Ask))
        await pilot.press("tab", "enter")
        await wait(lambda: app.job.over)

    drive(app, steps)
    assert app.job.now.stage == "stopped" and not local.busy(folder) and local.can_go_on(folder)


def test_stop_and_go_on(can_run):
    folder = can_run("slow")
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Home) and app.screen.rows)
        await pilot.press("r")
        await wait(lambda: (folder / "out/checkpoint/header").exists())
        await pilot.press("s")
        await wait(lambda: isinstance(app.screen, Ask))
        await pilot.press("tab", "enter")
        await wait(lambda: app.job.over and isinstance(app.screen, Going))
        assert app.job.now.stage == "stopped"
        await pilot.press("r")
        await wait(lambda: app.job.now.stage == "done")

    drive(app, steps)


def test_missing_tools_and_a_build(backend, monkeypatch):
    lacks = [hardware.Missing("CMake", "brew install cmake")]
    backend.solver.unlink()
    other = replace(backend, missing=lambda: list(lacks))
    monkeypatch.setattr(hardware, "BACKENDS", (other,))
    monkeypatch.setattr(hardware, "commands", lambda *_: [[sys.executable, "-c", "import sys; print('compiling'); open(sys.argv[1], 'w')", str(backend.solver)]])
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: app.found and isinstance(app.screen, Home))
        await pilot.press("c")
        await wait(lambda: app.focused and app.focused.id == "places" and "brew install cmake" in said(app.screen, "#about"))
        await pilot.press("enter")
        assert not app.building
        lacks.clear()
        await pilot.press("enter")
        await wait(lambda: "Has to be built" in said(app.screen, "#about"))
        await pilot.press("enter")
        await wait(lambda: app.ready and not app.building)

    drive(app, steps)


def test_the_command_line_needs_no_textual():
    code = "import sys; sys.modules['textual'] = None; from ssim import cli; sys.exit(cli.main(['tui']))"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode and "uv sync" in done.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="needs a Unix terminal: Python has no pty on Windows")
def test_closing_the_window_stops_the_solver(can_run, backend):
    import pty

    folder = can_run("slow")
    code = f"""
import fcntl, termios
from pathlib import Path
from ssim.cloud import commands, local
from ssim.tui import hardware, jobs
from ssim.tui.app import App
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
commands.RUNS, local.commit = Path({str(commands.RUNS)!r}), lambda: "abc"
hardware.BACKENDS = (hardware.Backend("cpu", "Stand-in", "NONE", {backend.folder!r}, lambda: hardware.Device("Test machine"), list),)
class Ready(App):
    def on_ready(self):
        self.begin(jobs.Job(Path({str(folder)!r})))
Ready().go()
"""
    ours, theirs = pty.openpty()
    program = subprocess.Popen([sys.executable, "-c", code], stdin=theirs, stdout=theirs, stderr=theirs, start_new_session=True, env=os.environ | {"TERM": "xterm-256color"})
    os.close(theirs)
    os.set_blocking(ours, False)

    def read():
        try:
            while os.read(ours, 65536):
                pass
        except OSError:
            pass

    def so(true):
        read()
        return true()

    log = folder / "out/log.txt"
    try:
        until(lambda: so(lambda: log.exists() and "step 105" in log.read_text()))
        # The kernel tells the program, as it does when a terminal's window closes.
        os.close(ours)
        until(lambda: program.poll() is not None)
    finally:
        program.kill()
        program.wait()
    assert not local.busy(folder) and local.can_go_on(folder) and jobs.listed()[0].goes_on


def test_home_is_one_press_away(results):
    app = App(results)

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Viewer) and app.screen.scene)
        app.push_screen(Viewer(results))
        await wait(lambda: len(app.screen_stack) == 4 and app.screen.scene)
        await pilot.click("#home")
        await wait(lambda: isinstance(app.screen, Home))
        for key in ("question_mark", "n"):
            await pilot.press(key)
            await wait(lambda: not isinstance(app.screen, Home) and app.screen.query("#home"))
            await pilot.click("#home")
            await wait(lambda: isinstance(app.screen, Home))
        await pilot.press("n")
        await wait(lambda: hasattr(app.screen, "busy"))
        app.screen.show(1)
        await pilot.click("#home")
        await wait(lambda: isinstance(app.screen, Ask))
        await pilot.press("tab", "enter")
        await wait(lambda: isinstance(app.screen, Home))

    drive(app, steps)


def test_home_without_runs(backend):
    app = App()

    async def steps(pilot, wait):
        home = app.screen
        await wait(lambda: home.query_one("#none").display and home.focused and home.focused.id == "do-new")
        for size in ((170, 50), (80, 24), (30, 8), (4, 2), (130, 40)):
            await pilot.resize_terminal(*size)
            await pilot.pause()

    drive(app, steps)


def test_help_has_the_keys_and_the_credits(backend):
    app = App()

    async def steps(pilot, wait):
        await pilot.click("#do-help")
        await wait(lambda: isinstance(app.screen, Help))
        await pilot.press("escape")
        await wait(lambda: isinstance(app.screen, Home))
        await pilot.press("question_mark")
        await wait(lambda: isinstance(app.screen, Help))

    drive(app, steps)
