import json
import os
from typing import Any, Dict, List, Optional

from .ir_model import (
    ON_ADVANCE_COMPLETE,
    ON_ADVANCE_BLOCK,
    make_action,
    make_animation,
    make_step,
    make_text,
)


# These commands are scene setup, not user-facing beats.  Keep a leading
# background/movie/rain/haze bundle in one initial IR step so the first
# rendered frame already contains the complete rainy-scene treatment.
_LEADING_SCENE_SETUP_ACTIONS = frozenset({
    "bg_show",
    "movie_show",
    "rain_sound",
    "haze_show",
})


def build_ir_from_normalized(dialogue_data: List[Any]) -> Dict[str, Any]:
    steps: List[Dict[str, Any]] = []
    source_to_step: Dict[int, int] = {}
    if not dialogue_data:
        return {"steps": steps, "source_to_step": source_to_step}

    pending_actions: List[Dict[str, Any]] = []
    pending_sources: List[int] = []
    last_expressions: Dict[str, Dict[str, str]] = {}
    step_counter = 1
    leading_scene_setup = True

    def emit_step(
        *,
        text: Optional[Dict[str, Any]] = None,
        actions: Optional[List[Dict[str, Any]]] = None,
        source_index: Optional[int] = None,
        source_indices: Optional[List[int]] = None,
        standalone: bool = False,
    ) -> None:
        nonlocal step_counter
        step_id = f"step_{step_counter:04d}"
        step = make_step(
            step_id=step_id,
            text=text,
            actions=actions,
            source_index=source_index,
        )
        if standalone:
            step["standalone"] = True
        steps.append(step)
        step_pos = len(steps) - 1
        indices = []
        if source_indices:
            indices.extend(source_indices)
        if source_index is not None:
            indices.append(source_index)
        for idx in indices:
            source_to_step[idx] = step_pos
        step_counter += 1

    for source_index, entry in enumerate(dialogue_data):
        if isinstance(entry, dict):
            action_type = entry.get("type", "unknown")
            if action_type == "standalone_step":
                leading_scene_setup = False
                if pending_actions:
                    emit_step(
                        actions=pending_actions,
                        source_index=pending_sources[-1],
                        source_indices=pending_sources,
                        standalone=True,
                    )
                    pending_actions = []
                    pending_sources = []
                continue
            target = entry.get("name") if action_type == "chara_shift" else None
            params = entry
            if action_type == "chara_shift":
                params = _normalize_chara_shift_params(entry)
            if action_type in ("cg_show", "cg_shift", "cg_hide"):
                params = _normalize_cg_params(entry)
            if action_type in ("movie_show", "movie_hide"):
                params = _normalize_movie_params(entry)
            if action_type in ("rain_sound", "rain_sound_stop"):
                params = _normalize_rain_params(entry)
            if action_type in ("haze_show", "haze_hide"):
                params = _normalize_haze_params(entry)
            if action_type in ("chara_shift", "chara_show", "chara_hide", "cg_show", "cg_shift", "cg_hide", "movie_show", "movie_hide", "rain_sound", "rain_sound_stop", "haze_show", "haze_hide", "character", "if_start", "if_end", "flag_set", "event_unlock", "event_control"):
                action = make_action(
                    action=action_type,
                    target=target,
                    params=params,
                    animation=(
                        make_animation(on_advance=ON_ADVANCE_BLOCK)
                        if action_type in (
                            "chara_shift", "chara_show", "cg_show", "cg_shift",
                            "cg_hide", "movie_show", "movie_hide",
                        )
                        else None
                    ),
                )
                if leading_scene_setup and action_type in _LEADING_SCENE_SETUP_ACTIONS:
                    pending_actions.append(action)
                    pending_sources.append(source_index)
                    continue
                if pending_actions:
                    emit_step(
                        actions=pending_actions,
                        source_index=pending_sources[-1],
                        source_indices=pending_sources,
                    )
                    pending_actions = []
                    pending_sources = []
                emit_step(
                    actions=[action],
                    source_index=source_index,
                    source_indices=[source_index],
                )
                leading_scene_setup = False
                if action_type in ("chara_shift", "chara_show") and target:
                    _update_last_expressions(last_expressions, target, params)
            else:
                leading_scene_setup = False
                animation = None
                if action_type == "chara_shift":
                    animation = make_animation(on_advance=ON_ADVANCE_BLOCK)
                pending_actions.append(
                    make_action(action=action_type, target=target, params=params, animation=animation)
                )
                pending_sources.append(source_index)
                if action_type == "chara_shift" and target:
                    _update_last_expressions(last_expressions, target, params)
            continue

        if not isinstance(entry, list) or len(entry) < 7:
            continue

        text_or_cmd = entry[6]
        if isinstance(text_or_cmd, str) and text_or_cmd.startswith("_"):
            action = _action_from_command(entry, text_or_cmd)
            if not action:
                continue
            action_type = action.get("action")
            if action_type not in _LEADING_SCENE_SETUP_ACTIONS:
                leading_scene_setup = False
            if action_type in ("chara_show", "chara_shift"):
                target = action.get("target") or entry[1]
                params = action.get("params") or {}
                if target:
                    _update_last_expressions(last_expressions, target, params)
            if action_type in ("scroll_stop", "choice"):
                combined_actions = pending_actions + [action]
                combined_sources = pending_sources + [source_index]
                emit_step(
                    actions=combined_actions,
                    source_index=source_index,
                    source_indices=combined_sources,
                )
                pending_actions = []
                pending_sources = []
            else:
                pending_actions.append(action)
                pending_sources.append(source_index)
            continue

        speaker = entry[10] if len(entry) > 10 and entry[10] else entry[1]
        leading_scene_setup = False
        text = make_text(
            speaker=speaker or "",
            body=text_or_cmd or "",
            scroll=bool(entry[11]) if len(entry) > 11 else False,
            force_female=bool(entry[12]) if len(entry) > 12 else False,
            monologue=entry[13].get("monologue") if len(entry) > 13 and isinstance(entry[13], dict) else None,
        )
        shift_action = _action_for_expression(entry, last_expressions)
        combined_actions = list(pending_actions)
        if shift_action:
            shift_target = shift_action.get("target")
            has_pending_shift = any(
                act.get("action") == "chara_shift" and act.get("target") == shift_target
                for act in pending_actions
            )
            if not has_pending_shift:
                shift_action["animation"] = make_animation(on_advance=ON_ADVANCE_BLOCK)
                combined_actions.append(shift_action)
        combined_sources = pending_sources + [source_index]
        emit_step(
            text=text,
            actions=combined_actions if combined_actions else None,
            source_index=source_index,
            source_indices=combined_sources,
        )
        pending_actions = []
        pending_sources = []

    if pending_actions:
        emit_step(
            actions=pending_actions,
            source_index=pending_sources[-1],
            source_indices=pending_sources,
        )

    return {"steps": steps, "source_to_step": source_to_step}


