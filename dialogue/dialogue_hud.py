"""Dialogue HUD, composited onto the virtual scene before the RCA pass."""
from functools import lru_cache
import json
import logging
import re
from math import cos, tau
from pathlib import Path

import numpy as np
import pygame as pg

from core.config import CHOICE_HIGHLIGHT_COLOR
from core.path_utils import get_project_root
from core.services.time_manager import WEEKDAY_NAMES
from core.ui.classic import ClassicCanvas, PAPER
from core.ui.pixel_text import measure, paint_ink
from .historical_weather import PERIOD_TO_HOUR


# At luma 210 the rim matches the 57% black preview. Fade out in shadows.
_RIM_ALPHA = np.interp(np.arange(256), [0, 48, 210, 255], [0, 0, 145, 176]).astype(np.uint8)
_GRAIN = np.random.default_rng(1999).integers(0, 256, (640, 24), dtype=np.uint8)
_IDLE_MS = 3000
_DISSOLVE_MS = 240


def _rim_pixels(strip):
    """One classic pixel around HUD ink, excluding the existing 2px shadow."""
    ink = pg.surfarray.pixels_red(strip) > 0
    padded = np.pad(ink, 1)
    w, h = strip.get_size()
    rim = np.zeros_like(ink)
    for x in range(3):
        for y in range(3):
            rim |= padded[x:x + w, y:y + h]
    return np.nonzero(rim & (pg.surfarray.pixels_alpha(strip) == 0))


@lru_cache(maxsize=1)
def news_by_date():
    path = Path(get_project_root()) / "data" / "dialogue_news.json"
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)["days"]
    except (OSError, ValueError, KeyError) as exc:
        logging.warning("ニュースを読み込めません: %s", exc)
        return {}


