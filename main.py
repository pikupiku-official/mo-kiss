"""

このファイルは起動、依存関係の配線、メインループだけを担当します。
画面ライフサイクル、ゲーム進行、OPTION、ウィンドウ処理は専用クラスへ委譲します。
"""

from contextlib import contextmanager
import warnings
import os
from pathlib import Path
# 全ての警告を抑制してパフォーマンス向上
warnings.filterwarnings("ignore")
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
os.environ['SDL_IME_SHOW_UI'] = '1'
if __name__ == "__main__":
    os.environ["SDL_WINDOWS_DPI_AWARENESS"] = "permonitorv2"
    os.environ["SDL_WINDOWS_DPI_SCALING"] = "0"

import sys
sys.path.append(os.path.dirname(__file__))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pygame

from core.path_utils import TITLE_IMAGE_PATH, get_current_state_dir, get_project_root
from core.ui.startup_splash import StartupSplash


def _open_startup_splash():
    return StartupSplash(Path(get_project_root()) / TITLE_IMAGE_PATH)


if __name__ == "__main__":
    try:
        _entry_splash = _open_startup_splash()
    except (pygame.error, OSError) as exc:
        print(f"起動スプラッシュを表示できません: {exc}", file=sys.stderr)
        pygame.quit()
        sys.exit(1)

from core.config import *
from menu.main_menu import MainMenu
from menu.load_screen import LoadScreen, SaveSlotScreen
from dialogue.dialogue_subsystem import DialogueSubsystem
from dialogue.event_datetime import EventDateTime
from core.ui.title_subsystem import TitleSubsystem
from core.ui.day_schedule import DayScheduleScreen
from core.ui.classic import CLASSIC_SIZE
from core.flow.day_flow import DayFlow, DaySchedule
from core.flow.event_progress import EventProgress
from core.flow.game_flow import (
    GameFlowController,
    StartDialogue,
)
from core.flow.session_flow import SessionFlow
from core.ui.option_subsystem import OptionSubsystem
from core.services.save_manager import get_save_manager
from core.services.settings_manager import get_settings_manager
from core.ui.loading_screen import (
    event_loading_label, loading_progress, report_loading_progress, resume_loading_label, silent_loading,
)
from core.flow.scene_manager import SceneManager
from core.runtime.window_controller import WindowController
from core.runtime.window_frame import GameWindowFrame
from core.runtime.game_loop import GameLoop


class _LoadingClosed(Exception):
    """The user closed the window during a cancellable scene load."""