def _update_last_expressions(
    last_expressions: Dict[str, Dict[str, str]],
    target: str,
    params: Dict[str, Any],
) -> None:
    if not target:
        return
    record = last_expressions.setdefault(target, {})
    for key in ("eye", "mouth", "brow", "cheek", "effect", "accessory"):
        if key in params and params.get(key) is not None:
            record[key] = params.get(key) or ""

def _action_for_expression(
    entry: List[Any],
    last_expressions: Dict[str, Dict[str, str]],
) -> Optional[Dict[str, Any]]:
    if len(entry) < 6:
        return None
    target = entry[10] if len(entry) > 10 and entry[10] else entry[1]
    if not target:
        return None
    incoming: Dict[str, str] = {}
    for key, value in (
        ("eye", entry[2]),
        ("mouth", entry[3]),
        ("brow", entry[4]),
        ("cheek", entry[5] if len(entry) > 5 else ""),
    ):
        if value is not None:
            incoming[key] = value or ""
    if len(entry) > 13 and isinstance(entry[13], dict):
        extra = entry[13]
        for key in ("effect", "accessory"):
            if key in extra and extra.get(key) is not None:
                incoming[key] = extra[key] or ""
    if not incoming:
        return None
    previous = last_expressions.get(target, {})
    params: Dict[str, Any] = {}
    for key, value in incoming.items():
        # An unset part is already empty. Emitting an empty shift for a
        # dialogue-only speaker would activate them as a character, allowing
        # names such as A/C to resolve to unrelated torso images.
        if previous.get(key, "") != value:
            params[key] = value
    if not params:
        return None
    _update_last_expressions(last_expressions, target, params)
    return make_action(action="chara_shift", target=target, params=params)

def _normalize_chara_shift_params(entry: Dict[str, Any]) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    for key in ("torso", "eye", "mouth", "brow", "cheek", "effect", "accessory", "x", "y", "size", "fade", "move", "time"):
        if key in entry and entry.get(key) is not None:
            params[key] = entry.get(key)
    for key in ("x", "y", "size", "fade", "time"):
        if key in params and params[key] is not None:
            params[key] = _to_float(params[key], params[key])
    # An expression shift without an explicit effect means the transient
    # effect layer is cleared.  Keep this distinction in the IR so runtime and
    # editor previews do not accidentally retain a stale overlay.
    if "eye" in entry and "effect" not in params:
        params["effect"] = ""
    return params


