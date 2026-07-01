from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from threading import RLock
from typing import Any

from .protocols import next_cycle_index


@dataclass
class HistoryEntry:
    action: str
    date: str
    protocol_key: str | None
    protocol_title: str | None
    created_at: str


@dataclass
class ChatState:
    chat_id: int
    created_at: str
    timezone_name: str
    reminder_time: str
    last_wash_date: str | None = None
    next_protocol_index: int = 0
    history: list[HistoryEntry] = field(default_factory=list)
    pdf_dirty: bool = True

    @property
    def parsed_last_wash_date(self) -> date | None:
        if self.last_wash_date is None:
            return None
        return date.fromisoformat(self.last_wash_date)


class StateStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = RLock()

    def get_chat(self, chat_id: int, timezone_name: str, reminder_time: str) -> ChatState:
        with self._lock:
            data = self._read()
            chats = data.setdefault("chats", {})
            key = str(chat_id)
            if key not in chats:
                chats[key] = asdict(
                    ChatState(
                        chat_id=chat_id,
                        created_at=_now_iso(),
                        timezone_name=timezone_name,
                        reminder_time=reminder_time,
                    )
                )
                self._write(data)
            elif (
                chats[key].get("timezone_name") != timezone_name
                or chats[key].get("reminder_time") != reminder_time
            ):
                chats[key]["timezone_name"] = timezone_name
                chats[key]["reminder_time"] = reminder_time
                chats[key]["pdf_dirty"] = True
                self._write(data)
            return _chat_from_dict(chats[key])

    def save_chat(self, state: ChatState) -> None:
        with self._lock:
            data = self._read()
            data.setdefault("chats", {})[str(state.chat_id)] = asdict(state)
            self._write(data)

    def reset_chat(self, chat_id: int, timezone_name: str, reminder_time: str) -> ChatState:
        state = ChatState(
            chat_id=chat_id,
            created_at=_now_iso(),
            timezone_name=timezone_name,
            reminder_time=reminder_time,
        )
        self.save_chat(state)
        return state

    def list_chats(self) -> list[ChatState]:
        with self._lock:
            data = self._read()
            return [_chat_from_dict(raw_state) for raw_state in data.get("chats", {}).values()]

    def mark_pdf_clean(self, state: ChatState) -> ChatState:
        state.pdf_dirty = False
        self.save_chat(state)
        return state

    def record_wash(self, state: ChatState, wash_date: date, protocol_key: str, protocol_title: str) -> ChatState:
        if state.last_wash_date == wash_date.isoformat():
            return state

        state.last_wash_date = wash_date.isoformat()
        state.next_protocol_index = next_cycle_index(state.next_protocol_index)
        state.history.append(
            HistoryEntry(
                action="wash",
                date=wash_date.isoformat(),
                protocol_key=protocol_key,
                protocol_title=protocol_title,
                created_at=_now_iso(),
            )
        )
        state.pdf_dirty = True
        self.save_chat(state)
        return state

    def record_extra_glass(self, state: ChatState, action_date: date) -> ChatState:
        if _has_history_entry(state, action="glass_extra", action_date=action_date, protocol_key="glass"):
            return state

        state.history.append(
            HistoryEntry(
                action="glass_extra",
                date=action_date.isoformat(),
                protocol_key="glass",
                protocol_title="Салонное стекло",
                created_at=_now_iso(),
            )
        )
        state.pdf_dirty = True
        self.save_chat(state)
        return state

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"version": 1, "chats": {}}

        with self.path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        temp_path.replace(self.path)


def _chat_from_dict(data: dict[str, Any]) -> ChatState:
    history = [
        entry if isinstance(entry, HistoryEntry) else HistoryEntry(**entry)
        for entry in data.get("history", [])
    ]
    return ChatState(
        chat_id=int(data["chat_id"]),
        created_at=data["created_at"],
        timezone_name=data["timezone_name"],
        reminder_time=data["reminder_time"],
        last_wash_date=data.get("last_wash_date"),
        next_protocol_index=int(data.get("next_protocol_index", 0)),
        history=history,
        pdf_dirty=bool(data.get("pdf_dirty", True)),
    )


def _has_history_entry(
    state: ChatState,
    action: str,
    action_date: date,
    protocol_key: str | None = None,
) -> bool:
    date_text = action_date.isoformat()
    for entry in state.history:
        if entry.action != action or entry.date != date_text:
            continue
        if protocol_key is not None and entry.protocol_key != protocol_key:
            continue
        return True
    return False


def _now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()
