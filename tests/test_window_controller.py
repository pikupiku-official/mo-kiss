import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from unittest import mock

import pygame

from core import config
from core.runtime.native_window import WindowsWindow
from core.runtime.window_controller import WindowController
from core.runtime.window_frame import CAPTION_ACCENT, FRAME_FACE, OUTLINE, WHITE, GameWindowFrame


def test_native_ime_candidate_ui_is_enabled():
    assert os.environ["SDL_IME_SHOW_UI"] == "1"


def test_normalize_event_converts_position_and_relative_motion(monkeypatch):
    controller = WindowController(pygame.Surface((100, 100)), pygame.Surface((100, 100)))
    monkeypatch.setattr(config, "window_to_virtual_pos", lambda pos: (12, 34))
    monkeypatch.setattr(config, "WINDOW_CONTENT_WIDTH", config.VIRTUAL_WIDTH // 2)
    monkeypatch.setattr(config, "WINDOW_CONTENT_HEIGHT", config.VIRTUAL_HEIGHT // 2)
    event = pygame.event.Event(
        pygame.MOUSEMOTION,
        pos=(6, 17),
        rel=(10, 8),
        buttons=(0, 0, 0),
    )

    normalized = controller.normalize_event(event)

    assert normalized.pos == (12, 34)
    assert normalized.rel == (20, 16)


def test_virtual_to_window_rect_uses_current_letterbox_metrics(monkeypatch):
    monkeypatch.setattr(config, "WINDOW_CONTENT_WIDTH", 720)
    monkeypatch.setattr(config, "WINDOW_CONTENT_HEIGHT", 540)
    monkeypatch.setattr(config, "WINDOW_OFFSET_X", 25)
    monkeypatch.setattr(config, "WINDOW_OFFSET_Y", 40)

    actual = config.virtual_to_window_rect(pygame.Rect(200, 300, 300, 60))

    assert actual == pygame.Rect(125, 190, 150, 30)


def test_gather_events_consumes_f11_and_toggles_once(monkeypatch):
    controller = WindowController(pygame.Surface((100, 100)), pygame.Surface((100, 100)))
    controller.toggle_fullscreen = mock.Mock()
    ordinary_event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a)
    monkeypatch.setattr(
        pygame.event,
        "get",
        lambda: [
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11, repeat=False),
            ordinary_event,
        ],
    )

    events = controller.gather_normalized_events()

    controller.toggle_fullscreen.assert_called_once_with()
    assert events == [ordinary_event]


def test_present_virtual_screen_letterboxes_content(monkeypatch):
    window = pygame.Surface((200, 200))
    virtual = pygame.Surface((100, 100))
    virtual.fill((255, 0, 0))
    controller = WindowController(window, virtual)
    controller.cursor = None
    monkeypatch.setattr(config, "WINDOW_CONTENT_WIDTH", 100)
    monkeypatch.setattr(config, "WINDOW_CONTENT_HEIGHT", 100)
    monkeypatch.setattr(config, "WINDOW_OFFSET_X", 50)
    monkeypatch.setattr(config, "WINDOW_OFFSET_Y", 50)

    controller.present_virtual_screen()

    assert window.get_at((0, 0))[:3] == (0, 0, 0)
    assert window.get_at((50, 50))[:3] == (255, 0, 0)


def test_pointer_keeps_native_size_and_hotspot_on_mouse(monkeypatch):
    window = pygame.Surface((800, 600))
    virtual = pygame.Surface((100, 100))
    controller = WindowController(window, virtual)
    pointer = controller.cursor.point
    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (False, False, False))

    monkeypatch.setattr(config, "WINDOW_CONTENT_WIDTH", 720)
    monkeypatch.setattr(config, "WINDOW_CONTENT_HEIGHT", 540)
    monkeypatch.setattr(config, "WINDOW_OFFSET_X", 0)
    monkeypatch.setattr(config, "WINDOW_OFFSET_Y", 0)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (100, 100))

    controller.present_virtual_screen()

    assert pointer.get_size() == (24, 24)
    assert pointer.get_at((1, 1)).a == 255
    assert window.get_at((100, 100)) == pointer.get_at((1, 1))


