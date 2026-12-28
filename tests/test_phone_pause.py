"""Exercise the in-game phone with a frozen virtual scene and a fake clock."""
import numpy as np
import pygame as pg
import pytest

from core.ui.option_subsystem import OptionAction, OptionSubsystem
from core.ui.phone_overlay import PhoneOverlay
from core.ui import phone_background


@pytest.fixture
def phone(monkeypatch):
    ticks = [1000]
    monkeypatch.setattr(pg.time, "get_ticks", lambda: ticks[0])
    screen = pg.Surface((1440, 1080))
    screen.fill("white")
    option = OptionSubsystem.image_option(screen, snapshot=screen.copy())
    return ticks, option


def key(code):
    return pg.event.Event(pg.KEYDOWN, key=code)


def test_period_exposure_mesh_and_depth():
    scene = pg.Surface((640, 480))
    scene.fill((136, 136, 136))
    scene.set_at((321, 240), (0, 0, 0))
    actor = pg.Surface(scene.get_size(), pg.SRCALPHA)
    far = phone_background.pause_background(scene, actor)
    actor.fill("white")
    near = phone_background.pause_background(scene, actor)
    # 25% of 136 is exactly two 17-level steps, modulated by 84% and 116%.
    assert near.get_at((0, 0)).r == 29
    assert near.get_at((1, 0)).r == 39
    assert near.get_at((321, 240)).r < far.get_at((321, 240)).r
    assert scene.get_at((0, 0)).r == 136


def test_cheek_uses_skin_for_light_only_and_respects_occlusion():
    bare = pg.Surface((18, 18), pg.SRCALPHA)
    bare.fill((251, 222, 195))
    tinted = bare.copy()
    tinted.fill((252, 211, 183))
    samples = [(pg.Rect(9, 9, 18, 18), bare, tinted)]
    rgb = np.full((24, 24, 3), (252, 211, 183), dtype=np.uint8)
    rgb[4, 4] = 0
    light = phone_background._skin_reference(rgb, samples)
    assert tuple(light[8, 8]) == (251, 222, 195)
    assert not light[4, 4].any()
    assert tuple(light[0, 0]) == (252, 211, 183)
    assert tuple(phone_background._highlights(rgb, samples)[8, 8]) == (252, 211, 183)
    assert tuple(rgb[8, 8]) == (252, 211, 183)


def test_focus_without_opencv(monkeypatch):
    scene = pg.Surface((640, 480))
    pg.surfarray.blit_array(scene, np.random.default_rng(5).integers(
        0, 256, (640, 480, 3), dtype=np.uint8))
    expected = phone_background.pause_background(scene)
    monkeypatch.setattr(phone_background, "cv2", None)
    actual = phone_background.pause_background(scene)
    assert pg.image.tobytes(expected, "RGB") == pg.image.tobytes(actual, "RGB")


def test_phone_exposures_reverse_and_frozen_scene(phone):
    ticks, option = phone
    overlay = option.overlay
    assert isinstance(overlay, PhoneOverlay)
    for t, pose in [(0, "rise2"), (119, "rise2"), (120, "rise3"), (240, "idle")]:
        ticks[0] = 1000 + t
        option.render_overlay()
        assert overlay._pose(ticks[0]) == pose
    dimmed = option.screen.get_at((0, 0))
    # White gets 25% exposure + 30% glow, then Bayer quantization and mesh.
    assert dimmed.r == dimmed.g == dimmed.b == 114
    option.screen.fill("red")
    option.render_overlay()
    assert option.screen.get_at((0, 0)) == dimmed
    option.handle_events([key(pg.K_ESCAPE)])
    assert overlay._pose(ticks[0]) == "rise3"
    ticks[0] += 120
    assert overlay._pose(ticks[0]) == "rise2"
    ticks[0] += 120
    assert option.handle_events([]) == OptionAction.RESUME


def test_phone_lcd_and_confirm_are_in_sync(phone):
    ticks, option = phone
    ticks[0] += 480
    initial = option.overlay._lcd()
    assert initial.shape == (112, 112)
    option.handle_events([key(pg.K_DOWN)])
    assert option.overlay.selected_number == 3
    assert option.overlay._pose(ticks[0]) == "down"
    assert (initial != option.overlay._lcd()).any()
    ticks[0] += 160
    assert option.handle_events([key(pg.K_RETURN)]) is None
    assert option.overlay._pose(ticks[0]) == "ok"
    ticks[0] += 159
    assert option.handle_events([]) is None
    ticks[0] += 1
    assert option.handle_events([]) == OptionAction.SAVE
    assert option.handle_events([]) is None


def test_phone_cancel_during_confirm(phone):
    ticks, option = phone
    ticks[0] += 480
    option.overlay.selected_number = 2
    option.handle_events([key(pg.K_RETURN)])
    option.handle_events([key(pg.K_ESCAPE)])
    ticks[0] += 480
    assert option.handle_events([]) == OptionAction.RESUME
