import json
from pathlib import Path
from types import SimpleNamespace

import pygame as pg
import pytest

from dialogue.controller2 import handle_enter_key
from dialogue.backlog_manager import BacklogManager
from core.config import TEXT_COLOR_FEMALE
from dialogue.data_normalizer import normalize_dialogue_data
from dialogue.dialogue_loader import DialogueLoader
from dialogue.dialogue_subsystem import DialogueSubsystem
from dialogue.ir_builder import build_ir_from_normalized
from dialogue.scenario_manager import advance_dialogue_ir
from dialogue.text_renderer import TextRenderer
from dialogue.win95_dialogue import display_char


@pytest.fixture
def renderer(monkeypatch, tmp_path):
    from core.services import settings_manager
    manager = settings_manager.SettingsManager(str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings_manager, "_settings_manager", manager)
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MOKISS_PROFILE_ROOT", str(tmp_path))
    pg.init()
    if not pg.display.get_surface():
        pg.display.set_mode((1, 1))
    r = TextRenderer(pg.Surface((1440, 1080)))
    r.date_display_enabled = False
    r.enable_win95()
    return r


def compile_steps(script):
    loader = DialogueLoader.__new__(DialogueLoader)
    loader.debug = loader.disable_scroll_continue = False
    loader.max_chars_per_line = 20
    raw = loader.parse_ks_script(script)
    return build_ir_from_normalized(normalize_dialogue_data(raw))


def test_skip_reveals_each_page_immediately_and_never_catches_up(renderer, monkeypatch):
    now = 100
    monkeypatch.setattr(pg.time, "get_ticks", lambda: now)
    renderer.toggle_skip_mode()
    renderer.set_dialogue("田" * 91, "桃子")
    assert renderer.displayed_chars == 84 and renderer.is_text_complete
    now = 1800
    renderer.update()
    assert renderer.is_ready_for_auto_advance()
    assert renderer.advance_text_page()
    assert renderer.displayed_chars == 91 and renderer.is_text_complete
    now += 199
    renderer.update()
    assert not renderer.is_ready_for_auto_advance()
    now += 1
    renderer.update()
    assert renderer.is_ready_for_auto_advance()
    renderer.toggle_skip_mode()
    assert not renderer.is_ready_for_auto_advance()


def test_auto_waits_and_stops_before_trailing_commands(renderer, monkeypatch, tmp_path):
    from dialogue import game_manager
    from dialogue.controller2 import update_game

    monkeypatch.setattr(game_manager, "IR_DUMP_JSON", False)
    script = tmp_path / "test.ks"
    script.write_text("//ナレ//\n「最初」\n「次」\n[scroll-stop]\n「改頁」\n"
                      "//純一//\n「おはよう」\n「またね」\n[scroll-stop]", encoding="utf-8")
    dialogue = DialogueSubsystem(pg.display.get_surface(), renderer.screen, str(script),
                                 story_flags_path=str(tmp_path / "flags.json"))
    gs = dialogue.game_state
    r = gs["text_renderer"]
    try:
        dialogue.on_enter()
        now = 1000
        monkeypatch.setattr(pg.time, "get_ticks", lambda: now)
        r.toggle_auto_mode()
        for current, delay in [("最初", 800), ("次", 1800), ("改頁", 1200), ("おはよう", 600)]:
            r.skip_text()
            update_game(gs)
            now += delay - 1
            update_game(gs)
            assert r.current_text == current
            now += 1
            update_game(gs)
        assert r.current_text == "またね"
        r.skip_text()
        update_game(gs)
        now += 60000
        update_game(gs)
        assert not r.auto_mode and not gs.get("ks_finished")
        assert r._can_show_advance_indicator(gs)
        handle_enter_key(gs)
        assert gs["ks_finished"]
    finally:
        dialogue.cleanup()


def test_auto_stops_only_on_last_page(renderer):
    from dialogue.controller2 import _auto_delay_ms
    renderer.set_dialogue("あ" * 600, monologue=True)
    gs = dict(text_renderer=renderer, ir_data={"steps": [{}]}, ir_step_index=0)
    renderer.skip_text()
    assert _auto_delay_ms(gs) == 1800
    assert renderer.advance_text_page()
    renderer.skip_text()
    assert _auto_delay_ms(gs) is None


