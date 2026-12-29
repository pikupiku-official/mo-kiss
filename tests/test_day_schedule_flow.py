from datetime import date
import json
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from core.flow.day_flow import DaySchedule
from core.flow.game_flow import BeginDay, DialogueEnded
from core.runtime.subsystem_base import SubsystemBase
from core.ui.classic import ClassicCanvas
from core.ui.option_overlay import OptionImageOverlay


EVENTS_DIR = Path(__file__).resolve().parents[1] / "events"


@pytest.mark.parametrize("day,first,initial,shortest", [
    (date(1999, 6, 6), True, "", ""),
    (date(1999, 6, 7), False, "1999/06/06", "1999/06/0"),
    (date(1999, 7, 1), False, "1999/06/30", "1999/0"),
    (date(2000, 1, 1), False, "1999/12/31", ""),
])
def test_date_card_without_audio(monkeypatch, day, first, initial, shortest):
    from core.ui.day_schedule import DayScheduleScreen
    monkeypatch.setattr("core.ui.date_card._keys", lambda: {})
    screen = DayScheduleScreen(pygame.Surface((640, 480)), day, [], True,
                               fixed=True, first_day=first)
    seen = [screen.card.text]
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now)
    # A year rollover can erase and retype all ten characters before the hold and fade.
    for now in range(0, 8000, 33):
        result = screen.handle_events([])
        seen.append(screen.card.text)
        if result:
            break
    assert result == BeginDay(())
    assert seen[0] == initial and min(seen, key=len) == shortest
    assert seen[-1] == day.strftime("%Y/%m/%d")
    assert not screen.card.cursor
    assert screen.card.opacity == 0


def test_date_holds_then_fades(monkeypatch):
    from core.ui.date_card import DateCard
    monkeypatch.setattr("core.ui.date_card._keys", lambda: {})
    card = DateCard(date(1999, 6, 6), True)
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now)
    for now in range(0, 4000, 33):
        assert not card.tick()
        if not card.steps:
            break
    assert 2400 <= now <= 2600
    assert 1255 <= card.due - now <= 1280
    assert card.FADE_MS == 1040
    now = card.due
    assert not card.tick() and card.opacity == 255
    now = card.due + card.FADE_MS // 2
    assert not card.tick() and card.opacity == 128
    now = card.due + card.FADE_MS
    assert card.tick() and card.opacity == 0


def test_date_card_grain_only_removes_pixels(monkeypatch):
    from core.ui.date_card import DateCard
    monkeypatch.setattr("core.ui.date_card._keys", lambda: {})
    card = DateCard(date(1999, 6, 6), True)
    card.text, card.cursor = card.target, False
    previous = None
    for level in (255, 192, 128, 64, 0):
        card.opacity = level
        surface = pygame.Surface((640, 480), pygame.SRCALPHA)
        card.draw(surface)
        mask = pygame.mask.from_surface(surface)
        if previous is not None:
            assert mask.count() < previous.count()
            assert mask.overlap_area(previous, (0, 0)) == mask.count()
        previous = mask
    assert mask.count() == 0


def test_date_card_ignores_advance_but_checklist_accepts_input(monkeypatch):
    from core.ui.day_schedule import DayScheduleScreen
    monkeypatch.setattr("core.ui.date_card._keys", lambda: {})
    args = (pygame.Surface((640, 480)), date(1999, 6, 6), [], True)
    card = DayScheduleScreen(*args, fixed=True)
    click = [pygame.event.Event(kind, button=1, pos=(320, 240))
             for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)]
    assert card.handle_events(click) is None
    for key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER, pygame.K_LCTRL):
        assert card.handle_events([pygame.event.Event(pygame.KEYDOWN, key=key)]) is None
    card.card.steps.clear()
    card.card.due = -card.card.FADE_MS
    assert card.handle_events(click[:1]) == BeginDay(())
    checklist = DayScheduleScreen(*args)
    assert checklist.card is None and checklist.handle_events([]) is None
    assert checklist.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)]) == BeginDay(())


