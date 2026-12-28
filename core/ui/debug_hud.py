"""Small extensible in-game diagnostics HUD."""

from __future__ import annotations

import pygame

from core.config import DEBUG_COLOR


class DebugHud:
    def __init__(self):
        self.enabled = False

    def toggle(self):
        self.enabled = not self.enabled
        return self.enabled

    def lines_for(self, application):
        lines = []
        subsystem = getattr(application, "current_subsystem", None)
        game_state = getattr(subsystem, "game_state", None)
        if not isinstance(game_state, dict):
            return lines
        controller = getattr(application, "window_controller", None)
        height = getattr(controller, "last_scene_height", None)
        if height and game_state.get("active_characters"):
            cg = game_state.get("cg_state") or {}
            if not (cg.get("storage") or cg.get("transition")):
                from core import config
                lines.append(f"PORTRAIT  {height}p   VIEW  {config.WINDOW_CONTENT_HEIGHT}p")
        try:
            from dialogue.controller2 import is_input_blocked

            lines.append(f"INPUT BLOCKED  {str(is_input_blocked(game_state)).lower()}")
        except Exception:
            pass
        return lines

    def render(self, surface, application):
        if not self.enabled:
            return
        lines = self.lines_for(application)
        if not lines:
            return
        from core.ui.classic import system_pixel_font
        font = system_pixel_font(25)
        color = DEBUG_COLOR
        y = 10
        for line in lines:
            rendered = font.render(str(line), True, color)
            surface.blit(rendered, (10, y))
            y += rendered.get_height() + 2


_debug_hud = DebugHud()


def get_debug_hud():
    return _debug_hud
