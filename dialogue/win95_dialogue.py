"""Pixel-aligned speech and narration on the 640 x 480 game canvas."""

from functools import lru_cache

import pygame as pg

from core.config import CHARACTER_GENDERS, TEXT_COLOR, TEXT_COLOR_FEMALE
from core.services.settings_manager import get_settings_manager
from core.ui.pixel_text import (
    BODY_SIZE, NAME_SIZE, LINE_HEIGHT, PixelText, display_char, measure, paint_ink,
)
from core.ui.classic import ClassicCanvas, CLASSIC_SIZE
from .ir_model import MONOLOGUE_SPEAKERS
from .text_layout import build_layout
from .dialogue_hud import DialogueHUD

TEXT_X = 34
SOLO_X = 40
NAME_X = TEXT_X
SPEECH_PITCH = 25
NAME_HEIGHT = 24
BODY_Y = 382
PANEL_X = 24
PANEL_BOTTOM = 464


def text_color(speaker, force_female):
    return TEXT_COLOR_FEMALE if force_female or CHARACTER_GENDERS.get(speaker) == "female" else TEXT_COLOR


@lru_cache(maxsize=4)
def speech_window(top):
    panel = pg.Surface((640 - 2 * PANEL_X, PANEL_BOTTOM - top), pg.SRCALPHA)
    panel.fill((0, 0, 0, 102))
    alpha = pg.surfarray.pixels_alpha(panel)
    alpha[::2, ::2] = alpha[1::2, 1::2] = 255
    del alpha
    return panel


