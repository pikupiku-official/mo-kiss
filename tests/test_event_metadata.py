import json
import os
from datetime import date
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5.QtWidgets import QApplication

import event_editor as gui
from core.event_metadata import EventMetadata, HEADERS, read_catalog, serialize_catalog
from core.flow.day_flow import DayFlow, DaySchedule
from dialogue.event_datetime import EventDateTime, load_event_datetime
from dialogue.historical_weather import HistoricalWeather
from tools import event_editor_metadata as editor


@pytest.fixture
def store(tmp_path):
    events = {"INTRO": EventMetadata("INTRO")}
    (tmp_path / "INTRO.ks").write_text("intro", encoding="utf-8")
    (tmp_path / "events.csv").write_bytes(serialize_catalog(events))
    config = {"fixed_days": {"1999-06-07": ["INTRO"]}, "events": []}
    (tmp_path / "day_schedule.json").write_text(json.dumps(config), encoding="utf-8")
    return editor.EventStore(tmp_path)


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def new_event(store, key="A", clock="12:32", mode=1):
    form = editor.EventForm(create=True)
    form.load(store)
    form.key.setText(key)
    form.start.setText("1999-06-08")
    form.end.setText("1999-06-10")
    form.clock.setText(clock)
    form.heroines["桔梗"].setChecked(True)
    form.heroines["桃子"].setChecked(True)
    form.summary.setPlainText('非公開, "概要"\n2行目')
    form.mode.setCurrentIndex(mode)
    if mode == 1:
        form.label.setText("会いに行く")
    return form


def test_create_edit_and_play_in_time_order(app, store):
    form = new_event(store)
    assert form.dirty
    form.save(store)
    assert not form.dirty
    new_event(store, "B", "12:31", 2).save(store)
    new_event(store, "DRAFT", "09:00", 0).save(store)
    store = editor.EventStore(store.directory)
    assert load_event_datetime("A", store.csv) == EventDateTime(1999, 6, 8, "12:32")
    edit = editor.EventForm()
    edit.load(store, "A")
    assert edit.key.isReadOnly()
    assert edit.heroines["桃子"].isChecked() and edit.heroines["桔梗"].isChecked()
    assert not edit.heroines["沙那子"].isChecked()
    assert edit.summary.toPlainText() == '非公開, "概要"\n2行目'
    edit.clock.setText("12:33")
    edit.save(store)
    assert "time" not in store.entry("A")
    schedule = DaySchedule.load(store.json, store.directory)
    assert schedule.events["A"].heroines == ("桃子", "桔梗")
    assert schedule.events["A"].summary == edit.summary.toPlainText()
    state = {"year": 1999, "month": 6, "day": 8}
    timer = SimpleNamespace(get_time_state=lambda: state, save_time_state=lambda: None)
    flow = DayFlow(schedule, SimpleNamespace(event_status=dict), time_manager_getter=lambda: timer)
    for day in (8, 9, 10):
        state["day"] = day
        flow.open_day()
        assert flow.choices(flow.state) == ((("A", "会いに行く"),), True)
        flow.commit(("A",))
        assert flow.state.queue == ("B", "A")
        assert flow.prepare_current_event() == "B"
        assert timer.current_period == "12:31"
        flow.state.position = 1
        assert flow.prepare_current_event() == "A"
        assert timer.current_period == "12:33"
    state["day"] = 11
    flow.open_day()
    assert flow.choices(flow.state) == ((), False)


def test_fixed_days_and_unregistration(app, store):
    edit = editor.EventForm()
    edit.load(store, "INTRO")
    assert edit.start.isReadOnly() and not edit.mode.isEnabled()
    edit.clock.setText("00:00")
    edit.save(store)
    assert DaySchedule.load(store.json, store.directory).clock_text("INTRO") == "00:00"
    new_event(store).save(store)
    with pytest.raises(ValueError):
        store.delete("A")
    edit.load(store, "A")
    edit.mode.setCurrentIndex(0)
    edit.save(store)
    assert not DaySchedule.load(store.json, store.directory).events
    assert read_catalog(store.csv)["A"].clock_text == "12:32"
    store.delete("A")
    assert not (store.directory / "A.ks").exists()


def test_invalid_edits_do_not_leak_to_disk_or_next_save(app, store):
    new_event(store).save(store)
    old = (store.csv.read_bytes(), store.json.read_bytes())
    conflict = new_event(store, "B")
    with pytest.raises(ValueError, match="同時刻"):
        conflict.save(store)
    assert conflict.dirty and not (store.directory / "B.ks").exists()
    assert (store.csv.read_bytes(), store.json.read_bytes()) == old
    assert "B" not in store.catalog
    conflict.order.setValue(1)
    conflict.save(store)
    assert tuple(DaySchedule.load(store.json, store.directory).events) == ("A", "B")


