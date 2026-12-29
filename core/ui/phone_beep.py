"""Short synthesized keypad effects, approximating a monophonic handset."""
from functools import lru_cache

import numpy as np
import pygame as pg

from core.services.settings_manager import get_settings_manager


# Start (ms), duration (ms), oscillator frequency (Hz).
PULSES = {
    "key": ((0, 32, 1550),),
    "ok": ((0, 55, 1960),),
    "back": ((0, 44, 1160),),
    "unlock": ((0, 55, 1550), (81, 108, 2240)),
}


@lru_cache(maxsize=8)
def _sound(name, mixer):
    rate, _, channels = mixer
    pulses = PULSES[name]
    samples = np.zeros(round(rate * sum(pulses[-1][:2]) / 1000))
    for start, length, hz in pulses:
        i = round(rate * start / 1000)
        signal = samples[i:round(rate * (start + length) / 1000)]
        t = np.arange(len(signal)) / rate
        phase = 2 * np.pi * hz * t
        envelope = np.minimum(1, np.minimum(t/.002, (length/1000 - t)/.009))
        signal[:] = envelope * (np.sin(phase) + .13*np.sin(3*phase)) * np.exp(-6*t)
    pcm = (samples * 5100).astype(np.int16)
    if channels > 1:
        pcm = np.repeat(pcm[:, None], channels, axis=1)
    return pg.sndarray.make_sound(pcm)


def beep(name):
    mixer = pg.mixer.get_init()
    if mixer and mixer[1] == -16:
        scale = get_settings_manager().se_scale
        if scale > 0:
            sound = _sound(name, mixer)
            sound.set_volume(scale)
            sound.play()
