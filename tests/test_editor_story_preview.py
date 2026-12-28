"""Regression checks against the campaign's actual Win95 text layer."""

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest
from PyQt5.QtWidgets import QApplication, QWidget

from core import config
from core.ui.classic import CLASSIC_SIZE
from dialogue import scenario_manager
from dialogue.data_normalizer import normalize_dialogue_data
from dialogue.dialogue_loader import DialogueLoader
from dialogue.event_datetime import apply_event_datetime
from dialogue.ir_builder import build_ir_from_normalized
from dialogue.text_renderer import TextRenderer
from event_editor import EventEditorGUI, StepEditorDialog
from tools import preview_dialogue as preview
from core.runtime.composite import Composite
from tools.event_editor_steps import parse_editor_steps, preview_indices


APP = QApplication.instance() or QApplication([])
EVENTS = Path(__file__).resolve().parents[1] / "events"
SIZE = (config.VIRTUAL_WIDTH, config.VIRTUAL_HEIGHT)


def test_object_preview_filters_the_visible_scene_once():
    from PyQt5.QtGui import QColor, QBrush, QPen
    from PyQt5.QtCore import Qt
    from tools.event_editor_scene import StepSceneCanvas

    view = StepSceneCanvas()
    view.resize(644, 484)
    view.show()
    view.fit_stage()
    view.scene().addRect(0, 0, *SIZE, QPen(Qt.NoPen), QBrush(QColor("black")))
    view.scene().addRect(SIZE[0] // 2, 0, SIZE[0] // 2, SIZE[1],
                         QPen(Qt.NoPen), QBrush(QColor("red")))
    image = view.viewport().grab().toImage()
    view.close()
    expected = pygame.Surface(CLASSIC_SIZE)
    expected.fill("red", (320, 0, 320, 480))
    Composite().apply(expected)
    for x in range(314, 327):
        assert image.pixelColor(x + 2, 242).getRgb()[:3] == expected.get_at((x, 240))[:3]


@pytest.fixture(autouse=True)
def render_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("MOKISS_PROFILE_ROOT", str(tmp_path))
    monkeypatch.setattr(config, "DIALOGUE_STYLE", "win95")
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    # Compare text on identical blank backgrounds, without any KS media playback.
    monkeypatch.setattr(preview, "_ir_dispatch_action", lambda *_: None)
    monkeypatch.setattr(scenario_manager, "_ir_dispatch_action", lambda *_: None)


def state_for(path):
    loader = DialogueLoader()
    raw = loader.load_dialogue_from_ks(str(path), strict=True)
    ir = build_ir_from_normalized(normalize_dialogue_data(raw))
    renderer = TextRenderer(pygame.Surface(SIZE))
    renderer.enable_win95()
    apply_event_datetime(renderer, ks_file_path=str(path))
    return dict(text_renderer=renderer, dialogue_loader=loader, ir_data=ir, use_ir=True,
                ir_step_index=-1, ir_active_anims=[])


def finish_text(renderer):
    renderer.skip_text()
    while renderer.advance_text_page():
        renderer.skip_text()


