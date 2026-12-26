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

_SETTINGS_FRAME_DURATION_MS = 120
_SETTINGS_SOURCE_SIZE = (640, 480)
_SETTINGS_FADER_X = (107, 193, 277, 361, 445)
# Projected center of the switch, scale and label baseline for the three shots.
_SETTINGS_SHOTS = ((358, 378, 640/1090, 441, 480),
                   (421, 342, 640/817, 426, 480),
                   (529, 277, 1, 383, 456))
_SETTINGS_FADER_TOP_Y = 230
_SETTINGS_FADER_BOTTOM_Y = 327
_SETTINGS_KNOB_SIZE = (40, 52)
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

    def __init__(self, screen: pygame.Surface, fullscreen_callback=None):
        self.screen = screen
        self.settings = get_settings_manager()
        self.fullscreen_callback = fullscreen_callback
        self._opened_at_ms = pygame.time.get_ticks()
        self._closing_started_at_ms = None
        self.dragging_fader = None
        self.hovered_action = None
        self._frames = self._load_frames()
        self._knob = self._load_knob()
        self._switch = pygame.image.load(os.path.join(
            get_project_root(), "images", "UI", "setting", "switch_on.png"
        )).convert_alpha()
        from core.ui.classic import system_pixel_font
        self._label_font = system_pixel_font(16)
        self._small_font = system_pixel_font(14)
        self._shadow = pygame.mask.from_surface(self._knob).to_surface(
            setcolor=(0, 0, 0, 113), unsetcolor=(0, 0, 0, 0))

    def _load_frames(self):
        setting_dir = os.path.join(get_project_root(), "images", "UI", "setting")
        frames = []
        for index in range(3):
            path = os.path.join(setting_dir, f"fader{index}.png")
            try:
                frames.append(pygame.image.load(path).convert_alpha())
            except Exception:
                fallback = pygame.Surface(_SETTINGS_SOURCE_SIZE)
                fallback.fill((28, 28, 28))
                frames.append(fallback)
        return frames

    def _load_knob(self):
        path = os.path.join(
            get_project_root(), "images", "UI", "setting", "button.png"
        )
        try:
            image = pygame.image.load(path).convert_alpha()
            # Snap subpixel coverage from the Cycles film to a binary cutout.
            alpha = pygame.surfarray.pixels_alpha(image)
            alpha[:] = (alpha >= 128) * 255
            del alpha
        except Exception:
            image = pygame.Surface(_SETTINGS_KNOB_SIZE, pygame.SRCALPHA)
            image.fill((24, 24, 24))
        return image

    @property
    def is_opening(self):
        return (
            self._closing_started_at_ms is None
            and pygame.time.get_ticks() - self._opened_at_ms
            < len(self._frames) * _SETTINGS_FRAME_DURATION_MS
        )

    @property
    def is_closing(self):
        return self._closing_started_at_ms is not None

    def start_close(self):
        if self._closing_started_at_ms is None:
            self.dragging_fader = None
            self._closing_started_at_ms = pygame.time.get_ticks()

    def is_close_animation_finished(self):
        if self._closing_started_at_ms is None:
            return False
        return (
            pygame.time.get_ticks() - self._closing_started_at_ms
            >= len(self._frames) * _SETTINGS_FRAME_DURATION_MS
        )

    def begin_drag(self, pos):
        if self.is_opening or self.is_closing:
            return False
        source_x, source_y = self._to_source_pos(pos)
        for index, center_x in enumerate(_SETTINGS_FADER_X):
            if abs(source_x - center_x) <= 24 and 204 <= source_y <= 352:
                self.dragging_fader = index
                self.drag_to(pos)
                return True
        return False

    def drag_to(self, pos, *, persist=False):
        if self.dragging_fader is None:
            return
        _, source_y = self._to_source_pos(pos)
        value = (
            _SETTINGS_FADER_BOTTOM_Y - source_y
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
        source = self._current_frame()
        frame = source.copy()
        self._render_controls(frame, self._frames.index(source))
        self.screen.blit(ClassicCanvas.scale_for_stage(frame, self.screen.get_size()), (0, 0))

    def _current_frame(self):
        if self._closing_started_at_ms is not None:
            elapsed = pygame.time.get_ticks() - self._closing_started_at_ms
            index = min(elapsed // _SETTINGS_FRAME_DURATION_MS, 2)
            return self._frames[2 - index]
        elapsed = pygame.time.get_ticks() - self._opened_at_ms
        index = min(elapsed // _SETTINGS_FRAME_DURATION_MS, 2)
        return self._frames[index]

    def _render_controls(self, frame, shot):
        switch_x, switch_y, scale, tape_y, bottom = _SETTINGS_SHOTS[shot]
        ink = (34, 23, 16)

        def stamp(image, center):
            if scale != 1:
                image = pygame.transform.scale(image, (round(image.get_width()*scale),
                                                       round(image.get_height()*scale)))
            frame.blit(image, image.get_rect(center=center))

        def project(x, y):
            return round(switch_x + (x-529)*scale), round(switch_y + (y-277)*scale)

        if self.settings.get("fullscreen"):
            stamp(self._switch, project(529, 267))
        names = ("全体音量", "音楽", "効果音", "ボイス", "文字速度", "全画面")
        for index, (x, key) in enumerate(zip((*_SETTINGS_FADER_X, 529), (*_SETTINGS_KEYS, "fullscreen"))):
            value = float(self.settings.get(key))
            stamp(self._label_font.render(names[index], False, ink), (project(x, 277)[0], tape_y))
            color = (255, 213, 99) if self.dragging_fader == index else (157, 255, 207)
            stamp(self._small_font.render(self._display_value(index, value), False, color),
                  project(x, 176))
            if key == "fullscreen":
                continue
            y = round(_SETTINGS_FADER_BOTTOM_Y - value * (
                _SETTINGS_FADER_BOTTOM_Y - _SETTINGS_FADER_TOP_Y
            ))
            stamp(self._shadow, project(x+4, y+5))
            stamp(self._knob, project(x, y+1))

        if shot != 2:
            return
        stamp(self._small_font.render("会話書体", False, ink), (201, bottom))
        for action, rect in self._choice_rects():
            if action == "fullscreen":
                continue
            color = (158, 36, 9) if self.hovered_action == action else ink
            if action in ("Ayu", "Kappa"):
                selected = self.settings.get("dialogue_font") == action
                stamp(self._label_font.render(action, False, color), (rect.centerx, bottom))
                if selected:
                    pygame.draw.ellipse(frame, (166, 41, 16), rect.inflate(-9, -6), 2)
            else:
                label = "ゲームに戻る" if action == "resume" else "工場出荷時の設定に戻す"
                stamp(self._label_font.render(label, False, color), (rect.centerx, bottom))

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
            ("fullscreen", pygame.Rect(499, 229, 60, 94)),
            ("resume", pygame.Rect(16, 439, 134, 33)),
            ("Ayu", pygame.Rect(240, 439, 66, 33)),
            ("Kappa", pygame.Rect(310, 439, 78, 33)),
            ("reset", pygame.Rect(410, 439, 216, 33)),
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
