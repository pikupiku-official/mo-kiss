"""24-pixel game cursors on the same grid as the 640x480 scene."""

import ctypes
from functools import lru_cache
from pathlib import Path

import pygame


ROOT = Path(__file__).resolve().parents[2]
CURSORS = ROOT / "images" / "UI" / "cursors"
SIZE = 24
CENTER = (11, 11)
FRAME_MS = 100


@lru_cache(maxsize=1)
def _windows_hourglass():
    # One application-lifetime HCURSOR. Windows advances the ANI even when
    # the main thread is synchronously decoding the next event's assets.
    user = ctypes.WinDLL("user32")
    load = user.LoadImageW
    load.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
                     ctypes.c_int, ctypes.c_int, ctypes.c_uint)
    load.restype = ctypes.c_void_p
    user.SetCursor.argtypes = (ctypes.c_void_p,)
    user.SetCursor.restype = ctypes.c_void_p
    handle = load(None, str(CURSORS / "wait.ani"), 2, SIZE, SIZE, 0x10)  # IMAGE_CURSOR, LR_LOADFROMFILE
    return user, handle


def show_windows_hourglass():
    if pygame.display.get_init() and pygame.display.get_driver() == "windows":
        user, handle = _windows_hourglass()
        if handle:
            if pygame.mouse.get_focused():
                user.SetCursor(handle)
            return True
    return False


def _sprite(name):
    image = pygame.image.load(str(CURSORS / (name + ".png")))
    # Indexed PNGs have an SDL color key. Expand it without requiring a display.
    rgba = pygame.Surface(image.get_size(), pygame.SRCALPHA)
    rgba.blit(image, (0, 0))
    return rgba


class GameCursor:
    def __init__(self):
        self.point = _sprite("point")
        self.press = _sprite("press")
        self.blocked = _sprite("blocked")
        strip = _sprite("wait")
        self.frames = [
            pygame.cursors.Cursor(CENTER, strip.subsurface((0, y, SIZE, SIZE)).copy())
            for y in range(0, strip.get_height(), SIZE)
        ]
        self.press_until = 0
        self.sound = None

    def click(self):
        self.press_until = pygame.time.get_ticks() + 100
        if not pygame.mixer.get_init():
            return
        from core.services.settings_manager import get_settings_manager
        try:
            if self.sound is None:
                self.sound = pygame.mixer.Sound(str(ROOT / "sounds" / "ses" / "ui_click.wav"))
                self.sound.set_volume(0.65)
            get_settings_manager().apply_se_channel_volume(self.sound.play())
        except (OSError, pygame.error):
            pass

    def current(self, blocked):
        if blocked:
            return self.blocked, CENTER
        pressed = pygame.time.get_ticks() < self.press_until or (
            pygame.display.get_init() and pygame.mouse.get_pressed()[0]
        )
        return (self.press if pressed else self.point), (1, 1)
