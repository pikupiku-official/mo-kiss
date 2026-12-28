"""
option_overlay.py - OPTION visual frontends

描画、画像アニメーション、ヒット領域など表示状態だけを提供する。
実行時の入力判断とモーダル状態は OptionSubsystem が管理する。
handle_events() は既存呼び出しとの互換用として残している。

parent_mode によってセーブ/ロードボタンの有効/無効を切り替える:
    "day_schedule" / "dialogue" → save_enabled = True
    "menu" / "title" → save_enabled = False  (設計書準拠)

戻り値:
    "resume"      → オーバーレイを閉じてゲームに戻る
    "go_to_menu"  → メインメニューへ
    "quit"        → ゲーム終了

"""

import os

import pygame
from core.path_utils import get_project_root
from core.services.settings_manager import get_settings_manager


_SAVE_MODES = {"day_schedule", "dialogue"}
_OPTION_OPEN_FRAME_DURATION_MS = 150
_OPTION_CLOSE_FRAME_DURATION_MS = 50
_OPTION_HIDDEN_PIXELS = (400, 200, 0)
_OPTION_MOVE_FRAME_DURATION_MS = 50
_OPTION_MOVE_Y_OFFSETS = (30, 0)
_OPTION_MIN_NUMBER = 1
_OPTION_MAX_NUMBER = 6
_OPTION_ACTIONS = {
    2: "go_to_menu",
    3: "save",
    4: "load",
    6: "settings",
}

# Durations in playback order. Accelerate through the middle photograph.
_SETTINGS_OPEN_MS = (160, 100, 60, 120, 160)
_SETTINGS_CLOSE_MS = (140, 100, 60, 180, 480)
_MIXER_INTRO = (
    "父さんがアメリカに転勤する時に置いてった、\n"
    "ＢＯＳＳの８チャンネルミキサー、ＢＸ－８００。",
    "『使い倒しなさい』って言ってたのは、\n"
    "確かパソコンの方だったよな・・・。",
    "ま、つまみの位置、覚えとけばいいか。",
)
_MIXER_RETURN = "設定するか・・・"
_SETTINGS_SOURCE_SIZE = (640, 480)
_FONT_LABELS = {"Ayu": "ゴシック", "Kappa": "明朝風"}
# The five rails spread slightly toward the viewer in each photograph.
# Store leftmost and rightmost cap centers at both ends of travel.
_SETTINGS_SHOTS = (
    ((113, 293, 347), (109, 292, 402), 0.47, (54, 352)),
    ((114, 329, 328), (111, 329, 393), 0.56, (41, 338)),
    ((123, 376, 302), (120, 377, 378), 0.66, (33, 319)),
    ((153, 462, 265), (149, 464, 357), 0.81, (35, 292)),
    ((201, 589, 212), (199, 594, 326), 1, (47, 252)),
)
_SETTINGS_FADER_TOP_Y = _SETTINGS_SHOTS[-1][0][2]
_SETTINGS_FADER_BOTTOM_Y = _SETTINGS_SHOTS[-1][1][2]
_SETTINGS_KEYS = (
    "master_volume",
    "music_volume",
    "se_volume",
    "voice_volume",
    "text_speed",
)


