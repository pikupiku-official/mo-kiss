"""Draw pixel-aligned text and focus indicators at the game resolution."""

import os
from pathlib import Path

import pygame

from core.path_utils import get_font_path


CLASSIC_SIZE = (640, 480)
PAPER = (255, 255, 255)
INK = (0, 0, 0)
SHADE = (128, 128, 128)
ENTER_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER)


def system_pixel_font(size):
    system_font = Path(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts", "msgothic.ttc")
    path = system_font if system_font.is_file() else get_font_path("MPLUS1p-Medium.ttf")
    return pygame.font.Font(str(path), size)


class ClassicCanvas:
    def __init__(self, screen):
        self.screen = screen
        self.surface = pygame.Surface(CLASSIC_SIZE, pygame.SRCALPHA)
        self._fonts = {}

    def point(self, screen_pos):
        x, y = screen_pos
        return (
            min(round(x * CLASSIC_SIZE[0] / self.screen.get_width()), CLASSIC_SIZE[0] - 1),
            min(round(y * CLASSIC_SIZE[1] / self.screen.get_height()), CLASSIC_SIZE[1] - 1),
        )

    def scaled_surface(self):
        size = self.screen.get_size()
        if size == CLASSIC_SIZE:
            return self.surface
        # Sample from the far edges on upscale so the presenter's downscale
        # to 640×480 recovers each original pixel, including thin glyph strokes.
        inverted = pygame.transform.flip(self.surface, True, True)
        scaled = pygame.transform.scale(inverted, size)
        return pygame.transform.flip(scaled, True, True)

    def present(self):
        self.screen.blit(self.scaled_surface(), (0, 0))

    def text(self, text, pos, *, size=16, color=PAPER, center=False, max_width=None):
        if size not in self._fonts:
            self._fonts[size] = pygame.font.Font(get_font_path("MPLUS1p-Medium.ttf"), size)
        font = self._fonts[size]
        if max_width is not None and font.size(text)[0] > max_width:
            while len(text) > 1 and font.size(text + "…")[0] > max_width:
                text = text[:-1]
            text += "…"
        rendered = font.render(text, False, color)
        rect = rendered.get_rect(center=pos) if center else rendered.get_rect(topleft=pos)
        self.surface.blit(rendered, rect)

    def focus(self, rect):
        for x in range(rect.left, rect.right, 3):
            self.surface.set_at((x, rect.top), PAPER)
            self.surface.set_at((x, rect.bottom - 1), PAPER)
        for y in range(rect.top, rect.bottom, 3):
            self.surface.set_at((rect.left, y), PAPER)
            self.surface.set_at((rect.right - 1, y), PAPER)
