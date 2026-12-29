"""Schedule story events by day and keep the confirmed playback order."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import date, time, timedelta
from pathlib import Path

from core.event_metadata import EventMetadata, parse_date, parse_time, read_catalog
from core.services.time_manager import get_time_manager


@dataclass(frozen=True)
class ScheduledEvent:
    event_id: str
    first_date: date
    last_date: date
    time: time
    order: int
    required: bool
    label: str
    choice_id: str
    heroines: tuple[str, ...]
    summary: str


class DaySchedule:
    """Authored order, labels and dates, keyed by the existing KS event IDs."""

    def __init__(self, fixed_days: dict[date, tuple[str, ...]], events: list[ScheduledEvent]):
        self.fixed_days = fixed_days
        self.start_date = min(fixed_days)
        fixed_ids = {event_id for sequence in fixed_days.values() for event_id in sequence}
        self.fixed_times = {}
        self.events = {}
        self.groups = {}
        ordering = {}
        for event in sorted(events, key=lambda item: (item.time, item.order)):
            if event.event_id in self.events or event.event_id in fixed_ids:
                raise ValueError(f"予定のイベントIDが重複しています: {event.event_id}")
            self.events[event.event_id] = event
            group = self.groups.setdefault(event.choice_id, [])
            if group:
                head = group[0]
                if (event.first_date, event.last_date, event.required, event.label) != (
                    head.first_date, head.last_date, head.required, head.label
                ):
                    raise ValueError(f"連作の開催期間・必須区分・表示文を揃えてください: {event.choice_id}")
            group.append(event)
            same_time = ordering.setdefault((event.time, event.order), [])
            for other in same_time:
                if max(event.first_date, other.first_date) <= min(event.last_date, other.last_date):
                    raise ValueError(f"同時刻の順番が重複しています: {other.event_id}, {event.event_id}")
            same_time.append(event)

    @classmethod
    def load(cls, path: Path, events_dir: Path) -> DaySchedule:
        with path.open(encoding="utf-8-sig") as handle:
            schedule = json.load(handle)
        return cls.from_data(schedule, events_dir, read_catalog(events_dir / "events.csv"))

    @classmethod
    def from_data(cls, schedule: dict, events_dir: Path, catalog: dict[str, EventMetadata]) -> DaySchedule:
        """Validate an editor draft with exactly the same rules as the live game."""
        if (
            not isinstance(schedule, dict)
            or not isinstance(schedule.get("fixed_days"), dict)
            or not schedule["fixed_days"]
        ):
            raise ValueError("fixed_days に日付ごとの固定イベントを指定してください")

        def require_event(event_id):
            if (
                not isinstance(event_id, str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]+", event_id)
                or event_id not in catalog
                or not (events_dir / f"{event_id}.ks").is_file()
            ):
                raise ValueError(f"イベントの登録またはKSが見つかりません: {event_id}")
            return catalog[event_id]

        fixed_days = {}
        fixed_ids = set()
        for day, sequence in schedule["fixed_days"].items():
            if not isinstance(sequence, list) or not sequence:
                raise ValueError(f"固定イベントの順番をリストで指定してください: {day}")
            for event_id in sequence:
                require_event(event_id)
                if event_id in fixed_ids:
                    raise ValueError(f"固定イベントが重複しています: {event_id}")
                fixed_ids.add(event_id)
            fixed_days[parse_date(day)] = tuple(sequence)

        first_day = min(fixed_days)
        if not isinstance(schedule.get("events"), list):
            raise ValueError("events は予定のリストにしてください")
        events = []
        for entry in schedule["events"]:
            if not isinstance(entry, dict):
                raise ValueError("本編の予定にイベントIDを指定してください")
            event_id = entry.get("event_id")
            metadata = require_event(event_id)
            try:
                # Explicit overrides are supported for older and alternate schedules.
                if "date" in entry:
                    start = end = parse_date(entry["date"])
                elif "start_date" in entry or "end_date" in entry:
                    start = parse_date(entry["start_date"])
                    end = parse_date(entry["end_date"])
                else:
                    start, end = metadata.start, metadata.end
                clock = parse_time(entry["time"]) if "time" in entry else metadata.clock
                if not start or not end or clock is None:
                    raise ValueError("本編の予定には開催日と開始時刻が必要です")
                required = entry.get("required", False)
                order = entry.get("order", 0)
                label = entry.get("label", "")
                if type(required) is not bool or type(order) is not int or order < 0:
                    raise ValueError("required は真偽値、order は0以上の整数で指定してください")
                if not isinstance(label, str) or (not required and not label.strip()):
                    raise ValueError("任意イベントにはプレイヤー向けの表示文が必要です")
                choice_id = entry.get("group", event_id)
                if not isinstance(choice_id, str) or not choice_id.strip() or start > end:
                    raise ValueError("開催期間・連作の指定を確認してください")
                earliest = max(start, first_day)
                fixed_count = sum(earliest <= day <= end for day in fixed_days)
                if (end - earliest).days + 1 <= fixed_count:
                    raise ValueError("本編開始前または固定日のみの期間です。開催日を確認してください")
            except (TypeError, KeyError, ValueError) as exc:
                raise ValueError(f"{event_id} の予定を確認してください ({exc})") from exc
            events.append(ScheduledEvent(
                event_id, start, end, clock, order, required, label, choice_id,
                metadata.heroines, metadata.summary,
            ))
        result = cls(fixed_days, events)
        result.fixed_times = {key: catalog[key].clock_text for key in fixed_ids}
        return result

    def clock_text(self, event_id: str) -> str:
        event = self.events.get(event_id)
        return event.time.strftime("%H:%M") if event else self.fixed_times.get(event_id, "")


@dataclass
class DayState:
    date: date
    candidates: tuple[str, ...]
    queue: tuple[str, ...] | None = None
    position: int = 0
    mixer_intro_seen: bool = False
    floppy_inserted: bool = False

    @property
    def current_event_id(self) -> str | None:
        if self.queue is not None and self.position < len(self.queue):
            return self.queue[self.position]
        return None


class DayFlow:
    def __init__(
        self,
        schedule: DaySchedule,
        event_progress,
        *,
        time_manager_getter=get_time_manager,
    ):
        self.schedule = schedule
        self.event_progress = event_progress
        self._get_time_manager = time_manager_getter
        self.state: DayState | None = None

    @property
    def game_date(self) -> date:
        current = self._get_time_manager().get_time_state()
        return date(current["year"], current["month"], current["day"])

    def start_game(self):
        self.state = None
        self._get_time_manager().set_game_date(self.schedule.start_date)
        self.open_day()

    def open_day(self):
        candidates = []
        today = self.game_date
        if today not in self.schedule.fixed_days:
            status = self.event_progress.event_status()
            for group in self.schedule.groups.values():
                if not group[0].first_date <= today <= group[0].last_date:
                    continue
                remaining = [
                    event.event_id for event in group
                    if not status.get(event.event_id, (True, False))[1]
                ]
                # The first unplayed event gates the group. Later parts can unlock
                # each other during playback of this single selection.
                if remaining and status.get(remaining[0], (True, False))[0]:
                    candidates.extend(remaining)
        seen = self.state.mixer_intro_seen if self.state else False
        inserted = self.state.floppy_inserted if self.state else False
        self.state = DayState(today, tuple(candidates), mixer_intro_seen=seen, floppy_inserted=inserted)

    def choices(self, state: DayState) -> tuple[tuple[tuple[str, str], ...], bool]:
        candidates = set(state.candidates)
        options = {}
        has_required = False
        for event in self.schedule.events.values():
            if event.event_id in candidates:
                if event.required:
                    has_required = True
                else:
                    options.setdefault(event.choice_id, event.label)
        return tuple(options.items()), has_required

    def commit(self, checked: tuple[str, ...]):
        state = self.state
        if state is None or state.queue is not None:
            raise ValueError("予定を確定できるのは一日を始めるときだけです")
        fixed = self.schedule.fixed_days.get(state.date)
        state.queue = fixed if fixed is not None else self._selected_events(state, checked)

    def _selected_events(self, state: DayState, checked: tuple[str, ...]) -> tuple[str, ...]:
        candidates = set(state.candidates)
        selected = set(checked)
        return tuple(
            event.event_id for event in self.schedule.events.values()
            if event.event_id in candidates and (event.required or event.choice_id in selected)
        )

    def prepare_current_event(self) -> str | None:
        event_id = self.state.current_event_id
        if event_id is not None:
            time_manager = self._get_time_manager()
            time_manager.current_period = self.schedule.clock_text(event_id)
            time_manager.save_time_state()
        return event_id

    def complete_current_event(self, event_id: str):
        if not event_id or self.state.current_event_id != event_id:
            raise ValueError("確定済みの予定と再生を終えたイベントが一致しません")
        if not self.event_progress.complete_event(event_id):
            raise OSError(f"イベントの完了を記録できませんでした: {event_id}")
        self.state.position += 1

    def finish_day(self):
        if self.state.queue is None or self.state.current_event_id is not None:
            raise ValueError("未完了の予定があります")
        today = self.state.date
        self._get_time_manager().set_game_date(today + timedelta(days=1))
        self.open_day()

    def snapshot(self) -> dict:
        snapshot = asdict(self.state)
        snapshot["date"] = self.state.date.isoformat()
        return snapshot

    def read_snapshot(self, snapshot: dict, *, playback: bool) -> DayState:
        day = date.fromisoformat(snapshot["date"])
        fixed = self.schedule.fixed_days.get(day)
        candidates = self._saved_ids(snapshot["candidates"], self.schedule.events)
        position = snapshot["position"]
        seen = snapshot.get("mixer_intro_seen") is True
        inserted = snapshot.get("floppy_inserted") is True
        if day < self.schedule.start_date or (fixed and candidates) or type(position) is not int:
            raise ValueError("予定のセーブデータを読み込めません")
        if any(not self.schedule.events[event_id].first_date <= day <= self.schedule.events[event_id].last_date
               for event_id in candidates):
            raise ValueError("セーブ時の候補が現在の開催期間に含まれていません")
        if not playback:
            if snapshot["queue"] is not None or position != 0:
                raise ValueError("予定選択画面のセーブデータを読み込めません")
            return DayState(day, candidates, mixer_intro_seen=seen, floppy_inserted=inserted)

        queue = self._saved_ids(snapshot["queue"], fixed if fixed else candidates)
        if not 0 <= position < len(queue):
            raise ValueError("セーブデータの再生位置が予定に含まれていません")
        if fixed and queue != fixed:
            raise ValueError("固定イベントの再生順がセーブ時と異なります")
        if not fixed:
            checked = tuple(self.schedule.events[event_id].choice_id for event_id in queue)
            if set(queue) != set(self._selected_events(DayState(day, candidates), checked)):
                raise ValueError("セーブデータの再生予定を復元できません")
        return DayState(day, candidates, queue, position, mixer_intro_seen=seen, floppy_inserted=inserted)

    @staticmethod
    def _saved_ids(value, allowed) -> tuple[str, ...]:
        if (
            not isinstance(value, (list, tuple))
            or any(not isinstance(item, str) or item not in allowed for item in value)
            or len(value) != len(set(value))
        ):
            raise ValueError("セーブ時の予定を復元できません")
        return tuple(value)
