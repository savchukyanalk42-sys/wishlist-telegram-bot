from typing import Any
from aiogram import Bot
from aiogram.types import Message, BufferedInputFile, ReplyKeyboardMarkup

from keyboards.reply import get_main_menu

_active_ui_messages: dict[int, list[int]] = {}
_welcome_messages: dict[int, int] = {}
_menu_anchor_messages: dict[int, int] = {}
_has_override_reply_kb: set[int] = set()


async def delete_user_message(message: Message) -> None:
    try:
        await message.delete()
    except Exception:
        pass


def track_bot_message(chat_id: int, message_id: int) -> None:
    msgs = _active_ui_messages.setdefault(chat_id, [])
    if message_id not in msgs:
        msgs.append(message_id)


def has_override_keyboard(chat_id: int) -> bool:
    return chat_id in _has_override_reply_kb


async def set_welcome_message(
    bot: Bot,
    chat_id: int,
    text: str,
    reply_markup: Any = None,
) -> Message:
    old_welcome = _welcome_messages.pop(chat_id, None)
    if old_welcome is not None:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=old_welcome)
        except Exception:
            pass

    old_anchor = _menu_anchor_messages.pop(chat_id, None)
    if old_anchor is not None:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=old_anchor)
        except Exception:
            pass

    _has_override_reply_kb.discard(chat_id)
    sent = await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup or get_main_menu(),
    )
    _welcome_messages[chat_id] = sent.message_id
    return sent


async def set_main_menu_anchor(
    bot: Bot,
    chat_id: int,
    text: str,
    reply_markup: Any = None,
) -> Message:
    old_anchor = _menu_anchor_messages.pop(chat_id, None)
    if old_anchor is not None:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=old_anchor)
        except Exception:
            pass

    _has_override_reply_kb.discard(chat_id)
    sent = await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup or get_main_menu(),
    )
    _menu_anchor_messages[chat_id] = sent.message_id
    return sent


async def ensure_main_menu_anchor(bot: Bot, chat_id: int) -> None:
    if chat_id in _has_override_reply_kb or (
        chat_id not in _welcome_messages and chat_id not in _menu_anchor_messages
    ):
        await set_main_menu_anchor(bot, chat_id, "✨ <b>Головне меню</b>")


async def clear_bot_ui(
    bot: Bot,
    chat_id: int,
    keep_message_id: int | None = None,
    extra_delete_id: int | None = None,
) -> None:
    protected = {
        _welcome_messages.get(chat_id),
        _menu_anchor_messages.get(chat_id),
    }
    protected.discard(None)

    msgs = list(_active_ui_messages.get(chat_id, []))
    if extra_delete_id is not None and extra_delete_id not in msgs:
        msgs.append(extra_delete_id)

    for mid in msgs:
        if keep_message_id is not None and mid == keep_message_id:
            continue
        if mid in protected:
            continue
        try:
            await bot.delete_message(chat_id=chat_id, message_id=mid)
        except Exception:
            pass

    if keep_message_id is not None and keep_message_id not in protected:
        _active_ui_messages[chat_id] = [keep_message_id]
    else:
        _active_ui_messages[chat_id] = []


async def replace_bot_screen(
    bot: Bot,
    chat_id: int,
    text: str,
    reply_markup: Any = None,
    photo: str | BufferedInputFile | None = None,
    extra_delete_id: int | None = None,
    ensure_menu: bool = True,
) -> Message:
    is_reply_kb = isinstance(reply_markup, ReplyKeyboardMarkup)
    if ensure_menu and not is_reply_kb:
        await ensure_main_menu_anchor(bot, chat_id)

    await clear_bot_ui(bot, chat_id, extra_delete_id=extra_delete_id)

    if is_reply_kb:
        _has_override_reply_kb.add(chat_id)

    if photo is not None:
        try:
            sent = await bot.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=text,
                reply_markup=reply_markup,
            )
            track_bot_message(chat_id, sent.message_id)
            return sent
        except Exception:
            pass

    sent = await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup,
    )
    track_bot_message(chat_id, sent.message_id)
    return sent