def test_explicit_mode_and_speaker_defaults(renderer):
    script = (
        "////\n「冒頭」\n//純一//\n「（心の声）」\n////\n「・・・」\n"
        "「長い回想」[monologue]\n「普通の台詞」\n"
        "//独白//\n「一」\n「二」\n[scroll-stop]\n「三」\n"
        "//ナレ//\n「四」[dialogue]\n「五」"
    )
    gs = {"text_renderer": renderer, "ir_data": compile_steps(script)}
    for solo, history in [(True, 0), (False, 0), (False, 0), (True, 0), (False, 0),
                          (True, 0), (True, 1), (True, 0), (False, 0), (True, 0)]:
        assert advance_dialogue_ir(gs)
        assert renderer.win95.solo is solo
        assert len(renderer.win95.history) == history
        renderer.skip_text()
    assert not advance_dialogue_ir(gs)


def test_opening_and_train_from_real_ks(renderer):
    events = Path(__file__).resolve().parents[1] / "events"
    for name in ("E000", "E001"):
        steps = compile_steps((events / (name + ".ks")).read_text(encoding="utf-8-sig"))["steps"]
        lines = [s["text"] for s in steps if s.get("text")]
        assert lines[0]["monologue"]
        for line in lines:
            if not line.get("monologue"):
                break
            renderer.set_dialogue(line["body"], line["speaker"], monologue=True)
            renderer.skip_text()
            if "日曜洋画劇場" in line["body"]:
                break
    assert len(renderer.win95.history) == 6
    assert renderer.win95._top() == 377
    assert all("＿＿＿" not in text for text, _, _ in renderer.win95.history)


def test_train_wait_accepts_first_click_and_places_marker_at_text_origin(renderer, monkeypatch):
    from dialogue import controller2
    monkeypatch.setattr(pg.time, "get_ticks", lambda: 1)
    path = Path(__file__).resolve().parents[1] / "events/E001.ks"
    steps = compile_steps(path.read_text(encoding="utf-8-sig"))["steps"]
    actions = []
    monkeypatch.setattr("dialogue.scenario_manager._ir_dispatch_action",
                        lambda gs, action: actions.append(action["action"]))
    gs = dict(text_renderer=renderer, use_ir=True, ir_data={"steps": steps},
              dialogue_data=steps, current_paragraph=-1, show_text=True,
              choice_renderer=SimpleNamespace(is_choice_showing=lambda: False),
              backlog_manager=SimpleNamespace(is_showing_backlog=lambda: False))
    assert advance_dialogue_ir(gs)
    assert renderer.is_text_complete and renderer.win95.separator
    renderer.screen.fill("black")
    renderer.render(gs)
    frame = pg.transform.scale(renderer.screen, (640, 480))
    assert frame.get_at((40, 44))[:3] == (255, 255, 255)
    assert frame.get_at((599, 444))[:3] == (0, 0, 0)
    controller2.handle_mouse_click(gs, (200, 300), renderer.screen)
    renderer.update()
    assert renderer.current_text.startswith("見慣れた中央線")
    assert renderer.displayed_chars == 1
    assert actions == ["se_play", "bg_show"]
    assert gs["ir_step_index"] == 2


def test_consecutive_separators_with_actions_still_run(renderer, monkeypatch):
    data = compile_steps("//ナレ//\n「＿＿＿」\n「＿＿＿」\n「次」")
    steps = data["steps"]
    steps[1]["actions"] = [{"action": "se_stop"}]
    calls = []
    monkeypatch.setattr("dialogue.scenario_manager._ir_dispatch_action",
                        lambda gs, action: calls.append(action["action"]))
    gs = dict(text_renderer=renderer, ir_data=data)
    assert advance_dialogue_ir(gs) and advance_dialogue_ir(gs)
    assert gs["ir_step_index"] == 1 and calls == ["se_stop"]


