import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from core.services.settings_manager import DEFAULT_SETTINGS, SettingsManager
from core.ui.option_overlay import OptionImageOverlay, SettingsFaderOverlay
from core.ui.option_subsystem import OptionSubsystem


class SettingsManagerTests(unittest.TestCase):
    def test_defaults_and_text_speed_preserve_existing_delay(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = SettingsManager(os.path.join(directory, "settings.json"))

        self.assertEqual(manager.get("master_volume"), 1.0)
        self.assertEqual(manager.get("music_volume"), 1.0)
        self.assertEqual(manager.get("se_volume"), 1.0)
        self.assertEqual(manager.get("voice_volume"), 1.0)
        self.assertEqual(manager.text_delay_ms(), 110)
        self.assertFalse(manager.get("fullscreen"))

    def test_only_settings_are_persisted_and_reset(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            manager = SettingsManager(path)
            manager.set("music_volume", 0.42)
            manager.set("voice_volume", 0.25)

            with open(path, "r", encoding="utf-8") as handle:
                saved = json.load(handle)
            self.assertEqual(set(saved), set(DEFAULT_SETTINGS))
            self.assertEqual(saved["music_volume"], 0.42)

            manager.reset()
            self.assertEqual(manager.values, DEFAULT_SETTINGS)


class SettingsFaderOverlayTests(unittest.TestCase):
    def test_dialogue_font_click_persists_and_resets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            manager = SettingsManager(path)
            with mock.patch("core.ui.option_overlay.get_settings_manager", return_value=manager):
                subsystem = OptionSubsystem.settings(pygame.Surface((1440, 1080)))
            subsystem.overlay._opened_at_ms -= 1000
            def click(x):
                subsystem.handle_events([pygame.event.Event(
                    pygame.MOUSEBUTTONDOWN, button=1, pos=(round(x * 2.25), 1030))])
                return SettingsManager(path).get("dialogue_font")
            self.assertEqual(manager.get("dialogue_font"), "Ayu")
            self.assertEqual(click(345), "Kappa")
            self.assertEqual(click(270), "Ayu")
            self.assertEqual(click(345), "Kappa")
            self.assertEqual(click(520), "Ayu")

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_mixer_survives_stage_round_trip_pixel_for_pixel(self):
        with mock.patch("core.ui.option_overlay.get_settings_manager", return_value=DEFAULT_SETTINGS.copy()):
            overlay = SettingsFaderOverlay(pygame.Surface((640, 480)))
        overlay._opened_at_ms -= 1000
        overlay.render_overlay()
        expected = pygame.image.tobytes(overlay.screen, "RGB")
        overlay.screen = pygame.Surface((1440, 1080))
        overlay.render_overlay()
        presented = pygame.transform.scale(overlay.screen, (640, 480))
        self.assertTrue(pygame.image.tobytes(presented, "RGB") == expected)

    def test_fader_top_and_bottom_map_to_one_and_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = SettingsManager(os.path.join(directory, "settings.json"))
            now = [0]
            with mock.patch(
                "core.ui.option_overlay.get_settings_manager",
                return_value=manager,
            ), mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: now[0]):
                overlay = SettingsFaderOverlay(pygame.Surface((1440, 1080)))
                now[0] = 400

                self.assertTrue(overlay.begin_drag((107 * 2.25, 230 * 2.25)))
                overlay.end_drag()
                self.assertEqual(manager.get("master_volume"), 1.0)

                self.assertTrue(overlay.begin_drag((107 * 2.25, 327 * 2.25)))
                overlay.end_drag()
                self.assertEqual(manager.get("master_volume"), 0.0)

    def test_fullscreen_switch_toggles_once_per_click_and_persists(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = SettingsManager(os.path.join(directory, "settings.json"))
            callback = mock.Mock()
            now = [0]
            with mock.patch(
                "core.ui.option_overlay.get_settings_manager",
                return_value=manager,
            ), mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: now[0]):
                subsystem = OptionSubsystem.settings(
                    pygame.Surface((1440, 1080)),
                    fullscreen_callback=callback,
                )
                now[0] = 400
                pos = (round(529 * 2.25), round(277 * 2.25))
                click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)
                subsystem.handle_events([click, pygame.event.Event(
                    pygame.MOUSEMOTION, pos=(pos[0], 750))])
                self.assertIsNone(subsystem.overlay.dragging_fader)
                self.assertTrue(SettingsManager(manager.settings_path).get("fullscreen"))
                callback.assert_called_once_with(True)
                subsystem.handle_events([pygame.event.Event(
                    pygame.MOUSEBUTTONUP, button=1, pos=pos), click])
                self.assertFalse(SettingsManager(manager.settings_path).get("fullscreen"))
                self.assertEqual(callback.call_args_list, [mock.call(True), mock.call(False)])

    def test_close_animation_runs_two_one_zero_before_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = SettingsManager(os.path.join(directory, "settings.json"))
            now = [400]
            with mock.patch(
                "core.ui.option_overlay.get_settings_manager",
                return_value=manager,
            ), mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: now[0]):
                overlay = SettingsFaderOverlay(pygame.Surface((1440, 1080)))
                overlay.start_close()
                self.assertIs(overlay._current_frame(), overlay._frames[2])
                now[0] += 120
                self.assertIs(overlay._current_frame(), overlay._frames[1])
                now[0] += 120
                self.assertIs(overlay._current_frame(), overlay._frames[0])
                now[0] += 120
                self.assertTrue(overlay.is_close_animation_finished())

    def test_sixth_phone_option_opens_fader_settings(self):
        now = [1_000]
        images = {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        }
        with mock.patch.object(
            OptionImageOverlay, "_load_images", return_value=images
        ), mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: now[0]):
            subsystem = OptionSubsystem.image_option(pygame.Surface((1440, 1080)))
            subsystem.overlay.selected_number = 6
            result = subsystem.handle_events(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)]
            )

        self.assertIsNone(result)
        self.assertIsInstance(subsystem.overlay, SettingsFaderOverlay)


if __name__ == "__main__":
    unittest.main()
