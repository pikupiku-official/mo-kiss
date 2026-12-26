"""KS line ranges used by both the editor and the two preview players."""

from dialogue.ir_model import STANDALONE_STEP_MARKER, line_presentation


def parse_editor_steps(text):
    """KSテキストを簡易解析してstepの行範囲を算出"""
    lines = text.splitlines()
    steps = []
    pending_action_lines = []
    last_speaker_line = None
    last_speaker = ""
    opening_narration = False
    has_dialogue = False

    def add_step(
        start_line,
        end_line,
        speaker="",
        body="",
        has_scroll_stop=False,
        dialogue_line=None,
        force_female=False,
        standalone=False,
    ):
        step_index = len(steps)
        steps.append(
            {
                "step_index": step_index,
                "start_line": start_line,
                "end_line": end_line,
                "speaker": speaker,
                "body": body,
                "has_scroll_stop": has_scroll_stop,
                "force_female": force_female,
                "dialogue_line": dialogue_line,
                "memo": "",
                "standalone": bool(standalone),
            }
        )

    def flush_actions(end_line, standalone=False):
        nonlocal pending_action_lines
        if pending_action_lines:
            add_step(
                min(pending_action_lines),
                end_line,
                standalone=standalone,
            )
            pending_action_lines = []

    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            continue
        if line.lower() == STANDALONE_STEP_MARKER:
            flush_actions(i, standalone=True)
            continue
        if line.startswith(";"):
            continue

        if line == "////":
            opening_narration = not last_speaker and not has_dialogue
            continue
        if line.startswith("//") and line.endswith("//") and len(line) > 4:
            opening_narration = False
            last_speaker_line = i
            last_speaker = line.strip("/").strip()
            continue

        if line.startswith("[") and line.endswith("]"):
            tag_body = line[1:-1].strip()
            tag_name = tag_body.split()[0].lower() if tag_body else ""

            if tag_name in ("if", "endif", "flag_set", "choice", "event_control"):
                start_line = min(pending_action_lines + [i]) if pending_action_lines else i
                add_step(start_line, i)
                pending_action_lines = []
            elif tag_name == "scroll-stop":
                if steps:
                    prev = steps[-1]
                    prev["end_line"] = max(prev["end_line"], i)
                    prev["has_scroll_stop"] = True
                else:
                    add_step(i, i)
            else:
                pending_action_lines.append(i)
            continue

        if "「" in line and "」" in line:
            body = ""
            has_scroll_stop = "[scroll-stop]" in line
            force_female = "[female]" in line
            start_idx = line.find("「")
            end_idx = line.rfind("」")
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                body = line[start_idx + 1 : end_idx]

            start_line = i
            if pending_action_lines:
                start_line = min(start_line, min(pending_action_lines))
            if last_speaker_line is not None:
                start_line = min(start_line, last_speaker_line)
            add_step(
                start_line,
                i,
                speaker=last_speaker,
                body=body,
                has_scroll_stop=has_scroll_stop,
                dialogue_line=i,
                force_female=force_female,
            )
            has_dialogue = True
            # Keep automatic speaker detection live while editing the speaker.
            steps[-1].update(line_presentation(line, "", opening_narration))
            pending_action_lines = []
            last_speaker_line = None
            continue

    if pending_action_lines:
        add_step(min(pending_action_lines), max(pending_action_lines))

    return steps


def preview_indices(steps, script=None, dialogue_lines=()):
    """Map editor steps to IR positions, anchoring speech by source line.

    Control commands (e.g. choice followed by if) and inline scroll stops
    can expand one editor step into several IR steps.
    """
    visible = [
        i for i, step in enumerate(steps)
        if step.get("text") or not step.get("actions")
        or any(a["action"] != "scroll_stop" for a in step["actions"])
    ]
    if not visible or script is None or not dialogue_lines:
        return visible
    by_line = {}
    speech = (i for i in visible if steps[i].get("text"))
    for line, index in zip(dialogue_lines, speech):
        by_line.setdefault(line, index)
    indices = []
    cursor = 0
    for step in parse_editor_steps(script):
        target = by_line.get(step["dialogue_line"])
        if target is None:
            target = visible[min(cursor, len(visible) - 1)]
        indices.append(target)
        while cursor < len(visible) and visible[cursor] <= target:
            cursor += 1
    return indices or visible
