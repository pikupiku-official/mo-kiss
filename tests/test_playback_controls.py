import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pygame
import pytest

from core.config import CHOICE_HIGHLIGHT_COLOR
from dialogue import controller2
from dialogue.text_renderer import TextRenderer


def state():
    renderer = TextRenderer.__new__(TextRenderer)
    renderer.auto_mode = False
    renderer.skip_mode = True
    renderer.current_text = ""
    renderer.debug = False
    return {
        "text_renderer": renderer,
        "backlog_manager": SimpleNamespace(is_showing_backlog=lambda: False, handle_input=lambda e: None),
        "choice_renderer": SimpleNamespace(is_choice_showing=lambda: False),
        "character_transitions": {"momoko": {"pending_render": True}},
        "show_text": True,
        "images": {"ui": {"auto": pygame.Surface((40, 20)), "skip": pygame.Surface((40, 20))}},
    }


@pytest.mark.parametrize("key,mode,expected", [
    (pygame.K_a, "auto_mode", True),
    (pygame.K_SPACE, "skip_mode", False),
])
def test_keyboard_toggles_work_during_a_blocking_fade(key, mode, expected):
    gs = state()
    event = pygame.event.Event(pygame.KEYDOWN, key=key, repeat=False)
    assert controller2.handle_events(gs, None, events=[event])
    assert getattr(gs["text_renderer"], mode) is expected


def test_mouse_can_stop_skip_during_a_blocking_fade(monkeypatch):
    gs = state()
    monkeypatch.setattr(controller2, "get_ui_button_positions", lambda screen: {"auto": (0, 0), "skip": (100, 0)})
    controller2.handle_mouse_click(gs, (105, 5), None)
    assert gs["text_renderer"].skip_mode is False


def test_repeated_keydown_cannot_undo_a_toggle(monkeypatch):
    gs = state()
    gs["character_transitions"].clear()
    events = [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, repeat=repeat) for repeat in (False, True)]
    controller2.handle_events(gs, None, events=events)
    assert gs["text_renderer"].auto_mode is True


def test_skip_stops_during_fade_without_advancing(monkeypatch):
    gs = state()
    controller2.handle_events(gs, None, events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert not gs["text_renderer"].skip_mode
    assert gs["character_transitions"]["momoko"]["pending_render"]
    gs["text_renderer"].skip_mode = True
    monkeypatch.setattr(controller2, "get_ui_button_positions", lambda screen: {})
    controller2.handle_mouse_click(gs, (1, 1), None)
    assert not gs["text_renderer"].skip_mode


def test_skip_never_extends_short_effects_or_jumps_in_a_long_fade(monkeypatch):
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 500)
    short = {"end_time": 550}
    gs = {"ir_active_anims": [short]}
    controller2._ir_fast_forward_animations(gs, 300)
    assert short["end_time"] == 550 and not gs.get("ir_fast_forward_until")
    gs["ir_active_anims"].append({"end_time": 1000})
    gs["fade_state"] = {"active": True, "start_time": 0, "duration": 1000}
    controller2._ir_fast_forward_animations(gs, 300)
    assert [a["end_time"] for a in gs["ir_active_anims"]] == [550, 800]
    fade = gs["fade_state"]
    assert (500 - fade["start_time"]) / fade["duration"] == 0.5
    assert fade["start_time"] + fade["duration"] == 800


def test_active_button_is_visible_and_scaled_surfaces_are_reused(monkeypatch):
    gs = state()
    screen = pygame.Surface((200, 50))
    monkeypatch.setattr(controller2, "get_ui_button_positions", lambda screen: {"auto": (10, 10), "skip": (100, 10)})
    controller2.draw_playback_controls(gs, screen)
    cached = gs["_playback_button_surfaces"]["skip"][1]
    assert screen.get_at((98, 10))[:3] == CHOICE_HIGHLIGHT_COLOR
    controller2.draw_playback_controls(gs, screen)
    assert gs["_playback_button_surfaces"]["skip"][1] is cached
