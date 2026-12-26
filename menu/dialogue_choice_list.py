"""Dialogue-styled text lists shared by menu screens."""

from __future__ import annotations

import pygame

from core.config import CHOICE_HIGHLIGHT_COLOR
from core.ui.classic import CLASSIC_SIZE, ClassicCanvas, PAPER
from core.ui.pixel_text import BODY_SIZE, LINE_HEIGHT, PixelText


class MenuCanvas(ClassicCanvas):
    def __init__(self, screen):
        super().__init__(screen)
        self.typeface = PixelText()

    def stage_rect(self, rect):
        """Convert canvas edges to the coordinates used by input events."""
        sx = self.screen.get_width() / CLASSIC_SIZE[0]
        sy = self.screen.get_height() / CLASSIC_SIZE[1]
        x, y = round(rect.left * sx), round(rect.top * sy)
        return pygame.Rect(x, y, round(rect.right * sx) - x, round(rect.bottom * sy) - y)

    def centered(self, text, y, *, x=320, color=PAPER, size=BODY_SIZE, width=592):
        label = self.typeface.label(text, color, size, width)
        self.surface.blit(label, label.get_rect(center=(x, y)))


class DialogueChoiceList:
    """Layout in game pixels, expose hit targets in stage coordinates."""

    def __init__(self, canvas, choices, *, center=(320, 240), row_spacing=LINE_HEIGHT,
                 enabled=None, left=None, width=None):
        self.canvas = canvas
        self.choices = list(choices)
        self.enabled = list(enabled) if enabled is not None else [True] * len(self.choices)
        if len(self.enabled) != len(self.choices):
            raise ValueError("enabled must have the same length as choices")
        self.selected_index = self._first_enabled_index()
        self._surfaces = {}
        self._rows = []
        self.rects = []
        self.left = left
        self.width = width
        y = center[1] - row_spacing * (len(self.choices) - 1) // 2
        for index in range(len(self.choices)):
            label = self._render_surface(index, PAPER)
            row = pygame.Rect(0, 0, (width or label.get_width()) + 20, LINE_HEIGHT)
            row.center = (center[0], y)
            if left is not None:
                row.left = left - 10
            self._rows.append(row)
            target = canvas.stage_rect(row)
            if left is None:
                target.centerx = round(center[0] * canvas.screen.get_width() / CLASSIC_SIZE[0])
            self.rects.append(target)
            y += row_spacing

    def _first_enabled_index(self):
        return next((index for index, value in enumerate(self.enabled) if value), -1)

    def _render_surface(self, index, color):
        key = (index, color)
        if key not in self._surfaces:
            self._surfaces[key] = self.canvas.typeface.label(
                self.choices[index], color, max_width=self.width
            )
        return self._surfaces[key]

    def move(self, amount: int):
        if not self.choices or not any(self.enabled):
            self.selected_index = -1
            return
        index = self.selected_index
        if index < 0:
            index = self._first_enabled_index()
        for _ in range(len(self.choices)):
            index = (index + amount) % len(self.choices)
            if self.enabled[index]:
                self.selected_index = index
                return

    def update_hover(self, pos):
        for index, rect in enumerate(self.rects):
            if self.enabled[index] and rect.collidepoint(pos):
                self.selected_index = index
                return

    def choice_at(self, pos):
        for index, rect in enumerate(self.rects):
            if self.enabled[index] and rect.collidepoint(pos):
                self.selected_index = index
                return index
        return -1

    def activate(self):
        if 0 <= self.selected_index < len(self.choices) and self.enabled[self.selected_index]:
            return self.selected_index
        return -1

    def render(self, *, focused=True):
        for index, row in enumerate(self._rows):
            color = CHOICE_HIGHLIGHT_COLOR if focused and index == self.selected_index else PAPER
            if not self.enabled[index]:
                color = (105, 105, 105)
            label = self._render_surface(index, color)
            rect = label.get_rect(center=row.center)
            if self.left is not None:
                rect.left = self.left
            self.canvas.surface.blit(label, rect)
