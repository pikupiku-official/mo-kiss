import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QColor, QImage, QKeyEvent, QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QComboBox,
    QGraphicsItem,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QWidget,
)

from core.config import VIRTUAL_HEIGHT, VIRTUAL_WIDTH
from event_editor import StepEditorDialog
from tools.event_editor_scene import (
    DialogueGraphicsItem,
    FitPixmapLabel,
    StepSceneCanvas,
    StepSceneStateBuilder,
)
from tools.event_editor_part_templates import CharaPartTemplateStore


APP = QApplication.instance() or QApplication([])


def _size_lookup(_image_type, image_key):
    return {
        "MMK_T00": (500, 1000),
        "MMK_T01": (600, 1000),
    }.get(image_key, (500, 1000))


def test_dialogue_graphics_item_accepts_config_rgb_tuples():
    class Painter:
        def setPen(self, _pen):
            pass

        def setFont(self, _font):
            pass

        def drawText(self, *_args):
            pass

    item = DialogueGraphicsItem(
        {"speaker": "A", "body": "本文", "force_female": False}
    )

    item.paint(Painter(), SimpleNamespace(state=0))


def test_scene_builder_distinguishes_before_and_after_objects():
    builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    action_steps = [
        [
            'bg_show storage="room" bg_x="0.5" bg_y="0.5" bg_zoom="1.0"',
            'chara_show name="桃子" torso="MMK_T00" eye="eye_a" x="0.25" y="0.5" size="1.0"',
        ],
        [
            'chara_shift name="桃子" torso="MMK_T01" eye="eye_b"',
            'chara_move name="桃子" left="0.1" top="-0.2" zoom="1.5" time="600"',
            'chara_show name="静" torso="MMK_T00" x="0.75" y="0.5" size="1.0"',
        ],
    ]

    states = builder.build(action_steps, 1)

    assert list(states["before"]["characters"]) == ["桃子"]
    assert states["before"]["characters"]["桃子"]["eye"] == "eye_a"
    assert states["after"]["characters"]["桃子"]["eye"] == "eye_b"
    assert states["after"]["characters"]["桃子"]["origin"] == "modified"
    assert states["after"]["characters"]["静"]["origin"] == "current"

    # chara_move is relative to the settled top-left position.
    assert states["after"]["characters"]["桃子"]["left"] == 234.0
    assert states["after"]["characters"]["桃子"]["top"] == -216.0
    assert states["after"]["characters"]["桃子"]["zoom"] == 1.5


def test_scene_builder_background_x_is_normalized_image_center():
    builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    states = builder.build(
        [[
            'bg_show storage="room" bg_x="0.4" bg_y="0.5" bg_zoom="0.5"'
        ]],
        0,
    )

    assert states["after"]["background"]["offset_x"] == VIRTUAL_WIDTH * (0.4 - 0.5)


def test_scene_builder_expands_chara_shift_template(tmp_path):
    store = CharaPartTemplateStore(tmp_path / "templates.json")
    store.create(
        "微笑",
        "桃子",
        {
            "torso": "MMK_T01",
            "eye": "eye_smile",
            "mouth": "mouth_smile",
            "brow": "brow_smile",
            "cheek": "cheek_smile",
        },
        blink=False,
    )
    builder = StepSceneStateBuilder(
        image_size_lookup=_size_lookup,
        template_store=store,
    )

    states = builder.build(
        [
            ['chara_show name="桃子" torso="MMK_T00" eye="eye_old"'],
            ['chara_shift name="桃子" template="微笑"'],
        ],
        1,
    )
    character = states["after"]["characters"]["桃子"]

    assert character["torso"] == "MMK_T01"
    assert character["eye"] == "eye_smile"
    assert character["mouth"] == "mouth_smile"
    assert character["blink"] == "false"


def test_scene_builder_removes_hidden_character_from_after_state():
    builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    states = builder.build(
        [
            ['chara_show name="桃子" torso="MMK_T00"'],
            ['chara_hide name="桃子" fade="0.3"'],
        ],
        1,
    )

    assert "桃子" in states["before"]["characters"]
    assert "桃子" not in states["after"]["characters"]
    assert states["changes"]["桃子"] == "hide"


def test_scene_builder_reuses_an_unchanged_step_state_from_memory():
    builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    action_steps = [
        ['chara_show name="A" torso="MMK_T00"'],
        ['chara_move name="A" left="0.1" top="0.0" zoom="1.0"'],
    ]

    first = builder.build(action_steps, 1)
    second = builder.build(action_steps, 1)

    assert second is first


def test_scene_builder_rebuilds_only_current_step_after_edit():
    builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    action_steps = [
        ['chara_show name="A" torso="MMK_T00" x="0.5" y="0.5" size="1.0"'],
        ['chara_move name="A" left="0.1" top="0.0" zoom="1.0"'],
    ]
    builder.build(action_steps, 1)

    changed_actions = [
        'chara_move name="A" left="0.2" top="0.0" zoom="1.0"'
    ]
    incremental = builder.build_current_step(changed_actions, 1)

    expected_builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    expected = expected_builder.build(
        [action_steps[0], changed_actions],
        1,
    )
    assert incremental["before"] == expected["before"]
    assert incremental["after"] == expected["after"]
    assert incremental["changes"] == expected["changes"]

    restored = builder.build(action_steps, 1)
    original_builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    original = original_builder.build(action_steps, 1)
    assert restored["after"] == original["after"]


