import json
import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame
import pytest

from core.flow.day_flow import DayState
from menu.omoide import ANSWER, CANCEL, EXECUTE, GLASS, POWER, PREVIEW, ROWS
from menu.valuestar_audio import ACCESS_MS, MOTOR_MS
from datetime import date

from core.flow.game_flow import GameFlowController
from core.flow.scene_manager import SceneManager
from core.services.save_manager import SaveManager
from dialogue.dialogue_subsystem import DialogueSubsystem
from menu.load_screen import INSERT_MS, SaveSlotScreen


class _SlotManager:
    def __init__(self, existing=()):
        self.existing = set(existing)
        self.save_dir = "missing"

    def has_save(self, slot_name):
        return slot_name in self.existing

    def get_save_metadata(self, slot_name):
        return {"player_name": "主人公", "game_time": "5月1日 朝"}


def test_option_actions_open_manual_slot_screen():
    opened = []
    app = SimpleNamespace(show_slot_screen=opened.append)
    flow = GameFlowController(app)

    flow.handle_option_action("save")
    flow.handle_option_action("load")

    assert opened == ["save", "load"]


def _key(key=pygame.K_RETURN):
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def _click(pos):
    return [pygame.event.Event(t, button=1, pos=pos)
            for t in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)]


def _advance(slots, ms):
    slots.since -= ms
    return slots.handle_events([])


def _ready(slots):
    for phase in ("pc", "approach"):
        assert slots.phase == phase
        slots.handle_events([_key(), _key()])
    assert slots.phase == "ready"


def test_save_screen_selects_first_empty_and_confirms_overwrite():
    pygame.init()
    screen = pygame.display.set_mode((640, 480))
    manager = _SlotManager({"saveslot_01"})
    saved = []
    slots = SaveSlotScreen(screen, mode="save", save_manager=manager,
                           save_callback=lambda slot: saved.append(slot) or True)
    _ready(slots)
    assert slots.selected == 1
    slots.handle_events(_click(ROWS[0].center))
    assert slots.selected == 0 and not slots.confirming
    slots.handle_events(_click(ROWS[0].center))
    assert slots.confirming and slots.answer == 1
    slots.handle_events([_key()])
    assert not slots.confirming and not saved
    slots.handle_events(_click(EXECUTE.center))
    slots.handle_events(_click(ANSWER[0].center))
    assert slots.phase == "access" and not saved
    assert slots._frame() == "access"
    slots.since -= 220
    for _ in range(5):
        assert slots.handle_events([_key(pygame.K_ESCAPE), _key()]) is None
        assert slots.phase == "access"
    assert saved == ["saveslot_01"]
    slots.since = pygame.time.get_ticks() - MOTOR_MS - 1
    assert slots._frame() == "drive_lit"
    assert _advance(slots, ACCESS_MS) is None
    assert slots.phase == "ready" and slots.selected == 0 and "保存しました" in slots.message


def test_save_manager_copies_resume_state_and_uses_clean_thumbnail(tmp_path):
    pygame.init()
    pygame.display.set_mode((16, 16))
    manager = SaveManager(project_root=str(tmp_path))
    for filename in manager.state_files:
        path = tmp_path / "data" / "current_state" / filename
        if filename.endswith(".json"):
            path.write_text("{}", encoding="utf-8")
        else:
            path.write_text("event_id,date,count,flags\n", encoding="utf-8")
    resume = {"version": 1, "mode": "dialogue", "dialogue": {"event_id": "E001"}}
    assert manager.write_resume_state(resume)
    clean_frame = pygame.Surface((32, 24))
    clean_frame.fill((12, 34, 56))

    assert manager.save_game("saveslot_01", thumbnail_surface=clean_frame)

    saved_resume = json.loads(
        (tmp_path / "data" / "save" / "saveslot_01" / "resume_state.json").read_text(
            encoding="utf-8"
        )
    )
    thumbnail = pygame.image.load(
        tmp_path / "data" / "save" / "saveslot_01" / "thumbnail.png"
    )
    assert saved_resume == resume
    assert thumbnail.get_width() * 3 == thumbnail.get_height() * 4
    assert thumbnail.get_at((10, 10))[:3] == (12, 34, 56)


