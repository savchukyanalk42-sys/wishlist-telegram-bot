from html import escape
from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery, InputMediaPhoto, BufferedInputFile
from aiogram.utils.deep_linking import create_start_link

from db.queries import (
    create_wishlist,
    get_user_wishlists,
    get_wishlist_by_id,
    delete_wishlist,
    get_wishlist_items,
    delete_item,
)
from keyboards.reply import get_main_menu, get_cancel_kb
from keyboards.inline import (
    get_wishlists_kb,
    get_wishlist_manage_kb,
    get_owner_card_kb,
)
from services.parser import make_placeholder_png

router = Router(name="wishlists")

_PLACEHOLDER_FILE_ID: str | None = None


class CreateWishlistFSM(StatesGroup):
    title = State()


def format_owner_item_caption(item: dict, wishlist_title: str) -> str:
    status = "🔒 Хтось уже забронював" if item["is_booked"] else "✅ Вільно"
    lines = [
        f"📁 <b>{escape(wishlist_title)}</b>",
        f"🎁 <b>{escape(item['title'])}</b>",
        f"📌 Статус: {status}",
    ]
    if item.get("price"):
        lines.append(f"💰 Орієнтовна ціна: <b>{escape(item['price'])}</b>")
    if item.get("comment"):
        lines.append(f"💬 Коментар: {escape(item['comment'])}")
    if item.get("url"):
        lines.append(f"🔗 <a href=\"{escape(item['url'])}\">Посилання на товар</a>")
    return "\n".join(lines)


def _get_card_media(item: dict) -> str | BufferedInputFile:
    if item.get("photo_id"):
        return item["photo_id"]
    if _PLACEHOLDER_FILE_ID:
        return _PLACEHOLDER_FILE_ID
    return BufferedInputFile(make_placeholder_png(), filename="wishlist_card.png")


async def _render_owner_card(
    callback: CallbackQuery, item: dict, wishlist_title: str, wl_id: int, index: int, total: int
) -> None:
    global _PLACEHOLDER_FILE_ID
    caption = format_owner_item_caption(item, wishlist_title)
    kb = get_owner_card_kb(wl_id, item["id"], index, total)
    media_source = _get_card_media(item)

    if callback.message.photo:
        try:
            edited = await callback.message.edit_media(
                media=InputMediaPhoto(media=media_source, caption=caption),
                reply_markup=kb,
            )
            if not item.get("photo_id") and edited.photo:
                _PLACEHOLDER_FILE_ID = edited.photo[-1].file_id
            return
        except TelegramBadRequest:
            fallback = _PLACEHOLDER_FILE_ID or BufferedInputFile(
                make_placeholder_png(), filename="wishlist_card.png"
            )
            edited = await callback.message.edit_media(
                media=InputMediaPhoto(media=fallback, caption=caption),
                reply_markup=kb,
            )
            if edited.photo:
                _PLACEHOLDER_FILE_ID = edited.photo[-1].file_id
            return

    # Перший перехід із текстового меню списку у режим карток
    try:
        sent = await callback.message.answer_photo(
            photo=media_source,
            caption=caption,
            reply_markup=kb,
        )
    except TelegramBadRequest:
        sent = await callback.message.answer_photo(
            photo=BufferedInputFile(make_placeholder_png(), filename="wishlist_card.png"),
            caption=caption,
            reply_markup=kb,
        )

    if not item.get("photo_id") and sent.photo:
        _PLACEHOLDER_FILE_ID = sent.photo[-1].file_id

    try:
        await callback.message.delete()
    except TelegramBadRequest:
        pass


@router.message(F.text == "🎁 Мої вішлісти")
async def show_my_wishlists(message: Message, state: FSMContext, db_path: str) -> None:
    await state.clear()
    wishlists = await get_user_wishlists(db_path, message.from_user.id)
    if not wishlists:
        await message.answer(
            "У вас поки немає жодного вішліста.\n"
            "Натисніть кнопку нижче, щоб створити перший список бажань:",
            reply_markup=get_wishlists_kb([]),
        )
        return

    await message.answer(
        "🎁 <b>Ваші вішлісти:</b>\nОберіть список для перегляду або створення нового:",
        reply_markup=get_wishlists_kb(wishlists),
    )


