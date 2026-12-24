"""Pixel-aligned speech and narration on the 640 x 480 game canvas."""

from functools import lru_cache
import os
from pathlib import Path
import unicodedata

import pygame as pg
from pygame import freetype

from core.config import CHARACTER_GENDERS, TEXT_COLOR, TEXT_COLOR_FEMALE
from core.path_utils import get_font_path
from core.ui.classic import ClassicCanvas, CLASSIC_SIZE, PAPER
from .ir_model import MONOLOGUE_SPEAKERS
from .text_layout import build_layout

LINE_HEIGHT = 30
TEXT_X = 40
NAME_X = 42


def paint_ink(layer, ink, marker=None):
    ink.blit(ink.copy(), (1, 0))
    if marker is not None:
        x, y = marker
        pg.draw.polygon(ink, PAPER, [(x, y), (x + 10, y), (x + 5, y + 6)])
    shadow = ink.copy()
    shadow.fill((0, 0, 0, 255), special_flags=pg.BLEND_RGBA_MULT)
    layer.blit(shadow, (2, 2))
    layer.blit(ink, (0, 0))


def text_color(speaker, force_female):
    return TEXT_COLOR_FEMALE if force_female or CHARACTER_GENDERS.get(speaker) == "female" else TEXT_COLOR


def display_char(char):
    # Keep the original string and logical character indices for history and saves.
    if char == "⻄":
        return "西"
    if char == "⼾":
        return "戸"
    if "⼀" <= char <= "⿕":
        return unicodedata.normalize("NFKC", char)
    return char


def advance(char):
    return 10 if unicodedata.east_asian_width(char) in ("Na", "H", "N") else 20


def measure(text):
    return sum(advance(char) for char in text)


def speech_window():
    panel = pg.Surface((600, 132), pg.SRCALPHA)
    panel.fill((0, 0, 0, 102))
    alpha = pg.surfarray.pixels_alpha(panel)
    alpha[::2, ::2] = alpha[1::2, 1::2] = 255
    del alpha
    return panel


