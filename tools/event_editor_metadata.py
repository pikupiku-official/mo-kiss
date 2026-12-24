"""Catalog and daily schedule editing for the KS editor."""

import json
from pathlib import Path
import re
import tempfile

from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QSpinBox, QWidget,
)

from core.event_metadata import EventMetadata, HEADERS, HEROINES, read_catalog, serialize_catalog
from core.flow.day_flow import DaySchedule


def _replace(path, data):
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class EventStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.csv = self.directory / "events.csv"
        self.json = self.directory / "day_schedule.json"
        self.original_csv = self.csv.read_bytes()
        self.catalog = read_catalog(self.csv)
        self.original_json = self.json.read_bytes() if self.json.exists() else None
        self.schedule = json.loads(self.original_json) if self.original_json is not None else None
        self.fixed = {}
        if self.schedule is not None:
            DaySchedule.from_data(self.schedule, self.directory, self.catalog)
            self.fixed = {key: day for day, ids in self.schedule["fixed_days"].items() for key in ids}

    def entry(self, event_id):
        if self.schedule:
            return next((e for e in self.schedule["events"] if e["event_id"] == event_id), None)

    def _commit(self, catalog, schedule):
        if self.csv.read_bytes() != self.original_csv or (
            self.json.read_bytes() if self.json.exists() else None
        ) != self.original_json:
            raise ValueError("外部で予定またはCSVが更新されています。再読み込みしてから保存してください")
        if schedule is not None:
            DaySchedule.from_data(schedule, self.directory, catalog)
        csv_data = serialize_catalog(catalog)
        json_data = self.original_json
        if schedule != self.schedule:
            json_data = (json.dumps(schedule, ensure_ascii=False, indent=2) + "\n").encode()
        if csv_data != self.original_csv:
            _replace(self.csv, csv_data)
        try:
            if json_data != self.original_json:
                _replace(self.json, json_data)
        except OSError:
            if csv_data != self.original_csv:
                _replace(self.csv, self.original_csv)
            raise
        self.catalog, self.schedule = catalog, schedule
        self.original_csv, self.original_json = csv_data, json_data

    def save(self, event, entry, *, create=False):
        key = event.event_id
        path = self.directory / f"{key}.ks"
        if create:
            if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", key) or key.lower().endswith(".ks"):
                raise ValueError("IDは拡張子を除いた半角英数字・ハイフン・下線・ドットで指定してください")
            if key.casefold() in {i.casefold() for i in self.catalog} or path.exists():
                raise ValueError(f"登録済みのイベントIDまたはKSです: {key}")
        schedule = self.schedule
        if key not in self.fixed and schedule is not None:
            entries = list(schedule["events"])
            previous = self.entry(key)
            if previous is not None:
                index = entries.index(previous)
                entries.pop(index)
            else:
                index = len(entries)
            if entry is not None:
                entries.insert(index, entry)
            schedule = dict(schedule, events=entries)
        created = False
        try:
            if create:
                with path.open("x", encoding="utf-8") as handle:
                    created = True
                    handle.write("//speaker//\n「セリフ」\n")
            self._commit({**self.catalog, key: event}, schedule)
        except Exception:
            if created:
                path.unlink(missing_ok=True)
            raise

    def delete(self, key):
        if key in self.fixed or self.entry(key) is not None:
            raise ValueError("本編の予定に登録中です。予定から外してから削除してください")
        catalog = self.catalog.copy()
        catalog.pop(key, None)
        previous = self.catalog
        self._commit(catalog, self.schedule)
        try:
            (self.directory / f"{key}.ks").unlink()
        except OSError:
            self._commit(previous, self.schedule)
            raise