def test_page_break_keeps_whole_paragraph_and_clears_on_blank_step(renderer):
    for _ in range(10):
        renderer.set_dialogue("一行", "ナレ")
        renderer.skip_text()
    assert len(renderer.win95.history) == 9
    renderer.set_dialogue("次" * 42, "ナレ")
    assert not renderer.win95.history
    renderer.set_dialogue("", "")
    renderer.set_dialogue("別の場面", "ナレ")
    assert not renderer.win95.history


def test_long_speech_pages_do_not_skip_or_advance_ks(renderer):
    gs = dict(text_renderer=renderer, choice_renderer=SimpleNamespace(is_choice_showing=lambda: False),
              backlog_manager=SimpleNamespace(is_showing_backlog=lambda: False), ir_step_index=4)
    renderer.set_dialogue("文" * 91, "純一")
    handle_enter_key(gs)
    assert renderer.is_text_complete and renderer.displayed_chars == 84
    handle_enter_key(gs)
    assert renderer.is_displaying() and renderer.win95.first == 3
    handle_enter_key(gs)
    assert renderer.displayed_chars == 91 and gs["ir_step_index"] == 4
    assert not renderer.advance_text_page()


def test_resume_mid_paragraph_and_read_old_snapshot(renderer):
    shell = DialogueSubsystem.__new__(DialogueSubsystem)
    shell.current_event_id = "E001"
    shell.event_file = "events/E001.ks"
    shell.game_state = {"text_renderer": renderer}
    renderer.set_dialogue("一行目", "ナレ")
    renderer.skip_text()
    renderer.set_dialogue("二行目の途中", "ナレ")
    renderer.displayed_chars = 3
    snapshot = json.loads(json.dumps(shell.export_save_state()))
    renderer.set_dialogue("切替", "純一")
    shell.restore_save_state(snapshot)
    assert renderer.win95.solo and renderer.win95.history == [("一行目", 0, False)]
    assert renderer.displayed_chars == 3 and renderer.is_displaying()
    del snapshot["text"]["win95"]
    renderer.set_dialogue("切替", "純一")
    shell.restore_save_state(snapshot)
    assert renderer.win95.solo and renderer.is_text_complete
    assert not renderer.win95.history


def test_mixed_text_and_display_normalization(renderer):
    renderer.set_dialogue('{純一|じゅんいち}と{boten:桃子} A⽥', "純一")
    renderer.render()
    renderer.skip_text()
    renderer.render()
    assert display_char("⽥") == "田" and "⽥" in renderer.current_text
    renderer.render({"show_text": False})


def test_matches_approved_binary_ink_and_screen_tone(renderer):
    def frame():
        renderer.screen.fill("white")
        renderer.render()
        return pg.transform.scale(renderer.screen, (640, 480))

    renderer.set_dialogue("田", "桃子")
    renderer.skip_text()
    screen = frame()
    assert screen.get_at((23, 350)).r == 255
    assert screen.get_at((24, 350)).r == 0
    assert 152 <= screen.get_at((25, 350)).r <= 153
    assert screen.get_at((25, 351)).r == 0
    renderer.set_dialogue("田", "ナレ")
    renderer.skip_text()
    screen = frame()
    assert 126 <= screen.get_at((0, 0)).r <= 128
    assert screen.get_at((0, 0)) == screen.get_at((639, 479))
    glyph = pg.Surface((24, 24), pg.SRCALPHA)
    # The 18px bitmap has a 15px ascent and render_to uses the baseline.
    renderer.win95._font(18).render_to(glyph, (0, 15), "田", "white")
    mask = pg.mask.from_surface(glyph)
    bold = mask.copy()
    bold.draw(mask, (1, 0))
    for y in range(22):
        for x in range(22):
            value = screen.get_at((40+x, 35+y)).r
            if bold.get_at((x, y)):
                assert value == 255
            elif x >= 2 and y >= 2 and bold.get_at((x-2, y-2)):
                assert value == 0
            else:
                assert value == screen.get_at((0, 0)).r


