from datetime import date
from unittest import TestCase

from haircare_bot.messages import render_status, render_today
from haircare_bot.state import ChatState, HistoryEntry


class MessageTests(TestCase):
    def test_overdue_plan_starts_today(self):
        state = ChatState(1001, "2026-07-01", "UTC", "09:00", last_wash_date="2026-07-01")
        today = date(2026, 7, 6)
        self.assertIn("06.07.2026", render_status(state, today))
        self.assertIn("Отметить: Гладкость", render_today(state, today))

    def test_status_hides_duplicate_history_entries(self):
        state = ChatState(
            chat_id=1001,
            created_at="2026-07-01T09:00:00",
            timezone_name="Europe/Moscow",
            reminder_time="09:00",
            history=[
                HistoryEntry(
                    action="glass_extra",
                    date="2026-07-01",
                    protocol_key="glass",
                    protocol_title="Glass",
                    created_at="2026-07-01T09:01:00",
                ),
                HistoryEntry(
                    action="glass_extra",
                    date="2026-07-01",
                    protocol_key="glass",
                    protocol_title="Glass",
                    created_at="2026-07-01T09:02:00",
                ),
            ],
        )

        text = render_status(state, date(2026, 7, 1))

        self.assertEqual(text.count("Glass"), 1)
