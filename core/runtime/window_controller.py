"""Pygame window, viewport, and input-coordinate management."""

from __future__ import annotations

from contextlib import contextmanager

import pygame

from core import config
from core.runtime.game_cursor import CURSORS, FRAME_MS, GameCursor, show_windows_hourglass
from core.runtime.native_window import WindowsWindow
from core.runtime.window_frame import GameWindowFrame


class WindowController:
    """Own the real window while presenting a fixed-size virtual screen."""

    POINTER_IDLE_DELAY_MS = 700
    POINTER_FADE_MS = 400

    def __init__(self, window_surface: pygame.Surface, virtual_screen: pygame.Surface, *, pixel_size=None):
        self.window_surface = window_surface
        self.virtual_screen = virtual_screen
        self._pixel_frame = pygame.Surface(pixel_size).convert(virtual_screen) if pixel_size else None
        self._composite = None
        if pixel_size == (640, 480) and config.COMPOSITE_LEVEL:
            from core.runtime.composite import Composite
            self._composite = Composite(config.COMPOSITE_LEVEL)
        self._frame = None
        self._native_window = None
        self._restore_bounds = None
        self._minimized = False
        self._surface_size = window_surface.get_size()
        self.is_fullscreen = bool(window_surface.get_flags() & pygame.FULLSCREEN)
        self.windowed_size = None if self.is_fullscreen else window_surface.get_size()
        self.pointer_blocked = False
        self._loading_start = None
        self._loading_frame = None
        try:
            self.cursor = GameCursor()
        except (OSError, ValueError, pygame.error) as exc:
            print(f"[POINTER] {exc}")
            self.cursor = None
        self._pointer_last_position = None
        self._pointer_last_activity_ms = pygame.time.get_ticks()
        self._frame_cursor = None
        self._native_pointer = False
        if pixel_size and pygame.display.get_surface() is window_surface:
            self._native_window = WindowsWindow.from_display()
        if self._native_window is not None:
            pygame.font.init()
            self._frame = GameWindowFrame(
                self._native_window, pygame.display.get_caption()[0], pixel_size,
                CURSORS.parent / "title.png",
            )
        if self._pixel_frame is not None:
            self._set_window_metrics(*window_surface.get_size())
        if self.cursor is not None:
            try:
                pygame.mouse.set_visible(False)
            except pygame.error:
                pass

    def set_pointer_blocked(self, blocked):
        if self.pointer_blocked != blocked:
            self.pointer_blocked = blocked
            self._mark_pointer_active()

    def normalize_event(self, event):
        """Convert real-window mouse coordinates to virtual-screen coordinates."""
        if event.type not in (
            pygame.MOUSEMOTION,
            pygame.MOUSEBUTTONDOWN,
            pygame.MOUSEBUTTONUP,
        ):
            return event

        attrs = event.dict.copy()
        if "pos" in attrs:
            attrs["pos"] = config.window_to_virtual_pos(attrs["pos"])
        if event.type == pygame.MOUSEMOTION and "rel" in attrs:
            rel_x, rel_y = attrs["rel"]
            scale_x = (
                config.WINDOW_CONTENT_WIDTH / config.VIRTUAL_WIDTH
                if config.WINDOW_CONTENT_WIDTH
                else 1
            )
            scale_y = (
                config.WINDOW_CONTENT_HEIGHT / config.VIRTUAL_HEIGHT
                if config.WINDOW_CONTENT_HEIGHT
                else 1
            )
            attrs["rel"] = (
                int(rel_x / scale_x) if scale_x else 0,
                int(rel_y / scale_y) if scale_y else 0,
            )
        return pygame.event.Event(event.type, attrs)

    def gather_normalized_events(self):
        """Collect events and consume window-management shortcuts/events."""
        events = []
        for event in pygame.event.get():
            if self._pixel_frame is not None:
                if event.type == pygame.WINDOWMINIMIZED:
                    self._minimized = True
                    if self._frame is not None:
                        self._frame.cancel_interaction()
                elif event.type == pygame.WINDOWRESTORED:
                    self._minimized = False
                    self._sync_display_surface()
            if event.type in (
                pygame.MOUSEMOTION,
                pygame.MOUSEBUTTONDOWN,
                pygame.MOUSEBUTTONUP,
                pygame.MOUSEWHEEL,
            ):
                self._mark_pointer_active(getattr(event, "pos", None))
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                if not getattr(event, "repeat", False):
                    self.toggle_fullscreen()
                    from core.services.settings_manager import get_settings_manager
                    get_settings_manager().set("fullscreen", self.is_fullscreen)
                continue
            native_resize = self._pixel_frame is not None and event.type in (pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED)
            if event.type == pygame.VIDEORESIZE or native_resize:
                self.handle_resize_event(event)
                continue
            if self._frame is not None and not self._minimized:
                try:
                    handled = self._frame.handle(event, self.window_surface.get_rect(), fullscreen=self.is_fullscreen)
                except (OSError, pygame.error) as exc:
                    self._frame.cancel_interaction()
                    print(f"[WINDOW] {exc}")
                    handled = True
                if handled:
                    continue
            if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                    and self.cursor and not self.pointer_blocked and self._loading_start is None):
                self.cursor.click()
            events.append(self.normalize_event(event))
        return events

    def present_virtual_screen(self):
        """Scale and letterbox the virtual screen onto the real window."""
        if self._pixel_frame is not None and not self._sync_display_surface():
            return False
        self.window_surface.fill((0, 0, 0))
        viewport = pygame.Rect(
            config.WINDOW_OFFSET_X, config.WINDOW_OFFSET_Y,
            config.WINDOW_CONTENT_WIDTH, config.WINDOW_CONTENT_HEIGHT,
        )
        if self._pixel_frame is None:
            scaled = pygame.transform.smoothscale(self.virtual_screen, viewport.size)
        else:
            pygame.transform.scale(self.virtual_screen, self._pixel_frame.get_size(), self._pixel_frame)
            # Composite the pointer with the scene before RCA mixes neighbouring
            # pixels. The outer window decorations remain on the display side.
            self._draw_pointer(viewport)
            if self._composite is not None:
                self._composite.apply(self._pixel_frame)
            scaled = pygame.transform.scale(self._pixel_frame, viewport.size)

        frame = self._frame if not self.is_fullscreen else None
        client = frame.client_rect(self.window_surface.get_rect()) if frame is not None else None
        if client:
            previous_clip = self.window_surface.get_clip()
            self.window_surface.set_clip(previous_clip.clip(client))
            try:
                self.window_surface.blit(scaled, viewport.topleft)
            finally:
                self.window_surface.set_clip(previous_clip)
            frame.render(self.window_surface, fullscreen=False)
        else:
            self.window_surface.blit(scaled, viewport.topleft)
            if self._pixel_frame is None:
                self._draw_pointer()
        from dialogue.render_monitor import trace_event, surface_summary
        trace_event(
            "window_frame_present",
            ticks=pygame.time.get_ticks(),
            virtual_surface=surface_summary(self.virtual_screen),
            window_surface=surface_summary(self.window_surface),
        )
        return True

    def _sync_display_surface(self):
        if self._minimized or not pygame.display.get_init():
            return False
        try:
            surface = pygame.display.get_surface()
            if surface is None:
                return False
            size = surface.get_size()
        except pygame.error:
            # Display events can arrive while SDL has no usable client surface.
            return False
        if min(size) <= 0:
            return False
        if surface is not self.window_surface or size != self._surface_size:
            self.window_surface = surface
            self._surface_size = size
            self._set_window_metrics(*size)
        return True

    def _set_window_metrics(self, width, height):
        config._recalculate_screen_metrics(width, height)
        if self._pixel_frame is None:
            return
        frame_width, frame_height = self._pixel_frame.get_size()
        bounds = pygame.Rect(0, 0, width, height)
        client = self._frame.client_rect(bounds) if self._frame is not None and not self.is_fullscreen else bounds
        if not client.width or not client.height:
            client = bounds
        scale = min(client.w // frame_width, client.h // frame_height)
        if scale:
            config.WINDOW_CONTENT_WIDTH = frame_width * scale
            config.WINDOW_CONTENT_HEIGHT = frame_height * scale
        else:
            # External display changes can temporarily leave less than 640×480.
            fitting_scale = min(client.w / frame_width, client.h / frame_height)
            config.WINDOW_CONTENT_WIDTH = max(1, int(frame_width * fitting_scale))
            config.WINDOW_CONTENT_HEIGHT = max(1, int(frame_height * fitting_scale))
        config.WINDOW_OFFSET_X = client.x + (client.w - config.WINDOW_CONTENT_WIDTH) // 2
        config.WINDOW_OFFSET_Y = client.y + (client.h - config.WINDOW_CONTENT_HEIGHT) // 2

    def _update_loading_cursor(self):
        index = ((pygame.time.get_ticks() - self._loading_start) // FRAME_MS) % len(self.cursor.frames)
        if index != self._loading_frame:
            self._loading_frame = index
            try:
                pygame.mouse.set_cursor(self.cursor.frames[index])
            except (pygame.error, ValueError):
                try:
                    pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_WAIT)
                except pygame.error:
                    pass
        show_windows_hourglass()

    @contextmanager
    def loading_pointer(self):
        """Keep the hourglass in the game's video signal on the pixel display."""
        if self._loading_start is not None or self.cursor is None:
            yield
            return
        self._loading_start = pygame.time.get_ticks()
        if self._pixel_frame is not None:
            try:
                # The pointer may still be a visible resize arrow from the
                # previous frame. SDL must stay hidden throughout the load.
                pygame.mouse.set_visible(False)
                self._frame_cursor = None
                yield
            finally:
                self._loading_start = None
                self._mark_pointer_active()
            return
        previous = pygame.mouse.get_cursor()
        was_visible = pygame.mouse.get_visible()
        self._loading_frame = None
        self._native_pointer = True
        try:
            self._update_loading_cursor()
            pygame.mouse.set_visible(True)
            show_windows_hourglass()
            yield
        finally:
            self._native_pointer = False
            self._loading_start = None
            try:
                pygame.mouse.set_cursor(previous)
            except pygame.error:
                pass
            pygame.mouse.set_visible(was_visible)
            self._mark_pointer_active()

    def _draw_pointer(self, viewport=None):
        """Map the physical mouse to the same pixel grid as the scene."""
        if self._native_pointer:
            self._update_loading_cursor()
            return
        if self.cursor is None:
            return

        mouse_position = pygame.mouse.get_pos()
        if self._loading_start is None and (self._frame is not None or viewport is not None):
            cursor = None
            if self._frame is not None and not self.is_fullscreen:
                cursor = self._frame.cursor_at(mouse_position, self.window_surface.get_rect(), fullscreen=False)
            if cursor is None and viewport is not None and not viewport.collidepoint(mouse_position):
                cursor = pygame.SYSTEM_CURSOR_ARROW
            if cursor != self._frame_cursor:
                pygame.mouse.set_visible(cursor is not None)
                if cursor is not None:
                    try:
                        pygame.mouse.set_cursor(cursor)
                    except pygame.error:
                        pass
                self._frame_cursor = cursor
            if cursor is not None:
                return
        if mouse_position != self._pointer_last_position:
            self._mark_pointer_active(mouse_position)

        now = pygame.time.get_ticks()
        idle_ms = now - self._pointer_last_activity_ms
        if self._loading_start is not None or self.pointer_blocked or idle_ms <= self.POINTER_IDLE_DELAY_MS:
            opacity = 255
        else:
            fade_elapsed = idle_ms - self.POINTER_IDLE_DELAY_MS
            opacity = max(
                0,
                round(255 * (1 - fade_elapsed / self.POINTER_FADE_MS)),
            )
        if opacity <= 0:
            return

        if self._loading_start is not None:
            index = ((now - self._loading_start) // FRAME_MS) % len(self.cursor.frames)
            (hotspot_x, hotspot_y), pointer = self.cursor.frames[index].data
        else:
            pointer, (hotspot_x, hotspot_y) = self.cursor.current(self.pointer_blocked)
        pointer.set_alpha(opacity)

        mouse_x, mouse_y = mouse_position
        target = self.window_surface
        if viewport is not None:
            target = self._pixel_frame
            mouse_x = (mouse_x - viewport.x) * target.get_width() // viewport.width
            mouse_y = (mouse_y - viewport.y) * target.get_height() // viewport.height
            if self._loading_start is not None:
                # Keep the hourglass visible over letterboxing and frame edges.
                mouse_x = min(max(hotspot_x, mouse_x), target.get_width() - pointer.get_width() + hotspot_x)
                mouse_y = min(max(hotspot_y, mouse_y), target.get_height() - pointer.get_height() + hotspot_y)
        target.blit(
            pointer,
            (mouse_x - hotspot_x, mouse_y - hotspot_y),
        )

    def _mark_pointer_active(self, position=None):
        """Make the pointer visible again after movement or a mouse click."""
        if position is not None:
            self._pointer_last_position = position
        self._pointer_last_activity_ms = pygame.time.get_ticks()

    def handle_resize_event(self, event):
        """Apply a resizable-window event without leaving fullscreen."""
        if self._pixel_frame is not None:
            self._sync_display_surface()
            return
        if self.is_fullscreen:
            width, height = self.window_surface.get_size()
            self._set_window_metrics(width, height)
            return

        self._set_window_metrics(event.w, event.h)
        self.window_surface = pygame.display.set_mode(
            (config.WINDOW_SURFACE_WIDTH, config.WINDOW_SURFACE_HEIGHT),
            pygame.RESIZABLE,
        )
        self.windowed_size = self.window_surface.get_size()
        print(
            f"[WINDOW] resized -> {config.WINDOW_SURFACE_WIDTH}x{config.WINDOW_SURFACE_HEIGHT} "
            f"(content {config.WINDOW_CONTENT_WIDTH}x{config.WINDOW_CONTENT_HEIGHT})"
        )

    def toggle_fullscreen(self):
        """Toggle fullscreen mode while remembering the windowed size."""
        if self._native_window is not None:
            self._frame.cancel_interaction()
            try:
                if self.is_fullscreen:
                    self._native_window.move(self._restore_bounds)
                    self._restore_bounds = None
                else:
                    restore = self._native_window.bounds()
                    self._native_window.move(self._native_window.monitor_bounds(work_area=False))
                    self._restore_bounds = restore
            except (OSError, pygame.error) as exc:
                print(f"[WINDOW] fullscreen: {exc}")
                return
            self.is_fullscreen = not self.is_fullscreen
            self._sync_display_surface()
            self._set_window_metrics(*self._surface_size)
            return
        if self.is_fullscreen:
            width, height = self.windowed_size or (
                config.WINDOW_WIDTH,
                config.WINDOW_HEIGHT,
            )
            self.window_surface = pygame.display.set_mode(
                (width, height),
                pygame.RESIZABLE,
            )
            self.is_fullscreen = False
        else:
            self.windowed_size = self.window_surface.get_size()
            self.window_surface = pygame.display.set_mode(
                (0, 0),
                pygame.FULLSCREEN,
            )
            self.is_fullscreen = True

        width, height = self.window_surface.get_size()
        self._surface_size = (width, height)
        self._set_window_metrics(width, height)
        mode = "fullscreen" if self.is_fullscreen else "windowed"
        print(f"[WINDOW] {mode} -> {width}x{height}")

    def set_fullscreen(self, enabled: bool):
        """Set an explicit display mode without toggling an already matching state."""
        if bool(enabled) != self.is_fullscreen:
            self.toggle_fullscreen()
