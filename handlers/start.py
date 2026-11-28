import aiosqlite
from html import escape
from aiogram import Router
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

from db.queries import get_wishlist_by_code, save_friend_wishlist, get_wishlist_items
from keyboards.reply import get_main_menu
from keyboards.inline import get_wishlist_manage_kb
from handlers.guest import send_guest_wishlist_entry

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, db_path: str) -> None:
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

    payload = command.args
    if payload and payload.startswith("wl_"):
        share_code = payload.removeprefix("wl_")
        wishlist = await get_wishlist_by_code(db_path, share_code)

        if not wishlist:
            await message.answer(
                "⚠️ Вішліст за цим посиланням не знайдено або власник його видалив.",
                reply_markup=get_main_menu(),
            )
            return

        if wishlist["owner_id"] == user.id:
            items = await get_wishlist_items(db_path, wishlist["id"])
            await message.answer(
                f"👋 Це ваш власний вішліст <b>«{escape(wishlist['title'])}»</b>.",
                reply_markup=get_main_menu(),
            )
            await message.answer(
                f"🎁 <b>{escape(wishlist['title'])}</b>\n📦 Бажанок: <b>{len(items)}</b>",
                reply_markup=get_wishlist_manage_kb(wishlist["id"], len(items)),
            )
            if items:
                preview_kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="👁 Переглянути очима гостя (тест)",
                                callback_data=f"guest_wl:{wishlist['id']}:0",
                            )
                        ]
                    ]
                )
                await message.answer(
                    "Хочете перевірити, як список бачать друзі?",
                    reply_markup=preview_kb,
                )
            return

        await save_friend_wishlist(db_path, user.id, wishlist["id"])
        await message.answer(
            f"📌 Вішліст збережено у розділ <b>«👀 Списки друзів»</b>!",
            reply_markup=get_main_menu(),
        )
        await send_guest_wishlist_entry(message, db_path, wishlist, user.id)
        return

    await message.answer(
        f"Привіт, <b>{escape(user.full_name)}</b>! 👋\n\n"
        "Я допоможу створювати списки бажань, ділитися ними з друзями без спойлерів "
        "та заздалегідь нагадуватиму про важливі дати за 14 днів.",
        reply_markup=get_main_menu(),
    )