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


def test_date_card_click_skips_but_checklist_waits(monkeypatch):
    from core.ui.day_schedule import DayScheduleScreen
    monkeypatch.setattr("core.ui.date_card._keys", lambda: {})
    args = (pygame.Surface((640, 480)), date(1999, 6, 6), [], True)
    card = DayScheduleScreen(*args, fixed=True)
    click = [pygame.event.Event(kind, button=1, pos=(320, 240))
             for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)]
    assert card.handle_events(click) == BeginDay(())
    checklist = DayScheduleScreen(*args)
    assert checklist.card is None and checklist.handle_events([]) is None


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
        def __init__(self, screen, virtual_screen, event_file, *, story_flags_path):
            super().__init__(screen)
            self.event_file = event_file
            self.current_event_id = Path(event_file).stem
            renderer = SimpleNamespace(set_event_datetime=lambda value: None)
            self.game_state = {"text_renderer": renderer}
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
    result = app.current_subsystem._activate_choice(1)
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
