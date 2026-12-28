"""Object-based scene preview helpers for ``event_editor``.

The normal step preview is a faithful Pygame screenshot.  This module keeps a
separate, lightweight scene model for editor interaction so backgrounds and
characters remain selectable objects instead of being flattened into one PNG.
"""

from __future__ import annotations

import copy
import logging
import os
import re
from collections import OrderedDict
from functools import lru_cache

from PyQt5.QtCore import QTimer, QPointF, QRectF, Qt, QSignalBlocker, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsTextItem,
    QGraphicsView,
    QLabel,
    QSizePolicy,
)

from core.path_utils import game_font_family
from core.config import (
    FONT_NAME_SIZE,
    FONT_TEXT_SIZE,
    NAME_START_X,
    NAME_START_Y,
    TEXT_COLOR,
    TEXT_COLOR_FEMALE,
    TEXT_LINE_SPACING,
    TEXT_MAX_DISPLAY_LINES,
    TEXT_START_X,
    TEXT_START_Y,
    VIRTUAL_HEIGHT,
    VIRTUAL_WIDTH,
)
from tools.event_editor_part_templates import CharaPartTemplateStore
from core.ui.classic import CLASSIC_SIZE
from core.runtime.composite import Composite
from dialogue.win95_dialogue import NAME_X, SOLO_X, TEXT_X
from dialogue.background_manager import get_background_display_size


CHARACTER_PARTS = (
    "torso",
    "brow",
    "cheek",
    "eye",
    "mouth",
    "accessory",
    "effect",
)


TEXT_OBJECT_NAME = "dialogue"


_DIALOGUE_RENDERER = None
_DIALOGUE_RENDERER_SURFACE = None


@lru_cache(maxsize=2048)
def _clock_characters(body):
    from dialogue.text_layout import base_characters
    return len(base_characters(body))


def _render_dialogue_pixmap(dialogue):
    """Render dialogue with the same renderer used by the running game."""

    global _DIALOGUE_RENDERER, _DIALOGUE_RENDERER_SURFACE

    try:
        import pygame
        from dialogue.text_renderer import TextRenderer, configure_story_text
        from core import config

        if not pygame.get_init():
            pygame.init()
        if not pygame.display.get_init():
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            pygame.display.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((1, 1), pygame.HIDDEN)

        surface_size = CLASSIC_SIZE if config.DIALOGUE_STYLE == "win95" else (VIRTUAL_WIDTH, VIRTUAL_HEIGHT)
        if (
            _DIALOGUE_RENDERER is None
            or _DIALOGUE_RENDERER_SURFACE is None
            or _DIALOGUE_RENDERER_SURFACE.get_size() != surface_size
        ):
            _DIALOGUE_RENDERER_SURFACE = pygame.Surface(
                surface_size, pygame.SRCALPHA
            )
            _DIALOGUE_RENDERER = TextRenderer(
                _DIALOGUE_RENDERER_SURFACE, debug=False
            )
            configure_story_text(_DIALOGUE_RENDERER)
        else:
            _DIALOGUE_RENDERER.screen = _DIALOGUE_RENDERER_SURFACE

        _DIALOGUE_RENDERER_SURFACE.fill((0, 0, 0, 0))
        renderer = _DIALOGUE_RENDERER
        renderer.set_event_datetime(dialogue.get("event_datetime"))
        if renderer.win95:
            # Every repaint is independent, including edits and backwards navigation.
            renderer.win95.break_before_next = True
            for speaker, body, female in dialogue.get("previous", ()):
                renderer.set_dialogue(body, speaker, monologue=True, force_female=female)
                renderer.skip_text()
                while renderer.advance_text_page():
                    renderer.skip_text()
        renderer.set_dialogue(
            str(dialogue.get("body") or ""),
            str(dialogue.get("speaker") or ""),
            force_female=bool(dialogue.get("force_female", False)),
            monologue=dialogue.get("monologue"),
        )
        renderer.skip_text()
        if renderer.win95:
            # A static preview may reuse a renderer, but never its elapsed time.
            hud = renderer.win95.hud
            hud.previous_chars = sum(
                _clock_characters(renderer.name_manager.substitute_variables(body))
                for body in dialogue.get("clock_history", ())
            )
            hud.reset_preview()
            renderer.render()
        else:
            renderer.render_paragraph()

        try:
            rgba_data = pygame.image.tobytes(_DIALOGUE_RENDERER_SURFACE, "RGBA")
        except AttributeError:
            rgba_data = pygame.image.tostring(_DIALOGUE_RENDERER_SURFACE, "RGBA")
        image = QImage(
            rgba_data,
            *surface_size,
            QImage.Format_RGBA8888,
        ).copy()
        page = renderer.win95
        placement = (page.solo, page.body_top, page.name_y) if page else None
        return QPixmap.fromImage(image), placement
    except Exception:
        logging.getLogger(__name__).exception("会話プレビューを描画できません")
        # Qt's editable fallback remains available if Pygame cannot create a
        # display surface in a restricted environment.
        return QPixmap(), None


class FixedDialogueTextItem(QGraphicsTextItem):
    """Editable dialogue part whose position and scale are immutable."""

    contents_changed = pyqtSignal(str, str)

    def __init__(self, role, text, font, color, position, parent=None):
        super().__init__(parent)
        self.role = role
        self.setFlag(QGraphicsItem.ItemIsMovable, False)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.setDefaultTextColor(color)
        self.setFont(font)
        self.setPlainText(text)
        self.document().contentsChanged.connect(self._emit_contents_changed)
        self.setPos(position)
        self._fixed_position = QPointF(position)
        self._fixed_scale = 1.0

    def set_game_position(self, x, y, size, scale):
        font = QFont(game_font_family())
        font.setPixelSize(round(size * scale))
        font.setLetterSpacing(QFont.AbsoluteSpacing, 2 * scale)
        self.setFont(font)
        self.document().setDocumentMargin(0)
        self._fixed_position = QPointF(x * scale, y * scale)
        self.setPos(self._fixed_position)

    def _emit_contents_changed(self):
        self.contents_changed.emit(self.role, self.toPlainText())

    def itemChange(self, change, value):
        fixed_position = getattr(self, "_fixed_position", None)
        if change == QGraphicsItem.ItemPositionChange and fixed_position is not None:
            return fixed_position
        if change == QGraphicsItem.ItemScaleChange:
            return getattr(self, "_fixed_scale", 1.0)
        return super().itemChange(change, value)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.textCursor().insertText(" ")
            event.accept()
            return
        super().keyPressEvent(event)