def test_all_game_cursors_are_inside_composite_before_viewport_scale(monkeypatch):
    from core.runtime.composite import Composite

    pygame.display.init()
    window = pygame.display.set_mode((1300, 980))
    monkeypatch.setattr(config, "COMPOSITE_LEVEL", 3)
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: None)
    stage = pygame.Surface((640, 480))
    stage.fill((41, 79, 132))
    controller = WindowController(window, stage, pixel_size=(640, 480))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (411, 211))
    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (False, False, False))
    monkeypatch.setattr(pygame.mouse, "set_cursor", mock.Mock(side_effect=AssertionError))
    ticks = 1000
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: ticks)

    def check(sprite, hotspot):
        controller.present_virtual_screen()
        expected = stage.copy()
        expected.blit(sprite, (200 - hotspot, 100 - hotspot))
        Composite(3).apply(expected)
        assert pygame.image.tobytes(controller._pixel_frame, "RGB") == pygame.image.tobytes(expected, "RGB")
        assert pygame.image.tobytes(window.subsurface((10, 10, 1280, 960)), "RGB") == pygame.image.tobytes(
            pygame.transform.scale(expected, (1280, 960)), "RGB"
        )

    check(controller.cursor.point, 1)
    controller.cursor.press_until = ticks + 100
    check(controller.cursor.press, 1)
    controller.set_pointer_blocked(True)
    check(controller.cursor.blocked, 11)
    with controller.loading_pointer():
        check(controller.cursor.frames[0].data[1], 11)
        ticks += 1600
        check(controller.cursor.frames[16].data[1], 11)
    check(controller.cursor.blocked, 11)
    controller.set_pointer_blocked(False)
    check(controller.cursor.point, 1)


def test_loading_overrides_resize_even_while_crossing_the_frame(monkeypatch):
    pygame.display.init()
    window = pygame.display.set_mode(GameWindowFrame.outer_size((640, 480)))
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: mock.Mock())
    controller = WindowController(window, pygame.Surface((640, 480)), pixel_size=(640, 480))
    position = (0, 200)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: position)
    visible, cursor = mock.Mock(), mock.Mock()
    monkeypatch.setattr(pygame.mouse, "set_visible", visible)
    monkeypatch.setattr(pygame.mouse, "set_cursor", cursor)
    controller.present_virtual_screen()
    cursor.assert_called_once_with(pygame.SYSTEM_CURSOR_SIZEWE)
    cursor.reset_mock()
    visible.reset_mock()
    with controller.loading_pointer():
        for position in [(0, 200), (200, 200), (330, 1), (647, 508), (647, 200)]:
            controller.present_virtual_screen()
            assert any(pygame.image.tobytes(controller._pixel_frame, "RGB"))
        cursor.assert_not_called()
        visible.assert_called_once_with(False)
    controller.present_virtual_screen()
    cursor.assert_called_once_with(pygame.SYSTEM_CURSOR_SIZEWE)
    visible.assert_called_with(True)


def test_loading_without_pixel_frame_uses_native_pointer_and_restores_on_error(monkeypatch):
    window = pygame.Surface((720, 540))
    controller = WindowController(window, window)
    ticks = 1000
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: ticks)
    monkeypatch.setattr("core.runtime.window_controller.show_windows_hourglass", lambda: False)
    monkeypatch.setattr(config, "WINDOW_CONTENT_WIDTH", 720)
    monkeypatch.setattr(config, "WINDOW_CONTENT_HEIGHT", 540)
    saved = pygame.cursors.Cursor(pygame.SYSTEM_CURSOR_ARROW)
    cursor = mock.Mock()
    visible = mock.Mock()
    monkeypatch.setattr(pygame.mouse, "get_cursor", lambda: saved)
    monkeypatch.setattr(pygame.mouse, "get_visible", lambda: False)
    monkeypatch.setattr(pygame.mouse, "set_cursor", cursor)
    monkeypatch.setattr(pygame.mouse, "set_visible", visible)
    monkeypatch.setattr(pygame.mouse, "get_pos", mock.Mock(side_effect=AssertionError))
    try:
        with controller.loading_pointer():
            controller._draw_pointer()
            active = cursor.call_args.args[0]
            assert active.type == "color"
            assert active.data[0] == (11, 11)
            assert active.data[1].get_size() == (24, 24)
            assert active is controller.cursor.frames[0]
            ticks += 100
            controller._draw_pointer()
            assert cursor.call_args.args[0] is controller.cursor.frames[1]
            ticks += 1900
            controller._draw_pointer()
            assert cursor.call_args.args[0] is active
            visible.assert_called_once_with(True)
            raise RuntimeError("aborted")
    except RuntimeError as exc:
        assert str(exc) == "aborted"
    assert not controller._native_pointer
    cursor.assert_called_with(saved)
    visible.assert_called_with(False)