def test_scene_builder_pages_forward_from_the_cached_prefix(monkeypatch):
    builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)
    action_steps = [
        ['chara_show name="A" torso="MMK_T00"'],
        ['chara_move name="A" left="0.1" top="0.0" zoom="1.0"'],
        ['chara_move name="A" left="0.0" top="0.1" zoom="1.0"'],
    ]
    original_apply = builder._apply_action
    calls = []

    def counted_apply(*args, **kwargs):
        calls.append(args[1])
        return original_apply(*args, **kwargs)

    monkeypatch.setattr(builder, "_apply_action", counted_apply)
    builder.build(action_steps, 1)
    calls_after_first_build = len(calls)
    builder.build(action_steps, 2)

    assert calls_after_first_build == 2
    assert len(calls) == calls_after_first_build + 1


def test_step_change_invalidates_inflight_final_preview_result():
    steps = [
        {"step_index": 0, "speaker": "A", "body": "old"},
        {"step_index": 1, "speaker": "A", "body": "new"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=_empty_image_manager(),
    )
    dialog._preview_request_id = 17

    assert dialog._load_step_index(1)
    assert dialog._preview_request_id is None

    dialog.reject()


def test_scene_builder_keeps_dialogue_on_the_current_after_state_only():
    builder = StepSceneStateBuilder(image_size_lookup=_size_lookup)

    states = builder.build(
        [[], []],
        1,
        {"speaker": "A", "body": "本文", "force_female": True},
    )

    assert states["before"]["text"] is None
    assert states["after"]["text"] == {
        "speaker": "A",
        "body": "本文",
        "force_female": True,
    }


def test_text_object_is_fixed_and_contains_editable_dialogue_metadata():
    canvas = StepSceneCanvas(_empty_image_manager())
    canvas.set_scene_state(
        {
            "background": None,
            "characters": {},
            "cg": None,
            "text": {
                "speaker": "A",
                "body": "本文",
                "force_female": False,
            },
        }
    )

    text_item = next(item for item in canvas.scene().items() if item.data(0) == "text")
    assert text_item.data(1) == "dialogue"
    assert not text_item.flags() & QGraphicsItem.ItemIsMovable
    assert text_item.pos().x() == 0
    assert text_item.pos().y() == 0
    text_item.setPos(120, 80)
    text_item.setScale(2.0)
    assert text_item.pos().x() == 0
    assert text_item.pos().y() == 0
    assert text_item.scale() == 1.0
    assert text_item.data(3)["speaker"] == "A"
    assert text_item.data(3)["body"] == "本文"


def test_step_dialogue_fields_refresh_the_fixed_text_object():
    step = {"step_index": 0, "speaker": "A", "body": "本文"}
    dialog = StepEditorDialog(
        None,
        step,
        actions=[],
        all_steps=[step],
        all_step_actions=[[]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    dialog.speaker_input.setText("B")
    dialog.body_input.setText("変更後の本文")
    dialog._refresh_scene_preview()

    text_item = next(item for item in dialog.scene_canvas.scene().items() if item.data(0) == "text")
    assert text_item.data(3)["speaker"] == "B"
    assert text_item.data(3)["body"] == "変更後の本文"


def test_text_object_parts_are_editable_on_canvas_and_sync_dialogue_fields():
    canvas = StepSceneCanvas(_empty_image_manager())
    canvas.set_scene_state(
        {
            "text": {"speaker": "A", "body": "本文", "force_female": False},
            "characters": {},
        }
    )
    changes = []
    canvas.dialogue_changed.connect(lambda *values: changes.append(values))

    body_item = next(
        item
        for item in canvas.scene().items()
        if item.data(0) == "dialogue_part" and item.data(1) == "body"
    )
    body_item.setPlainText("画面上で変更")

    assert changes[-1] == ("A", "画面上で変更")
    body_item.setPos(100, 100)
    body_item.setScale(2.0)
    assert body_item.pos() == QPointF(34 * VIRTUAL_WIDTH / 640, 382 * VIRTUAL_HEIGHT / 480)
    assert body_item.scale() == 1.0


def test_body_backspace_keeps_focus_and_does_not_select_speaker():
    step = {"step_index": 0, "speaker": "A", "body": "abc"}
    dialog = StepEditorDialog(
        None,
        step,
        actions=[],
        all_steps=[step],
        all_step_actions=[[]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )
    dialog.show()
    APP.processEvents()
    dialog.body_input.setFocus()
    dialog.body_input.setCursorPosition(3)

    QTest.keyClick(dialog.body_input, Qt.Key_Backspace)
    QTest.qWait(100)
    APP.processEvents()

    assert dialog.body_input.text() == "ab"
    assert dialog.body_input.hasFocus()
    assert not dialog.speaker_input.hasFocus()
    assert dialog.speaker_input.selectedText() == ""
    dialog.body_input.setText("abc")
    dialog._baseline_signature = dialog._current_step_signature()
    dialog.reject()


def test_scene_canvas_resolves_legacy_partial_background_id(tmp_path):
    background_path = tmp_path / "classroom.png"
    image = QImage(200, 400, QImage.Format_ARGB32)
    image.fill(QColor(40, 100, 160))
    assert image.save(str(background_path))

    manager = SimpleNamespace(
        image_paths={
            "bg": {"教室昼": str(background_path)},
            "torso": {},
            "brow": {},
            "cheek": {},
            "eye": {},
            "mouth": {},
            "accessory": {},
            "effect": {},
        }
    )
    canvas = StepSceneCanvas(manager)
    canvas.set_scene_state(
        {
            "background": {
                "storage": "教室",
                "zoom": 1.0,
                "offset_x": 0.0,
                "offset_y": 0.0,
                "origin": "current",
            },
            "characters": {},
        }
    )

    background_items = [
        item for item in canvas.scene().items() if item.data(0) == "background"
    ]
    assert len(background_items) == 1
    assert background_items[0].data(1) == "教室"
    assert background_items[0].pixmap().size().width() == 540
    assert background_items[0].pixmap().size().height() == VIRTUAL_HEIGHT
    assert background_items[0].pos().x() == 450
    assert background_items[0].pos().y() == 0


def test_scene_canvas_keeps_character_as_selectable_object(tmp_path):
    torso_path = tmp_path / "torso.png"
    image = QImage(100, 200, QImage.Format_ARGB32)
    image.fill(QColor(220, 80, 120))
    assert image.save(str(torso_path))

    manager = SimpleNamespace(
        image_paths={
            "bg": {},
            "torso": {"MMK_T00": str(torso_path)},
            "brow": {},
            "cheek": {},
            "eye": {},
            "mouth": {},
            "accessory": {},
            "effect": {},
        }
    )
    canvas = StepSceneCanvas(manager)
    selected = []
    moved = []
    scaled = []
    context_requests = []
    canvas.object_selected.connect(lambda *args: selected.append(args))
    canvas.object_moved.connect(lambda *args: moved.append(args))
    canvas.object_scaled.connect(lambda *args: scaled.append(args))
    canvas.context_requested.connect(lambda *args: context_requests.append(args))
    canvas.set_scene_state(
        {
            "background": None,
            "characters": {
                "桃子": {
                    "name": "桃子",
                    "torso": "MMK_T00",
                    "left": VIRTUAL_WIDTH / 2 - 270,
                    "top": 0,
                    "zoom": 1.0,
                    "origin": "inherited",
                }
            },
        }
    )

    character_items = [
        item for item in canvas.scene().items() if item.data(0) == "character"
    ]
    assert len(character_items) == 1
    assert character_items[0].flags() & QGraphicsItem.ItemIsMovable
    character_items[0].setSelected(True)
    APP.processEvents()

    assert selected[-1] == ("character", "桃子", "inherited")

    canvas.resize(400, 300)
    canvas.show()
    APP.processEvents()
    start = canvas.mapFromScene(character_items[0].sceneBoundingRect().center())
    end = start + QPoint(20, 0)
    assert canvas._character_item_at(start) is character_items[0]
    QApplication.sendEvent(
        canvas.viewport(),
        QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(start),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        ),
    )
    QApplication.sendEvent(
        canvas.viewport(),
        QMouseEvent(
            QEvent.MouseMove,
            QPointF(end),
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        ),
    )
    QApplication.sendEvent(
        canvas.viewport(),
        QMouseEvent(
            QEvent.MouseButtonRelease,
            QPointF(end),
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        ),
    )
    APP.processEvents()

    assert moved
    assert moved[-1][0] == "桃子"
    assert moved[-1][1] > 0

    # Shift-drag chooses the dominant first direction and locks to that axis.
    moved.clear()
    start = canvas.mapFromScene(character_items[0].sceneBoundingRect().center())
    end = start + QPoint(10, 30)
    QApplication.sendEvent(
        canvas.viewport(),
        QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(start),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.ShiftModifier,
        ),
    )
    QApplication.sendEvent(
        canvas.viewport(),
        QMouseEvent(
            QEvent.MouseMove,
            QPointF(end),
            Qt.NoButton,
            Qt.LeftButton,
            Qt.ShiftModifier,
        ),
    )
    QApplication.sendEvent(
        canvas.viewport(),
        QMouseEvent(
            QEvent.MouseButtonRelease,
            QPointF(end),
            Qt.LeftButton,
            Qt.NoButton,
            Qt.ShiftModifier,
        ),
    )
    APP.processEvents()
    assert moved
    assert abs(moved[-1][1]) < 0.01
    assert moved[-1][2] > 0

    class FakeWheelEvent:
        def __init__(self, pos):
            self._pos = pos
            self.accepted = False

        def modifiers(self):
            return Qt.ShiftModifier

        def angleDelta(self):
            return QPoint(0, 120)

        def pos(self):
            return self._pos

        def accept(self):
            self.accepted = True

    wheel_pos = canvas.mapFromScene(character_items[0].sceneBoundingRect().center())
    wheel_event = FakeWheelEvent(wheel_pos)
    canvas.wheelEvent(wheel_event)
    canvas.wheelEvent(FakeWheelEvent(wheel_pos))
    assert wheel_event.accepted
    assert not scaled
    canvas.flush_pending_scale()
    assert len(scaled) == 1
    assert scaled[-1][0] == "桃子"
    assert scaled[-1][1] > 1.08

    class FakeContextEvent:
        def __init__(self, pos):
            self._pos = pos
            self.accepted = False

        def pos(self):
            return self._pos

        def globalPos(self):
            return self._pos

        def accept(self):
            self.accepted = True

    character_context = FakeContextEvent(wheel_pos)
    canvas.contextMenuEvent(character_context)
    assert character_context.accepted
    assert context_requests[-1][0:2] == ("character", "桃子")

    stage_context = FakeContextEvent(canvas.mapFromScene(10, 10))
    canvas.contextMenuEvent(stage_context)
    assert stage_context.accepted
    assert context_requests[-1][0] == "stage"


def test_scene_canvas_arrow_keys_nudge_selection_and_page_when_unselected(tmp_path):
    torso_path = tmp_path / "torso.png"
    image = QImage(100, 200, QImage.Format_ARGB32)
    image.fill(QColor(220, 80, 120))
    assert image.save(str(torso_path))
    manager = _empty_image_manager()
    manager.image_paths["torso"]["body"] = str(torso_path)
    canvas = StepSceneCanvas(manager)
    canvas.set_scene_state(
        {
            "characters": {
                "A": {
                    "name": "A",
                    "torso": "body",
                    "left": 100.0,
                    "top": 200.0,
                    "zoom": 1.0,
                }
            }
        }
    )
    item = next(item for item in canvas.scene().items() if item.data(0) == "character")
    item.setSelected(True)
    moved = []
    navigated = []
    canvas.object_moved.connect(lambda *args: moved.append(args))
    canvas.step_navigation_requested.connect(navigated.append)

    canvas.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Left, Qt.NoModifier))
    canvas.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.ShiftModifier))

    assert item.pos() == QPointF(99.0, 210.0)
    assert [(entry[1], entry[2]) for entry in moved] == [(-1.0, 0.0), (0.0, 10.0)]
    assert not navigated

    canvas.scene().clearSelection()
    canvas.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))
    assert navigated == [1]