def test_failure_writing_schedule_rolls_back_creation(app, store, monkeypatch):
    original = editor._replace

    def fail_json(path, payload):
        if path == store.json:
            raise PermissionError("locked")
        original(path, payload)

    monkeypatch.setattr(editor, "_replace", fail_json)
    with pytest.raises(PermissionError):
        new_event(store).save(store)
    assert not (store.directory / "A.ks").exists()
    assert set(read_catalog(store.csv)) == set(store.catalog) == {"INTRO"}


def test_reject_external_changes_and_unsafe_ids(app, store):
    for bad in ("INTRO", "intro", "../outside", "x.ks", "a/b"):
        with pytest.raises(ValueError):
            new_event(store, bad).save(store)
    store.csv.write_bytes(store.original_csv + b"\n")
    with pytest.raises(ValueError, match="外部"):
        new_event(store).save(store)
    assert not (store.directory / "A.ks").exists()


@pytest.mark.parametrize("start,end,clock", [
    ("1999-06-31", "", "08:00"), ("1999-06-12", "1999-06-11", "10:30"),
    ("", "1999-06-12", ""), ("1999-06-01", "", "24:00"), ("", "", "12:60"),
    ("", "", "昼"), ("", "", "9:15"),
])
def test_reject_invalid_fields(start, end, clock):
    with pytest.raises(ValueError):
        EventMetadata.from_row(dict(zip(HEADERS, ("A", start, end, clock, "", ""))))


def test_single_day_and_hourly_weather():
    event = EventMetadata.from_row({"イベントID": "A", "イベント開始日": "1999-06-01", "開始時刻": "12:58"})
    assert event.start == event.end == date(1999, 6, 1)
    weather = HistoricalWeather()
    weather._data = {"1999-06-01": {"weather": "晴", "fuchu_temperature": {"12": "21"}}}
    assert weather.get_display_text(1999, 6, 1, event.clock_text) == "晴 21℃"


def test_registration_requires_reachable_date_and_public_label(app, store):
    form = new_event(store)
    form.start.setText("1999-06-06")
    form.end.setText("1999-06-07")
    with pytest.raises(ValueError, match="固定日"):
        form.save(store)
    form.start.setText("1999-06-08")
    form.end.clear()
    form.label.clear()
    with pytest.raises(ValueError, match="表示文"):
        form.save(store)
    form.label.setText("昼休み")
    form.clock.clear()
    with pytest.raises(ValueError, match="開始時刻"):
        form.save(store)
    assert not (store.directory / "A.ks").exists()


def test_editor_metadata_only_save_filter_and_cancel(app, store, monkeypatch):
    from PyQt5.QtWidgets import QMessageBox
    from PyQt5.QtCore import Qt

    directory = store.directory / "events"
    directory.mkdir()
    for name in ("events.csv", "INTRO.ks", "day_schedule.json"):
        (directory / name).write_bytes((store.directory / name).read_bytes())
    script = directory / "A.ks"
    original = b"//A//\r\n\t; keep formatting\r\n"
    script.write_bytes(original)
    monkeypatch.setattr(gui, "project_root", str(store.directory))
    monkeypatch.setattr(gui.EventEditorGUI, "_ensure_step_preview_process", lambda self: None)
    monkeypatch.setattr(gui.EventEditorGUI, "build_paragraph_line_map", lambda self: None)
    monkeypatch.setattr(gui, "ImageManager", lambda *args: SimpleNamespace(scan_image_paths=lambda *a: None))
    window = gui.EventEditorGUI()
    item = window.file_listbox.findItems("A.ks", Qt.MatchExactly)[0]
    intro = window.file_listbox.findItems("INTRO.ks", Qt.MatchExactly)[0]
    window.on_file_select(item)
    form = window.metadata_form
    form.heroines["沙那子"].setChecked(True)
    form.summary.setPlainText("休日の相談")
    window._autosave()
    assert form.dirty and window._has_unsaved_changes()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Cancel)
    window.on_file_select(intro)
    assert window.current_event_id == "A"
    assert not window.close()
    assert window.save_file()
    assert script.read_bytes() == original
    assert read_catalog(directory / "events.csv")["A"].heroines == ("沙那子",)
    window.file_search.setText("相談")
    window.heroine_filter.setCurrentText("沙那子")
    assert not item.isHidden() and intro.isHidden()
    window.schedule_filter.setCurrentIndex(1)
    assert item.isHidden()
    assert window.close()
