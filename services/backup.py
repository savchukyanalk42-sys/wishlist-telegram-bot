import asyncio
import logging
import os
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import FSInputFile

_bot: Bot | None = None
_db_path: str | None = None
_backup_chat_id: int | None = None
_backup_task: asyncio.Task | None = None


def configure_backup(bot: Bot, db_path: str, backup_chat_id: int | None) -> None:
    global _bot, _db_path, _backup_chat_id
    _bot = bot
    _db_path = db_path
    _backup_chat_id = backup_chat_id


async def restore_db_from_telegram(
    bot: Bot, db_path: str, backup_chat_id: int | None
) -> bool:
    if not backup_chat_id:
        return False

    try:
        chat = await bot.get_chat(backup_chat_id)
        pinned = chat.pinned_message
        if not pinned or not pinned.document:
            logging.info("У каналі бекапів ще немає збереженої бази даних.")
            return False

        await bot.download(pinned.document, destination=db_path)
        logging.info("Базу даних %s успішно відновлено з Telegram-бекапу.", db_path)
        return True
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        logging.warning("Не вдалося відновити БД з Telegram: %s", exc)
        return False


async def flush_backup() -> None:
    if not _bot or not _backup_chat_id or not _db_path:
        return
    if not os.path.exists(_db_path):
        return

    try:
        sent = await _bot.send_document(
            chat_id=_backup_chat_id,
            document=FSInputFile(_db_path, filename="wishlist.db"),
            caption="🔄 Автоматичний бекап бази даних SQLite",
            disable_notification=True,
        )
        await _bot.pin_chat_message(
            chat_id=_backup_chat_id,
            message_id=sent.message_id,
            disable_notification=True,
        )
        logging.info("Бекап wishlist.db оновлено та закріплено в Telegram.")
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        logging.warning("Помилка резервного копіювання БД у Telegram: %s", exc)


async def _debounced_backup() -> None:
    await asyncio.sleep(5)
    await flush_backup()


def trigger_backup() -> None:
    global _backup_task
    if not _bot or not _backup_chat_id:
        return

    if _backup_task and not _backup_task.done():
        _backup_task.cancel()

    try:
        loop = asyncio.get_running_loop()
        _backup_task = loop.create_task(_debounced_backup())
    except RuntimeError:
        pass