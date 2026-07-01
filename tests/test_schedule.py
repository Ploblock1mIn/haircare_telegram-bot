from datetime import date
from unittest import TestCase

from haircare_bot.protocols import get_cycle_protocol, next_cycle_index
from haircare_bot.schedule import build_schedule, is_wash_due, next_wash_date


class ScheduleTests(TestCase):
    def test_first_wash_is_due_today_when_history_is_empty(self):
        today = date(2026, 7, 1)

        self.assertEqual(next_wash_date(None, today), today)
        self.assertTrue(is_wash_due(None, today))

    def test_next_wash_is_two_days_after_actual_wash(self):
        today = date(2026, 7, 1)
        last_wash = date(2026, 6, 30)

        self.assertEqual(next_wash_date(last_wash, today), date(2026, 7, 2))
        self.assertFalse(is_wash_due(last_wash, today))

    def test_schedule_starts_from_due_date_and_cycles_protocols(self):
        today = date(2026, 7, 1)
        items = build_schedule(
            last_wash_date=date(2026, 6, 29),
            next_protocol_index=1,
            today=today,
            days=7,
        )

        self.assertEqual([item.date for item in items], [date(2026, 7, 1), date(2026, 7, 3), date(2026, 7, 5), date(2026, 7, 7)])
        self.assertEqual([item.protocol.title for item in items], ["Восстановление", "Гладкость", "Салонное стекло", "Гладкость"])

    def test_cycle_wraps_after_glass(self):
        self.assertEqual(get_cycle_protocol(3).title, "Салонное стекло")
        self.assertEqual(next_cycle_index(3), 0)
