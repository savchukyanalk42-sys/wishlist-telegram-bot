from html import escape
from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InputMediaPhoto, BufferedInputFile

from db.queries import (
    get_wishlist_by_id,
    get_saved_wishlists,
    remove_saved_wishlist,
    get_wishlist_items_for_guest,
    book_item,
    unbook_item,
)
from keyboards.inline import get_saved_wishlists_kb, get_guest_card_kb
from services.parser import make_placeholder_png

router = Router(name="guest")

_GUEST_PLACEHOLDER_FILE_ID: str | None = None


def format_guest_item_caption(
    item: dict, wishlist_title: str, owner_name: str, current_user_id: int
) -> str:
    booker_id = item.get("booker_id")
    if booker_id is None:
        status = "✅ Вільно (ще ніхто не забронював)"
    elif booker_id == current_user_id:
        status = "💛 Ви забронювали цей подарунок"
    else:
        status = "🔒 Вже заброньовано іншим гостем"

    lines = [
        f"👤 Вішліст: <b>{escape(owner_name)}</b> — <b>{escape(wishlist_title)}</b>",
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


def _get_guest_media(item: dict) -> str | BufferedInputFile:
    if item.get("photo_id"):
        return item["photo_id"]
    if _GUEST_PLACEHOLDER_FILE_ID:
        return _GUEST_PLACEHOLDER_FILE_ID
    return BufferedInputFile(make_placeholder_png(), filename="guest_card.png")


async def send_guest_wishlist_entry(
    message: Message, db_path: str, wishlist: dict, current_user_id: int
) -> None:
    global _GUEST_PLACEHOLDER_FILE_ID
    items = await get_wishlist_items_for_guest(db_path, wishlist["id"])
    owner_name = wishlist.get("owner_name") or "Друг"
    is_owner = wishlist["owner_id"] == current_user_id

    if not items:
        await message.answer(
            f"👤 Вішліст <b>{escape(owner_name)}</b> — <b>«{escape(wishlist['title'])}»</b>\n\n"
            "У цьому списку поки немає жодної бажанки.",
        )
        return

    item = items[0]
    caption = format_guest_item_caption(item, wishlist["title"], owner_name, current_user_id)
    kb = get_guest_card_kb(
        wishlist_id=wishlist["id"],
        item_id=item["id"],
        index=0,
        total=len(items),
        booker_id=item.get("booker_id"),
        current_user_id=current_user_id,
        is_owner=is_owner,
    )

    try:
        sent = await message.answer_photo(
            photo=_get_guest_media(item),
            caption=caption,
            reply_markup=kb,
        )
    except TelegramBadRequest:
        sent = await message.answer_photo(
            photo=BufferedInputFile(make_placeholder_png(), filename="guest_card.png"),
            caption=caption,
            reply_markup=kb,
        )

    if not item.get("photo_id") and sent.photo:
        _GUEST_PLACEHOLDER_FILE_ID = sent.photo[-1].file_id


async def _render_guest_card(
    callback: CallbackQuery,
    item: dict,
    wishlist: dict,
    owner_name: str,
    index: int,
    total: int,
) -> None:
    global _GUEST_PLACEHOLDER_FILE_ID
    current_user_id = callback.from_user.id
    is_owner = wishlist["owner_id"] == current_user_id

    caption = format_guest_item_caption(item, wishlist["title"], owner_name, current_user_id)
    kb = get_guest_card_kb(
        wishlist_id=wishlist["id"],
        item_id=item["id"],
        index=index,
        total=total,
        booker_id=item.get("booker_id"),
        current_user_id=current_user_id,
        is_owner=is_owner,
    )
    media_source = _get_guest_media(item)

    if callback.message.photo:
        try:
            edited = await callback.message.edit_media(
                media=InputMediaPhoto(media=media_source, caption=caption),
                reply_markup=kb,
            )
            if not item.get("photo_id") and edited.photo:
                _GUEST_PLACEHOLDER_FILE_ID = edited.photo[-1].file_id
            return
        except TelegramBadRequest:
            fallback = _GUEST_PLACEHOLDER_FILE_ID or BufferedInputFile(
                make_placeholder_png(), filename="guest_card.png"
            )
            edited = await callback.message.edit_media(
                media=InputMediaPhoto(media=fallback, caption=caption),
                reply_markup=kb,
            )
            if edited.photo:
                _GUEST_PLACEHOLDER_FILE_ID = edited.photo[-1].file_id
            return

    try:
        sent = await callback.message.answer_photo(
            photo=media_source,
            caption=caption,
            reply_markup=kb,
        )
    except TelegramBadRequest:
        sent = await callback.message.answer_photo(
            photo=BufferedInputFile(make_placeholder_png(), filename="guest_card.png"),
            caption=caption,
            reply_markup=kb,
        )

    if not item.get("photo_id") and sent.photo:
        _GUEST_PLACEHOLDER_FILE_ID = sent.photo[-1].file_id

    try:
        await callback.message.delete()
    except TelegramBadRequest:
        pass


@router.message(F.text == "👀 Списки друзів")
async def show_friends_wishlists(message: Message, state: FSMContext, db_path: str) -> None:
    await state.clear()
    saved = await get_saved_wishlists(db_path, message.from_user.id)
    if not saved:
        await message.answer(
            "👀 <b>Списки друзів порожні.</b>\n\n"
            "Коли друг надішле вам посилання на свій вішліст, просто перейдіть за ним — "
            "список автоматично збережеться в цьому розділі."
        )
        return

    await message.answer(
        "👀 <b>Збережені вішлісти друзів:</b>\nОберіть список для перегляду подарунків:",
        reply_markup=get_saved_wishlists_kb(saved),
    )


@router.callback_query(F.data == "guest_list")
async def cb_back_to_friends_lists(callback: CallbackQuery, db_path: str) -> None:
    saved = await get_saved_wishlists(db_path, callback.from_user.id)
    text = (
        "👀 <b>Збережені вішлісти друзів:</b>\nОберіть список для перегляду:"
        if saved
        else "👀 У вас поки немає збережених списків друзів."
    )
    if callback.message.photo:
        await callback.message.answer(text, reply_markup=get_saved_wishlists_kb(saved))
        await callback.message.delete()
    else:
        await callback.message.edit_text(text, reply_markup=get_saved_wishlists_kb(saved))
    await callback.answer()


@router.callback_query(F.data.startswith("guest_wl:"))
async def cb_open_guest_wishlist(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, idx_str = callback.data.split(":")
    wl_id, index = int(wl_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl:
        await callback.answer("Цей вішліст було видалено власником.", show_alert=True)
        return

    items = await get_wishlist_items_for_guest(db_path, wl_id)
    if not items:
        await callback.answer("У цьому вішлісті поки немає бажанок.", show_alert=True)
        return

    saved = await get_saved_wishlists(db_path, callback.from_user.id)
    owner_name = next(
        (s["owner_name"] for s in saved if s["id"] == wl_id),
        callback.from_user.full_name if wl["owner_id"] == callback.from_user.id else "Друг",
    )

    index = index % len(items)
    await _render_guest_card(callback, items[index], wl, owner_name, index, len(items))
    await callback.answer()


@router.callback_query(F.data.startswith("book_toggle:"))
async def cb_toggle_booking(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, item_id_str, idx_str = callback.data.split(":")
    wl_id, item_id, index = int(wl_id_str), int(item_id_str), int(idx_str)
    user_id = callback.from_user.id

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    items = await get_wishlist_items_for_guest(db_path, wl_id)
    target = next((it for it in items if it["id"] == item_id), None)
    if not target:
        await callback.answer("Цей товар уже видалено.", show_alert=True)
        return

    current_booker = target.get("booker_id")
    if current_booker is None:
        ok = await book_item(db_path, item_id, user_id)
        if ok:
            alert_text = "🎁 Подарунок таємно заброньовано за вами!"
        else:
            alert_text = "⚠️ Хтось щойно встиг забронювати цей подарунок раніше!"
    elif current_booker == user_id:
        await unbook_item(db_path, item_id, user_id)
        alert_text = "❌ Вашу бронь знято."
    else:
        await callback.answer("🔒 Цей подарунок уже заброньовано іншим гостем.", show_alert=True)
        return

    refreshed_items = await get_wishlist_items_for_guest(db_path, wl_id)
    if not refreshed_items:
        await callback.answer(alert_text, show_alert=True)
        return

    saved = await get_saved_wishlists(db_path, user_id)
    owner_name = next(
        (s["owner_name"] for s in saved if s["id"] == wl_id),
        callback.from_user.full_name if wl["owner_id"] == user_id else "Друг",
    )
    index = index % len(refreshed_items)
    await _render_guest_card(
        callback, refreshed_items[index], wl, owner_name, index, len(refreshed_items)
    )
    await callback.answer(alert_text, show_alert=True)


@router.callback_query(F.data.startswith("guest_unsave:"))
async def cb_unsave_friend_wishlist(callback: CallbackQuery, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    await remove_saved_wishlist(db_path, callback.from_user.id, wl_id)
    saved = await get_saved_wishlists(db_path, callback.from_user.id)

    text = (
        "🗑 Список прибрано зі збережених.\n\n👀 <b>Збережені вішлісти друзів:</b>"
        if saved
        else "🗑 Список прибрано зі збережених."
    )
    await callback.answer("Видалено зі списків друзів")
    if callback.message.photo:
        await callback.message.answer(text, reply_markup=get_saved_wishlists_kb(saved))
        await callback.message.delete()
    else:
        await callback.message.edit_text(text, reply_markup=get_saved_wishlists_kb(saved))