@router.callback_query(F.data == "wl_list")
async def cb_back_to_wishlists(callback: CallbackQuery, db_path: str) -> None:
    wishlists = await get_user_wishlists(db_path, callback.from_user.id)
    text = (
        "🎁 <b>Ваші вішлісти:</b>\nОберіть список для перегляду:"
        if wishlists
        else "У вас поки немає вішлістів. Створіть перший:"
    )
    if callback.message.photo:
        await callback.message.answer(text, reply_markup=get_wishlists_kb(wishlists))
        await callback.message.delete()
    else:
        await callback.message.edit_text(text, reply_markup=get_wishlists_kb(wishlists))
    await callback.answer()


@router.callback_query(F.data == "wl_create")
async def cb_start_create_wishlist(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CreateWishlistFSM.title)
    await callback.message.answer(
        "✍️ Введіть назву нового вішліста (наприклад: <i>День народження</i>, <i>Новий рік</i>, <i>Для дому</i>):",
        reply_markup=get_cancel_kb(),
    )
    await callback.answer()


@router.message(CreateWishlistFSM.title)
async def process_wishlist_title(message: Message, state: FSMContext, db_path: str) -> None:
    title = (message.text or "").strip()
    if len(title) < 2 or len(title) > 60:
        await message.answer("Назва має містити від 2 до 60 символів. Спробуйте ще раз:")
        return

    wl_id, _ = await create_wishlist(db_path, message.from_user.id, title)
    await state.clear()

    await message.answer(
        f"✅ Вішліст <b>«{escape(title)}»</b> успішно створено!",
        reply_markup=get_main_menu(),
    )
    await message.answer(
        f"🎁 <b>{escape(title)}</b>\nТоварів у списку: 0",
        reply_markup=get_wishlist_manage_kb(wl_id, 0),
    )


@router.callback_query(F.data.startswith("wl_open:"))
async def cb_open_wishlist(callback: CallbackQuery, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    items = await get_wishlist_items(db_path, wl_id)
    text = (
        f"🎁 <b>{escape(wl['title'])}</b>\n"
        f"📦 Кількість бажанок: <b>{len(items)}</b>\n\n"
        "Оберіть дію:"
    )
    kb = get_wishlist_manage_kb(wl_id, len(items))

    if callback.message.photo:
        await callback.message.answer(text, reply_markup=kb)
        await callback.message.delete()
    else:
        await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("wl_share:"))
async def cb_share_wishlist(callback: CallbackQuery, bot: Bot, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    link = await create_start_link(bot, f"wl_{wl['share_code']}")
    await callback.message.answer(
        f"🔗 <b>Посилання на вішліст «{escape(wl['title'])}»:</b>\n\n"
        f"<code>{link}</code>\n\n"
        "Надішліть це посилання друзям — вони зможуть переглянути список, "
        "забронювати подарунок та поставити анонімні питання.",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("wl_del:"))
async def cb_delete_wishlist(callback: CallbackQuery, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    await delete_wishlist(db_path, wl_id, callback.from_user.id)
    wishlists = await get_user_wishlists(db_path, callback.from_user.id)

    await callback.answer("Вішліст видалено 🗑")
    await callback.message.edit_text(
        "🗑 Вішліст видалено.\n\n🎁 <b>Ваші вішлісти:</b>",
        reply_markup=get_wishlists_kb(wishlists),
    )


@router.callback_query(F.data.startswith("wl_cards:"))
async def cb_show_owner_cards(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, idx_str = callback.data.split(":")
    wl_id, index = int(wl_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    items = await get_wishlist_items(db_path, wl_id)
    if not items:
        await callback.answer("У цьому вішлісті ще немає бажанок.", show_alert=True)
        return

    index = index % len(items)
    await _render_owner_card(callback, items[index], wl["title"], wl_id, index, len(items))
    await callback.answer()


@router.callback_query(F.data.startswith("item_del:"))
async def cb_delete_item(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, item_id_str, idx_str = callback.data.split(":")
    wl_id, item_id, index = int(wl_id_str), int(item_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    await delete_item(db_path, item_id)
    items = await get_wishlist_items(db_path, wl_id)
    await callback.answer("Бажанку видалено 🗑")

    if not items:
        text = f"🎁 <b>{escape(wl['title'])}</b>\nУсі бажанки видалено. Додайте нову:"
        kb = get_wishlist_manage_kb(wl_id, 0)
        if callback.message.photo:
            await callback.message.answer(text, reply_markup=kb)
            await callback.message.delete()
        else:
            await callback.message.edit_text(text, reply_markup=kb)
        return

    new_index = index % len(items)
    await _render_owner_card(callback, items[new_index], wl["title"], wl_id, new_index, len(items))


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()