"""The charts and the controls of the viewer, on a made-up file."""

import json
import zipfile

import made
import numpy as np
import pytest
from made import drive
from textual.widgets import Select, Static

from ssim.tui import charts, scene, terminal
from ssim.tui.app import App, Home
from ssim.tui.charts import BARE, CAN, Chart, Drawn, Line
from ssim.tui.help import Help
from ssim.tui.panels import Charts, Pick, Plot
from ssim.tui.view import Viewer

ENDS = (-0.15, 5.0)


@pytest.fixture(scope="module")
def found(results):
    return scene.load(results)


def changed(results, path, change):
    """The made-up file with other contents. `change` gets the manifest and the files by name."""
    with zipfile.ZipFile(results) as z:
        files = {name: json.loads(z.read(name)) for name in z.namelist()}
    change(files["manifest.json"], files)
    with zipfile.ZipFile(path, "w") as out:
        for name, one in files.items():
            out.writestr(name, json.dumps(one))
    return path


def rows(drawn) -> list[str]:
    return ["".join(row) for row in drawn.text]


# --- charts -----------------------------------------------------------------------------------------------------------

def test_a_file_gets_the_charts_it_has_figures_for(found):
    labels = [c.label for c in found.charts]
    assert labels[0] == "Inside, each chamber" and {"Push on the can", "Outside, in front", "Along the bore, now", "Sound wave at 1 m", "Loudness by pitch at 1 m",
                                                    "Heat into each part, one shot", "Hottest part, shot after shot"} <= set(labels)
    assert "Outside air drawn in" not in labels
    assert list(dict.fromkeys(c.topic for c in found.charts)) == ["Pressure", "Sound", "Heat"]


def test_missing_and_broken_series_are_left_out(results, tmp_path):
    def less(manifest, files):
        del files["results/sound.json"]["can"], manifest["results"]["can"]["sound"], manifest["results"]["can"]["heat"]
        files["results/live-can.json"]["force_N"] = [1, 2]
        files["results/pressure.json"]["can"]["side"]["kPa"] = None
        manifest["results"]["can"]["spl_1m_dBA"] = None

    old = scene.load(changed(results, tmp_path / "old.gcsim", less))
    named = {c.label: c for c in old.charts}
    assert [line.name for line in named["Sound wave at 1 m"].lines] == ["Bare"] and [line.name for line in named["Loudness by pitch at 1 m"].lines] == ["Bare"]
    assert "Push on the can" not in named and "Gas held in the can" in named and not any(c.topic == "Heat" for c in old.charts)
    assert [line.name for line in named["Outside, to the side"].lines] == ["Bare"]
    told = {row[0]: row[1:3] for row in old.figures}
    assert told["At 1 m"] == ("–", "148.0") and told["Heat from one shot"] == ("–", None)


def test_a_line_is_where_its_values_are():
    chart = Chart("Pressure", "One", "kPa", [Line("Can", CAN, np.array([0.0, 50.0, 100.0]), np.array([0.0, 100.0, 0.0]))], x_unit="mm")
    drawn = Drawn(chart, 60, 12, ENDS)
    on = drawn.ink == CAN
    assert abs(np.flatnonzero(on[0]).mean() - drawn.column(50.0)) <= 1
    assert on[10, drawn.left] and on[10, drawn.left + drawn.across - 1]
    # Unbroken: what leads out of a character on one side leads into the next one.
    right, left = set("─╭╰"), set("─╮╯")
    for x in range(drawn.left, drawn.left + drawn.across - 1):
        out = {y for y in range(11) if on[y, x] and drawn.text[y, x] in right}
        assert len(out) == 1 and out == {y for y in range(11) if on[y, x + 1] and drawn.text[y, x + 1] in left}
    assert rows(drawn)[0].split()[0] == "100" and rows(drawn)[-1].rstrip().endswith("mm")


def test_one_of_many_lines_stands_out(found):
    chart = found.charts[0]
    assert charts.first_focus(chart) == 0 and charts.first_focus(found.charts[1]) is None
    for focus in (0, 3):
        drawn = Drawn(chart, 90, 14, ENDS, 0, focus)
        bright = [line.colour for line in chart.lines if (drawn.ink == line.colour).any()]
        assert bright == [chart.lines[focus].colour]
        # It is on top, so no other line interrupts it.
        assert all((drawn.ink[:-1, x] == bright[0]).any() for x in range(drawn.left, drawn.left + drawn.across))


def test_a_time_and_its_column_agree(found):
    drawn = Drawn(found.charts[0], 70, 12, ENDS)
    for ms in (0.0, 0.3, 1.0, 4.0):
        assert drawn.column(drawn.value_at(drawn.column(ms))) == drawn.column(ms)
    # The same scale as the timeline's
    assert (drawn.column(1.0) - drawn.left) / drawn.across == pytest.approx(charts.share_of(1.0, ENDS), abs=0.02)