def test_blocked_pointer_overrides_hand_and_rejects_click_feedback(monkeypatch):
    window = pygame.Surface((100, 100))
    controller = WindowController(window, window)
    cursor = controller.cursor
    monkeypatch.setattr(pygame.mixer, "get_init", lambda: None)
    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (False, False, False))
    ticks = 1000
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: ticks)
    event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(50, 50))
    monkeypatch.setattr(pygame.event, "get", lambda: [event])
    controller.set_pointer_blocked(True)
    controller.gather_normalized_events()
    assert cursor.current(controller.pointer_blocked) == (cursor.blocked, (11, 11))
    controller.set_pointer_blocked(False)
    assert cursor.current(False) == (cursor.point, (1, 1))
    controller.gather_normalized_events()
    assert cursor.current(False) == (cursor.press, (1, 1))
    ticks += 101
    assert cursor.current(False) == (cursor.point, (1, 1))


def test_pointer_fades_out_after_mouse_stops(monkeypatch):
    window = pygame.Surface((200, 200))
    virtual = pygame.Surface((100, 100))
    controller = WindowController(window, virtual)
    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (False, False, False))
    controller._pointer_last_position = (100, 100)
    controller._pointer_last_activity_ms = 1_000

    monkeypatch.setattr(config, "WINDOW_CONTENT_WIDTH", config.VIRTUAL_WIDTH)
    monkeypatch.setattr(config, "WINDOW_CONTENT_HEIGHT", config.VIRTUAL_HEIGHT)
    monkeypatch.setattr(config, "WINDOW_OFFSET_X", 0)
    monkeypatch.setattr(config, "WINDOW_OFFSET_Y", 0)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (100, 100))

    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 1_900)
    controller._draw_pointer()
    assert controller.cursor.point.get_alpha() in (127, 128)

    window.fill((0, 0, 0))
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 2_100)
    controller._draw_pointer()
    assert window.get_at((100, 100))[:3] == (0, 0, 0)


def test_frameless_game_window_keeps_integer_viewport_on_native_resize(monkeypatch):
    native = mock.Mock()
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: native)

    pygame.display.quit()
    pygame.display.init()
    frame_size = GameWindowFrame.outer_size((640, 480))
    screen = pygame.display.set_mode(frame_size, pygame.NOFRAME | pygame.RESIZABLE)
    controller = WindowController(screen, pygame.Surface((1440, 1080)), pixel_size=(640, 480))
    assert config.WINDOW_CONTENT_WIDTH == 640
    assert config.WINDOW_OFFSET_Y > 0

    resized = pygame.Surface(GameWindowFrame.outer_size((1280, 960)))
    monkeypatch.setattr(pygame.display, "get_surface", lambda: resized)
    pygame.event.post(pygame.event.Event(pygame.WINDOWSIZECHANGED))
    controller.gather_normalized_events()
    controller.present_virtual_screen()

    assert (config.WINDOW_CONTENT_WIDTH, config.WINDOW_CONTENT_HEIGHT) == (1280, 960)
    frame = controller._frame
    buttons = frame._buttons(controller.window_surface.get_rect())
    minimize, maximize, close = buttons.values()
    assert minimize.right == maximize.left
    assert close.left - maximize.right == 3

    gap = (maximize.right + 1, close.centery)
    for event_type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(event_type, button=1, pos=gap))
    events = controller.gather_normalized_events()
    assert not any(event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) for event in events)
    assert not any(event.type == pygame.QUIT for event in controller.gather_normalized_events())

    close = close.center
    for event_type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(event_type, button=1, pos=close))
    events = controller.gather_normalized_events()
    assert not any(event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) for event in events)
    assert any(event.type == pygame.QUIT for event in controller.gather_normalized_events())