@pytest.fixture
def campaign(tmp_path, monkeypatch):
    monkeypatch.setenv("MOKISS_PROFILE_ROOT", str(tmp_path / "profile"))
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    import main
    from core.services import save_manager, time_manager
    from dialogue import name_manager

    monkeypatch.setattr(save_manager, "_save_manager", None)
    monkeypatch.setattr(time_manager, "_time_manager", None)
    monkeypatch.setattr(name_manager, "_name_manager", None)

    class DialogueStub(SubsystemBase):
        def __init__(self, screen, virtual_screen, event_file, *, story_flags_path, defer_assets=False):
            super().__init__(screen)
            self.event_file = event_file
            self.current_event_id = Path(event_file).stem
            renderer = SimpleNamespace(set_event_datetime=lambda value: None)
            self.game_state = {"text_renderer": renderer, "ir_data": {"steps": []},
                               "se_manager": SimpleNamespace(prepare_effects=lambda steps: None)}
            self.paragraph_index = 0

        def export_save_state(self):
            return {
                "event_file": self.event_file,
                "event_id": self.current_event_id,
                "paragraph_index": self.paragraph_index,
            }

        def restore_save_state(self, snapshot):
            self.paragraph_index = snapshot["paragraph_index"]

        def handle_events(self, events=None):
            return None

        def update(self):
            pass

        def render(self):
            pass

    monkeypatch.setattr(main, "DialogueSubsystem", DialogueStub)
    schedule_file = tmp_path / "schedule.json"

    def build(entries):
        config = json.loads((EVENTS_DIR / "day_schedule.json").read_text(encoding="utf-8"))
        config["events"] = entries
        schedule_file.write_text(json.dumps(config), encoding="utf-8")
        app = main.GameApplication(day_schedule=DaySchedule.load(schedule_file, EVENTS_DIR))
        assert app.initialize()
        manager = save_manager.get_save_manager()
        assert manager.reset_current_state()
        app._handle_transition("new_game")
        return app, manager

    yield build
    pygame.quit()


def _event(event_id, hour, *, order=0, required=False, **fields):
    return {
        "event_id": event_id, "start_date": "1999-06-08", "end_date": "1999-06-09",
        "time": hour, "order": order, "required": required, "label": event_id,
        **fields,
    }


def _finish_intro(app):
    for day, event_id in ((6, "E000"), (7, "E001")):
        assert app.current_subsystem.fixed
        assert app.current_subsystem.date_text == f"1999/06/{day:02d}"
        assert app.current_subsystem.options == ()
        app.current_subsystem.render()
        assert app.screen.get_at((100, 100))[:3] == (0, 0, 0)
        app._handle_transition(BeginDay(()))
        assert app.current_event_id == event_id
        app._handle_transition(DialogueEnded())
    assert app.current_subsystem.date_text == "1999/06/08"
    assert not app.current_subsystem.fixed


def test_mixer_intro_follows_saved_progress(campaign):
    app, _ = campaign([])
    flow = app.day_flow
    assert not flow.state.mixer_intro_seen
    flow.state.mixer_intro_seen = True
    _finish_intro(app)
    assert flow.state.mixer_intro_seen
    assert app._save_manual_slot("saveslot_01")
    flow.start_game()
    assert not flow.state.mixer_intro_seen
    assert app._load_manual_slot("saveslot_01")
    app.resume_loaded_state()
    assert flow.state.mixer_intro_seen
    legacy = flow.snapshot()
    legacy.pop("mixer_intro_seen")
    assert not flow.read_snapshot(legacy, playback=False).mixer_intro_seen


def test_fixed_dates_and_empty_day_use_calendar(campaign):
    app, _ = campaign([])
    assert set(app.main_menu.menu_choices.choices) == {"はじめから", "つづきから", "設定", "終了"}
    _finish_intro(app)
    app._handle_transition(BeginDay(()))
    assert app.day_flow.game_date == date(1999, 6, 9)
    app.day_flow._get_time_manager().set_game_date(date(1999, 7, 31))
    app.day_flow.open_day()
    app.switch_to_day_schedule()
    app._handle_transition(BeginDay(()))
    assert app.day_flow.game_date == date(1999, 8, 1)


