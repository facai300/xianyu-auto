import os
from typing import Optional, List, Dict, Any, Callable
from telegram import Update, Message
from telegram.ext import Application, MessageHandler, filters, ContextTypes
from src.config import CONFIG
from src.logger import logger


class TelegramMonitorNotInitializedError(Exception):
    pass


_monitor_instance = None


class TelegramMonitorService:
    def __init__(self):
        self._application: Optional[Application] = None
        self._messages: List[Dict[str, Any]] = []
        self._running = False
        self._publish_handler: Optional[Callable] = None

    async def start(self) -> bool:
        bot_token = CONFIG.get("Telegram", "bot_token", fallback="")
        channels_str = CONFIG.get("Telegram", "channels", fallback="")
        if not bot_token:
            raise ValueError("bot_token required")

        self._application = Application.builder().token(bot_token).build()
        self._application.add_handler(MessageHandler(filters.TEXT | filters.ATTACHMENT, self._handle_update))
        await self._application.initialize()
        await self._application.start()
        await self._application.updater.start_polling(allowed_updates=["message", "channel_post"])
        self._running = True

        bot_user = await self._application.bot.get_me()
        monitored = [ch.strip() for ch in channels_str.split(",") if ch.strip()]
        self._monitored_chats = monitored
        logger.info(f"TG bot @{bot_user.username} started. Monitoring: {', '.join(monitored) if monitored else 'all'}")
        return True

    async def _handle_update(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        message = update.message or update.channel_post
        if not message or (message.from_user and message.from_user.is_bot):
            return
        if self._monitored_chats and not self._is_monitored(message):
            return

        msg_data = self._parse_message(message)
        self._messages.append(msg_data)

        text = (message.text or message.caption or "").strip()
        if self._publish_handler:
            try:
                await self._publish_handler(text, msg_data)
            except Exception as e:
                logger.error(f"Handler error: {e}")

    def _is_monitored(self, message: Message) -> bool:
        chat = message.chat
        if not chat:
            return False
        name = (chat.username or chat.title or "").lower()
        for m in self._monitored_chats:
            if m.lstrip("@").lower() in name or str(chat.id) == m:
                return True
        return False

    def _parse_message(self, message: Message) -> Dict[str, Any]:
        chat = message.chat
        sender = message.from_user
        has_media = bool(message.document or message.photo or message.video)
        file_id = None
        if message.photo:
            file_id = message.photo[-1].file_id
        elif message.document:
            file_id = message.document.file_id
        return {
            "id": message.message_id,
            "chat_id": chat.id if chat else None,
            "chat_name": chat.title or chat.effective_name or "Unknown" if chat else "Unknown",
            "text": message.text or message.caption or "",
            "has_media": has_media,
            "file_id": file_id,
        }

    def set_publish_handler(self, handler: Callable):
        self._publish_handler = handler

    def get_messages(self, limit: int = 50) -> List[Dict[str, Any]]:
        return self._messages[-limit:]

    async def stop(self):
        if self._application:
            self._running = False
            try:
                if self._application.updater:
                    await self._application.updater.stop()
                await self._application.stop()
                await self._application.shutdown()
            except Exception:
                pass
            self._application = None

    @property
    def bot(self):
        return self._application.bot if self._application else None

    @property
    def is_running(self) -> bool:
        return self._running


async def init_telegram_monitor() -> bool:
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = TelegramMonitorService()
    if not _monitor_instance.is_running:
        await _monitor_instance.start()
    return True


async def shutdown_telegram_monitor():
    global _monitor_instance
    if _monitor_instance:
        await _monitor_instance.stop()
        _monitor_instance = None


def get_telegram_monitor() -> TelegramMonitorService:
    if not _monitor_instance or not _monitor_instance.is_running:
        raise TelegramMonitorNotInitializedError("TG not initialized")
    return _monitor_instance
