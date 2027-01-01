"""A new run by keyboard, and the way to GunCAD Bench."""

import shutil

import pytest
from test_app import drive, said
from textual.widgets import Button, Input

from ssim.cloud import case, commands
from ssim.geometry import plain
from ssim.tui import hardware, jobs, wizard
from ssim.tui.app import App, Going, Home
from ssim.tui.compute import BENCH, ComputeDialog
from ssim.tui.view import Viewer
from ssim.tui.wizard import Choose, Wizard

@pytest.fixture
def checked(monkeypatch):
    """Stands in for the check, and keeps what it was asked"""
    asked = []

    def check(setup, gpu, tell, stop, precision="double"):
        asked.append((setup, gpu))
        work = commands.RUNS / "geometry/tui" / setup.name
        for name in ("can", "bare"):
            (work / name).mkdir(parents=True, exist_ok=True)
        return jobs.Checked(True, work, [[0.5, 0.8], [0.2, 0.4]], ["worst case: pass, with 1.5 deg of tilt on made-up"])

    monkeypatch.setattr(jobs, "check", check)
    return asked


async def opened(app, pilot, wait) -> Wizard:
    await wait(lambda: app.ready and isinstance(app.screen, Home))
    await pilot.press("n")
    await wait(lambda: isinstance(app.screen, Wizard) and hasattr(app.screen, "busy"))
    return app.screen


def test_every_step_by_keyboard_and_a_local_start(backend, checked, monkeypatch):
    monkeypatch.setattr(jobs, "create", lambda setup, *_: commands.RUNS / setup.name)
    monkeypatch.setattr(jobs.Job, "run", lambda self: setattr(self.now, "stage", "stopped"))
    app = App()

    async def steps(pilot, wait):
        screen = await opened(app, pilot, wait)
        await pilot.press("enter")
        await wait(lambda: screen.at == 1)
        assert screen.where == "cpu"
        await pilot.press("enter")
        assert screen.at == 1 and "no such file" in said(screen, "#problem")
        # The made-up can is the first one in the list.
        await pilot.press("down", "enter")
        assert "40 mm wide" in said(screen, "#facts")
        await pilot.press("enter")
        assert screen.at == 2
        # Up from Next: the thread, the barrel, the load and the cartridge
        await pilot.press("shift+tab", "shift+tab", "shift+tab", "shift+tab", "shift+tab", "enter")
        await wait(lambda: isinstance(app.screen, Choose))
        await pilot.press(*"blackout", "enter")
        await wait(lambda: app.screen is screen)
        assert screen.query_one("#thread").value == "5/8x24" and screen.query_one("#load").value.startswith("125-super")
        screen.query_one("#load").focus()
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Choose))
        await pilot.press("down", "down", "enter")
        await wait(lambda: app.screen is screen)
        assert screen.query_one("#load").value == "208-sub-socom-max"
        await pilot.press("down", "end", "ctrl+u", *"9", "enter")
        assert screen.at == 3
        # Back through two steps and forward again
        await pilot.press("escape", "escape")
        assert screen.at == 1 and screen.made_up
        await pilot.press("enter")
        assert screen.query_one("#barrel", Input).value == "9" and screen.query_one("#load").value == "208-sub-socom-max"
        await pilot.press("enter", "enter")
        await wait(lambda: screen.at == 4 and screen.checked and app.screen.focused.id == "next")
        assert "The bullet clears the can" in said(screen, "#check") and "There is no figure for this hardware" in said(screen, "#plan")
        await pilot.press("escape", "enter")
        await wait(lambda: screen.at == 4)
        assert len(checked) == 1, "nothing changed, so it isn't checked again"
        screen.query_one("#next").focus()
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Going))

    drive(app, steps, size=(80, 24))
    assert checked == [(jobs.Setup(None, "300-blk", "208-sub-socom-max", "5/8x24", 9.0, "made-up-208"), False)]


def test_a_file_is_found_read_and_remembered(backend, tmp_path, monkeypatch):
    cans = tmp_path / "cans"
    (cans / "older").mkdir(parents=True)
    plain.write_stl(cans / "good.stl")
    (cans / "bad.stl").write_text("junk")
    (cans / "notes.txt").write_text("no")
    monkeypatch.chdir(cans)
    wizard.remember(cans / "good.stl")
    app = App()

    async def steps(pilot, wait):
        screen = await opened(app, pilot, wait)
        await pilot.press("enter")
        await wait(lambda: screen.at == 1)
        assert screen.cans[0] is None and screen.cans[1:] == [cans / "good.stl", cans / "bad.stl", cans / "older"]
        box = screen.query_one("#path", Input)
        box.value = f"{cans}/ba"
        await pilot.press("end")
        await wait(lambda: box._suggestion)
        await pilot.press("tab")
        assert box.value == f"{cans}/bad.stl"
        await pilot.press("enter")
        await wait(lambda: "no triangles" in said(screen, "#facts"))
        await pilot.press("ctrl+n")
        assert screen.at == 1 and "can't be used" in said(screen, "#problem")
        box.value = "good.stl"
        await pilot.press("enter")
        await wait(lambda: "40 mm wide and 160 mm long, screws straight" in said(screen, "#facts"))
        await pilot.press("enter")
        assert screen.at == 2 and screen.setup().name == "good-147"

    drive(app, steps)
    assert wizard.entries(f"{cans}/") == [cans / "bad.stl", cans / "good.stl", cans / "older"] and wizard.entries("/nowhere/x") == []