def _normalize_cg_params(entry: Dict[str, Any]) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    for key in ("storage", "left", "top", "zoom", "time", "fade"):
        if key in entry and entry.get(key) is not None:
            params[key] = entry.get(key)
    for key in ("left", "top", "zoom", "time", "fade"):
        if key in params:
            params[key] = _to_float(params[key], params[key])
    return params


def _normalize_movie_params(entry: Dict[str, Any]) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    for key in (
        "file", "storage", "loop", "opacity", "mode", "x", "y", "zoom", "fit",
        "speed", "start", "fade", "fade_in", "fade_out",
    ):
        if key in entry and entry.get(key) is not None:
            params[key] = entry.get(key)
    for key in ("opacity", "x", "y", "zoom", "speed", "start", "fade", "fade_in", "fade_out"):
        if key in params:
            params[key] = _to_float(params[key], params[key])
    if "loop" in params:
        params["loop"] = _to_bool(params["loop"], True)
    return params


def _normalize_rain_params(entry: Dict[str, Any]) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    for key in ("preset", "file", "volume", "fade", "time"):
        if key in entry and entry.get(key) is not None:
            params[key] = entry.get(key)
    for key in ("volume", "fade", "time"):
        if key in params:
            params[key] = _to_float(params[key], params[key])
    return params


def _normalize_haze_params(entry: Dict[str, Any]) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    for key in ("color", "opacity", "fade", "drift", "time"):
        if key in entry and entry.get(key) is not None:
            params[key] = entry.get(key)
    for key in ("opacity", "fade", "drift", "time"):
        if key in params:
            params[key] = _to_float(params[key], params[key])
    return params


