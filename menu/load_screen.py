"""The VALUESTAR shared by the phone and the main menu."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pygame as pg

from core.path_utils import get_project_root
from core.runtime.subsystem_base import SubsystemBase
from core.services.save_manager import get_save_manager
from core.services.settings_manager import get_settings_manager
from core.ui.classic import ENTER_KEYS
from menu.dialogue_choice_list import MenuCanvas
from menu.omoide import (
    ANSWER,
    CANCEL,
    CLOSE,
    EXECUTE,
    GLASS,
    POWER,
    PREVIEW,
    ROWS,
    Omoide,
    arrow,
)
from menu.valuestar_audio import ACCESS_MS, FADE_MS, LOCK_MS, MOTOR_MS, MachineAudio
from menu.valuestar_crt import desktop_point, tube

# The keyboard, disk and monitor all fit in the same three-quarter view.
# Hold that photo, then move directly to the monitor in discrete steps.
PC_MS = 1650
AFTER_INSERT_MS = 1100
APPROACH = (("approach2", 170), ("approach4", 130), ("crt_off", 420))
WAKE_MS = 680
INSERT_START = 760
INSERT_MS = INSERT_START + LOCK_MS + 740
RETREAT = (
    ("crt_off", 620), ("approach3", 150), ("approach1", 125),
    ("pc", 1040),
)
LOCKED = ("fade", "access", "black", "off", "done", "inserting")
DISK = pg.Rect(53, 426, 102, 50)
ADVANCE = (*ENTER_KEYS, pg.K_SPACE)


def _on_disk(point):
    # The left and right edges of the tilted floppy in pc_fd.png.
    x, y = point
    t = (y - DISK.top) / DISK.height
    return 0 <= t < 1 and 80 - 27*t <= x <= 154 - 26*t


def _duration(shots):
    return sum(ms for _, ms in shots)


def _shot(shots, elapsed):
    for name, ms in shots:
        if elapsed < ms:
            return name
        elapsed -= ms
    return shots[-1][0]


@lru_cache(maxsize=14)
def photo(name):
    return pg.image.load(str(Path(get_project_root()) / "images/UI/valuestar" / f"{name}.png"))


@dataclass
class Slot:
    name: str
    exists: bool
    metadata: dict
    error: str
    thumbnail: pg.Surface | None

    @property
    def label(self):
        if not self.exists:
            return "データなし"
        if self.error:
            return "旧形式" if "旧形式" in self.error else "破損データ"
        return self.metadata.get("player_name") or "名前なし"


class SaveSlotScreen(SubsystemBase):
    SLOT_COUNT = 10

    def __init__(
        self,
        screen,
        *,
        mode,
        save_manager=None,
        cancel_action="go_to_menu",
        save_callback=None,
        load_callback=None,
        access_error=None,
        day_state=None,
        clock_text="",
        read_mail=False,
        bgm=None,
        scene_sounds=(),
    ):
        if mode not in ("save", "load"):
            raise ValueError("mode must be 'save' or 'load'")
        super().__init__(screen)
        self.mode = mode
        self.day = day_state
        self.clock_text = clock_text
        self.read_mail = read_mail
        self.save_manager = save_manager or get_save_manager()
        self.cancel_action = cancel_action
        self.action = save_callback if mode == "save" else load_callback
        self.access_error = access_error
        self.canvas = MenuCanvas(screen)
        self.ui = Omoide()
        self.audio = MachineAudio(bgm, scene_sounds)
        self.previous = None
        self._reset()
        self.reopening = False

    def _reset(self):
        self.intro = None
        self.loaded = False
        self.confirming = False
        self.answer = 1
        self.pressed = None
        self.last_click = None
        self.refresh()
        self.wide_ms = PC_MS
        self._cut("pc")

    def on_enter(self):
        if self.reopening:
            self._reset()
        # Keep the last phone frame on screen until the dialogue audio is quiet.
        self.previous = pg.transform.scale(self.screen, self.canvas.surface.get_size())
        self._cut("fade" if self.audio.enter() else "pc")
        self.reopening = True

    def cleanup(self):
        self.audio.exit(self.loaded)
        self.previous = None
        self.intro = None

    def _cut(self, phase):
        self.phase = phase
        self.since = pg.time.get_ticks()
        self.pressed = self.last_click = self.mouse_down = None

    @property
    def elapsed(self):
        return pg.time.get_ticks() - self.since

    @property
    def first(self):
        return self.day is not None and not self.day.floppy_inserted

    def _read_slot(self, number):
        name = f"saveslot_{number:02d}"
        if not self.save_manager.has_save(name):
            return Slot(name, False, {}, "", None)
        error = self.access_error(name, "load") if self.access_error else None
        metadata = self.save_manager.get_save_metadata(name)
        thumbnail = None
        directory = getattr(self.save_manager, "save_dir", None)
        if directory:
            try:
                image = pg.image.load(str(Path(directory) / name / "thumbnail.png"))
                thumbnail = pg.transform.scale(image, PREVIEW.size)
            except (pg.error, OSError):
                pass
        return Slot(name, True, metadata, error or "", thumbnail)

    def refresh(self, preferred=None):
        self.display_key = None
        self.slots = [self._read_slot(n) for n in range(1, self.SLOT_COUNT + 1)]
        if preferred is not None:
            self.selected = preferred
        elif self.mode == "save":
            self.selected = next((i for i, s in enumerate(self.slots) if not s.exists), 0)
        else:
            self.selected = next(
                (i for i, s in enumerate(self.slots) if s.exists and not s.error),
                next((i for i, s in enumerate(self.slots) if s.exists), -1),
            )
        self.message = "ロードできるデータがありません。" if self.selected < 0 else ""

    def enabled(self, index):
        return self.mode == "save" or self.slots[index].exists

    def _after_wide_shot(self):
        if self.first:
            from dialogue.text_renderer import TextRenderer

            self.intro = TextRenderer(self.canvas.surface)
            self.intro.enable_win95()
            self.intro.enable_date_display(False)
            self.intro.set_char_delay(get_settings_manager().text_delay_ms())
            line = "父さんが仕事に使ってたパソコン。\nアメリカに行ってからは、すっかり僕専用だな。"
            if self.read_mail:
                line = (
                    "父さんがＮＥＣの社内割引で買った仕事用のパソコン。\n"
                    "「使い倒しなさい」か。じゃ、遠慮なく。"
                )
            self.intro.set_dialogue(line, monologue=True)
            self._cut("intro")
        else:
            self._cut("approach")

    def _start_access(self):
        self.confirming = False
        self.outcome = None
        self._cut("access")
        self.audio.play(self.mode, pan=0.12)

    def _execute(self):
        if self.selected < 0:
            return
        slot = self.slots[self.selected]
        self.message = (self.access_error(slot.name, self.mode) or "") if self.access_error else ""
        if self.message:
            return
        if (self.mode == "save" and slot.exists) or (self.mode == "load" and self.day is not None):
            self.confirming = True
            self.answer = 1
            self.last_click = None
        else:
            self._start_access()

    def _access(self):
        # The first frame must reach the display before any synchronous IO.
        slot = self.slots[self.selected]
        if self.outcome is None and self.elapsed >= 180:
            action = self.action
            if action is None:
                action = (
                    self.save_manager.save_game if self.mode == "save" else self.save_manager.load_game
                )
            try:
                self.outcome = bool(action(slot.name))
            except (OSError, ValueError, KeyError, TypeError):
                self.outcome = False
        if self.elapsed < ACCESS_MS or self.outcome is None:
            return
        if self.outcome and self.mode == "load":
            self.loaded = True
            self._cut("black")
            return
        if self.outcome:
            self.refresh(self.selected)
            self.message = f"記録 {self.selected + 1:02} に保存しました。"
        else:
            error = self.access_error(slot.name, self.mode) if self.access_error else None
            self.message = error or (
                "保存できません。空き容量と書き込み権限を確認してください。"
                if self.mode == "save"
                else "読み込めません。記録が破損している可能性があります。"
            )
        self._cut("ready")

    def _tick(self):
        ms = self.elapsed
        gain = 1.0
        if self.phase == "off":
            gain = max(0, min(1, (_duration(self.retreat) - ms) / 480))
        elif self.phase == "black":
            gain = max(0, 1 - ms / 250)
        self.audio.tick(ms, self.phase, gain)
        if self.phase == "fade" and ms >= FADE_MS:
            self._cut("pc")
        elif self.phase == "pc" and ms >= self.wide_ms:
            self._after_wide_shot()
        elif self.phase == "inserting":
            if ms >= INSERT_START and not self.sliding:
                self.audio.play("insert")
                self.sliding = True
            if ms >= INSERT_START + LOCK_MS:
                self.day.floppy_inserted = True
            if ms >= INSERT_MS:
                self.wide_ms = AFTER_INSERT_MS
                self._cut("pc")
        elif self.phase == "approach" and ms >= _duration(APPROACH):
            self._cut("wake")
            self.audio.play("switch", .32)
            self.audio.play("wake")
        elif self.phase == "wake" and ms >= WAKE_MS:
            self._cut("ready")
        elif self.phase == "access":
            self._access()
        elif self.phase == "black" and ms >= 250:
            self._cut("done")
            return (
                "continue_game"
                if self.day is None
                else "load_complete:" + self.slots[self.selected].name
            )
        elif self.phase == "off" and ms >= _duration(self.retreat):
            self._cut("done")
            return self.cancel_action
        return None

    def _leave(self):
        if self.confirming:
            self.confirming = False
            self.answer = 1
            self.pressed = None
        else:
            self.afterglow = self._brightness()
            if self.phase in ("ready", "wake"):
                self.audio.play("switch")
            # Dismissing mid-move never cuts forward to the monitor.
            current = self._frame().removesuffix("_fd")
            start = {"crt": 0, "crt_off": 0, "approach4": 1, "approach2": 2, "pc": 3}[current]
            self.retreat = RETREAT[start:]
            self._cut("off")

    def _input(self, key, point):
        if key == pg.K_ESCAPE or (
            point and self.phase == "ready" and (POWER.collidepoint(point) or CLOSE.collidepoint(point))
        ):
            self._leave()
            return
        if self.phase != "ready":
            if not point and key not in ADVANCE:
                return
            if self.phase == "pc":
                self._after_wide_shot()
            elif self.phase == "intro":
                if self.intro.is_displaying():
                    self.intro.skip_text()
                else:
                    self.intro = None
                    self._cut("disk")
            elif self.phase == "disk":
                self.sliding = False
                self._cut("inserting")
            elif self.phase in ("approach", "wake"):
                self._cut("ready")
            return

        if self.confirming:
            if key in (pg.K_LEFT, pg.K_RIGHT, pg.K_UP, pg.K_DOWN, pg.K_TAB):
                self.answer = 1 - self.answer
            else:
                choice = (
                    self.answer
                    if key in ADVANCE
                    else next(
                        (i for i, r in enumerate(ANSWER) if point and r.collidepoint(point)), None
                    )
                )
                if choice == 0:
                    self._start_access()
                elif choice == 1:
                    self._leave()
            return
        if point and CANCEL.collidepoint(point):
            self._leave()
        elif key in ENTER_KEYS or (point and EXECUTE.collidepoint(point)):
            self._execute()
        elif key in (pg.K_UP, pg.K_DOWN):
            step = 1 if key == pg.K_DOWN else -1
            for n in range(1, self.SLOT_COUNT + 1):
                i = (self.selected + n * step) % self.SLOT_COUNT
                if self.enabled(i):
                    self.selected, self.last_click, self.message = i, None, ""
                    break
        elif point:
            now = pg.time.get_ticks()
            previous, self.last_click = self.last_click, None
            for i, r in enumerate(ROWS):
                if self.enabled(i) and r.collidepoint(point):
                    self.selected, self.message = i, ""
                    if previous and previous[0] == i and now - previous[1] <= 420:
                        self._execute()
                    else:
                        self.last_click = (i, now)
                    break

    def handle_events(self, events=None):
        events = pg.event.get() if events is None else events
        if any(e.type == pg.QUIT for e in events):
            return "quit"
        before = self.phase
        result = self._tick()
        if before != self.phase or self.phase in LOCKED:
            return result
        for e in events:
            if e.type in (pg.WINDOWFOCUSLOST, pg.WINDOWLEAVE):
                self.mouse_down = self.pressed = self.last_click = None
            elif e.type == pg.KEYDOWN and not getattr(e, "repeat", False):
                self.mouse_down = self.pressed = None
                self.audio.play("key", 0.36)
                self._input(e.key, None)
            elif e.type in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP) and e.button == 1:
                point = self.canvas.point(e.pos)
                if self.phase == "ready":
                    point = desktop_point(point)
                    buttons = (
                        (*ANSWER, POWER, CLOSE)
                        if self.confirming
                        else (EXECUTE, CANCEL, POWER, CLOSE, *ROWS)
                    )
                elif self.phase == "disk":
                    buttons = (DISK,) if _on_disk(point) else ()
                else:
                    buttons = (self.canvas.surface.get_rect(),)
                hit = next((r for r in buttons if r.collidepoint(point)), None)
                if e.type == pg.MOUSEBUTTONDOWN:
                    self.audio.play("mouse", 0.42, 0.27)
                    self.mouse_down = hit
                    self.pressed = hit if hit in (*ANSWER, EXECUTE, CANCEL) else None
                    continue
                down, self.mouse_down, self.pressed = self.mouse_down, None, None
                if down is not None and down == hit:
                    self._input(None, point)
            else:
                continue
            # Never deliver the rest of an advance gesture to the next cut.
            return None
        return None

    def update(self):
        pass

    def pointer(self, pos):
        if self.phase in LOCKED:
            return False
        if self.phase == "ready" and GLASS.collidepoint(desktop_point(pos)):
            return arrow()
        return None

    def _frame(self):
        ms = self.elapsed
        if self.phase == "inserting":
            if ms < 240:
                return "pc_fd"
            travel = ms - INSERT_START
            if travel < 180:
                return "insert1"
            if travel < 340:
                return "insert2"
            return "insert3" if travel < LOCK_MS else "drive"
        if self.phase == "approach":
            return _shot(APPROACH, ms)
        if self.phase == "access":
            return "access" if ms < MOTOR_MS or self.outcome is None else "drive_lit"
        if self.phase == "off":
            name = _shot(self.retreat, ms)
        elif self.phase in ("pc", "intro", "disk"):
            name = "pc"
        else:
            return "crt"
        return name + ("_fd" if self.first else "")

    def _brightness(self):
        if self.phase == "ready":
            return 255
        if self.phase == "wake":
            return (0, 12, 49, 121, 196, 238, 255)[min(6, self.elapsed // 100)]
        if self.phase == "off":
            return self.afterglow * (225, 112, 43, 12, 0)[min(4, self.elapsed // 55)] // 255
        return 0

    def _show_tube(self, frame):
        frame.blit(photo("crt_off"), (0, 0))
        level = self._brightness()
        if not level:
            return
        clock = self.clock_text if self.day is not None else datetime.now().strftime("%H:%M")
        key = (self.selected, self.confirming, self.answer, self.pressed, self.message, clock)
        if self.display_key != key:
            raster = self.ui.draw(self, clock)
            self.display = tube(photo("crt_off"), photo("crt")).expose(raster)
            self.display_key = key
        self.display.set_alpha(level)
        frame.blit(self.display, (0, 0))

    def render(self):
        frame = self.canvas.surface
        if self.phase in ("done", "black"):
            frame.fill("black")
        elif self.phase == "fade":
            frame.fill("black")
            self.previous.set_alpha(max(0, 255 - self.elapsed * 255 // FADE_MS))
            frame.blit(self.previous, (0, 0))
        else:
            shot = self._frame()
            if shot in ("crt", "crt_off"):
                self._show_tube(frame)
            else:
                frame.blit(photo(shot), (0, 0))
            if self.phase == "intro":
                self.intro.update()
                self.intro.render()
            elif self.phase == "disk":
                self.canvas.centered("フロッピーをクリックして挿入してください。", 64, size=18)
            elif self.phase == "off" and self.previous is not None:
                remaining = _duration(self.retreat) - self.elapsed
                if remaining < 260:
                    self.previous.set_alpha(min(255, 255 - remaining * 255 // 260))
                    frame.blit(self.previous, (0, 0))
        self.canvas.present()


class LoadScreen(SaveSlotScreen):
    def __init__(self, screen, save_manager=None, *, access_error=None, load_callback=None):
        super().__init__(
            screen,
            mode="load",
            save_manager=save_manager,
            access_error=access_error,
            load_callback=load_callback,
        )


class SaveScreen(SaveSlotScreen):
    def __init__(self, screen, save_manager=None, **kwargs):
        super().__init__(screen, mode="save", save_manager=save_manager, **kwargs)