def test_bars_compare_the_can_with_the_bare_muzzle(found):
    drawn = Drawn(next(c for c in found.charts if c.label == "Loudness by pitch at 1 m"), 70, 12, ENDS)
    tall = {ink: max((drawn.back == ink).sum(0)) for ink in (CAN, BARE)}
    assert tall[BARE] > tall[CAN] > 0 and "1k" in rows(drawn)[-1]


def test_every_chart_draws_at_any_size(found):
    for chart in found.charts:
        for width, height in ((12, 3), (20, 4), (48, 6), (160, 30)):
            drawn = Drawn(chart, width, height, ENDS, 3)
            assert drawn.text.shape == (height, width)
            assert len(charts.legend(chart, chart.at(3) if chart.at else chart.lines, 1.0, width, 2)) <= 2


def test_round_figures():
    assert charts.ticks(0, 100, 4) == [0, 50, 100] and charts.ticks(-3, 3, 3) == [-2, 0, 2]
    assert charts.say(0) == "0" and charts.say(1234.5) == "1,230" and charts.say(-0.0123) == "-0.0123"


def test_the_bare_muzzle_keeps_the_frame_of_the_can(found):
    assert found.bare.can is None and (found.bare.rear, found.bare.radius, found.bare.front) == (found.rear, found.radius, found.front)


# --- the viewer -------------------------------------------------------------------------------------------------------

def opened(app):
    return lambda: isinstance(app.screen, Viewer) and app.screen.scene and app.screen.picture._image is not None


def test_space_arrows_and_escape_stay_with_the_viewer(results):
    app = App(results)

    async def steps(pilot, wait):
        await wait(opened(app))
        screen = app.screen
        for name in ("#field", "#speed", "#preset", "#which"):
            pick = screen.query_one(name, Pick)
            pick.focus()
            await pilot.pause()
            playing, view = screen.playing, screen.picture.view
            await pilot.press("space", "left", "up")
            assert screen.playing != playing and screen.picture.view != view and not pick.expanded
        # An open list has all the keys, and escape only closes it.
        pick = screen.query_one("#field", Pick)
        pick.focus()
        await pilot.press("enter")
        await wait(lambda: pick.expanded)
        playing, view = screen.playing, screen.picture.view
        await pilot.press("space", "left", "c", "b")
        assert screen.playing == playing and screen.picture.view == view
        await pilot.press("escape")
        await wait(lambda: not pick.expanded)
        assert app.screen is screen
        await pilot.press("enter")
        await wait(lambda: pick.expanded)
        await pilot.press("down", "enter")
        await wait(lambda: screen.picture.field == "temperature")
        await pilot.press("escape")
        await wait(lambda: isinstance(app.screen, Home))

    drive(app, steps)


def test_the_controls_follow_the_keys(results):
    app = App(results)

    async def steps(pilot, wait):
        await wait(opened(app))
        screen = app.screen
        value = lambda name: screen.query_one(name, Select).value  # noqa: E731
        await pilot.press("space", "f", "s", "p")
        await wait(lambda: value("#preset") == "Side on")
        assert value("#field") == "temperature" and value("#speed") == 2.0 and screen.speed == 2.0 and screen.picture.view.yaw == 0
        await pilot.press("left")
        await wait(lambda: value("#preset") == "Own view")
        await pilot.press("0")
        await wait(lambda: value("#preset") == "Angled")
        await pilot.press("b")
        await wait(lambda: screen.picture.scene is screen.scene.bare)
        assert value("#which") is True
        await wait(lambda: screen.picture._image is not None)
        screen.query_one("#which", Select).value = False
        await wait(lambda: screen.picture.scene is screen.scene)
        await pilot.click("#play")
        assert screen.playing
        await pilot.press("question_mark")
        await wait(lambda: isinstance(app.screen, Help))
        await pilot.press("question_mark")
        await wait(lambda: app.screen is screen)

    drive(app, steps, size=(170, 50))