def test_checked_plans_resume_without_replaying_previous_event(campaign):
    app, manager = campaign([
        _event("E008", "15:00", order=1),
        _event("E006", "12:30"),
        _event("E007", "15:00", order=0, required=True),
    ])
    _finish_intro(app)
    screen = app.current_subsystem
    assert screen.checked == {"E006", "E008"}
    assert screen.has_required

    # Keyboard moves past the first check, then mouse toggles the second check.
    screen.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN)])
    _, row = list(screen._visible_rows())[1]
    pos = tuple(round(coordinate * 2.25) for coordinate in row.center)
    screen.handle_events([
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos),
        pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos),
    ])
    assert screen.checked == {"E006"}
    assert app._save_manual_slot("saveslot_01")
    screen.checked.clear()
    assert app._load_manual_slot("saveslot_01")
    app.resume_loaded_state()
    assert app.current_subsystem.checked == {"E006"}
    assert app.current_subsystem.focus == 1

    app._handle_transition(BeginDay(("E006",)))
    assert app.day_flow.state.queue == ("E006", "E007")
    app._handle_transition(DialogueEnded())
    assert app.current_event_id == "E007"
    app.current_subsystem.paragraph_index = 9
    assert app._save_manual_slot("saveslot_02")
    app._handle_transition(DialogueEnded())
    assert app.day_flow.game_date == date(1999, 6, 9)
    app.switch_to_load()
    selector = app.current_subsystem
    for key in (pygame.K_RETURN, pygame.K_RETURN, pygame.K_DOWN, pygame.K_RETURN):
        selector.handle_events([pygame.event.Event(pygame.KEYDOWN, key=key)])
    assert selector.phase == "access" and selector.selected == 1
    selector.since -= 1900
    selector.handle_events([])
    selector.since -= 300
    result = selector.handle_events([])
    assert result == "continue_game"
    app._handle_transition(result)
    assert app.current_event_id == "E007"
    assert app.current_subsystem.paragraph_index == 9
    assert app.day_flow.state.position == 1
    assert app.event_progress.event_status()["E006"] == (True, True)
    assert manager.get_resume_state()["day"]["queue"] == ["E006", "E007"]


def test_common_only_and_later_unlock(campaign):
    app, manager = campaign([
        _event("E006", "12:30", required=True),
        _event("E007", "13:00"),
        _event("E012", "14:00"),
    ])
    _finish_intro(app)
    assert app.current_subsystem.options == (("E007", "E007"),)
    app._handle_transition(BeginDay(()))
    assert app.day_flow.state.queue == ("E006",)

    # Stand in for a KS event_control unlock during playback.
    flags = Path(manager.current_state_dir) / "completed_events.csv"
    flags.write_text(
        flags.read_text(encoding="utf-8").replace("E012,,0,FALSE", "E012,,0,TRUE"),
        encoding="utf-8",
    )
    app._handle_transition(DialogueEnded())
    assert app.current_subsystem.options == (("E007", "E007"), ("E012", "E012"))
    assert not app.current_subsystem.has_required


def test_one_check_can_schedule_a_chain_with_a_locked_later_part(campaign):
    app, _ = campaign([
        _event("E012", "15:00", order=2, group="chain", label="連作"),
        _event("E008", "15:00", order=1, required=True),
        _event("E006", "12:30", group="chain", label="連作"),
    ])
    _finish_intro(app)
    assert app.event_progress.event_status()["E012"] == (False, False)
    assert app.current_subsystem.options == (("chain", "連作"),)

    app._handle_transition(BeginDay(("chain",)))

    assert app.day_flow.state.queue == ("E006", "E008", "E012")


