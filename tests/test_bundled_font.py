import re
from pathlib import Path

import pygame as pg
import pytest

from core.ui.pixel_text import PixelText, display_char


@pytest.mark.parametrize("size", [10, 12, 14, 16, 18, 20])
def test_baseline_and_advance(size):
    face = PixelText()
    if size != 10:
        assert size in {strike[0] for strike in face._font(size).get_sizes()}
    ink = pg.Surface((size * 3, size * 2), pg.SRCALPHA)
    assert face._write(ink, 0, 0, "。", size) == size
    bounds = ink.get_bounding_rect()
    assert bounds.top >= size // 2 and bounds.bottom <= size
    assert face._write(ink, 0, 0, "あA1", size) == size * 2


def test_dialogue_characters_have_visible_ink():
    events = Path(__file__).resolve().parents[1] / "events"
    chars = {display_char(c) for path in events.glob("*.ks")
             for text in re.findall("「([^」]+)」", path.read_text(encoding="utf-8-sig"))
             for c in text if not c.isspace()}
    assert chars
    face = PixelText()
    for size in (18, 20):
        font = face._font(size)
        assert all(font.get_metrics("".join(sorted(chars))))
        assert not [c for c in chars if not font.render(c, "white")[0].get_bounding_rect()]
