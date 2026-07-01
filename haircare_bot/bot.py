from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from .config import Settings, load_settings
from .messages import (
    render_glass,
    render_pdf_preparing,
    render_start,
    render_status,
    render_today,
    render_week,
)
from .pdf import build_protocol_pdf, pdf_path_for_chat
from .protocols import get_cycle_protocol
from .schedule import is_wash_due
from .state import ChatState, StateStore


LOGGER = logging.getLogger(__name__)

CALLBACK_DONE_WASH = "done_wash"
CALLBACK_EXTRA_GLASS = "extra_glass"
CALLBACK_RESET_CONFIRM = "reset_confirm"
CALLBACK_MENU_TODAY = "menu_today"
CALLBACK_MENU_WEEK = "menu_week"
CALLBACK_MENU_STATUS = "menu_status"
CALLBACK_MENU_GLASS = "menu_glass"
CALLBACK_MENU_PDF = "menu_pdf"
CALLBACK_MENU_RESET = "menu_reset"


class HairCareBot:
    def __init__(self, settings: Settings, store: StateStore) -> None:
        self.settings = settings
        self.store = store

    def register(self, application: Application) -> None:
        application.add_handler(CommandHandler("start", self.start))
        application.add_handler(CommandHandler("today", self.today))
        application.add_handler(CommandHandler("week", self.week))
        application.add_handler(CommandHandler("status", self.status))
        application.add_handler(CommandHandler("glass", self.glass))
        application.add_handler(CommandHandler("pdf", self.pdf))
        application.add_handler(CommandHandler("reset", self.reset))
        application.add_handler(CallbackQueryHandler(self.handle_callback))

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        state = self._state_for_update(update)
        await update.effective_message.reply_text(render_start(), reply_markup=self._main_keyboard(state))

    async def today(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        state = self._state_for_update(update)
        await update.effective_message.reply_text(
            render_today(state, self._today()),
            reply_markup=self._today_keyboard(state),
        )

    async def week(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        state = self._state_for_update(update)
        await update.effective_message.reply_text(
            render_week(state, self._today()),
            reply_markup=self._main_keyboard(state),
        )

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        state = self._state_for_update(update)
        await update.effective_message.reply_text(
            render_status(state, self._today()),
            reply_markup=self._main_keyboard(state),
        )

    async def glass(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        self._state_for_update(update)
        await update.effective_message.reply_text(render_glass(), reply_markup=self._glass_keyboard())

    async def pdf(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        state = self._state_for_update(update)
        await update.effective_message.reply_text(render_pdf_preparing())
        await self._send_pdf_document(state, context, update.effective_chat.id)

    async def reset(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        self._state_for_update(update)
        keyboard = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("Сбросить историю", callback_data=CALLBACK_RESET_CONFIRM)],
                *self._menu_rows(),
            ]
        )
        await update.effective_message.reply_text("Сбросить историю и начать цикл заново?", reply_markup=keyboard)

    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_allowed(update):
            return
        query = update.callback_query
        if query is None:
            return

        await query.answer()
        state = self._state_for_update(update)
        today = self._today()

        if query.data == CALLBACK_DONE_WASH:
            if state.last_wash_date == today.isoformat():
                await query.edit_message_text(
                    "Уход за сегодня уже отмечен.\n\n" + render_status(state, today),
                    reply_markup=self._main_keyboard(state),
                )
                return

            protocol = get_cycle_protocol(state.next_protocol_index)
            self.store.record_wash(state, today, protocol.key, protocol.title)
            fresh_state = self._get_state(state.chat_id)
            pdf_note = self._rebuild_pdf_after_change(fresh_state, today)
            fresh_state = self._get_state(state.chat_id)
            await query.edit_message_text(
                "Готово, отметка сохранена.\n\n" + render_status(fresh_state, today) + pdf_note,
                reply_markup=self._main_keyboard(fresh_state),
            )
            return

        if query.data == CALLBACK_EXTRA_GLASS:
            if _has_extra_glass_today(state, today):
                await query.edit_message_text(
                    "Сегодня «Салонное стекло» уже отмечено.\n\n" + render_status(state, today),
                    reply_markup=self._main_keyboard(state),
                )
                return

            self.store.record_extra_glass(state, today)
            fresh_state = self._get_state(state.chat_id)
            pdf_note = self._rebuild_pdf_after_change(fresh_state, today)
            fresh_state = self._get_state(state.chat_id)
            await query.edit_message_text(
                "«Салонное стекло» добавлено в историю.\n\n" + render_status(fresh_state, today) + pdf_note,
                reply_markup=self._main_keyboard(fresh_state),
            )
            return

        if query.data == CALLBACK_MENU_TODAY:
            await query.edit_message_text(render_today(state, today), reply_markup=self._today_keyboard(state))
            return

        if query.data == CALLBACK_MENU_WEEK:
            await query.edit_message_text(render_week(state, today), reply_markup=self._main_keyboard(state))
            return

        if query.data == CALLBACK_MENU_STATUS:
            await query.edit_message_text(render_status(state, today), reply_markup=self._main_keyboard(state))
            return

        if query.data == CALLBACK_MENU_GLASS:
            await query.edit_message_text(render_glass(), reply_markup=self._glass_keyboard())
            return

        if query.data == CALLBACK_MENU_PDF:
            await query.edit_message_text(render_pdf_preparing(), reply_markup=self._main_keyboard(state))
            await self._send_pdf_document(state, context, state.chat_id)
            return

        if query.data == CALLBACK_MENU_RESET:
            keyboard = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("Сбросить историю", callback_data=CALLBACK_RESET_CONFIRM)],
                    *self._menu_rows(),
                ]
            )
            await query.edit_message_text("Сбросить историю и начать цикл заново?", reply_markup=keyboard)
            return

        if query.data == CALLBACK_RESET_CONFIRM:
            fresh_state = self.store.reset_chat(
                state.chat_id,
                timezone_name=self.settings.timezone_name,
                reminder_time=self.settings.reminder_time.strftime("%H:%M"),
            )
            pdf_note = self._rebuild_pdf_after_change(fresh_state, today)
            fresh_state = self._get_state(state.chat_id)
            await query.edit_message_text(
                "История очищена. Начнём с «Гладкости»." + pdf_note,
                reply_markup=self._main_keyboard(fresh_state),
            )

    async def send_daily_reminders(self, application: Application) -> None:
        today = self._today()
        for state in self.store.list_chats():
            try:
                await application.bot.send_message(
                    chat_id=state.chat_id,
                    text=render_today(state, today),
                    reply_markup=self._today_keyboard(state),
                )
            except Exception:
                LOGGER.exception("Failed to send daily reminder to chat_id=%s", state.chat_id)

    def _get_state(self, chat_id: int) -> ChatState:
        return self.store.get_chat(
            chat_id=chat_id,
            timezone_name=self.settings.timezone_name,
            reminder_time=self.settings.reminder_time.strftime("%H:%M"),
        )

    def _state_for_update(self, update: Update) -> ChatState:
        if update.effective_chat is None:
            raise RuntimeError("Update has no effective chat.")
        return self._get_state(update.effective_chat.id)

    async def _is_allowed(self, update: Update) -> bool:
        allowed_user_id = self.settings.allowed_user_id
        if allowed_user_id is None:
            return True

        user = update.effective_user
        if user is not None and user.id == allowed_user_id:
            return True

        if update.effective_message is not None:
            await update.effective_message.reply_text("Этот бот настроен для другого пользователя.")
        elif update.callback_query is not None:
            await update.callback_query.answer("Нет доступа.", show_alert=True)
        return False

    def _today(self):
        return datetime.now(self.settings.timezone).date()

    def _now(self):
        return datetime.now(self.settings.timezone)

    def _ensure_pdf(self, state: ChatState, today) -> None:
        pdf_path = pdf_path_for_chat(self.settings.pdf_dir, state.chat_id)
        if not state.pdf_dirty and pdf_path.exists():
            saved = datetime.fromtimestamp(pdf_path.stat().st_mtime, self.settings.timezone)
            if saved.date() == today:
                return
        self._rebuild_pdf(state, today)

    def _rebuild_pdf(self, state: ChatState, today) -> None:
        build_protocol_pdf(
            state=state,
            today=today,
            output_dir=self.settings.pdf_dir,
            generated_at=self._now(),
        )
        self.store.mark_pdf_clean(state)

    def _rebuild_pdf_after_change(self, state: ChatState, today) -> str:
        try:
            self._rebuild_pdf(state, today)
        except Exception:
            LOGGER.exception("Failed to rebuild PDF for chat_id=%s", state.chat_id)
            return "\n\nОбновить PDF не получилось. Попробуй ещё раз через /pdf."
        return "\n\nPDF обновлен."

    async def _send_pdf_document(self, state: ChatState, context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
        try:
            self._ensure_pdf(state, self._today())
            fresh_state = self._get_state(state.chat_id)
            pdf_path = pdf_path_for_chat(self.settings.pdf_dir, fresh_state.chat_id)
            with pdf_path.open("rb") as file:
                await context.bot.send_document(
                    chat_id=chat_id,
                    document=file,
                    filename="haircare_protocol.pdf",
                    caption="План на неделю и последние отметки.",
                    reply_markup=self._main_keyboard(fresh_state),
                )
        except Exception:
            LOGGER.exception("Failed to send PDF to chat_id=%s", chat_id)
            await context.bot.send_message(
                chat_id=chat_id,
                text="Не получилось отправить PDF. Попробуй позже.",
                reply_markup=self._main_keyboard(state),
            )

    def _today_keyboard(self, state: ChatState) -> InlineKeyboardMarkup:
        buttons: list[list[InlineKeyboardButton]] = []
        if is_wash_due(state.parsed_last_wash_date, self._today()):
            protocol = get_cycle_protocol(state.next_protocol_index)
            buttons.append([InlineKeyboardButton(f"Отметить: {protocol.title}", callback_data=CALLBACK_DONE_WASH)])
        buttons.append([InlineKeyboardButton("Отметить «Салонное стекло» вне графика", callback_data=CALLBACK_EXTRA_GLASS)])
        buttons.extend(self._menu_rows())
        return InlineKeyboardMarkup(buttons)

    def _glass_keyboard(self) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("Отметить салонное стекло", callback_data=CALLBACK_EXTRA_GLASS)],
                *self._menu_rows(),
            ]
        )

    def _main_keyboard(self, state: ChatState) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(self._menu_rows())

    def _menu_rows(self) -> list[list[InlineKeyboardButton]]:
        return [
            [
                InlineKeyboardButton("Сегодня", callback_data=CALLBACK_MENU_TODAY),
                InlineKeyboardButton("Неделя", callback_data=CALLBACK_MENU_WEEK),
            ],
            [
                InlineKeyboardButton("Статус", callback_data=CALLBACK_MENU_STATUS),
                InlineKeyboardButton("PDF", callback_data=CALLBACK_MENU_PDF),
            ],
            [
                InlineKeyboardButton("Салонное стекло", callback_data=CALLBACK_MENU_GLASS),
                InlineKeyboardButton("Сброс", callback_data=CALLBACK_MENU_RESET),
            ],
        ]