def test_old_slot_and_partial_load_leave_current_state_intact(campaign):
    app, manager = campaign([])
    slot = Path(manager.save_dir) / "saveslot_01"
    slot.mkdir()
    resume = slot / "resume_state.json"
    old = '{"version": 1, "mode": "home"}'
    resume.write_text(old, encoding="utf-8")
    assert not app._load_manual_slot(slot.name)
    assert not app._save_manual_slot(slot.name)
    assert resume.read_text(encoding="utf-8") == old
    assert app._save_manual_slot("saveslot_02")
    broken = Path(manager.save_dir) / "saveslot_02" / "time_state.json"
    broken.write_text('{"year": 1999, "month": 6, "day": 7}', encoding="utf-8")
    assert not app._load_manual_slot("saveslot_02")
    assert app.day_flow.game_date == date(1999, 6, 6)


def test_bad_dialogue_position_does_not_replace_live_progress(campaign):
    app, manager = campaign([])
    app._handle_transition(BeginDay(()))
    assert app._save_manual_slot("saveslot_01")
    saved = Path(manager.save_dir) / "saveslot_01" / "resume_state.json"
    state = json.loads(saved.read_text(encoding="utf8"))
    state["dialogue"]["paragraph_index"] = "abc"
    saved.write_text(json.dumps(state), encoding="utf8")
    current = manager.get_resume_state()
    assert not app._load_manual_slot("saveslot_01")
    assert manager.get_resume_state() == current


def test_disk_insertion_survives_midnight_but_not_a_new_game(campaign):
    app, _ = campaign([])
    flow = app.day_flow
    assert not flow.state.floppy_inserted
    flow.state.floppy_inserted = True
    _finish_intro(app)
    assert flow.state.floppy_inserted and not flow.state.mixer_intro_seen
    legacy = flow.snapshot()
    legacy.pop("floppy_inserted")
    assert not flow.read_snapshot(legacy,playback=False).floppy_inserted
    flow.start_game()
    assert not flow.state.floppy_inserted


def test_classic_canvas_retains_single_pixel_lines_after_presentation():
    canvas = ClassicCanvas(pygame.Surface((1440, 1080)))
    canvas.surface.fill((255, 255, 255))
    pygame.draw.line(canvas.surface, (0, 0, 0), (13, 11), (13, 154))
    pygame.draw.line(canvas.surface, (0, 0, 0), (15, 37), (51, 37))

    canvas.present()

    presented = pygame.transform.scale(canvas.screen, (640, 480))
    assert pygame.image.tobytes(presented, "RGB") == pygame.image.tobytes(canvas.surface, "RGB")


def test_campaign_uses_phone_option_with_slots_only_during_the_story(campaign):
    app, _ = campaign([])
    app.show_option()
    overlay = app.option_subsystem.overlay
    assert isinstance(overlay, OptionImageOverlay)
    assert 3 not in overlay.disabled_numbers and 4 not in overlay.disabled_numbers
    assert 5 in overlay.disabled_numbers
    overlay.move_selection(4)
    assert overlay.selected_number == 6

    app.hide_option()
    app.switch_to_menu()
    app.show_option()
    overlay = app.option_subsystem.overlay
    assert isinstance(overlay, OptionImageOverlay)
    assert {3, 4} <= overlay.disabled_numbers


def test_fixed_day_prepares_once_before_commit(campaign, monkeypatch):
    app, _ = campaign([])
    scene = app.current_subsystem
    from threading import Event
    release = Event()
    finished = Event()

    def prepare(state, *, cancelled, progress):
        assert release.wait(3)
        finished.set()

    monkeypatch.setattr("dialogue.character_images.prepare_character_images", prepare)
    scene.update()
    assert scene.preload is not None
    scene.card.steps.clear()
    release.set()
    assert finished.wait(3)
    for _ in range(100):
        scene.update()
        if scene.preload is None:
            break
        pygame.time.wait(1)
    prepared = scene.prepared
    assert prepared.event_file == "events/E000.ks"
    assert app.day_flow.state.queue is None
    scene.card.due = -scene.card.FADE_MS
    app._handle_transition(scene.handle_events([]))
    assert app.current_subsystem is prepared
    assert app.current_event_id == "E000"