def test_font_change_redraws_visible_body(renderer):
    from core.services.settings_manager import get_settings_manager
    manager = get_settings_manager()
    def frame(font):
        manager.set("dialogue_font", font, persist=False)
        renderer.screen.fill("white")
        renderer.render()
        return pg.transform.scale(renderer.screen, (640, 480))
    for speaker in ("桃子", "ナレ"):
        renderer.set_dialogue("家族で古畑任三郎観ててね、夜更かししちゃったの。", speaker)
        renderer.skip_text()
        a, b = frame("Ayu"), frame("Kappa")
        top = renderer.win95.body_top
        assert pg.image.tobytes(a.subsurface((0, 0, 640, top)), "RGB") == pg.image.tobytes(
            b.subsurface((0, 0, 640, top)), "RGB")
        assert pg.image.tobytes(a, "RGB") != pg.image.tobytes(b, "RGB")


def test_font_click_repaints_previous_and_partial_paragraphs(renderer, tmp_path, monkeypatch):
    from core.ui.option_subsystem import OptionAction, OptionSubsystem
    from dialogue import game_manager

    monkeypatch.setattr(game_manager, "IR_DUMP_JSON", False)
    script = tmp_path / "test.ks"
    script.write_text("//ナレ//\n「最初の文章」\n「次の文章は途中まで」", encoding="utf-8")
    stage = renderer.screen
    dialogue = DialogueSubsystem(stage.copy(), stage, str(script),
                                 story_flags_path=str(tmp_path / "flags.json"))
    gs = dialogue.game_state
    r = gs["text_renderer"]
    r.date_display_enabled = False

    def rows():
        dialogue.render()
        frame = pg.transform.scale(stage, (640, 480))
        return [pg.image.tobytes(frame.subsurface((40, y, 100, 23)), "RGB")
                for y in (35, r.win95.body_top)]

    try:
        dialogue.on_enter()
        r.skip_text()
        assert advance_dialogue_ir(gs)
        r.displayed_chars = 4
        assert r.win95.visible_excerpt(r.displayed_chars) == "次の文章"
        before = rows()
        assert r.win95.history == [("最初の文章", 0, False)]
        options = OptionSubsystem.settings(stage)
        options.overlay._opened_at_ms -= 1000
        options.handle_events([pg.event.Event(kind, button=1, pos=(776, 1030))
                               for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP)])
        options.render_overlay()
        options.handle_events([pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE)])
        options.overlay._closing_started_at_ms -= 1000
        assert options.handle_events([]) == OptionAction.RESUME
        after = rows()
        assert r.displayed_chars == 4 and r.current_text == "次の文章は途中まで"
        assert all(a != b for a, b in zip(before, after))
    finally:
        dialogue.cleanup()


def test_speech_reserves_ruby_space_before_reveal(renderer):
    renderer.set_dialogue("田" * 28 + "{東京|とうきょう}" + "田" * 29, "桃子")
    page = renderer.win95
    assert len(page.rows) == 3
    assert page.pitch == 33
    assert page.body_top - page.name_y >= 32
    assert page.last_row_y(page.limit) == 432
    renderer.set_dialogue("田" * 84, "桃子")
    assert page.pitch == 25 and page.body_top == 382
    assert page.last_row_y(page.limit) == 432


def test_editor_preserves_inline_mode():
    from event_editor import EventEditorGUI
    for tag in ("[monologue]", "[dialogue]"):
        source = f"//純一//\n「元の台詞」{tag}[female]\n"
        step = EventEditorGUI._parse_steps_from_ks_text(None, source)[0]
        updated = EventEditorGUI._build_step_update_text(
            None, source, step, "純一", "次の台詞", False, True, []
        )
        assert f"「次の台詞」{tag}[female]" in updated


