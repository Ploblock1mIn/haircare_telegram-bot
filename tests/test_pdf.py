from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from haircare_bot.bot import HairCareBot
from haircare_bot.pdf import build_protocol_pdf, pdf_path_for_chat
from haircare_bot.state import ChatState, HistoryEntry


class PdfTests(TestCase):
    def test_pdf_expires_at_local_midnight(self):
        with TemporaryDirectory() as folder:
            settings = SimpleNamespace(pdf_dir=Path(folder), timezone=timezone.utc)
            bot = HairCareBot(settings, Mock())
            state = ChatState(1001, "2026-07-01", "UTC", "09:00", pdf_dirty=False)
            path = pdf_path_for_chat(settings.pdf_dir, state.chat_id)
            path.touch()
            today = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date()
            bot._rebuild_pdf = Mock()
            bot._ensure_pdf(state, today)
            bot._rebuild_pdf.assert_not_called()
            tomorrow = today + timedelta(days=1)
            bot._ensure_pdf(state, tomorrow)
            bot._rebuild_pdf.assert_called_once_with(state, tomorrow)

    def test_build_protocol_pdf_creates_file(self):
        with TemporaryDirectory() as temp_dir:
            state = ChatState(
                chat_id=1001,
                created_at="2026-07-01T09:00:00",
                timezone_name="Europe/Moscow",
                reminder_time="09:00",
                last_wash_date="2026-07-01",
                next_protocol_index=1,
                history=[
                    HistoryEntry(
                        action="wash",
                        date="2026-07-01",
                        protocol_key="smoothness",
                        protocol_title="Гладкость",
                        created_at="2026-07-01T09:10:00",
                    )
                ],
            )

            path = build_protocol_pdf(
                state=state,
                today=date(2026, 7, 1),
                output_dir=Path(temp_dir),
                generated_at=datetime(2026, 7, 1, 9, 30),
            )

            self.assertTrue(path.exists())
            self.assertGreater(path.stat().st_size, 1000)
            self.assertEqual(path.read_bytes()[:4], b"%PDF")
