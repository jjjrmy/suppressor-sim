"""What pictures this terminal can show, and how to send them: Kitty graphics, iTerm2 inline images, Sixel, or coloured half blocks."""

import base64
import io
import os
import re
import select
import sys
import time
import zlib
from dataclasses import dataclass

import numpy as np
from PIL import Image

# Best first. Blocks work wherever there is true colour.
KINDS = ("kitty", "iterm", "sixel", "blocks")
NAMES = {"kitty": "Kitty graphics", "iterm": "iTerm2 images", "sixel": "Sixel", "blocks": "half blocks"}
# Two pictures that take turns: one stays up while the next is sent, or it would blink. Any numbers will do.
PICTURES, CHART = (7411, 7412), (7413, 7414)

# A small Kitty picture to ask about, the cell size, the terminal's name, and last what every terminal answers.
KITTY = "\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\"
QUESTIONS = "\x1b[16t\x1b[>0q\x1b[c"
CHUNK = 4096
USUAL_CELL = (8, 17)


@dataclass(frozen=True)
class Terminal:
    kind: str = "blocks"
    # A character's width and height in pixels
    cell: tuple[int, int] = USUAL_CELL


def understood(answer: str, env: dict[str, str]) -> Terminal:
    """From the answers to QUESTIONS and the environment"""
    size = re.search(r"\x1b\[6;(\d+);(\d+)t", answer)
    cell = (int(size[2]), int(size[1])) if size and int(size[1]) and int(size[2]) else USUAL_CELL
    name = " ".join([*re.findall(r"\x1bP>\|(.*?)\x1b\\", answer, re.S), env.get("TERM_PROGRAM", ""), env.get("LC_TERMINAL", "")]).lower()
    # Attributes of the terminal: 4 is Sixel.
    attributes = re.search(r"\x1b\[\?([\d;]+)c", answer)
    # tmux passes on only what it knows itself, whatever terminal is around it.
    inside = bool(env.get("TMUX"))
    if not inside and ("iterm" in name or "wezterm" in name):
        return Terminal("iterm", cell)
    if "\x1b_Gi=31;OK" in answer:
        return Terminal("kitty", cell)
    if attributes and "4" in attributes[1].split(";")[1:]:
        return Terminal("sixel", cell)
    return Terminal("blocks", cell)


