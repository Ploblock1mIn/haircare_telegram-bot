from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from haircare_bot.state import StateStore


class StateStoreTests(TestCase):
    def test_duplicate_wash_for_same_date_does_not_advance_cycle_twice(self):
        with TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            state = store.get_chat(1001, timezone_name="Europe/Moscow", reminder_time="09:00")

            store.record_wash(state, date(2026, 7, 1), "smoothness", "Гладкость")
            store.record_wash(state, date(2026, 7, 1), "recovery", "Восстановление")

            fresh_state = store.get_chat(1001, timezone_name="Europe/Moscow", reminder_time="09:00")

            self.assertEqual(fresh_state.next_protocol_index, 1)
            self.assertEqual(len(fresh_state.history), 1)

    def test_existing_chat_picks_up_changed_timezone_settings(self):
        with TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            store.get_chat(1001, timezone_name="Europe/Moscow", reminder_time="09:00")

            fresh_state = store.get_chat(1001, timezone_name="Europe/Berlin", reminder_time="08:30")

            self.assertEqual(fresh_state.timezone_name, "Europe/Berlin")
            self.assertEqual(fresh_state.reminder_time, "08:30")

    def test_duplicate_extra_glass_for_same_date_is_ignored(self):
        with TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            state = store.get_chat(1001, timezone_name="Europe/Moscow", reminder_time="09:00")

            store.record_extra_glass(state, date(2026, 7, 1))
            store.record_extra_glass(state, date(2026, 7, 1))

            fresh_state = store.get_chat(1001, timezone_name="Europe/Moscow", reminder_time="09:00")

            self.assertEqual(len(fresh_state.history), 1)

    def test_mark_pdf_clean_persists_flag(self):
        with TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.json")
            state = store.get_chat(1001, timezone_name="Europe/Moscow", reminder_time="09:00")

            store.mark_pdf_clean(state)

            fresh_state = store.get_chat(1001, timezone_name="Europe/Moscow", reminder_time="09:00")

            self.assertFalse(fresh_state.pdf_dirty)