def test_scene_canvas_delete_requests_hide_for_selected_object():
    canvas = StepSceneCanvas(_empty_image_manager())
    canvas.set_scene_state(
        {
            "characters": {
                "A": {
                    "name": "A",
                    "torso": "missing",
                    "left": 100.0,
                    "top": 100.0,
                    "zoom": 1.0,
                }
            }
        }
    )
    item = next(item for item in canvas.scene().items() if item.data(0) == "character")
    item.setSelected(True)
    deleted = []
    canvas.object_delete_requested.connect(lambda *args: deleted.append(args))

    canvas.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Delete, Qt.NoModifier))

    assert len(deleted) == 1
    assert deleted[0][:2] == ("character", "A")
    assert deleted[0][2]["name"] == "A"


def test_scene_canvas_corner_drag_scales_selected_character(tmp_path):
    torso_path = tmp_path / "torso.png"
    image = QImage(100, 200, QImage.Format_ARGB32)
    image.fill(QColor(220, 80, 120))
    assert image.save(str(torso_path))

    manager = _empty_image_manager()
    manager.image_paths["torso"]["body"] = str(torso_path)
    canvas = StepSceneCanvas(manager)
    canvas.resize(400, 300)
    canvas.show()
    canvas.set_scene_state(
        {
            "characters": {
                "A": {
                    "name": "A",
                    "torso": "body",
                    "left": 100.0,
                    "top": 100.0,
                    "zoom": 1.0,
                    "origin": "current",
                }
            }
        }
    )
    item = next(item for item in canvas.scene().items() if item.data(0) == "character")
    item.setSelected(True)
    APP.processEvents()
    handles = [item for item in canvas.scene().items() if item.data(0) == "resize_handle"]
    assert len(handles) == 4

    scaled = []
    canvas.object_scaled.connect(lambda *args: scaled.append(args))
    handle = next(item for item in handles if item.data(4) == "bottom_right")
    start = canvas.mapFromScene(handle.scenePos())
    center = canvas.mapFromScene(item.sceneBoundingRect().center())
    end = QPoint(
        center.x() + int((start.x() - center.x()) * 1.5),
        center.y() + int((start.y() - center.y()) * 1.5),
    )

    for event in (
        QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(start),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        ),
        QMouseEvent(
            QEvent.MouseMove,
            QPointF(end),
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        ),
        QMouseEvent(
            QEvent.MouseButtonRelease,
            QPointF(end),
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        ),
    ):
        QApplication.sendEvent(canvas.viewport(), event)
    APP.processEvents()

    assert scaled
    assert scaled[-1][0] == "A"
    assert scaled[-1][1] > 1.0
    canvas.close()


