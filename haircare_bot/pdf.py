from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .protocols import PROTOCOL_CYCLE, get_cycle_protocol, get_protocol
from .schedule import build_schedule, next_wash_date
from .state import ChatState, HistoryEntry


REGULAR_FONT = "HairCareRegular"
BOLD_FONT = "HairCareBold"
FALLBACK_REGULAR_FONT = "Helvetica"
FALLBACK_BOLD_FONT = "Helvetica-Bold"


def build_protocol_pdf(
    state: ChatState,
    today: date,
    output_dir: Path,
    generated_at: datetime,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"haircare_protocol_{state.chat_id}.pdf"
    regular_font, bold_font = _register_fonts()
    styles = _build_styles(regular_font, bold_font)

    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="План ухода за волосами",
        author="HairCare Telegram Bot",
    )

    story = [
        Paragraph("План ухода за волосами", styles["Title"]),
        Paragraph(f"Сформировано: {_format_datetime(generated_at)}", styles["Muted"]),
        Spacer(1, 8 * mm),
    ]

    story.extend(_section("Текущее состояние", styles))
    story.append(_state_table(state, today, regular_font, bold_font, styles))
    story.append(Spacer(1, 7 * mm))

    story.extend(_section("График на 7 дней", styles))
    story.append(_schedule_table(state, today, regular_font, bold_font, styles))
    story.append(Spacer(1, 7 * mm))

    story.extend(_section("Порядок процедур", styles))
    story.append(_cycle_table(regular_font, bold_font, styles))
    story.append(Spacer(1, 7 * mm))

    story.extend(_section("Последние отметки", styles))
    story.append(_history_table(state.history, regular_font, bold_font, styles))

    document.build(story)
    return output_path


def pdf_path_for_chat(output_dir: Path, chat_id: int) -> Path:
    return output_dir / f"haircare_protocol_{chat_id}.pdf"


def _state_table(
    state: ChatState,
    today: date,
    regular_font: str,
    bold_font: str,
    styles: dict[str, ParagraphStyle],
) -> Table:
    protocol = get_cycle_protocol(state.next_protocol_index)
    due_date = next_wash_date(state.parsed_last_wash_date, today)
    last_wash = _format_date(state.parsed_last_wash_date) if state.parsed_last_wash_date else "еще не отмечено"

    rows = [
        ["Параметр", "Значение"],
        ["Последнее мытье", last_wash],
        ["Следующее мытье", _format_date(due_date)],
        ["Следующая процедура", protocol.title],
        ["Напоминание", state.reminder_time],
        ["Часовой пояс", state.timezone_name],
    ]
    return _table(rows, regular_font, bold_font, styles, column_widths=[58 * mm, 104 * mm])


def _schedule_table(
    state: ChatState,
    today: date,
    regular_font: str,
    bold_font: str,
    styles: dict[str, ParagraphStyle],
) -> Table:
    rows = [["Дата", "Процедура", "Кратко"]]
    schedule = build_schedule(
        last_wash_date=state.parsed_last_wash_date,
        next_protocol_index=state.next_protocol_index,
        today=today,
        days=7,
    )

    if not schedule:
        rows.append(["-", "Нет запланированных дней", "-"])
    else:
        for item in schedule:
            label = "сегодня" if item.date == today else _format_date(item.date)
            rows.append([label, item.protocol.title, item.protocol.short_text])

    return _table(rows, regular_font, bold_font, styles, column_widths=[32 * mm, 42 * mm, 88 * mm])


def _cycle_table(
    regular_font: str,
    bold_font: str,
    styles: dict[str, ParagraphStyle],
) -> Table:
    rows = [["Шаг", "Процедура", "Описание"]]
    for index, protocol_key in enumerate(PROTOCOL_CYCLE, start=1):
        protocol = get_protocol(protocol_key)
        rows.append([str(index), protocol.title, protocol.short_text])

    return _table(rows, regular_font, bold_font, styles, column_widths=[18 * mm, 42 * mm, 102 * mm])


