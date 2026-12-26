"""Shared dialogue glyphs and ink for the 640 x 480 canvas."""

import unicodedata

import pygame as pg
from pygame import freetype

from core.path_utils import game_font_path
from core.ui.classic import PAPER

BODY_SIZE = 20
NAME_SIZE = 18
LINE_HEIGHT = 30


def paint_ink(layer, ink, marker=None):
    ink.blit(ink.copy(), (1, 0))
    if marker is not None:
        x, y = marker
        pg.draw.polygon(ink, PAPER, [(x, y), (x + 10, y), (x + 5, y + 6)])
    shadow = pg.Surface(ink.get_size(), pg.SRCALPHA)
    pg.surfarray.pixels_alpha(shadow)[:] = pg.surfarray.pixels_alpha(ink)
    layer.blit(shadow, (2, 2))
    layer.blit(ink, (0, 0))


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


class PixelText:
    def __init__(self, *, font_index=0):
        freetype.init()
        self.font_index = font_index
        self.font_path = game_font_path()
        self.fonts = {}

    def _font(self, px):
        if px not in self.fonts:
            font = freetype.Font(self.font_path, px, font_index=self.font_index)
            font.antialiased = False
            font.use_bitmap_strikes = True
            # Anchor punctuation and small kana to the baseline even when
            # FreeType falls back to a tightly cropped outline.
            font.origin = True
            self.fonts[px] = font
        return self.fonts[px]

    def _write(self, surface, x, y, text, px, *, color=PAPER, gap=0):
        font = self._font(px)
        baseline = y + px - round(px * 0.15)
        for char in text:
            if not char.isspace():
                font.render_to(surface, (x, baseline), display_char(char), color)
            x += (px if advance(char) == 20 else px // 2) + gap
        return x

    def input_cell(self, char, color, width):
        """Keep the bold glyph inside the caret, without a drop shadow."""
        ink = pg.Surface((width, BODY_SIZE), pg.SRCALPHA)
        self._write(ink, 0, 0, char, BODY_SIZE, color=color)
        ink.blit(ink.copy(), (1, 0))
        return ink

    def label(self, text, color=PAPER, size=BODY_SIZE, max_width=None):
        # Reserve a pixel for the heavier stroke and two for the shadow.
        width = measure(text) * size // BODY_SIZE
        if max_width is not None and width + 3 > max_width:
            while text and width + size + 3 > max_width:
                width -= advance(text[-1]) * size // BODY_SIZE
                text = text[:-1]
            text += "…"
            width += size
        ink = pg.Surface((width + 3, size + 3), pg.SRCALPHA)
        self._write(ink, 0, 0, text, size, color=color)
        layer = pg.Surface(ink.get_size(), pg.SRCALPHA)
        paint_ink(layer, ink)
        return layer