def test_charts_follow_the_playback_and_a_click_seeks(results):
    app = App(results)

    async def steps(pilot, wait):
        await wait(opened(app))
        screen = app.screen
        await pilot.press("space")
        first, second = screen.query(Plot)
        await wait(lambda: first.drawn and second.drawn)
        assert first.chart.label == "Inside, each chamber" and second.chart.label == "Outside, in front"
        drawn = first.times_drawn
        screen.seek(screen._share(1.0))
        assert first.ms == screen.picture.ms and first.times_drawn == drawn, "a moment later the same drawing will do"
        await pilot.click(first, offset=(first.drawn.column(2.0), 5))
        assert screen.picture.ms == pytest.approx(2.0, abs=0.2)
        assert first.focus_on == 0
        await pilot.press("h")
        assert first.focus_on == 1 and second.focus_on is None
        x, y = next((at + 1, y) for y in range(2) for n, at, *_ in first._entries(y) if n == 2)
        await pilot.click(first, offset=(x, y))
        assert first.focus_on == 2 and screen.picture.ms == pytest.approx(2.0, abs=0.2)
        await pilot.press("1", "2")
        assert first.chart.label == "Push on the can" and second.chart.label == "Outside, at 45°"
        first.parent.query_one(Pick).value = "Along the bore, now"
        await wait(lambda: first.chart.label == "Along the bore, now")
        drawn = first.times_drawn
        screen.seek(screen._share(0.2))
        assert first.times_drawn == drawn + 1
        await pilot.press("c")
        await wait(lambda: first.chart.topic == "Sound")
        await pilot.press("c", "c", "c")
        await wait(lambda: first.chart.topic == "Sound" and screen.query_one("Tabs").active == "sound")
        await pilot.press("c")
        await wait(lambda: first.chart.topic == "Heat")
        await pilot.press("c")
        await wait(lambda: first.chart.label == "Along the bore, now")

    drive(app, steps, size=(170, 50))


def test_room_for_the_picture(results):
    app = App(results)

    async def steps(pilot, wait):
        await wait(opened(app))
        screen = app.screen
        panel, side = screen.query_one(Charts), screen.query_one("#side")
        await pilot.pause()
        assert not side.display and not panel.two and screen.picture.size.height >= 9 and panel.query_one(Plot).drawn
        for control in screen.query("#controls > *"):
            assert not control.display or control.region.right <= 80
        await pilot.press("v")
        await wait(lambda: panel.size.height > 10)
        await pilot.press("v")
        await wait(lambda: panel.size.height == 1)
        assert screen.picture.size.height >= 15
        await pilot.press("c", "i")
        await wait(lambda: panel.size.height > 1 and side.display)
        await pilot.resize_terminal(60, 16)
        await wait(lambda: panel.size.height == 1)
        await pilot.resize_terminal(170, 50)
        await wait(lambda: panel.two)

    drive(app, steps, size=(80, 24))


def test_an_older_file_has_fewer_controls(tmp_path):
    app = App(made.results_file(tmp_path / "old.gcsim", planes=False))

    async def steps(pilot, wait):
        await wait(opened(app))
        screen = app.screen
        assert not screen.query_one("#which").display and [v for _, v in screen.query_one("#field", Select)._options] == ["pressure", "speed", "particles"]
        await pilot.press("b", "c", "1", "2", "v", "v", "v")
        assert screen.picture.scene is screen.scene and [c.label for c in screen.scene.charts] == ["Along the bore, now"]

    drive(app, steps)


def test_it_opens_without_colours(results, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    app = App(results)

    async def steps(pilot, wait):
        await wait(opened(app))
        await pilot.press("c", "f")
        await pilot.pause(0.3)

    drive(app, steps)


def test_figures_line_up(results):
    app = App(results)

    async def steps(pilot, wait):
        await wait(opened(app))
        lines = str(app.screen.query_one("#rest", Static).content).splitlines()
        assert "In front" + " " * 28 + "–" in [line.rstrip() for line in lines]
        assert {len(line) for line in lines if line.startswith(("At ", "To ", "Push", "Highest", "Heat"))} == {37}

    drive(app, steps)


@pytest.mark.parametrize("kind", ["kitty", "iterm", "sixel"])
def test_a_list_over_the_picture_shows(results, kind, monkeypatch):
    """A terminal's own picture would hide it, so it goes away until the list is closed."""
    app = App(results, terminal.Terminal(kind, (8, 16)))
    monkeypatch.setattr("ssim.tui.view.Picture._on_top", lambda self: self.app.screen is self.screen)
    starts = {"kitty": "\x1b_Ga=p", "iterm": "\x1b]1337;File=", "sixel": "\x1bP0;1q"}[kind]

    async def steps(pilot, wait):
        written = []
        monkeypatch.setattr(app._driver, "write", written.append)
        pictures = lambda: sum(starts in one for one in written)  # noqa: E731
        await wait(lambda: opened(app)() and pictures())
        screen = app.screen
        pick = screen.query_one("#field", Pick)
        pick.focus()
        await pilot.press("enter")
        await wait(lambda: screen.picture.covered and screen.picture._strips)
        assert (terminal.cleared(kind, terminal.PICTURES) in written) if kind == "kitty" else True
        before = pictures()
        screen.seek(screen._share(1.0))
        await pilot.pause(0.5)
        assert pictures() == before and screen.playing
        await pilot.press("escape")
        await wait(lambda: not screen.picture.covered and pictures() > before)
        assert not screen.picture._strips

    drive(app, steps)
