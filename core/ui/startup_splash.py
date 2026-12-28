"""Small launch window shown before the game display is opened."""

import os

import pygame

from core.runtime.game_cursor import show_windows_hourglass
from core.runtime.native_window import WindowsWindow
from core.ui.classic import CLASSIC_SIZE, system_pixel_font


class StartupSplash:
    SIZE = (420, 240)
    BOOTING = "起動中・・・・"
    READY = "読み込み完了　クリックで開始"
    _CAPTION = "モーキス"

    def __init__(self, artwork_path):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_caption(self._CAPTION)
        desktop_width, desktop_height = pygame.display.get_desktop_sizes()[0]
        old_position = os.environ.get("SDL_VIDEO_WINDOW_POS")
        x, y = (desktop_width - self.SIZE[0]) // 2, (desktop_height - self.SIZE[1]) // 2
        os.environ["SDL_VIDEO_WINDOW_POS"] = f"{max(0, x)},{max(0, y)}"
        try:
            self.screen = pygame.display.set_mode(self.SIZE, pygame.NOFRAME)
        finally:
            if old_position is None:
                os.environ.pop("SDL_VIDEO_WINDOW_POS", None)
            else:
                os.environ["SDL_VIDEO_WINDOW_POS"] = old_position
        self._native = WindowsWindow.from_display()
        self.center_window()
        self._font = system_pixel_font(12)
        self._backdrop = self._make_backdrop()
        self._option = None
        self._minimized = False
        pygame.mouse.set_visible(True)
        self._set_cursor(pygame.SYSTEM_CURSOR_WAIT)
        # Show that the app is starting before decoding the title art or
        # importing the game runtime. Pump the native paint events as well.
        self._render(self.BOOTING)
        pygame.event.pump()
        show_windows_hourglass()
        self._load_artwork(artwork_path)
        self._render(self.BOOTING)
        pygame.event.pump()
        self._option_surface = pygame.Surface(CLASSIC_SIZE)
        self._option_viewport = self._option_surface.get_rect().fit(self.screen.get_rect())

    def center_window(self):
        """Keep the small and expanded Windows displays centered in the work area."""
        if self._native is not None:
            bounds = self._native.bounds()
            bounds.center = self._native.monitor_bounds(work_area=True).center
            self._native.move(bounds)

    def _make_backdrop(self):
        backdrop = pygame.Surface(self.SIZE)
        backdrop.fill((193, 192, 188))
        bounds = backdrop.get_rect()
        pygame.draw.lines(backdrop, (255, 255, 255), False, ((0, bounds.bottom - 1), (0, 0), (bounds.right - 1, 0)), 2)
        pygame.draw.lines(backdrop, (80, 80, 88), False, ((1, bounds.bottom - 1), (bounds.right - 1, bounds.bottom - 1), (bounds.right - 1, 1)), 2)
        return backdrop

    def _load_artwork(self, artwork_path):
        bounds = self._backdrop.get_rect()
        art_area = pygame.Rect(3, 3, bounds.width - 6, bounds.height - 29)
        art = pygame.image.load(str(artwork_path))
        art_width, art_height = art.get_size()
        ratio = max(art_area.width / art_width, art_area.height / art_height)
        crop = pygame.Rect(0, 0, round(art_area.width / ratio), round(art_area.height / ratio))
        # Align to the top so the title artwork keeps the character's hair in view.
        crop.centerx = art_width // 2
        self._backdrop.blit(pygame.transform.smoothscale(art.subsurface(crop), art_area.size), art_area.topleft)

    @staticmethod
    def _quit_requested(events):
        return any(
            event.type in (pygame.QUIT, pygame.WINDOWCLOSE)
            or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_F4
                and getattr(event, "mod", 0) & pygame.KMOD_ALT
            )
            for event in events
        )

    @staticmethod
    def _set_cursor(cursor):
        try:
            pygame.mouse.set_cursor(cursor)
        except pygame.error:
            pass

    def _events(self):
        events = pygame.event.get()
        for event in events:
            if event.type == pygame.WINDOWMINIMIZED:
                self._minimized = True
            elif event.type == pygame.WINDOWRESTORED:
                self._minimized = False
        return events

    def _render(self, message):
        if self._minimized:
            return
        self.screen.blit(self._backdrop, (0, 0))
        label = self._font.render(message, False, (30, 28, 33))
        self.screen.blit(label, (10, self.SIZE[1] - 19))
        if self._option is not None:
            self._option_surface.fill((0, 0, 0))
            self._option.render_overlay()
            scaled = pygame.transform.scale(self._option_surface, self._option_viewport.size)
            self.screen.blit(scaled, self._option_viewport.topleft)
        pygame.display.flip()

    def progress(self, message):
        """Paint an actual loading stage and consume any premature clicks."""
        if self._quit_requested(self._events()):
            return False
        if message != self.READY:
            show_windows_hourglass()
        self._render(message)
        return True

    def _option_events(self, events):
        for event in events:
            if not hasattr(event, "pos"):
                yield event
            else:
                rect = self._option_viewport
                x, y = event.pos
                pos = ((x - rect.x) * CLASSIC_SIZE[0] // rect.w, (y - rect.y) * CLASSIC_SIZE[1] // rect.h)
                yield pygame.event.Event(event.type, {**event.dict, "pos": pos})

    def wait_for_click(self):
        """Keep the prepared splash visible until a fresh left click completes."""
        from core.ui.option_subsystem import OptionAction, OptionSubsystem

        self._set_cursor(pygame.SYSTEM_CURSOR_ARROW)
        if not self.progress(self.READY):
            return False
        mouse_pressed = False
        clock = pygame.time.Clock()
        while True:
            events = self._events()
            if self._quit_requested(events):
                return False
            if self._option is not None:
                option_events = list(self._option_events(events))
                self._option.poll_option_shortcut(option_events)
                if self._option.handle_events(option_events) is OptionAction.RESUME:
                    self._option = None
            else:
                for event in events:
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_F6 and not getattr(event, "repeat", False):
                        self._option = OptionSubsystem.image_option(
                            self._option_surface,
                            snapshot=self.screen,
                            disabled_actions=("go_to_menu", "save", "load", "return_to_morning"),
                        )
                        mouse_pressed = False
                        break
                    if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWMINIMIZED):
                        mouse_pressed = False
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        mouse_pressed = self.screen.get_rect().collidepoint(event.pos)
                    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                        if mouse_pressed and self.screen.get_rect().collidepoint(event.pos):
                            return True
                        mouse_pressed = False
            self._render(self.READY)
            clock.tick(30)