def test_slot_metadata_uses_game_era_date_and_period(tmp_path):
    manager = SaveManager(project_root=str(tmp_path))
    slot_path = tmp_path / "data" / "save" / "saveslot_01"
    slot_path.mkdir(parents=True)
    (slot_path / "time_state.json").write_text(
        json.dumps(
            {"year": 1999, "month": 5, "day": 31, "weekday": 0, "period": "朝"},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    metadata = manager.get_save_metadata("saveslot_01")

    assert metadata["game_year"] == "平成１１年"
    assert metadata["game_date_period"] == "５月３１日（月） 朝"
    assert metadata["game_time"] == "平成１１年 ５月３１日（月） 朝"


def test_slot_pixels_and_hit_targets_match_at_both_resolutions():
    pygame.init()
    frames = []
    assert PREVIEW.w * 3 == PREVIEW.h * 4
    for size in ((640, 480), (1440, 1080)):
        screen = pygame.display.set_mode(size)
        day = DayState(date(1999,6,6), (), floppy_inserted=True)
        slots = SaveSlotScreen(screen, mode="save", save_manager=_SlotManager(),
                               day_state=day, clock_text="12:35", save_callback=lambda _: True)
        _ready(slots)
        slots.render()
        frame = pygame.transform.scale(screen, (640, 480))
        frames.append(pygame.image.tobytes(frame, "RGB"))
        assert slots.pointer(GLASS.center) and slots.pointer(POWER.center) is None
        for i, row in enumerate(ROWS):
            slots.handle_events(_click(slots.canvas.stage_rect(row).center))
            assert slots.selected == i
            slots.render()
            frame = pygame.transform.scale(screen, (640,480))
            color = frame.get_at((row.right - 12,row.centery))
            assert color.b > 90 and color.r < 60
        slots.handle_events(_click(slots.canvas.stage_rect(EXECUTE).center))
        assert slots.phase == "access" and slots.pointer(GLASS.center) is False
        _advance(slots, ACCESS_MS)
        slots.handle_events(_click(slots.canvas.stage_rect(POWER).center))
        assert _advance(slots, 2700) == "go_to_menu"
    assert frames[0] == frames[1]


@pytest.mark.parametrize("mouse", [True, False])
def test_first_disk_insertion_and_load_cancel(mouse):
    from menu.load_screen import DISK
    pygame.init()
    screen = pygame.display.set_mode((640,480))
    day = DayState(date(1999,6,6), ())
    manager = _SlotManager({"saveslot_03"})
    slots = SaveSlotScreen(screen,mode="load",save_manager=manager,day_state=day,
                           cancel_action="cancel_slot", load_callback=lambda _: pytest.fail("cancelled"))
    slots.on_enter()
    assert slots._frame() == "pc_fd" and not day.floppy_inserted
    def advance(rect):
        return slots.handle_events(_click(rect.center) if mouse else [_key()])
    advance(GLASS)
    assert slots.phase == "intro"
    slots.intro.skip_text()
    advance(GLASS)
    assert slots.phase == "disk"
    # The dictionary and the keyboard border the skewed floppy in pc_fd.
    for point in ((360,250), (80,405), (58,430), (148,469)):
        slots.handle_events(_click(point))
        assert slots.phase == "disk"
    slots.handle_events([_click((58,430))[0], _click(DISK.center)[1]])
    assert slots.phase == "disk"
    if mouse:
        slots.handle_events(_click((73,466)))  # lower corner of the new label
    else:
        advance(DISK)
    assert slots.phase == "inserting" and not day.floppy_inserted
    _advance(slots, INSERT_MS)
    assert day.floppy_inserted and not day.mixer_intro_seen
    assert slots.phase == "pc"
    advance(GLASS)
    advance(GLASS)
    assert slots.selected == 2
    advance(EXECUTE)
    assert slots.confirming and slots.answer == 1
    slots.handle_events(_click(ANSWER[1].center) if mouse else [_key(pygame.K_ESCAPE)])
    assert not slots.confirming and slots.phase == "ready"
    slots.handle_events(_click(CANCEL.center) if mouse else [_key(pygame.K_ESCAPE)])
    assert _advance(slots, 2700) == "cancel_slot"
    slots.cleanup()
    slots.on_enter()
    assert slots._frame() == "pc"
    _ready(slots)
    slots.cleanup()


def test_access_failure_and_release_across_cuts():
    pygame.init()
    screen = pygame.display.set_mode((640,480))
    calls = []
    slots = SaveSlotScreen(screen,mode="save",save_manager=_SlotManager(),
                           save_callback=lambda name: calls.append(name) or False)
    _ready(slots)
    slots.handle_events([_key()])
    down,up = _click(EXECUTE.center)
    slots.handle_events([down])
    _advance(slots,ACCESS_MS)
    slots.handle_events([up])
    assert slots.phase == "ready" and calls == ["saveslot_01"]
    assert "保存できません" in slots.message
    slots.handle_events([_key(pygame.K_DOWN)])
    assert slots.selected == 1 and not slots.message


def test_empty_load_and_distinct_damaged_slots():
    pygame.init()
    screen = pygame.display.set_mode((640,480))
    manager = _SlotManager()
    slots = SaveSlotScreen(screen,mode="load",save_manager=manager)
    _ready(slots)
    assert slots.selected == -1 and slots.message
    slots.handle_events([_key()])
    assert slots.phase == "ready"
    manager.existing.update(("saveslot_01", "saveslot_02", "saveslot_03"))
    slots.access_error = lambda name,mode: {"saveslot_01":"旧形式です", "saveslot_02":"破損"}.get(name)
    slots.refresh()
    assert slots.slots[0].label == "旧形式" and slots.slots[1].label == "破損データ"
    assert slots.selected == 2 and slots.slots[2].thumbnail is None
    slots.handle_events(_click(ROWS[9].center))
    assert slots.selected == 2
    slots.handle_events([_key(pygame.K_UP)])
    slots.handle_events([_key()])
    assert slots.message == "破損" and slots.phase == "ready"


class _Scroll:
    def __init__(self):
        self.scroll_mode = False
        self.scroll_lines = []
        self.all_scroll_text = []
        self.all_scroll_speakers = []
        self.all_scroll_force_female = []
        self.current_set_line_count = 0
        self.line_speakers = []
        self.line_is_first = []
        self.line_force_female = []
        self.current_speaker = None
        self.last_added_speaker = None

    def is_scroll_mode(self):
        return self.scroll_mode


class _TextRenderer:
    def __init__(self):
        self.current_text = "保存地点の台詞"
        self.current_character_name = "ヒロイン"
        self.current_force_female = True
        self.scroll_manager = _Scroll()
        self.auto_mode = True
        self.skip_mode = True
        self.is_ready_for_next = True
        self.backlog_added_for_current = False
        self.skipped = False

    def set_dialogue(self, text, speaker, **kwargs):
        self.current_text = text
        self.current_character_name = speaker
        self.current_force_female = kwargs.get("force_female", False)
        self.backlog_added_for_current = False

    def skip_text(self):
        self.skipped = True


class _Choices:
    def __init__(self, choices=None):
        self.choices = list(choices or [])
        self.showing = bool(self.choices)

    def is_choice_showing(self):
        return self.showing

    def hide_choices(self):
        self.choices = []
        self.showing = False

    def show_choices(self, choices):
        self.choices = list(choices)
        self.showing = True


def _dialogue_shell(*, choices=None):
    shell = DialogueSubsystem.__new__(DialogueSubsystem)
    shell.event_file = "events/E001.ks"
    shell.current_event_id = "E001"
    shell._last_saved_paragraph = -2
    shell._pending_resume_bgm = None
    shell.game_state = {
        "dialogue_data": [[None] * 14 for _ in range(20)],
        "current_paragraph": 7,
        "ir_data": {"steps": [{} for _ in range(10)]},
        "ir_step_index": 4,
        "background_state": {
            "current_bg": "school",
            "pos": [2, 3],
            "zoom": 1.0,
            "anim": {"target_x": 20, "target_y": 30, "target_zoom": 1.4},
        },
        "active_characters": ["ヒロイン"],
        "character_pos": {"ヒロイン": [10, 11]},
        "character_zoom": {"ヒロイン": 1.0},
        "character_anim": {
            "ヒロイン": {"target_x": 40, "target_y": 50, "target_zoom": 1.2}
        },
        "character_expressions": {"ヒロイン": {"eye": "eye01"}},
        "character_torso": {"ヒロイン": "body01"},
        "character_blink_enabled": {"ヒロイン": True},
        "character_hide_pending": {},
        "character_part_fades": {},
        "character_blink_state": {},
        "character_blink_timers": {},
        "fade_state": {
            "type": "fadein",
            "active": True,
            "alpha": 100,
            "color": (0, 0, 0),
            "start_time": 10,
            "duration": 1000,
        },
        "text_renderer": _TextRenderer(),
        "choice_renderer": _Choices(choices),
        "backlog_manager": SimpleNamespace(entries=[{"speaker": "A", "text": "B"}], is_showing=True),
        "bgm_manager": SimpleNamespace(current_bgm="theme.ogg", target_volume=0.3, current_loop=True),
    }
    return shell


def test_dialogue_snapshot_restores_settled_visual_and_choice_state():
    source = _dialogue_shell(choices=["選択肢A", "選択肢B"])
    snapshot = source.export_save_state()
    json.dumps(snapshot, ensure_ascii=False)
    target = _dialogue_shell()
    target.restore_save_state(snapshot)

    state = target.game_state
    assert state["current_paragraph"] == 7
    assert state["ir_step_index"] == 4
    assert state["background_state"]["pos"] == [20, 30]
    assert state["background_state"]["zoom"] == 1.4
    assert state["character_pos"]["ヒロイン"] == [40, 50]
    assert state["character_zoom"]["ヒロイン"] == 1.2
    assert state["character_anim"] == {}
    assert state["text_renderer"].current_text == "保存地点の台詞"
    assert state["text_renderer"].skipped is True
    assert state["text_renderer"].auto_mode is False
    assert state["text_renderer"].skip_mode is False
    assert state["choice_renderer"].choices == ["選択肢A", "選択肢B"]
    assert state["backlog_manager"].is_showing is False
    assert target._pending_resume_bgm["file"] == "theme.ogg"


def _scheduled_dialogue(app):
    from datetime import date
    from core.flow.day_flow import DayFlow, DaySchedule, DayState
    day = date(1999, 6, 7)
    app.day_flow = DayFlow(DaySchedule({day: ("E001",)}, []), None)
    app.day_flow.state = DayState(day, (), ("E001",))


def test_application_resumes_loaded_dialogue_snapshot(monkeypatch):
    import main

    restored = []
    snapshot = {
        "event_file": "events/E001.ks",
        "event_id": "E001",
        "paragraph_index": 7,
    }
    manager = SimpleNamespace(
        get_resume_state=lambda: {
            "mode": "dialogue",
            "dialogue": snapshot,
            "completion": None,
            "version": 2,
            "day": app.day_flow.snapshot(),
        }
    )

    class FakeDialogue:
        def __init__(self, screen, virtual_screen, event_file, *, story_flags_path):
            self.game_state = {"text_renderer": SimpleNamespace(set_event_datetime=lambda value: None)}
            self.current_event_id = "E001"

        def restore_save_state(self, value):
            restored.append(value)

        def on_enter(self):
            restored.append("entered")

        def cleanup(self):
            pass

    app = main.GameApplication.__new__(main.GameApplication)
    app.scene_manager = SceneManager(initial_mode="menu")
    app.screen = pygame.Surface((1440, 1080))
    app.virtual_screen = app.screen
    app.window_surface = None
    app.current_event_id = None
    monkeypatch.setattr(main, "get_save_manager", lambda: manager)
    monkeypatch.setattr(main, "DialogueSubsystem", FakeDialogue)

    _scheduled_dialogue(app)
    app.resume_loaded_state()

    assert restored == [snapshot, "entered"]
    assert app.current_mode == "dialogue"
    assert app.current_event_id == "E001"
    assert app.day_flow.state.current_event_id == "E001"


def test_application_saves_dialogue_resume_state_with_pre_option_frame(
    tmp_path, monkeypatch
):
    import main

    manager = SaveManager(project_root=str(tmp_path))
    for filename in manager.state_files:
        path = tmp_path / "data" / "current_state" / filename
        if filename.endswith(".json"):
            path.write_text("{}", encoding="utf-8")
        else:
            path.write_text("event_id,date,count,flags\n", encoding="utf-8")

    class DialogueStub(DialogueSubsystem):
        def __init__(self):
            pass

        def export_save_state(self):
            return {
                "event_file": "events/E001.ks",
                "event_id": "E001",
                "paragraph_index": 7,
            }

    app = main.GameApplication.__new__(main.GameApplication)
    app.scene_manager = SceneManager(initial_mode="dialogue")
    _scheduled_dialogue(app)
    app.current_subsystem = DialogueStub()
    (tmp_path / "data/current_state/time_state.json").write_text(
        json.dumps({"year": 1999, "month": 6, "day": 7}), encoding="utf-8"
    )
    app._option_snapshot = pygame.Surface((40, 30))
    app._option_snapshot.fill((90, 80, 70))
    monkeypatch.setattr(main, "get_save_manager", lambda: manager)

    assert app._save_manual_slot("saveslot_01")

    resume_path = tmp_path / "data" / "save" / "saveslot_01" / "resume_state.json"
    resume = json.loads(resume_path.read_text(encoding="utf-8"))
    thumbnail = pygame.image.load(
        tmp_path / "data" / "save" / "saveslot_01" / "thumbnail.png"
    )
    assert resume["mode"] == "dialogue"
    assert resume["dialogue"]["paragraph_index"] == 7
    assert thumbnail.get_at((20, 20))[:3] == (90, 80, 70)

def test_camera_holds_and_disk_lock_cue(monkeypatch):
    pygame.init()
    now = 0
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now)
    slots = SaveSlotScreen(pygame.display.set_mode((640, 480)), mode="save",
                           day_state=DayState(date(1999, 6, 6), ()), save_manager=_SlotManager())
    sounds = []
    monkeypatch.setattr(slots.audio, "play", lambda name, *args: sounds.append(name))
    for now in (0, 1450, 1649):
        slots.handle_events([])
        assert slots.phase == "pc" and slots._frame() == "pc_fd"
    now = 1650
    slots.handle_events([])
    slots.intro.skip_text()
    slots.handle_events([_key()])
    slots.handle_events([_key()])
    sounds.clear()
    start = now
    for offset, shot in [(0, "pc_fd"), (250, "insert1"), (759, "insert1"), (760, "insert1"),
                         (940, "insert2"), (1100, "insert3"), (1240, "drive"), (1979, "drive"),
                         (1980, "pc"), (3079, "pc"), (3080, "approach2")]:
        now = start + offset
        slots.handle_events([])
        assert slots._frame() == shot
        assert slots.day.floppy_inserted == (offset >= 1240)
        assert sounds == (["insert"] if offset >= 760 else [])


def test_escape_powers_down_before_retreat_and_respects_current_shot(monkeypatch):
    pygame.init()
    now = 0
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now)
    screen = pygame.display.set_mode((640, 480))
    slots = SaveSlotScreen(screen, mode="save", save_manager=_SlotManager())
    _ready(slots)
    slots.render()
    lit = screen.copy()
    slots.handle_events([_key(pygame.K_ESCAPE)])
    now = 260
    assert slots.handle_events([_key()]) is None and slots._frame() == "crt_off"
    slots.render()
    assert screen.get_at((502, 453)).g < lit.get_at((502, 453)).g
    assert screen.get_at((320, 182)).b < lit.get_at((320, 182)).b
    assert screen.get_at((320, 362)).b < lit.get_at((320, 362)).b
    for now, shot in [(640, "approach3"), (1000, "pc"), (1900, "pc")]:
        assert slots.handle_events([_key(pygame.K_ESCAPE)]) is None
        assert slots._frame() == shot
    now = 2700
    assert slots.handle_events([]) == "go_to_menu"
    slots = SaveSlotScreen(screen, mode="load", save_manager=_SlotManager(),
                           day_state=DayState(date(1999, 6, 6), ()))
    slots.handle_events([_key(pygame.K_ESCAPE)])
    assert slots._frame() == "pc_fd"
    assert _advance(slots, 400) is None
    assert _advance(slots, 650) == "go_to_menu"


def test_glass_does_not_overpaint_the_four_corners_of_the_bezel():
    from menu.load_screen import photo
    from menu.valuestar_crt import FACE, tube

    pygame.init()
    lit = photo("crt")
    desktop = pygame.Surface(GLASS.size)
    display = tube(photo("crt_off"), lit).expose(desktop)
    for x in (FACE.left, FACE.right - 1):
        for y in (FACE.top, FACE.bottom - 1):
            assert display.get_at((x, y)) == lit.get_at((x, y))
    assert display.get_at(FACE.center).g < 45