@pytest.mark.parametrize("style", ["win95", "legacy"])
def test_scheduled_game_can_use_either_renderer(renderer, monkeypatch, tmp_path, style):
    from core import config
    from dialogue import game_manager

    monkeypatch.setattr(config, "DIALOGUE_STYLE", style)
    monkeypatch.setattr(game_manager, "IR_DUMP_JSON", False)
    script = tmp_path / "test.ks"
    script.write_text("//ナレ//\n「最初」\n「次」\n//純一//\n「おはよう」", encoding="utf-8")
    dialogue = DialogueSubsystem(pg.display.get_surface(), renderer.screen, str(script),
                                 story_flags_path=str(tmp_path / "flags.json"))
    gs = dialogue.game_state
    r = gs["text_renderer"]
    r.date_display_enabled = False
    try:
        dialogue.on_enter()
        assert r.current_text == "最初"
        r.skip_text()
        assert advance_dialogue_ir(gs)
        r.skip_text()
        dialogue.render()
        if style == "win95":
            assert r.win95.history == [("最初", 0, False)]
            assert not r.scroll_manager.is_scroll_mode()
        else:
            assert r.win95 is None and r.scroll_manager.is_scroll_mode()
        assert advance_dialogue_ir(gs)
        assert r.current_text == "おはよう"
        if style == "win95":
            assert not r.win95.solo and not r.win95.history
    finally:
        dialogue.cleanup()


@pytest.mark.parametrize(("speaker", "force_female"), [("桃子", False), ("？？", True)])
def test_pink_ink_matches_in_speech_and_backlog(renderer, speaker, force_female):
    backlog = BacklogManager(renderer.screen)
    renderer.set_backlog_manager(backlog)
    for _ in range(15):
        renderer.set_dialogue("前の台詞", "純一")
    renderer.set_dialogue("田", speaker, force_female=force_female)
    renderer.skip_text()

    renderer.screen.fill("white")
    renderer.render()
    speech = pg.transform.scale(renderer.screen, (640, 480))
    backlog.open_backlog()
    renderer.screen.fill("white")
    backlog.render()
    history = pg.transform.scale(renderer.screen, (640, 480))

    for area in (pg.Rect(34, 358, 58, 18), pg.Rect(34, 382, 22, 20)):
        def pink_pixels(surface):
            return {
                (x, y) for x in range(area.left, area.right) for y in range(area.top, area.bottom)
                if surface.get_at((x, y))[:3] == TEXT_COLOR_FEMALE
            }
        assert pink_pixels(speech)
        assert pink_pixels(speech) == pink_pixels(history)

    assert backlog.max_scroll_offset > 0
    backlog.handle_input(pg.event.Event(pg.MOUSEWHEEL, y=50, x=0))
    assert backlog.scroll_offset == backlog.max_scroll_offset
    assert backlog.handle_input(pg.event.Event(pg.KEYDOWN, key=pg.K_b))
    assert not backlog.is_showing_backlog()


def test_monologue_restores_per_paragraph_color(renderer):
    renderer.set_dialogue("田", "ナレ", force_female=True)
    renderer.skip_text()
    renderer.set_dialogue("西", "ナレ")
    renderer.skip_text()
    data = json.loads(json.dumps(renderer.win95.snapshot(renderer.displayed_chars)))
    renderer.win95.restore(data)
    renderer.screen.fill("white")
    renderer.render()
    frame = pg.transform.scale(renderer.screen, (640, 480))
    def colors(y):
        return {frame.get_at((x, row))[:3] for x in range(40, 60) for row in range(y, y + 18)}
    assert TEXT_COLOR_FEMALE in colors(35)
    assert (255, 255, 255) in colors(77)
    assert TEXT_COLOR_FEMALE not in colors(77)
    data["history"] = [["田", 0]]
    renderer.win95.restore(data)
    assert renderer.win95.history == [("田", 0, False)]


def test_hud_clock_follows_revealed_characters_and_save(renderer):
    from dialogue.event_datetime import EventDateTime
    renderer.date_display_enabled = True
    renderer.set_event_datetime(EventDateTime(1999, 6, 7, "08:00"))
    for _ in range(10):
        renderer.set_dialogue("あ" * 24, "桃子")
        renderer.skip_text()
    renderer.set_dialogue("あ" * 20, "桃子")
    renderer.displayed_chars = 9
    assert renderer._date_labels() == ("1999-06-07", "平成11年（1999年）6月7日（月）", "08:00", "雨 21.0℃")
    shell = DialogueSubsystem.__new__(DialogueSubsystem)
    shell.current_event_id = "E001"
    shell.event_file = "events/E001.ks"
    shell.game_state = {"text_renderer": renderer}
    snapshot = json.loads(json.dumps(shell.export_save_state()))
    renderer.skip_text()
    assert renderer._date_labels()[2] == "08:01"
    shell.restore_save_state(snapshot)
    assert renderer._date_labels()[2] == "08:00"
    renderer.displayed_chars += 1
    assert renderer._date_labels()[2] == "08:01"


