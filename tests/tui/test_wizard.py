"""A new run by keyboard, here and on a made-up Modal, and following one there."""

import sys
import time

import pytest
from made import until
from test_app import drive, said
from textual.widgets import Button, Input

from ssim import cli
from ssim.cloud import case, commands, local, machines
from ssim.geometry import plain
from ssim.tui import cloud_jobs, hardware, jobs, wizard
from ssim.tui.app import App, Ask, Going, Home
from ssim.tui.cloud_view import CloudGoing
from ssim.tui.compute import ComputeDialog
from ssim.tui.wizard import Choose, Wizard

ROWS = [{"port_mm": 1, "hours": 0.6, "hours_range": [0.5, 0.8], "usd": 2.8, "usd_range": [2.1, 3.7], "gpu_memory_gb": 9, "fits_gpu": True, "fits_time": True},
        {"port_mm": 1, "hours": 0.3, "hours_range": [0.2, 0.4], "usd": 1.4, "usd_range": [1.0, 1.9], "gpu_memory_gb": 9, "fits_gpu": True, "fits_time": True}]


@pytest.fixture
def checked(monkeypatch):
    """Stands in for the check, and keeps what it was asked"""
    asked = []

    def check(setup, gpu, tell, stop, machine="h100", precision="double"):
        asked.append((setup, gpu, machine))
        work = cloud_jobs.work_of(setup.name)
        for name in ("can", "bare"):
            (work / name).mkdir(parents=True, exist_ok=True)
        return jobs.Checked(True, work, [r["hours_range"] for r in ROWS], ROWS, ["worst case: pass, with 1.5 deg of tilt on made-up"])

    monkeypatch.setattr(jobs, "check", check)
    return asked


async def opened(app, pilot, wait) -> Wizard:
    await wait(lambda: app.ready and isinstance(app.screen, Home))
    await pilot.press("n")
    await wait(lambda: isinstance(app.screen, Wizard) and app.screen.signed is not None)
    return app.screen


async def to_modal_review(app, pilot, wait) -> Wizard:
    screen = await opened(app, pilot, wait)
    await pilot.press("down", "c")
    # Looking again leaves the cursor where it is.
    await pilot.pause(0.5)
    assert screen._place() == "modal"
    await pilot.press("enter")
    await wait(lambda: screen.at == 1)
    await pilot.press("down", "enter", "enter", "enter", "enter")
    await wait(lambda: screen.at == 4 and screen.checked)
    return screen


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
        assert "The bullet clears the can" in said(screen, "#check") and "There is no figure for this hardware" in said(screen, "#plan") and not screen.query_one("#limit-line").display
        await pilot.press("escape", "enter")
        await wait(lambda: screen.at == 4)
        assert len(checked) == 1, "nothing changed, so it isn't checked again"
        screen.query_one("#next").focus()
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Going))

    drive(app, steps, size=(80, 24))
    assert checked == [(jobs.Setup(None, "300-blk", "208-sub-socom-max", "5/8x24", 9.0, "made-up-208"), False, "h100")]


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
        await wait(lambda: isinstance(app.screen, Wizard) and app.screen.signed is not None)
        screen = app.screen
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, ComputeDialog))
        backend.solver.write_text("")
        await pilot.press("escape")
        await wait(lambda: app.screen is screen and app.ready)
        await pilot.press("enter")
        await wait(lambda: screen.at == 1)

    drive(app, steps)


def test_nothing_here_and_not_signed_in(backend, monkeypatch):
    gone = hardware.Backend("cpu", "Stand-in", "NONE", backend.folder, lambda: None, list, "Not here")
    monkeypatch.setattr(hardware, "BACKENDS", (gone,))
    app, signed = App(), []
    monkeypatch.setattr(cloud_jobs, "signed_in", lambda: bool(signed))

    async def steps(pilot, wait):
        await wait(lambda: app.found and isinstance(app.screen, Home))
        await pilot.press("n")
        await wait(lambda: isinstance(app.screen, Wizard) and app.screen.signed is False)
        screen = app.screen
        assert screen._place() == "modal" and "sign in" in said(screen, "#about-where")
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, ComputeDialog) and app.signed is False and "modal.com" in said(app.screen, "#about"))
        assert screen.at == 0 and "modal.com" in said(app.screen, "#about")
        monkeypatch.setattr(cloud_jobs, "SIGN", [sys.executable, "-c", "print('opened')"])
        signed.append(True)
        await pilot.press("enter")
        await wait(lambda: app.signed and app.setting_up.over)
        await pilot.press("escape")
        await wait(lambda: screen.signed)
        await pilot.press("enter")
        assert screen.at == 1 and screen.where == "modal"
        await pilot.press("escape", "escape")
        await wait(lambda: isinstance(app.screen, Home))

    drive(app, steps)


