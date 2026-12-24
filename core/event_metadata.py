"""Event catalog shared by the editor, campaign and standalone player."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, time
import io
from pathlib import Path
import re


HEADERS = ("イベントID", "イベント開始日", "イベント終了日", "開始時刻", "対象ヒロイン", "イベント概要")
HEROINES = ("桃子", "沙那子", "桔梗", "その他")


def parse_date(value: str) -> date:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("日付は YYYY-MM-DD で入力してください")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"存在しない日付です: {value}") from exc


def parse_time(value: str) -> time:
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("開始時刻は 00:00～23:59 の HH:MM で入力してください")
    return time.fromisoformat(value)


@dataclass(frozen=True)
class EventMetadata:
    event_id: str
    start: date | None = None
    end: date | None = None
    clock: time | None = None
    heroines: tuple[str, ...] = ()
    summary: str = ""

    @classmethod
    def from_row(cls, row: dict[str, str]) -> EventMetadata:
        event_id, start, end, clock, targets, summary = (
            (row.get(key) or "").strip() for key in HEADERS
        )
        if not event_id:
            raise ValueError("イベントIDを入力してください")
        try:
            if start and not end:
                end = start
            if end and not start:
                raise ValueError("イベント開始日を指定してください")
            first = parse_date(start) if start else None
            last = parse_date(end) if end else None
            if first and first > last:
                raise ValueError("終了日は開始日以降にしてください")
            names = [name.strip() for name in targets.split(";")] if targets else []
            if set(names).difference(HEROINES):
                raise ValueError("対象ヒロインは桃子・沙那子・桔梗・その他から選んでください")
            return cls(event_id, first, last, parse_time(clock) if clock else None,
                       tuple(name for name in HEROINES if name in names), summary)
        except ValueError as exc:
            raise ValueError(f"{event_id} のメタデータ: {exc}") from exc

    @property
    def clock_text(self) -> str:
        return self.clock.strftime("%H:%M") if self.clock else ""

    def row(self) -> dict[str, str]:
        return dict(zip(HEADERS, (
            self.event_id, self.start.isoformat() if self.start else "",
            self.end.isoformat() if self.end else "", self.clock_text,
            ";".join(self.heroines), self.summary,
        )))


def read_catalog(path: Path) -> dict[str, EventMetadata]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if sorted(reader.fieldnames or []) != sorted(HEADERS):
            raise ValueError(f"events.csv の列を確認してください。必要な列: {', '.join(HEADERS)}")
        catalog = {}
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"events.csv {reader.line_num} 行目の列数が一致しません")
            event = EventMetadata.from_row(row)
            if event.event_id in catalog:
                raise ValueError(f"イベントIDが重複しています: {event.event_id}")
            catalog[event.event_id] = event
        return catalog


def serialize_catalog(catalog: dict[str, EventMetadata]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=HEADERS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(event.row() for event in catalog.values())
    return output.getvalue().encode("utf-8")