def clock_at(start, characters, stop=""):
    if start in PERIOD_TO_HOUR:
        start = PERIOD_TO_HOUR[start] + ":00"
    if not start:
        return ""
    hour, minute = map(int, start.split(":"))
    minutes = min(1439, hour * 60 + minute + characters // 250)
    result = f"{minutes // 60:02}:{minutes % 60:02}"
    return min(stop, result) if stop and stop >= start else result


class DialogueHUD:
    def __init__(self, font):
        self.font = font
        self.previous_chars = 0
        self.next_clock = ""
        self.last_input = None
        self.day = None
        self.headlines = ()
        self.items = []
        self.offset = 0
        self.fade_from = 0
        self.cached = None
        self.mode = ""
        self._paused_at = None
        self._paused_ms = 0

    def _now(self):
        ticks = pg.time.get_ticks() if self._paused_at is None else self._paused_at
        return ticks - self._paused_ms

    def pause(self):
        if self._paused_at is None:
            self._paused_at = pg.time.get_ticks()

    def resume(self):
        if self._paused_at is not None:
            self._paused_ms += pg.time.get_ticks() - self._paused_at
            self._paused_at = None

    def activity(self):
        now = self._now()
        self.fade_from = self._visibility(now)
        self.last_input = now

    def reset_preview(self):
        """Static editor snapshots always show the same initial HUD frame."""
        self.day = None

    def _visibility(self, now):
        # Keep the dissolve in progress across consecutive mouse motion events.
        if self.last_input is None:
            return 0
        elapsed = now - self.last_input
        if elapsed < _IDLE_MS:
            return max(0, self.fade_from - elapsed)
        return min(_DISSOLVE_MS, elapsed - _IDLE_MS)

    def labels(self, year, month, day, weekday, period, count, weather):
        clock = clock_at(period, self.previous_chars + count, self.next_clock)
        date = f"平成{year - 1988}年（{year}年）{month}月{day}日（{WEEKDAY_NAMES[weekday]}）"
        return (f"{year:04}-{month:02}-{day:02}", date, clock,
                weather.get_display_text(year, month, day, clock or period))

    def _weather(self, ink, x, text):
        kind = text.split(" ", 1)[0]
        symbol = {"雨": "●", "快晴": "○", "曇": "◎", "晴れ": "○", "薄曇": "○"}.get(kind)
        if symbol:
            self.font._write(ink, x, 6, symbol, 14)
            if kind == "晴れ":
                pg.draw.line(ink, PAPER, (x + 6, 6), (x + 6, 19))
            elif kind == "薄曇":
                for dx in (4, 8):
                    pg.draw.line(ink, PAPER, (x + dx, 7), (x + dx, 18))
            x += 21
        return self.font._write(ink, x, 6, text, 14)

    def _date(self, ink, date):
        # Full-width brackets and 日 have large side bearings. Space visible
        # strokes instead, keeping the original fixed pitch within numbers.
        x = 10
        previous = ""
        for token in re.findall(r"[0-9]+|.", date):
            tile = pg.Surface((14 * len(token), 14), pg.SRCALPHA)
            self.font._write(tile, 0, 0, token, 14)
            bounds = tile.get_bounding_rect()
            if previous:
                if token == "（" or previous == "）":
                    x += 5
                elif token.isdigit() or previous.isdigit():
                    x += 3
                else:
                    x += 2
            ink.blit(tile, (x, 6 + bounds.y), bounds)
            x += bounds.width
            previous = token
        # Keep the clock, weather and news anchored to the original date slot.
        return max(x + 5, 10 + measure(date) * 14 // 20)

    def _build(self, labels, mode, colon_on):
        day, date, clock, weather = labels
        ink = pg.Surface((640, 44), pg.SRCALPHA)
        x = self._date(ink, date)
        if clock:
            digits = clock if colon_on else clock.replace(":", " ")
            x = self.font._write(ink, x + 7, 6, digits, 14)
        if weather:
            x = self._weather(ink, x + 14, weather)
        if mode:
            # Fit inside the 40px left margin of the first monologue line.
            self.font._write(ink, 10, 26, mode, 12, color=CHOICE_HIGHLIGHT_COLOR)
        self.base = pg.Surface(ink.get_size(), pg.SRCALPHA)
        paint_ink(self.base, ink)
        if mode:
            self.mode_pixels = np.nonzero(pg.surfarray.pixels_red(self.base) !=
                                          pg.surfarray.pixels_blue(self.base))
        self.left = x + 26
        headlines = tuple(item["text"] for item in news_by_date().get(day, [])
                          if not clock or item.get("from", "") <= clock)
        if headlines != self.headlines:
            self.headlines = headlines
            self.items = [self.font.label(title, size=14) for title in headlines]
            self.length = sum(image.get_width() + 70 for image in self.items)

    def _news_position(self, elapsed):
        # At 30 fps, timing jitter around a half-pixel boundary can cause
        # alternating 0/2 px steps. Prefer 1 px while within one pixel of
        # the timeline. Re-anchor after stalls and on repeated renders.
        target = elapsed * 30
        position = (target + 500) // 1000
        if 20 <= elapsed - self._news_time <= 49:
            following = self._news_pixel + 1
            if abs(following * 1000 - target) < 1000:
                position = following
        elif elapsed == self._news_time:
            return self._news_pixel
        self._news_time, self._news_pixel = elapsed, position
        return position

    def draw(self, renderer, labels):
        screen = renderer.screen
        mode = "SKIP" if renderer.skip_mode else "AUTO" if renderer.auto_mode else ""
        now = self._now()
        if mode != self.mode:
            self.mode = mode
            self.mode_start = now
        if self.day != labels[0]:
            self.day = labels[0]
            self.started = self.last_input = now
            self._news_time = self._news_pixel = 0
            self.fade_from = 0
        elapsed = now - self.started
        colon_on = not labels[2] or elapsed % 1000 < 500
        key = labels, mode, screen.get_size(), colon_on
        if self.cached != key:
            self._build(labels, mode, colon_on)
            self.cached = key
            self.strip_key = None
        self.offset = self._news_position(elapsed) % self.length if self.items else 0
        visibility = self._visibility(now) if self.items else 0
        strip_key = (self.offset if visibility else 0, visibility)
        if self.strip_key != strip_key:
            strip = self.base.copy()
            if visibility:
                strip.set_clip((self.left, 0, 630 - self.left, 24))
                x = 629 - self.offset
                for image in self.items + self.items:
                    if x >= 630:
                        break
                    if x + image.get_width() > self.left:
                        strip.blit(image, (x, 6))
                    x += image.get_width() + 70
            strip.set_clip(None)
            self.strip = strip
            self.rim = _rim_pixels(strip)
            self.stage_size = screen.get_width(), round(44 * screen.get_height() / 480)
            self.strip_key = strip_key
        # A pan or fade can change contrast even when the HUD text is stationary.
        scene = screen.subsurface((0, 0), self.stage_size)
        sample = pg.transform.scale(scene, self.strip.get_size())
        gray = pg.transform.grayscale(sample)
        alpha = _RIM_ALPHA[pg.surfarray.pixels_red(gray)[self.rim]]
        pg.surfarray.pixels_alpha(self.strip)[self.rim] = alpha
        if 0 < visibility < _DISSOLVE_MS:
            # Erase ink, shadow and adaptive rim together, before RCA filtering.
            region = np.s_[self.left - 1:631, :24]
            grain = np.roll(_GRAIN, -self.offset, axis=0)[region]
            pg.surfarray.pixels_alpha(self.strip)[region][grain >= visibility * 256 // _DISSOLVE_MS] = 0
        if mode:
            # Only change the active indicator. Keep the text readable at minimum.
            light = 0.85 + 0.15 * cos(tau * (now - self.mode_start) / 2000)
            pg.surfarray.pixels3d(self.strip)[self.mode_pixels] = (
                round(255 * light), round(230 * light), round(120 * light)
            )
        screen.blit(ClassicCanvas.scale_for_stage(self.strip, self.stage_size), (0, 0))