def test_modal_starts_only_after_a_yes_to_the_price(cloud, checked):
    app = App()

    async def steps(pilot, wait):
        screen = await to_modal_review(app, pilot, wait)
        plan, button = said(screen, "#plan"), screen.query_one("#next", Button)
        assert "~$3.10 to $5.60" in plan and machines.PRICES_FROM in plan and "~$3.10 to $5.60" in str(button.label)
        assert screen.focused.id != "next", "the paying button isn't the default"
        await pilot.press("enter", "end", "ctrl+u", *"1", "enter")
        assert f"at most ${2 * round(machines.rate('h100') * 1.25, 2):.2f}" in said(screen, "#plan")
        assert screen.focused is button and not cloud.calls()
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Ask))
        assert "Estimated: ~$3.10 to $5.60" in app.screen.question and "At most: $11.84" in app.screen.question
        # Once more is a no.
        await pilot.press("enter")
        await wait(lambda: app.screen is screen)
        time.sleep(0.3)
        assert not cloud.calls() and not list(commands.RUNS.glob("geometry/tui/*/start.log"))
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, Ask))
        await pilot.press("tab", "enter")
        await wait(lambda: isinstance(app.screen, CloudGoing))
        await wait(lambda: "25" in str(app.screen.query_one("#part-can ProgressBar").progress) and "1.50 of 6 ms" in said(app.screen, "#part-can .figures"))
        assert "2.1e+08" in said(app.screen, "#part-can .figures") and "doesn't stop it" in said(app.screen, "#total")
        cloud.mark("ended-made-up-147-bare")
        await wait(lambda: cloud.calls("fetch"))
        assert not app.clouds["made-up-147"].over
        cloud.mark("ended-made-up-147")
        await wait(lambda: app.clouds["made-up-147"].over, 60)
        assert app.clouds["made-up-147"].now.stage == "done", app.clouds["made-up-147"].now.message

    drive(app, steps)
    assert (commands.RUNS / "made-up-147.gcsim").exists() and not cloud_jobs.work_of("made-up-147").exists()
    started = cloud.calls("run")
    assert [c[c.index("--name") + 1] for c in started] == ["made-up-147", "made-up-147-bare"] and len(cloud.calls("fetch")) == 2
    for call in started:
        args = cli.build_parser().parse_args(call)
        assert args.modal and args.detach and args.max_hours == 1 and args.gpu == "h100" and args.set == ["amr.max_grid_iterations=100"]
        assert args.options[:3] == ["--mode", "bullet", "--handoff"] and args.options[4:] == ["--base", "0.032", "--jet-level", "5", "--near-level", "4", "--far-level", "3", "--gap-cells", "2"]


def begun(cloud, name="can", pair=None):
    """A can and its bare muzzle going on the made-up Modal, started by an earlier window"""
    for one in (name, f"{name}-bare"):
        assert hardware.run([*jobs.SSIM, "run", "--modal", "x", "--name", one], lambda line: None, local.Stop())


def test_quitting_says_it_goes_on_and_the_list_finds_it_again(cloud):
    begun(cloud)
    first, second = App(), App()

    async def leave(pilot, wait):
        await wait(lambda: isinstance(first.screen, Home) and first.screen.rows)
        await wait(lambda: "on Modal, 25%" in str(first.screen.query_one("#runs").get_cell_at((0, 1))))
        await pilot.press("enter")
        await wait(lambda: isinstance(first.screen, CloudGoing) and "1.50 of 6 ms" in said(first.screen, "#part-bare .figures"))
        await pilot.press("escape")
        await wait(lambda: isinstance(first.screen, Home))
        await pilot.press("q")
        await wait(lambda: isinstance(first.screen, Ask))
        assert "will go on at Modal after you quit" in first.screen.question and "$26.04" in first.screen.question
        await pilot.press("tab", "enter")
        await pilot.pause(0.2)

    async def again(pilot, wait):
        await wait(lambda: isinstance(second.screen, Home) and len(second.screen.rows) == 2)
        assert all(r.status == "on Modal" for r in second.screen.rows)
        cloud.mark("ended-can")
        cloud.mark("ended-can-bare")
        # Either row leads to both.
        await pilot.press("enter")
        await wait(lambda: "can" in second.clouds and second.clouds["can"].over, 60)
        assert second.clouds["can"].now.stage == "done", second.clouds["can"].now.message
        await pilot.press("escape")
        await wait(lambda: isinstance(second.screen, Home) and {r.status for r in second.screen.rows} == {"done"})

    drive(first, leave)
    until(lambda: first.clouds["can"].over)
    assert [job.name for job in first._on_modal()] == ["can"]
    assert {case.load(commands.RUNS / n)["status"] for n in ("can", "can-bare")} == {"running"} and not cloud.calls("stop")
    drive(second, again)
    assert (commands.RUNS / "can.gcsim").exists() and len(cloud.calls("run")) == 2