def test_final_preview_pixmap_refits_when_tab_gets_smaller():
    label = FitPixmapLabel()
    source = QImage(640, 480, QImage.Format_ARGB32)
    source.fill(QColor(20, 40, 80))
    label.resize(400, 300)
    label.show()
    label.set_source_pixmap(source)
    APP.processEvents()
    assert label.pixmap().size().width() <= label.contentsRect().width()
    assert label.pixmap().size().height() <= label.contentsRect().height()

    label.resize(200, 100)
    APP.processEvents()
    assert label.pixmap().width() == 133
    assert label.pixmap().height() == 100


def _empty_image_manager():
    return SimpleNamespace(
        image_paths={
            key: {}
            for key in (
                "bg",
                "torso",
                "brow",
                "cheek",
                "eye",
                "mouth",
                "accessory",
                "effect",
            )
        }
    )


def test_dragging_current_show_updates_its_absolute_position():
    steps = [{"step_index": 0}]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[
            'chara_show name="桃子" torso="MMK_T00" eye="eye_a" '
            'mouth="mouth_a" brow="brow_a" x="0.5" y="0.6" size="2.3"'
        ],
        all_steps=steps,
        all_step_actions=[[]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    dialog._on_scene_object_moved("桃子", 144.0, -108.0, {"zoom": 2.3})

    tag, pairs = dialog._parse_action(dialog.get_actions()[0])
    params = dict(pairs)
    assert tag == "chara_show"
    assert params["x"] == "0.6"
    assert params["y"] == "0.5"
    assert params["eye"] == "eye_a"
    assert params["mouth"] == "mouth_a"
    assert params["brow"] == "brow_a"
    assert len(dialog.get_actions()) == 1


def test_dragging_inherited_character_adds_relative_move():
    steps = [{"step_index": 0}, {"step_index": 1}]
    prior_show = 'chara_show name="桃子" torso="MMK_T00" x="0.5" y="0.6" size="2.3"'
    dialog = StepEditorDialog(
        None,
        steps[1],
        actions=[],
        all_steps=steps,
        all_step_actions=[[prior_show], []],
        step_index=1,
        image_manager=_empty_image_manager(),
    )

    dialog._on_scene_object_moved("桃子", 72.0, 108.0, {"zoom": 2.3})

    assert dialog.get_actions() == [
        'chara_shift name="桃子" x="0.55" y="0.6"'
    ]


def test_repeated_drag_updates_existing_move_instead_of_adding_another():
    steps = [{"step_index": 0}, {"step_index": 1}]
    prior_show = 'chara_show name="桃子" torso="MMK_T00" size="2.3"'
    dialog = StepEditorDialog(
        None,
        steps[1],
        actions=['chara_move name="桃子" left="0.1" top="0.0" zoom="2.3" time="900"'],
        all_steps=steps,
        all_step_actions=[[prior_show], []],
        step_index=1,
        image_manager=_empty_image_manager(),
    )

    dialog._on_scene_object_moved("桃子", 72.0, -54.0, {"zoom": 2.3})

    assert dialog.get_actions() == [
        'chara_shift name="桃子" x="0.55" y="0.45"'
    ]


def test_action_editor_supports_duplicate_undo_and_redo():
    steps = [{"step_index": 0}]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=['bg_show storage="room"'],
        all_steps=steps,
        all_step_actions=[['bg_show storage="room"']],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    dialog._duplicate_action()
    assert dialog.get_actions() == [
        'bg_show storage="room"',
        'bg_show storage="room"',
    ]

    dialog._undo_editor_change()
    assert dialog.get_actions() == ['bg_show storage="room"']

    dialog._redo_editor_change()
    assert dialog.get_actions() == [
        'bg_show storage="room"',
        'bg_show storage="room"',
    ]


def test_shift_wheel_updates_show_size_or_adds_inherited_move():
    steps = [{"step_index": 0}, {"step_index": 1}]
    prior_show = 'chara_show name="桃子" torso="MMK_T00" size="2.3"'

    show_dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[prior_show],
        all_steps=steps,
        all_step_actions=[[prior_show], []],
        step_index=0,
        image_manager=_empty_image_manager(),
    )
    show_dialog._on_scene_object_scaled("桃子", 2.5, {"zoom": 2.5})
    assert 'size="2.5"' in show_dialog.get_actions()[0]
    assert not any(action.startswith("chara_move") for action in show_dialog.get_actions())

    inherited_dialog = StepEditorDialog(
        None,
        steps[1],
        actions=[],
        all_steps=steps,
        all_step_actions=[[prior_show], []],
        step_index=1,
        image_manager=_empty_image_manager(),
    )
    inherited_dialog._on_scene_object_scaled("桃子", 2.5, {"zoom": 2.5})
    assert inherited_dialog.get_actions() == [
        'chara_shift name="桃子" size="2.5"'
    ]