class Win95Dialogue(PixelText):
    """Keep only the paragraphs on the current page, never replay KS actions."""

    def __init__(self):
        super().__init__()
        self.hud = DialogueHUD(self)
        self._kappa = PixelText(font_index=1)
        # Open both faces during scene preparation, before the player switches.
        self._font(NAME_SIZE)
        self._font(BODY_SIZE)
        self._kappa._font(BODY_SIZE)
        self.pitch = SPEECH_PITCH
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
        # Reserve annotation space for the whole page before typing starts.
        annotated = any(g.source.ruby or g.source.boten
                        for row in self.rows[first:end] for g in row.glyphs)
        self.pitch = LINE_HEIGHT if self.solo else (33 if annotated else SPEECH_PITCH)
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

    @property
    def body_top(self):
        """Top of the current paragraph on the 640×480 canvas."""
        return self._top()

    @property
    def name_y(self):
        return self._top() - NAME_HEIGHT - (self.pitch - SPEECH_PITCH)

    def _top(self):
        if not self.solo:
            return BODY_Y - 2 * (self.pitch - SPEECH_PITCH) - (0 if self.speaker else NAME_HEIGHT // 2)
        return 35 + sum((len(self.layout(t).lines) - start) * LINE_HEIGHT + 12
                        for t, start, _ in self.history)

    def last_row_y(self, count):
        visible = self.rows[self.first:self.first + self.capacity]
        shown = sum(row.activation <= count for row in visible)
        return self._top() + max(0, shown - 1) * self.pitch

    def would_clear_history(self, text, speaker):
        """Check whether another solo paragraph fits without changing the page."""
        if self.break_before_next or self.speaker != speaker or text == "＿＿＿":
            return True
        top = self._top() + (len(self.rows) - self.first) * LINE_HEIGHT + 12
        return top + (len(self.layout(text).lines) - 1) * LINE_HEIGHT + 20 > 460

    def next_page(self):
        if self.first + self.capacity >= len(self.rows):
            return False
        self.history.clear()
        self._select_page(self.first + self.capacity)
        return True

    def visible_excerpt(self, count):
        """Only glyphs already revealed on this page, without ruby markup."""
        if self.separator:
            return ""
        return "".join(
            glyph.source.char
            for row in self.rows[self.first:self.first + self.capacity]
            for glyph in row.glyphs if glyph.source.index < count
        ).strip()

    def snapshot(self, count):
        return dict(monologue=self.solo, history=list(self.history), first=self.first,
                    displayed=count, break_before_next=self.break_before_next,
                    previous_chars=self.hud.previous_chars)

    def restore(self, saved):
        self.hud.previous_chars = saved.get("previous_chars", 0)
        self.hud.activity()
        self.history = [
            (text, start, bool(flags and flags[0]))
            for text, start, *flags in saved.get("history", [])
        ]
        self.break_before_next = saved.get("break_before_next", self.separator)
        first = saved.get("first", 0)
        self._select_page(first if 0 <= first < len(self.rows) else 0)
        return max(self.rows[self.first].start, min(self.limit, saved["displayed"]))

    def draw_name(self, target, name, y, color):
        self._write(target, NAME_X, y, name, NAME_SIZE, color=color)

    def draw_line(self, target, row, y, color, *, count=None, history=False, choice=False):
        if count is None:
            count = row.end
        ruby = {}
        solo = self.solo and not history
        kappa = not choice and get_settings_manager().get("dialogue_font") == "Kappa"
        face = self._kappa if kappa else self
        # Kappa has a bitmap only at 20px. Keep Ayu's original 18px solo text.
        size = NAME_SIZE if solo and not kappa else BODY_SIZE
        origin = SOLO_X if solo else TEXT_X
        end = origin
        for glyph in row.glyphs:
            char = glyph.source
            if char.index >= count:
                break
            x = origin + glyph.x
            end = face._write(target, x, y, char.char, size, color=color)
            if char.boten:
                pg.draw.circle(target, color, (x + glyph.width // 2, y - 5), 1)
            if char.ruby:
                ruby.setdefault(char.group, []).append(glyph)
        for group in ruby.values():
            reading = group[0].source.ruby
            left = origin + group[0].x
            width = group[-1].x + group[-1].width - group[0].x
            for i, c in enumerate(reading):
                x = left + round((i + .5) * width / len(reading)) - 5
                self._write(target, x, y - 11, c, 10, color=color)
        return end

    def render(self, renderer, marker, date_labels, *, date_only=False):
        self._render_page(renderer, marker, date_only)
        if date_labels:
            self.hud.draw(renderer, date_labels)

    def _render_page(self, renderer, marker, date_only):
        screen = renderer.screen
        count = renderer.displayed_chars
        key = (count, marker, date_only, screen.get_size(), get_settings_manager().get("dialogue_font"))
        if key == self._cache_key:
            screen.blit(self._cached_layer, (0, 0))
            return
        canvas = ClassicCanvas(screen)
        layer = canvas.surface
        ink = pg.Surface(CLASSIC_SIZE, pg.SRCALPHA)
        marker_pos = None
        if self.text and not date_only:
            color = text_color(self.speaker, self.force_female)
            if self.solo:
                layer.fill((0, 0, 0, 128))
            else:
                top = self.name_y - 8 if self.speaker else self._top() - 8 - (self.pitch - SPEECH_PITCH)
                layer.blit(speech_window(top), (PANEL_X, top))
                self.draw_name(ink, self.speaker, self.name_y, color)
            y = 35
            for text, start, force_female in self.history:
                layout = self.layout(text)
                for row in layout.lines[start:]:
                    self.draw_line(ink, row, y, text_color(self.speaker, force_female))
                    y += LINE_HEIGHT
                y += 12
            end, y = TEXT_X, self._top()
            for row in self.rows[self.first:self.first + self.capacity]:
                if row.activation > count or self.separator:
                    break
                end = self.draw_line(ink, row, y, color, count=count)
                y += self.pitch
            if marker:
                if self.separator:
                    marker_pos = (SOLO_X, self.body_top + 9)
                elif self.solo:
                    marker_pos = (end + 8, y - 21)
                else:
                    marker_pos = (599, 444)
        paint_ink(layer, ink, marker_pos)
        self._cached_layer = canvas.scaled_surface()
        self._cache_key = key
        screen.blit(self._cached_layer, (0, 0))
