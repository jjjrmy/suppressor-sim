"""The GitHub issue for a run that failed, from a made-up one. No page is opened."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from made import drive

from ssim.cloud import case, commands, failed, local
from ssim.tui import issue, jobs
from ssim.tui.app import App, Going
from ssim.tui.help import keys_of
from ssim.tui.home import Home

WHY = "NaN in the solution at 6.97123 ms, step 41234, x -12.3456 y 10.1875 z 123.456 mm, level 5 (0.25 mm cells), in rho mx my mz E Y k eps air"
CELLS = ["NaN cell: step 41234 t 0.00697123 bullet 1.2 level 5 at 1 2 3 mm", "   itself mask 1 V0 1 V1 1 | 1 nan", *["   beside mask 1 V0 1 V1 1 | 1 2"] * 6]
STEP = "step 41200 t 6.9 ms dt 1e-7 wall 2 s, 3e7 cell-steps/s, fixes 0"
PRIVATE = ["reading /Users/jane doe/My Cans/Moon Whisper.stl", "reading /home/jane/runs/x", r"reading C:\Users\Jane Doe\cans\x.stl", "reading D:/cans/x.stl", r"reading \\fileshare\jane\x", "reading ~/cans/x",
           "in runs/moon-whisper-147/out/log.txt", "-I/Users/jane/include", "MOON_WHISPER and moon-whisper-147-bare", "id-123456 by jane"]


@pytest.fixture
def broken(can_run, monkeypatch):
    """A run of the can "Moon Whisper.stl" that failed, with this in its log"""
    monkeypatch.setattr(issue.getpass, "getuser", lambda: "jane")

    def ready(*lines: str, **more):
        folder = can_run().rename(commands.RUNS / "moon-whisper-147")
        (folder / "out/checkpoint").mkdir(parents=True)
        (folder / "out/checkpoint/header").write_text("1")
        (folder / "out/log.txt").write_text("\n".join(["precision: single", *lines]) + "\n", encoding="utf-8")
        case.save(folder, case.load(folder) | {"status": "failed", "name": folder.name, "case": "Moon Whisper", "run_id": "id-123456", "finished": "2027-01-01T00:00:00+00:00"} | more)
        return folder

    return ready


def read(url: str) -> dict[str, str]:
    assert url.startswith("https://github.com/jjjrmy/suppressor-sim/issues/new?template=bug.yml&title=") and len(url) < 7000
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query, strict_parsing=True).items()}


def test_the_issue_says_what_failed_and_where(broken):
    told = read(issue.url(broken(STEP, *CELLS, f"ssim_solver: {WHY}")))
    assert list(told) == ["template", "title", "config", "error", "version", "system"]
    assert told["title"] == "Simulation failed: NaN in the solution"
    assert [line.split(":")[0] for line in told["config"].splitlines()] == ["Caliber", "Load", "Barrel", "Port cells", "Run"] and told["config"].endswith("Run: suppressor")
    assert told["error"].splitlines() == [WHY, *CELLS, "precision: single", STEP, f"ssim_solver: {WHY}"]
    assert "commit abc" in told["version"] and "solver 4" in told["version"] and told["system"].startswith("Test machine, ") and told["system"].endswith("terminal app")


def test_a_bare_muzzles_run_says_so(broken):
    folder = broken(f"ssim_solver: {WHY}")
    (folder / "geometry/can.stl").unlink()
    assert read(issue.url(folder))["config"].endswith("Run: bare muzzle")


def test_nothing_private_is_in_it(broken):
    folder = broken(*PRIVATE, STEP, *CELLS, r"ssim_solver: cannot open C:\Users\Jane Doe\Moon Whisper.stl")
    told = read(issue.url(folder))
    text = json.dumps(told).lower()
    assert not [word for word in ("jane", "doe", "moon", "whisper", "123456", "cans", "fileshare", "users", "x.stl", "d:/", "c:", "case.inputs", "checkpoint") if word in text]
    assert told["title"] == "Simulation failed: cannot open [path]" and STEP in told["error"] and CELLS[1] in told["error"]


def test_a_bare_run_does_not_name_its_can(broken):
    folder = broken()
    bare = folder / "bare"
    bare = bare.rename(commands.RUNS / f"{folder.name}-bare")
    case.save(bare, {"name": bare.name, "case": "bare"})
    assert {"Moon Whisper", folder.name} <= issue._names(bare, case.load(bare))


@pytest.mark.parametrize("said, title", [
    (WHY, "NaN in the solution"), ("amrex::Abort::0::could not write out/a.bin. Is the disk full? !!!", "could not write out/a.bin"), ("Abort: restart: the grid has changed since the checkpoint", "restart: the grid has changed since the checkpoint"),
    ("lost at x=12.5 y=3", "lost at x"), (STEP, "no message from the solver")])
def test_the_title_is_the_errors_first_words(said, title):
    assert issue.plain(said) == title


def test_a_long_log_loses_its_oldest_lines_then_cells(broken, monkeypatch):
    monkeypatch.setattr(failed, "LOG_LINES", 200)
    folder = broken(*CELLS, *(f"step {n} {'é' * 20}" for n in range(200)), f"ssim_solver: {WHY}")
    lines = read(issue.url(folder))["error"].splitlines()
    assert lines[:9] == [WHY, *CELLS] and lines[-1] == f"ssim_solver: {WHY}" and lines[-2].startswith("step 199 ") and not any(line.startswith("step 0 ") for line in lines)
    (folder / "out/log.txt").write_text("\n".join([*CELLS * 30, f"ssim_solver: {WHY}"]))
    lines = read(issue.url(folder))["error"].splitlines()
    assert lines[:9] == [WHY, *CELLS] and not any(line.startswith("ssim_solver") for line in lines)


def test_a_lost_solution_does_not_say_it_can_go_on(broken):
    folder = broken(f"ssim_solver: {WHY}")
    row = jobs.listed()[0]
    assert row.status == "failed" and not row.goes_on and row.gave_up and local.can_go_on(folder)
    assert not jobs.Listed(row.name, "failed", folder, run=row.run | {"local": False}).gave_up, "Modal keeps a report of its own"
    (folder / "out/log.txt").write_text("Abort: out of memory\n")
    assert jobs.listed()[0].status == "failed, can go on"
    # The computer went off in a go after the failed one.
    case.save(folder, case.load(folder) | {"status": "stopped"})
    row = jobs.listed()[0]
    assert row.status == "stopped, can go on" and row.goes_on and not row.gave_up


def test_only_a_failed_run_offers_it_and_only_a_press_opens_it(broken, visited):
    folder, app = broken(f"ssim_solver: {WHY}"), App()

    async def steps(pilot, wait):
        home = app.screen
        await wait(lambda: isinstance(home, Home) and home.rows)
        assert "Report" in keys_of(home).plain and not visited
        await pilot.press("i")
        assert len(visited) == 1 and "Moon" not in visited[0]
        case.save(folder, case.load(folder) | {"status": "stopped"})
        await pilot.press("u")
        await wait(lambda: home.rows[0].status.startswith("stopped"))
        await pilot.press("i")
        assert "Report" not in keys_of(home).plain and len(visited) == 1

    drive(app, steps)


def test_it_is_offered_where_the_run_was_watched(can_run, visited):
    folder = can_run("broken")
    app = App()

    async def steps(pilot, wait):
        await wait(lambda: isinstance(app.screen, Home) and app.screen.rows)
        await pilot.press("r")
        await wait(lambda: app.job and app.job.over and isinstance(app.screen, Going) and app.screen.offered)
        assert "Issues are public" in str(app.screen.query_one("#figures").content) and "Report" in keys_of(app.screen).plain and not visited
        await pilot.press("i")
        assert len(visited) == 1
        job = app.job
        (folder / "out/checkpoint").mkdir()
        (folder / "out/checkpoint/header").write_text("1")
        (folder / "out/log.txt").write_text(f"ssim_solver: {WHY}")
        await pilot.press("r")
        assert app.job is job and isinstance(app.screen, Going), "it would fail again"

    drive(app, steps)