def test_stage_context_commands_insert_visual_audio_and_system_tags(monkeypatch):
    steps = [{"step_index": 0}]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    opened = []
    monkeypatch.setattr(dialog, "_open_chara_preview", lambda is_shift: opened.append(is_shift))
    for command in ("chara_show", "bg_show", "bgm", "se", "fadeout", "flag_set"):
        dialog._execute_scene_context_command(command)
    APP.processEvents()
    dialog._execute_scene_context_command("character_hide", "桃子")

    tags = [dialog._parse_action(action)[0] for action in dialog.get_actions()]
    assert tags == [
        "chara_show",
        "bg_show",
        "bgm",
        "se",
        "fadeout",
        "flag_set",
        "chara_hide",
    ]
    assert 'name="桃子"' in dialog.get_actions()[-1]
    assert opened == [False]


def test_dialog_arrow_nudge_persists_one_virtual_pixel():
    steps = [{"step_index": 0}]
    show = 'chara_show name="A" torso="missing" x="0.5" y="0.5" size="1.0"'
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[show],
        all_steps=steps,
        all_step_actions=[[show]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )
    item = next(
        item
        for item in dialog.scene_canvas.scene().items()
        if item.data(0) == "character"
    )
    item.setSelected(True)

    dialog.scene_canvas.keyPressEvent(
        QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier)
    )

    tag, pairs = dialog._parse_action(dialog.get_actions()[0])
    assert tag == "chara_show"
    assert dict(pairs)["x"] == "0.50069444"


