"""The game's outer frame and its native window controls."""

from dataclasses import dataclass

import pygame

from core.ui.classic import system_pixel_font


FRAME_EDGE = 4
TITLE_HEIGHT = 21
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
    horizontal: int = 0
    vertical: int = 0


class GameWindowFrame:
    def __init__(self, window, caption, pixel_size, art):
        self.window = window
        self.minimum = self.outer_size(pixel_size)
        self.title = system_pixel_font(12).render(caption, False, WHITE)
        self.icon = None
        if art.is_file():
            try:
                self.icon = pygame.transform.scale(pygame.image.load(str(art)), (16, 16))
            except (OSError, pygame.error):
                pass
        self.active = True
        self._restore_bounds = None
        self.pressed = None
        self.drag = None

    @property
    def maximized(self):
        return self._restore_bounds is not None

    @staticmethod
    def outer_size(pixel_size):
        w, h = pixel_size
        return w + 2 * FRAME_EDGE, h + 2 * FRAME_EDGE + TITLE_HEIGHT

    @staticmethod
    def client_rect(bounds):
        return pygame.Rect(
            FRAME_EDGE, FRAME_EDGE + TITLE_HEIGHT,
            max(0, bounds.width - 2 * FRAME_EDGE),
            max(0, bounds.height - 2 * FRAME_EDGE - TITLE_HEIGHT),
        )

    @staticmethod
    def _caption_rect(bounds):
        return pygame.Rect(FRAME_EDGE, FRAME_EDGE, bounds.width - 2 * FRAME_EDGE, TITLE_HEIGHT)

    def _buttons(self, bounds):
        bar = self._caption_rect(bounds)
        size = 16
        close = pygame.Rect(bar.right - 3 - size, bar.y + 2, size, size)
        # The sizing buttons form a pair. Leave a gap before Close.
        maximize = close.move(-size - 3, 0)
        minimize = maximize.move(-size, 0)
        return {"minimize": minimize, "maximize": maximize, "close": close}

    @staticmethod
    def _edges_at(pos, bounds):
        x, y = pos
        horizontal = -1 if x < FRAME_EDGE else int(x >= bounds.width - FRAME_EDGE)
        vertical = -1 if y < FRAME_EDGE else int(y >= bounds.height - FRAME_EDGE)
        return horizontal, vertical

    def cursor_at(self, pos, bounds, *, fullscreen):
        if self.client_rect(bounds).collidepoint(pos):
            return None
        if fullscreen or self.maximized:
            return pygame.SYSTEM_CURSOR_ARROW
        x, y = self._edges_at(pos, bounds)
        if x and y:
            return pygame.SYSTEM_CURSOR_SIZENWSE if x == y else pygame.SYSTEM_CURSOR_SIZENESW
        if x:
            return pygame.SYSTEM_CURSOR_SIZEWE
        if y:
            return pygame.SYSTEM_CURSOR_SIZENS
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
        text_x = bar.left + 6
        if self.icon is not None:
            surface.blit(self.icon, (text_x, bar.y + 3))
            text_x += 22
        surface.blit(self.title, (text_x, bar.y + 3))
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
        self._bevel(surface, rect, pressed=pressed)
        color = SHADOW if disabled else OUTLINE
        x, y = rect.centerx + int(pressed), rect.centery + int(pressed)
        if action == "close":
            pygame.draw.line(surface, color, (x - 3, y - 3), (x + 3, y + 3), 2)
            pygame.draw.line(surface, color, (x - 3, y + 3), (x + 3, y - 3), 2)
        elif action == "minimize":
            pygame.draw.line(surface, color, (x - 4, y + 4), (x + 3, y + 4), 2)
        elif self.maximized:
            glyph = pygame.Rect(0, 0, 10, 8)
            glyph.center = (x, y)
            rear = pygame.Rect(glyph.right - 7, glyph.top, 7, 6)
            front = pygame.Rect(glyph.left, glyph.bottom - 6, 7, 6)
            for window in (rear, front):
                pygame.draw.rect(surface, FRAME_FACE, window)
                pygame.draw.rect(surface, color, window, 1)
                pygame.draw.line(
                    surface, color,
                    (window.left + 1, window.top + 1), (window.right - 2, window.top + 1),
                )
        else:
            pygame.draw.rect(surface, color, (x - 4, y - 4, 9, 8), 1)
            pygame.draw.line(surface, color, (x - 3, y - 3), (x + 3, y - 3))

    def cancel_interaction(self):
        self.drag = self.pressed = None

    def _begin_drag(self, horizontal=0, vertical=0):
        self.drag = WindowDrag(self.window.pointer(), self.window.bounds(), horizontal, vertical)

    def _move_drag(self):
        drag = self.drag
        x, y = self.window.pointer()
        dx, dy = x - drag.pointer[0], y - drag.pointer[1]
        if not (drag.horizontal or drag.vertical):
            target = drag.window.move(dx, dy)
        else:
            w = max(self.minimum[0], drag.window.w + dx * drag.horizontal)
            h = max(self.minimum[1], drag.window.h + dy * drag.vertical)
            left = drag.window.right - w if drag.horizontal < 0 else drag.window.left
            top = drag.window.bottom - h if drag.vertical < 0 else drag.window.top
            target = pygame.Rect(left, top, w, h)
        if target != self.window.bounds():
            self.window.move(target)

    def _toggle_maximized(self):
        if self.maximized:
            self.window.move(self._restore_bounds)
            self._restore_bounds = None
        else:
            restore = self.window.bounds()
            self.window.move(self.window.monitor_bounds(work_area=True))
            self._restore_bounds = restore

    def _activate(self, action, fullscreen):
        if action == "close":
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        elif not fullscreen:
            if action == "minimize":
                self.window.minimize()
            else:
                self._toggle_maximized()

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
        if event.type not in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) or event.button != 1:
            return False
        hit = next((action for action, rect in self._buttons(bounds).items() if rect.collidepoint(event.pos)), None)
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
            elif not (fullscreen or self.maximized):
                self._begin_drag()
            return True
        if not self.client_rect(bounds).collidepoint(event.pos):
            if not (fullscreen or self.maximized):
                horizontal, vertical = self._edges_at(event.pos, bounds)
                if horizontal or vertical:
                    self._begin_drag(horizontal, vertical)
            return True
        return False
