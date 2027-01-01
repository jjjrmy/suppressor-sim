"""A picture in a terminal: a real one where it can show them, and half blocks where it can't."""

import asyncio
import time
from functools import lru_cache

import numpy as np
from PIL import Image
from rich.color import Color
from rich.segment import Segment
from rich.style import Style
from textual.geometry import Offset, Region
from textual.message import Message
from textual.strip import Strip
from textual.widget import Widget

from ssim.tui import terminal

# Pixels of a picture at rest, and what a picture that moves may start with and go down to.
MOST_PX, MOVING_PX, LEAST_PX = 1_000_000, 300_000, 40_000
# A moving picture gets smaller when it takes longer than this, and a still one is drawn once nothing has moved for a while.
FRAME_S, REST_S = 0.07, 0.25


@lru_cache(maxsize=60_000)
def _style(top: int, bottom: int) -> Style:
    return Style(color=Color.from_rgb(top >> 16, top >> 8 & 255, top & 255), bgcolor=Color.from_rgb(bottom >> 16, bottom >> 8 & 255, bottom & 255))


def half_blocks(image: Image.Image) -> list[Strip]:
    """Two pixels in each character, one above the other"""
    # Steps of 4 are too small to see and leave far fewer styles to make.
    pixels = np.asarray(image, np.uint32) & 0xFC
    packed = pixels[..., 0] << 16 | pixels[..., 1] << 8 | pixels[..., 2]
    strips = []
    for top, bottom in zip(packed[::2], packed[1::2]):
        edges = [0, *(np.flatnonzero((np.diff(top.astype(int)) != 0) | (np.diff(bottom.astype(int)) != 0)) + 1).tolist(), len(top)]
        strips.append(Strip([Segment("▀" * (b - a), _style(t, u)) for a, b, t, u in zip(edges, edges[1:], top[edges[:-1]].tolist(), bottom[edges[:-1]].tolist())], len(top)))
    return strips


class Drawn(Widget):
    """Draws in a thread, always the newest state that was asked for. `make` says what."""

    pictures = terminal.PICTURES

    def __init__(self, **options) -> None:
        super().__init__(**options)
        self.problem = ""
        self.took_s = 0.0
        # Something of the screen's own, such as an open list, lies over it.
        self.covered = False
        self._strips: list[Strip] = []
        self._image: Image.Image | None = None
        self._moved = 0.0
        self._budget = MOVING_PX
        self._wanted = asyncio.Event()
        self._turn = 0
        self._place = Offset()

    @property
    def ready(self) -> bool:
        """There is something to draw"""
        return True

    def make(self, wide: int, tall: int, smooth: bool) -> Image.Image:
        raise NotImplementedError

    @property
    def kind(self) -> str:
        """A terminal's pictures hide what lies over them, so then it is drawn with characters."""
        return "blocks" if self.covered else self.app.terminal.kind

    def on_mount(self) -> None:
        self.run_worker(self._draw_all(), exclusive=True, group="draw")
        self.screen.screen_layout_refresh_signal.subscribe(self, self._laid_out)

    def ask(self, moved: bool = False) -> None:
        if moved:
            self._moved = time.monotonic()
        self._wanted.set()

    def _sizes(self, kind: str, moving: bool) -> tuple[int, int, bool]:
        """Pixels across and down, and whether to take the time for smooth edges"""
        columns, rows = self.size
        if kind == "blocks":
            times = 2 if moving else 3
            return columns * times, rows * 2 * times, not moving
        wide, tall = columns * self.app.terminal.cell[0], rows * self.app.terminal.cell[1]
        shrink = min(1.0, ((self._budget if moving else MOST_PX) / (wide * tall)) ** 0.5)
        return max(8, round(wide * shrink)), max(8, round(tall * shrink)), not moving

    def _make(self, kind: str, moving: bool, size) -> tuple[Image.Image, list[Strip] | str]:
        wide, tall, smooth = self._sizes(kind, moving)
        image = self.make(wide, tall, smooth)
        if kind == "blocks":
            image = image.reduce(wide // size.width)
            return image, half_blocks(image)
        return image, terminal.picture(kind, image, size.width, size.height, self.app.terminal.cell, self._turn, self.pictures)

    async def _draw_all(self) -> None:
        while True:
            await self._wanted.wait()
            self._wanted.clear()
            size, kind = self.size, self.kind
            if not self.ready or size.width < 4 or size.height < 2 or not self._on_top():
                continue
            moving, began = time.monotonic() - self._moved < REST_S, time.monotonic()
            try:
                image, drawn = await asyncio.to_thread(self._make, kind, moving, size)
            except (ValueError, OSError, KeyError, IndexError) as error:
                self.problem = f"Can't draw this moment: {error}"
                self.refresh()
                continue
            self.took_s, self.problem = time.monotonic() - began, ""
            if moving:
                self._budget = int(np.clip(self._budget * (0.7 if self.took_s > FRAME_S else 1.15 if self.took_s < FRAME_S / 2 else 1), LEAST_PX, MOST_PX))
                self.set_timer(REST_S, self._wanted.set)
            if size != self.size or kind != self.kind:
                self._wanted.set()
                continue
            self._image = image
            if isinstance(drawn, str):
                self._send(drawn)
            else:
                self._strips = drawn
                self.refresh()
            # Lets keys and the clock in between two pictures.
            await asyncio.sleep(0.005)

    def _on_top(self) -> bool:
        return self.app.screen is self.screen

    def _send(self, drawn: str) -> None:
        driver = self.app._driver
        if driver and self._on_top():
            driver.write(terminal.placed(drawn, self.region.x, self.region.y))
            self._turn = 1 - self._turn

    def _laid_out(self, _=None) -> None:
        """After anything on the screen opened, closed or moved"""
        seen = self.screen._compositor.visible_widgets
        here, room = seen.get(self, (Region(), Region()))
        around = {self, *self.ancestors}
        # A terminal's picture can't be cut off where a list that scrolls ends, so then characters take over too.
        covered = not here or not room.contains_region(here) or any(
            widget.visible and region.intersection(clip).overlaps(here) for widget, (region, clip) in seen.items() if widget not in around)
        moved, self._place = here.offset != self._place, here.offset
        if self.app.terminal.kind == "blocks":
            self.covered = covered
        elif covered != self.covered:
            if covered:
                self.clear()
            self._strips = []
            self.covered = covered
            self.again()
        elif moved and not covered:
            self.again()

    def clear(self) -> None:
        """Before something else goes on top"""
        if self.app._driver and (gone := terminal.cleared(self.kind, self.pictures)):
            self.app._driver.write(gone)

    def again(self) -> None:
        self.refresh()
        self.call_after_refresh(self.ask)

    def render_line(self, y: int) -> Strip:
        if self.problem or not self.ready:
            # Every part needs a style, or Textual fails on it when NO_COLOR is set.
            return Strip([Segment((self.problem if y == 0 else "")[:self.size.width].ljust(self.size.width), self.rich_style)], self.size.width)
        if self.kind == "blocks" and y < len(self._strips):
            return self._strips[y].adjust_cell_length(self.size.width, self.rich_style)
        return Strip.blank(self.size.width, self.rich_style)

    class Resized(Message):
        """It got another size"""

    def on_resize(self) -> None:
        self.again()
        self.post_message(self.Resized())
