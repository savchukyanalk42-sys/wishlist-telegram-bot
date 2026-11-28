from typing import Any
from aiogram import Bot
from aiogram.types import Message, BufferedInputFile

_active_ui_messages: dict[int, list[int]] = {}


async def delete_user_message(message: Message) -> None:
    try:
        await message.delete()
    except Exception:
        pass


def track_bot_message(chat_id: int, message_id: int) -> None:
    msgs = _active_ui_messages.setdefault(chat_id, [])
    if message_id not in msgs:
        msgs.append(message_id)


async def clear_bot_ui(
    bot: Bot,
    chat_id: int,
    keep_message_id: int | None = None,
    extra_delete_id: int | None = None,
) -> None:
    msgs = list(_active_ui_messages.get(chat_id, []))
    if extra_delete_id is not None and extra_delete_id not in msgs:
        msgs.append(extra_delete_id)

    for mid in msgs:
        if keep_message_id is not None and mid == keep_message_id:
            continue
        try:
            await bot.delete_message(chat_id=chat_id, message_id=mid)
        except Exception:
            pass

    if keep_message_id is not None:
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
) -> Message:
    await clear_bot_ui(bot, chat_id, extra_delete_id=extra_delete_id)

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