def test_fullscreen_keeps_original_display_and_restores_native_bounds(monkeypatch):
    pygame.display.init()
    size = GameWindowFrame.outer_size((640, 480))
    screen = pygame.display.set_mode(size, pygame.RESIZABLE)
    native = mock.Mock()
    initial = pygame.Rect(50, 40, *size)
    fullscreen = pygame.Rect(0, 0, 1600, 1000)
    native.bounds.return_value = initial
    native.monitor_bounds.return_value = fullscreen
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: native)
    controller = WindowController(screen, pygame.Surface((1440, 1080)), pixel_size=(640, 480))
    unexpected_mode_change = mock.Mock(side_effect=AssertionError("display must stay alive"))
    monkeypatch.setattr(pygame.display, "set_mode", unexpected_mode_change)

    controller.set_fullscreen(True)
    controller.set_fullscreen(False)

    assert native.move.call_args_list == [mock.call(fullscreen), mock.call(initial)]
    assert controller.window_surface is screen
    unexpected_mode_change.assert_not_called()


def test_minimized_window_skips_presentation_and_resumes(monkeypatch):
    pygame.display.init()
    screen = pygame.display.set_mode((640, 480))
    controller = WindowController(screen, pygame.Surface((1440, 1080)), pixel_size=(640, 480))
    pygame.event.post(pygame.event.Event(pygame.WINDOWMINIMIZED))
    controller.gather_normalized_events()
    get_surface = mock.Mock(side_effect=AssertionError("minimized surface must not be read"))
    with monkeypatch.context() as patches:
        patches.setattr(pygame.display, "get_surface", get_surface)
        assert controller.present_virtual_screen() is False
    pygame.event.post(pygame.event.Event(pygame.WINDOWRESTORED))
    controller.gather_normalized_events()
    assert controller.present_virtual_screen() is True


def test_game_pointer_and_scene_stay_inside_the_frame(monkeypatch):
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: mock.Mock())
    pygame.display.init()
    window = pygame.display.set_mode(GameWindowFrame.outer_size((640, 480)))
    virtual = pygame.Surface((1440, 1080))
    virtual.fill((255, 0, 255))
    controller = WindowController(window, virtual, pixel_size=(640, 480))
    client = controller._frame.client_rect(window.get_rect())
    controller.cursor.point.fill((0, 255, 0))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (client.x + 1, client.y + 1))
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 1_000)

    controller.present_virtual_screen()

    red, green, blue = window.get_at(client.topleft)[:3]
    assert green >= 250 and red < 8 and blue < 8
    assert window.get_at((client.x + 1, client.y - 1))[:3] == CAPTION_ACCENT
    assert window.get_at((client.right - 1, client.bottom - 1))[:3] == (255, 0, 255)
    assert window.get_at((client.right, client.bottom - 1))[:3] == WHITE


def test_maximized_button_draws_two_overlapping_windows():
    pygame.font.init()
    native = mock.Mock()
    native.bounds.return_value = pygame.Rect(0, 0, 648, 509)
    frame = GameWindowFrame(native, "モーキス", (640, 480), Path("missing-title.png"))
    surface = pygame.Surface((16, 16))
    rect = surface.get_rect()
    x, y = rect.center

    frame._button(surface, "maximize", rect, disabled=False)
    assert surface.get_at((x - 5, y - 2))[:3] == FRAME_FACE

    frame._toggle_maximized()
    frame._button(surface, "maximize", rect, disabled=False)
    assert surface.get_at((x + 4, y - 4))[:3] == OUTLINE
    assert surface.get_at((x - 5, y - 2))[:3] == OUTLINE
    assert surface.get_at((x - 4, y - 1))[:3] == OUTLINE
    assert surface.get_at((x - 2, y + 1))[:3] == FRAME_FACE
