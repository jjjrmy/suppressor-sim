"""Draws a scene as a picture, with numpy and Pillow only.

The can is cut along the bore and the half toward the camera is left out. So everything solid lies behind the cut, and only the
bullet stands out in front of it: metal first, then the gas on the cut, the cut metal, and the bullet on top.
"""

from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from ssim.tui.scene import AIR_DENSITY, AIR_K, FIELDS, Scene

PARTICLES = "particles"
# Top of the particles' speed scale, m/s.
PARTICLE_TOP = 900
BARREL_MM = 40
# The gas fades out over this much before the saved part of it ends, or the end would look like something in front of it.
FADE_MM = 14
MASK_PX_PER_MM = 8
PAPER = (np.array([24, 27, 33]), np.array([12, 14, 18]))
CAN, BARREL, BRASS = (np.array(c, float) for c in ((138, 146, 158), (104, 108, 116), (214, 158, 84)))
CAN_CUT, BARREL_CUT = (206, 211, 218), (150, 154, 162)
LIGHT = np.array([-0.35, 0.62, 0.70]) / np.linalg.norm([-0.35, 0.62, 0.70])

# Deep blue, blue, cyan, green, yellow, orange, red: cold or low to hot or high.
RAINBOW = [(0, (50, 54, 158)), (0.12, (52, 92, 214)), (0.28, (44, 176, 240)), (0.43, (52, 222, 158)), (0.57, (158, 236, 72)),
           (0.70, (244, 212, 50)), (0.83, (250, 130, 36)), (0.94, (214, 48, 24)), (1, (132, 14, 20))]
GRAY = [(0, (20, 22, 26)), (1, (250, 250, 250))]


def ramp(field: str, x) -> np.ndarray:
    """A field's colours at x, 0 to 1, as [..., 3]"""
    stops = GRAY if field == "schlieren" else RAINBOW
    return np.stack([np.interp(x, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)], -1)


@lru_cache(maxsize=32)
def _lookup(field: str, still: float) -> tuple[list[int], list[int]]:
    """A palette, and how much each code covers. Gas like the still air outside is clear, so the can shows through it."""
    x = np.maximum(np.arange(256) - 1, 0) / 254
    away = np.clip(np.abs(x - still) / (0.3 if field == "schlieren" else 0.10), 0, 1)
    cover = np.round(235 * away * away * (3 - 2 * away)).astype(int)
    cover[0] = 0
    return ramp(field, x).round().astype(int).ravel().tolist(), cover.tolist()


# How much gas of each share covers at least inside the can. Otherwise gas at the pressure outside would look like a hole.
REACHED = np.round(235 * np.clip((np.arange(256) - 1) / 254 / 0.3, 0, 1)).astype(int).tolist()


@dataclass(frozen=True)
class View:
    """Where it is seen from. Turning is in degrees, zoom 1 fits it all, and the shift is in mm along and across the picture."""
    yaw: float = 22.0
    pitch: float = 15.0
    zoom: float = 1.0
    along: float = 0.0
    up: float = 0.0

    def turned(self, yaw: float, pitch: float) -> "View":
        return replace(self, yaw=(self.yaw + yaw + 180) % 360 - 180, pitch=float(np.clip(self.pitch + pitch, -80, 80)))

    def zoomed(self, by: float) -> "View":
        return replace(self, zoom=float(np.clip(self.zoom * by, 0.5, 12)))

    def moved(self, along: float, up: float) -> "View":
        return replace(self, along=self.along + along, up=self.up + up)