def test_direct_stage_edit_queues_immediate_scene_refresh_without_deselecting():
    steps = [{"step_index": 0}]
    show = 'chara_show name="A" torso="missing" x="0.5" y="0.5" size="1.0"'
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[show],
        all_steps=steps,
        all_step_actions=[[show]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )
    item = next(
        item
        for item in dialog.scene_canvas.scene().items()
        if item.data(0) == "character"
    )
    item.setSelected(True)
    APP.processEvents()

    dialog._on_scene_object_moved("A", 144.0, 0.0, {"zoom": 1.0})

    assert dialog._scene_preview_timer.isActive()
    assert dialog.scene_canvas._selected_key == ("character", "A")
    assert 'x="0.6"' in dialog.get_actions()[0]


def test_delete_selected_stage_object_adds_undoable_hide_action():
    steps = [{"step_index": 0}, {"step_index": 1}]
    prior_show = 'chara_show name="A" torso="missing"'
    dialog = StepEditorDialog(
        None,
        steps[1],
        actions=[],
        all_steps=steps,
        all_step_actions=[[prior_show], []],
        step_index=1,
        image_manager=_empty_image_manager(),
    )

    dialog._on_scene_object_delete_requested(
        "character", "A", {"origin": "inherited"}
    )
    assert dialog.get_actions()[-1] == 'chara_hide name="A" fade="0.15"'

    cg_steps = [{"step_index": 0}, {"step_index": 1}]
    cg_prior = 'cg_show storage="illustration"'
    cg_dialog = StepEditorDialog(
        None,
        cg_steps[1],
        actions=[],
        all_steps=cg_steps,
        all_step_actions=[[cg_prior], []],
        step_index=1,
        image_manager=_empty_image_manager(),
    )
    cg_dialog._on_scene_object_delete_requested(
        "cg", "illustration", {"origin": "inherited"}
    )
    assert cg_dialog.get_actions()[-1] == 'cg_hide fade="0.3"'