def test_news_freezes_through_phone_and_repeated_pauses(renderer, monkeypatch):
    from dialogue.event_datetime import EventDateTime
    from main import GameApplication

    now = 0
    monkeypatch.setattr(pg.time, "get_ticks", lambda: now)
    renderer.date_display_enabled = True
    renderer.set_event_datetime(EventDateTime(1999, 6, 7, "08:00"))
    renderer.set_dialogue("テスト", "桃子")
    renderer.skip_text()
    hud = renderer.win95.hud
    app = GameApplication()
    app.screen = renderer.screen
    app.current_mode = "dialogue"
    app.current_subsystem = SimpleNamespace(
        game_state={"text_renderer": renderer}, render=renderer.render,
    )
    renderer.render()
    now = 7000
    for expected in (210, 240):
        app.show_option()
        assert hud.offset == expected
        now += 12345
        renderer.render()
        assert hud.offset == expected
        app.hide_option()
        renderer.render()
        assert hud.offset == expected
        now += 1000
        renderer.render()
        assert hud.offset == expected + 30


def test_hud_activity_and_rca(renderer, monkeypatch):
    from core.runtime.composite import Composite
    from core.runtime.window_controller import WindowController
    from dialogue.controller2 import handle_events
    from dialogue.event_datetime import EventDateTime
    from unittest.mock import Mock

    renderer.date_display_enabled = True
    renderer.set_event_datetime(EventDateTime(1999, 6, 7, "08:00"))
    renderer.set_dialogue("テスト", "桃子")
    renderer.skip_text()
    hud = renderer.win95.hud

    def frame(ticks):
        monkeypatch.setattr(pg.time, "get_ticks", lambda: ticks)
        renderer.screen.fill("black")
        renderer.render()
        return pg.transform.scale(renderer.screen, (640, 480))

    base = frame(0)
    assert len(hud.items) == 5
    assert not pg.surfarray.array3d(frame(2999))[386:, :24].any()
    frame(3000)
    assert hud.offset == 90
    visible = frame(9000)
    assert hud.offset == 270
    assert pg.surfarray.array3d(visible)[386:, :24].any()
    assert not pg.surfarray.array3d(base)[386:, :24].any()

    window = WindowController(pg.display.get_surface(), renderer.screen, pixel_size=(640, 480))
    window.cursor = None
    window._composite = Composite(3)
    assert window.present_virtual_screen()
    assert pg.surfarray.array3d(window._pixel_frame)[386:, :24].any()
    assert not (pg.surfarray.array3d(window._pixel_frame)[:, :24] ==
                pg.surfarray.array3d(visible)[:, :24]).all()
    Composite(3).apply(visible)
    assert pg.image.tobytes(window._pixel_frame, "RGB") == pg.image.tobytes(visible, "RGB")

    gs = dict(text_renderer=renderer, backlog_manager=Mock(), choice_renderer=Mock())
    gs["backlog_manager"].is_showing_backlog.return_value = False
    motion = pg.event.Event(pg.MOUSEMOTION, pos=(1, 1), rel=(1, 1), buttons=(0, 0, 0))
    handle_events(gs, renderer.screen, [motion])
    def density(ticks):
        return pg.surfarray.array3d(frame(ticks))[386:, :24, 0].astype(bool).sum()

    full = density(9001)
    assert 0 < density(9120) < full
    handle_events(gs, renderer.screen, [motion])
    assert density(9360) == 0
    renderer.auto_mode = True
    assert pg.surfarray.array3d(frame(10000))[:40, 26:44].any()
    renderer.toggle_skip_mode()
    assert hud.offset == 300
    assert density(12120) == 0
    assert 0 < density(12240) < density(12360)
    assert hud.offset == 371 and hud.cached[1] == "SKIP"


