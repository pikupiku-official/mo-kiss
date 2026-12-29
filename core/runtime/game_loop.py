"""Pygame frame orchestration for the game application."""

import traceback

import pygame

from core.config import DEBUG, GAME_FPS, DEBUG_TOGGLE_KEY, get_configured_key
from core.ui.debug_hud import get_debug_hud
from core.runtime.window_controller import finish_present


class GameLoop:
    """Drive input, updates, rendering, and presentation for one application."""

    def __init__(self, application, *, dialogue_type):
        self.application = application
        self._dialogue_type = dialogue_type

    def run(self) -> bool:
        while self.application.running:
            try:
                self.run_frame()
            except Exception as exc:
                print(f"❌ ゲームループエラー: {exc}")
                if DEBUG:
                    traceback.print_exc()
                return False
        return True

    def run_frame(self) -> None:
        app = self.application
        events = app._gather_normalized_events()
        if any(getattr(event, "type", None) == pygame.QUIT for event in events):
            app.running = False
            return
        self._handle_debug_shortcut(events)

        if getattr(app, "slot_screen", None):
            self._run_slot_frame(events)
        elif app.option_subsystem:
            self._run_option_frame(events)
        elif app.current_subsystem:
            if self._run_option_shortcut_frame(events):
                return
            self._run_subsystem_frame(events)

        virtual_screen = getattr(app, "virtual_screen", None)
        slots = getattr(app, "slot_screen", None) or app.current_subsystem
        if virtual_screen is not None and getattr(slots, "phase", None) not in ("inserting", "access", "black"):
            get_debug_hud().render(virtual_screen, app)
        finish_present(app._present_virtual_screen())
        app.clock.tick(GAME_FPS)

    def _handle_debug_shortcut(self, events) -> None:
        """F8 is global, except while an IME composition owns that key."""
        app = self.application
        subsystem = getattr(app, "current_subsystem", None)
        composing = False
        if (
            getattr(subsystem, "state", None)
            == getattr(subsystem, "NAME_INPUT", None)
        ):
            composing = any(
                field.is_composing
                for field in getattr(subsystem, "text_inputs", {}).values()
            )

        remaining = []
        for event in events:
            if (
                not composing
                and getattr(event, "type", None) == pygame.KEYDOWN
                and getattr(event, "key", None)
                == get_configured_key(DEBUG_TOGGLE_KEY)
                and not getattr(event, "repeat", False)
            ):
                get_debug_hud().toggle()
                continue
            remaining.append(event)
        events[:] = remaining

    def _run_slot_frame(self, events) -> None:
        app = self.application
        slot_result = app.slot_screen.handle_events(events)
        if slot_result:
            app._handle_slot_result(slot_result)

        if app.slot_screen:
            app.slot_screen.render()
        elif app.option_subsystem:
            self._render_option()
        elif app.current_subsystem:
            app.current_subsystem.render()

    def _run_option_frame(self, events) -> None:
        app = self.application
        app._poll_option_shortcut(events)
        # OPTION pauses subsystem updates while its BGM keeps playing.
        result = app.option_subsystem.handle_events(events)
        if result:
            app._handle_overlay_result(result)
        if app.option_subsystem:
            self._render_option()
        elif app.current_subsystem:
            app.current_subsystem.render()

    def _render_option(self) -> None:
        app = self.application
        if app.current_subsystem and not getattr(app.option_subsystem, "uses_snapshot", False):
            app.current_subsystem.render()
        app.option_subsystem.render_overlay()

    def _run_option_shortcut_frame(self, events) -> bool:
        app = self.application
        if not app._poll_option_shortcut(events):
            return False
        if app.option_subsystem:
            self._render_option()
        elif app.current_subsystem:
            app.current_subsystem.render()
        virtual_screen = getattr(app, "virtual_screen", None)
        if virtual_screen is not None:
            get_debug_hud().render(virtual_screen, app)
        finish_present(app._present_virtual_screen())
        app.clock.tick(GAME_FPS)
        return True

    def _run_subsystem_frame(self, events) -> None:
        app = self.application
        if isinstance(app.current_subsystem, self._dialogue_type):
            app._queue_events_for_dialogue(events)
            result = app.current_subsystem.handle_events()
        else:
            result = app.current_subsystem.handle_events(events)
        if result:
            app._handle_transition(result)
            # The door animation restores the menu before opening settings.
            # Present the new overlay in this same frame.
            if app.option_subsystem:
                self._render_option()
                return
        if app.current_subsystem:
            app.current_subsystem.update()
        if app.current_subsystem:
            app.current_subsystem.render()
