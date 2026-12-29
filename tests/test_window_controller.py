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
    monkeypatch.setattr("core.services.settings_manager.get_settings_manager", mock.Mock())
    ordinary_event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a)
    monkeypatch.setattr(
        pygame.event,
        "get",
        lambda: [
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11, repeat=False),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11, repeat=True),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11),
            pygame.event.Event(pygame.KEYUP, key=pygame.K_F11),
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


def test_loading_hourglass_only_inside_game(monkeypatch):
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
    cursor.assert_called_once_with(pygame.SYSTEM_CURSOR_ARROW)
    cursor.reset_mock()
    visible.reset_mock()
    with controller.loading_pointer():
        for position, expected in [((0, 200), pygame.SYSTEM_CURSOR_ARROW),
                                   ((200, 200), None),
                                   ((330, 10), pygame.SYSTEM_CURSOR_ARROW),
                                   ((647, 508), pygame.SYSTEM_CURSOR_ARROW),
                                   ((647, 200), pygame.SYSTEM_CURSOR_ARROW)]:
            controller.present_virtual_screen()
            assert any(pygame.image.tobytes(controller._pixel_frame, "RGB")) == (expected is None)
            visible.assert_called_with(expected is not None)
            if expected is not None:
                cursor.assert_called_with(expected)
    controller.present_virtual_screen()
    cursor.assert_called_with(pygame.SYSTEM_CURSOR_ARROW)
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


def test_fixed_frame_keeps_480p_and_ignores_edge_drags(monkeypatch):
    native = mock.Mock()
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: native)

    pygame.display.quit()
    pygame.display.init()
    frame_size = GameWindowFrame.outer_size((640, 480))
    screen = pygame.display.set_mode(frame_size, pygame.NOFRAME | pygame.RESIZABLE)
    controller = WindowController(screen, pygame.Surface((1440, 1080)), pixel_size=(640, 480))
    assert config.WINDOW_CONTENT_WIDTH == 640
    assert config.WINDOW_OFFSET_Y > 0

    pygame.event.clear()
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(kind, pos=(1, 60), button=1))
    controller.gather_normalized_events()
    assert controller._frame.drag is None
    native.move.assert_not_called()
    assert (config.WINDOW_CONTENT_WIDTH, config.WINDOW_CONTENT_HEIGHT) == (640, 480)
    frame = controller._frame
    buttons = frame._buttons(controller.window_surface.get_rect())
    minimize, maximize, close = buttons.values()
    assert minimize.right == maximize.left
    assert close.left - maximize.right == frame.gap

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


def test_caption_tracks_windows_dpi_without_resampling_the_scene(monkeypatch):
    pygame.font.init()
    dpi = 96
    monkeypatch.setattr("core.runtime.window_frame.caption_dpi", lambda: dpi)
    frame = GameWindowFrame(mock.Mock(), "モーキス", Path("missing-title.png"),
                            enter_fullscreen=mock.Mock())
    for dpi, size in ((96, (16, 14)), (120, (20, 18)), (144, (24, 21)), (192, (32, 28))):
        frame.refresh_metrics()
        bounds = pygame.Rect((0, 0), frame.outer_size((640, 480)))
        assert frame.client_rect(bounds).size == (640, 480)
        for button in frame._buttons(bounds).values():
            assert button.size == size
            assert frame._caption_rect(bounds).contains(button)


def test_client_updates_do_not_repaint_desktop(monkeypatch):
    pygame.display.init()
    native = mock.Mock()
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: native)
    window = pygame.display.set_mode(GameWindowFrame.outer_size((640, 480)))
    game = pygame.Surface((1440, 1080))
    ctrl = WindowController(window, game, pixel_size=(640, 480))
    ctrl.cursor = None
    frame = ctrl._frame
    frame.render = mock.Mock(wraps=frame.render)
    ctrl.present_virtual_screen()
    header = window.subsurface(frame._caption_rect(window.get_rect()))
    original = pygame.image.tobytes(header, "RGB")
    for color in ("red", "black", "blue"):
        game.fill(color)
        ctrl.present_virtual_screen()
        assert ctrl.update_rect == frame.client_rect(window.get_rect())
        assert pygame.image.tobytes(header, "RGB") == original
    frame.render.assert_called_once()
    frame.pressed = "close"
    ctrl.present_virtual_screen()
    assert ctrl.update_rect is None and frame.render.call_count == 2