def ask(wait_s: float = 0.6) -> Terminal:
    """Ask the terminal itself. Has to come before anything else reads the keyboard."""
    try:
        import termios
        import tty

        there = sys.__stdin__.fileno()
        if not (sys.__stdin__.isatty() and sys.__stdout__.isatty()):
            return understood("", dict(os.environ))
        before = termios.tcgetattr(there)
    except (ImportError, OSError, ValueError, AttributeError):
        return understood("", dict(os.environ))
    answer, until = b"", time.monotonic() + wait_s
    try:
        tty.setcbreak(there, termios.TCSANOW)
        # Apple's Terminal prints the first one instead of taking it as a question.
        sys.__stdout__.write(QUESTIONS if os.environ.get("TERM_PROGRAM") == "Apple_Terminal" else KITTY + QUESTIONS)
        sys.__stdout__.flush()
        while (left := until - time.monotonic()) > 0 and not re.search(rb"\x1b\[\?[\d;]+c", answer):
            if select.select([there], [], [], left)[0]:
                answer += os.read(there, 1024)
    finally:
        # A late answer must not turn up as typing.
        termios.tcsetattr(there, termios.TCSAFLUSH, before)
    found = understood(answer.decode("latin-1"), dict(os.environ))
    if found.cell == USUAL_CELL:
        rows, columns, wide, tall = _window(there)
        if wide and tall and rows and columns:
            return Terminal(found.kind, (wide // columns, tall // rows))
    return found


def _window(there: int) -> tuple[int, int, int, int]:
    import fcntl
    import struct
    import termios

    try:
        return struct.unpack("4H", fcntl.ioctl(there, termios.TIOCGWINSZ, bytes(8)))
    except OSError:
        return 0, 0, 0, 0


# --- sending ----------------------------------------------------------------------------------------------------------

def picture(kind: str, image: Image.Image, columns: int, rows: int, cell: tuple[int, int], turn: int = 0, ids: tuple[int, int] = PICTURES) -> str:
    """The characters that draw a picture over this many cells from the cursor on. `turn` goes 0, 1, 0 ... with each one shown."""
    return _kitty(image, columns, rows, turn, ids) if kind == "kitty" else {"iterm": _iterm, "sixel": _sixel}[kind](image, columns, rows, cell)


def placed(drawn: str, x: int, y: int) -> str:
    """A picture's characters at a place on the screen, leaving the cursor where it was"""
    return f"\x1b7\x1b[{y + 1};{x + 1}H{drawn}\x1b8"


def cleared(kind: str, ids: tuple[int, ...] = PICTURES + CHART) -> str:
    """Takes a Kitty picture away. The others go when text is written over them."""
    return "".join(f"\x1b_Ga=d,d=I,i={one},q=2\x1b\\" for one in ids) if kind == "kitty" else ""


def _kitty(image: Image.Image, columns: int, rows: int, turn: int, ids: tuple[int, int]) -> str:
    data = base64.b64encode(zlib.compress(image.tobytes(), 1)).decode()
    parts = [data[i:i + CHUNK] for i in range(0, len(data), CHUNK)]
    new, old = ids[turn], ids[1 - turn]
    head = f"a=t,f=24,o=z,s={image.width},v={image.height},i={new},q=2"
    sent = "".join(f"\x1b_G{head + ',' if n == 0 else ''}m={int(n < len(parts) - 1)}{',q=2' if n else ''};{part}\x1b\\" for n, part in enumerate(parts))
    # The terminal shows what is between these two marks all at once.
    return f"{sent}\x1b[?2026h\x1b_Ga=p,i={new},p=1,c={columns},r={rows},C=1,q=2\x1b\\\x1b_Ga=d,d=I,i={old},q=2\x1b\\\x1b[?2026l"


def _iterm(image: Image.Image, columns: int, rows: int, cell: tuple[int, int]) -> str:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90, subsampling=0)
    return f"\x1b]1337;File=inline=1;size={out.tell()};width={columns};height={rows};preserveAspectRatio=0;doNotMoveCursor=1:{base64.b64encode(out.getvalue()).decode()}\x07"


# Each colour channel in this many steps, which makes 216 colours.
STEPS = 6


def _sixel(image: Image.Image, columns: int, rows: int, cell: tuple[int, int]) -> str:
    """Sixel has no scaling of its own, so the picture is first made as large as its cells."""
    size = columns * cell[0], rows * cell[1] // 6 * 6
    if image.size != size:
        image = image.resize(size, Image.Resampling.NEAREST)
    pixels = np.asarray(image, np.uint16)
    tall, wide = pixels.shape[:2]
    # A 4 x 4 pattern of small offsets hides the steps between so few colours.
    pattern = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) * 255 // 16
    level = (pixels * (STEPS - 1) + np.tile(pattern, (tall // 4 + 1, wide // 4 + 1))[:tall, :wide, None]) // 255
    code = (level[..., 0] * STEPS + level[..., 1]) * STEPS + level[..., 2]
    palette = "".join(f"#{n};2;{n // 36 * 20};{n // 6 % 6 * 20};{n % 6 * 20}" for n in range(STEPS**3))
    out = [f"\x1bP0;1q\"1;1;{wide};{tall}{palette}"]
    bits = (1 << np.arange(6))[:, None]
    for top in range(0, tall, 6):
        band = code[top:top + 6]
        used = np.flatnonzero(np.bincount(band.ravel(), minlength=STEPS**3))
        rank = np.zeros(STEPS**3, int)
        rank[used] = np.arange(len(used))
        # For each colour in the band, which of its six rows are set in each column.
        sets = np.zeros((len(used), wide), np.uint8)
        np.add.at(sets, (rank[band], np.arange(wide)[None]), bits.astype(np.uint8))
        for n, row in zip(used, sets):
            last = np.flatnonzero(row)[-1] + 1
            out.append(f"#{n}{_runs(row[:last])}$")
        out.append("-")
    return "".join(out) + "\x1b\\"


def _runs(row: np.ndarray) -> str:
    edges = np.flatnonzero(np.diff(row)) + 1
    starts = [0, *edges.tolist()]
    counts = np.diff([*starts, len(row)]).tolist()
    return "".join(f"!{n}{chr(63 + v)}" if n > 3 else chr(63 + v) * n for n, v in zip(counts, row[starts].tolist()))