def _action_from_command(entry: List[Any], text: str) -> Optional[Dict[str, Any]]:
    if text.startswith("_SCROLL_STOP"):
        return make_action(action="scroll_stop")

    if text.startswith("_CHOICE_"):
        options = entry[12] if len(entry) > 12 else []
        return make_action(action="choice", params={"options": options})

    if text.startswith("_BGM_PLAY_"):
        metadata = entry[13] if len(entry) > 13 and isinstance(entry[13], dict) else {}
        parts = text.split("_")
        filename = metadata.get("file", parts[3] if len(parts) > 3 else "")
        volume = _to_float(metadata.get("volume"), 0.5) if metadata else (
            _to_float(parts[4], 0.5) if len(parts) > 4 else 0.5
        )
        loop = _to_bool(metadata.get("loop"), True) if metadata else (
            parts[5].lower() == "true" if len(parts) > 5 else True
        )
        fade_time = _to_float(metadata.get("fade_time"), 0.0)
        start = _to_float(metadata.get("start"), 0.0)
        end_value = metadata.get("end")
        end = _to_float(end_value, 0.0) if end_value not in (None, "") else None
        return make_action(
            action="bgm_play",
            params={
                "file": filename,
                "volume": volume,
                "loop": loop,
                "fade_time": fade_time,
                "start": start,
                "end": end,
            },
        )

    if text.startswith("_BGM_PAUSE"):
        fade_time = 0.0
        if len(entry) > 12 and isinstance(entry[12], dict):
            fade_time = float(entry[12].get("fade_time", 0.0))
        return make_action(action="bgm_pause", params={"fade_time": fade_time})

    if text.startswith("_BGM_UNPAUSE"):
        fade_time = 0.0
        if len(entry) > 12 and isinstance(entry[12], dict):
            fade_time = float(entry[12].get("fade_time", 0.0))
        return make_action(action="bgm_unpause", params={"fade_time": fade_time})

    if text.startswith("_BGM_END"):
        data = entry[12] if len(entry) > 12 and isinstance(entry[12], dict) else {}
        fade_time = _to_float(data.get("fade_time"), 1.0)
        return make_action(action="bgm_end", params={"fade_time": fade_time})

    if text.startswith("_CHARA_NEW_"):
        params = _parse_chara_new(text)
        if params is None:
            return None
        params.update(
            {
                "eye": entry[2],
                "mouth": entry[3],
                "brow": entry[4],
                "cheek": entry[5] if len(entry) > 5 else "",
            }
        )
        if len(entry) > 13 and isinstance(entry[13], dict):
            params.update(entry[13])
        target = params.get("name") or entry[1] or params.get("torso")
        return make_action(
            action="chara_show",
            target=target,
            params=params,
            animation=make_animation(on_advance=ON_ADVANCE_BLOCK),
        )

    if text.startswith("_CG_SHOW"):
        metadata = entry[13] if len(entry) > 13 and isinstance(entry[13], dict) else {}
        return make_action(
            action="cg_show",
            params=_normalize_cg_params(metadata),
            animation=make_animation(on_advance=ON_ADVANCE_BLOCK),
        )

    if text.startswith("_CG_SHIFT"):
        metadata = entry[13] if len(entry) > 13 and isinstance(entry[13], dict) else {}
        return make_action(
            action="cg_shift",
            params=_normalize_cg_params(metadata),
            animation=make_animation(on_advance=ON_ADVANCE_BLOCK),
        )

    if text.startswith("_CG_HIDE"):
        metadata = entry[13] if len(entry) > 13 and isinstance(entry[13], dict) else {}
        return make_action(
            action="cg_hide",
            params=_normalize_cg_params(metadata),
            animation=make_animation(on_advance=ON_ADVANCE_BLOCK),
        )

    if text.startswith("_CHARA_SHIFT_"):
        parts = text.split("_")
        target = parts[3] if len(parts) > 3 else (entry[10] if len(entry) > 10 and entry[10] else entry[1])
        params = {
            "torso": entry[1],
            "eye": entry[2],
            "mouth": entry[3],
            "brow": entry[4],
            "cheek": entry[5] if len(entry) > 5 else "",
        }
        if len(entry) > 13 and isinstance(entry[13], dict):
            params.update(entry[13])
        return make_action(
            action="chara_shift",
            target=target,
            params=params,
            animation=make_animation(on_advance=ON_ADVANCE_BLOCK),
        )

    if text.startswith("_CHARA_HIDE_"):
        parts = text.split("_")
        target = parts[3] if len(parts) > 3 else entry[1]
        fade = _to_float(parts[4], 0.1) if len(parts) > 4 else 0.1
        return make_action(
            action="chara_hide",
            target=target,
            params={"fade": fade},
            animation=make_animation(on_advance=ON_ADVANCE_BLOCK),
        )

    if text.startswith("_MOVE_"):
        parts = text.split("_")
        left = _to_float(parts[2], 0.0) if len(parts) > 2 else 0.0
        top = _to_float(parts[3], 0.0) if len(parts) > 3 else 0.0
        duration = _to_int(parts[4], 600) if len(parts) > 4 else 600
        zoom = _to_float(parts[5], 1.0) if len(parts) > 5 else 1.0
        target = entry[1] if len(entry) > 1 else None
        return make_action(
            action="chara_move",
            target=target,
            params={"left": left, "top": top, "time": duration, "zoom": zoom},
            animation=make_animation(on_advance=ON_ADVANCE_COMPLETE),
        )

    if text.startswith("_BG_SHOW_"):
        parts = text.split("_")
        metadata = entry[13] if len(entry) > 13 and isinstance(entry[13], dict) else {}
        # The legacy command is underscore-delimited, but storage IDs may
        # themselves contain underscores.  The last three fields are always
        # numeric, so recover the storage from the middle rather than taking
        # only parts[3].
        if len(parts) >= 7:
            storage = "_".join(parts[3:-3]) or None
            x = _to_float(parts[-3], 0.5)
            y = _to_float(parts[-2], 0.5)
            zoom = _to_float(parts[-1], 1.0)
        else:
            storage = parts[3] if len(parts) > 3 else None
            x = _to_float(parts[4], 0.5) if len(parts) > 4 else 0.5
            y = _to_float(parts[5], 0.5) if len(parts) > 5 else 0.5
            zoom = _to_float(parts[6], 1.0) if len(parts) > 6 else 1.0
        return make_action(
            action="bg_show",
            params={
                "storage": storage,
                "x": x,
                "y": y,
                "zoom": zoom,
                "fade": _to_float(metadata.get("fade"), 0.0),
            },
            animation=make_animation(on_advance=ON_ADVANCE_BLOCK),
        )

    if text.startswith("_BG_MOVE_"):
        parts = text.split("_")
        left = _to_float(parts[3], 0.0) if len(parts) > 3 else 0.0
        top = _to_float(parts[4], 0.0) if len(parts) > 4 else 0.0
        duration = _to_int(parts[5], 600) if len(parts) > 5 else 600
        zoom = _to_float(parts[6], 1.0) if len(parts) > 6 else 1.0
        return make_action(
            action="bg_move",
            params={"left": left, "top": top, "time": duration, "zoom": zoom},
            animation=make_animation(on_advance=ON_ADVANCE_COMPLETE),
        )

    if text.startswith("_FADEOUT_"):
        # Keep fade parameters structured through normalization.  Parsing the
        # legacy command string remains as a fallback for older normalized data.
        fade_data = entry[12] if len(entry) > 12 and isinstance(entry[12], dict) else {}
        parts = text.split("_")
        color = fade_data.get("color", parts[2] if len(parts) > 2 else "black")
        legacy_time = parts[3] if len(parts) > 3 else 1.0
        time = _to_float(fade_data.get("time", legacy_time), 1.0)
        return make_action(
            action="fadeout",
            params={"color": color, "time": time},
            animation=make_animation(on_advance=ON_ADVANCE_COMPLETE),
        )

    if text.startswith("_FADEIN_"):
        parts = text.split("_")
        time = _to_float(parts[2], 1.0) if len(parts) > 2 else 1.0
        return make_action(
            action="fadein",
            params={"time": time},
            animation=make_animation(on_advance=ON_ADVANCE_COMPLETE),
        )

    if text.startswith("_SE_PLAY_"):
        metadata = entry[13] if len(entry) > 13 and isinstance(entry[13], dict) else {}
        parts = text.split("_")
        filename = metadata.get("file", parts[3] if len(parts) > 3 else "")
        volume = _to_float(metadata.get("volume"), 0.5) if metadata else (
            _to_float(parts[4], 0.5) if len(parts) > 4 else 0.5
        )
        frequency = _to_int(metadata.get("frequency"), 1) if metadata else (
            _to_int(parts[5], 1) if len(parts) > 5 else 1
        )
        block = _to_bool(metadata.get("block"), False) if metadata else (
            parts[6].lower() == "true" if len(parts) > 6 else False
        )
        start = _to_float(metadata.get("start"), 0.0)
        end_value = metadata.get("end")
        end = _to_float(end_value, 0.0) if end_value not in (None, "") else None
        return make_action(
            action="se_play",
            params={
                "file": filename,
                "volume": volume,
                "frequency": frequency,
                "block": block,
                "start": start,
                "end": end,
            },
        )

    if text.startswith("_SE_STOP"):
        return make_action(action="se_stop")

    return None