class DialogueGraphicsItem(QGraphicsItem):
    """Fixed-position dialogue object drawn at the game's text coordinates."""

    def __init__(self, dialogue, parent=None):
        super().__init__(parent)
        self.dialogue = dict(dialogue or {})
        self.setFlag(QGraphicsItem.ItemIsSelectable, False)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        # Position and scale are intentionally not editable.  The object is
        # still selectable so the existing speaker/body controls are obvious.
        self.setFlag(QGraphicsItem.ItemIsMovable, False)
        self.setData(0, "text")
        self.setData(1, TEXT_OBJECT_NAME)
        self.setData(2, "current")
        self.setData(3, dict(self.dialogue))

        self._name = str(self.dialogue.get("speaker") or "")
        self._font_name = QFont(game_font_family(), FONT_NAME_SIZE)
        self._font_text = QFont(game_font_family(), FONT_TEXT_SIZE)
        self._bounds = QRectF(
            max(0, NAME_START_X - 16),
            max(0, TEXT_START_Y - TEXT_LINE_SPACING - 56),
            VIRTUAL_WIDTH - max(0, NAME_START_X - 16) - 24,
            min(VIRTUAL_HEIGHT, TEXT_START_Y + TEXT_LINE_SPACING * TEXT_MAX_DISPLAY_LINES + 32)
            - max(0, TEXT_START_Y - TEXT_LINE_SPACING - 56),
        )
        self.setToolTip("text: 話者名・本文のみ編集（位置変更不可）")

        color = QColor(
            *(TEXT_COLOR_FEMALE if self.dialogue.get("force_female") else TEXT_COLOR)
        )
        self.speaker_item = FixedDialogueTextItem(
            "speaker",
            self._name,
            self._font_name,
            color,
            QPointF(NAME_START_X, NAME_START_Y - FONT_NAME_SIZE),
            self,
        )
        self.speaker_item.setData(0, "dialogue_part")
        self.speaker_item.setData(1, "speaker")
        self.speaker_item.setData(2, "current")
        self.speaker_item.setData(3, dict(self.dialogue))

        self.body_item = FixedDialogueTextItem(
            "body",
            str(self.dialogue.get("body") or ""),
            self._font_text,
            color,
            QPointF(TEXT_START_X, TEXT_START_Y - FONT_TEXT_SIZE),
            self,
        )
        self.body_item.setTextWidth(VIRTUAL_WIDTH - TEXT_START_X - 32)
        self.body_item.setData(0, "dialogue_part")
        self.body_item.setData(1, "body")
        self.body_item.setData(2, "current")
        self.body_item.setData(3, dict(self.dialogue))

        # The visible layer is rendered by the game's TextRenderer.  The
        # QGraphicsTextItems above remain the direct-edit layer.
        self._dialogue_pixmap_item = QGraphicsPixmapItem(self)
        self._dialogue_pixmap_item.setPos(0, 0)
        self._dialogue_pixmap_item.setZValue(-1)
        self._dialogue_pixmap_item.setAcceptedMouseButtons(Qt.NoButton)
        self._editor_color = color
        self._set_dialogue_pixmap(*_render_dialogue_pixmap(self.dialogue))

    def _set_dialogue_pixmap(self, pixmap, placement):
        self._dialogue_pixmap_item.setPixmap(pixmap)
        if placement:
            solo, top, name_y = placement
            scale = VIRTUAL_WIDTH / CLASSIC_SIZE[0]
            self._dialogue_pixmap_item.setScale(scale)
            self.speaker_item.setVisible(not solo and bool(self.dialogue.get("speaker")))
            # Geometry and font changes must not be interpreted as edits to the KS.
            with QSignalBlocker(self.speaker_item), QSignalBlocker(self.body_item):
                self.speaker_item.set_game_position(NAME_X, name_y, 18, scale)
                self.body_item.set_game_position(SOLO_X if solo else TEXT_X, top, 18 if solo else 20, scale)
                self.body_item.setTextWidth(560 * scale)
            self.prepareGeometryChange()
            self._bounds = self.body_item.mapRectToParent(self.body_item.boundingRect())
            if self.speaker_item.isVisible():
                self._bounds = self._bounds.united(self.speaker_item.mapRectToParent(self.speaker_item.boundingRect()))
        else:
            self._dialogue_pixmap_item.setScale(1)
            self.speaker_item.show()
        if pixmap.isNull():
            self.speaker_item.setDefaultTextColor(self._editor_color)
            self.body_item.setDefaultTextColor(self._editor_color)
        else:
            transparent = QColor(self._editor_color)
            transparent.setAlpha(0)
            self.speaker_item.setDefaultTextColor(transparent)
            self.body_item.setDefaultTextColor(transparent)

    def update_dialogue(self, dialogue):
        self.dialogue = dict(dialogue or {})
        self.setData(3, dict(self.dialogue))
        self.speaker_item.setData(3, dict(self.dialogue))
        self.body_item.setData(3, dict(self.dialogue))
        self._set_dialogue_pixmap(*_render_dialogue_pixmap(self.dialogue))

    def boundingRect(self):
        return self._bounds

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange:
            return QPointF(0, 0)
        if change == QGraphicsItem.ItemScaleChange:
            return 1.0
        return super().itemChange(change, value)

    def paint(self, painter, option, widget=None):
        # The child QGraphicsTextItems render and edit the dialogue.
        pass


