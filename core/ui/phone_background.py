"""Frozen pause background. Matches phone-period.html preset 5 at 640×480."""
import numpy as np
import pygame as pg

from core.ui.classic import CLASSIC_SIZE

try:
    import cv2
except (ImportError, OSError):
    cv2 = None


FAR_SHIFT = 4
BRIGHTNESS = 25
GLOW = 30
_BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])
_THRESHOLDS = np.tile((_BAYER + .5) / 16, (120, 160)).astype(np.float32)
_MESH = np.tile([[.84, 1.16], [1.16, .84]], (240, 320)).astype(np.float32)


def _average(image, radius):
    # Round after each axis, replicating edge pixels.
    width = 2 * radius + 1
    if cv2 is not None:
        row = cv2.blur(image, (width, 1), borderType=cv2.BORDER_REPLICATE)
        return cv2.blur(row, (1, width), borderType=cv2.BORDER_REPLICATE)
    for axis in (1, 0):
        padding = [(0, 0)] * image.ndim
        padding[axis] = (radius + 1, radius)
        sums = np.pad(image, padding, mode="edge").cumsum(axis=axis, dtype=np.int32)
        rows = np.moveaxis(sums, axis, 0)
        mean = (rows[width:] - rows[:-width] + radius) // width
        image = np.moveaxis(mean.astype(np.uint8), 0, axis)
    return image


def _cross(rgb, d):
    # Center exposure at half strength plus four 1/8-strength copies.
    p = np.pad(rgb, ((d, d), (d, d), (0, 0)), mode="edge")
    total = rgb.astype(np.uint16) * 4
    total += p[d:-d, :-2*d]
    total += p[d:-d, 2*d:]
    total += p[:-2*d, d:-d]
    total += p[2*d:, d:-d]
    return np.rint(total * np.float32(.125))


def _depth(characters, background):
    if characters is not None:
        alpha = pg.surfarray.array_alpha(pg.transform.scale(characters, CLASSIC_SIZE)).T
        return 1 - _average(alpha, 2).astype(np.float32) / 255
    # The foreground below the horizon stays closer. The classroom window
    # looks through to the distance even at the right of the nearest desks.
    y = np.arange(480, dtype=np.float32)[:, None]
    depth = np.clip((410 - y) / 225, 0, 1)
    if str(background).split('.')[0] == 'classroomBack':
        x = np.arange(640, dtype=np.float32)
        window = np.clip((x - 425) / 60, 0, 1) * np.clip((290 - y) / 90, 0, 1)
        depth = np.maximum(depth, window)
    return depth


def _skin_reference(rgb, samples):
    if not samples:
        return rgb
    light = rgb.copy()
    for rect, bare, tinted in samples:
        x, y = rect.x * 4 // 9, rect.y * 4 // 9
        w, h = rect.w * 4 // 9, rect.h * 4 // 9
        if not w or not h:
            continue

        def sample(surface):
            if cv2 is None:
                return pg.surfarray.array3d(pg.transform.smoothscale(surface, (w, h))).transpose(1, 0, 2)
            # Match CharacterLayer.present, including the premultiplied alpha
            # and four-channel rounding at the intermediate 960p resolution.
            rgba = np.frombuffer(pg.image.tobytes(surface, "RGBA"), np.uint8)
            premul = cv2.cvtColor(rgba.reshape(rect.h, rect.w, 4), cv2.COLOR_RGBA2mRGBA)
            large = cv2.resize(premul, (w*2, h*2), interpolation=cv2.INTER_AREA)
            return cv2.resize(large, (w, h), interpolation=cv2.INTER_AREA)[:, :, :3]

        patch = light[y:y+h, x:x+w]
        if patch.shape[:2] != (h, w):
            continue
        after = sample(tinted)
        before = sample(bare)
        visible = np.all(np.abs(rgb[y:y+h, x:x+w].astype(np.int16) - after) <= 2, axis=2)
        changed = visible & np.any(before != after, axis=2)
        patch[changed] = before[changed]
    return light


def _highlights(rgb, samples):
    # The light threshold is evaluated before cheek colour, but the colour
    # of the scattered light still comes from the final, blushed portrait.
    light = _skin_reference(rgb, samples)
    luma = (light.astype(np.uint16) @ np.array([77, 150, 29], np.uint16)) >> 8
    weights = ((luma >= 188).astype(np.float32) + (luma >= 224)) * .5
    return _average(np.rint(rgb * weights[..., None]).astype(np.uint8), 2)


def pause_background(scene, characters=None, skin_samples=(), background=None):
    rgb = np.ascontiguousarray(pg.surfarray.array3d(scene).transpose(1, 0, 2))
    near = _cross(rgb, 2)
    far = _average(_cross(rgb, FAR_SHIFT).astype(np.uint8), 1)
    mix = np.rint(near + (far - near) * _depth(characters, background)[..., None])
    shifted = np.pad(mix, ((2, 0), (3, 0), (0, 0)), mode="edge")[:-2, :-3]
    exposed = np.rint((74 * mix + 26 * shifted) / 100)
    highlights = _highlights(rgb, skin_samples).astype(np.float32)
    dim = np.rint((exposed * BRIGHTNESS + highlights * GLOW) / 100)
    levels = np.floor(dim / 17 + _THRESHOLDS[..., None])
    pixels = np.rint(levels * 17 * _MESH[..., None]).astype(np.uint8)
    return pg.surfarray.make_surface(pixels.transpose(1, 0, 2))