def _parse_chara_new(text: str) -> Optional[Dict[str, Any]]:
    parts = text.split("_")
    if len(parts) < 4:
        return None

    torso_id = None
    char_name = None
    try:
        # フォーマット: _CHARA_NEW_{torso_id}_{x}_{y}_{size}_{blink}_{fade}_{char_name}
        # torso_idは複数の_を含む場合がある（例: MMK_T00_ARM00_CLO00）ため、
        # 末尾6フィールド（char_name/fade/blink/size/y/x）を固定、
        # 残り（parts[3:-6]）をtorso_idとする。
        if len(parts) >= 10:
            # char_nameとfadeあり（現行形式）
            char_name  = parts[-1]
            fade       = _to_float(parts[-2], 0.1)
            blink      = parts[-3].lower() != "false"
            size       = _to_float(parts[-4], 1.0)
            y          = _to_float(parts[-5], 0.5)
            x          = _to_float(parts[-6], 0.5)
            torso_id   = "_".join(parts[3:-6])
            if not torso_id:
                torso_id = char_name
        else:
            # 最小形式（torso=char_nameの古形式）
            torso_id = parts[3]
            char_name = torso_id
            x    = _to_float(parts[4], 0.5) if len(parts) > 4 else 0.5
            y    = _to_float(parts[5], 0.5) if len(parts) > 5 else 0.5
            size = _to_float(parts[6], 1.0) if len(parts) > 6 else 1.0
            blink = parts[7].lower() != "false" if len(parts) > 7 else True
            fade = 0.1
    except (ValueError, IndexError):
        return None

    return {
        "torso": torso_id,
        "name": char_name,
        "x": x,
        "y": y,
        "size": size,
        "blink": blink,
        "fade": fade,
    }


def _to_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("true", "1", "yes", "on"):
            return True
        if normalized in ("false", "0", "no", "off"):
            return False
    if value is None:
        return default
    return bool(value)


def get_ir_dump_path(source_path: str, output_dir: str) -> str:
    base_name = os.path.splitext(os.path.basename(source_path))[0]
    return os.path.join(output_dir, f"{base_name}.json")


def dump_ir_json(ir_data: Dict[str, Any], output_path: str) -> None:
    dir_name = os.path.dirname(output_path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(ir_data, handle, ensure_ascii=False, indent=2)
