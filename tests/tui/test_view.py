"""The scene, the renderer and the ways a terminal draws a picture, on invented gas."""

import ast
import base64
import ctypes
import io
import re
import subprocess
import sys
import time
import zlib
from types import SimpleNamespace

import made
import numpy as np
import pytest
import textual.drivers
from PIL import Image

from ssim.geometry import plain
from ssim.tui import render, scene, terminal
from ssim.tui.drawn import half_blocks
from ssim.tui.render import PARTICLES, Camera, Renderer, View
from ssim.tui.view import number, scale_text

STRAIGHT = View(yaw=0, pitch=0)


@pytest.fixture(scope="module")
def found(results):
    return scene.load(results)


def near(pixel, colour, by: float = 25) -> bool:
    return bool(np.abs(np.asarray(pixel, float) - colour).max() <= by)


def test_a_results_file_is_read(found):
    assert found.name == "made-up-can" and found.front == plain.LENGTH and len(found.can) and len(found.barrel)
    assert list(found.fields) == ["pressure", "temperature", "density", "mach", "speed", "gas", "schlieren"]
    gas = found.gas("pressure")
    layer = gas.layers[-1]
    at = int((60 - layer.z0) / layer.h), int((0 - layer.x0) / layer.h)
    told = gas.scale.value((int(layer.frame(layer.at(0.35))[at[1], at[0]]) - 1) / 254)
    assert told == pytest.approx(float(made.gas(0.35, np.array([0.5]), np.array([60.5]))["pressure"][0]), rel=0.1)
    assert found.base(0.35) == pytest.approx(made.base_at(0.35)) and found.where(0.35) == "Bullet in the can"
    assert found.figures[0][:2] == ("At the exit", "12.3 dB")


def test_a_file_from_before_the_mid_planes_still_shows(tmp_path):
    old = scene.load(made.results_file(tmp_path / "old.gcsim", planes=False))
    assert {"pressure", "speed"} <= set(old.fields)
    for field in old.fields:
        Renderer(old).draw(View(), 0.35, field, 160, 90, smooth=False)


def test_the_cut_can_is_where_it_should_be(found):
    """Looking straight at the cut, so each place in mm has one pixel."""
    renderer, size = Renderer(found), (1000, 400)
    picture = np.asarray(renderer.draw(STRAIGHT, 0.35, "pressure", *size))
    camera = Camera(found, STRAIGHT, *size)

    def at(r, z):
        sx, sy, _ = camera.project(np.array([[r, 0.0, z]]))
        return picture[int(round(sy[0])), int(round(sx[0]))]

    for z in (20, 80, 140):
        assert near(at(18.5, z), render.CAN_CUT) and near(at(-18.5, z), render.CAN_CUT)
    assert near(at(12, 67.5), render.CAN_CUT) and near(at(8, -10), render.BARREL_CUT)
    gas = found.gas("pressure")
    value = float(made.gas(0.35, np.array([0.5]), np.array([60.5]))["pressure"][0])
    assert near(at(0.5, 60.5), render.ramp("pressure", gas.scale.place(value)), 40)
    # Brass where the bullet is, and no gas ahead of it
    brass = at(0, made.base_at(0.35) + 6).astype(int)
    assert brass[0] > brass[2] + 30 and not near(at(12, 140), render.ramp("pressure", 0.5), 60)


@pytest.mark.parametrize("yaw,pitch", [(22, 15), (158, 15), (90, 0), (-91, -80), (180, 80)])
def test_it_draws_from_all_sides(found, yaw, pitch):
    renderer = Renderer(found)
    for field in ("pressure", "schlieren", PARTICLES):
        picture = renderer.draw(View(yaw, pitch, zoom=3), 0.5, field, 300, 160)
        assert picture.size == (300, 160) and np.asarray(picture).std() > 5


def test_the_camera_stays_in_reach():
    view = View().turned(400, 400).zoomed(1e6)
    assert -180 <= view.yaw < 180 and view.pitch == 80 and view.zoom == 12