class Camera:
    def __init__(self, scene: Scene, view: View, width: int, height: int) -> None:
        yaw, pitch = np.radians(view.yaw), np.radians(view.pitch)
        self.back = np.array([np.sin(pitch), np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw)])
        right = np.cross([1, 0, 0], self.back)
        self.right = right / np.linalg.norm(right)
        self.up = np.cross(self.back, self.right)
        low, high = scene.rear - BARREL_MM * 0.4, scene.front + 32
        span, tall = high - low, 3.4 * scene.radius
        self.px_per_mm = view.zoom * min(width / span, height / tall)
        self.target = np.array([0, 0, (low + high) / 2]) + self.right * view.along + self.up * view.up
        self.away = 3.2 * span
        self.focal, self.width, self.height = self.px_per_mm * self.away, width, height
        # The cut faces the camera whichever side it is on.
        self.side = 1 if self.back[1] >= 0 else -1

    def project(self, points: np.ndarray, scale: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Pixels across and down, and 1 / depth"""
        v = points - self.target
        near = 1 / np.maximum(self.away - v @ self.back, 1e-3)
        return scale * (self.width / 2 + self.focal * (v @ self.right) * near), scale * (self.height / 2 - self.focal * (v @ self.up) * near), near

    def from_cut(self, x0: float, z0: float, h: float) -> tuple | None:
        """What Pillow needs to draw a grid on the cut in perspective, or None when the cut is seen edge-on"""
        if abs(self.back[1]) < 0.04:
            return None
        x, z = np.array([h, 0, 0]), np.array([0, 0, h])
        corner = np.array([x0, 0, z0]) - self.target
        depth = np.array([-z @ self.back, -x @ self.back, self.away - corner @ self.back])
        across = np.array([z @ self.right, x @ self.right, corner @ self.right]) * self.focal + self.width / 2 * depth
        down = -np.array([z @ self.up, x @ self.up, corner @ self.up]) * self.focal + self.height / 2 * depth
        back = np.linalg.inv(np.stack([across, down, depth]))
        back = back / back[2, 2]
        return tuple(back.ravel()[:8])


# --- solids -----------------------------------------------------------------------------------------------------------

def clip(tris: np.ndarray, axis: int, at: float, sign: int) -> np.ndarray:
    """The part of a mesh where sign * (coordinate - at) is above 0. Turns no triangle around."""
    d = (tris[:, :, axis] - at) * sign
    inside = d >= 0
    count = inside.sum(1)
    parts = [tris[count == 3]]
    for n in (1, 2):
        some = count == n
        if not some.any():
            continue
        # The corner that is alone on its side goes first.
        first = np.argmax(inside[some] == (n == 1), 1)
        order = (first[:, None] + np.arange(3)) % 3
        t, e = np.take_along_axis(tris[some], order[:, :, None], 1), np.take_along_axis(d[some], order, 1)
        cut = [t[:, 0] + (t[:, k] - t[:, 0]) * (e[:, 0] / (e[:, 0] - e[:, k]))[:, None] for k in (1, 2)]
        if n == 1:
            parts.append(np.stack([t[:, 0], *cut], 1))
        else:
            parts += [np.stack([cut[0], t[:, 1], t[:, 2]], 1), np.stack([cut[0], t[:, 2], cut[1]], 1)]
    return np.concatenate(parts)


def raster(sx: np.ndarray, sy: np.ndarray, near: np.ndarray, width: int, height: int) -> np.ndarray:
    """The number of the nearest triangle at each pixel, or -1. Only triangles that face the camera are drawn."""
    shown = np.full(width * height, -1, np.int32)
    area = (sx[:, 1] - sx[:, 0]) * (sy[:, 2] - sy[:, 0]) - (sx[:, 2] - sx[:, 0]) * (sy[:, 1] - sy[:, 0])
    inside = (sx.max(1) > 0) & (sx.min(1) < width) & (sy.max(1) > 0) & (sy.min(1) < height)
    which = np.flatnonzero((area < -1e-9) & inside)
    if not len(which):
        return shown.reshape(height, width)
    sx, sy, near, area = sx[which], sy[which], near[which], area[which]
    top = np.clip(np.ceil(sy.min(1) - 0.5), 0, height).astype(int)
    rows = np.maximum(np.clip(np.ceil(sy.max(1) - 0.5), 0, height).astype(int) - top, 0)
    t = np.repeat(np.arange(len(which)), rows)
    y = top[t] + np.arange(len(t)) - np.repeat(np.cumsum(rows) - rows, rows)
    # Where each row of pixels enters and leaves each triangle.
    left, right = np.full(len(t), np.inf), np.full(len(t), -np.inf)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        ya, yb = sy[t, a], sy[t, b]
        crossed = (ya <= y + 0.5) != (yb <= y + 0.5)
        x = sx[t, a] + (sx[t, b] - sx[t, a]) * (y + 0.5 - ya) / np.where(crossed, yb - ya, 1)
        left, right = np.where(crossed, np.minimum(left, x), left), np.where(crossed, np.maximum(right, x), right)
    some = right > left
    t, y, left, right = t[some], y[some], left[some], right[some]
    start = np.clip(np.ceil(left - 0.5), 0, width).astype(int)
    count = np.maximum(np.clip(np.ceil(right - 0.5), 0, width).astype(int) - start, 0)
    # 1 / depth is flat across a triangle on the screen.
    dx = ((near[:, 1] - near[:, 0]) * (sy[:, 2] - sy[:, 0]) - (near[:, 2] - near[:, 0]) * (sy[:, 1] - sy[:, 0])) / area
    dy = ((near[:, 2] - near[:, 0]) * (sx[:, 1] - sx[:, 0]) - (near[:, 1] - near[:, 0]) * (sx[:, 2] - sx[:, 0])) / area
    first = near[t, 0] + dx[t] * (start + 0.5 - sx[t, 0]) + dy[t] * (y + 0.5 - sy[t, 0])
    step = np.arange(int(count.sum())) - np.repeat(np.cumsum(count) - count, count)
    place = np.repeat(y * width + start, count) + step
    depth = (np.repeat(first, count) + np.repeat(dx[t], count) * step).astype(np.float32)
    front = np.zeros(width * height, np.float32)
    np.maximum.at(front, place, depth)
    wins = depth == front[place]
    shown[place[wins]] = np.repeat(which[t], count)[wins]
    return shown.reshape(height, width)


def _normals(tris: np.ndarray) -> np.ndarray:
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    return normal / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]


def _shade(normal: np.ndarray, colour: np.ndarray, camera: Camera) -> np.ndarray:
    seen = np.stack([normal @ camera.right, normal @ camera.up, normal @ camera.back], 1)
    lit = np.clip(seen @ LIGHT, 0, 1)
    shine = np.clip(seen @ ((LIGHT + [0, 0, 1]) / np.linalg.norm(LIGHT + [0, 0, 1])), 0, 1) ** 24
    return np.clip(colour * (0.24 + 0.72 * lit)[:, None] + 60 * shine[:, None], 0, 255).astype(np.uint16)


def turned_part(outline: np.ndarray, sides: int = 40) -> np.ndarray:
    """Triangles of a body of revolution along z, facing out"""
    angle = np.linspace(0, 2 * np.pi, sides + 1)
    ring = np.stack([np.cos(angle), np.sin(angle)], 1)
    points = np.stack([np.column_stack([r * ring, np.full(sides + 1, z)]) for z, r in outline])
    a, b, c, d = points[:-1, :-1], points[:-1, 1:], points[1:, 1:], points[1:, :-1]
    return np.concatenate([np.stack([a, b, c], 2).reshape(-1, 3, 3), np.stack([a, c, d], 2).reshape(-1, 3, 3)])


def _mask(loops: list, scene: Scene) -> tuple[Image.Image, float, float]:
    """Where the cut goes through metal, white on black, and its corner in mm"""
    side, low = scene.radius + 2, min(scene.rear, scene.muzzle) - BARREL_MM
    high = max(scene.front, scene.muzzle) + 2
    size = int((high - low) * MASK_PX_PER_MM), int(2 * side * MASK_PX_PER_MM)
    found = Image.new("1", size)
    for loop in loops:
        at = np.array(loop, float).reshape(-1, 2)
        one = Image.new("1", size)
        ImageDraw.Draw(one).polygon([((z - low) * MASK_PX_PER_MM, (x + side) * MASK_PX_PER_MM) for x, z in at], fill=1)
        # A loop inside another is a hole.
        found = ImageChops.logical_xor(found, one)
    return found.convert("L"), -side, low


def _filled(codes: np.ndarray) -> Image.Image:
    """Cells of metal beside gas take a neighbour's code, so smoothing and coarse cells leave no gap along the walls."""
    most = codes
    # The largest of the 5 x 5 around each, one way after the other. Pillow's own filter takes ten times as long.
    for axis in (0, 1):
        wide = np.pad(most, [(2, 2) if n == axis else (0, 0) for n in (0, 1)])
        most = np.maximum.reduce([wide[k:k + codes.shape[0]] if axis == 0 else wide[:, k:k + codes.shape[1]] for k in range(5)])
    return Image.fromarray(np.where(codes == 0, most, codes))


# --- pictures ---------------------------------------------------------------------------------------------------------

def _edges(layer, size: tuple[int, int]) -> Image.Image:
    """Clear at the ends of a grid and full from FADE_MM on. `size` is along and across."""
    along, across = (np.clip((np.minimum(np.arange(n), np.arange(n)[::-1]) + 0.5) * layer.h / FADE_MM, 0, 1) for n in size)
    share = across[:, None] * along
    return Image.fromarray(np.round(255 * share * share * (3 - 2 * share)).astype(np.uint8))


class Renderer:
    """Keeps what only changes with the camera, so playing draws just the gas and the bullet."""

    def __init__(self, scene: Scene) -> None:
        self.scene = scene
        back = min(scene.rear, scene.muzzle) - BARREL_MM
        barrel = clip(scene.barrel, 2, back, 1)
        parts = [(barrel, BARREL)] + ([(scene.can, CAN)] if scene.can is not None else [])
        self.halves = {}
        for side in (1, -1):
            kept = [clip(tris, 1, 0.0, -side) for tris, _ in parts]
            tris = np.concatenate(kept)
            self.halves[side] = tris, _normals(tris), np.concatenate([np.broadcast_to(colour, (len(k), 3)) for k, (_, colour) in zip(kept, parts)])
        self.masks = [(*_mask(scene.can_loops, scene), CAN_CUT), (*_mask(scene.barrel_loops, scene), BARREL_CUT)]
        self.bullet = turned_part(scene.outline) if scene.outline is not None and scene.bullet is not None else None
        self._key = self._still = self._metal = self._camera = None
        self._faded: dict[tuple, Image.Image] = {}

    def _metal_on(self, picture: np.ndarray, camera: Camera, scale: int) -> np.ndarray:
        """The half behind the cut, drawn `scale` times as large and shrunk again for smooth edges"""
        tris, normals, colours = self.halves[camera.side]
        colours = _shade(normals, colours, camera)
        sx, sy, near = camera.project(tris, scale)
        shown = raster(sx, sy, near, camera.width * scale, camera.height * scale)
        large = np.where(shown[..., None] >= 0, colours[shown], np.repeat(np.repeat(picture, scale, 0), scale, 1)).astype(np.uint16)
        return large if scale == 1 else large.reshape(camera.height, scale, camera.width, scale, 3).sum((1, 3), dtype=np.uint16) // scale**2

    def _prepare(self, view: View, width: int, height: int, smooth: bool) -> Camera:
        key = (view, width, height, smooth)
        if key != self._key:
            camera = Camera(self.scene, view, width, height)
            shade = np.linspace(0, 1, height)[:, None, None]
            paper = np.broadcast_to(PAPER[0] * (1 - shade) + PAPER[1] * shade, (height, width, 3)).astype(np.uint16)
            self._still = Image.fromarray(self._metal_on(paper, camera, 2 if smooth else 1).astype(np.uint8))
            self._metal = []
            for mask, x0, z0, colour in self.masks:
                # Shrunk to about the size on screen first, or thin walls would flicker.
                shrink = max(1, int(MASK_PX_PER_MM / camera.px_per_mm))
                how = camera.from_cut(x0, z0, shrink / MASK_PX_PER_MM)
                if how:
                    small = mask.reduce(shrink) if shrink > 1 else mask
                    self._metal.append((small.transform((width, height), Image.Transform.PERSPECTIVE, how, Image.Resampling.BILINEAR), colour))
            self._key, self._camera = key, camera
            self._faded.clear()
        return self._camera

    def moment(self, ms: float, field: str) -> float:
        """The time that is drawn: gas is only known at the saved frames, and the bullet has to fit it."""
        if field == PARTICLES:
            return ms
        layer = self.scene.gas(field).layers[-1]
        return float(layer.times[layer.at(ms)])

    def draw(self, view: View, ms: float, field: str, width: int, height: int, smooth: bool = True) -> Image.Image:
        """`smooth` takes longer and is for when nothing moves."""
        camera, ms = self._prepare(view, width, height, smooth), self.moment(ms, field)
        picture = self._still.copy()
        if field != PARTICLES:
            self._gas(picture, camera, ms, field)
        for cover, colour in reversed(self._metal):
            picture.paste(colour, mask=cover)
        self._bullet(picture, camera, ms)
        return self._particles(picture, camera, ms) if field == PARTICLES else picture

    def _gas(self, picture: Image.Image, camera: Camera, ms: float, field: str) -> None:
        gas, size, seen = self.scene.gas(field), (camera.width, camera.height), None
        fills = field in ("pressure", "temperature", "density", "mach", "speed") and "gas" in self.scene.fields
        least = Image.new("L", size)
        for n, layer in enumerate(gas.layers):
            how = camera.from_cut(layer.x0, layer.z0, layer.h)
            if how is None:
                return
            codes = _filled(layer.frame(layer.at(ms)))
            now = codes.transform(size, Image.Transform.PERSPECTIVE, how, Image.Resampling.BILINEAR)
            if seen is None:
                seen = now
            else:
                seen.paste(now, mask=Image.new("L", codes.size, 255).transform(size, Image.Transform.PERSPECTIVE, how))
            if fills:
                inside = self._inside(self.scene.gas("gas").layers[n], ms)
                least = ImageChops.lighter(least, inside.transform(size, Image.Transform.PERSPECTIVE, how, Image.Resampling.BILINEAR))
        still = {"temperature": AIR_K, "density": AIR_DENSITY}.get(field, 0.0)
        colours, cover = _lookup(field, round(float(gas.scale.place(still)), 4))
        cover = ImageChops.lighter(ImageChops.multiply(seen.point(cover), self._fade(gas.layers, camera)), least)
        seen.putpalette(colours)
        picture.paste(seen.convert("RGB"), mask=cover)

    def _fade(self, layers: list, camera: Camera) -> Image.Image:
        """Where there is gas to show on the picture, soft at its ends but not where one grid goes on in another"""
        key = tuple((layer.x0, layer.z0, layer.h) for layer in layers)
        if key not in self._faded:
            found = Image.new("L", (camera.width, camera.height))
            for layer in layers:
                across, along = layer.frame(0).shape
                how = camera.from_cut(layer.x0, layer.z0, layer.h)
                found = ImageChops.lighter(found, _edges(layer, (along, across)).transform(found.size, Image.Transform.PERSPECTIVE, how, Image.Resampling.BILINEAR))
            self._faded[key] = found
        return self._faded[key]

    def _inside(self, layer, ms: float) -> Image.Image:
        """How much the gas that has reached each place in the can and barrel covers at least"""
        codes = _filled(layer.frame(layer.at(ms))).point(REACHED)
        found = Image.new("L", codes.size)
        side, rear, front = self.scene.radius, min(self.scene.rear, self.scene.muzzle) - BARREL_MM, max(self.scene.front, self.scene.muzzle)
        if self.scene.framed_as:
            # A bare muzzle has the can's frame, but no can around the gas.
            side, front = float(np.hypot(self.scene.barrel[..., 0], self.scene.barrel[..., 1]).max()), self.scene.muzzle
        box = [round((v - low) / layer.h) for v, low in ((rear, layer.z0), (-side, layer.x0), (front, layer.z0), (side, layer.x0))]
        box = [min(max(v, 0), most) for v, most in zip(box, codes.size * 2)]
        if box[0] < box[2] and box[1] < box[3]:
            found.paste(codes.crop(box), box[:2])
        return found

    def _bullet(self, picture: Image.Image, camera: Camera, ms: float) -> None:
        base = self.scene.base(ms)
        if self.bullet is None or base is None:
            return
        tris = self.bullet + [0, 0, base]
        sx, sy, near = camera.project(tris)
        low = np.floor([sy.min(), sx.min()]).astype(int).clip(0, [camera.height, camera.width])
        high = (np.ceil([sy.max(), sx.max()]).astype(int) + 1).clip(0, [camera.height, camera.width])
        tall, wide = high - low
        if tall <= 0 or wide <= 0:
            return
        shown = raster((sx - low[1]) * 2, (sy - low[0]) * 2, near, wide * 2, tall * 2)
        colours = np.concatenate([_shade(_normals(tris), BRASS, camera), np.zeros((1, 3), np.uint16)])
        cover = (shown >= 0).reshape(tall, 2, wide, 2).sum((1, 3))
        drawn = colours[shown].reshape(tall, 2, wide, 2, 3).sum((1, 3)) // np.maximum(cover, 1)[..., None]
        picture.paste(Image.fromarray(drawn.astype(np.uint8)), (int(low[1]), int(low[0])), Image.fromarray((cover * 255 // 4).astype(np.uint8)))

    def _particles(self, image: Image.Image, camera: Camera, ms: float) -> Image.Image:
        if self.scene.paths is None:
            return image
        picture = np.array(image)
        # A short tail shows which way each one goes.
        size = max(1, round(camera.px_per_mm * 0.7))
        for back, strength in ((0.012, 0.35), (0.006, 0.6), (0.0, 1.0)):
            at, speed = self.scene.paths.at(ms - back)
            keep = at[:, 1] * camera.side <= 0.5
            sx, sy, _ = camera.project(at[keep])
            colour = ramp(PARTICLES, np.clip(speed[keep] / PARTICLE_TOP, 0.15, 0.95))
            x, y = np.round(sx).astype(int), np.round(sy).astype(int)
            for i in range(size):
                for j in range(size):
                    on = (x + i >= 0) & (x + i < camera.width) & (y + j >= 0) & (y + j < camera.height)
                    there = picture[y[on] + j, x[on] + i]
                    picture[y[on] + j, x[on] + i] = (colour[on] * strength + there * (1 - strength)).astype(np.uint8)
        return Image.fromarray(picture)


def label(field: str) -> str:
    return "Gas particles" if field == PARTICLES else FIELDS[field][0]
