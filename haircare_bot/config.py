from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import time, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from tzlocal import get_localzone


@dataclass(frozen=True)
class Settings:
    bot_token: str
    timezone: tzinfo
    timezone_name: str
    reminder_time: time
    state_file: Path
    pdf_dir: Path
    allowed_user_id: int | None


def load_settings() -> Settings:
    load_dotenv()

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN is missing. Create .env from .env.example and add your Telegram bot token.")

    timezone, timezone_name = _load_timezone(os.getenv("TIMEZONE", "auto").strip() or "auto")
    reminder_time = _parse_time(os.getenv("REMINDER_TIME", "09:00"))
    state_file = Path(os.getenv("STATE_FILE", "storage/state.json")).expanduser()
    pdf_dir = Path(os.getenv("PDF_DIR", "storage/pdf")).expanduser()
    allowed_user_id = _parse_optional_int(os.getenv("ALLOWED_USER_ID"))

    return Settings(
        bot_token=token,
        timezone=timezone,
        timezone_name=timezone_name,
        reminder_time=reminder_time,
        state_file=state_file,
        pdf_dir=pdf_dir,
        allowed_user_id=allowed_user_id,
    )


def _load_timezone(value: str) -> tuple[tzinfo, str]:
    if value.lower() == "auto":
        local_zone = get_localzone()
        return local_zone, str(local_zone)

    try:
        return ZoneInfo(value), value
    except ZoneInfoNotFoundError as exc:
        raise RuntimeError(
            f"Unknown TIMEZONE={value!r}. Use TIMEZONE=auto or an IANA name like Europe/Moscow."
        ) from exc


def _parse_time(value: str) -> time:
    try:
        hour_text, minute_text = value.strip().split(":", maxsplit=1)
        hour = int(hour_text)
        minute = int(minute_text)
    except ValueError as exc:
        raise RuntimeError("REMINDER_TIME must use HH:MM format, for example 09:00.") from exc

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise RuntimeError("REMINDER_TIME must be a valid 24-hour time, for example 09:00.")

    return time(hour=hour, minute=minute)


def _parse_optional_int(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError("ALLOWED_USER_ID must be empty or an integer Telegram user id.") from exc
