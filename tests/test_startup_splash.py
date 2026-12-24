import os
import subprocess
import sys
import textwrap
from pathlib import Path
from unittest.mock import Mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from core.ui.option_subsystem import OptionAction, OptionSubsystem
from core.ui.startup_splash import StartupSplash


@pytest.fixture
def splash():
    pygame.display.quit()
    art = Path(__file__).resolve().parents[1] / "images" / "UI" / "title.png"
    yield StartupSplash(art)
    pygame.display.quit()


def mouse(event_type):
    return pygame.event.Event(event_type, button=1, pos=(25, 25))


def test_splash_waits_for_a_fresh_click_after_loading(splash, monkeypatch):
    batches = [
        [mouse(pygame.MOUSEBUTTONDOWN), mouse(pygame.MOUSEBUTTONUP)],
        [mouse(pygame.MOUSEBUTTONUP)],
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)],
        [],
        [mouse(pygame.MOUSEBUTTONDOWN), mouse(pygame.MOUSEBUTTONUP)],
    ]
    pending = Mock(side_effect=batches)
    monkeypatch.setattr(pygame.event, "get", pending)

    assert splash.wait_for_click()
    assert pending.call_count == len(batches)
    assert pygame.display.get_surface().get_size() == (420, 240)


def test_splash_option_consumes_clicks_until_closed(splash, monkeypatch):
    option = Mock()
    option.handle_events.side_effect = (None, OptionAction.RESUME)
    image_option = Mock(return_value=option)
    monkeypatch.setattr(OptionSubsystem, "image_option", image_option)
    batches = [
        [],
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F6)],
        [mouse(pygame.MOUSEBUTTONDOWN), mouse(pygame.MOUSEBUTTONUP)],
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)],
        [mouse(pygame.MOUSEBUTTONDOWN), mouse(pygame.MOUSEBUTTONUP)],
    ]
    pending = Mock(side_effect=batches)
    monkeypatch.setattr(pygame.event, "get", pending)

    assert splash.wait_for_click()
    assert pending.call_count == len(batches)
    image_option.assert_called_once()
    assert option.handle_events.call_count == 2


def test_splash_quit_cancels_startup(splash, monkeypatch):
    events = Mock(side_effect=([], [pygame.event.Event(pygame.QUIT)]))
    monkeypatch.setattr(pygame.event, "get", events)

    assert splash.wait_for_click() is False


def test_cli_paints_splash_before_artwork_and_runtime_imports():
    script = textwrap.dedent("""
        import runpy
        import sys

        import pygame

        painted = []
        load_image = pygame.image.load
        flip = pygame.display.flip

        def record_paint():
            flip()
            painted.append(pygame.display.get_surface().get_size())

        def check_artwork_load(path, *args, **kwargs):
            assert painted == [(420, 240)], painted
            return load_image(path, *args, **kwargs)

        class CheckRuntimeImport:
            def find_spec(self, fullname, path=None, target=None):
                if fullname == "core.config":
                    assert painted == [(420, 240), (420, 240)], painted
                    print("splash painted before importing core.config")
                    raise SystemExit(0)

        pygame.display.flip = record_paint
        pygame.image.load = check_artwork_load
        sys.meta_path.insert(0, CheckRuntimeImport())
        runpy.run_path("main.py", run_name="__main__")
        raise AssertionError("runtime import was not observed")
    """)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "SDL_VIDEODRIVER": "dummy", "PYGAME_HIDE_SUPPORT_PROMPT": "1"},
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert "splash painted before importing core.config" in result.stdout
