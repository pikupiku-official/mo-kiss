import numpy as np
import pygame
import pytest

from core.ui.classic import CLASSIC_SIZE
from dialogue import character_images as ci
from dialogue.character_manager import _blit_crossfade, draw_characters


def test_no_opencv_keeps_legacy_sampling(monkeypatch):
    monkeypatch.setattr(ci, 'cv2', None)
    state = {'screen': pygame.Surface((1440, 1080)), 'image_manager': object()}
    assert not ci.character_images(state).area_sampling


@pytest.mark.skipif(ci.cv2 is None, reason="OpenCV renderer")
def test_classic_round_trip_and_layer_cache(monkeypatch):
    layer = ci.CharacterLayer()
    screen = pygame.Surface(layer.stage.get_size())
    expected = np.random.default_rng(42).integers(0, 256, (480, 640, 4), dtype=np.uint8)
    expected[:, :, 3] = 255
    expected[:10] = 0
    calls = []

    def resolve(raw):
        calls.append(True)
        return expected

    monkeypatch.setattr(layer, 'resolve', resolve)
    for color in [(5, 9, 11), (160, 200, 255)]:
        screen.fill(color)
        layer.present(screen)
        result = pygame.transform.scale(screen, CLASSIC_SIZE)
        assert result.get_at((0, 0))[:3] == color
        rgb = pygame.surfarray.array3d(result).transpose(1, 0, 2)
        assert np.array_equal(rgb[10:], expected[10:, :, 2::-1])
    assert len(calls) == 1
    layer.stage.set_at((700, 400), (255, 0, 0, 255))
    layer.present(screen)
    assert len(calls) == 2


@pytest.mark.skipif(ci.cv2 is None, reason="OpenCV renderer")
def test_area_average_keeps_transparent_rgb_out_and_boosts_ink():
    raw = np.zeros((1080, 1440, 4), np.uint8)
    raw[:, :, 0] = 255
    raw[:, 721:] = (0, 0, 200, 255)
    raw[:, 901:905, 2] = 80
    result = ci.CharacterLayer.resolve(raw)
    raw[:, :721, 0] = 0
    assert np.array_equal(result, ci.CharacterLayer.resolve(raw))
    assert (result[:, :, 2] <= result[:, :, 3]).all()
    assert 0 < result[10, 320, 3] < 255
    assert result[10, 401, 2] < 80


@pytest.mark.skipif(ci.cv2 is None, reason="OpenCV renderer")
def test_crossfade_keeps_unchanged_pixels_and_straight_alpha():
    old = pygame.Surface((10, 8), pygame.SRCALPHA)
    old.fill((149, 84, 37, 255))
    new = old.copy()
    new.fill((0, 0, 0, 0), (0, 0, 4, 8))
    for progress in (0.22, 0.44, 0.50, 0.67, 0.89):
        layer = pygame.Surface((8, 8), pygame.SRCALPHA)
        _blit_crossfade(layer, old, (-2, 0), new, (-2, 0), progress)
        assert layer.get_at((6, 3)) == old.get_at((8, 3))
        r, g, b, a = layer.get_at((0, 3))
        assert abs(a - 255 * (1-progress)) <= 1
        assert abs(r - 149) <= 5


@pytest.mark.skipif(ci.cv2 is None, reason="OpenCV renderer")
def test_draw_restores_screen_after_failed_character(monkeypatch):
    screen = pygame.Surface((1440, 1080))
    state = {'screen': screen, 'image_manager': object(), 'active_characters': ['actor']}

    def fail(st):
        assert st['screen'] is not screen
        raise ValueError("test failure")

    monkeypatch.setattr('dialogue.character_manager._draw_character_scene', fail)
    with pytest.raises(ValueError, match="test failure"):
        draw_characters(state)
    assert state['screen'] is screen


@pytest.mark.skipif(ci.cv2 is None, reason="OpenCV renderer")
def test_portrait_detail_preserves_classic_background_and_ui_fringe():
    from core.runtime.composite import Composite
    from core.runtime.portrait import PortraitDetail, SIZE

    layer = ci.CharacterLayer()
    screen = pygame.Surface(layer.stage.get_size())
    layer.stage.fill("white", (450, 180, 450, 450))
    layer.stage.fill("black", (600, 180, 3, 450))
    detail = PortraitDetail()
    composite = Composite()
    for color in ["red", "blue"]:
        screen.fill(color)
        background = pygame.transform.scale(screen, CLASSIC_SIZE)
        layer.present(screen, high_resolution=True)
        before = pygame.transform.scale(screen, CLASSIC_SIZE)
        final = before.copy()
        final.set_at((267, 120), "green")
        detail.prepare(layer, background, before, final, composite)
        composite.apply(final)
        actual = pygame.surfarray.array3d(detail.overlay(final))
        base = pygame.surfarray.array3d(pygame.transform.scale(final, SIZE))
        assert np.array_equal(actual[:384], base[:384])
        assert np.array_equal(actual[526:544, 240:242], base[526:544, 240:242])
        assert np.any(actual[526:544, 260] != base[526:544, 260])
        # RCA must still spread the thin dark line to adjacent samples.
        assert 0 < actual[531, 260, 0] < 255
    assert layer.revision == 1
    layer.present(screen)
    assert layer.revision == 2 and layer.pose_960 is None


@pytest.mark.skipif(ci.cv2 is None, reason="OpenCV renderer")
def test_fade_and_movie_keep_fine_pose_without_leaking_through_opaque_effects():
    from core.runtime.composite import Composite
    from core.runtime.portrait import PortraitDetail

    layer = ci.CharacterLayer()
    screen = pygame.Surface(layer.stage.get_size())
    background = pygame.Surface(CLASSIC_SIZE)
    layer.stage.fill("white", (450, 180, 450, 450))
    layer.stage.fill("black", (600, 180, 3, 450))
    layer.present(screen, high_resolution=True)
    detail, composite = PortraitDetail(), Composite()

    def render(alpha=0, film=False):
        before = pygame.transform.scale(screen, CLASSIC_SIZE)
        veil = movie = None
        if alpha:
            dark = pygame.Surface(CLASSIC_SIZE)
            dark.set_alpha(alpha)
            before.blit(dark, (0, 0))
            veil = ((0, 0, 0), alpha)
        if film:
            image = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
            image.fill("blue", (0, 0, 1440, 230))
            before.blit(pygame.transform.scale(image, CLASSIC_SIZE), (0, 0))
            movie = (image, (0, 0))
        final = before.copy()
        detail.prepare(layer, background, before, final, composite, movie, veil)
        composite.apply(final)
        result = pygame.surfarray.array3d(detail.overlay(final))
        for size in (CLASSIC_SIZE, (1024, 768), (1440, 1080)):
            scaled = detail.fit(final, size)
            assert scaled.get_size() == size
            assert scaled.get_at((0, 0)) == final.get_at((0, 0))
        return result.astype(np.int16)

    clear = render()
    assert not render(255).any()
    assert np.max(np.abs(render(1) - clear)) <= 5
    rainy = render(film=True)
    assert rainy[530, 190, 2] > 250 and rainy[530, 190, 0] < 5
    assert np.array_equal(rainy[:, 230:], clear[:, 230:])
    assert np.array_equal(render(), clear)
    assert layer.revision == 1