def test_paths_with_the_slashes_of_windows(monkeypatch):
    monkeypatch.setattr(wizard.os, "sep", "\\")
    assert [wizard.parts(typed) for typed in (r"C:\cans\go", r"~/cans\x/go", "go")] == [("C:\\cans\\", "go"), ("~/cans\\x/", "go"), ("", "go")]


def test_a_can_the_bullet_hits(backend):
    """With the real check"""
    app = App()

    async def steps(pilot, wait):
        screen = await opened(app, pilot, wait)
        await pilot.press("enter")
        await wait(lambda: screen.at == 1)
        await pilot.press("down", "enter", "enter")
        await wait(lambda: screen.at == 2)
        screen.query_one("#cartridge").focus()
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Choose))
        await pilot.press(*".45", "enter")
        await wait(lambda: app.screen is screen)
        await pilot.press("ctrl+n", "ctrl+n")
        await wait(lambda: screen.at == 4 and "can't run as it is" in said(screen, "#check"), 60)
        assert "hole is 11.6 mm wide" in said(screen, "#check")
        screen.query_one("#next").focus()
        await pilot.press("enter")
        assert app.screen is screen and not app.job

    drive(app, steps)


def test_a_solver_that_is_not_ready(backend, monkeypatch):
    backend.solver.unlink()
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: app.found and isinstance(app.screen, Home))
        await pilot.press("n")
        await wait(lambda: isinstance(app.screen, Wizard) and hasattr(app.screen, "busy"))
        screen = app.screen
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, ComputeDialog))
        backend.solver.write_text("")
        await pilot.press("escape")
        await wait(lambda: app.screen is screen and app.ready)
        await pilot.press("enter")
        await wait(lambda: screen.at == 1)

    drive(app, steps)


def test_nothing_here_leaves_guncad_bench(backend, monkeypatch, visited):
    gone = hardware.Backend("cpu", "Stand-in", "NONE", backend.folder, lambda: None, list, "Not here")
    monkeypatch.setattr(hardware, "BACKENDS", (gone,))
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: app.found and isinstance(app.screen, Home))
        await pilot.press("n")
        await wait(lambda: hasattr(app.screen, "busy"))
        screen = app.screen
        assert screen._place() == "bench" and "cloud GPU" in said(screen, "#about-where") and str(screen.query_one("#next", Button).label) == "Open GunCAD Bench"
        await pilot.press("enter", "ctrl+n")
        await pilot.click("#next")
        assert app.screen is screen and screen.at == 0 and screen.where is None and visited == [BENCH] * 3

    drive(app, steps)


def test_guncad_bench_opens_from_the_compute_panel(backend, visited):
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: app.ready and isinstance(app.screen, Home))
        await pilot.press("c", "down")
        await wait(lambda: "cloud GPU" in said(app.screen, "#about"))
        await pilot.press("enter")
        await pilot.click("#do")
        assert visited == [BENCH] * 2 and app.setting_up is None

    drive(app, steps)


def test_runs_that_were_started_on_modal(can_run, tmp_path):
    """With `ssim run --modal`. One is going, one isn't all here, one was stopped and one is done."""
    shutil.rmtree(can_run())
    for name, status, keep in (("going", "running", ()), ("half", "done", ()), ("halted", "stopped", ()), ("whole", "done", ("out",))):
        folder = commands.RUNS / name
        shutil.copytree(tmp_path / "made/can", folder, ignore=shutil.ignore_patterns("run.json", *({"out"} - set(keep))))
        run = case.load(tmp_path / "made/can") | {"name": name, "run_id": name, "call_id": "call", "gpu": "H100", "started": "2026-12-01T10:00:00+00:00", "status": status}
        run.pop("local", None)
        case.save(folder, run)
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Home) and len(app.screen.rows) == 4)
        home = app.screen
        assert {r.name: r.status for r in home.rows} == {"going": "on Modal", "half": "done on Modal, not all here yet", "halted": "stopped", "whole": "done"}
        table = home.query_one("#runs")
        for name, words in (("going", ("ssim fetch going", "ssim stop going")), ("half", ("ssim fetch half",)), ("halted", ("can't go on here",))):
            table.move_cursor(row=next(i for i, r in enumerate(home.rows) if r.name == name))
            for key in ("r",) if name == "halted" else ("enter", "r", "p"):
                app.clear_notifications()
                await pilot.press(key)
                await wait(lambda: app._notifications)
                told = [one.message for one in app._notifications]
                assert len(told) == 1 and all(word in told[0] for word in words) and ("ssim stop" in told[0]) == (name == "going")
        assert app.screen is home and app.job is None
        table.move_cursor(row=next(i for i, r in enumerate(home.rows) if r.name == "whole"))
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Viewer))

    drive(app, steps)
    assert case.load(commands.RUNS / "going")["status"] == "running"
    job = jobs.Job(commands.RUNS / "halted")
    job.run()
    assert job.now.stage == "failed" and "ran on Modal" in job.now.message


def test_the_bare_run_that_is_used_again(can_run):
    folder = can_run()
    assert jobs.Job(folder).run() is None
    pair = case.load(folder)["pair"]
    assert jobs.finished_bare(pair, "single") == "can-bare" and jobs.finished_bare(pair, "double") is None and jobs.finished_bare("other", "single") is None
