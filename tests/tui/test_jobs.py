"""A run from the case to the results file, with a stand-in for the solver."""

import json
import subprocess
import sys
import threading
import time
import zipfile

import pytest
from made import until

from ssim.cloud import case, commands, local
from ssim.tui import jobs


def start(folder):
    job = jobs.Job(folder)
    thread = threading.Thread(target=job.run)
    thread.start()
    return job, thread


def test_a_can_and_its_bare_muzzle_make_a_results_file(can_run):
    folder = can_run()
    job = jobs.Job(folder)
    job.run()
    assert job.now.stage == "done", job.now.message
    manifest = json.loads(zipfile.ZipFile(job.packed).read("manifest.json"))
    assert job.packed == commands.RUNS / "can.gcsim" and manifest["solver"]["bare"]["name"] == "can-bare"
    assert [(r.name, r.status, r.can) for r in jobs.listed()] in ([("can-bare", "done", False), ("can", "done", True)], [("can", "done", True), ("can-bare", "done", False)])
    assert next(r for r in jobs.listed() if r.can).packed == job.packed


def test_a_finished_bare_run_is_used_again(can_run):
    folder = can_run()
    jobs.Job(folder).run()
    bare = commands.RUNS / "can-bare"
    began = case.load(bare)["started"]
    # It no longer carries a case of its own, so it can only use the one that is there.
    (folder / "bare").rename(folder / "gone")
    bare = bare.rename(commands.RUNS / "another-bare")
    (commands.RUNS / "can.gcsim").unlink()
    again = jobs.Job(folder)
    again.run()
    assert again.now.stage == "done" and again.packed.exists() and case.load(bare)["started"] == began
    assert any("another-bare" in line for line in again.now.log) and not (commands.RUNS / "can-bare").exists()


def test_stopping_keeps_the_checkpoint_and_it_goes_on(can_run, monkeypatch):
    folder = can_run("slow")
    job, thread = start(folder)
    until(lambda: job.now.t_ms and job.now.t_ms > 0.1)
    assert local.busy(folder) and jobs.busy_run() == "can" and jobs.listed()[0].status == "running"
    assert job.now.speed == 3e7 and job.now.end_ms == 6 and job.now.checkpoint_s() < 20
    job.stop()
    thread.join(10)
    assert job.now.stage == "stopped" and not local.busy(folder) and local.can_go_on(folder)
    row = jobs.listed()[0]
    assert row.status == "stopped, can go on" and row.goes_on and case.load(folder)["status"] == "stopped"
    monkeypatch.setattr(local, "commit", lambda: "new")
    assert not jobs.listed()[0].goes_on
    other = jobs.Job(folder)
    other.run()
    assert other.now.stage == "failed" and "another solver" in other.now.message and local.can_go_on(folder)
    monkeypatch.setattr(local, "commit", lambda: "abc")
    again = jobs.job_for(row)
    again.run()
    assert again.now.stage == "done", again.now.message
    log = (folder / "out/log.txt").read_text()
    assert "step 101" in log and "restarted at step 1" in log


def test_only_one_run_at_a_time(can_run):
    folder = can_run("slow")
    job, thread = start(folder)
    until(lambda: local.busy(folder))
    second = jobs.Job(folder)
    second.run()
    assert second.now.stage == "failed" and "still running" in second.now.message
    with pytest.raises(ValueError, match="already running"):
        local.go(folder, commands.RUNS / "none", None, [])
    job.stop()
    thread.join(10)


def test_a_checkpoint_caught_halfway_is_found_again(can_run):
    """The solver renames the old checkpoint before the new one takes its place, and can be killed in between."""
    folder = can_run("slow")
    (folder / "out/checkpoint.old").mkdir(parents=True)
    (folder / "out/checkpoint.old/header").write_text("1")
    assert local.can_go_on(folder)
    job = jobs.Job(folder)
    job.run()
    assert job.now.stage == "done" and "restarted at step 1" in (folder / "out/log.txt").read_text()


