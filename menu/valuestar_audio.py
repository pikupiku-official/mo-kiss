"""Procedural Foley. Timings shared with the disk and access-lamp cuts."""

import time
from functools import lru_cache

import numpy as np
import pygame as pg

from core.services.settings_manager import get_settings_manager

FADE_MS = 200
LOCK_MS = 480
MOTOR_MS = 1280
ACCESS_MS = 1820


def _signal(name, rate):
    duration = {
        "fan": 4000,
        "insert": LOCK_MS + 180,
        "save": ACCESS_MS,
        "load": ACCESS_MS,
        "mouse": 85,
        "key": 115,
        "switch": 135,
        "wake": 220,
    }[name]
    rng = np.random.default_rng(9821)
    t = np.arange(round(rate * duration / 1000)) / rate
    out = np.zeros_like(t)
    tau = 2 * np.pi

    def click(ms, hz, gain, decay=0.009):
        start = round(ms * rate / 1000)
        wave = out[start : start + round(6 * decay * rate)]
        age = t[: len(wave)]
        resonance = np.sin(tau * hz * age) + 0.52 * np.sin(tau * hz * 2.26 * age)
        wave += gain * np.exp(-age / decay) * (resonance + 0.6 * rng.normal(size=len(wave)))

    if name == "fan":
        # Integer turns over four seconds keep the bearings and fan blades in phase.
        air = np.convolve(rng.normal(size=len(t)), np.ones(24) / 24, mode="same")
        out += (0.27 * air + 0.047 * np.sin(tau * 178 * t)) * (1 + 0.15 * np.sin(tau * 7 * t))
        out += 0.025 * np.sin(tau * 90 * t) + 0.014 * np.sin(tau * 540 * t)
        for ms in (725, 751, 821, 2152, 2171, 3404):
            click(ms, 1110, 0.063, 0.004)
    elif name in ("save", "load"):
        speed = np.minimum(1, t / 0.185) * np.clip((MOTOR_MS / 1000 + 0.24 - t) / 0.24, 0, 1)
        phase = tau * np.cumsum(speed) / rate
        out += speed * (0.065 * np.sin(150 * phase) + 0.025 * np.sin(385 * phase))
        out += 0.034 * speed * (1 + 0.39 * np.sin(5 * phase)) * rng.normal(size=len(t))
        click(7, 290, 0.23)
        # Stepper carriage. The write pass returns to verify the track.
        seeks = (
            [(199, 19), (528, 6), (933, 10)]
            if name == "load"
            else [(199, 14), (459, 5), (646, 8), (915, 5), (1112, 8)]
        )
        for ms, count in seeks:
            for i in range(count):
                click(ms + i * 8, 742 + 4 * i, 0.135, 0.0036)
            click(ms + count * 8, 312, 0.15, 0.012)
        click(MOTOR_MS, 367, 0.09, 0.013)
    elif name == "insert":
        click(5, 1750, 0.16)
        travel = t * 1000 / LOCK_MS
        out += np.maximum(0, 1 - abs(2 * travel - 1)) * rng.normal(size=len(t)) * 0.062
        click(294, 790, 0.18)
        click(LOCK_MS, 268, 0.34, 0.018)
        click(LOCK_MS + 24, 1175, 0.21)
    elif name == "wake":
        out += 0.047 * np.sin(tau * 101 * t) * np.exp(-t * 19)
    else:
        hz = {"key": 635, "mouse": 2340, "switch": 418}[name]
        click(1, hz, 0.21)
        click(38, hz * 1.38, 0.14, 0.006)
    return np.int16(np.clip(out, -1, 1) * 32760)


@lru_cache(maxsize=12)
def _effect(name, mixer):
    rate, _, channels = mixer
    samples = _signal(name, rate)
    if channels > 1:
        samples = np.repeat(samples[:, None], channels, axis=1)
    return pg.sndarray.make_sound(samples)


class MachineAudio:
    """Duck the actual playback channel, leaving the game's BGM snapshot intact."""

    def __init__(self, bgm, scene_sounds=()):
        self.bgm = bgm
        self.scene_sounds = tuple(sound for sound in scene_sounds if sound is not None)
        self.sources = []
        self.fan = self.paused_at = None
        self.active = False

    def play(self, name, volume=0.65, pan=0):
        mixer = pg.mixer.get_init()
        if not mixer or mixer[1] != -16:
            return None
        sound = _effect(name, mixer)
        channel = sound.play(loops=-1 if name == "fan" else 0)
        if channel:
            self.level(channel, volume, pan)
        return channel

    @staticmethod
    def level(channel, volume, pan):
        volume *= get_settings_manager().se_scale
        channel.set_volume(volume * min(1, 1 - pan), volume * min(1, 1 + pan))

    def enter(self):
        if not pg.mixer.get_init():
            return False
        self.active = True
        # Between two tracks get_busy() is false. Freeze the playlist first.
        if self.bgm:
            self.bgm.hold_for_overlay()
        pcm = getattr(self.bgm, "current_channel", None)
        if pg.mixer.music.get_busy():
            self.sources.append((pg.mixer.music, pg.mixer.music.get_volume(), None))
        if pcm is not None and not self.bgm.is_paused and pcm.get_busy():
            self.sources.append((pcm, pcm.get_volume(), pcm.get_sound()))
        # Dialogue can also loop ambience as SE or weather on separate channels.
        if self.scene_sounds:
            for i in range(pg.mixer.get_num_channels()):
                channel = pg.mixer.Channel(i)
                sound = channel.get_sound()
                if sound is not None and sound in self.scene_sounds:
                    self.sources.append((channel, channel.get_volume(), sound))
        if not self.sources:
            self.fan = self.play("fan", 0.19, 0.33)
        return bool(self.sources)

    def tick(self, elapsed, phase, gain=1.0):
        if not self.active or not pg.mixer.get_init():
            return
        if self.sources and self.paused_at is None:
            # A short dialogue effect can end during the fade. Its mixer slot
            # may then be reused for our own fan or keyboard.
            self.sources = [
                source for source in self.sources
                if source[2] is None or source[0].get_sound() is source[2]
            ]
            for channel, volume, _ in self.sources:
                channel.set_volume(volume * max(0, 1 - elapsed / FADE_MS))
            if elapsed >= FADE_MS or not self.sources:
                self.paused_at = time.monotonic()
                for channel, _, _ in self.sources:
                    channel.pause()
                self.fan = self.play("fan", 0.19, 0.33)
        if self.fan:
            far = phase in ("intro", "disk", "pc", "off")
            near = phase in ("inserting", "access")
            self.level(self.fan, gain * (0.19 if far else 0.52 if near else 0.32), 0.33 if far else -0.08)

    def exit(self, loaded=False):
        if not self.active:
            return
        if pg.mixer.get_init():
            if self.fan:
                self.fan.stop()
            for channel, volume, sound in self.sources:
                if sound is not None and channel.get_sound() is not sound:
                    continue
                channel.set_volume(volume)
                if loaded:
                    channel.stop()
                elif self.paused_at is not None:
                    channel.unpause()
        if self.bgm:
            if loaded:
                self.bgm.stop_bgm()
            self.bgm.release_overlay(time.monotonic() - self.paused_at if self.paused_at is not None else 0)
        self.sources.clear()
        self.active = False
        self.fan = self.paused_at = None