def _history_table(
    entries: list[HistoryEntry],
    regular_font: str,
    bold_font: str,
    styles: dict[str, ParagraphStyle],
) -> Table:
    rows = [["Дата", "Тип", "Процедура"]]
    history = _last_unique_history_entries(entries, limit=10)

    if not history:
        rows.append(["-", "Отметок пока нет", "-"])
    else:
        for entry in history:
            rows.append([
                _format_date(date.fromisoformat(entry.date)),
                _action_title(entry.action),
                entry.protocol_title or "-",
            ])

    return _table(rows, regular_font, bold_font, styles, column_widths=[32 * mm, 48 * mm, 82 * mm])


def _table(
    rows: list[list[str]],
    regular_font: str,
    bold_font: str,
    styles: dict[str, ParagraphStyle],
    column_widths: list[float],
) -> Table:
    paragraph_rows = [
        [_paragraph(cell, styles["TableHeader"] if row_index == 0 else styles["TableCell"]) for cell in row]
        for row_index, row in enumerate(rows)
    ]
    table = Table(paragraph_rows, colWidths=column_widths, hAlign="LEFT", repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0F3F5")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C9D0D6")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#AEB8C2")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("FONTNAME", (0, 0), (-1, 0), bold_font),
                ("FONTNAME", (0, 1), (-1, -1), regular_font),
            ]
        )
    )
    return table


def _section(title: str, styles: dict[str, ParagraphStyle]) -> list[Paragraph | Spacer]:
    return [Paragraph(title, styles["Heading"]), Spacer(1, 2 * mm)]


def _paragraph(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text), style)


def _build_styles(regular_font: str, bold_font: str) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "Title": ParagraphStyle(
            "HairCareTitle",
            parent=base["Title"],
            fontName=bold_font,
            fontSize=18,
            leading=22,
            alignment=TA_CENTER,
            spaceAfter=5,
        ),
        "Muted": ParagraphStyle(
            "HairCareMuted",
            parent=base["Normal"],
            fontName=regular_font,
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor("#66707A"),
            alignment=TA_CENTER,
        ),
        "Heading": ParagraphStyle(
            "HairCareHeading",
            parent=base["Heading2"],
            fontName=bold_font,
            fontSize=12,
            leading=15,
            spaceAfter=2,
            textColor=colors.HexColor("#26313B"),
        ),
        "TableHeader": ParagraphStyle(
            "HairCareTableHeader",
            parent=base["Normal"],
            fontName=bold_font,
            fontSize=8.8,
            leading=11,
            textColor=colors.HexColor("#202832"),
        ),
        "TableCell": ParagraphStyle(
            "HairCareTableCell",
            parent=base["Normal"],
            fontName=regular_font,
            fontSize=8.6,
            leading=11,
            textColor=colors.HexColor("#202832"),
        ),
    }


def _register_fonts() -> tuple[str, str]:
    regular_path = _find_font_path(
        [
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("C:/Windows/Fonts/segoeui.ttf"),
        ]
    )
    bold_path = _find_font_path(
        [
            Path("C:/Windows/Fonts/arialbd.ttf"),
            Path("C:/Windows/Fonts/segoeuib.ttf"),
        ]
    )

    if regular_path is None or bold_path is None:
        return FALLBACK_REGULAR_FONT, FALLBACK_BOLD_FONT

    registered = set(pdfmetrics.getRegisteredFontNames())
    if REGULAR_FONT not in registered:
        pdfmetrics.registerFont(TTFont(REGULAR_FONT, str(regular_path)))
    if BOLD_FONT not in registered:
        pdfmetrics.registerFont(TTFont(BOLD_FONT, str(bold_path)))
    return REGULAR_FONT, BOLD_FONT


def _find_font_path(candidates: list[Path]) -> Path | None:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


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


def _action_title(action: str) -> str:
    if action == "wash":
        return "Мытье"
    if action == "glass_extra":
        return "Вне графика"
    return action


def _format_date(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def _format_datetime(value: datetime) -> str:
    return value.strftime("%d.%m.%Y %H:%M")