def test_no_solver_outlives_a_crash(can_run, backend):
    """The program is killed outright, so nothing of it can clean up."""
    folder = can_run("slow")
    code = f"from pathlib import Path; from ssim.cloud import local; local.go(Path({str(folder)!r}), Path({str(backend.solver)!r}), None, [])"
    program = subprocess.Popen([sys.executable, "-c", code])
    log = folder / "out/log.txt"
    until(lambda: log.exists() and "step 105" in log.read_text())
    program.kill()
    program.wait()
    until(lambda: not local.busy(folder))
    time.sleep(0.5)
    header = folder / "out/checkpoint/header"
    last = header.read_text()
    time.sleep(0.5)
    assert header.read_text() == last, "the solver goes on"
    assert local.can_go_on(folder) and jobs.listed()[0].goes_on


def test_a_failed_run_says_why(can_run):
    job = jobs.Job(can_run("broken"))
    job.run()
    assert job.now.stage == "failed" and "Abort: NaN" in job.now.message and jobs.listed()[0].status.startswith("failed")


def flat(value, at=()) -> dict:
    """Every number and word in some JSON, by its place"""
    if not isinstance(value, (dict, list)):
        return {at: value}
    return {k: v for key, one in (value.items() if isinstance(value, dict) else enumerate(value)) for k, v in flat(one, (*at, key)).items()}


def test_the_same_settings_as_the_guide(backend, tmp_path):
    """The made-up can, through the real prep"""
    setup = jobs.Setup(None, "9mm-luger", "147-xtp-ultimate-max", "1/2x28", 16.0, "try")
    lines = []
    found = jobs.check(setup, True, lines.append, local.Stop())
    assert found.ok and len(found.hours) == 2 and 0 < found.hours[0][0] < found.hours[0][1]
    assert any("bore 1" in line for line in lines) and jobs.listed() == []
    folder = jobs.create(setup, found, backend)
    guide = [str(tmp_path / "guide"), "--mode", "bullet", "--handoff", "data/handoffs/9mm-luger-16in/147-xtp-ultimate-max-50mm/handoff.json", "--gap-cells", "2",
             "--base", "0.032", "--jet-level", "5", "--near-level", "4", "--far-level", "3"]
    from ssim.geometry import plain

    plain.write_stl(tmp_path / "can.stl")
    from ssim import cli

    assert cli.main(["geometry", "prep", str(tmp_path / "can.stl"), "--cartridge", "9mm-luger", "--load", "147-xtp-ultimate-max", "--barrel-thread", "1/2x28", "--out", guide[0]]) == 0
    case.prepare(tmp_path / "guide", tmp_path / "by-hand", guide[1:], ["amr.max_grid_iterations=100"], True)
    for file in ("case.inputs", "geometry/can.stl"):
        assert (folder / file).read_bytes() == (tmp_path / "by-hand" / file).read_bytes()
    # The guide's file was made on a Mac, and the shot is solved to about 1e-7, so other systems give other last digits.
    made, stored = (flat(json.loads((one / "handoff/handoff.json").read_text())) for one in (folder, tmp_path / "by-hand"))
    assert made.keys() == stored.keys()
    assert {k: (made[k], v) for k, v in stored.items() if made[k] != (pytest.approx(v, rel=1e-5, abs=1e-7) if isinstance(v, float) else v)} == {}
    row = jobs.listed()[0]
    assert (row.name, row.status, row.goes_on) == ("try", "stopped, starts over", True) and (folder / "bare/case.inputs").exists()
    with pytest.raises(ValueError, match="already a run"):
        jobs.check_name("try")


def test_a_can_the_bullet_does_not_fit_is_refused(backend):
    lines = []
    found = jobs.check(jobs.Setup(None, "45-acp", "230-xtp-ultimate-max", ".578x28", 5.0, "no"), True, lines.append, local.Stop())
    assert not found.ok and any(line.startswith("error") for line in lines)


def test_time_left_needs_something_to_go_by():
    assert jobs.left_s([], 7.5) is None and jobs.left_s([(0, 0.1), (30, 0.2)], 7.5) is None
    assert jobs.left_s([(0, 0.5), (100, 1.5)], 7.5) == pytest.approx(600)