def test_load_services_caption_without_replaying_game_clicks(monkeypatch):
    import pytest
    from main import GameApplication, _LoadingClosed
    from core.ui.loading_screen import loading_progress, refresh_loading_window

    pygame.init()
    window = pygame.display.set_mode(GameWindowFrame.outer_size((640, 480)))
    native = mock.Mock()
    native.bounds.return_value = window.get_rect()
    native.monitor_bounds.return_value = pygame.Rect(0, 0, 1920, 1080)
    monkeypatch.setattr("core.services.settings_manager.get_settings_manager", mock.Mock())
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: native)
    app = GameApplication.__new__(GameApplication)
    app.running = True
    stage = pygame.Surface((1440, 1080))
    ctrl = app.window_controller = WindowController(window, stage, pixel_size=(640, 480))
    buttons = ctrl._frame._buttons(window.get_rect())

    def click(pos):
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            pygame.event.post(pygame.event.Event(kind, pos=pos, button=1))
        refresh_loading_window()

    pygame.event.clear()
    with pytest.raises(_LoadingClosed), ctrl.loading_pointer(), loading_progress(
            screen=stage, present=ctrl.present_virtual_screen, service_window=app._service_loading_window):
        click((120, 200))
        assert not pygame.event.peek(pygame.MOUSEBUTTONDOWN)
        click(buttons["minimize"].center)
        native.minimize.assert_called_once()
        click(buttons["maximize"].center)
        native.move.assert_called_with(native.monitor_bounds.return_value)
        assert ctrl.is_fullscreen
        native.monitor_bounds.assert_called_with(work_area=False)
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
        refresh_loading_window()
        assert not ctrl.is_fullscreen
        native.move.assert_called_with(window.get_rect())
        native.pointer.side_effect = [(10, 15), (50, 35)]
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(100, 12), button=1))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(140, 32), buttons=(1, 0, 0)))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(140, 32), button=1))
        refresh_loading_window()
        native.move.assert_called_with(window.get_rect().move(40, 20))
        click(buttons["close"].center)
    assert not app.running and ctrl._loading_start is None


def test_debug_hud_reports_presented_character_resolution(monkeypatch):
    from types import SimpleNamespace
    import pytest
    from core.ui.debug_hud import DebugHud
    from dialogue.character_images import CharacterLayer, cv2

    if cv2 is None:
        pytest.skip("OpenCV renderer")
    pygame.display.init()
    window = pygame.display.set_mode((1280, 960))
    monkeypatch.setattr(WindowsWindow, "from_display", lambda: None)
    screen = pygame.Surface((1440, 1080))
    ctrl = WindowController(window, screen, pixel_size=(640, 480))
    ctrl.cursor = None
    app = SimpleNamespace(window_controller=ctrl, current_subsystem=SimpleNamespace(
        game_state={"active_characters": ["actor"]}))
    hud = DebugHud()
    ctrl.present_virtual_screen()
    assert hud.lines_for(app)[0].startswith("PORTRAIT  480p")
    layer = CharacterLayer()
    layer.stage.fill("white", (140, 180, 450, 400))
    background = pygame.transform.scale(screen, (640, 480))
    layer.present(screen, high_resolution=True)
    ctrl.present_virtual_screen((layer, background, pygame.transform.scale(screen, (640, 480))))
    assert hud.lines_for(app)[0] == "PORTRAIT  960p   VIEW  960p"


def test_fullscreen_fits_four_by_three_on_a_laptop_and_desktop():
    ctrl = WindowController(pygame.Surface((640, 480)), pygame.Surface((1440, 1080)),
                            pixel_size=(640, 480))
    ctrl.is_fullscreen = True
    for display, size, x in [((1366, 768), (1024, 768), 171),
                             ((1920, 1080), (1440, 1080), 240)]:
        ctrl._set_window_metrics(*display)
        assert (config.WINDOW_CONTENT_WIDTH, config.WINDOW_CONTENT_HEIGHT) == size
        assert (config.WINDOW_OFFSET_X, config.WINDOW_OFFSET_Y) == (x, 0)
        assert config.window_to_virtual_pos((x, 0)) == (0, 0)


def test_compact_caption_keeps_clicks_in_desktop_area(monkeypatch):
    from core.runtime.native_window import _caption_dpi

    assert _caption_dpi(96, 24) == 96
    assert _caption_dpi(96, 15.6) == 120
    assert _caption_dpi(120, 14) == 120
    assert _caption_dpi(144, 15.6) == 120
    assert _caption_dpi(144) == 120
    assert _caption_dpi(144, 27) == 144
    pygame.font.init()
    monkeypatch.setattr("core.runtime.window_frame.caption_dpi", lambda: 96)
    frame = GameWindowFrame(mock.Mock(), "モーキス", Path("missing.png"), enter_fullscreen=mock.Mock())
    bounds = pygame.Rect((0, 0), frame.outer_size((640, 480)))
    assert bounds.size == (648, 506)
    assert frame.client_rect(bounds).size == (640, 480)
    buttons = frame._buttons(bounds)
    for name, rect in buttons.items():
        assert rect.size == (16, 14)
        assert frame._hit(bounds, (rect.centerx, 1)) == name
        assert frame._hit(bounds, (rect.centerx, 21)) == name
        assert frame._hit(bounds, (rect.centerx, 22)) is None
    assert frame._hit(bounds, (buttons["close"].left - 1, 9)) is None


def test_window_signal_changes_only_with_display_mode():
    ctrl = WindowController(pygame.Surface((640, 480)), pygame.Surface((1440, 1080)),
                            pixel_size=(640, 480))
    assert ctrl._composite.level == 4
    ctrl.is_fullscreen = True
    ctrl._set_window_metrics(1920, 1080)
    assert ctrl._composite.level == 3
    ctrl.is_fullscreen = False
    ctrl._set_window_metrics(640, 480)
    assert ctrl._composite.level == 4
