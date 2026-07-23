from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from app.core.config import Settings
from app.domain.models import TradeRecord

if TYPE_CHECKING:
    from app.services.runtime import Runtime

logger = logging.getLogger(__name__)


def format_trade_message(trade: TradeRecord, *, mode: str) -> str:
    return (
        f"[{mode.upper()}] {trade.action.value}\n"
        f"symbol={trade.symbol} side={trade.side.value}\n"
        f"qty={trade.quantity} ref={trade.reference_price} exec={trade.execution_price}\n"
        f"order_id={trade.order_id or '-'} status={trade.status}\n"
        f"nonce={trade.signal_nonce}"
    )


class TelegramService:
    """Telegram control + notifications. Soft-disables when not configured."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._app: Any = None
        self._runtime: Runtime | None = None

    @property
    def enabled(self) -> bool:
        return bool(
            self.settings.telegram_enabled
            and self.settings.telegram_bot_token
            and self.settings.telegram_admin_id_set
        )

    async def start(self, runtime: Runtime) -> None:
        self._runtime = runtime
        if not self.enabled:
            logger.info("Telegram bot disabled")
            runtime.repository.add_event(level="info", source="telegram", message="Telegram disabled")
            return
        try:
            from telegram import Update
            from telegram.ext import Application, CommandHandler, ContextTypes
        except ImportError:
            logger.warning("python-telegram-bot not installed; Telegram disabled")
            runtime.repository.add_event(
                level="warn",
                source="telegram",
                message="python-telegram-bot not installed",
            )
            return

        application = Application.builder().token(self.settings.telegram_bot_token).build()

        async def _guard(update: Update) -> bool:
            user = update.effective_user
            if user is None or user.id not in self.settings.telegram_admin_id_set:
                if update.effective_message is not None:
                    await update.effective_message.reply_text("Unauthorized")
                return False
            return True

        async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not await _guard(update) or self._runtime is None or update.effective_message is None:
                return
            snap = await self._runtime.status_snapshot()
            pos = snap["position"]
            await update.effective_message.reply_text(
                f"mode={snap['exchange_mode']} paused={snap['paused']}\n"
                f"queue={snap['queue_depth']} worker={snap['worker_running']}\n"
                f"position={pos.get('side')} qty={pos.get('quantity')}\n"
                f"balance={snap['balance'].get('available_balance')}"
            )

        async def pause_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not await _guard(update) or self._runtime is None or update.effective_message is None:
                return
            self._runtime.pause()
            await update.effective_message.reply_text(
                "Trading stopped (/stop). Incoming signals will wait. Use /start to resume."
            )

        async def resume_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not await _guard(update) or self._runtime is None or update.effective_message is None:
                return
            self._runtime.resume()
            await update.effective_message.reply_text("Trading started (/start). Processing signals again.")

        async def mode_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not await _guard(update) or self._runtime is None or update.effective_message is None:
                return
            mode = self._runtime.settings.exchange_mode
            await update.effective_message.reply_text(
                f"Current EXCHANGE_MODE={mode}.\n"
                "To switch mock↔live: edit .env EXCHANGE_MODE, then restart the service "
                "(systemctl restart lbank-bot). Hot-swap is disabled for safety."
            )

        async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not await _guard(update) or update.effective_message is None:
                return
            await update.effective_message.reply_text(
                "Commands (admins):\n"
                "/help — this list\n"
                "/status — mode, pause, queue, position\n"
                "/stop or /pause — stop trading (soft)\n"
                "/start or /resume — start trading again\n"
                "/mode — show DEMO/LIVE + how to switch\n"
                "Order fills are pushed here automatically.\n"
                "To kill the whole process on VPS use systemctl stop|start."
            )

        application.add_handler(CommandHandler("help", help_cmd))
        application.add_handler(CommandHandler("status", status_cmd))
        application.add_handler(CommandHandler("pause", pause_cmd))
        application.add_handler(CommandHandler("stop", pause_cmd))
        application.add_handler(CommandHandler("resume", resume_cmd))
        application.add_handler(CommandHandler("start", resume_cmd))
        application.add_handler(CommandHandler("mode", mode_cmd))

        await application.initialize()
        await application.start()
        await application.updater.start_polling(drop_pending_updates=True)
        self._app = application
        logger.info("Telegram bot started")
        runtime.repository.add_event(level="info", source="telegram", message="Telegram bot started")

    async def stop(self) -> None:
        if self._app is None:
            return
        try:
            await self._app.updater.stop()
            await self._app.stop()
            await self._app.shutdown()
        except Exception:
            logger.exception("Error stopping Telegram bot")
        self._app = None

    async def _broadcast(self, text: str) -> None:
        if not self.enabled or self._app is None:
            return
        for admin_id in self.settings.telegram_admin_id_set:
            try:
                await self._app.bot.send_message(chat_id=admin_id, text=text)
            except Exception:
                logger.exception("Failed to send Telegram message to %s", admin_id)

    async def notify_trade(self, trade: TradeRecord, *, mode: str) -> None:
        await self._broadcast(format_trade_message(trade, mode=mode))

    async def notify_error(self, nonce: str, error: str) -> None:
        await self._broadcast(f"[ERROR] nonce={nonce}\n{error}")