class GameApplication:
    def __init__(self, *, day_schedule=None, startup_splash=None):
        """ゲームアプリケーションの初期化"""
        self.scene_manager = SceneManager(initial_mode="menu")
        self.screen = None  # 仮想画面
        self.window_surface = None  # 実ウィンドウ
        self.virtual_screen = None  # 仮想画面（1440x1080）
        self.clock = None
        self.running = True
        self.window_controller = None
        self._startup_splash = startup_splash
        self._startup_cancelled = False

        # 各モードのインスタンス
        self.main_menu = None
        self.load_screen = None
        self.option_subsystem = None
        self.slot_screen = None
        self._option_snapshot = None
        self._paused_hud = None

        self.event_progress = EventProgress()
        if day_schedule is None:
            events_dir = Path(get_project_root()) / "events"
            day_schedule = DaySchedule.load(events_dir / "day_schedule.json", events_dir)
        self.day_flow = DayFlow(day_schedule, self.event_progress)
        self.game_flow = GameFlowController(self)
        self.session_flow = self._create_session_flow()

        # 現在実行中のイベント情報を保持
        self.current_event_id = None

        print("🎮 ビジュアルノベルゲーム起動中...")

    @property
    def current_mode(self):
        return self.scene_manager.current_mode

    @current_mode.setter
    def current_mode(self, mode_name):
        if not hasattr(self, "scene_manager"):
            self.scene_manager = SceneManager(initial_mode=mode_name)
        else:
            self.scene_manager.current_mode = mode_name

    @property
    def current_subsystem(self):
        return self.scene_manager.current_subsystem

    @current_subsystem.setter
    def current_subsystem(self, subsystem):
        if not hasattr(self, "scene_manager"):
            self.scene_manager = SceneManager()
        self.scene_manager.current_subsystem = subsystem

    @property
    def current_overlay(self):
        """Compatibility view of the frontend owned by OptionSubsystem."""
        option_subsystem = getattr(self, "option_subsystem", None)
        return option_subsystem.overlay if option_subsystem else None

    @current_overlay.setter
    def current_overlay(self, overlay):
        if overlay is None:
            self.option_subsystem = None
        else:
            self.option_subsystem = OptionSubsystem(
                getattr(self, "screen", None),
                overlay,
            )

    def _get_game_flow(self):
        flow = getattr(self, "game_flow", None)
        if flow is None:
            flow = GameFlowController(self)
            self.game_flow = flow
        return flow

    def _create_session_flow(self):
        return SessionFlow(
            self,
            save_manager_getter=lambda: get_save_manager(),
            dialogue_factory=self._create_dialogue,
            dialogue_type=DialogueSubsystem,
        )

    def _preload_fixed_event(self, event_file):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from dialogue.character_images import prepare_character_images

        dialogue = DialogueSubsystem(
            self.screen, self.virtual_screen, event_file,
            story_flags_path=os.path.join(get_current_state_dir(), "story_flags.json"),
            defer_assets=True,
        )
        state = dialogue.game_state
        # Only the unpublished scene's image cache runs off the UI thread.
        percent = 10

        def record_progress(value):
            nonlocal percent
            percent = value

        cancelled = Event()
        with ThreadPoolExecutor(max_workers=1) as worker:
            job = worker.submit(prepare_character_images, state, cancelled=cancelled, progress=record_progress)
            try:
                while not job.done():
                    yield event_file, percent
                job.result()
            finally:
                cancelled.set()
        report_loading_progress(95)
        state["se_manager"].prepare_effects(state["ir_data"]["steps"])
        return dialogue

    def _create_dialogue(self, event_file):
        day_flow = getattr(self, "day_flow", None)
        if day_flow is None or day_flow.state is None:
            return DialogueSubsystem(self.screen, self.virtual_screen, event_file)
        dialogue = DialogueSubsystem(
            self.screen, self.virtual_screen, event_file,
            story_flags_path=os.path.join(get_current_state_dir(), "story_flags.json"),
        )
        return self._configure_dialogue(dialogue)

    def _configure_dialogue(self, dialogue):
        day_flow = self.day_flow
        day = day_flow.state.date
        clock = day_flow.schedule.clock_text(day_flow.state.current_event_id)
        renderer = dialogue.game_state["text_renderer"]
        renderer.set_event_datetime(EventDateTime(day.year, day.month, day.day, clock))
        if getattr(renderer, "win95", None):
            remaining = (day_flow.state.queue or ())[day_flow.state.position + 1:]
            renderer.win95.hud.next_clock = next(
                (t for event in remaining if (t := day_flow.schedule.clock_text(event))), ""
            )
        return dialogue

    def _get_session_flow(self):
        flow = getattr(self, "session_flow", None)
        if flow is None:
            flow = self._create_session_flow()
            self.session_flow = flow
        return flow

    def _service_loading_window(self, *, cancellable=True):
        controller = self.window_controller
        events = controller.gather_normalized_events(loading=True)
        self.window_surface = controller.window_surface
        # A caption action may have posted QUIT while draining this batch.
        if any(event.type == pygame.QUIT for event in events) or pygame.event.get(pygame.QUIT):
            self.running = False
            if cancellable:
                raise _LoadingClosed()

    def _gather_normalized_events(self):
        """WindowControllerへの互換委譲（派生アプリが拡張している）。"""
        if getattr(self, "window_controller", None) is None:
            self.window_controller = WindowController(
                self.window_surface,
                self.virtual_screen,
                pixel_size=CLASSIC_SIZE,
            )
        events = self.window_controller.gather_normalized_events()
        self.window_surface = self.window_controller.window_surface
        return events

    def _queue_events_for_dialogue(self, events):
        for event in events:
            try:
                pygame.event.post(event)
            except Exception:
                pass

    def _present_virtual_screen(self):
        """WindowControllerへの互換委譲。"""
        if getattr(self, "window_controller", None) is None:
            self.window_controller = WindowController(
                self.window_surface,
                self.virtual_screen,
                pixel_size=CLASSIC_SIZE,
            )
        slots = self.slot_screen or (self.current_subsystem if self.current_mode == "load" else None)
        self.window_controller.scene_pointer = slots.pointer if slots else None
        advance_blocked = getattr(self.current_subsystem, "advance_blocked", None)
        self.window_controller.set_pointer_blocked(
            advance_blocked is not None
            and not self.option_subsystem
            and not self.slot_screen
            and advance_blocked()
        )
        # Keep the latest scene until the next render, including window
        # invalidations that present the same frame a second time.
        portrait = getattr(self.current_subsystem, "portrait_frame", None)
        if portrait and not self.slot_screen and not self.option_subsystem:
            presented = self.window_controller.present_virtual_screen(portrait)
        else:
            presented = self.window_controller.present_virtual_screen()
        self.window_surface = self.window_controller.window_surface
        return self.window_controller.update_rect if presented and self.window_controller.update_rect else presented

    def initialize(self):
        """アプリケーションの初期化"""
        try:
            pygame.init()
            pygame.mixer.init()

            pixel_size = CLASSIC_SIZE
            settings = get_settings_manager()
            self.virtual_screen = pygame.Surface((VIRTUAL_WIDTH, VIRTUAL_HEIGHT))
            self.screen = self.virtual_screen
            self.clock = pygame.time.Clock()

            splash = self._startup_splash
            if splash is None:
                self._open_game_window(pixel_size, settings.get("fullscreen"))
            elif not splash.progress("画像を読み込み中・・・"):
                self._startup_cancelled = True
                return False

            self.main_menu = self._create_main_menu()
            self.current_subsystem = TitleSubsystem(self.screen)
            if splash is not None:
                if not splash.wait_for_click():
                    self._startup_cancelled = True
                    return False
                self._open_game_window(pixel_size, settings.get("fullscreen"))
                self._startup_splash = None

            self.current_mode = "title"
            self.current_subsystem.on_enter()
            self.current_subsystem.render()
            from core.runtime.window_controller import finish_present
            finish_present(self._present_virtual_screen())
            print("✅ アプリケーション初期化完了")
            return True
            
        except Exception as e:
            print(f"❌ アプリケーション初期化エラー: {e}")
            return False

    def _open_game_window(self, pixel_size, fullscreen):
        if pixel_size is None:
            self.window_surface = init_game()
        elif pygame.display.get_driver() == "windows":
            self.window_surface = init_game(
                GameWindowFrame.outer_size(pixel_size), "モーキス",
                window_flags=pygame.NOFRAME,
            )
        else:
            self.window_surface = init_game(pixel_size, "モーキス", window_flags=0)
        if self._startup_splash is not None:
            self._startup_splash.center_window()
        self.window_controller = WindowController(self.window_surface, self.virtual_screen, pixel_size=pixel_size)
        self._set_fullscreen(fullscreen)

    def show_option(self):
        """OPTIONモーダルSubsystemを表示（BGM継続）。"""
        if self.option_subsystem is None:
            game_state = getattr(self.current_subsystem, "game_state", None)
            renderer = (game_state or {}).get("text_renderer")
            page = getattr(renderer, "win95", None)
            self._paused_hud = getattr(page, "hud", None)
            if self._paused_hud is not None:
                self._paused_hud.pause()
            skin_samples = []
            if game_state is not None:
                game_state["hide_advance_indicator"] = True
                game_state["_pause_skin_samples"] = skin_samples
            try:
                if self.current_subsystem:
                    self.current_subsystem.render()
                self._option_snapshot = self.screen.copy()
            finally:
                if game_state is not None:
                    game_state.pop("hide_advance_indicator", None)
                    game_state.pop("_pause_skin_samples", None)
            disabled_actions = []
            if not self._can_manage_slots():
                disabled_actions.extend(("save", "load"))
            excerpt = page.visible_excerpt(renderer.displayed_chars) if page and game_state.get("show_text", True) else ""
            portrait = getattr(self.current_subsystem, "portrait_frame", None)
            self.option_subsystem = OptionSubsystem.image_option(
                self.screen, fullscreen_callback=self._set_fullscreen, disabled_actions=disabled_actions,
                snapshot=self._option_snapshot,
                characters=portrait[0].output if portrait else None,
                skin_samples=skin_samples,
                dialogue=game_state if self.current_mode == "dialogue" else None,
                font_sample=excerpt,
                present=self._present_virtual_screen,
                day_state=self.day_flow.state if self._can_manage_slots() else None,
            )
            print("[OPTION] オーバーレイ表示")

    def show_settings(self):
        """メインメニューからフェーダー設定を直接表示する。"""
        if self.option_subsystem is None:
            self.option_subsystem = OptionSubsystem.settings(
                self.screen,
                present=self._present_virtual_screen,
                fullscreen_callback=self._set_fullscreen,
            )
            print("[SETTINGS] フェーダー設定表示")

    def _set_fullscreen(self, enabled: bool):
        if self.window_controller is not None:
            self.window_controller.set_fullscreen(enabled)
            self.window_surface = self.window_controller.window_surface

    def hide_option(self):
        """OPTIONオーバーレイを閉じる"""
        if getattr(self, "_paused_hud", None) is not None:
            self._paused_hud.resume()
            self._paused_hud = None
        if self.slot_screen:
            self.slot_screen.cleanup()
        self.option_subsystem = None
        self.slot_screen = None
        self._option_snapshot = None
        print("[OPTION] オーバーレイ非表示")

    def show_slot_screen(self, mode: str):
        """Open the reusable manual-slot selector above OPTION."""
        if not self._can_manage_slots():
            return
        day = self.day_flow.state
        state = getattr(self.current_subsystem, "game_state", None) or {}
        # Only count completed lines. E000 identifies the employer after the mail.
        steps = (state.get("ir_data") or {}).get("steps", ())
        seen = day.date > self.day_flow.schedule.start_date or any(
            "NECの技術者" in (step.get("text") or {}).get("body", "")
            for step in steps[:max(0, state.get("ir_step_index", 0))]
        )
        self.slot_screen = SaveSlotScreen(
            self.screen,
            mode=mode,
            cancel_action="cancel_slot",
            day_state=day,
            clock_text=self.day_flow.schedule.clock_text(day.current_event_id) if day.current_event_id else "",
            read_mail=seen,
            bgm=state.get("bgm_manager"),
            scene_sounds=(
                getattr(state.get("se_manager"), "current_sound", None),
                getattr(state.get("rain_manager"), "sound", None),
            ),
            save_callback=self._save_manual_slot if mode == "save" else None,
            load_callback=self._load_manual_slot if mode == "load" else None,
            access_error=self._get_session_flow().slot_access_error,
        )
        self.slot_screen.on_enter()

    def _can_manage_slots(self):
        return self.day_flow.state is not None and self.current_mode in {"day_schedule", "dialogue"}

    @contextmanager
    def _slot_io(self, *, restoring=False):
        controller = getattr(self, "window_controller", None)
        if controller is None:
            yield
            return
        if restoring:
            # The FDD cut and blackout have finished. Show real asset progress.
            with (
                controller.loading_pointer(),
                loading_progress(
                    resume_loading_label, self.virtual_screen, present=self._present_virtual_screen,
                    service_window=self._service_loading_window,
                ),
            ):
                yield
            return

        # Keep the drive visible until the atomic slot transaction finishes.
        def service():
            self._service_loading_window(cancellable=False)

        with silent_loading(service):
            yield
            service()

    def _save_manual_slot(self, slot_name: str) -> bool:
        with self._slot_io():
            return self._get_session_flow().save_manual_slot(
                slot_name, thumbnail_surface=self._option_snapshot,
            )

    def _load_manual_slot(self, slot_name: str) -> bool:
        with self._slot_io():
            loaded = self._get_session_flow().load_manual_slot(slot_name)
        return loaded and self.running

    def _handle_slot_result(self, result: str):
        if result == "cancel_slot":
            self.slot_screen.cleanup()
            self.slot_screen = None
        elif result == "quit":
            self.running = False
        elif result.startswith("load_complete:"):
            self.hide_option()
            self._get_game_flow().resume_loaded_game()

    def _handle_overlay_result(self, result: str):
        """Compatibility delegate for modal actions."""
        self._get_game_flow().handle_option_action(result)

    def _resume_loaded_game(self):
        """Compatibility delegate to GameFlowController."""
        self._get_game_flow().resume_loaded_game()

    def _poll_option_shortcut(self, events) -> bool:
        if self.current_mode == "load":
            return False
        if self.option_subsystem is not None:
            return self.option_subsystem.poll_option_shortcut(events)
        keys = (pygame.K_F6, pygame.K_ESCAPE) if self.current_mode == "title" else (pygame.K_F6,)
        subsystem = self.current_subsystem
        fields = getattr(subsystem, "text_inputs", {}).values()
        if any(field.is_composing for field in fields):
            return False
        if any(event.type == pygame.KEYDOWN and event.key in keys and not getattr(event, "repeat", False)
               for event in events):
            self.show_option()
            return True
        return False

    def switch_to(self, subsystem, mode_name: str):
        """Compatibility delegate to the scene lifecycle manager."""
        self.scene_manager.switch_to(subsystem, mode_name)

    def _handle_transition(self, result: str):
        """Normalize legacy results and delegate routing to GameFlowController."""
        self._get_game_flow().handle(result)

    def switch_to_menu(self):
        """メインメニューモードに切り替え"""
        self.day_flow.state = None
        self.current_event_id = None
        if not self.main_menu:
            self.main_menu = self._create_main_menu()
        self.switch_to(self.main_menu, "menu")

    def _create_main_menu(self):
        return MainMenu(
            self.screen, text_input_rect_transform=virtual_to_window_rect,
        )

    def switch_to_day_schedule(self, selection=None):
        day_flow = self.day_flow
        state = day_flow.state
        options, has_required = day_flow.choices(state)
        self.current_event_id = None
        fixed = day_flow.schedule.fixed_days.get(state.date)
        self.switch_to(DayScheduleScreen(
            self.screen, state.date, options, has_required,
            fixed=fixed is not None, selection=selection,
            preload=self._preload_fixed_event(f"events/{fixed[0]}.ks") if fixed else None,
            first_day=state.date == day_flow.schedule.start_date,
        ), "day_schedule")

    def switch_to_load(self):
        """どの呼び出し元からも利用できるロード専用画面へ切り替える。"""
        if not self.load_screen:
            self.load_screen = LoadScreen(
                self.screen, access_error=self._get_session_flow().slot_access_error,
                load_callback=self._load_manual_slot,
            )
        self.switch_to(self.load_screen, "load")

    def resume_loaded_state(self):
        """Compatibility delegate for restoring a loaded semantic snapshot."""
        try:
            with self._slot_io(restoring=True):
                self._get_session_flow().resume_loaded_state()
        except _LoadingClosed:
            return
    
    def start_dialogue(self, request: StartDialogue):
        """Load the next script in the confirmed order."""
        event_file = request.event_file
        print(f'💬 会話モードに切り替え: {event_file}')
        if event_file:
            self.current_event_id = os.path.splitext(os.path.basename(event_file))[0]

        try:
            scene = self.current_subsystem
            pending = (isinstance(scene, DayScheduleScreen) and scene.preload is not None
                       and scene.preload_file == event_file)
            if pending:
                scene.update()  # Catch completion during the final fade frame.
                pending = scene.preload is not None
            prepared = scene.prepared if isinstance(scene, DayScheduleScreen) else None
            if prepared is not None and prepared.event_file == event_file:
                dialogue = self._configure_dialogue(prepared)
            elif request.display_loading:
                with (
                    self.window_controller.loading_pointer(),
                    loading_progress(
                        event_loading_label, self.virtual_screen, present=self._present_virtual_screen,
                        service_window=self._service_loading_window,
                        initial_percent=scene.preload_percent if pending else 0,
                    ) as progress,
                ):
                    if pending:
                        while scene.preload is not None:
                            progress.update(scene.preload_percent)
                            pygame.time.wait(12)
                            scene.update()
                    if pending and scene.prepared is not None:
                        dialogue = self._configure_dialogue(scene.prepared)
                    else:
                        dialogue = self._create_dialogue(event_file)
            else:
                dialogue = self._create_dialogue(event_file)
            self.switch_to(dialogue, 'dialogue')
        except _LoadingClosed:
            return
        except Exception as e:
            print(f'❌ 会話モード初期化エラー: {e}')
            self.switch_to_menu()

    def switch_to_dialogue(
        self,
        event_file=None,
        display_loading=True,
    ):
        """Start a dialogue with optional loading feedback."""
        self.start_dialogue(
            StartDialogue(
                event_file=event_file,
                display_loading=display_loading,
            )
        )

    def run(self):
        """初期化と終了処理の間のフレーム制御をGameLoopへ委譲する。"""
        if not self.initialize():
            pygame.quit()
            return self._startup_cancelled

        print('🎯 メインゲームループ開始（タイトル → メインメニュー → ゲーム）')
        finished = GameLoop(self, dialogue_type=DialogueSubsystem).run()
        if self.slot_screen:
            self.slot_screen.cleanup()
        if self.current_mode == "load":
            self.current_subsystem.cleanup()
        if isinstance(self.current_subsystem, DayScheduleScreen):
            self.current_subsystem.cleanup()
        if finished:
            self.cleanup()
        else:
            pygame.quit()
        return finished

    def cleanup(self):
        """終了処理"""
        print("🔄 アプリケーション終了処理中...")
        
        # ゲーム状態を初期化（セーブシステム用）
        save_manager = get_save_manager()
        if save_manager.reset_current_state():
            print("🎮 ゲーム状態を初期化しました")
        
        pygame.quit()
        print("✅ アプリケーション終了")

def main(splash=None):
    """メイン関数"""
    project_root = Path(get_project_root())
    events_dir = project_root / "events"
    try:
        if splash is None:
            splash = _open_startup_splash()
        if not splash.progress("設定を読み込み中・・・"):
            pygame.quit()
            return 0
        get_settings_manager()
        if not splash.progress("シナリオを読み込み中・・・"):
            pygame.quit()
            return 0
        schedule = DaySchedule.load(events_dir / "day_schedule.json", events_dir)
    except (pygame.error, OSError, TypeError, KeyError, ValueError) as exc:
        print(f"ゲームを起動できません: {exc}", file=sys.stderr)
        pygame.quit()
        return 1
    app = GameApplication(day_schedule=schedule, startup_splash=splash)
    success = app.run()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main(_entry_splash))
