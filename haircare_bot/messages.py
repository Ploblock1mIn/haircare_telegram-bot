from __future__ import annotations

from datetime import date

from .protocols import get_cycle_protocol, get_protocol
from .schedule import build_schedule, is_wash_due, next_wash_date
from .state import ChatState, HistoryEntry


def render_start() -> str:
    return (
        "Нажми «Сегодня», чтобы посмотреть план ухода. "
        "Когда закончишь, отметь процедуру. Следующая будет через два дня."
    )


def render_today(state: ChatState, today: date) -> str:
    protocol = get_cycle_protocol(state.next_protocol_index)
    if is_wash_due(state.parsed_last_wash_date, today):
        return (
            f"Сегодня — «{protocol.title}»\n\n"
            f"{protocol.short_text}\n\n"
            f"Когда закончишь, нажми «Отметить: {protocol.title}»."
        )

    due_date = next_wash_date(state.parsed_last_wash_date, today)
    return f"Сегодня перерыв. Следующий уход — «{protocol.title}», {format_date(due_date)}."


def render_week(state: ChatState, today: date) -> str:
    items = build_schedule(
        last_wash_date=state.parsed_last_wash_date,
        next_protocol_index=state.next_protocol_index,
        today=today,
        days=7,
    )
    if not items:
        return "На ближайшие 7 дней мытье не запланировано."

    lines = ["План на неделю"]
    for item in items:
        marker = "сегодня" if item.date == today else format_date(item.date)
        lines.append(f"- {marker}: {item.protocol.title}")
    return "\n".join(lines)


def render_status(state: ChatState, today: date) -> str:
    protocol = get_cycle_protocol(state.next_protocol_index)
    due_date = next_wash_date(state.parsed_last_wash_date, today)
    last_wash = format_date(state.parsed_last_wash_date) if state.parsed_last_wash_date else "еще не отмечено"

    lines = [
        f"Последнее мытьё — {last_wash}",
        f"Дальше — «{protocol.title}», {format_date(due_date)}",
        f"Напоминание в {state.reminder_time} ({state.timezone_name})",
    ]

    history = _last_unique_history_entries(state.history, limit=5)
    if history:
        lines.append("")
        lines.append("Последние отметки:")
        for entry in history:
            title = entry.protocol_title or entry.action
            lines.append(f"- {format_date(date.fromisoformat(entry.date))}: {title}")

    return "\n".join(lines)


def render_glass() -> str:
    protocol = get_protocol("glass")
    return (
        f"{protocol.title} вне графика\n\n"
        f"{protocol.short_text}\n\n"
        "Запишу в историю. Дата следующего мытья останется прежней."
    )


def render_pdf_preparing() -> str:
    return "Собираю расписание в PDF…"


def format_date(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def _last_unique_history_entries(entries: list[HistoryEntry], limit: int) -> list[HistoryEntry]:
    seen: set[tuple[str, str, str | None, str | None]] = set()
    result: list[HistoryEntry] = []

    for entry in reversed(entries):
        key = (entry.action, entry.date, entry.protocol_key, entry.protocol_title)
        if key in seen:
            continue
        seen.add(key)
        result.append(entry)
        if len(result) == limit:
            break

    return list(reversed(result))
