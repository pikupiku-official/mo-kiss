"""Door-based main menu shown immediately after the title screen."""

from __future__ import annotations

import os

import pygame

from core.path_utils import get_project_root
from core.runtime.subsystem_base import SubsystemBase
from core.services.save_manager import get_save_manager
from core.services.background_cache import graded_path
from core.config import CHOICE_HIGHLIGHT_COLOR
from core.ui.classic import PAPER, system_pixel_font
from core.ui.pixel_text import BODY_SIZE, LINE_HEIGHT
from dialogue.name_manager import get_name_manager
from menu.dialogue_choice_list import DialogueChoiceList, MenuCanvas
from menu.ui_components import TextInput


DOOR_FRAME_DURATION_MS = 150
MENU_LABELS = ("はじめから", "つづきから", "設定", "終了")
MENU_ACTIONS = ("new_game", "load", "settings", "quit_confirm")


class MainMenu(SubsystemBase):
    MENU = "menu"
    ANIMATING = "animating"
    NAME_INPUT = "name_input"
    QUIT_CONFIRM = "quit_confirm"

    def __init__(self, screen=None, *, text_input_rect_transform=None):
        if screen is None:
            from core.config import init_game

            screen = init_game()
        super().__init__(screen)
        pygame.font.init()
        self.canvas = MenuCanvas(screen)
        self._door_frames = self._load_door_frames()
        self.state = self.MENU
        self._animation_started_at = None
        self._pending_action = None
        self._name_error = ""
        self._menu_actions = MENU_ACTIONS

        self.menu_choices = DialogueChoiceList(
            self.canvas, MENU_LABELS[:len(self._menu_actions)], row_spacing=40,
        )
        self.name_choices = DialogueChoiceList(
            self.canvas, ("決定", "戻る"), center=(320, 365),
        )
        self.quit_choices = DialogueChoiceList(
            self.canvas, ("はい", "いいえ"), center=(320, 285),
        )

        def ime_rect(rect):
            stage = self.canvas.stage_rect(rect)
            return text_input_rect_transform(stage) if text_input_rect_transform else stage

        input_font = system_pixel_font(BODY_SIZE)
        self.text_inputs = {
            key: TextInput(
                262, y, 200, LINE_HEIGHT, input_font, max_length=8, placeholder=label,
                input_rect_transform=ime_rect, grid_width=BODY_SIZE,
                typeface=self.canvas.typeface,
            )
            for key, label, y in (("surname", "苗字", 225), ("name", "名前", 265))
        }

    def _load_door_frames(self):
        frames = []
        root = get_project_root()
        for index in range(4):
            path = os.path.join(root, "images", "UI", "menu", f"door{index}.png")
            try:
                source = graded_path(root, path)
                image = pygame.image.load(source).convert()
                if source != path:
                    from core.ui.classic import ClassicCanvas
                    image = ClassicCanvas.scale_for_stage(image, self.screen.get_size())
            except Exception as error:
                print(f"[MAIN_MENU] 扉画像の読み込みに失敗: {path}: {error}")
                image = pygame.Surface(self.screen.get_size())
                image.fill((0, 0, 0))
            if image.get_size() != self.screen.get_size():
                image = pygame.transform.smoothscale(image, self.screen.get_size())
            frames.append(image)
        return frames

    def on_enter(self):
        self._show_menu()

    def cleanup(self):
        self._clear_input_focus()

    def _clear_input_focus(self):
        for text_input in self.text_inputs.values():
            text_input.clear_focus()

    def _show_menu(self):
        self._clear_input_focus()
        self.state = self.MENU
        self._animation_started_at = None
        self._pending_action = None
        self.menu_choices.selected_index = 0

    def _start_animation(self, action):
        if self.state != self.MENU:
            return
        self.state = self.ANIMATING
        self._pending_action = action
        self._animation_started_at = pygame.time.get_ticks()

    def _finish_animation_if_ready(self):
        if self.state != self.ANIMATING:
            return None
        elapsed = pygame.time.get_ticks() - self._animation_started_at
        if elapsed < DOOR_FRAME_DURATION_MS * 3:
            return None

        action = self._pending_action
        self._animation_started_at = None
        self._pending_action = None
        if action == "new_game":
            self._open_name_input()
            return None
        if action == "quit_confirm":
            self.state = self.QUIT_CONFIRM
            self.quit_choices.selected_index = 0
            return None
        if action == "settings":
            self._show_menu()
            return "show_settings"
        if action == "load":
            return "go_to_load"
        return None

    def _open_name_input(self):
        self.state = self.NAME_INPUT
        self._name_error = ""
        self.text_inputs["surname"].set_text("久保田")
        self.text_inputs["name"].set_text("航輝")
        self.name_choices.selected_index = 0
        self._focus_input("surname")

    def _focus_input(self, name):
        for text_input in self.text_inputs.values():
            text_input.clear_focus()
        self.text_inputs[name].focus()

    def _name_length_error(self):
        for key, label in (("surname", "苗字"), ("name", "名前")):
            text_input = self.text_inputs[key]
            if len(text_input.get_text().strip()) > 3:
                return f"{label}は3文字以内で入力してください"
        return ""

    def _confirm_new_game(self):
        surname = self.text_inputs["surname"].get_text().strip()
        name = self.text_inputs["name"].get_text().strip()
        if not surname or not name:
            self._name_error = "苗字と名前を入力してください"
            return None
        self._name_error = self._name_length_error()
        if self._name_error:
            return None
        if not get_save_manager().reset_current_state():
            self._name_error = "ゲームの初期化に失敗しました"
            return None
        get_name_manager().set_names(surname, name)
        self._clear_input_focus()
        return "new_game"

    def _activate_menu_choice(self, index):
        if 0 <= index < len(self._menu_actions):
            self._start_animation(self._menu_actions[index])

    def _activate_name_choice(self, index):
        if index == 0:
            return self._confirm_new_game()
        if index == 1:
            self._show_menu()
        return None

    def _activate_quit_choice(self, index):
        if index == 0:
            return "quit"
        if index == 1:
            self._show_menu()
        return None

    def handle_events(self, events=None):
        result = self._finish_animation_if_ready()
        if result is not None:
            return result
        if self.state == self.ANIMATING:
            return None

        events = pygame.event.get() if events is None else events
        for event in events:
            if event.type == pygame.QUIT:
                return "quit"
            if self.state == self.MENU:
                result = self._handle_menu_event(event)
            elif self.state == self.NAME_INPUT:
                result = self._handle_name_event(event)
            else:
                result = self._handle_quit_event(event)
            if result is not None:
                return result
        return self._finish_animation_if_ready()

    def _handle_menu_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.menu_choices.update_hover(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._activate_menu_choice(self.menu_choices.choice_at(event.pos))
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_UP:
                self.menu_choices.move(-1)
            elif event.key == pygame.K_DOWN:
                self.menu_choices.move(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._activate_menu_choice(self.menu_choices.activate())
            elif event.key == pygame.K_ESCAPE:
                self.state = self.QUIT_CONFIRM
                self.quit_choices.selected_index = 0
        return None

    def _handle_name_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if any(field.is_composing for field in self.text_inputs.values()):
                for field in self.text_inputs.values():
                    field.handle_event(event)
            else:
                self._show_menu()
            return None
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            target = "name" if self.text_inputs["surname"].is_focused else "surname"
            self._focus_input(target)
            return None

        # Move between the two logical lines.  While an IME composition is
        # active, leave these keys to the IME instead of disrupting conversion.
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_DOWN):
            focused = next(
                (key for key, field in self.text_inputs.items() if field.is_focused),
                None,
            )
            if focused is not None and not self.text_inputs[focused].is_composing:
                target = "name" if event.key == pygame.K_DOWN else "surname"
                if target != focused:
                    self._focus_input(target)
                return None

        focused_before = next(
            (key for key, field in self.text_inputs.items() if field.is_focused), None
        )
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            stage_pos = event.pos
            event = pygame.event.Event(event.type, dict(event.dict, pos=self.canvas.point(stage_pos)))
            fields_to_handle = list(self.text_inputs.items())
        elif focused_before is not None:
            fields_to_handle = [(focused_before, self.text_inputs[focused_before])]
        else:
            fields_to_handle = []
        for key, text_input in fields_to_handle:
            field_result = text_input.handle_event(event)
            if field_result == "focus":
                for other_key, other in self.text_inputs.items():
                    if other_key != key:
                        other.clear_focus()
            elif field_result == "enter":
                if key == "surname":
                    self._focus_input("name")
                else:
                    # The name line is the only action needed here; there is
                    # no hidden "決定" button to focus after the second field.
                    return self._activate_name_choice(0)
            elif field_result == "text_changed":
                if len(text_input.get_text()) > 8:
                    text_input.set_text(text_input.get_text()[:8])
                self._name_error = self._name_length_error()

        if event.type == pygame.MOUSEMOTION:
            self.name_choices.update_hover(stage_pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            return self._activate_name_choice(self.name_choices.choice_at(stage_pos))
        elif event.type == pygame.KEYDOWN and focused_before is None:
            if event.key == pygame.K_UP:
                self.name_choices.move(-1)
            elif event.key == pygame.K_DOWN:
                self.name_choices.move(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._activate_name_choice(self.name_choices.activate())
        return None

    def _handle_quit_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.quit_choices.update_hover(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            return self._activate_quit_choice(self.quit_choices.choice_at(event.pos))
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_UP:
                self.quit_choices.move(-1)
            elif event.key == pygame.K_DOWN:
                self.quit_choices.move(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._activate_quit_choice(self.quit_choices.activate())
            elif event.key == pygame.K_ESCAPE:
                self._show_menu()
        return None

    def update(self):
        pass

    def draw(self):
        self.render()

    def render(self):
        if self.state == self.MENU:
            self.screen.blit(self._door_frames[0], (0, 0))
            self.canvas.surface.fill((0, 0, 0, 0))
            self.menu_choices.render()
            self.canvas.present()
        elif self.state == self.ANIMATING:
            elapsed = pygame.time.get_ticks() - self._animation_started_at
            frame_index = min(3, elapsed // DOOR_FRAME_DURATION_MS + 1)
            self.screen.blit(self._door_frames[frame_index], (0, 0))
        elif self.state == self.NAME_INPUT:
            self._render_name_input()
        else:
            self._render_quit_confirm()

    def _render_quit_confirm(self):
        self.canvas.surface.fill("black")
        self.canvas.centered("終了しますか？", 195)
        self.quit_choices.render()
        self.canvas.present()

    def _render_name_input(self):
        self.canvas.surface.fill("black")
        self.canvas.centered("主人公の名前を入力してください", 165)
        for field in self.text_inputs.values():
            color = CHOICE_HIGHLIGHT_COLOR if field.is_focused else PAPER
            if field.is_focused:
                self.canvas.centered(">", field.rect.centery, x=174, color=color)
            self.canvas.centered(field.placeholder, field.rect.centery, x=214, color=color)
            field.draw(self.canvas.surface, frame=False, text_color=color,
                       selected_color=(0, 0, 0), selection_color=CHOICE_HIGHLIGHT_COLOR)
        self.name_choices.render(focused=not any(f.is_focused for f in self.text_inputs.values()))
        if self._name_error:
            self.canvas.centered(self._name_error, 435, color=CHOICE_HIGHLIGHT_COLOR)
        self.canvas.present()


def main():
    menu = MainMenu()
    clock = pygame.time.Clock()
    running = True
    while running:
        result = menu.handle_events()
        if result == "quit":
            running = False
        menu.update()
        menu.render()
        pygame.display.flip()
        clock.tick(60)
    menu.cleanup()
    pygame.quit()


if __name__ == "__main__":
    main()
