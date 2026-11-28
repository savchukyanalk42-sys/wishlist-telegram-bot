import aiosqlite
from html import escape
from aiogram import Router
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

from db.queries import (
    get_wishlist_by_code,
    save_friend_wishlist,
    get_wishlist_items,
    get_wishlist_category_counts,
)
from keyboards.reply import get_main_menu
from keyboards.inline import get_single_wishlist_kb
from handlers.guest import send_guest_wishlist_entry
from services.backup import trigger_backup
from services.ui_cleaner import (
    delete_user_message,
    clear_bot_ui,
    track_bot_message,
    replace_bot_screen,
)

router = Router(name="start")


@router.channel_post()
async def get_channel_id_helper(message: Message) -> None:
    if (message.text or "").strip().lower() == "/id":
        await message.answer(f"<code>BACKUP_CHAT_ID={message.chat.id}</code>")


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, db_path: str) -> None:
    await delete_user_message(message)
    chat_id = message.chat.id
    user = message.from_user

    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, username, full_name)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name
            """,
            (user.id, user.username, user.full_name),
        )
        await db.commit()
    trigger_backup()

    payload = command.args
    if payload and payload.startswith("wl_"):
        share_code = payload.removeprefix("wl_")
        wishlist = await get_wishlist_by_code(db_path, share_code)

        if not wishlist:
            await replace_bot_screen(
                message.bot,
                chat_id,
                "⚠️ Вішліст за цим посиланням не знайдено.",
                reply_markup=get_main_menu(),
            )
            return

        if wishlist["owner_id"] == user.id:
            await clear_bot_ui(message.bot, chat_id)
            items = await get_wishlist_items(db_path, wishlist["id"])
            cat_counts, uncat_cnt = await get_wishlist_category_counts(db_path, wishlist["id"])

            m1 = await message.answer("👋 Це ваш власний вішліст.", reply_markup=get_main_menu())
            track_bot_message(chat_id, m1.message_id)

            m2 = await message.answer(
                f"🎁 <b>Ваш вішліст</b>\n📦 Усього бажанок: <b>{len(items)}</b>",
                reply_markup=get_single_wishlist_kb(wishlist["id"], len(items), cat_counts, uncat_cnt),
            )
            track_bot_message(chat_id, m2.message_id)

            if items:
                preview_kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="👁 Переглянути очима гостя (тест)",
                                callback_data=f"guest_cats:{wishlist['id']}",
                            )
                        ]
                    ]
                )
                m3 = await message.answer(
                    "Хочете перевірити, як вішліст бачать друзі?", reply_markup=preview_kb
                )
                track_bot_message(chat_id, m3.message_id)
            return

        await save_friend_wishlist(db_path, user.id, wishlist["id"])
        await clear_bot_ui(message.bot, chat_id)
        m_saved = await message.answer(
            "📌 Вішліст друга збережено у розділ <b>«👀 Списки друзів»</b>!",
            reply_markup=get_main_menu(),
        )
        track_bot_message(chat_id, m_saved.message_id)
        await send_guest_wishlist_entry(message, db_path, wishlist, user.id, clear_before=False)
        return

    await replace_bot_screen(
        message.bot,
        chat_id,
        f"Привіт, <b>{escape(user.full_name)}</b>! 👋\n\n"
        "Тут у вас один зручний вішліст із постійним посиланням для друзів, "
        "категоріями за бажанням та нагадуваннями про важливі дати за 2 тижні.",
        reply_markup=get_main_menu(),
    )