class FitPixmapLabel(QLabel):
    """A preview label that always refits its source image to the current tab."""

    def __init__(self, text="", parent=None):
        self._source_pixmap = QPixmap()
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumSize(1, 1)

    def setText(self, text):
        self._source_pixmap = QPixmap()
        super().setText(text)

    def set_source_pixmap(self, pixmap):
        if isinstance(pixmap, QImage):
            self._source_pixmap = QPixmap.fromImage(pixmap)
        else:
            self._source_pixmap = QPixmap(pixmap) if pixmap is not None else QPixmap()
        if self._source_pixmap.isNull():
            super().setText("")
            return
        super().setText("")
        self._refit_pixmap()

    def set_image_path(self, image_path):
        self.set_source_pixmap(QPixmap(image_path))

    def _refit_pixmap(self):
        if self._source_pixmap.isNull():
            return
        target_size = self.contentsRect().size()
        if target_size.width() <= 0 or target_size.height() <= 0:
            return
        super().setPixmap(
            self._source_pixmap.scaled(
                target_size,
                Qt.KeepAspectRatio,
                Qt.FastTransformation,
            )
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refit_pixmap()

    def showEvent(self, event):
        super().showEvent(event)
        self._refit_pixmap()


def parse_step_action(text):
    """Parse the editor's one-line action representation.

    The return value intentionally matches ``StepEditorDialog._parse_action``:
    ``(tag, [(key, value), ...])``.  Keeping this helper outside the dialog
    lets the scene model and tests consume the same explicit action target.
    """

    text = (text or "").strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
    if not text:
        return "", []
    parts = text.split(None, 1)
    tag = parts[0].lower()
    params_text = parts[1] if len(parts) > 1 else ""
    params = [
        (match.group(1), match.group(2))
        for match in re.finditer(r'(\w+)\s*=\s*"([^"]*)"', params_text)
    ]
    return tag, params


_QIMAGE_CACHE = OrderedDict()
_QIMAGE_CACHE_LIMIT = 64
_QIMAGE_CACHE_MAX_BYTES = 128 * 1024 * 1024
_QIMAGE_CACHE_BYTES = 0


def _qimage_bytes(image):
    size_in_bytes = getattr(image, "sizeInBytes", None)
    if callable(size_in_bytes):
        return max(0, int(size_in_bytes()))
    byte_count = getattr(image, "byteCount", None)
    return max(0, int(byte_count())) if callable(byte_count) else 0


def _cache_qimage(cache_key, image):
    global _QIMAGE_CACHE_BYTES
    previous = _QIMAGE_CACHE.pop(cache_key, None)
    if previous is not None:
        _QIMAGE_CACHE_BYTES -= _qimage_bytes(previous)
    _QIMAGE_CACHE[cache_key] = image
    _QIMAGE_CACHE_BYTES += _qimage_bytes(image)
    _QIMAGE_CACHE.move_to_end(cache_key)
    while _QIMAGE_CACHE and (
        len(_QIMAGE_CACHE) > _QIMAGE_CACHE_LIMIT
        or _QIMAGE_CACHE_BYTES > _QIMAGE_CACHE_MAX_BYTES
    ):
        _old_key, old_image = _QIMAGE_CACHE.popitem(last=False)
        _QIMAGE_CACHE_BYTES -= _qimage_bytes(old_image)


def _resolve_asset_path(image_manager, image_type, image_key):
    """Resolve an editor asset with the same legacy matching as the runtime."""

    if not image_manager or not image_key:
        return ""
    paths = image_manager.image_paths.get(image_type, {})
    if image_key in paths:
        return paths[image_key]

    wanted = str(image_key).lower().replace(".webp", "").replace(".png", "")
    for candidate, path in paths.items():
        candidate_lower = candidate.lower()
        if wanted in candidate_lower or candidate_lower in wanted:
            return path

    if image_type == "torso":
        match = re.search(r"_T(\d+)", str(image_key), re.IGNORECASE)
        match = match or re.search(r"T(\d+)", str(image_key), re.IGNORECASE)
        if match:
            token = f"_t{match.group(1)}_"
            for candidate, path in paths.items():
                if token in candidate.lower():
                    return path
    return ""


def _image_cache_key(path):
    """Include cheap file metadata so replaced editor assets invalidate safely."""

    try:
        stat = os.stat(path)
    except OSError:
        return (path, None, None)
    return (path, stat.st_mtime_ns, stat.st_size)


def load_qimage(path):
    """Load an editor asset, with a Pygame fallback for Qt5 WebP gaps."""

    if not path or not os.path.exists(path):
        return QImage()
    cache_key = _image_cache_key(path)
    cached = _QIMAGE_CACHE.get(cache_key)
    if cached is not None:
        _QIMAGE_CACHE.move_to_end(cache_key)
        return cached

    image = QImage(path)
    if not image.isNull():
        image = image.convertToFormat(QImage.Format_ARGB32)
        _cache_qimage(cache_key, image)
        return image

    try:
        import pygame

        surface = pygame.image.load(path)
        try:
            rgba_data = pygame.image.tobytes(surface, "RGBA")
        except AttributeError:
            rgba_data = pygame.image.tostring(surface, "RGBA")
        width, height = surface.get_size()
        image = QImage(
            rgba_data, width, height, QImage.Format_RGBA8888
        ).copy()
        _cache_qimage(cache_key, image)
        return image
    except Exception:
        return QImage()


def _to_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


class StepSceneStateBuilder:
    """Replay spatial KS actions into serializable before/after scene states."""

    def __init__(self, image_manager=None, image_size_lookup=None, template_store=None):
        self.image_manager = image_manager
        self._image_size_lookup = image_size_lookup
        self._template_store = template_store or CharaPartTemplateStore(
            os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "editor_data",
                "chara_part_templates.json",
            )
        )
        self._template_revision_value = None
        self._size_cache = {}
        self._build_cache = OrderedDict()
        self._build_cache_limit = 48
        self._timeline_signature = ()
        self._timeline_states = []
        self._timeline_incremental_override = None

    def _template_revision(self):
        try:
            stat = os.stat(self._template_store.path)
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return None

    def _expand_chara_template(self, params):
        expanded = dict(params or {})
        name = str(expanded.get("name", "")).strip()
        template_name = str(expanded.get("template", "")).strip()
        if not name or not template_name:
            return expanded
        template = self._template_store.find(name, template_name)
        if not template:
            return expanded
        resolved = dict(template.get("parts", {}))
        resolved["blink"] = "true" if template.get("blink", True) else "false"
        resolved.update(expanded)
        return resolved

    def _asset_path(self, image_type, image_key):
        return _resolve_asset_path(self.image_manager, image_type, image_key)

    def _image_size(self, image_type, image_key):
        cache_key = (image_type, image_key)
        if cache_key in self._size_cache:
            return self._size_cache[cache_key]

        size = None
        if self._image_size_lookup:
            size = self._image_size_lookup(image_type, image_key)
        else:
            image = load_qimage(self._asset_path(image_type, image_key))
            if not image.isNull():
                size = (image.width(), image.height())
        if not size or size[0] <= 0 or size[1] <= 0:
            # A visible placeholder also gives legacy/incomplete tags a stable
            # location in the editor without claiming that an asset was found.
            size = (720, VIRTUAL_HEIGHT)
        self._size_cache[cache_key] = size
        return size

    @staticmethod
    def _empty_state():
        return {
            "background": None,
            "characters": {},
            "cg": None,
            # Dialogue belongs to the current step only; it is populated in
            # the finalized after-state and never carried into the next step's
            # spatial prefix.
            "text": None,
        }

    @staticmethod
    def _dialogue_state(dialogue):
        if not dialogue:
            return None
        speaker = str(dialogue.get("speaker") or "").strip()
        body = str(dialogue.get("body") or "").strip()
        if not speaker and not body and not dialogue.get("event_datetime"):
            return None
        return {
            **dialogue,
            "speaker": speaker,
            "body": body,
            "force_female": bool(dialogue.get("force_female", False)),
        }

    def _cg_image_size(self, storage):
        return self._image_size("cg", storage)

    def _cg_limits(self, storage, zoom):
        width, height = self._cg_image_size(storage)
        display_height = VIRTUAL_HEIGHT * max(float(zoom), 0.1)
        display_width = display_height * width / max(height, 1)
        return (
            max(0.0, (display_width - VIRTUAL_WIDTH) / 2),
            max(0.0, (display_height - VIRTUAL_HEIGHT) / 2),
        )

    def _cg_clamp_offset(self, storage, offset_x, offset_y, zoom):
        limit_x, limit_y = self._cg_limits(storage, zoom)
        return {
            "offset_x": max(-limit_x, min(limit_x, float(offset_x))),
            "offset_y": max(-limit_y, min(limit_y, float(offset_y))),
        }

    def _show_cg(self, params):
        storage = (params.get("storage") or "").strip()
        if not storage:
            return None
        return {
            "storage": storage,
            "offset_x": 0.0,
            "offset_y": 0.0,
            "zoom": 1.0,
        }

    def _shift_cg(self, cg, params):
        if not cg:
            return cg
        next_cg = dict(cg)
        storage = (params.get("storage") or next_cg.get("storage") or "").strip()
        if storage:
            next_cg["storage"] = storage
        zoom = _to_float(params.get("zoom"), next_cg.get("zoom", 1.0))
        zoom = max(0.1, min(4.0, zoom))
        offset_x = next_cg.get("offset_x", 0.0) + _to_float(params.get("left"), 0.0) * VIRTUAL_WIDTH
        offset_y = next_cg.get("offset_y", 0.0) + _to_float(params.get("top"), 0.0) * VIRTUAL_HEIGHT
        next_cg.update(self._cg_clamp_offset(storage, offset_x, offset_y, zoom))
        next_cg["zoom"] = zoom
        return next_cg

    def _display_size(self, character, torso=None, zoom=None):
        torso = torso if torso is not None else character.get("torso", "")
        zoom = zoom if zoom is not None else character.get("zoom", 1.0)
        width, height = self._image_size("torso", torso)
        base_scale = VIRTUAL_HEIGHT / max(height, 1)
        return width * base_scale * zoom, height * base_scale * zoom

    def _set_character_placement(self, character, center_x, center_y, zoom):
        character["zoom"] = zoom
        display_width, display_height = self._display_size(character, zoom=zoom)
        character["left"] = VIRTUAL_WIDTH * center_x - display_width / 2
        character["top"] = VIRTUAL_HEIGHT * center_y - display_height / 2
        character["x"] = center_x
        character["y"] = center_y

    def _update_character_center(self, character):
        display_width, display_height = self._display_size(character)
        character["x"] = (
            character.get("left", 0.0) + display_width / 2
        ) / VIRTUAL_WIDTH
        character["y"] = (
            character.get("top", 0.0) + display_height / 2
        ) / VIRTUAL_HEIGHT

    @staticmethod
    def _background_limits(zoom):
        if zoom >= 1.0:
            return (
                VIRTUAL_WIDTH * (zoom - 1.0) / 2,
                VIRTUAL_HEIGHT * (zoom - 1.0) / 2,
            )
        return (
            VIRTUAL_WIDTH * (1.0 - zoom) / 4,
            VIRTUAL_HEIGHT * (1.0 - zoom) / 4,
        )

    def _show_background(self, params):
        zoom = max(0.1, min(3.0, _to_float(params.get("bg_zoom"), 1.0)))
        center_x = max(0.0, min(1.0, _to_float(params.get("bg_x"), 0.5)))
        center_y = max(0.0, min(1.0, _to_float(params.get("bg_y"), 0.5)))
        _, limit_y = self._background_limits(zoom)
        return {
            "storage": params.get("storage", ""),
            "x": center_x,
            "y": center_y,
            "zoom": zoom,
            # bg_x is the normalized screen position of the image center,
            # independent of zoom: 0=left edge, .5=center, 1=right edge.
            "offset_x": VIRTUAL_WIDTH * (center_x - 0.5),
            "offset_y": (center_y - 0.5) * limit_y * 2,
        }

    def _move_background(self, background, params):
        if not background:
            return background
        next_background = dict(background)
        zoom = max(0.1, min(3.0, _to_float(params.get("bg_zoom"), 1.0)))
        relative_x = max(-0.3, min(0.3, _to_float(params.get("bg_left"), 0.0)))
        relative_y = max(-0.3, min(0.3, _to_float(params.get("bg_top"), 0.0)))
        limit_x, limit_y = self._background_limits(zoom)
        target_x = next_background.get("offset_x", 0.0) + relative_x * limit_x * 2
        target_y = next_background.get("offset_y", 0.0) + relative_y * limit_y * 2
        next_background["offset_x"] = max(-limit_x, min(limit_x, target_x))
        next_background["offset_y"] = max(-limit_y, min(limit_y, target_y))
        next_background["zoom"] = zoom
        return next_background

    def _apply_action(self, state, tag, params, changes=None):
        changes = changes if changes is not None else {}

        if tag in ("chara_show", "chara_shift"):
            params = self._expand_chara_template(params)

        if tag == "bg":
            background_params = {
                "storage": params.get("storage", ""),
                "bg_x": 0.5,
                "bg_y": 0.5,
                "bg_zoom": 1.0,
            }
            state["background"] = self._show_background(background_params)
            changes["background"] = "show"
            return

        if tag == "bg_show":
            state["background"] = self._show_background(params)
            changes["background"] = "show"
            return

        if tag == "bg_move":
            state["background"] = self._move_background(
                state.get("background"), params
            )
            changes["background"] = "move"
            return

        if tag == "cg_show":
            state["cg"] = self._show_cg(params)
            changes["cg"] = "show"
            return

        if tag == "cg_shift":
            state["cg"] = self._shift_cg(state.get("cg"), params)
            changes["cg"] = "shift"
            return

        if tag == "cg_hide":
            state["cg"] = None
            changes["cg"] = "hide"
            return

        if tag not in ("chara_show", "chara_shift", "chara_move", "chara_hide"):
            return

        name = (params.get("name") or "").strip()
        if not name:
            return

        characters = state["characters"]
        if tag == "chara_hide":
            characters.pop(name, None)
            changes[name] = "hide"
            return

        if tag == "chara_show":
            character = {
                "name": name,
                **{part: params.get(part, "") for part in CHARACTER_PARTS},
                "blink": params.get("blink", "true"),
            }
            character["torso"] = character.get("torso") or name
            self._set_character_placement(
                character,
                _to_float(params.get("x"), 0.5),
                _to_float(params.get("y"), 0.5),
                _to_float(params.get("size"), 1.0),
            )
            characters[name] = character
            changes[name] = "show"
            return

        character = characters.get(name)
        if character is None:
            character = {
                "name": name,
                **{part: "" for part in CHARACTER_PARTS},
                "torso": name,
                "blink": "true",
            }
            self._set_character_placement(character, 0.5, 0.5, 1.0)
            characters[name] = character

        if tag == "chara_move":
            character["left"] += _to_float(params.get("left"), 0.0) * VIRTUAL_WIDTH
            character["top"] += _to_float(params.get("top"), 0.0) * VIRTUAL_HEIGHT
            character["zoom"] = _to_float(params.get("zoom"), 1.0)
            self._update_character_center(character)
            changes[name] = "move"
            return

        # chara_shift keeps unspecified parts.  Position is only recomputed
        # when x/y/size is explicitly present, matching the runtime handler.
        old_display_width, old_display_height = self._display_size(character)
        current_center_x = (
            character.get("left", 0.0) + old_display_width / 2
        ) / VIRTUAL_WIDTH
        current_center_y = (
            character.get("top", 0.0) + old_display_height / 2
        ) / VIRTUAL_HEIGHT

        for part in CHARACTER_PARTS:
            if part in params:
                character[part] = params.get(part, "")
        if "blink" in params:
            character["blink"] = params.get("blink", "true")

        if any(key in params for key in ("x", "y", "size")):
            self._set_character_placement(
                character,
                _to_float(params.get("x"), current_center_x),
                _to_float(params.get("y"), current_center_y),
                _to_float(params.get("size"), character.get("zoom", 1.0)),
            )
        else:
            self._update_character_center(character)
        changes[name] = "shift"

    def _finalize_result(self, target, before, state, changes, dialogue=None):
        inherited_names = set(before["characters"])
        for name, character in state["characters"].items():
            change = changes.get(name)
            if change == "show" or name not in inherited_names:
                character["origin"] = "current"
            elif change:
                character["origin"] = "modified"
            else:
                character["origin"] = "inherited"

        background = state.get("background")
        if background:
            if changes.get("background"):
                background["origin"] = "current" if not before.get("background") else "modified"
            else:
                background["origin"] = "inherited"

        cg = state.get("cg")
        if cg:
            if changes.get("cg"):
                cg["origin"] = "current" if not before.get("cg") else "modified"
            else:
                cg["origin"] = "inherited"

        before["text"] = None
        state["text"] = self._dialogue_state(dialogue)
        return {
            "step_index": target,
            "before": before,
            "after": copy.deepcopy(state),
            "changes": changes,
        }

    def build_current_step(self, actions, step_index, dialogue=None):
        """Rebuild only the current step using the already-built prefix.

        The editor calls this while typing in the current action.  The prior
        steps cannot have changed, so replaying the whole timeline would only
        waste CPU and deep-copy time.
        """
        target = max(0, int(step_index or 0))
        if target > 0 and target - 1 >= len(self._timeline_states):
            return None

        before = (
            copy.deepcopy(self._timeline_states[target - 1])
            if target > 0
            else self._empty_state()
        )
        state = copy.deepcopy(before)
        changes = {}
        for action in tuple(actions or ()):
            tag, pairs = parse_step_action(action)
            self._apply_action(state, tag, dict(pairs), changes=changes)

        snapshot = copy.deepcopy(state)
        if len(self._timeline_states) == target:
            self._timeline_states.append(snapshot)
        elif target < len(self._timeline_states):
            self._timeline_states[target] = snapshot
        else:
            return None
        self._timeline_incremental_override = (target, tuple(actions or ()))

        return self._finalize_result(target, before, state, changes, dialogue)

    def build(self, action_steps, step_index, dialogue=None):
        """Return ``before`` and ``after`` states for a visible editor step."""

        template_revision = self._template_revision()
        if template_revision != self._template_revision_value:
            self._build_cache.clear()
            self._timeline_signature = ()
            self._timeline_states = []
            self._template_revision_value = template_revision

        action_steps = list(action_steps or [])
        target = max(0, min(int(step_index or 0), max(len(action_steps) - 1, 0)))
        timeline_signature = tuple(tuple(actions or ()) for actions in action_steps)
        incremental_override = self._timeline_incremental_override
        if incremental_override is not None:
            override_index, override_actions = incremental_override
            if (
                override_index >= len(timeline_signature)
                or timeline_signature[override_index] != override_actions
            ):
                self._timeline_signature = ()
                self._timeline_states = []
            self._timeline_incremental_override = None
        dialogue_signature = (
            str((dialogue or {}).get("speaker") or "").strip(),
            str((dialogue or {}).get("body") or "").strip(),
            bool(dialogue.get("force_female", False)),
            dialogue.get("monologue"), dialogue.get("previous"), dialogue.get("event_datetime"),
            dialogue.get("clock_history"),
        ) if dialogue else None
        cache_key = (target, timeline_signature, dialogue_signature)
        cached = self._build_cache.get(cache_key)
        if cached is not None:
            self._build_cache.move_to_end(cache_key)
            return cached

        # Preserve every unchanged prefix state.  Paging from N to N+1 then
        # applies only one step instead of reparsing and replaying steps 0..N.
        if timeline_signature != self._timeline_signature:
            common_prefix = 0
            for old_actions, new_actions in zip(
                self._timeline_signature, timeline_signature
            ):
                if old_actions != new_actions:
                    break
                common_prefix += 1
            self._timeline_states = self._timeline_states[:common_prefix]
            self._timeline_signature = timeline_signature

        while len(self._timeline_states) < target:
            prefix_index = len(self._timeline_states)
            state = (
                copy.deepcopy(self._timeline_states[-1])
                if self._timeline_states
                else self._empty_state()
            )
            for action in timeline_signature[prefix_index]:
                tag, pairs = parse_step_action(action)
                self._apply_action(state, tag, dict(pairs))
            self._timeline_states.append(copy.deepcopy(state))

        before = (
            copy.deepcopy(self._timeline_states[target - 1])
            if target > 0 and target - 1 < len(self._timeline_states)
            else self._empty_state()
        )
        state = copy.deepcopy(before)
        changes = {}
        current_actions = timeline_signature[target] if target < len(timeline_signature) else ()
        for action in current_actions or []:
            tag, pairs = parse_step_action(action)
            self._apply_action(state, tag, dict(pairs), changes=changes)

        if target < len(timeline_signature):
            if len(self._timeline_states) == target:
                self._timeline_states.append(copy.deepcopy(state))
            elif target < len(self._timeline_states):
                self._timeline_states[target] = copy.deepcopy(state)

        result = self._finalize_result(target, before, state, changes, dialogue)
        self._build_cache[cache_key] = result
        self._build_cache.move_to_end(cache_key)
        while len(self._build_cache) > self._build_cache_limit:
            self._build_cache.popitem(last=False)
        return result