class Win95Dialogue:
    """Keep only the paragraphs on the current page, never replay KS actions."""

    def __init__(self):
        freetype.init()
        system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Fonts" / "msgothic.ttc"
        self.font_path = str(system) if system.is_file() else get_font_path("MPLUS1p-Medium.ttf")
        self.fonts = {}
        self.window = speech_window()
        self.solo = False
        self.separator = False
        self.speaker = ""
        self.force_female = False
        self.text = ""
        self.history = []
        self.rows = ()
        self.first = self.limit = 0
        self.break_before_next = False
        self._cache_key = None

    @staticmethod
    @lru_cache(maxsize=128)
    def layout(text):
        return build_layout(text, 560, measure, classic=True)

    @property
    def capacity(self):
        return 14 if self.solo else 3

    def _select_page(self, first):
        self.first = first
        end = first + self.capacity
        self.limit = self.rows[end].start if end < len(self.rows) else self.layout(self.text).total_chars
        self._cache_key = None

    def begin(self, text, speaker, monologue=None, *, force_female=False):
        solo = speaker in MONOLOGUE_SPEAKERS if monologue is None else monologue
        self.separator = solo and text == "＿＿＿"
        if (solo and self.solo and speaker == self.speaker and self.text
                and not self.break_before_next and not self.separator):
            self.history.append((self.text, self.first, self.force_female))
        else:
            self.history.clear()
        self.solo, self.speaker, self.text = solo, speaker, text
        self.force_female = force_female
        self.break_before_next = self.separator
        self.rows = self.layout(text).lines
        self._select_page(0)
        # Reserve the entire new paragraph before revealing the first glyph.
        if self._top() + (len(self.rows) - 1) * LINE_HEIGHT + 20 > 460:
            self.history.clear()

    def _top(self):
        if not self.solo:
            return 373 if self.speaker else 358
        return 35 + sum((len(self.layout(t).lines) - start) * LINE_HEIGHT + 12
                        for t, start, _ in self.history)

    def last_row_y(self, count):
        visible = self.rows[self.first:self.first + self.capacity]
        shown = sum(row.activation <= count for row in visible)
        return self._top() + max(0, shown - 1) * LINE_HEIGHT

    def next_page(self):
        if self.first + self.capacity >= len(self.rows):
            return False
        self.history.clear()
        self._select_page(self.first + self.capacity)
        return True

    def snapshot(self, count):
        return dict(monologue=self.solo, history=list(self.history), first=self.first,
                    displayed=count, break_before_next=self.break_before_next)

    def restore(self, saved):
        self.history = [
            (text, start, bool(flags and flags[0]))
            for text, start, *flags in saved.get("history", [])
        ]
        self.break_before_next = saved.get("break_before_next", self.separator)
        first = saved.get("first", 0)
        self._select_page(first if 0 <= first < len(self.rows) else 0)
        return max(self.rows[self.first].start, min(self.limit, saved["displayed"]))

    def _font(self, px):
        if px not in self.fonts:
            font = freetype.Font(self.font_path, px)
            font.antialiased = False
            font.use_bitmap_strikes = True
            self.fonts[px] = font
        return self.fonts[px]

    def _write(self, surface, x, y, text, px, *, color=PAPER, gap=0):
        font = self._font(px)
        for char in text:
            if not char.isspace():
                font.render_to(surface, (x, y), display_char(char), color)
            x += (px if advance(char) == 20 else px // 2) + gap
        return x

    def draw_name(self, target, name, y, color):
        self._write(target, NAME_X, y, name, 16, color=color, gap=2)

    def draw_line(self, target, row, y, color, *, count=None, renderer=None):
        if count is None:
            count = row.end
        ruby = {}
        end = TEXT_X
        for glyph in row.glyphs:
            char = glyph.source
            if char.index >= count:
                break
            x = TEXT_X + glyph.x
            end = self._write(target, x, y, char.char, 18, color=color)
            if char.boten:
                pg.draw.circle(target, color, (x + glyph.width // 2, y - 5), 1)
            if char.ruby:
                ruby.setdefault(char.group, []).append(glyph)
        for group in ruby.values():
            reading = group[0].source.ruby
            left = TEXT_X + group[0].x
            width = group[-1].x + group[-1].width - group[0].x
            for i, c in enumerate(reading):
                x = left + round((i + .5) * width / len(reading)) - 5
                self._write(target, x, y - 11, c, 10, color=color)
        return end

    def render(self, renderer, marker, date_labels, *, date_only=False):
        screen = renderer.screen
        count = renderer.displayed_chars
        key = (count, marker, date_labels, date_only, screen.get_size())
        if key == self._cache_key:
            screen.blit(self._cached_layer, (0, 0))
            return
        canvas = ClassicCanvas(screen)
        layer = canvas.surface
        ink = pg.Surface(CLASSIC_SIZE, pg.SRCALPHA)
        if date_labels:
            self._write(ink, 10, 6, "  ".join(filter(None, date_labels)), 14)
        marker_pos = None
        if self.text and not date_only:
            color = text_color(self.speaker, self.force_female)
            if self.solo:
                layer.fill((0, 0, 0, 128))
            else:
                layer.blit(self.window, (20, 332))
                self.draw_name(ink, self.speaker, 345, color)
            y = 35
            for text, start, force_female in self.history:
                layout = self.layout(text)
                for row in layout.lines[start:]:
                    self.draw_line(ink, row, y, text_color(self.speaker, force_female), renderer=renderer)
                    y += LINE_HEIGHT
                y += 12
            end, y = TEXT_X, self._top()
            for row in self.rows[self.first:self.first + self.capacity]:
                if row.activation > count or self.separator:
                    break
                end = self.draw_line(ink, row, y, color, count=count, renderer=renderer)
                y += LINE_HEIGHT
            if marker:
                marker_pos = (end + 8, y - 21) if self.solo and not self.separator else (592, 444)
        paint_ink(layer, ink, marker_pos)
        self._cached_layer = canvas.scaled_surface()
        self._cache_key = key
        screen.blit(self._cached_layer, (0, 0))
