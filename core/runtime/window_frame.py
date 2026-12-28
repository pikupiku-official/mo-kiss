"""The game's outer frame and its native window controls."""

from dataclasses import dataclass

import pygame

from core.ui.classic import system_pixel_font
from core.runtime.native_window import caption_metrics


CAPTION_FACE = (47, 52, 103)
CAPTION_ACCENT = (172, 151, 199)
FRAME_FACE = (195, 192, 192)
WHITE = (255, 255, 255)
SHADOW = (105, 106, 113)
OUTLINE = (41, 42, 50)


@dataclass
class WindowDrag:
    pointer: tuple[int, int]
    window: pygame.Rect


class GameWindowFrame:
    def __init__(self, window, caption, art, *, enter_fullscreen):
        self.window = window
        self.enter_fullscreen = enter_fullscreen
        self.caption = caption
        self.original_icon = None
        if art.is_file():
            try:
                self.original_icon = pygame.image.load(str(art))
            except (OSError, pygame.error):
                pass
        self.metrics = None
        self.refresh_metrics()
        self.active = True
        self.pressed = None
        self.drag = None

    @staticmethod
    def _dimensions(metrics):
        dpi, button = metrics
        compact = button == round(14 * dpi / 96)
        edge = round((4 if compact else 5) * dpi / 96)
        gap = round((2 if compact else 4) * dpi / 96)
        return edge, gap, button + 2 * gap

    def refresh_metrics(self):
        metrics = caption_metrics()
        if self.metrics == metrics:
            return False
        self.metrics = metrics
        dpi, self.button_size = metrics
        self.edge, self.gap, self.title_height = self._dimensions(metrics)
        self.compact = self.button_size == round(14 * dpi / 96)
        self.button_width = round(16 * dpi / 96) if self.compact else self.button_size
        font_size = round((12 if self.compact else 16) * dpi / 96)
        self.title = system_pixel_font(font_size).render(self.caption, False, WHITE)
        self.icon = None
        if self.original_icon:
            self.icon = pygame.transform.smoothscale(self.original_icon, (self.button_width,) * 2)
        return True

    @classmethod
    def outer_size(cls, pixel_size, metrics=None):
        w, h = pixel_size
        edge, _, title = cls._dimensions(metrics or caption_metrics())
        return w + 2 * edge, h + 2 * edge + title

    def client_rect(self, bounds):
        return pygame.Rect(
            self.edge, self.edge + self.title_height,
            max(0, bounds.width - 2 * self.edge),
            max(0, bounds.height - 2 * self.edge - self.title_height),
        )

    def _caption_rect(self, bounds):
        return pygame.Rect(self.edge, self.edge, bounds.width - 2 * self.edge, self.title_height)

    def _buttons(self, bounds):
        bar = self._caption_rect(bounds)
        size = self.button_width
        close = pygame.Rect(bar.right - self.gap - size, bar.y + self.gap, size, self.button_size)
        # The sizing buttons form a pair. Leave a gap before Close.
        maximize = close.move(-size - self.gap, 0)
        minimize = maximize.move(-size, 0)
        return {"minimize": minimize, "maximize": maximize, "close": close}

    def _hit(self, bounds, pos):
        # Expand vertically into the empty margins. Never bridge the gap
        # before Close, or steal clicks from the game.
        if not 0 <= pos[1] < self.client_rect(bounds).top:
            return None
        for name, rect in self._buttons(bounds).items():
            if rect.left <= pos[0] < rect.right:
                return name
        return None

    def cursor_at(self, pos, bounds, *, fullscreen):
        if fullscreen or self.client_rect(bounds).collidepoint(pos):
            return None
        return pygame.SYSTEM_CURSOR_ARROW

    def render(self, surface, *, fullscreen):
        bounds = surface.get_rect()
        client = self.client_rect(bounds)
        for band in (
            (0, 0, bounds.width, client.top),
            (0, client.top, client.left, client.height),
            (client.right, client.top, bounds.right - client.right, client.height),
            (0, client.bottom, bounds.width, bounds.bottom - client.bottom),
        ):
            surface.fill(FRAME_FACE, band)
        self._bevel(surface, bounds, pressed=False, fill_face=False)

        # The inset surrounds the client on the outside. Keep the caption
        # above its top edge so its bottom accent stays uninterrupted.
        well = client.inflate(2, 2)
        top_right = (well.right - 1, well.top)
        bottom_left = (well.left, well.bottom - 1)
        bottom_right = (well.right - 1, well.bottom - 1)
        pygame.draw.lines(surface, SHADOW, False, (bottom_left, well.topleft, top_right))
        pygame.draw.lines(surface, WHITE, False, (bottom_left, bottom_right, top_right))

        bar = self._caption_rect(bounds)
        pygame.draw.rect(surface, CAPTION_FACE if self.active else (97, 101, 119), bar)
        pygame.draw.line(surface, CAPTION_ACCENT, (bar.left, bar.bottom - 1), (bar.right - 1, bar.bottom - 1))
        text_x = bar.left + 2 * self.gap
        if self.icon is not None:
            surface.blit(self.icon, self.icon.get_rect(midleft=(text_x, bar.centery)))
            text_x += self.button_width + 2 * self.gap
        surface.blit(self.title, self.title.get_rect(midleft=(text_x, bar.centery)))
        for action, rect in self._buttons(bounds).items():
            self._button(surface, action, rect, disabled=fullscreen and action != "close")

    @staticmethod
    def _bevel(surface, rect, *, pressed, fill_face=True):
        pygame.draw.rect(surface, OUTLINE, rect, 1)
        inner = rect.inflate(-2, -2)
        if fill_face:
            pygame.draw.rect(surface, FRAME_FACE, inner)
        light, dark = (SHADOW, WHITE) if pressed else (WHITE, SHADOW)
        right, bottom = inner.right - 1, inner.bottom - 1
        pygame.draw.lines(surface, light, False, ((inner.left, bottom), inner.topleft, (right, inner.top)), 2)
        pygame.draw.lines(surface, dark, False, ((inner.left + 2, bottom), (right, bottom), (right, inner.top + 2)), 2)

    def _button(self, surface, action, rect, *, disabled):
        pressed = self.pressed == action and not disabled
        if self.compact and rect.height <= 18:
            # One-pixel bevel, with the dark outline only on the far edges.
            surface.fill(FRAME_FACE, rect)
            x, y = rect.topleft
            right, bottom = rect.right - 1, rect.bottom - 1
            pygame.draw.lines(surface, SHADOW if pressed else WHITE, False,
                              ((x, bottom), (x, y), (right, y)))
            for i, shade in enumerate((OUTLINE, SHADOW)):
                pygame.draw.lines(surface, WHITE if pressed else shade, False,
                                  ((x+i, bottom-i), (right-i, bottom-i), (right-i, y+i)))
            x, y = rect.centerx - 4 + int(pressed), rect.centery - 4 + int(pressed)
            if action == "close":
                for j in range(7):
                    surface.fill(OUTLINE, (x+j, y+j, 2, 1))
                    surface.fill(OUTLINE, (x+6-j, y+j, 2, 1))
            elif action == "minimize":
                surface.fill(OUTLINE, (x, y+6, 6, 2))
            else:
                pygame.draw.rect(surface, OUTLINE, (x-1, y, 9, 8), 1)
                surface.fill(OUTLINE, (x, y+1, 8, 1))
            return
        self._bevel(surface, rect, pressed=pressed)
        color = SHADOW if disabled else OUTLINE
        x, y = rect.centerx + int(pressed), rect.centery + int(pressed)
        r = self.button_size // 4
        stroke = max(2, self.button_size // 10)
        if action == "close":
            for dx in range(1 - stroke, stroke):
                for sign in (-1, 1):
                    pygame.draw.line(surface, color, (x - r + dx, y - r * sign),
                                     (x + r + dx, y + r * sign))
        elif action == "minimize":
            surface.fill(color, (x - r, y + r - stroke, 2*r, stroke + 1))
        else:
            pygame.draw.rect(surface, color, (x - r - 1, y - r, 2*r + 2, 2*r), stroke)
            surface.fill(color, (x - r - 1, y - r + stroke, 2*r + 2, 1))

    def cancel_interaction(self):
        self.drag = self.pressed = None

    def _move_drag(self):
        x, y = self.window.pointer()
        px, py = self.drag.pointer
        target = self.drag.window.move(x - px, y - py)
        if target != self.window.bounds():
            self.window.move(target)

    def _activate(self, action, fullscreen):
        if action == "close":
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        elif not fullscreen:
            if action == "minimize":
                self.window.minimize()
            else:
                self.enter_fullscreen()

    def handle(self, event, bounds, *, fullscreen):
        if event.type == pygame.WINDOWFOCUSLOST:
            self.active = False
            self.cancel_interaction()
        elif event.type == pygame.WINDOWFOCUSGAINED:
            self.active = True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F4 and getattr(event, "mod", 0) & pygame.KMOD_ALT:
            self._activate("close", fullscreen)
            return True
        if fullscreen:
            return False
        if event.type == pygame.MOUSEMOTION and self.drag is not None:
            if getattr(event, "buttons", (1,))[0]:
                self._move_drag()
            else:
                self.cancel_interaction()
            return True
        if event.type == pygame.MOUSEWHEEL:
            return not self.client_rect(bounds).collidepoint(pygame.mouse.get_pos())
        if event.type == pygame.MOUSEMOTION:
            return self.pressed is not None or not self.client_rect(bounds).collidepoint(event.pos)
        if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            return False
        if event.button != 1:
            return not self.client_rect(bounds).collidepoint(event.pos)
        hit = self._hit(bounds, event.pos)
        if event.type == pygame.MOUSEBUTTONUP:
            pressed, drag = self.pressed, self.drag
            self.pressed = self.drag = None
            if pressed is not None:
                if hit == pressed:
                    self._activate(hit, fullscreen)
                return True
            return drag is not None or not self.client_rect(bounds).collidepoint(event.pos)
        if hit is not None:
            self.pressed = hit
            return True
        if self._caption_rect(bounds).collidepoint(event.pos):
            if getattr(event, "clicks", 1) >= 2:
                self._activate("maximize", fullscreen)
            else:
                self.drag = WindowDrag(self.window.pointer(), self.window.bounds())
            return True
        if not self.client_rect(bounds).collidepoint(event.pos):
            return True
        return False
