"""Regression checks for 480p presentation and offline background selection."""
import os

import pygame

from core.runtime.composite import Composite
from core.services.background_cache import graded_path
from dialogue.background_manager import get_scaled_background


def test_composite_spreads_chroma_horizontally_and_releases_surface():
    frame = pygame.Surface((640, 480), depth=32)
    frame.set_at((300, 200), (255, 0, 0))
    Composite(3).apply(frame)
    assert not frame.get_locked()
    assert frame.get_at((300, 201))[:3] == (0, 0, 0)
    assert 0 < frame.get_at((303, 200)).r < frame.get_at((300, 200)).r < 255


def test_stage_round_trip_preserves_dither_before_composite():
    bg = pygame.Surface((640, 480))
    bg.fill((55, 61, 93))
    for x in range(0, 640, 3):
        pygame.draw.line(bg, (225, 211, 177), (x, 0), (639 - x, 479))
    stage = get_scaled_background(bg, 1440, 1080)
    final = pygame.transform.scale(stage, (640, 480))
    assert pygame.image.tobytes(final, "RGB") == pygame.image.tobytes(bg, "RGB")


def test_cache_falls_back_when_missing_or_stale(tmp_path):
    original = tmp_path / "images/BG/road.jpg"
    original.parent.mkdir(parents=True)
    original.touch()
    assert graded_path(tmp_path, original) == original
    cached = tmp_path / "outputs/backgrounds-480/BG/road.jpg.png"
    cached.parent.mkdir(parents=True)
    cached.touch()
    assert graded_path(tmp_path, original) == str(cached)
    os.utime(cached, (100, 100))
    assert graded_path(tmp_path, original) == original


def test_composite_without_opencv_reuses_only_unchanged_rows(monkeypatch):
    from core.runtime import composite

    source = pygame.Surface((640, 480), depth=32)
    source.fill((92, 117, 155))
    pygame.draw.circle(source, (250, 11, 50), (318, 100), 74)
    accelerated = Composite(3) if composite.cv2 is not None else None
    monkeypatch.setattr(composite, "cv2", None)
    fallback = Composite(3)
    for y in (0, 0, 479, 100):
        pygame.draw.line(source, (33, 155, 99), (11, y), (430, y))
        actual, expected = source.copy(), source.copy()
        fallback.apply(actual)
        (accelerated or Composite(3)).apply(expected)
        assert not actual.get_locked()
        assert pygame.image.tobytes(actual, "RGB") == pygame.image.tobytes(expected, "RGB")