class StepSceneCanvas(QGraphicsView):
    """4:3 object scene used by the step editor's interactive preview tab."""

    object_selected = pyqtSignal(str, str, str)
    object_moved = pyqtSignal(str, float, float, object)
    object_scaled = pyqtSignal(str, float, object)
    object_delete_requested = pyqtSignal(str, str, object)
    context_requested = pyqtSignal(str, str, str, object, object)
    step_navigation_requested = pyqtSignal(int)
    dialogue_changed = pyqtSignal(str, str)

    def __init__(self, image_manager=None, parent=None):
        super().__init__(parent)
        self._image_manager = image_manager
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._composite = Composite()
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setSceneRect(0, 0, VIRTUAL_WIDTH, VIRTUAL_HEIGHT)
        self.setMinimumSize(400, 300)
        self.setBackgroundBrush(QColor(18, 18, 18))
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self._scene.selectionChanged.connect(self._on_selection_changed)
        self._selected_key = None
        self._drag_item = None
        self._drag_start_pos = None
        self._drag_press_scene_pos = None
        self._drag_axis_lock = None
        self._resize_handles = []
        self._resize_item = None
        self._resize_start_zoom = None
        self._resize_start_item_scale = None
        self._resize_start_center = None
        self._resize_start_distance = None
        self._resize_current_zoom = None
        self._labels_by_key = {}
        self._dialogue_items = {}
        self._dialogue_visual_item = None
        self._dialogue_syncing = False
        self._character_pixmap_cache = OrderedDict()
        self._character_pixmap_cache_limit = 24
        self._cg_pixmap_cache = OrderedDict()
        self._cg_pixmap_cache_limit = 8
        self._background_pixmap_cache = OrderedDict()
        self._background_pixmap_cache_limit = 8
        self._pending_scale = None
        self._scale_commit_timer = QTimer(self)
        self._scale_commit_timer.setSingleShot(True)
        self._scale_commit_timer.setInterval(120)
        self._scale_commit_timer.timeout.connect(self.flush_pending_scale)

    def _asset_path(self, image_type, image_key):
        return _resolve_asset_path(self._image_manager, image_type, image_key)

    @staticmethod
    def _tag_item(item, object_type, object_name, origin, metadata=None):
        item.setData(0, object_type)
        item.setData(1, object_name)
        item.setData(2, origin)
        item.setData(3, metadata or {})
        item.setFlag(QGraphicsItem.ItemIsSelectable, True)
        item.setToolTip(f"{object_type}: {object_name}")

    def _compose_character(self, character):
        cache_key = tuple(
            (
                part,
                (character.get(part) or "").strip(),
                _image_cache_key(
                    self._asset_path(part, (character.get(part) or "").strip())
                ),
            )
            for part in CHARACTER_PARTS
        )
        cached = self._character_pixmap_cache.get(cache_key)
        if cached is not None:
            self._character_pixmap_cache.move_to_end(cache_key)
            return cached

        result = None
        painter = None
        for part in CHARACTER_PARTS:
            file_id = (character.get(part) or "").strip()
            if not file_id:
                continue
            image = load_qimage(self._asset_path(part, file_id))
            if image.isNull():
                continue
            if result is None:
                result = QImage(image.size(), QImage.Format_ARGB32)
                result.fill(0)
                painter = QPainter(result)
                painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            painter.drawImage(0, 0, image)
        if painter is not None:
            painter.end()
        pixmap = QPixmap.fromImage(result) if result is not None else QPixmap()
        self._character_pixmap_cache[cache_key] = pixmap
        self._character_pixmap_cache.move_to_end(cache_key)
        while len(self._character_pixmap_cache) > self._character_pixmap_cache_limit:
            self._character_pixmap_cache.popitem(last=False)
        return pixmap

    def _add_background(self, background):
        storage = (background.get("storage") or "").strip()
        path = self._asset_path("bg", storage)
        cache_key = (storage, _image_cache_key(path))
        pixmap = self._background_pixmap_cache.get(cache_key)
        if pixmap is None:
            image = load_qimage(path)
            if image.isNull():
                return
            display_width, display_height = get_background_display_size(
                image.width(), image.height()
            )
            pixmap = QPixmap.fromImage(image).scaled(
                display_width,
                display_height,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            self._background_pixmap_cache[cache_key] = pixmap
            self._background_pixmap_cache.move_to_end(cache_key)
            while len(self._background_pixmap_cache) > self._background_pixmap_cache_limit:
                self._background_pixmap_cache.popitem(last=False)
        else:
            self._background_pixmap_cache.move_to_end(cache_key)
        item = QGraphicsPixmapItem(pixmap)
        zoom = background.get("zoom", 1.0)
        item.setScale(zoom)
        item.setPos(
            VIRTUAL_WIDTH / 2 - pixmap.width() * zoom / 2 + background.get("offset_x", 0.0),
            VIRTUAL_HEIGHT / 2 - pixmap.height() * zoom / 2 + background.get("offset_y", 0.0),
        )
        item.setZValue(0)
        self._tag_item(
            item,
            "background",
            storage,
            background.get("origin", "inherited"),
            background,
        )
        self._scene.addItem(item)

    def _add_cg(self, cg):
        storage = (cg.get("storage") or "").strip()
        path = self._asset_path("cg", storage)
        image = load_qimage(path)
        if image.isNull():
            return
        zoom = max(0.1, _to_float(cg.get("zoom"), 1.0))
        height = max(1, round(VIRTUAL_HEIGHT * zoom))
        width = max(1, round(image.width() * height / max(image.height(), 1)))
        cache_key = (storage, _image_cache_key(path), width, height)
        pixmap = self._cg_pixmap_cache.get(cache_key)
        if pixmap is None:
            pixmap = QPixmap.fromImage(
                image.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            )
            self._cg_pixmap_cache[cache_key] = pixmap
            self._cg_pixmap_cache.move_to_end(cache_key)
            while len(self._cg_pixmap_cache) > self._cg_pixmap_cache_limit:
                self._cg_pixmap_cache.popitem(last=False)
        else:
            self._cg_pixmap_cache.move_to_end(cache_key)
        item = QGraphicsPixmapItem(pixmap)
        item.setPos(
            VIRTUAL_WIDTH / 2 - width / 2 + float(cg.get("offset_x", 0.0)),
            VIRTUAL_HEIGHT / 2 - height / 2 + float(cg.get("offset_y", 0.0)),
        )
        item.setZValue(5)
        item.setFlag(QGraphicsItem.ItemIsMovable, True)
        metadata = dict(cg)
        metadata["object_type"] = "cg"
        self._tag_item(item, "cg", storage, cg.get("origin", "inherited"), metadata)
        self._scene.addItem(item)
        label = QGraphicsSimpleTextItem(f"CG {storage}")
        label.setBrush(QColor(255, 255, 255))
        label.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        label.setAcceptedMouseButtons(Qt.NoButton)
        label.setPos(item.pos().x() + 8, max(0, item.pos().y() + 8))
        label.setZValue(100)
        self._scene.addItem(label)
        self._labels_by_key[("cg", storage)] = label

    def _add_character(self, character, z_value):
        name = character.get("name", "")
        origin = character.get("origin", "inherited")
        pixmap = self._compose_character(character)
        if not pixmap.isNull():
            item = QGraphicsPixmapItem(pixmap)
            scale = VIRTUAL_HEIGHT / max(pixmap.height(), 1) * character.get("zoom", 1.0)
            item.setScale(scale)
        else:
            item = QGraphicsRectItem(0, 0, 720, VIRTUAL_HEIGHT)
            item.setBrush(QColor(80, 80, 90, 120))
            item.setPen(QPen(QColor(220, 180, 80), 4, Qt.DashLine))
        item.setPos(character.get("left", 0.0), character.get("top", 0.0))
        item.setZValue(z_value)
        self._tag_item(item, "character", name, origin, character)
        item.setFlag(QGraphicsItem.ItemIsMovable, True)
        self._scene.addItem(item)

        # Labels stay at screen scale instead of inheriting the large source
        # image scale used by character sprites.
        origin_label = {
            "current": "このstepで表示",
            "modified": "このstepで変更",
            "inherited": "引き継ぎ",
        }.get(origin, origin)
        label = QGraphicsSimpleTextItem(f"{name}  [{origin_label}]")
        label.setBrush(QColor(255, 255, 255))
        label.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        label.setAcceptedMouseButtons(Qt.NoButton)
        label.setPos(character.get("left", 0.0) + 8, max(0, character.get("top", 0.0) + 8))
        label.setZValue(100 + z_value)
        self._scene.addItem(label)
        self._labels_by_key[("character", name)] = label

    def _add_text(self, dialogue):
        item = DialogueGraphicsItem(dialogue)
        item.setZValue(200)
        self._dialogue_visual_item = item
        self._dialogue_items = {
            "speaker": item.speaker_item,
            "body": item.body_item,
        }
        item.speaker_item.contents_changed.connect(self._on_dialogue_part_changed)
        item.body_item.contents_changed.connect(self._on_dialogue_part_changed)
        self._scene.addItem(item)

    def _on_dialogue_part_changed(self, role, _value):
        if self._dialogue_syncing or not self._dialogue_items:
            return
        speaker = self._dialogue_items["speaker"].toPlainText().strip()
        body = self._dialogue_items["body"].toPlainText().replace("\n", " ").strip()
        if self._dialogue_visual_item is not None:
            self._dialogue_visual_item.update_dialogue(
                {**self._dialogue_visual_item.dialogue, "speaker": speaker, "body": body}
            )
        self.dialogue_changed.emit(speaker, body)

    def set_scene_state(self, state):
        selected_key = self._selected_key
        previous_scene_signals = self._scene.blockSignals(True)
        self._scene.clear()
        self._labels_by_key = {}
        self._dialogue_items = {}
        self._dialogue_visual_item = None
        self._drag_item = None
        self._drag_start_pos = None
        self._drag_press_scene_pos = None
        self._drag_axis_lock = None
        self._resize_handles = []
        self._resize_item = None
        self._scene.setSceneRect(0, 0, VIRTUAL_WIDTH, VIRTUAL_HEIGHT)
        border = self._scene.addRect(
            0,
            0,
            VIRTUAL_WIDTH,
            VIRTUAL_HEIGHT,
            QPen(QColor(90, 90, 90), 2),
            QColor(0, 0, 0),
        )
        border.setZValue(-100)

        state = state or {}
        background = state.get("background")
        if background:
            self._add_background(background)

        cg = state.get("cg")
        if cg:
            self._add_cg(cg)
        else:
            for index, character in enumerate(state.get("characters", {}).values()):
                self._add_character(character, 10 + index)

        dialogue = state.get("text")
        if dialogue:
            self._add_text(dialogue)

        if not background and not state.get("characters") and not cg and not dialogue:
            empty = self._scene.addText("このstepまでに表示されるオブジェクトはありません")
            empty.setDefaultTextColor(QColor(170, 170, 170))
            empty.setPos(VIRTUAL_WIDTH / 2 - 250, VIRTUAL_HEIGHT / 2 - 20)

        if selected_key:
            for item in self._scene.items():
                if (item.data(0), item.data(1)) == selected_key:
                    item.setSelected(True)
                    break
        self._scene.blockSignals(previous_scene_signals)
        self.fit_stage()

    def _clear_resize_handles(self):
        for handle in self._resize_handles:
            if handle.scene() is self._scene:
                self._scene.removeItem(handle)
        self._resize_handles = []

    def _update_resize_handles(self):
        self._clear_resize_handles()
        selected = next(
            (
                item
                for item in self._scene.selectedItems()
                if item.data(0) == "character"
            ),
            None,
        )
        if selected is None:
            return
        rect = selected.sceneBoundingRect()
        corners = {
            "top_left": rect.topLeft(),
            "top_right": rect.topRight(),
            "bottom_left": rect.bottomLeft(),
            "bottom_right": rect.bottomRight(),
        }
        for corner, position in corners.items():
            handle = QGraphicsRectItem(-7, -7, 14, 14)
            handle.setBrush(QColor(255, 255, 255))
            handle.setPen(QPen(QColor(10, 36, 106), 2))
            handle.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            handle.setData(0, "resize_handle")
            handle.setData(1, str(selected.data(1) or ""))
            handle.setData(4, corner)
            handle.setPos(position)
            handle.setZValue(250)
            self._scene.addItem(handle)
            self._resize_handles.append(handle)

    def _resize_handle_at(self, viewport_pos):
        return next(
            (item for item in self.items(viewport_pos) if item.data(0) == "resize_handle"),
            None,
        )

    def _character_item_by_name(self, name):
        return next(
            (
                item
                for item in self._scene.items()
                if item.data(0) == "character" and str(item.data(1) or "") == name
            ),
            None,
        )

    def fit_stage(self):
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def paintEvent(self, event):
        # Keep the scene interactive, but mix all visible layers at game resolution.
        frame = QImage(*CLASSIC_SIZE, QImage.Format_RGB32)
        frame.fill(self.backgroundBrush().color())
        painter = QPainter(frame)
        painter.setRenderHints(self.renderHints())
        self._scene.render(painter, QRectF(frame.rect()), self.sceneRect())
        painter.end()
        pixels = frame.bits()
        pixels.setsize(frame.byteCount())
        self._composite.apply_bgrx(pixels)

        painter = QPainter(self.viewport())
        painter.fillRect(self.viewport().rect(), self.backgroundBrush())
        painter.setWorldTransform(self.viewportTransform())
        painter.drawImage(self.sceneRect(), frame)
        self.drawForeground(painter, self.sceneRect())
        painter.end()

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        # The stage edge must remain visible when a zoomed BG covers the
        # original scene rectangle. Cosmetic pens keep it legible at any fit.
        stage = QRectF(1, 1, VIRTUAL_WIDTH - 2, VIRTUAL_HEIGHT - 2)
        painter.save()
        for color, width in ((QColor(0, 0, 0), 5), (QColor(255, 255, 255), 2)):
            pen = QPen(color, width)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(stage)
        painter.restore()

    def flush_pending_scale(self):
        """Commit only the last value from a burst of wheel input."""
        self._scale_commit_timer.stop()
        pending = self._pending_scale
        self._pending_scale = None
        if pending is not None:
            self.object_scaled.emit(*pending)

    def discard_pending_scale(self):
        self._scale_commit_timer.stop()
        self._pending_scale = None

    def mark_object_modified(self, object_type, name, metadata_updates=None):
        """Update origin metadata for a character or CG scene object."""
        for item in self._scene.items():
            if item.data(0) != object_type or item.data(1) != name:
                continue
            item.setData(2, "modified")
            metadata = dict(item.data(3) or {})
            metadata["origin"] = "modified"
            metadata.update(metadata_updates or {})
            item.setData(3, metadata)
            label = self._labels_by_key.get((object_type, name))
            if label is not None:
                label.setText(f"{name}  [modified]")
            return

    def mark_character_modified(self, name, metadata_updates=None):
        """Update origin metadata without rebuilding all character layers."""
        for item in self._scene.items():
            if item.data(0) != "character" or item.data(1) != name:
                continue
            item.setData(2, "modified")
            metadata = dict(item.data(3) or {})
            metadata["origin"] = "modified"
            metadata.update(metadata_updates or {})
            item.setData(3, metadata)
            label = self._labels_by_key.get(("character", name))
            if label is not None:
                label.setText(f"{name}  [このstepで変更]")
            return

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_stage()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ShiftModifier:
            item = self._editable_item_at(event.pos())
            if item is None:
                item = next(
                    (
                        selected
                        for selected in self._scene.selectedItems()
                        if selected.data(0) in ("character", "cg")
                    ),
                    None,
                )
            if item is not None and event.angleDelta().y():
                metadata = dict(item.data(3) or {})
                current_zoom = float(metadata.get("zoom", 1.0))
                wheel_steps = event.angleDelta().y() / 120.0
                zoom_limit = 4.0 if item.data(0) == "cg" else 5.0
                new_zoom = max(0.1, min(zoom_limit, current_zoom * (1.08 ** wheel_steps)))
                if current_zoom > 0:
                    item.setScale(item.scale() * new_zoom / current_zoom)
                metadata["zoom"] = new_zoom
                item.setData(3, metadata)
                self._update_resize_handles()
                self._pending_scale = (
                    str(item.data(1) or ""),
                    float(new_zoom),
                    metadata,
                )
                self._scale_commit_timer.start()
                event.accept()
                return
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        """Nudge a selected character, or page steps when the stage is empty."""

        key = event.key()
        modifiers = event.modifiers()
        allowed_modifiers = Qt.ShiftModifier | Qt.KeypadModifier
        if key in (Qt.Key_Delete, Qt.Key_Backspace) and modifiers == Qt.NoModifier:
            selected_object = next(
                (
                    item
                    for item in self._scene.selectedItems()
                    if item.data(0) in ("character", "cg")
                ),
                None,
            )
            if selected_object is not None:
                self.flush_pending_scale()
                self.object_delete_requested.emit(
                    str(selected_object.data(0) or ""),
                    str(selected_object.data(1) or ""),
                    dict(selected_object.data(3) or {}),
                )
                event.accept()
                return
        if key not in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            super().keyPressEvent(event)
            return
        if modifiers & ~allowed_modifiers:
            super().keyPressEvent(event)
            return

        selected_character = next(
            (
                item
                for item in self._scene.selectedItems()
                if item.data(0) in ("character", "cg")
            ),
            None,
        )
        if selected_character is not None:
            amount = 10.0 if modifiers & Qt.ShiftModifier else 1.0
            delta_x = -amount if key == Qt.Key_Left else amount if key == Qt.Key_Right else 0.0
            delta_y = -amount if key == Qt.Key_Up else amount if key == Qt.Key_Down else 0.0
            selected_character.moveBy(delta_x, delta_y)
            key_tuple = (str(selected_character.data(0) or ""), str(selected_character.data(1) or ""))
            label = self._labels_by_key.get(key_tuple)
            if label is not None:
                label.setPos(
                    selected_character.pos().x() + 8,
                    max(0, selected_character.pos().y() + 8),
                )
            self.object_moved.emit(
                key_tuple[1],
                delta_x,
                delta_y,
                dict(selected_character.data(3) or {}),
            )
            event.accept()
            return

        if not self._scene.selectedItems() and key in (Qt.Key_Left, Qt.Key_Right):
            self.step_navigation_requested.emit(-1 if key == Qt.Key_Left else 1)
            event.accept()
            return

        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        self.flush_pending_scale()
        if any(item.data(0) in ("text", "dialogue_part") for item in self.items(event.pos())):
            # Dialogue has no spatial/context actions.  In particular, do not
            # let a right-click on it fall through to the stage action menu.
            event.accept()
            return
        # Backgrounds normally fill the entire stage, so ordinary right-click
        # treats every non-character point as stage space.  Background editing
        # remains an explicit entry in the stage menu instead of stealing the
        # empty-space menu everywhere.
        item = self._editable_item_at(event.pos())
        if item is not None:
            self._scene.clearSelection()
            item.setSelected(True)
            self.context_requested.emit(
                str(item.data(0) or "stage"),
                str(item.data(1) or ""),
                str(item.data(2) or ""),
                event.globalPos(),
                dict(item.data(3) or {}),
            )
        else:
            self.context_requested.emit("stage", "", "", event.globalPos(), {})
        event.accept()

    def _character_item_at(self, viewport_pos):
        for item in self.items(viewport_pos):
            if item.data(0) == "character":
                return item
        return None

    def _editable_item_at(self, viewport_pos):
        for item in self.items(viewport_pos):
            if item.data(0) in ("character", "cg"):
                return item
        return None

    def _sync_dragged_label(self):
        if self._drag_item is None:
            return
        self._sync_dragged_label_for_item(self._drag_item)

    def _sync_dragged_label_for_item(self, item):
        key = (str(item.data(0) or ""), str(item.data(1) or ""))
        label = self._labels_by_key.get(key)
        if label is not None:
            label.setPos(
                item.pos().x() + 8,
                max(0, item.pos().y() + 8),
            )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self._resize_handle_at(event.pos())
            if handle is not None:
                item = self._character_item_by_name(str(handle.data(1) or ""))
                if item is not None:
                    metadata = dict(item.data(3) or {})
                    center = item.sceneBoundingRect().center()
                    press_pos = self.mapToScene(event.pos())
                    distance = ((press_pos.x() - center.x()) ** 2 + (press_pos.y() - center.y()) ** 2) ** 0.5
                    self._resize_item = item
                    self._resize_start_zoom = float(metadata.get("zoom", 1.0))
                    self._resize_start_item_scale = float(item.scale())
                    self._resize_start_center = center
                    self._resize_start_distance = max(distance, 0.001)
                    self._resize_current_zoom = self._resize_start_zoom
                    event.accept()
                    return
            item = self._editable_item_at(event.pos())
            if item is not None:
                self._drag_item = item
                self._drag_start_pos = item.pos()
                self._drag_press_scene_pos = self.mapToScene(event.pos())
                self._drag_axis_lock = None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._resize_item is not None and event.buttons() & Qt.LeftButton:
            scene_pos = self.mapToScene(event.pos())
            center = self._resize_start_center
            distance = ((scene_pos.x() - center.x()) ** 2 + (scene_pos.y() - center.y()) ** 2) ** 0.5
            factor = max(0.01, distance / self._resize_start_distance)
            new_zoom = max(0.1, min(5.0, self._resize_start_zoom * factor))
            self._resize_item.setScale(
                self._resize_start_item_scale * new_zoom / self._resize_start_zoom
            )
            shifted_center = self._resize_item.sceneBoundingRect().center()
            self._resize_item.moveBy(
                center.x() - shifted_center.x(),
                center.y() - shifted_center.y(),
            )
            metadata = dict(self._resize_item.data(3) or {})
            metadata["zoom"] = new_zoom
            self._resize_item.setData(3, metadata)
            self._resize_current_zoom = new_zoom
            self._sync_dragged_label_for_item(self._resize_item)
            self._update_resize_handles()
            event.accept()
            return
        if (
            self._drag_item is not None
            and self._drag_start_pos is not None
            and self._drag_press_scene_pos is not None
            and event.buttons() & Qt.LeftButton
        ):
            scene_delta = self.mapToScene(event.pos()) - self._drag_press_scene_pos
            if event.modifiers() & Qt.ShiftModifier:
                if self._drag_axis_lock is None:
                    if abs(scene_delta.x()) >= abs(scene_delta.y()):
                        self._drag_axis_lock = "x"
                    else:
                        self._drag_axis_lock = "y"
                if self._drag_axis_lock == "x":
                    scene_delta.setY(0.0)
                else:
                    scene_delta.setX(0.0)
            self._drag_item.setPos(self._drag_start_pos + scene_delta)
            self._sync_dragged_label()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._resize_item is not None and event.button() == Qt.LeftButton:
            item = self._resize_item
            new_zoom = float(self._resize_current_zoom or self._resize_start_zoom or 1.0)
            old_zoom = float(self._resize_start_zoom or new_zoom)
            self._resize_item = None
            self._resize_start_zoom = None
            self._resize_start_item_scale = None
            self._resize_start_center = None
            self._resize_start_distance = None
            self._resize_current_zoom = None
            self._update_resize_handles()
            if abs(new_zoom - old_zoom) >= 0.0001:
                self.object_scaled.emit(
                    str(item.data(1) or ""),
                    new_zoom,
                    dict(item.data(3) or {}),
                )
            event.accept()
            return
        super().mouseReleaseEvent(event)
        item = self._drag_item
        start_pos = self._drag_start_pos
        self._sync_dragged_label()
        self._drag_item = None
        self._drag_start_pos = None
        self._drag_press_scene_pos = None
        self._drag_axis_lock = None
        if item is None or start_pos is None or event.button() != Qt.LeftButton:
            return
        delta = item.pos() - start_pos
        if abs(delta.x()) < 0.01 and abs(delta.y()) < 0.01:
            return
        self.object_moved.emit(
            str(item.data(1) or ""),
            float(delta.x()),
            float(delta.y()),
            dict(item.data(3) or {}),
        )

    def _on_selection_changed(self):
        selected = [item for item in self._scene.selectedItems() if item.data(0)]
        if not selected:
            self._selected_key = None
            self._clear_resize_handles()
            self.object_selected.emit("", "", "")
            return
        item = selected[0]
        raw_type = str(item.data(0) or "")
        raw_name = str(item.data(1) or "")
        object_type = "text" if raw_type == "dialogue_part" else raw_type
        object_name = raw_name
        origin = str(item.data(2) or "")
        self._selected_key = (raw_type, raw_name)
        if raw_type == "dialogue_part":
            item.setFocus()
        self._update_resize_handles()
        self.object_selected.emit(object_type, object_name, origin)