@pytest.mark.parametrize("key,number", [("E000", 3), ("E001", 9), ("E001", 60)])
def test_snapshot_and_editor_text_match_campaign_pixels(tmp_path, key, number):
    path = EVENTS / f"{key}.ks"
    game = state_for(path)
    renderer = game["text_renderer"]
    source = path.read_text(encoding="utf-8")
    steps = parse_editor_steps(source)
    target = steps[number - 1]
    while renderer.current_text != target["body"]:
        assert scenario_manager.advance_dialogue_ir(game)
        finish_text(renderer)
    renderer.render(game)
    expected = pygame.transform.scale(renderer.screen, CLASSIC_SIZE)

    runtime = {"virtual_screen": pygame.Surface(SIZE), "image_manager": None, "images": {}}
    png = tmp_path / "test.png"
    assert preview.preview_step_image(str(path), number, str(png), runtime=runtime,
                                      output_size=CLASSIC_SIZE), runtime.get("last_error")
    expected_rgb = pygame.image.tobytes(expected, "RGB")
    Composite().apply(expected)
    assert pygame.image.tobytes(pygame.image.load(str(png)), "RGB") == pygame.image.tobytes(expected, "RGB")

    lines = source.splitlines()
    actions = [EventEditorGUI._extract_actions_from_step(None, step, lines) for step in steps]
    parent = QWidget()
    parent.current_event_id = key
    editor = StepEditorDialog(
        parent, target, actions=actions[number - 1], all_steps=steps, all_step_actions=actions,
        step_index=number - 1, image_manager=SimpleNamespace(image_paths={}),
    )
    try:
        editor._refresh_scene_preview()
        layer = editor.scene_canvas._dialogue_visual_item._dialogue_pixmap_item.pixmap()
        assert layer.save(str(png))
        canvas = pygame.Surface(CLASSIC_SIZE)
        canvas.blit(pygame.image.load(str(png)), (0, 0))
        assert pygame.image.tobytes(canvas, "RGB") == expected_rgb
    finally:
        editor.reject()


def test_seek_respects_breaks_modes_and_scroll_stop_numbering(tmp_path, monkeypatch):
    path = tmp_path / "example.ks"
    path.write_text(
        '////\n「冒頭」\n「二行目」[scroll-stop]\n「新しいページ」[female]\n'
        '「' + 'あ' * 430 + '」\n'
        '「追記」\n「会話」[dialogue]\n「独白」\n'
        '[fadeout color="black" time="0"]\n「暗転後」\n'
        '//桃子//\n「普通」\n「独り言」[monologue]\n「最後」',
        encoding="utf-8",
    )
    monkeypatch.setattr(preview, "settle_step_preview_animations", lambda _: None)
    sequential = state_for(path)
    for number in range(1, 12):
        assert scenario_manager.advance_dialogue_ir(sequential)
        expected = sequential["text_renderer"]
        finish_text(expected)
        seek = state_for(path)
        assert preview.start_preview_at_step(seek, number)
        actual = seek["text_renderer"]
        finish_text(actual)
        assert actual.current_text == expected.current_text
        assert actual.win95.snapshot(actual.displayed_chars) == expected.win95.snapshot(expected.displayed_chars)


def test_numbered_choice_does_not_shift_later_dialogue():
    path = EVENTS / "E002.ks"
    script = path.read_text(encoding="utf8")
    game = state_for(path)
    steps = game["ir_data"]["steps"]
    indices = preview_indices(steps, script, game["dialogue_loader"].dialogue_lines)
    for i, editor_step in enumerate(parse_editor_steps(script)):
        if editor_step["body"]:
            assert steps[indices[i]]["text"]["body"] == editor_step["body"].strip()


def test_live_scene_rebuilds_history_without_duplicate_paragraphs():
    steps = parse_editor_steps("////\n「前の段落」\n「現在」\n「会話」[dialogue]")
    dialog = StepEditorDialog(
        None, steps[1], actions=[], all_steps=steps, all_step_actions=[[], [], []],
        step_index=1, image_manager=SimpleNamespace(image_paths={}),
    )
    for _ in range(2):
        dialog._refresh_scene_preview()
        item = dialog.scene_canvas._dialogue_visual_item
        assert item._dialogue_pixmap_item.pixmap().width() == 640
        assert item.body_item.pos().y() == (35 + 30 + 12) * SIZE[1] / 480
        assert not item.speaker_item.isVisible()
    before = dialog._final_preview_cache_key()
    steps[0]["body"] = "修正"
    assert before != dialog._final_preview_cache_key()
    steps[0]["has_scroll_stop"] = True
    dialog._refresh_scene_preview()
    assert dialog.scene_canvas._dialogue_visual_item.body_item.pos().y() == 35 * SIZE[1] / 480
    dialog.reject()