class EventForm(QGroupBox):
    """The same fields and validation are used for creation and editing."""

    def __init__(self, *, create=False):
        super().__init__("イベントメタデータ")
        self.create = create
        grid = QGridLayout(self)
        self.key = QLineEdit()
        self.key.setReadOnly(not create)
        self.key.setPlaceholderText("拡張子なし")
        self.mode = QComboBox()
        self.mode.addItems(["未登録", "任意", "共通（必須）"])
        self.mode.currentIndexChanged.connect(self._set_schedule_controls)
        self.order = QSpinBox()
        self.order.setRange(0, 2147483647)
        self.group = QLineEdit()
        self.group.setPlaceholderText("連作のみ")
        self.start = QLineEdit()
        self.end = QLineEdit()
        self.clock = QLineEdit()
        self.start.setPlaceholderText("YYYY-MM-DD")
        self.end.setPlaceholderText("空欄で同日")
        self.clock.setPlaceholderText("HH:MM")
        self.label = QLineEdit()
        self.label.setPlaceholderText("予定選択画面に表示する文（任意イベントで必須）")
        self.summary = QPlainTextEdit()
        self.summary.setPlaceholderText("制作用メモ。プレイヤーには表示されません")
        self.summary.setTabChangesFocus(True)
        self.summary.setFixedHeight(self.fontMetrics().lineSpacing() * 3 + 14)
        targets = QWidget()
        boxes = QHBoxLayout(targets)
        boxes.setContentsMargins(0, 0, 0, 0)
        self.heroines = {name: QCheckBox(name) for name in HEROINES}
        for box in self.heroines.values():
            boxes.addWidget(box)
        boxes.addStretch()
        for i, (name, field) in enumerate((
            ("イベントID", self.key), ("本編", self.mode), ("同時刻の順番", self.order),
            ("イベント開始日", self.start), ("イベント終了日", self.end), ("開始時刻", self.clock),
        )):
            row, col = divmod(i, 3)
            grid.addWidget(QLabel(name), row, col * 2)
            grid.addWidget(field, row, col * 2 + 1)
        grid.addWidget(QLabel("対象ヒロイン"), 2, 0)
        grid.addWidget(targets, 2, 1, 1, 3)
        grid.addWidget(QLabel("連作ID"), 2, 4)
        grid.addWidget(self.group, 2, 5)
        grid.addWidget(QLabel("予定の表示文"), 3, 0)
        grid.addWidget(self.label, 3, 1, 1, 5)
        grid.addWidget(QLabel("イベント概要"), 4, 0)
        grid.addWidget(self.summary, 4, 1, 1, 5)
        self.baseline = None
        for field in (self.key, self.start, self.end, self.clock, self.label, self.group, self.summary):
            field.textChanged.connect(self._indicate_change)
        for box in self.heroines.values():
            box.toggled.connect(self._indicate_change)
        self.mode.currentIndexChanged.connect(self._indicate_change)
        self.order.valueChanged.connect(self._indicate_change)
        self.setEnabled(False)

    def _indicate_change(self):
        self.setTitle("イベントメタデータ（未保存）" if self.dirty else "イベントメタデータ")

    def _set_schedule_controls(self):
        index = self.mode.currentIndex()
        self.order.setEnabled(index in (1, 2))
        self.group.setEnabled(index in (1, 2))
        self.label.setEnabled(index == 1)

    def load(self, store, key=""):
        self.setEnabled(store is not None and (self.create or bool(key)))
        event = store.catalog.get(key, EventMetadata(key)) if store else EventMetadata(key)
        entry = store.entry(key) if store else None
        fixed = store.fixed.get(key) if store else None
        self.key.setText(key)
        self.mode.setEnabled(bool(store and store.schedule and not fixed))
        if self.mode.count() == 4:
            self.mode.removeItem(3)
        if fixed:
            self.mode.addItem("固定日")
        mode = 3 if fixed else 0
        if entry is not None:
            mode = 2 if entry.get("required") else 1
        self.mode.setCurrentIndex(mode)
        self._set_schedule_controls()
        self.previous = entry or {}
        row = event.row()
        single_day = fixed or self.previous.get("date")
        self.start.setText(single_day or self.previous.get("start_date") or row["イベント開始日"])
        self.end.setText(single_day or self.previous.get("end_date") or row["イベント終了日"])
        self.start.setReadOnly(bool(fixed))
        self.end.setReadOnly(bool(fixed))
        self.clock.setText(self.previous.get("time", event.clock_text))
        self.order.setValue(self.previous.get("order", 0))
        self.label.setText(self.previous.get("label", ""))
        self.group.setText(self.previous.get("group", ""))
        for name, box in self.heroines.items():
            box.setChecked(name in event.heroines)
        self.summary.setPlainText(event.summary)
        self.baseline = self._values()
        if store is not None:
            self._indicate_change()

    def _values(self):
        targets = ";".join(name for name, box in self.heroines.items() if box.isChecked())
        row = dict(zip(HEADERS, (self.key.text(), self.start.text(), self.end.text(),
                                 self.clock.text(), targets, self.summary.toPlainText())))
        return row, self.mode.currentIndex(), self.order.value(), self.label.text(), self.group.text()

    @property
    def dirty(self):
        return self.baseline is not None and self._values() != self.baseline

    def save(self, store):
        row, mode, order, label, group = self._values()
        event = EventMetadata.from_row(row)
        entry = None
        if mode in (1, 2):
            entry = {k: v for k, v in self.previous.items() if k not in (
                "date", "start_date", "end_date", "time", "period", "group", "label",
            )}
            entry.update(event_id=event.event_id, required=mode == 2, order=order)
            if mode == 1:
                entry["label"] = label.strip()
            if group.strip():
                entry["group"] = group.strip()
        store.save(event, entry, create=self.create)
        self.load(store, event.event_id)
        return event.event_id