@pytest.mark.parametrize("mode", ["AUTO", "SKIP"])
def test_hud_visible_left_edge(renderer, mode):
    hud = renderer.win95.hud
    hud._build(("", "平成11年（1999年）6月6日（日）", "", ""), mode, True)
    date = hud.base.subsurface((0, 0, 640, 24))
    indicator = hud.base.subsurface((0, 24, 40, 20))
    assert date.get_bounding_rect().left == indicator.get_bounding_rect().left == 10


def test_hud_news_calendar_and_bounds():
    from datetime import date, timedelta
    from dialogue.dialogue_hud import clock_at, news_by_date
    news = news_by_date()
    for n in range(26):
        day = date(1999, 6, 6) + timedelta(days=n)
        stories = news[day.isoformat()]
        assert len({item["text"] for item in stories}) >= 5
        assert all(item["source"].startswith("https://") for item in stories)
    assert clock_at("", 250) == ""
    assert clock_at("08:59", 250) == "09:00"
    assert clock_at("08:59", 750, "09:01") == "09:01"
    assert clock_at("23:59", 250) == "23:59"


def test_hud_rim_and_blink_are_independent_of_news(renderer, monkeypatch):
    import numpy as np
    from dialogue.event_datetime import EventDateTime

    renderer.date_display_enabled = True
    renderer.set_event_datetime(EventDateTime(1999, 6, 7, "08:00"))
    hud = renderer.win95.hud

    def frame(ticks, light=210):
        monkeypatch.setattr(pg.time, "get_ticks", lambda: ticks)
        renderer.screen.fill((light,) * 3)
        renderer.render()
        return pg.surfarray.array3d(pg.transform.scale(renderer.screen, (640, 480)))[:, :44, 0]

    on = frame(0)
    assert np.array_equal(frame(499), on)
    off = frame(500)
    xs, ys = np.nonzero(on != off)
    assert 240 <= xs.min() <= xs.max() < 252
    assert 5 <= ys.min() <= ys.max() < 23
    assert np.array_equal(frame(1000), on)
    assert np.all(pg.surfarray.array_alpha(hud.strip)[hud.rim] == 145)
    frame(1010, 32)
    assert not pg.surfarray.array_alpha(hud.strip)[hud.rim].any()
    for i in range(32):
        frame(3000 + round(i * 1000 / 30))
        assert hud.offset == 90 + i

    # Near a half-pixel boundary, the old rounding would step 2, 0, 2, 0.
    for i in range(1, 61):
        ticks = 5000 + round(i * 1000 / 30) + (19 if i % 2 else 14)
        if i == 1:
            frame(5014)
        frame(ticks)
        assert hud.offset == 150 + i
        frame(ticks)
        assert hud.offset == 150 + i
    frame(8000)
    assert hud.offset == 240


@pytest.mark.parametrize("mode", ["auto_mode", "skip_mode"])
@pytest.mark.parametrize("solo", [False, True])
def test_active_hud_label_pulses_without_disappearing(renderer, monkeypatch, mode, solo):
    from dialogue.event_datetime import EventDateTime
    renderer.date_display_enabled = True
    renderer.set_event_datetime(EventDateTime(1999, 6, 7, "08:00"))
    renderer.set_dialogue("本文", "桃子", monologue=solo)
    renderer.skip_text()
    setattr(renderer, mode, True)

    def light(t):
        monkeypatch.setattr(pg.time, "get_ticks", lambda: t)
        renderer.screen.fill("black")
        renderer.render()
        frame = pg.transform.scale(renderer.screen, (640, 480))
        return tuple(pg.surfarray.array3d(frame)[:40, 26:44].max(axis=(0, 1)))

    peak = light(0)
    assert peak[0] > peak[1] > peak[2] > 0
    assert 0 < light(1000)[0] < peak[0]
    assert light(2000) == peak
    setattr(renderer, mode, False)
    assert light(2001) == (0, 0, 0)
