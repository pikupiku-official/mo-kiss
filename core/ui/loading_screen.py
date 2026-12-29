"""
ローディング画面モジュール
シンプルな「＊＊を読み込み中…」表示機能を提供
"""

import pygame
from contextlib import contextmanager
from contextvars import ContextVar
from core.runtime.game_cursor import FRAME_MS
from core.ui.classic import CLASSIC_SIZE, ClassicCanvas
from core.ui.pixel_text import BODY_SIZE, LINE_HEIGHT, NAME_SIZE, PixelText, measure
from core.ui.loading_tips import next_tip


SEGMENTS = 24


def segments_filled(progress):
    if progress is None:
        return None
    return min(SEGMENTS, max(0, int(progress) * SEGMENTS // 100))


def tip_lines(text):
    """Balance long tips at a Japanese phrase boundary where possible."""
    if measure(text) * NAME_SIZE // BODY_SIZE <= 588:
        return (text,)
    breaks = [i for i in range(1, len(text))
              if text[i - 1] in "、。！？" and
              max(measure(text[:i]), measure(text[i:])) * NAME_SIZE // BODY_SIZE <= 588]
    split = min(breaks or range(1, len(text)),
                key=lambda i: abs(measure(text[:i]) - measure(text[i:])))
    return text[:split], text[split:]


class LoadingScreen:
    """Render into the game canvas. Only the window controller owns the outer frame."""

    def __init__(self, screen, present=None, *, service_window=None):
        self.screen = screen
        self.present = present
        self.service_window = service_window
        self.typeface = PixelText()
        self._last_frame = None
        self._last_present_ms = 0
        self.canvas = pygame.Surface(CLASSIC_SIZE)
        self.tip = None

    def draw(self, message, progress, tip):
        self.canvas.fill("black")

        def center(text, y, size):
            label = self.typeface.label(text, size=size)
            self.canvas.blit(label, label.get_rect(center=(320, y)))

        center(message, 240 - LINE_HEIGHT if progress is not None else 240, BODY_SIZE)
        if progress is not None:
            filled = segments_filled(progress)
            step = BODY_SIZE // 2
            left = 320 - SEGMENTS * step // 2
            pygame.draw.rect(self.canvas, "white", (left - 2, 230, SEGMENTS * step + 4, BODY_SIZE), 1)
            for n in range(filled):
                self.canvas.fill("white", (left + 1 + n * step, 233, step - 2, BODY_SIZE - 6))
        if tip:
            for i, line in enumerate(tip_lines(tip)):
                center(line, 300 + i * LINE_HEIGHT, NAME_SIZE)
        return self.canvas

    def _present(self, *, serviced=False):
        if self.service_window and not serviced:
            self.service_window()
        self.screen.blit(ClassicCanvas.scale_for_stage(self.canvas, self.screen.get_size()), (0, 0))
        self._last_present_ms = pygame.time.get_ticks()
        self._last_mouse = pygame.mouse.get_pos()
        from core.runtime.window_controller import finish_present
        finish_present(self.present() if self.present else True)
        pygame.event.pump()

    def refresh_cursor(self):
        """Keep the software cursor moving even between progress segments."""
        if self.service_window:
            self.service_window()
        else:
            pygame.event.pump()
        if self.present is None or self._last_frame is None:
            return
        elapsed = pygame.time.get_ticks() - self._last_present_ms
        if elapsed >= FRAME_MS or (elapsed >= 16 and (self.service_window or pygame.mouse.get_pos() != self._last_mouse)):
            self._present(serviced=True)

    def show(self, message="読み込み中・・・", progress=None):
        if progress is not None and (progress == 0 or self.tip is None):
            self.tip = next_tip()
        # Progress callbacks arrive for each percent. Redraw only visible changes.
        frame = (message, self.tip, segments_filled(progress))
        if frame == self._last_frame and progress not in (None, 0, 100):
            self.refresh_cursor()
            return
        self._last_frame = frame
        self.draw(message, progress, self.tip if progress is not None else None)
        self._present()

    def hide(self):
        self._last_frame = None
        self.canvas.fill("black")
        self._present()

    def update_message(self, message):
        """メッセージを更新して再描画"""
        self.show(message)

# グローバルインスタンス管理
_loading_screen = None

def get_loading_screen(screen=None):
    """LoadingScreenのグローバルインスタンスを取得"""
    global _loading_screen
    if screen is not None and (_loading_screen is None or _loading_screen.screen is not screen):
        _loading_screen = LoadingScreen(screen)
    elif _loading_screen is not None and screen is not None:
        _loading_screen.screen = screen
    return _loading_screen

def show_loading(message="読み込み中・・・", screen=None, progress=None):
    """簡単にローディング画面を表示する便利関数"""
    loading_screen = get_loading_screen(screen)
    if loading_screen:
        loading_screen.show(message, progress=progress)


def event_loading_label(percent):
    if percent < 10:
        return "シナリオを読み込み中・・・"
    if percent < 95:
        return "画像を読み込み中・・・"
    return "効果音を読み込み中・・・"


def resume_loading_label(percent):
    if percent < 2 or percent >= 95:
        return "ゲームを復元中・・・"
    return event_loading_label(percent)


class _LoadingProgress:
    def __init__(self, screen, message):
        self.screen = screen
        self.message = message
        self.percent = -1

    def update(self, percent):
        percent = max(self.percent, max(0, min(100, int(percent))))
        if percent != self.percent:
            self.percent = percent
            if self.screen is not None:
                label = self.message(percent) if callable(self.message) else self.message
                self.screen.show(label, progress=percent)
        elif isinstance(self.screen, LoadingScreen):
            self.screen.refresh_cursor()


_active_progress = ContextVar("loading_progress", default=None)
_window_service = ContextVar("window_service", default=None)


@contextmanager
def silent_loading(service_window):
    """Keep the window responsive while the current photo or blackout stays up."""
    token = _window_service.set(service_window)
    try:
        yield
    finally:
        _window_service.reset(token)


@contextmanager
def loading_progress(message="読み込み中・・・", screen=None, *, present=None, initial_percent=0,
                     service_window=None):
    """Show measured progress only for the active loading transition."""
    painter = (LoadingScreen(screen, present, service_window=service_window)
               if present is not None else get_loading_screen(screen))
    progress = _LoadingProgress(painter, message)
    token = _active_progress.set(progress)
    try:
        if initial_percent is None:
            painter.show(message)
        else:
            progress.update(initial_percent)
        yield progress
        if initial_percent is None:
            painter.refresh_cursor()
        else:
            progress.update(100)
    finally:
        _active_progress.reset(token)


def refresh_loading_window():
    """Service the active load while waiting for a single asset."""
    service = _window_service.get()
    if service:
        service()
        return True
    progress = _active_progress.get()
    if progress is not None and isinstance(progress.screen, LoadingScreen):
        progress.screen.refresh_cursor()
        return True
    return False


def report_loading_progress(percent):
    """Report completed preparation work; inactive during ordinary playback."""
    if _window_service.get():
        refresh_loading_window()
        return
    progress = _active_progress.get()
    if progress is not None:
        progress.update(percent)

def hide_loading():
    """ローディング画面を非表示にする便利関数"""
    global _loading_screen
    if _loading_screen:
        _loading_screen.hide()