def test_delete_newly_shown_character_removes_show_instead_of_adding_hide():
    steps = [{"step_index": 0}]
    show = 'chara_show name="A" torso="missing" x="0.5" y="0.5" size="1.0"'
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[show],
        all_steps=steps,
        all_step_actions=[[show]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    dialog._on_scene_object_delete_requested(
        "character", "A", {"origin": "current"}
    )

    assert dialog.get_actions() == []


def test_chara_editor_uses_dropdowns_and_scrollable_action_editor():
    steps = [{"step_index": 0}]
    show = (
        'chara_show name="A" template="smile" torso="body" '
        'x="0.5" y="0.5" size="1.0" fade="0.15"'
    )
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[show],
        all_steps=steps,
        all_step_actions=[[show]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    assert isinstance(dialog.custom_fields["name"], QComboBox)
    assert not dialog.custom_fields["name"].isEditable()
    assert isinstance(dialog.custom_fields["template"], QComboBox)
    assert not dialog.custom_fields["template"].isEditable()
    for part in ("torso", "eye", "mouth", "brow", "cheek", "effect", "accessory"):
        assert isinstance(dialog.custom_fields[part], QComboBox)
    assert isinstance(dialog.custom_fields["x"], QLineEdit)
    assert isinstance(dialog.custom_fields["y"], QLineEdit)
    assert isinstance(dialog.custom_fields["size"], QLineEdit)
    assert isinstance(dialog.custom_fields["fade"], QLineEdit)
    assert isinstance(dialog.action_editor_scroll, QScrollArea)
    assert dialog.action_editor_scroll.widgetResizable()


def test_chara_shift_can_explicitly_clear_an_existing_effect(monkeypatch):
    steps = [{"step_index": 0}]
    action = 'chara_shift name="A" effect="MMK_E00_01" fade="0.15"'
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[action],
        all_steps=steps,
        all_step_actions=[[action]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    assert dialog._effect_clear_checkbox is not None
    assert not dialog._effect_clear_checkbox.isChecked()

    dialog._effect_clear_checkbox.setChecked(True)
    dialog._apply_action_editor()

    tag, params = dialog._parse_action(dialog.get_actions()[0])
    assert tag == "chara_shift"
    assert dict(params)["effect"] == ""
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Discard)
    dialog.reject()


def test_action_list_does_not_force_a_wide_right_panel():
    steps = [{"step_index": 0}]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    actions_group = dialog.actions_list.parentWidget()
    assert actions_group.minimumSizeHint().width() <= 400


def test_direct_canvas_scale_does_not_start_pygame_snapshot_timer():
    steps = [{"step_index": 0}]
    show = 'chara_show name="桃子" torso="MMK_T00" size="2.3"'
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[show],
        all_steps=steps,
        all_step_actions=[[show]],
        step_index=0,
        image_manager=_empty_image_manager(),
    )

    dialog._on_scene_object_scaled("桃子", 2.5, {"zoom": 2.5})

    assert 'size="2.5"' in dialog.get_actions()[0]
    assert not dialog._preview_debounce_timer.isActive()


def test_drag_after_position_shift_updates_existing_shift():
    steps = [{"step_index": 0}, {"step_index": 1}]
    prior_show = 'chara_show name="桃子" torso="MMK_T00" size="2.3"'
    shift = 'chara_shift name="桃子" x="0.4" eye="eye_b"'
    dialog = StepEditorDialog(
        None,
        steps[1],
        actions=[shift],
        all_steps=steps,
        all_step_actions=[[prior_show], [shift]],
        step_index=1,
        image_manager=_empty_image_manager(),
    )

    dialog._on_scene_object_moved("桃子", 144.0, 0.0, {"zoom": 2.3})

    assert dialog.get_actions() == [
        'chara_shift name="桃子" eye="eye_b" x="0.6" y="0.5"',
    ]


def test_step_navigation_stays_in_same_dialog_and_loads_adjacent_step():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )

    assert dialog.prev_step_btn.isEnabled()
    assert "新規step" in dialog.prev_step_btn.text()
    assert dialog.next_step_btn.isEnabled()
    dialog._navigate_step(1)

    assert dialog.result() != QDialog.Accepted
    assert dialog._step_index == 1
    assert dialog.speaker_input.text() == "B"
    assert dialog.body_input.text() == "second"
    assert dialog.step_outline.currentRow() == 1
    assert "新規step" in dialog.next_step_btn.text()


def test_step_navigation_keeps_all_large_action_lists_and_yields_for_editor_refresh():
    manager = _empty_image_manager()
    target_actions = [
        f'flag_set name="flag_{index}" value="1"'
        for index in range(320)
    ]
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], target_actions],
        step_index=0,
        image_manager=manager,
    )

    dialog._navigate_step(1)

    assert dialog._step_index == 1
    assert dialog.actions_list.count() == len(target_actions)
    last_item = dialog.actions_list.item(len(target_actions) - 1)
    assert last_item.data(dialog.ACTION_SOURCE_ROLE) == target_actions[-1]
    assert dialog.actions_list.verticalScrollBar().maximum() > 0
    assert dialog._step_view_timer.isActive()

    APP.processEvents()
    assert not dialog._step_view_timer.isActive()
    dialog.reject()


def test_dialog_arrow_key_pages_steps_without_requiring_canvas_focus():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )

    dialog.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))

    assert dialog._step_index == 1
    assert dialog.body_input.text() == "second"


def test_arrow_key_pages_from_outline_but_not_from_text_input():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )
    dialog.show()
    APP.processEvents()

    dialog.step_outline.setFocus()
    QTest.keyClick(dialog.step_outline, Qt.Key_Right)
    assert dialog._step_index == 1

    dialog.body_input.setFocus()
    dialog.body_input.setCursorPosition(len(dialog.body_input.text()))
    QTest.keyClick(dialog.body_input, Qt.Key_Left)
    assert dialog._step_index == 1
    assert dialog.body_input.cursorPosition() == len(dialog.body_input.text()) - 1
    dialog.reject()


def test_step_editor_can_start_preview_from_its_current_step():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    parent = QWidget()
    parent.preview_step_entry = QLineEdit()
    preview_calls = []
    parent.start_preview = lambda: preview_calls.append(True)
    dialog = StepEditorDialog(
        parent,
        steps[1],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=1,
        image_manager=manager,
    )
    dialog.body_input.setText("edited draft")

    dialog.preview_from_step_btn.click()

    assert steps[1]["body"] == "edited draft"
    assert parent.preview_step_entry.text() == "2"
    assert preview_calls == [True]
    dialog.close()
    parent.close()


def test_unselected_canvas_arrow_pages_the_dialog_step():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )

    dialog.scene_canvas.scene().clearSelection()
    dialog.scene_canvas.keyPressEvent(
        QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier)
    )

    assert dialog._step_index == 1
    assert dialog.body_input.text() == "second"


