"""Date card and keyboard/mouse checklist for the start of a story day."""

import pygame

from core.flow.game_flow import BeginDay
from core.runtime.subsystem_base import SubsystemBase
from core.ui.classic import ClassicCanvas, ENTER_KEYS, INK, PAPER, SHADE
from core.ui.date_card import DateCard


class DayScheduleScreen(SubsystemBase):
    LIST = pygame.Rect(84, 148, 472, 204)
    START = pygame.Rect(409, 383, 147, 32)
    ROW_HEIGHT = 25
    PAGE_ROWS = 8

    def __init__(self, screen, game_date, options, has_required, *, fixed=False, selection=None,
                 first_day=True, preload=None):
        super().__init__(screen)
        self.canvas = ClassicCanvas(screen)
        self.date_text = game_date.strftime("%Y/%m/%d")
        self.options = options
        self.has_required = has_required
        self.fixed = fixed
        self.card = DateCard(game_date, first_day) if fixed else None
        self.preload = preload
        self.preload_file = None
        self.preload_percent = 0
        self.prepared = None
        self.checked = {key for key, _ in options}
        self.focus = 0
        self.top = 0
        self.pressed = None
        if selection is not None:
            self.checked = set(selection["checked"])
            self.focus = selection["focus"]
            self._scroll_to(selection["top"])

    def snapshot_selection(self):
        return {
            "checked": [key for key, _ in self.options if key in self.checked],
            "focus": self.focus,
            "top": self.top,
        }

    def handle_events(self, events):
        for event in events:
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return "show_option"
            if self.card:
                continue
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_DOWN):
                    self._move_focus(1 if event.key == pygame.K_DOWN else -1)
                if event.key in ENTER_KEYS and not getattr(event, "repeat", False):
                    result = self._activate(self.focus)
                    if result is not None:
                        return result
            elif event.type == pygame.MOUSEWHEEL:
                self._scroll_to(self.top - event.y * 3)
            elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 1:
                hit = self._target_at(self.canvas.point(event.pos))
                if event.type == pygame.MOUSEBUTTONDOWN:
                    self.pressed = hit
                else:
                    pressed = self.pressed
                    self.pressed = None
                    if hit is not None and hit == pressed:
                        result = self._activate(hit)
                        if result is not None:
                            return result
        if self.card and self.card.tick():
            self.card.stop()
            return BeginDay(())
        return None

    def _move_focus(self, delta):
        self.focus = (self.focus + delta) % (len(self.options) + 1)
        if self.focus < self.top:
            self._scroll_to(self.focus)
        elif self.focus < len(self.options) and self.focus >= self.top + self.PAGE_ROWS:
            self._scroll_to(self.focus - self.PAGE_ROWS + 1)

    def _scroll_to(self, top):
        self.top = max(0, min(top, len(self.options) - self.PAGE_ROWS))

    def _activate(self, target):
        if target == "scroll_up" or target == "scroll_down":
            self._scroll_to(self.top + (1 if target == "scroll_down" else -1))
            return None
        self.focus = target
        if target == len(self.options):
            return BeginDay(tuple(key for key, _ in self.options if key in self.checked))
        key = self.options[target][0]
        self.checked.symmetric_difference_update((key,))
        return None

    def _target_at(self, pos):
        if self.START.collidepoint(pos):
            return len(self.options)
        if not self.LIST.collidepoint(pos):
            return None
        if self._show_scrollbar:
            for action, rect in self._scroll_arrows():
                if rect.collidepoint(pos):
                    return action
        for index, rect in self._visible_rows():
            if rect.collidepoint(pos):
                return index
        return None

    @property
    def _show_scrollbar(self):
        return len(self.options) > self.PAGE_ROWS

    def _visible_rows(self):
        width = self.LIST.width - (22 if self._show_scrollbar else 4)
        for index in range(self.top, min(len(self.options), self.top + self.PAGE_ROWS)):
            yield index, pygame.Rect(
                self.LIST.x + 2, self.LIST.y + 2 + (index - self.top) * self.ROW_HEIGHT,
                width, self.ROW_HEIGHT,
            )

    def _scroll_arrows(self):
        left = self.LIST.right - 20
        return (
            ("scroll_up", pygame.Rect(left, self.LIST.top + 2, 18, 22)),
            ("scroll_down", pygame.Rect(left, self.LIST.bottom - 24, 18, 22)),
        )

    def cleanup(self):
        if self.card:
            self.card.stop()

        if self.preload is not None:
            self.preload.close()
            self.preload = None
        self.prepared = None

    def update(self):
        # Keep Qt and SDL initialization on the main thread. Image workers
        # continue decoding between frames while the date animates.
        if self.preload is None:
            return
        try:
            self.preload_file, self.preload_percent = next(self.preload)
        except StopIteration as done:
            self.prepared = done.value
            self.preload = None
        except Exception as exc:
            print(f"Date preload failed, retrying at scene change: {exc}")
            self.preload = None

    def render(self):
        canvas = self.canvas
        canvas.surface.fill(INK)
        if self.fixed:
            self.card.draw(canvas.surface)
        else:
            self._render_checklist()
        canvas.present()

    def _render_checklist(self):
        canvas = self.canvas
        canvas.text(self.date_text, (84, 80), size=28)
        canvas.text("今日は・・・", (84, 117))
        for index, rect in self._visible_rows():
            key, label = self.options[index]
            box = pygame.Rect(rect.left + 8, rect.centery - 7, 15, 15)
            pygame.draw.rect(canvas.surface, PAPER, box, 1)
            if key in self.checked:
                pygame.draw.lines(canvas.surface, PAPER, False, (
                    (box.x + 3, box.y + 8), (box.x + 6, box.y + 11), (box.x + 11, box.y + 4),
                ), 2)
            canvas.text(label, (box.right + 8, rect.top + 3), max_width=rect.width - 38)
            if self.focus == index:
                canvas.focus(rect.inflate(-6, -4))
        if self._show_scrollbar:
            for action, rect in self._scroll_arrows():
                up = action == "scroll_up"
                enabled = self.top > 0 if up else self.top + self.PAGE_ROWS < len(self.options)
                canvas.text("▴" if up else "▾", rect.center, color=PAPER if enabled else SHADE, center=True)
        if self.has_required:
            canvas.text("何かが起こりそうだ・・・", (84, 361))
        start_index = len(self.options)
        canvas.text("[ 一日を始める ]", self.START.center, center=True)
        if self.focus == start_index:
            canvas.focus(self.START)