def test_stop_on_modal_and_go_on_after_a_yes(cloud):
    begun(cloud)
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Home) and app.screen.rows)
        await pilot.press("enter")
        await wait(lambda: isinstance(app.screen, CloudGoing))
        await pilot.press("s")
        await wait(lambda: isinstance(app.screen, Ask))
        assert "last checkpoint" in app.screen.question
        await pilot.press("tab", "enter")
        await wait(lambda: app.clouds["can"].over)
        assert app.clouds["can"].now.stage == "stopped" and len(cloud.calls("stop")) == 2 and not cloud.calls("fetch")
        await pilot.press("r")
        await wait(lambda: isinstance(app.screen, Ask))
        assert "real money" in app.screen.question and f"${2 * round(machines.rate('h100') * 2.75, 2):.2f}" in app.screen.question and "starts over without one" in app.screen.question
        await pilot.press("enter")
        await pilot.pause(0.3)
        assert len(cloud.calls("run")) == 2
        await pilot.press("r")
        await wait(lambda: isinstance(app.screen, Ask))
        await pilot.press("tab", "enter")
        await wait(lambda: len(cloud.calls("run")) == 4 and isinstance(app.screen, CloudGoing))
        assert all("--resume" in c and c[c.index("--max-hours") + 1] == "2.5" for c in cloud.calls("run")[2:])

    drive(app, steps)


def followed(name="can"):
    job = cloud_jobs.CloudJob(name, cloud_jobs.Watch())
    job.run()
    job.watch.stop()
    return job


def plan(name="can", runs=("can", "can-bare")):
    work = cloud_jobs.work_of(name)
    work.mkdir(parents=True)
    return cloud_jobs._plan(work, name, [{"name": n, "command": [*jobs.SSIM, "run", "--modal", "x", "--name", n, "--max-hours", "1"]} for n in runs], None)


def test_when_modal_says_no_nothing_else_is_started(cloud):
    cloud.mark("refuse-run-can")
    cloud_jobs.launch(plan())
    job = followed()
    assert job.now.stage == "failed" and "can didn't start: Modal said no" in job.now.message and len(cloud.calls("run")) == 1
    assert not (commands.RUNS / "can").exists() and cloud_jobs.being_sent() == []
    jobs.check_name("can")


def test_without_its_bare_muzzle_the_can_still_comes_home(cloud):
    cloud.mark("refuse-run-can-bare")
    cloud.mark("ended-can")
    cloud_jobs.launch(plan())
    job = followed()
    assert job.now.stage == "failed" and "can-bare didn't start" in job.now.message and case.load(commands.RUNS / "can")["status"] == "done" and (commands.RUNS / "can/out/probes.csv").exists()


def test_stopping_while_it_starts(cloud):
    cloud.mark("hold-run")
    work = plan()
    cloud_jobs.launch(work)
    until(lambda: cloud.calls("run"))
    assert [(r.name, r.status) for r in cloud_jobs.being_sent()] == [("can", "being started on Modal")]
    with pytest.raises(ValueError, match="started already"):
        cloud_jobs.launch(work)
    job = cloud_jobs.CloudJob("can", cloud_jobs.Watch())
    import threading

    thread = threading.Thread(target=job.cancel)
    thread.start()
    until(lambda: (work / cloud_jobs.HALT).exists())
    cloud.clear("hold-run")
    thread.join(20)
    assert len(cloud.calls("run")) == 1 and case.load(commands.RUNS / "can")["status"] == "cancelled"
    job.run()
    assert job.now.stage == "stopped"


def test_a_stop_that_fails_says_it_still_costs_money(cloud):
    begun(cloud)
    cloud.mark("refuse-stop-can")
    job = cloud_jobs.CloudJob("can", cloud_jobs.Watch())
    job.cancel()
    assert "Couldn't stop can, so it still costs money: Modal said no" in job.trouble and cloud_jobs.still_going(job)
    assert case.load(commands.RUNS / "can-bare")["status"] == "cancelled"


def test_a_time_limit_and_a_cut_off_download(cloud, monkeypatch):
    begun(cloud)
    for mark in ("ended-can", "ended-can-bare"):
        cloud.mark(mark)
    cloud.mark("ends-can", "stopped")
    job = followed()
    assert job.now.stage == "stopped" and "time limit" in job.now.message and len(cloud.calls("run")) == 2
    run = case.load(commands.RUNS / "can-bare")
    assert jobs.downloaded(commands.RUNS / "can-bare", run)
    (commands.RUNS / "can-bare/out/probes.csv").unlink()
    row = next(r for r in jobs.listed() if r.name == "can-bare")
    assert row.to_follow and "not all here" in row.status and cloud_jobs.can_of(row) == "can"
    # Nobody starts it again, however often the download fails.
    monkeypatch.setattr(cloud_jobs, "AGAIN_S", 0)
    cloud.mark("refuse-fetch-can-bare")
    job = followed()
    assert job.now.stage == "failed" and "didn't work: Modal said no" in job.now.message and len(cloud.calls("run")) == 2


def test_the_bare_run_that_is_used_again(can_run):
    folder = can_run()
    assert jobs.Job(folder).run() is None
    pair = case.load(folder)["pair"]
    assert jobs.finished_bare(pair, "single") == "can-bare" and jobs.finished_bare(pair, "double") is None and jobs.finished_bare("other", "single") is None


def test_limits():
    assert cloud_jobs.limits(1, True) == [1, 1] and cloud_jobs.limits(6, True) == [6, 2.5] and cloud_jobs.limits(6, False) == [6]
    for hours in (0, -1, 24, float("nan")):
        with pytest.raises(ValueError, match="limit"):
            cloud_jobs.check_hours(hours)
