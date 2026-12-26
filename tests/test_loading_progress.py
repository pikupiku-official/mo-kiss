"""Loading percentages follow completed work and stay scoped to loading."""

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from core.ui import loading_screen
from dialogue.character_images import prepare_character_images


@pytest.fixture
def reports(monkeypatch):
    rows = []
    monkeypatch.setattr(loading_screen, "_loading_screen", SimpleNamespace(
        show=lambda message, progress=None: rows.append((message, progress)),
    ))
    return rows


def test_hourglass_refreshes_without_a_new_progress_segment(monkeypatch):
    pygame.init()
    pygame.display.set_mode((640, 480))
    ticks = 0
    frames = []
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: ticks)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (55, 50))
    try:
        with loading_screen.loading_progress(
            "Loading", pygame.Surface((640, 480)), present=lambda: frames.append(ticks)
        ):
            for ticks in (1, 50, 100, 105, 200):
                loading_screen.report_loading_progress(1)
            assert frames == [0, 100, 200]
    finally:
        pygame.quit()


def test_progress_does_not_regress_or_outlive_its_loading_screen(reports):
    with loading_screen.loading_progress("Loading"):
        loading_screen.report_loading_progress(42.8)
        loading_screen.report_loading_progress(42.9)
        loading_screen.report_loading_progress(10)
        loading_screen.report_loading_progress(88)
    loading_screen.report_loading_progress(50)
    assert reports == [("Loading", percent) for percent in (0, 42, 88, 100)]


def test_failed_load_does_not_report_completion(reports):
    with pytest.raises(ValueError):
        with loading_screen.loading_progress("Loading"):
            loading_screen.report_loading_progress(30)
            raise ValueError("failed load")
    loading_screen.report_loading_progress(70)
    assert reports == [("Loading", 0), ("Loading", 30)]


def test_nested_transition_restores_the_parent_progress(reports):
    with loading_screen.loading_progress("Outer"):
        loading_screen.report_loading_progress(40)
        with loading_screen.loading_progress("Inner"):
            loading_screen.report_loading_progress(80)
        loading_screen.report_loading_progress(60)
    assert reports == [
        ("Outer", 0), ("Outer", 40), ("Inner", 0), ("Inner", 80),
        ("Inner", 100), ("Outer", 60), ("Outer", 100),
    ]


def test_preparing_character_images_reports_intermediate_work(reports):
    source = pygame.Surface((10, 10), pygame.SRCALPHA)
    source.fill((255, 255, 255, 255))
    state = {
        "image_manager": SimpleNamespace(get_image=lambda *args: source),
        "ir_data": {"steps": [{"actions": [{
            "action": "chara_show", "target": "actor",
            "params": {"torso": "body", "eye": "open", "mouth": "smile"},
        }]}]},
    }
    with loading_screen.loading_progress("Loading"):
        prepare_character_images(state)
        # The repeated cached preparation must not restart the percentage.
        prepare_character_images(state)
    percentages = [percent for _, percent in reports]
    assert percentages[0] == 0 and percentages[-1] == 100
    assert percentages == sorted(set(percentages))
    assert len([percent for percent in percentages if 25 < percent < 95]) >= 2
    assert len(state["_character_images"].images) == 3


def test_segmented_progress_uses_presenter_and_preserves_quit(monkeypatch):
    pygame.init()
    pygame.display.set_mode((648, 509))
    stage = pygame.Surface((1440, 1080))
    frames = []

    def present():
        frames.append(pygame.transform.scale(stage, (640, 480)))
        return True

    try:
        pygame.event.clear()
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        with loading_screen.loading_progress(loading_screen.event_loading_label, stage, present=present):
            for n in (10, 50, 51, 95):
                loading_screen.report_loading_progress(n)
        assert len(frames) == 5
        for frame, expected in zip(frames, (0, 2, 12, 22, 24)):
            assert sum(frame.get_at((201 + i * 10, 238)).r == 255 for i in range(24)) == expected
        def tip_pixels(frame):
            return pygame.image.tobytes(frame.subsurface((0, 285, 640, 60)), "RGB")
        assert any(tip_pixels(frames[0]))
        assert len({tip_pixels(frame) for frame in frames}) == 1
        assert pygame.event.peek(pygame.QUIT)
    finally:
        pygame.quit()


def test_loading_tip_cycles_and_width(monkeypatch):
    from core.ui import loading_tips
    monkeypatch.setattr(loading_tips, "_remaining", [])
    monkeypatch.setattr(loading_tips, "_last", None)
    tips = [loading_tips.next_tip() for _ in range(20)]
    assert len(set(tips[:10])) == len(set(tips[10:])) == 10
    assert tips[9] != tips[10]
    pygame.font.init()
    face = loading_screen.PixelText()
    for tip in tips:
        lines = loading_screen.tip_lines(tip)
        assert "".join(lines) == tip
        assert len(lines) <= 2
        assert all(face.label(line, size=18).get_width() <= 592 for line in lines)
