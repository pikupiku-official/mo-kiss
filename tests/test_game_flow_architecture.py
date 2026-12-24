import os
import types

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from core.ui.option_overlay import OptionImageOverlay
from core.ui.option_subsystem import OptionAction, OptionSubsystem
from core.flow.scene_manager import SceneManager


def test_option_subsystem_owns_input_and_overlay_only_holds_visual_state(monkeypatch):
    now = [1_000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now[0])
    screen = pygame.Surface((1_440, 1_080))
    monkeypatch.setattr(
        OptionImageOverlay,
        "_load_images",
        lambda self: {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        },
    )
    subsystem = OptionSubsystem.image_option(screen)

    result = subsystem.handle_events(
        [
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN),
        ]
    )

    assert subsystem.overlay.selected_number == 2
    assert result is None
    assert subsystem.overlay.is_move_animating is True

    now[0] += 100
    result = subsystem.handle_events(
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)]
    )
    assert result is OptionAction.GO_TO_MENU


def test_option_cursor_move_consumes_shortcuts_without_switching_overlay(monkeypatch):
    monkeypatch.setattr(
        OptionImageOverlay,
        "_load_images",
        lambda self: {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        },
    )
    subsystem = OptionSubsystem.image_option(pygame.Surface((1_440, 1_080)))
    subsystem.handle_events([
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT),
    ])
    original_overlay = subsystem.overlay
    events = [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F6)]

    assert subsystem.poll_option_shortcut(events) is True
    assert events == []
    assert subsystem.overlay is original_overlay


def test_option_direction_hold_repeats_without_building_a_queue(monkeypatch):
    now = [1_000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now[0])
    monkeypatch.setattr(
        OptionImageOverlay,
        "_load_images",
        lambda self: {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        },
    )
    subsystem = OptionSubsystem.image_option(pygame.Surface((1_440, 1_080)))

    subsystem.handle_events([
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT),
    ])
    assert subsystem.overlay.selected_number == 2

    now[0] = 1_249
    subsystem.handle_events([])
    assert subsystem.overlay.selected_number == 2

    now[0] = 1_250
    subsystem.handle_events([])
    assert subsystem.overlay.selected_number == 3

    now[0] = 1_350
    subsystem.handle_events([])
    assert subsystem.overlay.selected_number == 4

    now[0] = 1_351
    subsystem.handle_events([
        pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT),
    ])
    now[0] = 2_000
    subsystem.handle_events([])
    assert subsystem.overlay.selected_number == 4


def test_option_release_discards_repeat_keydowns_without_late_movement(monkeypatch):
    now = [1_000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now[0])
    monkeypatch.setattr(
        OptionImageOverlay,
        "_load_images",
        lambda self: {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        },
    )
    subsystem = OptionSubsystem.image_option(pygame.Surface((1_440, 1_080)))
    subsystem.handle_events([
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT),
    ])

    now[0] = 1_050
    subsystem.handle_events([
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, repeat=True),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, repeat=True),
        pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT),
    ])
    now[0] = 2_000
    subsystem.handle_events([])

    assert subsystem.overlay.selected_number == 2
    assert subsystem._held_direction_key is None
    assert subsystem._next_direction_repeat_at_ms is None


def test_option_physical_key_state_cancels_hold_when_keyup_is_delayed(monkeypatch):
    now = [1_000]
    pressed = {pygame.K_RIGHT: True}
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now[0])
    monkeypatch.setattr(pygame.key, "get_focused", lambda: True)
    monkeypatch.setattr(
        pygame.key,
        "get_pressed",
        lambda: pressed,
    )
    monkeypatch.setattr(
        OptionImageOverlay,
        "_load_images",
        lambda self: {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        },
    )
    subsystem = OptionSubsystem.image_option(pygame.Surface((1_440, 1_080)))
    subsystem.handle_events([
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT),
    ])
    assert subsystem.overlay.selected_number == 2

    pressed[pygame.K_RIGHT] = False
    now[0] = 1_050
    subsystem.handle_events([])
    now[0] = 2_000
    subsystem.handle_events([])

    assert subsystem.overlay.selected_number == 2
    assert subsystem._held_direction_key is None


def test_option_independent_rapid_taps_collapse_to_final_selection(monkeypatch):
    now = [1_000]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now[0])
    monkeypatch.setattr(
        OptionImageOverlay,
        "_load_images",
        lambda self: {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        },
    )
    subsystem = OptionSubsystem.image_option(pygame.Surface((1_440, 1_080)))
    events = []
    for _ in range(4):
        events.extend(
            [
                pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT),
                pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT),
            ]
        )

    subsystem.handle_events(events)

    assert subsystem.overlay.selected_number == 6
    assert subsystem.overlay.is_move_animating is True
    assert subsystem._held_direction_key is None

    now[0] += 100
    subsystem.handle_events([])
    assert subsystem.overlay.selected_number == 6
    assert subsystem.overlay.is_move_animating is False


def test_scene_manager_cleans_up_before_entering_next_scene():
    calls = []
    first = types.SimpleNamespace(
        cleanup=lambda: calls.append("first.cleanup"),
        on_enter=lambda: calls.append("first.enter"),
    )
    second = types.SimpleNamespace(
        cleanup=lambda: calls.append("second.cleanup"),
        on_enter=lambda: calls.append("second.enter"),
    )
    manager = SceneManager()

    manager.switch_to(first, "first")
    manager.switch_to(second, "second")

    assert calls == ["first.enter", "first.cleanup", "second.enter"]
