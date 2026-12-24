"""Save-slot and resume-state flow for the application shell."""


SCHEDULE_SAVE_VERSION = 2


class SessionFlow:
    """Coordinate persistence with scene restoration without owning UI state."""

    def __init__(
        self,
        application,
        *,
        save_manager_getter,
        dialogue_factory,
        dialogue_type,
    ):
        self.application = application
        self._save_manager_getter = save_manager_getter
        self._dialogue_factory = dialogue_factory
        self._dialogue_type = dialogue_type

    def build_resume_state(self, mode=None):
        app = self.application
        mode = mode or app.current_mode
        state = {"version": SCHEDULE_SAVE_VERSION, "mode": mode, "day": app.day_flow.snapshot()}
        if mode == "day_schedule":
            state["selection"] = app.current_subsystem.snapshot_selection()
        if mode == "dialogue" and isinstance(
            app.current_subsystem, self._dialogue_type
        ):
            state["dialogue"] = app.current_subsystem.export_save_state()
        return state

    def slot_access_error(self, slot_name: str, mode: str) -> str | None:
        """Check compatibility before a slot can replace the live state."""
        manager = self._save_manager_getter()
        if not manager.has_save(slot_name):
            return None
        state = manager.get_resume_state(slot_name)
        if state.get("version") != SCHEDULE_SAVE_VERSION:
            return "旧形式のセーブデータです"
        if mode == "load":
            try:
                self._read_schedule_snapshot(state)
            except (KeyError, TypeError, ValueError):
                return "予定のセーブデータを復元できません"
        return None

    def load_manual_slot(self, slot_name: str) -> bool:
        manager = self._save_manager_getter()
        if self.slot_access_error(slot_name, "load"):
            return False
        return manager.load_game(slot_name, required_resume_version=SCHEDULE_SAVE_VERSION)

    def save_manual_slot(self, slot_name: str, thumbnail_surface=None) -> bool:
        manager = self._save_manager_getter()
        if self.slot_access_error(slot_name, "save"):
            return False
        state = self.build_resume_state()
        self._read_schedule_snapshot(state)
        if not manager.write_resume_state(state):
            return False
        return manager.save_game(
            slot_name,
            thumbnail_surface=thumbnail_surface,
            required_resume_version=SCHEDULE_SAVE_VERSION,
        )

    def resume_loaded_state(self) -> None:
        app = self.application
        state = self._save_manager_getter().get_resume_state()
        mode = state.get("mode")

        app.day_flow.state = self._read_schedule_snapshot(state)
        if mode == "day_schedule":
            app.switch_to_day_schedule(state["selection"])
        else:
            self._resume_dialogue(state)

    def _read_schedule_snapshot(self, state):
        if state.get("version") != SCHEDULE_SAVE_VERSION or state.get("mode") not in ("day_schedule", "dialogue"):
            raise ValueError("セーブの形式が本編に対応していません")
        day_flow = self.application.day_flow
        playback = state["mode"] == "dialogue"
        day = day_flow.read_snapshot(state["day"], playback=playback)
        if playback:
            snapshot = state["dialogue"]
            event_id = day.current_event_id
            if (
                snapshot["event_id"] != event_id
                or snapshot["event_file"] != f"events/{event_id}.ks"
                or state.get("completion") is not None
            ):
                raise ValueError("セーブ時の会話が予定と一致しません")
        else:
            selection = state["selection"]
            options, _ = day_flow.choices(day)
            valid_keys = {key for key, _ in options}
            checked = selection["checked"]
            if (
                not isinstance(checked, list)
                or any(not isinstance(key, str) or key not in valid_keys for key in checked)
                or type(selection["focus"]) is not int or not 0 <= selection["focus"] <= len(options)
                or type(selection["top"]) is not int or not 0 <= selection["top"] <= len(options)
            ):
                raise ValueError("セーブ時のチェック項目を復元できません")
        return day

    def _resume_dialogue(self, state) -> None:
        app = self.application
        snapshot = state["dialogue"]
        event_file = snapshot["event_file"]
        dialogue = self._dialogue_factory(event_file)
        dialogue.restore_save_state(snapshot)
        app.current_event_id = dialogue.current_event_id
        app.switch_to(dialogue, "dialogue")
