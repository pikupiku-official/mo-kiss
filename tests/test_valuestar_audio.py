"""FDD timing and the two music backends during a phone interruption."""
from unittest.mock import Mock

import numpy as np
import pygame as pg

from core.services.bgm_manager import BGMManager
from menu.valuestar_audio import ACCESS_MS, LOCK_MS, MOTOR_MS, MachineAudio, _signal


def test_disk_cues_share_the_camera_timing():
    insert = _signal("insert", 44100)
    lock = round(LOCK_MS * 44.1)
    assert np.abs(insert[lock:lock + 512].astype(float)).max() > 10000
    read, write = (_signal(name, 44100) for name in ("load", "save"))
    assert len(read) == len(write) == round(ACCESS_MS * 44.1)
    assert np.array_equal(read[:8000], write[:8000])
    assert not np.array_equal(read[22050:44100], write[22050:44100])
    for sound in read, write:
        stop = round(MOTOR_MS * 44.1)
        assert np.std(sound[stop:stop + 1000]) > np.std(sound[-1000:]) * 3


def test_stream_sequence_stays_paused_until_return(monkeypatch):
    music = Mock()
    music.get_busy.side_effect = [True, False]
    music.get_volume.return_value = .48
    monkeypatch.setattr(pg.mixer, "music", music)
    monkeypatch.setattr(pg.mixer, "get_init", lambda: (44100, -16, 2))
    bgm = BGMManager()
    audio = MachineAudio(bgm)
    monkeypatch.setattr(audio, "play", lambda *args: None)
    audio.enter()
    audio.tick(330, "desk")
    music.pause.assert_called_once()
    bgm.sequence_stop = Mock()
    bgm.sequence_stop.wait.side_effect = [False, True]
    bgm._monitor_sequence(["track1", "track2"], .48)
    music.load.assert_not_called()
    audio.exit()
    music.unpause.assert_called_once()
    music.set_volume.assert_called_with(.48)
    assert not bgm._overlay_active


def test_pcm_range_excludes_the_time_spent_in_the_app(monkeypatch):
    stream = Mock()
    stream.get_busy.return_value = False
    monkeypatch.setattr(pg.mixer, "music", stream)
    bgm = BGMManager()
    bgm.current_channel = Mock()
    bgm.current_channel.get_volume.return_value = .3
    bgm._range_deadline = 45.
    now = 42.
    monkeypatch.setattr("menu.valuestar_audio.time.monotonic", lambda: now)
    monkeypatch.setattr(pg.mixer, "get_init", lambda: (44100, -16, 2))
    audio = MachineAudio(bgm)
    monkeypatch.setattr(audio, "play", lambda *args: None)
    audio.enter()
    audio.tick(340, "desk")
    now = 60.
    bgm.range_stop = Mock()
    bgm.range_stop.wait.side_effect = [False, True]
    bgm._monitor_range(3., bgm.current_channel)
    bgm.current_channel.stop.assert_not_called()
    audio.exit()
    assert bgm._range_deadline == 63.
    bgm.current_channel.unpause.assert_called_once()


def test_opening_between_tracks_blocks_the_next_stream(monkeypatch):
    music = Mock()
    music.get_busy.return_value = False
    monkeypatch.setattr(pg.mixer, "music", music)
    monkeypatch.setattr(pg.mixer, "get_init", lambda: (44100, -16, 2))
    bgm = BGMManager()
    audio = MachineAudio(bgm)
    monkeypatch.setattr(audio, "play", lambda *args: None)
    audio.enter()
    bgm.sequence_stop = Mock()
    bgm.sequence_stop.wait.side_effect = [False, True]
    bgm._monitor_sequence(["track1", "track2"], .48)
    music.load.assert_not_called()
    audio.exit()
    assert not bgm._overlay_active
    music.unpause.assert_not_called()


def test_dialogue_music_and_se_are_silent_before_first_photo(monkeypatch):
    from menu.valuestar_audio import FADE_MS

    bgm = BGMManager()
    bgm.current_channel = Mock()
    music, ambience, unrelated = Mock(), Mock(), Mock()
    for c in (music, bgm.current_channel, ambience):
        c.get_volume.return_value = 0.75
    monkeypatch.setattr(pg.mixer, "music", music)
    monkeypatch.setattr(pg.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(pg.mixer, "get_num_channels", lambda: 2)
    monkeypatch.setattr(pg.mixer, "Channel", (ambience, unrelated).__getitem__)
    audio = MachineAudio(bgm, (ambience.get_sound(),))
    monkeypatch.setattr(audio, "play", lambda *args: None)
    assert audio.enter()
    audio.tick(FADE_MS, "fade")
    for c in (music, bgm.current_channel, ambience):
        c.pause.assert_called_once()
        c.set_volume.assert_called_with(0)
    unrelated.pause.assert_not_called()
    audio.exit()
    for c in (music, bgm.current_channel, ambience):
        c.unpause.assert_called_once()
        c.set_volume.assert_called_with(.75)

