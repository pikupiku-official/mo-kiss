"""Keyboard entry for the fixed-day title card."""
from datetime import timedelta
from os.path import commonprefix
from pathlib import Path

import numpy as np
import pygame as pg

from core.path_utils import get_project_root
from core.services.settings_manager import get_settings_manager
from core.ui.pixel_text import PixelText


def _keys():
    if not pg.mixer.get_init():
        return {}
    try:
        source = pg.mixer.Sound(str(Path(get_project_root()) / "sounds/ses/キーボード1.mp3"))
        rate = pg.mixer.get_init()[0]
        samples = pg.sndarray.array(source)[round(rate * .064):round(rate * .222)]
        keys = {}
        for key, speed, gain in (("type", 1, .48), ("erase", .88, .54), ("enter", .72, .8)):
            indices = np.arange(0, len(samples), speed).astype(int)
            sound = pg.sndarray.make_sound(samples[indices])
            sound.set_volume(gain)
            keys[key] = sound
        return keys
    except (OSError, pg.error, ValueError):
        return {}


class DateCard:
    HOLD_MS = 1280
    FADE_MS = 1040
    # Fixed thresholds keep erased pixels from flashing back on later frames.
    _GRAIN = np.random.default_rng(1999).integers(0, 255, (176, 32), dtype=np.uint8)

    def __init__(self, day, first_day):
        self.target = day.strftime("%Y/%m/%d")
        old = "" if first_day else (day - timedelta(days=1)).strftime("%Y/%m/%d")
        self.text = old
        self.steps = []
        common = len(commonprefix((old, self.target)))
        for n in range(len(old) - 1, common - 1, -1):
            self.steps.append((old[:n], "erase", 195))
        for i in range(common, len(self.target)):
            delay = (155, 170, 140, 225, 180, 150, 220, 175, 155, 240)[i]
            self.steps.append((self.target[:i+1], "type", delay))
        self.steps.extend([(self.target, "hide", 200), (self.target, "blink", 210),
                           (self.target, "enter", self.HOLD_MS)])
        self.cursor = True
        self.keys = _keys()
        self.channel = None
        self.due = None
        self.start_delay = 260 if first_day else 500
        self.opacity = 255
        self.font = PixelText()
        self.font.font_path = str(Path(get_project_root()) / "fonts/MokissDate.ttf")

    def stop(self):
        if self.channel and pg.mixer.get_init() and self.channel.get_sound() in self.keys.values():
            self.channel.stop()
        self.channel = None

    def tick(self):
        now = pg.time.get_ticks()
        if self.due is None:
            self.due = now + self.start_delay
        if not self.steps:
            progress = min(1.0, max(0.0, (now - self.due) / self.FADE_MS))
            self.opacity = round(255 * (1 - progress * progress * (3 - 2 * progress)))
            return progress >= 1
        if now < self.due:
            return False
        self.text, action, delay = self.steps.pop(0)
        self.cursor = action not in ("hide", "enter")
        self.due = max(self.due, now - 25) + delay
        if action in self.keys and pg.mixer.get_init():
            self.stop()
            self.channel = self.keys[action].play()
            if self.channel:
                get_settings_manager().apply_se_channel_volume(self.channel)
        return False

    def draw(self, surface):
        # Ten 16px cells plus a cursor. Keep the date centered during typing.
        image = pg.Surface(self._GRAIN.shape, pg.SRCALPHA)
        end = self.font._write(image, 0, 0, self.text, 32)
        if self.cursor:
            image.fill("white", (end, 28, 14, 2))
        if self.opacity < 255:
            pg.surfarray.pixels_alpha(image)[self._GRAIN >= self.opacity] = 0
        surface.blit(image, (240, 224))
