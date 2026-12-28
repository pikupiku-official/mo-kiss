"""Photographic F501i pause screen, composited before the game's RCA pass."""
from functools import lru_cache
from pathlib import Path

import numpy as np
import pygame as pg

from core.path_utils import get_project_root
from core.ui.classic import CLASSIC_SIZE, ClassicCanvas, INK, PAPER
from core.ui.option_overlay import OptionImageOverlay
from core.ui.phone_background import pause_background
from core.ui.pixel_text import PixelText

# Keep the two side views. The original photography runs at 120 ms per pose.
RISE = ("rise2", "rise3")
FRAME_MS = 120
PRESS_MS = 160
DIRECTIONS = {-2: "up", 2: "down", -1: "left", 1: "right"}
# 8 x 6 full-width characters in the 112 x 84 content area.
# The two additional indicator rows are estimated from the M+ photograph.
LCD = (112, 112)
ITEMS = {1: "ゲーム再開", 3: "セーブ", 4: "ロード", 2: "メインに戻る", 6: "設定"}
QUADS = {
    "rise2": ((413.7526,398.2414),(452.0556,380.961),(479.0094,447.5731),(439.8794,463.1696)),
    "rise3": ((309.8405,267.3215),(375.6186,246.4344),(394.4866,324.0851),(328.0751,343.5098)),
    "idle": ((279.705,141.9812),(367.0923,139.6495),(369.0002,223.289),(281.4439,225.4595)),
}


# Scale the photography first, then project the LCD at final resolution.
# The antenna stays in frame while the number pad drops below the viewport.
FRAMING = {
    "rise2": (1.0, (0, 0)),
    "rise3": (1.25, (-48, -44)),
    "idle": (1.5, (-116, -14)),
}


@lru_cache(maxsize=1)
def _plates():
    folder = Path(get_project_root(), "images", "UI", "phone")
    plates = {}
    for name in (*RISE, "idle", "ok", *DIRECTIONS.values()):
        photo = pg.image.load(str(folder / f"{name}.png"))
        zoom, origin = FRAMING[name if name in RISE else "idle"]
        plate = pg.Surface(CLASSIC_SIZE, pg.SRCALPHA)
        plate.blit(pg.transform.smoothscale_by(photo, zoom), origin)
        plates[name] = plate
    return plates


@lru_cache(maxsize=3)
def _projection(pose):
    """Inverse homography from the photographed glass to LCD pixel addresses."""
    zoom, origin = FRAMING[pose]
    quad = np.array(QUADS[pose]) * zoom + origin
    w, h = LCD
    rows, values = [], []
    for (x, y), (u, v) in zip(quad, ((0, 0), (w, 0), (w, h), (0, h))):
        rows.extend(((x,y,1,0,0,0,-x*u,-y*u), (0,0,0,x,y,1,-x*v,-y*v)))
        values.extend((u, v))
    a,b,c,d,e,f,g,k = np.linalg.solve(rows, values)
    left, top = np.floor(quad.min(axis=0)).astype(int)
    right, bottom = np.ceil(quad.max(axis=0)).astype(int)
    x, y = np.mgrid[left:right, top:bottom]
    # Integrate the light of 4 x 4 subpixels so that one-dot strokes survive
    # when the 112-column display is seen at an angle through the glass.
    sx, sy = np.mgrid[0:4, 0:4].reshape(2, 16)
    px = x.ravel()[:, None] + (sx + .5)/4
    py = y.ravel()[:, None] + (sy + .5)/4
    scale = g*px + k*py + 1
    u = np.floor((a*px + b*py + c) / scale).astype(int)
    v = np.floor((d*px + e*py + f) / scale).astype(int)
    valid = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    inside = valid.any(axis=1)
    # One transparent sentinel after the last address.
    addresses = np.where(valid, u*h + v, w*h).astype(np.uint16)
    return x.ravel()[inside], y.ravel()[inside], addresses[inside]


