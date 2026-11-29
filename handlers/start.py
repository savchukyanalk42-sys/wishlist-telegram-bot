import aiosqlite
from html import escape
from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from db.queries import (
    get_wishlist_by_code,
    save_friend_wishlist,
    get_wishlist_items,
    get_wishlist_category_counts,
)
from keyboards.reply import get_main_menu
from keyboards.inline import get_single_wishlist_kb, get_main_menu_inline_kb
from handlers.guest import send_guest_wishlist_entry
from services.backup import trigger_backup
from services.ui_cleaner import (
    delete_user_message,
    clear_bot_ui,
    track_bot_message,
    set_welcome_message,
    replace_bot_screen,
    has_override_keyboard,
)

router = Router(name="start")

MAIN_MENU_TEXT = (
    "🏠 <b>Головне меню</b>\n\n"
    "Оберіть потрібний розділ нижче:"
)


def _build_welcome_text(full_name: str) -> str:
    return (
        f"Привіт, <b>{escape(full_name)}</b>! 👋\n\n"
        "<b>Як користуватися ботом:</b>\n"
        "🎁 <b>Мій вішліст</b> — додавайте бажані подарунки з фото, ціною, посиланням та категоріями "
        "й діліться одним постійним посиланням із друзями.\n"
        "👀 <b>Списки друзів</b> — переглядайте вішлісти друзів, таємно бронюйте подарунки та ставте анонімні запитання.\n"
        "📅 <b>Календар подій</b> — зберігайте важливі дати, і бот нагадає про них за <b>2 тижні</b>, "
        "щоб у вас було достатньо часу на вибір та доставку подарунку."
    )


@router.channel_post()
async def get_channel_id_helper(message: Message) -> None:
    if (message.text or "").strip().lower() == "/id":
        await message.answer(f"<code>BACKUP_CHAT_ID={message.chat.id}</code>")


@router.message(CommandStart())
async def cmd_start(
    message: Message, command: CommandObject, state: FSMContext, db_path: str
) -> None:
    await delete_user_message(message)
    await state.clear()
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

    await clear_bot_ui(message.bot, chat_id)
    await set_welcome_message(
        message.bot,
        chat_id,
        _build_welcome_text(user.full_name),
        reply_markup=get_main_menu(),
    )

    payload = command.args
    if payload and payload.startswith("wl_"):
        share_code = payload.removeprefix("wl_")
        wishlist = await get_wishlist_by_code(db_path, share_code)

        if not wishlist:
            m_err = await message.answer(
                "⚠️ Вішліст за цим посиланням не знайдено.",
                reply_markup=get_main_menu_inline_kb(),
            )
            track_bot_message(chat_id, m_err.message_id)
            return

        if wishlist["owner_id"] == user.id:
            items = await get_wishlist_items(db_path, wishlist["id"])
            cat_counts, uncat_cnt = await get_wishlist_category_counts(db_path, wishlist["id"])

            m2 = await message.answer(
                f"👋 Це ваш власний вішліст.\n\n"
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
        m_saved = await message.answer(
            "📌 Вішліст друга збережено у розділ <b>«👀 Списки друзів»</b>!"
        )
        track_bot_message(chat_id, m_saved.message_id)
        await send_guest_wishlist_entry(message, db_path, wishlist, user.id, clear_before=False)
        return

    menu_msg = await message.answer(
        MAIN_MENU_TEXT,
        reply_markup=get_main_menu_inline_kb(),
    )
    track_bot_message(chat_id, menu_msg.message_id)


@router.callback_query(StateFilter("*"), F.data == "nav:main_menu")
async def cb_nav_main_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if not callback.message.photo and not has_override_keyboard(chat_id):
        await callback.message.edit_text(MAIN_MENU_TEXT, reply_markup=get_main_menu_inline_kb())
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    else:
        await replace_bot_screen(
            callback.bot,
            chat_id,
            MAIN_MENU_TEXT,
            reply_markup=get_main_menu_inline_kb(),
            extra_delete_id=msg_id,
        )
    await callback.answer()