def test_cutting_a_mesh_keeps_its_near_side():
    tris = np.array([[[0, -1, 0], [0, 1, 0], [1, 1, 0]], [[0, 5, 0], [1, 5, 0], [0, 6, 0]], [[0, -5, 0], [1, -5, 0], [0, -6, 0]]], float)
    kept = render.clip(tris, 1, 0.0, 1)
    assert kept[:, :, 1].min() >= 0
    area = np.linalg.norm(np.cross(kept[:, 1] - kept[:, 0], kept[:, 2] - kept[:, 0]), axis=1).sum() / 2
    assert area == pytest.approx(0.5 + 0.75)


def test_the_nearer_triangle_covers_the_other():
    square = lambda low, high: ([[low, high, high], [low, low, high]], [[low, high, low], [low, high, high]])  # noqa: E731
    (far_x, far_y), (near_x, near_y) = square(0.0, 10.0), square(3.0, 7.0)
    shown = render.raster(np.array(near_x + far_x), np.array(near_y + far_y), np.array([[2.0] * 3] * 2 + [[1.0] * 3] * 2), 12, 12)
    assert set(shown[4:6, 4:6].ravel()) <= {0, 1} and set(shown[1, 1:9]) <= {2, 3} and shown[11, 11] == -1


def test_gas_no_denser_than_outside_is_no_hole_in_the_can(found, monkeypatch):
    """Gas that has come down to the pressure outside is the scale's lowest colour inside the can, and clear around it."""
    from dataclasses import replace as changed

    gas = found.gas

    def flat(name):
        one = gas(name)
        if name == "gas":
            return changed(one, layers=[changed(layer, frame=lambda n, was=layer.frame: np.where(was(n) > 0, 255, 0).astype(np.uint8)) for layer in one.layers])
        return changed(one, layers=[changed(layer, frame=lambda n, was=layer.frame: np.minimum(was(n), 1)) for layer in one.layers])

    monkeypatch.setattr(found, "gas", flat)
    picture = np.asarray(Renderer(found).draw(STRAIGHT, 3.0, "pressure", 1000, 400))
    camera = Camera(found, STRAIGHT, 1000, 400)
    (inside, outside), (up, down), _ = camera.project(np.array([[0, 0.0, 80], [30, 0.0, 80]]))
    lowest = render.ramp("pressure", 0.0)
    assert near(picture[int(up), int(inside)], lowest) and not near(picture[int(down), int(outside)], lowest, 15)


def test_gas_fades_out_where_the_saved_part_ends(found, monkeypatch):
    from dataclasses import replace as changed

    gas = found.gas
    monkeypatch.setattr(found, "gas", lambda name: changed(gas(name), layers=[changed(one, frame=lambda n, was=one.frame: np.full_like(was(n), 130)) for one in gas(name).layers]))
    view = View(yaw=0, pitch=0, zoom=0.5)
    picture, camera = np.asarray(Renderer(found).draw(view, 0.35, "pressure", 1000, 800), float), Camera(found, view, 1000, 800)
    fine, wide = gas("pressure").layers[-1], gas("pressure").layers[0]

    def at(r, z):
        sx, sy, _ = camera.project(np.array([[r, 0.0, z]]))
        return picture[int(round(sy[0])), int(round(sx[0]))]

    full = at(25, 60)
    assert near(at(39.5, 60), at(50, 60), 12) and not near(full, at(50, 60), 60)
    # No seam where the wide grid takes over.
    assert wide.z0 < 130 < fine.z0 + 1000 and near(at(39.5, 160), full, 12) and near(at(0, 205), full, 12)


# --- terminals --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("answer,env,kind", [
    ("\x1b_Gi=31;OK\x1b\\\x1b[6;20;10t\x1bP>|kitty(0.40)\x1b\\\x1b[?62;c", {}, "kitty"),
    ("\x1b[6;20;10t\x1bP>|iTerm2 3.5\x1b\\\x1b[?62;4c", {}, "iterm"),
    ("\x1b_Gi=31;OK\x1b\\\x1b[6;20;10t\x1b[?65;c", {"TERM_PROGRAM": "WezTerm"}, "iterm"),
    ("\x1b[6;20;10t\x1b[?62;4;22c", {"TERM": "foot"}, "sixel"),
    # Windows Terminal from 1.22 on, and before
    ("\x1b[6;20;10t\x1b[?61;4;6;7;14;21;22;23;24;28;32;42c", {"WT_SESSION": "x"}, "sixel"),
    ("\x1b[6;20;10t\x1b[?61;6;7;22;23;24;28;32;42c", {"WT_SESSION": "x"}, "blocks"),
    ("\x1b[6;20;10t\x1b[?64;1;2c", {"TERM_PROGRAM": "Apple_Terminal"}, "blocks")])