def _glass(frame, pose, dy, dots, selection):
    x, y, addresses = _projection(pose if pose in RISE else "idle")
    density = np.append(dots, False)[addresses].mean(axis=1)
    # The reflector sits slightly behind the electrodes. A soft displaced
    # shadow and a broad glint lift the black level under the cover.
    field = np.zeros((np.ptp(x)+3, np.ptp(y)+3), dtype=float)
    i, j = x-x.min()+1, y-y.min()+1
    field[i, j] = density
    ghost = (field[i-1,j] + field[i,j-1] + field[i-1,j-1])/3
    glint = .12 * np.exp(-((i/i.max() + j/j.max() - .67)/.46)**2)
    pixels = pg.surfarray.pixels3d(frame)
    glass = pixels[x, y+dy].astype(float)
    tint = glass * (.93, .96, .91) + (10, 6, 12)
    # Preserve light strokes in the inverted selection after area sampling.
    middle = addresses[:, 10]
    reverse = ((middle % LCD[1] >= selection.top) & (middle % LCD[1] < selection.bottom)
               & (middle // LCD[1] < selection.right))
    coverage = np.where(reverse, 1 - (1 - density)**.68, density**.68)
    opacity = np.clip(coverage*.90 + ghost*.08, 0, .97)
    color = tint + ((12, 21, 19) - tint)*opacity[:, None]
    pixels[x, y+dy] = np.clip(color + ((215, 225, 206)-color)*glint[:, None], 0, 255)
    del pixels


def _indicators(panel):
    # Fixed segments, independent of the addressable text area.
    def stamp(x, y, rows):
        for j, row in enumerate(rows):
            for i, bit in enumerate(row):
                if bit == "#":
                    panel.set_at((x+i, y+j), INK)

    stamp(14, 3, ("#...#", ".#.#.", "..#..", ".#.#.", "#...#"))
    stamp(21, 1, ("#######", "#..#..#", ".#.#.#.", "..###..", "...#...", "...#...",
                  "...#...", "...#...", "...#...", "...#...", "...#..."))
    for k in range(3):
        panel.fill(INK, (28+3*k, 7-3*k, 2, 5+3*k))
    stamp(45, 1, ("...#...", "..###..", ".#####.", "#######", ".......", ".......",
                  ".......", "#######", ".#####.", "..###..", "...#..."))
    stamp(76, 1, (".......#..#", "......#..#.", ".....#..#..", "#####......", "#...#......",
                  "#...#......", "#...#......", "#####......", "..#..#..#..", "..#...#..#.", "..#....#..#"))
    stamp(92, 1, (".###.", "#####", ".###.", ".....", "####.", ".###.", ".###.", ".###.",
                  ".###.", ".###.", "#####"))
    stamp(2, 99, ("#...#.####", "##.##.#...", "#.#.#.####", "#...#.#...", "#...#.####",
                  "..........", "#...#.#..#", "##..#.#..#", "#.#.#.#..#", "#..##.#..#", "#...#..##."))
    stamp(98, 99, ("...#######.", "..#......#.", ".#########.", "#.......##.", "#.#####.##.",
                   "#.......##.", "#.####..##.", "#.......#..", "#########..", "..#..#.....", ".#######..."))


def _number(panel, n, y, color):
    # Narrow seven-dot cells beside the full-width labels.
    digits = (
        (4, 12, 20, 4, 4, 4, 4, 4, 4, 4, 31),
        (14, 17, 17, 1, 1, 2, 4, 8, 16, 16, 31),
        (14, 17, 1, 1, 2, 12, 2, 1, 1, 17, 14),
        (2, 6, 6, 10, 10, 18, 18, 31, 2, 2, 2),
        (31, 16, 16, 16, 30, 17, 1, 1, 1, 17, 14),
    )
    for dy, mask in enumerate(digits[n]):
        for dx in range(5):
            if mask & (16 >> dx):
                panel.set_at((dx + 3, y + dy + 1), color)
    panel.fill(color, (11, y + 10, 2, 2))


def _guide(font, state):
    rows = [("方向キー", "選択"), ("Enter", "決定"), ("Esc / F6", "再開")]
    if state:
        history = state.get("backlog_manager")
        choice = state.get("choice_renderer")
        rows.append(None)
        if history and history.is_showing_backlog():
            rows.append(("B", "履歴を閉じる"))
        else:
            rows.append(("A", "オート"))
            if state.get("show_text", True) and not (choice and choice.is_choice_showing()):
                rows.append(("Space", "スキップ"))
            rows.extend((("B", "履歴"), ("T", "文章表示切替")))
    layer = pg.Surface((200, len(rows)*23), pg.SRCALPHA)
    for i, row in enumerate(rows):
        if row:
            for x, label in zip((0, 78), row):
                layer.blit(font.label(label, size=14), (x, i*23))
    return layer


class PhoneOverlay(OptionImageOverlay):
    def _load_images(self):
        return _plates()

    def __init__(self, screen, snapshot, *, disabled_actions=(), dialogue=None,
                 characters=None, skin_samples=()):
        super().__init__(screen, disabled_actions=disabled_actions)
        self.font = PixelText()
        self.guide = _guide(self.font, dialogue)
        self.scene = pg.transform.scale(snapshot, CLASSIC_SIZE)
        background = ((dialogue or {}).get("background_state") or {}).get("current_bg")
        self.blur = pause_background(self.scene, characters, skin_samples, background)
        self._last = self._frame = None
        self.items = [n for n in ITEMS if n not in self.disabled_numbers]
        self._press = "idle"
        self._pressed_at = None
        self._opened_at_ms = pg.time.get_ticks()

    def _move_selection(self, amount):
        self._press = DIRECTIONS.get(amount, "right" if amount > 0 else "left")
        self._pressed_at = pg.time.get_ticks()
        step = (1 if amount > 0 else -1) if amount in DIRECTIONS else amount
        index = self.items.index(self.selected_number)
        self.selected_number = self.items[(index + step) % len(self.items)]

    @property
    def is_opening(self):
        return pg.time.get_ticks() - self._opened_at_ms < len(RISE)*FRAME_MS

    def press_ok(self):
        self._press = "ok"
        self._pressed_at = pg.time.get_ticks()

    def start_close(self):
        if not self.is_closing:
            super().start_close()
            self._close_steps = min(len(RISE), 1 + (self._closing_started_at_ms - self._opened_at_ms)//FRAME_MS)

    def _is_close_animation_finished(self):
        return pg.time.get_ticks() - self._closing_started_at_ms >= self._close_steps*FRAME_MS

    def _pose(self, now):
        if self.is_closing:
            index = self._close_steps - 1 - (now - self._closing_started_at_ms)//FRAME_MS
            return RISE[max(0, index)]
        index = (now - self._opened_at_ms)//FRAME_MS
        if index < len(RISE):
            return RISE[index]
        if self._pressed_at is not None and now - self._pressed_at < PRESS_MS:
            return self._press
        return "idle"

    def _selection_rect(self):
        y = 28 + self.items.index(self.selected_number)*14
        return pg.Rect(1, y, 17 + len(ITEMS[self.selected_number])*14, 14)

    def _lcd(self):
        panel = pg.Surface(LCD)
        panel.fill(PAPER)
        _indicators(panel)
        self.font._write(panel, 0, 14, "[   メニュー   ]", 14, color=INK)
        for row, number in enumerate(self.items):
            label = ITEMS[number]
            y = 28 + 14*row
            selected = number == self.selected_number
            color = PAPER if selected else INK
            if selected:
                panel.fill(INK, self._selection_rect())
            _number(panel, row, y, color)
            self.font._write(panel, 16, y, label, 14, color=color)
            if selected:
                # Widen reversed strokes by one electrode before reduction.
                strip = panel.subsurface((2, y, 15 + len(label)*14, 14))
                strip.blit(strip.copy(), (1, 0), special_flags=pg.BLEND_RGB_MAX)
        return pg.surfarray.array2d(panel) == 0

    def render_overlay(self):
        pose = self._pose(pg.time.get_ticks())
        key = pose, self.selected_number
        if key != self._last:
            frame = self.scene.copy()
            self.blur.set_alpha({"rise2": 92, "rise3": 174}.get(pose, 255))
            frame.blit(self.blur, (0, 0))
            if pose not in RISE:
                frame.blit(self.guide, (40, 240 - self.guide.get_height()//2))
            dy = 3 if pose in (*DIRECTIONS.values(), "ok") else 0
            frame.blit(self._images[pose], (0, dy))
            _glass(frame, pose, dy, self._lcd(), self._selection_rect())
            self._frame = ClassicCanvas.scale_for_stage(frame, self.screen.get_size())
            self._last = key
        self.screen.blit(self._frame, (0, 0))