def test_final_preview_is_restored_from_memory_when_paging_back(tmp_path):
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )
    preview_path = tmp_path / "preview.png"
    preview = QImage(64, 48, QImage.Format_ARGB32)
    preview.fill(QColor(10, 20, 30))
    assert preview.save(str(preview_path))
    dialog.set_preview_image(str(preview_path))

    dialog._navigate_step(1)
    dialog._navigate_step(-1)

    assert dialog._step_index == 0
    assert not dialog.preview_label._source_pixmap.isNull()


def test_step_navigation_defers_final_render_until_final_preview_tab_is_opened():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    parent = QWidget()
    preview_requests = []
    parent._preview_step_from_dialog = (
        lambda step, dialog: preview_requests.append(step["step_index"])
    )
    dialog = StepEditorDialog(
        parent,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )

    dialog._navigate_step(1)
    assert preview_requests == []

    dialog.preview_tabs.setCurrentIndex(1)
    assert preview_requests == [1]
    dialog.reject()
    parent.close()


def test_step_navigation_can_apply_dirty_values_before_moving():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )
    dialog.body_input.setText("edited")
    dialog._confirm_step_transition = lambda: (_ for _ in ()).throw(
        AssertionError("step navigation must not prompt")
    )

    dialog._navigate_step(1)

    assert steps[0]["body"] == "edited"
    assert dialog._step_index == 1
    assert not dialog._is_step_dirty()


def test_closing_dirty_step_can_apply_all_remaining_changes(monkeypatch):
    manager = _empty_image_manager()
    step = {"step_index": 0, "speaker": "A", "body": "first"}
    dialog = StepEditorDialog(
        None,
        step,
        actions=[],
        all_steps=[step],
        all_step_actions=[[]],
        step_index=0,
        image_manager=manager,
    )
    dialog.body_input.setText("edited before close")
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.Save,
    )

    dialog.reject()

    assert step["body"] == "edited before close"
    assert dialog.result() == QDialog.Rejected


def test_closing_dirty_step_can_return_to_editing_or_discard(monkeypatch):
    manager = _empty_image_manager()
    step = {"step_index": 0, "speaker": "A", "body": "first"}
    dialog = StepEditorDialog(
        None,
        step,
        actions=[],
        all_steps=[step],
        all_step_actions=[[]],
        step_index=0,
        image_manager=manager,
    )
    dialog.body_input.setText("draft")
    answers = iter((QMessageBox.Cancel, QMessageBox.Discard))
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: next(answers),
    )

    dialog.reject()
    assert dialog.result() == 0
    assert dialog._is_step_dirty()
    assert step["body"] == "first"

    dialog.reject()
    assert dialog.result() == QDialog.Rejected
    assert step["body"] == "first"


def test_outline_navigation_auto_applies_the_current_step_without_prompting():
    manager = _empty_image_manager()
    steps = [
        {"step_index": 0, "speaker": "A", "body": "first"},
        {"step_index": 1, "speaker": "B", "body": "second"},
    ]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[], []],
        step_index=0,
        image_manager=manager,
    )
    dialog.body_input.setText("draft")
    dialog._confirm_step_transition = lambda: (_ for _ in ()).throw(
        AssertionError("outline navigation must not prompt")
    )

    dialog.step_outline.setCurrentRow(1)

    assert steps[0]["body"] == "draft"
    assert dialog._step_index == 1
    assert dialog.step_outline.currentRow() == 1
    assert dialog.body_input.text() == "second"
    assert not dialog._is_step_dirty()


def test_step_navigation_creates_a_new_step_at_the_edge_after_confirmation():
    manager = _empty_image_manager()
    steps = [{"step_index": 0, "speaker": "A", "body": "first"}]
    dialog = StepEditorDialog(
        None,
        steps[0],
        actions=[],
        all_steps=steps,
        all_step_actions=[[]],
        step_index=0,
        image_manager=manager,
    )
    dialog._confirm_create_step = lambda _offset: True

    dialog._navigate_step(1)

    assert len(dialog._all_steps) == 2
    assert dialog._step_index == 1
    assert dialog.speaker_input.text() == "speaker"
    assert dialog.body_input.text() == "セリフ"


def test_step_slide_moves_two_connected_pages_by_a_full_viewport_width():
    manager = _empty_image_manager()
    step = {"step_index": 0, "speaker": "A", "body": "first"}
    dialog = StepEditorDialog(
        None,
        step,
        actions=[],
        all_steps=[step],
        all_step_actions=[[]],
        step_index=0,
        image_manager=manager,
    )
    dialog.show()
    APP.processEvents()

    viewport = dialog.slide_viewport
    previous = viewport.capture_content()
    viewport.slide_in(1, previous)
    animation = viewport._animation
    incoming = animation.animationAt(0)
    outgoing = animation.animationAt(1)

    assert incoming.startValue() == QPoint(viewport.width(), 0)
    assert incoming.endValue() == QPoint(0, 0)
    assert incoming.duration() == 140
    assert outgoing.startValue() == QPoint(0, 0)
    assert outgoing.endValue() == QPoint(-viewport.width(), 0)
    assert outgoing.duration() == 140

    animation.stop()
    dialog.close()