def test_what_a_terminal_can_draw(answer, env, kind):
    assert terminal.understood(answer, env) == terminal.Terminal(kind, (10, 20))


def test_tmux_and_silence_get_blocks():
    assert terminal.understood("", {}) == terminal.Terminal()
    assert terminal.understood("\x1b[?1;2c", {"TMUX": "/tmp/x", "LC_TERMINAL": "iTerm2"}).kind == "blocks"


@pytest.fixture
def console(monkeypatch):
    """A Windows console that gives `answer` as one key event for each character"""
    there = SimpleNamespace(answer="", modes={"in": 7, "out": 3}, old=False, flushed=0, printed=[])

    class Record(ctypes.Structure):
        _fields_ = [("EventType", ctypes.c_int), ("Event", ctypes.py_object)]

    def read(_, events, most, count):
        part, there.answer = there.answer[:most], there.answer[most:]
        for n, letter in enumerate(part):
            events._obj[n].EventType, events._obj[n].Event = 1, SimpleNamespace(KeyEvent=SimpleNamespace(bKeyDown=1, uChar=SimpleNamespace(UnicodeChar=letter)))
        count._obj.value = len(part)

    def change(file, mode):
        if not there.old:
            there.modes[file.name] = mode
        return not there.old

    def flush(_):
        there.flushed += 1

    fake = SimpleNamespace(
        STD_INPUT_HANDLE=-10, ENABLE_VIRTUAL_TERMINAL_PROCESSING=4, ENABLE_VIRTUAL_TERMINAL_INPUT=512, INPUT_RECORD=Record, GetStdHandle=lambda _: 1,
        get_console_mode=lambda file: there.modes[file.name], set_console_mode=change,
        wait_for_handles=lambda handles, ms: handles[0] if there.answer else time.sleep(ms / 1000),
        KERNEL32=SimpleNamespace(ReadConsoleInputW=read, FlushConsoleInputBuffer=flush))
    monkeypatch.setattr(textual.drivers, "win32", fake, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "__stdin__", SimpleNamespace(name="in", isatty=lambda: True))
    monkeypatch.setattr(sys, "__stdout__", SimpleNamespace(name="out", isatty=lambda: True, write=there.printed.append, flush=lambda: None))
    for name in ("TERM_PROGRAM", "LC_TERMINAL", "TMUX"):
        monkeypatch.delenv(name, raising=False)
    return there


def test_windows_terminal_is_asked(console):
    console.answer = "\x1b[6;20;10t\x1b[?61;4;6;7;14;21;22;23;24;28;32;42c"
    assert terminal.ask() == terminal.Terminal("sixel", (10, 20))
    assert console.printed == [terminal.QUESTIONS] and console.modes == {"in": 7, "out": 3} and console.flushed == 1


def test_a_windows_console_that_is_silent_or_old(console):
    assert terminal.ask(0.05) == terminal.Terminal() and console.modes == {"in": 7, "out": 3} and console.flushed == 1
    console.old, console.printed = True, []
    assert terminal.ask() == terminal.Terminal() and not console.printed


@pytest.mark.skipif(sys.platform != "win32", reason="needs the console of Windows")
def test_a_real_windows_console_answers(tmp_path):
    code = "import msvcrt, sys; from pathlib import Path; from ssim.tui import terminal; Path(sys.argv[1]).write_text(repr((terminal._ask_windows(10), msvcrt.kbhit())))"
    subprocess.run([sys.executable, "-c", code, str(tmp_path / "said")], creationflags=subprocess.CREATE_NEW_CONSOLE, timeout=60, check=True)
    said, left = ast.literal_eval((tmp_path / "said").read_text())
    assert terminal._whole(said) and not left


def test_wezterm_on_windows_gets_its_cursor_shown(monkeypatch):
    picture, sixel = "\x1b]1337;File=:\x07", "\x1bP0;1q\x1b\\"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert terminal.placed(picture, 1, 2) == f"\x1b7\x1b[3;2H{picture}\x1b8"
    monkeypatch.setattr(sys, "platform", "win32")
    assert terminal.placed(picture, 1, 2) == f"\x1b7\x1b[3;2H\x1b[?25h{picture}\x1b[?25l\x1b8" and terminal.placed(sixel, 1, 2) == f"\x1b7\x1b[3;2H{sixel}\x1b8"