def _has_extra_glass_today(state: ChatState, today) -> bool:
    today_text = today.isoformat()
    return any(
        entry.action == "glass_extra"
        and entry.date == today_text
        and entry.protocol_key == "glass"
        for entry in state.history
    )


async def post_init(application: Application) -> None:
    bot: HairCareBot = application.bot_data["haircare_bot"]
    scheduler = AsyncIOScheduler(timezone=bot.settings.timezone)
    reminder_time = bot.settings.reminder_time
    scheduler.add_job(
        bot.send_daily_reminders,
        trigger="cron",
        hour=reminder_time.hour,
        minute=reminder_time.minute,
        args=[application],
        id="daily-reminder",
        replace_existing=True,
        misfire_grace_time=60 * 30,
    )
    scheduler.start()
    application.bot_data["scheduler"] = scheduler

    await application.bot.set_my_commands(
        [
            BotCommand("start", "запустить бота"),
            BotCommand("today", "уход на сегодня"),
            BotCommand("week", "график на неделю"),
            BotCommand("status", "текущее состояние"),
            BotCommand("glass", "салонное стекло вне графика"),
            BotCommand("pdf", "PDF-протокол"),
            BotCommand("reset", "сбросить историю"),
        ]
    )


async def post_shutdown(application: Application) -> None:
    scheduler = application.bot_data.get("scheduler")
    if scheduler is not None:
        scheduler.shutdown(wait=False)
    await asyncio.sleep(0)


def build_application(settings: Settings) -> Application:
    store = StateStore(settings.state_file)
    bot = HairCareBot(settings=settings, store=store)
    application = (
        Application.builder()
        .token(settings.bot_token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    application.bot_data["haircare_bot"] = bot
    bot.register(application)
    return application


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings()
    application = build_application(settings)
    application.run_polling(allowed_updates=Update.ALL_TYPES)
