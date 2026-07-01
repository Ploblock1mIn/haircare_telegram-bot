from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .protocols import Protocol, get_cycle_protocol


WASH_INTERVAL_DAYS = 2


@dataclass(frozen=True)
class ScheduleItem:
    date: date
    protocol: Protocol
    cycle_index: int


def next_wash_date(last_wash_date: date | None, today: date) -> date:
    if last_wash_date is None:
        return today
    return max(today, last_wash_date + timedelta(days=WASH_INTERVAL_DAYS))


def is_wash_due(last_wash_date: date | None, today: date) -> bool:
    return next_wash_date(last_wash_date, today) <= today


def build_schedule(
    last_wash_date: date | None,
    next_protocol_index: int,
    today: date,
    days: int = 7,
) -> list[ScheduleItem]:
    first_date = next_wash_date(last_wash_date, today)
    end_date = today + timedelta(days=days - 1)

    items: list[ScheduleItem] = []
    current_date = first_date
    current_index = next_protocol_index

    while current_date <= end_date:
        items.append(
            ScheduleItem(
                date=current_date,
                protocol=get_cycle_protocol(current_index),
                cycle_index=current_index,
            )
        )
        current_date += timedelta(days=WASH_INTERVAL_DAYS)
        current_index += 1

    return items