@pytest.fixture(scope="module")
def image(found):
    return Renderer(found).draw(View(), 0.35, "temperature", 160, 96)


def test_kitty_gets_every_pixel(image):
    parts = re.findall(r"\x1b_G(a=t.*?|m=.*?);(.*?)\x1b\\", terminal.picture("kitty", image, 20, 6, (8, 16)), re.S)
    assert "s=160,v=96" in parts[0][0]
    assert all("m=1" in head for head, _ in parts[:-1]) and "m=0" in parts[-1][0] and max(len(p) for _, p in parts) <= 4096
    assert zlib.decompress(base64.b64decode("".join(p for _, p in parts))) == image.tobytes()


def test_kitty_keeps_a_picture_up_until_the_next_is_there(image):
    for turn in (0, 1):
        drawn, (new, old) = terminal.picture("kitty", image, 20, 6, (8, 16), turn), (terminal.PICTURES[turn], terminal.PICTURES[1 - turn])
        sent, swap = drawn.split("\x1b[?2026h")
        assert f"i={new}," in sent and str(old) not in sent and "a=p" not in sent and "a=d" not in sent
        assert swap.index(f"a=p,i={new},p=1,c=20,r=6") < swap.index(f"a=d,d=I,i={old}") and swap.endswith("\x1b[?2026l")
    assert all(str(one) in terminal.cleared("kitty") for one in terminal.PICTURES)


def test_iterm_gets_a_jpeg(image):
    drawn = terminal.picture("iterm", image, 20, 6, (8, 16))
    data = base64.b64decode(re.search(r":([^:]*)\x07$", drawn)[1])
    assert "width=20;height=6" in drawn and f"size={len(data)}" in drawn
    assert np.abs(np.asarray(Image.open(io.BytesIO(data)), float) - np.asarray(image)).mean() < 3


def test_sixel_can_be_read_back(image):
    drawn = terminal.picture("sixel", image, 20, 6, (8, 16))
    wide, tall = map(int, re.search(r'"1;1;(\d+);(\d+)', drawn).groups())
    assert (wide, tall) == (160, 96)
    palette = {int(n): (int(r), int(g), int(b)) for n, r, g, b in re.findall(r"#(\d+);2;(\d+);(\d+);(\d+)", drawn)}
    out, x, top, colour, times = np.full((tall, wide, 3), -1.0), 0, 0, 0, ""
    for token in re.findall(r"#\d+(?:;[\d;]+)?|!\d+|[$\-?-~]", drawn[drawn.index("#"):-2]):
        if token[0] == "#":
            colour = int(token[1:].split(";")[0])
        elif token[0] == "!":
            times = token[1:]
        elif token == "$":
            x = 0
        elif token == "-":
            x, top = 0, top + 6
        else:
            n = int(times or 1)
            for bit in range(6):
                if ord(token) - 63 >> bit & 1:
                    out[top + bit, x:x + n] = np.array(palette[colour]) * 2.55
            x, times = x + n, ""
    assert out.min() >= 0
    small = lambda a: a.reshape(12, 8, 20, 8, 3).mean((1, 3))  # noqa: E731
    assert np.abs(small(out) - small(np.asarray(image, float))).max() < 20


def test_half_blocks_hold_two_pixels_each(image):
    strips = half_blocks(image)
    seen = np.zeros((96, 160, 3), int)
    for y, strip in enumerate(strips):
        x = 0
        for text, style, _ in strip:
            seen[2 * y, x:x + len(text)], seen[2 * y + 1, x:x + len(text)] = style.color.triplet, style.bgcolor.triplet
            x += len(text)
        assert x == 160
    assert len(strips) == 48 and np.abs(seen - np.asarray(image, int)).max() < 4


def test_a_scale_shows_its_figures(found):
    lines = scale_text("pressure", found.gas("pressure"), 60).plain.splitlines()
    assert lines[0] == "Pressure above outside air, kPa" and lines[1] == "█" * 60 and lines[2].split()[0] == "0" and lines[2].split()[-1] == "3,000"
    assert number(0.52, "%") == "52" and number(1234, "K") == "1,200"
