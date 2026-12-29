"""Modal OPTION behavior separated from overlay rendering."""

from __future__ import annotations

from enum import Enum

import pygame

from core.ui.option_overlay import (
    OptionImageOverlay,
    OptionOverlay,
    SettingsFaderOverlay,
)
from core.ui.phone_overlay import PRESS_MS, PhoneOverlay


_DIRECTION_AMOUNTS = {
    pygame.K_RIGHT: 1,
    pygame.K_DOWN: 2,
    pygame.K_LEFT: -1,
    pygame.K_UP: -2,
}
_HELD_DIRECTION_INITIAL_DELAY_MS = 250
_HELD_DIRECTION_REPEAT_MS = 100


class OptionAction(str, Enum):
    RESUME = "resume"
    SAVE = "save"
    LOAD = "load"
    GO_TO_MENU = "go_to_menu"
    QUIT = "quit"

    @classmethod
    def from_value(cls, value):
        if value is None or isinstance(value, cls):
            return value
        return cls(value)


class OptionSubsystem:
    """Own modal input/state while an overlay remains the visual frontend."""

    def __init__(self, screen, overlay, fullscreen_callback=None, *, day_state=None, present=None,
                 font_sample=""):
        self._font_sample = font_sample
        self._present = present
        self._day_state = day_state
        self.screen = screen
        self.overlay = overlay
        self._fullscreen_callback = fullscreen_callback
        self._settings_parent = None
        self._confirm_at = None
        self._held_direction_key = None
        self._next_direction_repeat_at_ms = None

    @classmethod
    def standard(cls, screen, parent_mode):
        return cls(screen, OptionOverlay(screen, parent_mode))

    @classmethod
    def image_option(cls, screen, fullscreen_callback=None, *, disabled_actions=(), day_state=None,
                     present=None, font_sample="", snapshot=None, dialogue=None,
                     characters=None, skin_samples=()):
        overlay = (PhoneOverlay(screen, snapshot, disabled_actions=disabled_actions, dialogue=dialogue,
                                characters=characters, skin_samples=skin_samples)
                   if snapshot is not None else OptionImageOverlay(screen, disabled_actions=disabled_actions))
        return cls(
            screen,
            overlay,
            font_sample=font_sample,
            present=present,
            day_state=day_state,
            fullscreen_callback=fullscreen_callback,
        )

    @classmethod
    def settings(cls, screen, fullscreen_callback=None, *, day_state=None, present=None):
        return cls(
            screen,
            cls._load_settings(screen, day_state, fullscreen_callback, present),
            fullscreen_callback=fullscreen_callback,
        )

    @staticmethod
    def _load_settings(screen, day_state, fullscreen_callback, present, font_sample=""):
        if present is not None:
            from core.ui.loading_screen import LoadingScreen
            LoadingScreen(screen, present).show("設定画面を読み込み中・・・")
        return SettingsFaderOverlay(screen, day_state=day_state, fullscreen_callback=fullscreen_callback,
                                    font_sample=font_sample)

    def handle_events(self, events) -> OptionAction | None:
        """Interpret modal input; overlays only expose visual hit/state helpers."""
        for event in events:
            if event.type == pygame.QUIT:
                return OptionAction.QUIT

        if isinstance(self.overlay, OptionOverlay):
            return self._handle_standard_option(events)
        if isinstance(self.overlay, OptionImageOverlay):
            return self._handle_image_option(events)
        if isinstance(self.overlay, SettingsFaderOverlay):
            return self._handle_settings_fader(events)
        return None

    @property
    def uses_snapshot(self):
        return isinstance(self.overlay, PhoneOverlay)

    def render_overlay(self):
        self.overlay.render_overlay()

    def poll_option_shortcut(self, events) -> bool:
        """Consume F6 during movement and close the active overlay otherwise."""
        remaining = [
            event for event in events
            if not (event.type == pygame.KEYDOWN and event.key == pygame.K_F6)
        ]
        if len(remaining) == len(events):
            return False
        events[:] = remaining
        if isinstance(self.overlay, OptionImageOverlay):
            if self.overlay.is_move_animating and not self.overlay.finish_move_animation_if_elapsed():
                return True
            self._clear_held_direction()
            self.overlay.start_close()
        elif isinstance(self.overlay, SettingsFaderOverlay):
            self.overlay.start_close()
        return True

    def _handle_standard_option(self, events):
        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return OptionAction.RESUME
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                return OptionAction.from_value(self.overlay.action_at(event.pos))
        return None

    def _handle_image_option(self, events):
        now = pygame.time.get_ticks()
        if isinstance(self.overlay, PhoneOverlay):
            if self.overlay.is_closing:
                self._confirm_at = None
            elif self.overlay.is_opening or self._confirm_at is not None:
                if any(e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE for e in events):
                    self._confirm_at = None
                    self.overlay.start_close()
                elif self._confirm_at is not None and now >= self._confirm_at:
                    self._confirm_at = None
                    return self._dispatch_selection(self.overlay.activate_selection())
                return None
            elif self.overlay.handle_games(events):
                self._clear_held_direction()
                return None

        focus_lost_type = getattr(pygame, "WINDOWFOCUSLOST", None)
        if focus_lost_type is not None and any(
            event.type == focus_lost_type for event in events
        ):
            self._clear_held_direction()
        self._sync_held_direction_with_keyboard()

        if (
            self.overlay.is_move_animating
            and not self.overlay.finish_move_animation_if_elapsed()
        ):
            # KEYUP is honored even while visual movement is locked. All
            # KEYDOWN events are discarded, so no input can be queued here.
            for event in events:
                if (
                    event.type == pygame.KEYUP
                    and event.key == self._held_direction_key
                ):
                    self._clear_held_direction()
            return None

        if self.overlay.is_closing:
            if self.overlay.is_close_animation_finished():
                return OptionAction.RESUME
            return None

        move_delta = 0
        has_move = False
        requested_action = None
        for event in events:
            if event.type == pygame.KEYUP:
                if event.key == self._held_direction_key:
                    self._clear_held_direction()
                continue
            if event.type != pygame.KEYDOWN:
                continue
            if event.key in _DIRECTION_AMOUNTS:
                if getattr(event, "repeat", False):
                    continue
                # Ignore OS-generated repeat KEYDOWNs. Held movement is driven
                # from the monotonic clock below, so it can never build a queue.
                if event.key == self._held_direction_key:
                    continue
                self._held_direction_key = event.key
                self._next_direction_repeat_at_ms = (
                    now + _HELD_DIRECTION_INITIAL_DELAY_MS
                )
                move_delta += _DIRECTION_AMOUNTS[event.key]
                has_move = True
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if not has_move:
                    if isinstance(self.overlay, PhoneOverlay):
                        if getattr(event, "repeat", False):
                            continue
                        self._clear_held_direction()
                        self.overlay.press_ok()
                        self._confirm_at = now + PRESS_MS
                        return None
                    requested_action = self.overlay.activate_selection()
            elif event.key == pygame.K_ESCAPE:
                self._clear_held_direction()
                self.overlay.start_close()
                return None

        if has_move:
            # Independent taps collected in one frame are collapsed to their
            # final selection. Only one visual dip is started, so no backlog
            # can be replayed after the user releases the key.
            self.overlay.move_selection(move_delta)
            return None
        if requested_action is not None:
            return self._dispatch_selection(requested_action)

        if (
            self._held_direction_key is not None
            and self._next_direction_repeat_at_ms is not None
            and now >= self._next_direction_repeat_at_ms
        ):
            self.overlay.move_selection(
                _DIRECTION_AMOUNTS[self._held_direction_key]
            )
            # Schedule from now rather than catching up missed intervals. A
            # slow frame therefore causes at most one move, never a late burst.
            self._next_direction_repeat_at_ms = (
                now + _HELD_DIRECTION_REPEAT_MS
            )
        return None

    def _dispatch_selection(self, action):
        if action == "settings":
            self._clear_held_direction()
            self._settings_parent = self.overlay
            self.overlay = self._load_settings(
                self.screen, self._day_state, self._fullscreen_callback, self._present,
                self._font_sample,
            )
            return None
        return OptionAction.from_value(action)

    def _handle_settings_fader(self, events):
        if self.overlay.is_closing:
            if self.overlay.is_close_animation_finished():
                if self._settings_parent is None:
                    return OptionAction.RESUME
                self.overlay, self._settings_parent = self._settings_parent, None
            return None

        for event in events:
            if ((event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE)
                    or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 3)):
                self.overlay.start_close()
                return None
            if self.overlay.awaiting_intro:
                if ((event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
                        or (event.type == pygame.KEYDOWN and not getattr(event, "repeat", False)
                            and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE))):
                    self.overlay.advance_intro()
                continue
            if event.type == pygame.WINDOWLEAVE:
                self.overlay.hovered_action = None
                continue
            if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWMINIMIZED):
                self.overlay.end_drag()
                self.overlay.pressed_action = None
                self.overlay.hovered_action = None
                continue
            if event.type == pygame.MOUSEMOTION:
                self.overlay.update_hover(event.pos)
                # The native caption can consume a release outside the client.
                if not getattr(event, "buttons", (1,))[0]:
                    self.overlay.end_drag()
                    self.overlay.pressed_action = None
                elif self.overlay.dragging_fader is not None:
                    self.overlay.drag_to(event.pos)
                continue
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.overlay.update_hover(event.pos)
                self.overlay.pressed_action = self.overlay.hovered_action
                if self.overlay.pressed_action is None:
                    self.overlay.begin_drag(event.pos)
                continue
            if event.type != pygame.MOUSEBUTTONUP or event.button != 1:
                continue

            self.overlay.end_drag()
            self.overlay.update_hover(event.pos)
            action = self.overlay.pressed_action
            self.overlay.pressed_action = None
            if not action or self.overlay.hovered_action != action:
                continue
            if action == "resume":
                self.overlay.start_close()
                return None
            elif action == "reset":
                self.overlay.reset_to_defaults()
            elif action == "fullscreen":
                self.overlay.toggle_fullscreen()
            elif action in ("Ayu", "Kappa"):
                self.overlay.settings.set("dialogue_font", action)
        return None

    def _clear_held_direction(self):
        self._held_direction_key = None
        self._next_direction_repeat_at_ms = None

    def _sync_held_direction_with_keyboard(self):
        """Use current physical state as the authority when the window is focused."""
        if self._held_direction_key is None:
            return
        try:
            if not pygame.key.get_focused():
                return
            pressed = pygame.key.get_pressed()
        except pygame.error:
            # A surface-only frontend can still drive the option with events.
            return
        if not pressed[self._held_direction_key]:
            self._clear_held_direction()
