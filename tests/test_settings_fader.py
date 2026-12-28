import json
from datetime import date
from core.flow.day_flow import DayState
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
from core.ui.option_subsystem import OptionAction, OptionSubsystem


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
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.day = DayState(date(1999, 6, 6), ())
        self.manager = SettingsManager(os.path.join(directory.name, "settings.json"))
        patcher = mock.patch("core.ui.option_overlay.get_settings_manager", return_value=self.manager)
        patcher.start()
        self.addCleanup(patcher.stop)

    def finish_intro(self, overlay):
        for _ in range(6):
            if not overlay.awaiting_intro:
                return
            overlay.advance_intro()
        self.assertFalse(overlay.awaiting_intro)

    def test_dialogue_font_click_persists_and_resets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            manager = SettingsManager(path)
            with mock.patch("core.ui.option_overlay.get_settings_manager", return_value=manager):
                present = mock.Mock(return_value=False)
                subsystem = OptionSubsystem.settings(pygame.Surface((1440, 1080)), present=present)
                present.assert_called_once_with()
            subsystem.overlay._opened_at_ms = pygame.time.get_ticks() - 1000
            def click(x):
                subsystem.handle_events([pygame.event.Event(
                    kind, button=1, pos=(round(x * 2.25), 1030))
                    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)])
                return SettingsManager(path).get("dialogue_font")
            def sample():
                subsystem.render_overlay()
                frame = pygame.transform.scale(subsystem.screen, (640, 480))
                return pygame.image.tobytes(frame.subsurface((220, 145, 335, 36)), "RGB")

            self.assertEqual(manager.get("dialogue_font"), "Ayu")
            hidden = sample()
            subsystem.handle_events([pygame.event.Event(pygame.MOUSEMOTION, pos=(607, 1030))])
            ayu = sample()
            self.assertNotEqual(ayu, hidden)
            subsystem.handle_events([pygame.event.Event(pygame.MOUSEMOTION, pos=(776, 1030))])
            preview = sample()
            self.assertEqual(manager.get("dialogue_font"), "Ayu")
            subsystem.handle_events([pygame.event.Event(pygame.WINDOWLEAVE)])
            self.assertTrue(sample() == hidden)
            self.assertEqual(click(345), "Kappa")
            kappa = sample()
            self.assertTrue(kappa == preview)
            self.assertNotEqual(ayu, kappa)
            self.assertEqual(click(270), "Ayu")
            self.assertTrue(sample() == ayu)
            self.assertEqual(click(345), "Kappa")
            self.assertTrue(sample() == kappa)
            self.assertEqual(click(520), "Ayu")
            self.assertTrue(sample() == hidden)
            present.assert_called_once_with()

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_mixer_survives_stage_round_trip_pixel_for_pixel(self):
        overlay = SettingsFaderOverlay(pygame.Surface((640, 480)))
        overlay._opened_at_ms = pygame.time.get_ticks() - 1000
        overlay.render_overlay()
        expected = pygame.image.tobytes(overlay.screen, "RGB")
        overlay.screen = pygame.Surface((1440, 1080))
        overlay.render_overlay()
        presented = pygame.transform.scale(overlay.screen, (640, 480))
        self.assertTrue(pygame.image.tobytes(presented, "RGB") == expected)

    def test_return_hover_only_recolors_text(self):
        from core.config import CHOICE_HIGHLIGHT_COLOR
        screen = pygame.Surface((640, 480))
        overlay = SettingsFaderOverlay(screen)
        overlay._opened_at_ms = pygame.time.get_ticks() - 1000
        overlay.render_overlay()
        original = screen.copy()
        overlay.update_hover((60, 455))
        overlay.render_overlay()
        changed = [(original.get_at((x, y))[:3], screen.get_at((x, y))[:3])
                   for x in range(15, 105) for y in range(439, 472)
                   if original.get_at((x, y)) != screen.get_at((x, y))]
        self.assertEqual(set(changed), {((255, 255, 255), CHOICE_HIGHLIGHT_COLOR)})

    def test_all_five_visible_rails_accept_drag_at_both_ends(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = SettingsManager(os.path.join(directory, "settings.json"))
            with mock.patch("core.ui.option_overlay.get_settings_manager", return_value=manager):
                overlay = SettingsFaderOverlay(pygame.Surface((640, 480)))
            overlay._opened_at_ms = pygame.time.get_ticks() - 1000
            for i, (top, bottom) in enumerate(zip((201, 298, 395, 492, 589),
                                                   (199, 298, 396, 495, 594))):
                for pos in ((top, 212), (bottom, 326)):
                    self.assertTrue(overlay.begin_drag(pos))
                    self.assertEqual(overlay.dragging_fader, i)
                    overlay.end_drag()

    def test_fader_top_and_bottom_map_to_one_and_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = SettingsManager(os.path.join(directory, "settings.json"))
            now = [0]
            with mock.patch(
                "core.ui.option_overlay.get_settings_manager",
                return_value=manager,
            ), mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: now[0]):
                overlay = SettingsFaderOverlay(pygame.Surface((1440, 1080)))
                self.finish_intro(overlay)
                now[0] = 600

                self.assertTrue(overlay.begin_drag((199 * 2.25, 212 * 2.25)))
                overlay.end_drag()
                self.assertEqual(manager.get("master_volume"), 1.0)

                self.assertTrue(overlay.begin_drag((199 * 2.25, 326 * 2.25)))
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
                self.finish_intro(subsystem.overlay)
                now[0] = 600
                pos = (round(46 * 2.25), round(252 * 2.25))
                click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)
                release = pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos)
                subsystem.handle_events([click, pygame.event.Event(
                    pygame.MOUSEBUTTONUP, button=1, pos=(pos[0], 800))])
                callback.assert_not_called()
                subsystem.handle_events([click, release])
                self.assertIsNone(subsystem.overlay.dragging_fader)
                self.assertTrue(SettingsManager(manager.settings_path).get("fullscreen"))
                callback.assert_called_once_with(True)
                subsystem.handle_events([click, release])
                self.assertFalse(SettingsManager(manager.settings_path).get("fullscreen"))
                self.assertEqual(callback.call_args_list, [mock.call(True), mock.call(False)])

    def test_intro_types_accumulates_and_blinks_only_when_complete(self):
        screen = pygame.Surface((640, 480))
        self.manager.set("text_speed", 1.0)
        with mock.patch.object(pygame.time, "get_ticks", return_value=0) as clock:
            subsystem = OptionSubsystem.settings(screen, day_state=self.day)
            intro = subsystem.overlay._intro
            click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(47, 252))
            def render_at(ms):
                clock.return_value = ms
                subsystem.render_overlay()
                return pygame.image.tobytes(screen, "RGB")
            render_at(0)
            self.assertEqual(intro.displayed_chars, 1)
            render_at(15)
            self.assertEqual(intro.displayed_chars, 2)
            self.assertIsNone(intro._advance_indicator_started_at)
            for index in range(3):
                start = 20 + index * 1100
                subsystem.handle_events([click])
                self.assertTrue(intro.is_text_complete)
                self.assertEqual(len(intro.win95.history), index)
                on = render_at(start)
                self.assertTrue(on == render_at(start + 499))
                self.assertTrue(on != render_at(start + 500))
                self.assertTrue(on == render_at(start + 1000))
                self.assertFalse(self.day.mixer_intro_seen)
                subsystem.handle_events([click])
                if index < 2:
                    render_at(start + 1000)
                    self.assertEqual(intro.displayed_chars, 1)
                    self.assertTrue(subsystem.overlay.awaiting_intro)
            self.assertFalse(subsystem.overlay.awaiting_intro)
            self.assertTrue(self.day.mixer_intro_seen)

    def test_five_shots_wait_for_input_and_reverse(self):
        screen = pygame.Surface((640, 480))
        with mock.patch.object(pygame.time, "get_ticks", return_value=0) as clock:
            subsystem = OptionSubsystem.settings(screen, day_state=self.day)
            overlay = subsystem.overlay
            clock.return_value = 60000
            overlay.render_overlay()
            self.assertTrue(overlay.awaiting_intro)
            self.assertEqual(overlay._frame_index(clock.return_value), 0)
            self.assertFalse(overlay.begin_drag((199, 212)))
            self.finish_intro(overlay)
            for i, duration in enumerate((100, 60, 120, 160), start=1):
                self.assertEqual(overlay._frame_index(clock.return_value), i)
                clock.return_value += duration - 1
                self.assertEqual(overlay._frame_index(clock.return_value), i)
                clock.return_value += 1
            self.assertFalse(overlay.is_opening)
            overlay.start_close()
            for i, duration in zip((4, 3, 2, 1), (140, 100, 60, 180)):
                self.assertEqual(overlay._frame_index(clock.return_value), i)
                clock.return_value += duration - 1
                self.assertEqual(overlay._frame_index(clock.return_value), i)
                clock.return_value += 1
            self.assertEqual(overlay._frame_index(clock.return_value), 0)
            clock.return_value += 479
            self.assertEqual(overlay._frame_index(clock.return_value), 0)
            self.assertFalse(overlay.is_close_animation_finished())
            clock.return_value += 1
            self.assertTrue(overlay.is_close_animation_finished())

    def test_intro_persists_only_after_advancing_and_repeat_still_waits(self):
        screen = pygame.Surface((640, 480))
        first = OptionSubsystem.settings(screen, day_state=self.day)
        self.assertIn("ＢＸ－８００", first.overlay._intro.current_text)
        first.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)])
        self.assertTrue(first.overlay.is_close_animation_finished())
        self.assertFalse(self.day.mixer_intro_seen)
        first = OptionSubsystem.settings(screen, day_state=self.day)
        first.handle_events([pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(47, 252))])
        self.assertTrue(first.overlay.awaiting_intro)
        self.assertTrue(first.overlay._intro.is_text_complete)
        self.assertFalse(self.day.mixer_intro_seen)
        self.finish_intro(first.overlay)
        self.assertFalse(first.overlay.awaiting_intro)
        self.assertFalse(self.manager.get("fullscreen"))
        self.manager.reset()
        reloaded = SettingsManager(self.manager.settings_path)
        with mock.patch("core.ui.option_overlay.get_settings_manager", return_value=reloaded):
            repeat = OptionSubsystem.settings(screen, day_state=self.day)
        self.assertEqual(repeat.overlay._intro.current_text, "設定するか・・・")
        with mock.patch.object(pygame.time, "get_ticks", return_value=60000):
            repeat.render_overlay()
            self.assertEqual(repeat.overlay._frame_index(60000), 0)
            repeat.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, repeat=True)])
            self.assertTrue(repeat.overlay.awaiting_intro)
            repeat.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
            if repeat.overlay.awaiting_intro:
                repeat.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
            self.assertFalse(repeat.overlay.awaiting_intro)

    def test_menu_skips_narration(self):
        menu = OptionSubsystem.settings(pygame.Surface((640, 480)))
        self.assertFalse(menu.overlay.awaiting_intro)
        menu.render_overlay()

    def test_sixth_phone_option_opens_fader_settings(self):
        now = [1_000]
        images = {
            number: pygame.Surface((640, 602), pygame.SRCALPHA)
            for number in range(1, 7)
        }
        with mock.patch.object(
            OptionImageOverlay, "_load_images", return_value=images
        ), mock.patch.object(pygame.time, "get_ticks", side_effect=lambda: now[0]):
            present = mock.Mock(return_value=False)
            subsystem = OptionSubsystem.image_option(pygame.Surface((1440, 1080)), day_state=self.day,
                                                      present=present)
            subsystem.overlay.selected_number = 6
            phone = subsystem.overlay
            result = subsystem.handle_events(
                [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)]
            )

            self.assertIsNone(result)
            present.assert_called_once_with()
            self.assertIsInstance(subsystem.overlay, SettingsFaderOverlay)
            self.assertTrue(subsystem.overlay.awaiting_intro)
            self.finish_intro(subsystem.overlay)
            now[0] += 440
            subsystem.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)])
            now[0] += 960
            self.assertIsNone(subsystem.handle_events([]))
            self.assertIs(subsystem.overlay, phone)
            self.assertEqual(phone.selected_number, 6)

    def test_direct_open_back_button_and_right_click(self):
        for events in (
            [pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=(42, 12))],
            [pygame.event.Event(kind, button=1, pos=(60, 455))
             for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)],
        ):
            with mock.patch.object(pygame.time, "get_ticks", return_value=0) as clock:
                subsystem = OptionSubsystem.settings(pygame.Surface((640, 480)))
                self.finish_intro(subsystem.overlay)
                clock.return_value = 600
                self.assertIsNone(subsystem.handle_events(events))
                clock.return_value = 1560
                self.assertIs(subsystem.handle_events([]), OptionAction.RESUME)

    def test_grab_offset_and_focus_loss(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "settings.json")
            manager = SettingsManager(path)
            with mock.patch("core.ui.option_overlay.get_settings_manager", return_value=manager):
                subsystem = OptionSubsystem.settings(pygame.Surface((640, 480)))
            subsystem.overlay._opened_at_ms = pygame.time.get_ticks() - 1000
            subsystem.handle_events([pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, button=1, pos=(201, 226))])
            self.assertEqual(manager.get("master_volume"), 1)
            subsystem.handle_events([
                pygame.event.Event(pygame.MOUSEMOTION, pos=(201, 256)),
                pygame.event.Event(pygame.WINDOWFOCUSLOST),
                pygame.event.Event(pygame.MOUSEMOTION, pos=(201, 320)),
            ])
            self.assertAlmostEqual(SettingsManager(path).get("master_volume"), 84/114)
            self.assertIsNone(subsystem.overlay.dragging_fader)


if __name__ == "__main__":
    unittest.main()
