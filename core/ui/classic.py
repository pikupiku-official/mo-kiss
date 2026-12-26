"""Draw pixel-aligned text and focus indicators at the game resolution."""

import pygame

from core.path_utils import game_font_path


CLASSIC_SIZE = (640, 480)
PAPER = (255, 255, 255)
INK = (0, 0, 0)
SHADE = (128, 128, 128)
ENTER_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER)


def system_pixel_font(size):
    return pygame.font.Font(game_font_path(), size)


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
        return self.scale_for_stage(self.surface, self.screen.get_size())

    @staticmethod
    def scale_for_stage(surface, size):
        if size == surface.get_size():
            return surface
        # Sample from the far edges on upscale so the presenter's downscale
        # to 640×480 recovers each original pixel, including thin glyph strokes.
        inverted = pygame.transform.flip(surface, True, True)
        scaled = pygame.transform.scale(inverted, size)
        return pygame.transform.flip(scaled, True, True)

    def present(self):
        self.screen.blit(self.scaled_surface(), (0, 0))

    def text(self, text, pos, *, size=16, color=PAPER, center=False, max_width=None):
        if size not in self._fonts:
            self._fonts[size] = system_pixel_font(size)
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
