"""Project the live desktop onto the VALUESTAR's photographed CRT."""

from functools import lru_cache

import cv2
import numpy as np
import pygame as pg

from menu.omoide import GLASS

# The glass extends beyond the scanned raster. Its optical centre is above
# the centre of the photograph because the power switches are in the shot.
FACE = pg.Rect(88, 9, 464, 348)


def _source(x, y):
    """Inverse of the shallow barrel distortion, in desktop coordinates."""
    cx, cy = GLASS.centerx - 0.5, GLASS.centery - 0.5
    u, v = (x - cx) / (GLASS.w / 2), (y - cy) / (GLASS.h / 2)
    return (
        cx + (x - cx) * (1.023 + 0.015 * v * v + 0.004 * u * u),
        cy + (y - cy) * (1.023 + 0.015 * u * u + 0.004 * v * v),
    )


def desktop_point(point):
    """Share the lens model with hit testing, excluding the physical controls."""
    if not GLASS.collidepoint(point):
        return point
    x, y = _source(*point)
    return round(x), round(y)


def _rgb(surface):
    return pg.surfarray.array3d(surface).transpose(1, 0, 2).astype(np.float32)


class Tube:
    def __init__(self, dark, lit):
        off, on = _rgb(dark), _rgb(lit)
        # The lit photo supplies the housing, pilot light and reflected light.
        # Replace only its white calibration field, retaining the dark glass.
        area = np.s_[FACE.top : FACE.bottom, FACE.left : FACE.right]
        glass = off[area]
        white = on[area]
        y, x = np.mgrid[FACE.top : FACE.bottom, FACE.left : FACE.right].astype(np.float32)
        # The gasket has a 10 mm corner radius, about 16 px in the close-up.
        # Clip the entire glass layer, including its black margin and reflection.
        radius = 16
        dx = np.maximum(0, abs(x + 0.5 - FACE.centerx) - (FACE.w / 2 - radius))
        dy = np.maximum(0, abs(y + 0.5 - FACE.centery) - (FACE.h / 2 - radius))
        self.aperture = np.clip(radius + 0.5 - np.hypot(dx, dy), 0, 1)[:, :, None]
        sx, sy = _source(x, y)
        self.map = cv2.convertMaps(sx - GLASS.x, sy - GLASS.y, cv2.CV_16SC2)
        u = (sx - GLASS.centerx + 0.5) / (GLASS.w / 2)
        v = (sy - GLASS.centery + 0.5) / (GLASS.h / 2)
        edge_x = np.maximum(0, (np.abs(u) - 1) * GLASS.w / 2 + 6)
        edge_y = np.maximum(0, (np.abs(v) - 1) * GLASS.h / 2 + 6)
        corners = np.clip(6.5 - np.hypot(edge_x, edge_y), 0, 1)
        # A white field rolls off towards the edges of the tube. Use a smooth
        # reference so palette noise from the photo never breaks tiny glyphs.
        reference = cv2.GaussianBlur(white, (0, 0), 2)
        reference = 0.52 * reference + 0.48 * reference.mean(axis=2, keepdims=True)
        falloff = 1.035 - 0.123 * (u * u + v * v)
        self.transfer = (reference / 222) * (corners * falloff)[:, :, None]
        self.reflection = glass * 0.47 + 5
        self.grain = (glass - cv2.GaussianBlur(glass, (5, 5), 1)) * 0.48
        self.base = on.copy()
        self.area = area

    def expose(self, desktop):
        # Apply the screen emission beneath the reflection and leave a dark
        # border around it. The output stage alone handles the RCA signal.
        pixels = cv2.remap(_rgb(desktop), *self.map, cv2.INTER_CUBIC)
        light = pixels * self.transfer
        bloom = cv2.GaussianBlur(light, (0, 0), 3)
        visible = light * 0.925 + bloom * 0.10
        reflected = self.reflection * (1 - np.minimum(visible / 310, 0.85))
        frame = self.base.copy()
        glass = visible + reflected + self.grain
        frame[self.area] += self.aperture * (glass - frame[self.area])
        return pg.surfarray.make_surface(np.clip(frame, 0, 255).astype(np.uint8).transpose(1, 0, 2))


@lru_cache(maxsize=1)
def tube(dark, lit):
    return Tube(dark, lit)
