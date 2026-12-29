"""Exercise the in-game phone with a frozen virtual scene and a fake clock."""
import numpy as np
import pygame as pg
import pytest

from core.ui.option_subsystem import OptionAction, OptionSubsystem
from core.ui.phone_overlay import PhoneOverlay
from core.ui import phone_background
from core.ui.ballerburg import Ballerburg
from core.ui.phone_overlay import GAME_CODE
from core.ui.mystery_house import MysteryHouse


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


def test_mystery_house_short_edition(phone, monkeypatch):
    ticks, option = phone
    ticks[0] += 480
    tones = []
    monkeypatch.setattr("core.ui.phone_overlay.beep", tones.append)
    option.handle_events([key(k) for k in GAME_CODE])
    option.handle_events([key(pg.K_UP), key(pg.K_RETURN)])
    assert tones == ["unlock", "key", "ok"]
    game = option.overlay.game
    assert isinstance(game, MysteryHouse)
    option.render_overlay()
    assert option.overlay._lcd()[:, 14:69].any()

    def follow(route):
        for target in route.split():
            index = next(i for i, action in enumerate(game.actions) if action[1] == target)
            for _ in range((index - game.index) % len(game.actions)):
                option.handle_events([key(pg.K_RIGHT)])
            option.handle_events([key(pg.K_RETURN)])
            option.overlay._lcd()

    follow("porch letter hall dining fire")
    assert game.room == "dining" and game.message
    follow("hall kitchen +matches hall dining fire rug")
    assert game.room == "burn"
    follow("yard")
    assert not game.items
    follow("porch hall kitchen +matches +knife +water hall dining fire rug +small")
    follow("landing bath +towel landing study switch passage cellar +key brick hole +gems")
    follow("tree scope +trap tree hole cellar passage landing attic store +gun attic tower safe")
    follow("attic landing hall exit win")
    assert game.room == "win"
    option.render_overlay()
    option.handle_events([key(pg.K_ESCAPE)])
    assert tones[-1] == "back" and option.overlay.game is None


def test_ballerburg_match_and_exit(phone):
    ticks, option = phone
    ticks[0] += 480
    overlay = option.overlay
    option.handle_events([key(k) for k in GAME_CODE])
    option.render_overlay()
    option.handle_events([key(pg.K_RETURN)])
    game = overlay.game
    assert isinstance(game, Ballerburg)
    game.wind = 0
    game.rng.seed(1)
    option.handle_events([key(pg.K_UP), key(pg.K_LEFT), key(pg.K_RETURN)])
    assert (game.angle, game.powder) == (46, 11)
    option.handle_events([key(pg.K_LEFT)])
    assert game.powder == 11
    ticks[0] += 400
    option.render_overlay()
    assert game.frame > 0
    ticks[0] += 5000
    option.render_overlay()
    assert game.hp == [2, 1]
    ticks[0] += 800
    option.render_overlay()
    assert game.cpu and game.path
    ticks[0] += 5000
    option.render_overlay()
    ticks[0] += 800
    option.render_overlay()
    assert not game.cpu and not game.path
    option.handle_events([key(pg.K_RETURN)])
    ticks[0] += 5000
    option.render_overlay()
    assert game.hp[1] == 0
    option.handle_events([key(pg.K_RETURN)])
    assert overlay.game.hp == [2, 2]
    option.handle_events([key(pg.K_ESCAPE)])
    assert overlay.game is None and overlay.game_index == 0
    option.handle_events([key(pg.K_ESCAPE)])
    assert overlay.game_index is None and not overlay.is_closing


def test_ballerburg_wind_and_mountain():
    game = Ballerburg()
    game.wind = -25
    assert game._trajectory(45, 12)[1]
    game.wind = 25
    assert not game._trajectory(45, 12)[1]
    path, hit = game._trajectory(10, 12)
    assert not hit and 25 < path[-1][0] < 56


def test_phone_hidden_puzzle(phone):
    ticks, option = phone
    ticks[0] += 480
    overlay = option.overlay
    menu = overlay._lcd()
    code = [pg.K_UP, pg.K_UP, pg.K_DOWN, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT,
            pg.K_LEFT, pg.K_RIGHT, pg.K_b, pg.K_a]
    option.handle_events([key(k) for k in code[:-1]] + [key(pg.K_b)])
    assert overlay.game is None
    for k in code:
        ticks[0] += 40
        assert option.handle_events([key(k)]) is None
    assert overlay.game_index == 0
    option.handle_events([key(pg.K_DOWN), key(pg.K_RETURN)])
    puzzle = overlay.game
    assert not puzzle.solved and sorted(puzzle.tiles) == list(range(16))
    assert np.array_equal(menu[:, :14], overlay._lcd()[:, :14])
    assert np.array_equal(menu[:, 98:], overlay._lcd()[:, 98:])
    option.render_overlay()
    puzzle.tiles = [*range(1, 13), 0, 13, 14, 15]
    option.handle_events([key(pg.K_LEFT), key(pg.K_DOWN)])
    assert puzzle.moves == 0
    option.handle_events([key(pg.K_RIGHT) for _ in range(3)])
    option.render_overlay()
    assert puzzle.solved and puzzle.moves == 3
    option.handle_events([key(pg.K_LEFT)])
    assert puzzle.solved
    option.handle_events([key(pg.K_RETURN)])
    assert not overlay.game.solved and overlay.game.moves == 0
    option.handle_events([key(pg.K_ESCAPE)])
    assert overlay.game is None and not overlay.is_closing
    assert option._held_direction_key is None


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