def test_late_preload_continues_on_loading_screen(campaign, monkeypatch):
    from threading import Event

    app, _ = campaign([])
    scene = app.current_subsystem
    release = Event()
    started = Event()
    states = []
    shown = []

    def prepare(state, *, cancelled, progress):
        states.append(state)
        progress(57)
        started.set()
        assert release.wait(3)
        progress(95)

    def show(self, message, progress):
        shown.append(progress)
        release.set()

    monkeypatch.setattr("dialogue.character_images.prepare_character_images", prepare)
    monkeypatch.setattr("core.ui.loading_screen.LoadingScreen.show", show)
    scene.update()
    assert started.wait(3)
    scene.card.steps.clear()
    scene.card.due = -scene.card.FADE_MS
    result = scene.handle_events([])
    assert result == BeginDay(()) and scene.card.opacity == 0
    assert not shown
    app._handle_transition(result)
    assert shown == [57, 95, 100]
    assert len(states) == 1 and app.current_subsystem.game_state is states[0]


@pytest.mark.parametrize("from_menu", [True, False])
def test_slot_feedback_covers_save_and_restore(campaign, monkeypatch, from_menu):
    from core.ui.loading_screen import LoadingScreen, report_loading_progress

    app, _ = campaign([])
    app._handle_transition(BeginDay(()))
    app.current_subsystem.paragraph_index = 7
    app.show_option()
    frames = []
    original = LoadingScreen.show

    def record(screen, message, progress=None):
        frames.append((message, progress))
        original(screen, message, progress)

    monkeypatch.setattr(LoadingScreen, "show", record)
    app.show_slot_screen("save")
    selector = app.slot_screen
    enter = [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)]
    selector.handle_events(enter)
    selector.intro.skip_text()
    selector.handle_events(enter)
    selector.handle_events(enter)
    selector.since -= 2000
    selector.handle_events([])
    assert app.day_flow.state.floppy_inserted
    assert selector.phase == "pc"
    selector.handle_events(enter)
    selector.handle_events(enter)
    selector.handle_events(enter)
    selector.render()
    assert selector.phase == "access"
    selector.since -= 1900
    assert selector.handle_events([]) is None
    assert selector.phase == "ready" and selector.slots[0].exists
    assert app.slot_screen is selector and app.option_subsystem
    selector.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)])
    selector.since -= 2700
    app._handle_slot_result(selector.handle_events([]))
    assert app.slot_screen is None and app.option_subsystem
    assert not frames

    if from_menu:
        app.hide_option()
        app.switch_to_menu()
        app.switch_to_load()
        selector = app.current_subsystem
    else:
        app.show_slot_screen("load")
        selector = app.slot_screen

    flow = app._get_session_flow()
    factory = flow._dialogue_factory

    def create(event_file):
        report_loading_progress(2)
        report_loading_progress(60)
        return factory(event_file)

    monkeypatch.setattr(flow, "_dialogue_factory", create)
    for phase in ("pc", "approach", "ready"):
        assert selector.phase == phase
        selector.handle_events(enter)
    if not from_menu:
        assert selector.confirming and selector.answer == 1
        selector.handle_events([pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT)])
        selector.handle_events(enter)
    assert selector.phase == "access"
    selector.since -= 1900
    assert selector.handle_events([]) is None
    assert selector.phase == "black"
    assert not frames
    selector.render()
    assert app.screen.get_at((320,240))[:3] == (0,0,0)
    selector.since -= 300
    result = selector.handle_events([])
    if from_menu:
        app._handle_transition(result)
    else:
        app._handle_slot_result(result)
    assert frames == [
        ("ゲームを復元中・・・", 0),
        ("シナリオを読み込み中・・・", 2),
        ("画像を読み込み中・・・", 60),
        ("ゲームを復元中・・・", 100),
    ]
    assert app.day_flow.state.floppy_inserted
    assert app.current_subsystem.paragraph_index == 7
    assert not app.slot_screen and not app.option_subsystem
