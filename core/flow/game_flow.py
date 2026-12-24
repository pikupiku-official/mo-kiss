"""Typed application flow requests and their central dispatcher."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum



class Scene(str, Enum):
    MENU = "menu"
    LOAD = "load"


@dataclass(frozen=True)
class Navigate:
    scene: Scene


@dataclass(frozen=True)
class StartDialogue:
    event_file: str
    display_loading: bool = True


@dataclass(frozen=True)
class ShowOption:
    pass


@dataclass(frozen=True)
class ShowSettings:
    pass


@dataclass(frozen=True)
class DialogueEnded:
    pass


@dataclass(frozen=True)
class BeginDay:
    checked: tuple[str, ...]


@dataclass(frozen=True)
class ContinueGame:
    pass


@dataclass(frozen=True)
class QuitApplication:
    pass


FlowRequest = (
    Navigate
    | StartDialogue
    | ShowOption
    | ShowSettings
    | DialogueEnded
    | BeginDay
    | ContinueGame
    | QuitApplication
)


def normalize_flow_request(result) -> FlowRequest | None:
    """Convert legacy subsystem strings into typed flow requests."""
    if result is None or isinstance(
        result,
        (
            Navigate,
            StartDialogue,
            ShowOption,
            ShowSettings,
            DialogueEnded,
            BeginDay,
            ContinueGame,
            QuitApplication,
        ),
    ):
        return result

    if not isinstance(result, str):
        raise TypeError(f"Unsupported flow result: {result!r}")

    aliases = {
        "go_to_menu": Navigate(Scene.MENU),
        "back_to_menu": Navigate(Scene.MENU),
        "go_to_main_menu": Navigate(Scene.MENU),
        "go_to_load": Navigate(Scene.LOAD),
        "show_option": ShowOption(),
        "show_settings": ShowSettings(),
        "dialogue_ended": DialogueEnded(),
        "continue_game": ContinueGame(),
        "quit": QuitApplication(),
    }
    if result in aliases:
        return aliases[result]
    if result.startswith("launch_event:"):
        return StartDialogue(result.split(":", 1)[1])
    if result.startswith("start_event:"):
        event_id = result.split(":", 1)[1]
        return StartDialogue(f"events/{event_id}.ks")
    raise ValueError(f"Unknown flow result: {result}")


class GameFlowController:
    """Execute typed flow requests against the application shell."""

    def __init__(self, application):
        self.application = application

    def handle(self, result) -> None:
        if result == "new_game":
            self.application.day_flow.start_game()
            self.application.switch_to_day_schedule()
            return
        request = normalize_flow_request(result)
        if request is None:
            return

        if isinstance(request, Navigate):
            self._navigate(request.scene)
        elif isinstance(request, ShowOption):
            self.application.show_option()
        elif isinstance(request, ShowSettings):
            self.application.show_settings()
        elif isinstance(request, StartDialogue):
            self.application.start_dialogue(request)
        elif isinstance(request, DialogueEnded):
            self._complete_dialogue()
        elif isinstance(request, BeginDay):
            self.application.day_flow.commit(request.checked)
            self._play_next_daily_event()
        elif isinstance(request, ContinueGame):
            self.resume_loaded_game()
        elif isinstance(request, QuitApplication):
            self.application.running = False

    def handle_option_action(self, action) -> None:
        action_value = getattr(action, "value", action)
        if action_value == "resume":
            self.application.hide_option()
        elif action_value == "save":
            self.application.show_slot_screen("save")
        elif action_value == "load":
            self.application.show_slot_screen("load")
        elif action_value == "go_to_menu":
            self.application.hide_option()
            self._navigate(Scene.MENU)
        elif action_value == "quit":
            self.application.hide_option()
            self.handle(QuitApplication())

    def resume_loaded_game(self) -> None:
        self.application.resume_loaded_state()

    def _complete_dialogue(self) -> None:
        print("💬 KSファイル終了 - 遷移判定開始")
        event_id = self.application.current_event_id
        self.application.day_flow.complete_current_event(event_id)
        self.application.current_event_id = None
        self._play_next_daily_event()

    def _play_next_daily_event(self) -> None:
        day_flow = self.application.day_flow
        event_id = day_flow.prepare_current_event()
        if event_id is not None:
            self.handle(StartDialogue(f"events/{event_id}.ks", display_loading=False))
        else:
            day_flow.finish_day()
            self.application.switch_to_day_schedule()

    def _navigate(self, scene: Scene) -> None:
        if scene is Scene.MENU:
            self.application.switch_to_menu()
        elif scene is Scene.LOAD:
            self.application.switch_to_load()