class OptionOverlay:
    """OPTIONポーズオーバーレイ"""

    def __init__(self, screen: pygame.Surface, parent_mode: str = "day_schedule"):
        self.screen = screen
        self.parent_mode = parent_mode
        self.save_enabled = parent_mode in _SAVE_MODES

        # フォント
        self._font = None
        self._init_font()

        # オーバーレイ背景
        self._bg_alpha = 160  # 半透明

    def _init_font(self):
        from core.ui.classic import system_pixel_font
        self._font = system_pixel_font(36)

    # ─── イベント処理 ────────────────────────

    def handle_events(self, events=None) -> str | None:
        if events is None:
            events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return "resume"
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                result = self._handle_click(event.pos)
                if result:
                    return result
        return None

    def _handle_click(self, pos) -> str | None:
        for label, rect, action in self._get_buttons():
            if rect.collidepoint(pos):
                return action
        return None

    def action_at(self, pos) -> str | None:
        """Return the action represented at a point for the modal controller."""
        return self._handle_click(pos)

    # ─── アクション ──────────────────────────

    def resume(self) -> str:
        return "resume"

    def go_to_menu(self) -> str:
        return "go_to_menu"

    # ─── 描画 ────────────────────────────────

    def render_overlay(self):
        """オーバーレイを現在のスクリーン上に描画"""
        cw, ch = self.screen.get_size()
        ox = 0
        oy = 0

        # 半透明背景
        overlay_surf = pygame.Surface((cw, ch), pygame.SRCALPHA)
        overlay_surf.fill((0, 0, 0, self._bg_alpha))
        self.screen.blit(overlay_surf, (ox, oy))

        # タイトル
        title_surf = self._font.render("OPTION", True, (255, 255, 255))
        self.screen.blit(title_surf, (ox + cw // 2 - title_surf.get_width() // 2,
                                      oy + int(ch * 0.2)))

        # ボタン描画
        for label, rect, _ in self._get_buttons():
            color = (80, 80, 120)
            pygame.draw.rect(self.screen, color, rect, border_radius=8)
            pygame.draw.rect(self.screen, (180, 180, 220), rect, 2, border_radius=8)
            text = self._font.render(label, True, (240, 240, 240))
            self.screen.blit(text, (rect.centerx - text.get_width() // 2,
                                    rect.centery - text.get_height() // 2))

    def render(self):
        """SubsystemBase 互換エイリアス"""
        self.render_overlay()

    def _get_buttons(self):
        """ボタン定義リスト [(ラベル, Rect, アクション文字列)]"""
        cw, ch = self.screen.get_size()
        ox = 0
        oy = 0

        btn_w, btn_h = int(cw * 0.3), int(ch * 0.07)
        cx = ox + cw // 2 - btn_w // 2
        buttons = []

        y = oy + int(ch * 0.35)
        gap = int(ch * 0.11)

        buttons.append(("ゲームに戻る", pygame.Rect(cx, y, btn_w, btn_h), "resume"))
        y += gap

        if self.save_enabled:
            buttons.append(("セーブ", pygame.Rect(cx, y, btn_w, btn_h), "save"))
            y += gap
            buttons.append(("ロード", pygame.Rect(cx, y, btn_w, btn_h), "load"))
            y += gap

        buttons.append(("メインメニューへ", pygame.Rect(cx, y, btn_w, btn_h), "go_to_menu"))
        y += gap
        buttons.append(("ゲーム終了", pygame.Rect(cx, y, btn_w, btn_h), "quit"))

        return buttons


class SettingsFaderOverlay:
    """Five faders and a latching display switch on a photographed mixer."""

    def __init__(self, screen: pygame.Surface, fullscreen_callback=None, *, day_state=None, font_sample=""):
        self.screen = screen
        self.settings = get_settings_manager()
        self.fullscreen_callback = fullscreen_callback
        from core.ui.pixel_text import PixelText
        self._labels = PixelText()
        sample = font_sample or _MIXER_RETURN
        self._font_samples = {
            "Ayu": self._labels.label(sample, max_width=480),
            "Kappa": PixelText(font_index=1).label(sample, max_width=480),
        }
        self.dragging_fader = None
        self._grab_offset = 0
        self.hovered_action = None
        self.pressed_action = None
        setting_dir = os.path.join(get_project_root(), "images", "UI", "setting")

        def load(name):
            return pygame.image.load(os.path.join(setting_dir, name + ".png"))

        self._frames = [load(f"fader{i}").convert() for i in range(len(_SETTINGS_SHOTS))]
        self._switch = load("switch_on").convert()
        self._knob = load("button").convert_alpha()
        self._shadow = pygame.mask.from_surface(self._knob).to_surface(
            setcolor=(0, 0, 0, 134), unsetcolor=(0, 0, 0, 0))
        self._day_state = day_state
        self._closing_started_at_ms = None
        if day_state is None:
            self._opened_at_ms = pygame.time.get_ticks()
            return

        from dialogue.text_renderer import TextRenderer
        self._intro = TextRenderer(self._frames[0].copy())
        self._intro.enable_win95()
        self._intro.enable_date_display(False)
        self._intro.set_char_delay(self.settings.text_delay_ms())
        self._paragraphs = iter((_MIXER_RETURN,) if day_state.mixer_intro_seen else _MIXER_INTRO)
        self._begin_paragraph(next(self._paragraphs))
        self._opened_at_ms = None

    def _begin_paragraph(self, text):
        self._intro.set_dialogue(text, monologue=True)
        # Start with the first glyph on the transition frame.
        self._intro.last_char_time -= self._intro.char_delay

    @property
    def awaiting_intro(self):
        return self._opened_at_ms is None and not self.is_closing

    def advance_intro(self):
        if not self.awaiting_intro:
            return
        if self._intro.is_displaying():
            self._intro.skip_text()
            return
        paragraph = next(self._paragraphs, None)
        if paragraph is not None:
            self._begin_paragraph(paragraph)
            return
        self._day_state.mixer_intro_seen = True
        # The wide shot has already been held for the player's input.
        self._opened_at_ms = pygame.time.get_ticks() - _SETTINGS_OPEN_MS[0]

    @property
    def is_opening(self):
        if self._opened_at_ms is None:
            return self.awaiting_intro
        return not self.is_closing and (
            pygame.time.get_ticks() - self._opened_at_ms
            < sum(_SETTINGS_OPEN_MS))

    @property
    def is_closing(self):
        return self._closing_started_at_ms is not None

    def start_close(self):
        if self._closing_started_at_ms is None:
            self.end_drag()
            self.pressed_action = None
            now = pygame.time.get_ticks()
            # Reverse from the current shot when dismissed mid-zoom.
            current = self._frame_index(now)
            skipped = len(self._frames) - 1 - current
            self._closing_started_at_ms = now - sum(_SETTINGS_CLOSE_MS[:skipped])

    def is_close_animation_finished(self):
        if self._closing_started_at_ms is None:
            return False
        if self._opened_at_ms is None:
            # Cancelling narration already on the wide shot closes immediately.
            return True
        return (
            pygame.time.get_ticks() - self._closing_started_at_ms
            >= sum(_SETTINGS_CLOSE_MS)
        )

    def begin_drag(self, pos):
        if self.is_opening or self.is_closing:
            return False
        source_x, source_y = self._to_source_pos(pos)
        for index, center_x in enumerate(self._rail_centers(-1, source_y)):
            if abs(source_x - center_x) <= 26 and 178 <= source_y <= 349:
                self.dragging_fader = index
                value = self.settings.get(_SETTINGS_KEYS[index])
                center = _SETTINGS_FADER_BOTTOM_Y - value * (
                    _SETTINGS_FADER_BOTTOM_Y - _SETTINGS_FADER_TOP_Y)
                self._grab_offset = source_y - center
                if abs(self._grab_offset) > 28:
                    self._grab_offset = 0
                    self.drag_to(pos)
                return True
        return False

    def drag_to(self, pos, *, persist=False):
        if self.dragging_fader is None:
            return
        _, source_y = self._to_source_pos(pos)
        value = (
            _SETTINGS_FADER_BOTTOM_Y - source_y + self._grab_offset
        ) / (_SETTINGS_FADER_BOTTOM_Y - _SETTINGS_FADER_TOP_Y)
        value = max(0.0, min(1.0, value))
        key = _SETTINGS_KEYS[self.dragging_fader]
        self.settings.set(key, value, persist=persist)

    def toggle_fullscreen(self):
        enabled = not self.settings.get("fullscreen")
        self.settings.set("fullscreen", enabled)
        if self.fullscreen_callback is not None:
            self.fullscreen_callback(enabled)

    def end_drag(self):
        if self.dragging_fader is None:
            return
        key = _SETTINGS_KEYS[self.dragging_fader]
        self.dragging_fader = None
        self.settings.set(key, self.settings.get(key), persist=True)

    def action_at(self, pos):
        if self.is_opening or self.is_closing:
            return None
        source_pos = self._to_source_pos(pos)
        for action, rect in self._choice_rects():
            if rect.collidepoint(source_pos):
                return action
        return None

    def update_hover(self, pos):
        self.hovered_action = self.action_at(pos)

    def reset_to_defaults(self):
        was_fullscreen = self.settings.get("fullscreen")
        self.settings.reset()
        if was_fullscreen and self.fullscreen_callback is not None:
            self.fullscreen_callback(False)

    def render_overlay(self):
        from core.ui.classic import ClassicCanvas
        shot = self._frame_index(pygame.time.get_ticks())
        frame = self._frames[shot].copy()
        self._render_controls(frame, shot)
        if self._opened_at_ms is None:
            self._intro.screen = frame
            self._intro.update()
            self._intro.render()
        self.screen.blit(ClassicCanvas.scale_for_stage(frame, self.screen.get_size()), (0, 0))

    def _frame_index(self, now):
        last = len(self._frames) - 1
        if self.awaiting_intro:
            return 0
        closing = self.is_closing
        elapsed = now - (self._closing_started_at_ms if closing else self._opened_at_ms)
        durations = _SETTINGS_CLOSE_MS if closing else _SETTINGS_OPEN_MS
        for index, duration in enumerate(durations):
            if elapsed < duration:
                return last - index if closing else index
            elapsed -= duration
        return 0 if closing else last

    @staticmethod
    def _rail_centers(shot, y):
        top, bottom, _, _ = _SETTINGS_SHOTS[shot]
        t = max(0, min(1, (y - top[2]) / (bottom[2] - top[2])))
        left = top[0] + (bottom[0] - top[0]) * t
        right = top[1] + (bottom[1] - top[1]) * t
        return tuple(round(left + (right - left) * i / 4) for i in range(5))

    def _render_controls(self, frame, shot):
        from core.config import CHOICE_HIGHLIGHT_COLOR
        top, bottom, scale, switch = _SETTINGS_SHOTS[shot]
        if self.settings.get("fullscreen"):
            area = pygame.Rect(0, shot * 84, 64, 84)
            frame.blit(self._switch, (switch[0] - 32, switch[1] - 42), area)

        for i, key in enumerate(_SETTINGS_KEYS):
            y = round(bottom[2] - self.settings.get(key) * (bottom[2] - top[2]))
            x = self._rail_centers(shot, y)[i]
            # The white stripe is the anchor, not the center of the plastic body.
            area = pygame.Rect(i * 64, shot * 72, 64, 72)
            dest = pygame.Rect(0, 0, 64, 72)
            dest.center = x, y
            frame.blit(self._shadow, dest.move(round(4*scale), round(6*scale)), area)
            frame.blit(self._knob, dest, area)

        if shot != len(self._frames) - 1 or self.is_opening or self.is_closing:
            return

        def caption(text, x, y, color=(255, 255, 255), size=16):
            image = self._labels.label(text, size=size, color=color)
            frame.blit(image, image.get_rect(center=(x, y)))

        highlight = CHOICE_HIGHLIGHT_COLOR
        paper = (255, 255, 255)
        names = ("全体音量", "音楽", "効果音", "ボイス", "文字速度", "全画面")
        centers = self._rail_centers(shot, bottom[2])
        for i, (x, key) in enumerate(zip((*centers, switch[0]), (*_SETTINGS_KEYS, "fullscreen"))):
            active = self.dragging_fader == i or (i == 5 and self.hovered_action == "fullscreen")
            caption(names[i], x, 389, highlight if active else paper)
            caption(self._display_value(i, self.settings.get(key)), x, 411,
                    highlight if active else paper, 14)

        selected_font = self.settings.get("dialogue_font")
        if self.hovered_action in _FONT_LABELS and self.dragging_fader is None:
            sample = self._font_samples[self.hovered_action]
            frame.blit(sample, sample.get_rect(center=(387, 163)))

        caption("本文書体", 164, 456)
        for action, rect in self._choice_rects():
            if action == "fullscreen":
                continue
            hover = self.hovered_action == action
            color = highlight if hover else paper
            x, y = rect.center
            if action == self.pressed_action:
                y += 2
            if action in _FONT_LABELS:
                selected = selected_font == action
                caption(("● " if selected else "○ ") + _FONT_LABELS[action], x, y, color)
            else:
                caption("［戻る］" if action == "resume" else "［初期設定に戻す］", x, y, color)

    @staticmethod
    def _display_value(index, value):
        if index <= 3:
            return f"{round(value * 100)}%"
        if index == 4:
            if value < 0.2:
                return "最遅"
            if value < 0.4:
                return "遅い"
            if value < 0.6:
                return "普通"
            if value < 0.8:
                return "速い"
            return "最速"
        return "ON" if value >= 0.5 else "OFF"

    @staticmethod
    def _choice_rects():
        return (
            ("fullscreen", pygame.Rect(18, 215, 56, 74)),
            ("resume", pygame.Rect(15, 439, 90, 33)),
            ("Ayu", pygame.Rect(208, 439, 100, 33)),
            ("Kappa", pygame.Rect(310, 439, 92, 33)),
            ("reset", pygame.Rect(445, 439, 166, 33)),
        )

    def _to_source_pos(self, pos):
        width, height = self.screen.get_size()
        return (
            pos[0] * _SETTINGS_SOURCE_SIZE[0] / width,
            pos[1] * _SETTINGS_SOURCE_SIZE[1] / height,
        )


class OptionImageOverlay:
    """1.png〜6.png を切り替えられる OPTION オーバーレイ。"""

    def __init__(self, screen: pygame.Surface, *, disabled_actions=()):
        self.screen = screen
        self.selected_number = _OPTION_MIN_NUMBER
        # Number 5 is an unused position in the original six-button artwork.
        self.disabled_numbers = {5} | {
            number for number, action in _OPTION_ACTIONS.items() if action in disabled_actions
        }
        self._opened_at_ms = pygame.time.get_ticks()
        self._closing_started_at_ms = None
        self._move_started_at_ms = None
        self._images = self._load_images()
        self._scaled_images = {}

    def _load_images(self) -> dict[int, pygame.Surface]:
        images = {}
        option_dir = os.path.join(get_project_root(), "images", "UI", "option")
        for number in range(_OPTION_MIN_NUMBER, _OPTION_MAX_NUMBER + 1):
            image_path = os.path.join(option_dir, f"{number}.png")
            try:
                images[number] = pygame.image.load(image_path).convert_alpha()
            except Exception:
                images[number] = pygame.Surface((640, 602), pygame.SRCALPHA)
        return images

    def handle_events(self, events=None) -> str | None:
        if events is None:
            events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                return "quit"

        if self.is_move_animating and not self.finish_move_animation_if_elapsed():
            return None

        for event in events:
            if event.type != pygame.KEYDOWN or self._closing_started_at_ms is not None:
                continue
            if event.key == pygame.K_RIGHT:
                self.move_selection(1)
            elif event.key == pygame.K_DOWN:
                self.move_selection(2)
            elif event.key == pygame.K_LEFT:
                self.move_selection(-1)
            elif event.key == pygame.K_UP:
                self.move_selection(-2)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                result = self.activate_selection()
                if result is not None:
                    return result

        if self._closing_started_at_ms is not None and self._is_close_animation_finished():
            return "resume"
        return None

    def _move_selection(self, amount: int):
        option_count = _OPTION_MAX_NUMBER - _OPTION_MIN_NUMBER + 1
        index = (self.selected_number - _OPTION_MIN_NUMBER + amount) % option_count
        while index + _OPTION_MIN_NUMBER in self.disabled_numbers:
            index = (index + (1 if amount > 0 else -1)) % option_count
        self.selected_number = index + _OPTION_MIN_NUMBER

    def move_selection(self, amount: int):
        """Update visual selection state at the modal controller's request."""
        if self.is_move_animating or self.is_closing:
            return False
        self._move_selection(amount)
        self._move_started_at_ms = pygame.time.get_ticks()
        return True

    def activate_selection(self) -> str | None:
        """Return the selected action immediately when no move animation is active."""
        if self.is_move_animating or self.is_closing:
            return None
        if self.selected_number == 1:
            self.start_close()
            return None
        if self.selected_number in self.disabled_numbers:
            return None
        return _OPTION_ACTIONS.get(self.selected_number)

    def finish_move_animation_if_elapsed(self) -> bool:
        if not self.is_move_animating:
            return True
        elapsed_ms = max(
            0,
            pygame.time.get_ticks() - self._move_started_at_ms,
        )
        duration_ms = (
            len(_OPTION_MOVE_Y_OFFSETS) * _OPTION_MOVE_FRAME_DURATION_MS
        )
        if elapsed_ms < duration_ms:
            return False
        self._move_started_at_ms = None
        return True

    @property
    def is_move_animating(self) -> bool:
        return self._move_started_at_ms is not None

    @property
    def is_closing(self) -> bool:
        return self._closing_started_at_ms is not None

    def start_close(self):
        if self._closing_started_at_ms is None:
            self._closing_started_at_ms = pygame.time.get_ticks()

    def render_overlay(self):
        screen_width, screen_height = self.screen.get_size()
        image = self._get_scaled_image(self.selected_number, screen_width)
        hidden_pixels = self._get_hidden_pixels()
        move_offset_y = self._get_move_offset_y()
        self.screen.blit(
            image,
            (
                0,
                screen_height
                - image.get_height()
                + hidden_pixels
                + move_offset_y,
            ),
        )

    def render(self):
        self.render_overlay()

    def _get_scaled_image(self, number: int, screen_width: int) -> pygame.Surface:
        cache_key = (number, screen_width)
        if cache_key not in self._scaled_images:
            image = self._images[number]
            scale = screen_width / image.get_width()
            scaled_height = max(1, round(image.get_height() * scale))
            self._scaled_images[cache_key] = pygame.transform.smoothscale(
                image,
                (screen_width, scaled_height),
            )
        return self._scaled_images[cache_key]

    def _get_move_offset_y(self) -> int:
        if not self.is_move_animating:
            return 0
        elapsed_ms = max(
            0,
            pygame.time.get_ticks() - self._move_started_at_ms,
        )
        frame_index = min(
            elapsed_ms // _OPTION_MOVE_FRAME_DURATION_MS,
            len(_OPTION_MOVE_Y_OFFSETS) - 1,
        )
        return _OPTION_MOVE_Y_OFFSETS[frame_index]

    def _get_hidden_pixels(self) -> int:
        if self._closing_started_at_ms is not None:
            elapsed_ms = max(0, pygame.time.get_ticks() - self._closing_started_at_ms)
            frame_index = min(
                elapsed_ms // _OPTION_CLOSE_FRAME_DURATION_MS,
                len(_OPTION_HIDDEN_PIXELS) - 1,
            )
            return tuple(reversed(_OPTION_HIDDEN_PIXELS))[frame_index]

        elapsed_ms = max(0, pygame.time.get_ticks() - self._opened_at_ms)
        frame_index = min(
            elapsed_ms // _OPTION_OPEN_FRAME_DURATION_MS,
            len(_OPTION_HIDDEN_PIXELS) - 1,
        )
        return _OPTION_HIDDEN_PIXELS[frame_index]

    def _is_close_animation_finished(self) -> bool:
        elapsed_ms = max(0, pygame.time.get_ticks() - self._closing_started_at_ms)
        return elapsed_ms >= len(_OPTION_HIDDEN_PIXELS) * _OPTION_CLOSE_FRAME_DURATION_MS

    def is_close_animation_finished(self) -> bool:
        if self._closing_started_at_ms is None:
            return False
        return self._is_close_animation_finished()
