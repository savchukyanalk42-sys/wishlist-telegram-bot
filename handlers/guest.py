from html import escape
from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InputMediaPhoto

from db.queries import (
    get_wishlist_by_id,
    get_saved_wishlists,
    remove_saved_wishlist,
    get_wishlist_items_for_guest,
    get_wishlist_categories,
    get_wishlist_category_counts,
    book_item,
    unbook_item,
)
from keyboards.inline import (
    get_saved_wishlists_kb,
    get_guest_categories_kb,
    get_guest_items_list_kb,
    get_guest_card_kb,
)
from services.ui_cleaner import (
    delete_user_message,
    clear_bot_ui,
    track_bot_message,
    replace_bot_screen,
    ensure_main_menu_anchor,
    has_override_keyboard,
)

router = Router(name="guest")


def _resolve_category_filter(
    categories: list[str], cat_token: str
) -> tuple[str | None, bool, str, str]:
    if cat_token == "NONE":
        return None, True, "NONE", "📋 <b>Без категорії</b>"
    if cat_token != "ALL":
        try:
            idx = int(cat_token)
            if 0 <= idx < len(categories):
                cat_name = categories[idx]
                return cat_name, False, str(idx), f"🏷 Категорія: <b>{escape(cat_name)}</b>"
        except ValueError:
            pass
    return None, False, "ALL", "👀 <b>Усі бажанки</b>"


def format_guest_item_caption(item: dict, owner_name: str, current_user_id: int) -> str:
    booker_id = item.get("booker_id")
    if booker_id is None:
        status = "✅ Вільно (ще ніхто не забронював)"
    elif booker_id == current_user_id:
        status = "💛 Ви забронювали цей подарунок"
    else:
        status = "🔒 Вже заброньовано іншим гостем"

    lines = [
        f"👤 Вішліст: <b>{escape(owner_name)}</b>",
        f"🎁 <b>{escape(item['title'])}</b>",
    ]
    if item.get("category"):
        lines.append(f"🏷 Категорія: <b>{escape(item['category'])}</b>")
    lines.append(f"📌 Статус: {status}")
    if item.get("price"):
        lines.append(f"💰 Орієнтовна ціна: <b>{escape(item['price'])}</b>")
    if item.get("comment"):
        lines.append(f"💬 Коментар: {escape(item['comment'])}")
    if item.get("url"):
        lines.append(f"🔗 <a href=\"{escape(item['url'])}\">Посилання на товар</a>")
    return "\n".join(lines)


async def _resolve_owner_name(db_path: str, wishlist: dict, user_id: int) -> str:
    if wishlist["owner_id"] == user_id:
        return "Ви (перегляд гостя)"
    saved = await get_saved_wishlists(db_path, user_id)
    for s in saved:
        if s["id"] == wishlist["id"]:
            return s["owner_name"]
    return wishlist.get("owner_name") or "Друг"


async def send_guest_wishlist_entry(
    message: Message,
    db_path: str,
    wishlist: dict,
    current_user_id: int,
    clear_before: bool = True,
) -> None:
    chat_id = message.chat.id
    all_items = await get_wishlist_items_for_guest(db_path, wishlist["id"])
    cat_counts, uncat_cnt = await get_wishlist_category_counts(db_path, wishlist["id"])
    owner_name = await _resolve_owner_name(db_path, wishlist, current_user_id)
    is_owner = wishlist["owner_id"] == current_user_id

    if clear_before:
        await ensure_main_menu_anchor(message.bot, chat_id)
        await clear_bot_ui(message.bot, chat_id)

    if not all_items:
        sent = await message.answer(
            f"👤 <b>Вішліст: {escape(owner_name)}</b>\n\nУ цьому списку поки немає жодної бажанки.",
            reply_markup=get_guest_categories_kb(
                wishlist["id"], 0, [], 0, is_owner=is_owner
            ),
        )
        track_bot_message(chat_id, sent.message_id)
        return

    hint = "Оберіть категорію або відкрийте список бажанок:" if cat_counts else "Оберіть дію нижче:"
    text = f"👤 <b>Вішліст: {escape(owner_name)}</b>\n📦 Усього бажанок: <b>{len(all_items)}</b>\n{hint}"
    sent = await message.answer(
        text,
        reply_markup=get_guest_categories_kb(
            wishlist["id"], len(all_items), cat_counts, uncat_cnt, is_owner=is_owner
        ),
    )
    track_bot_message(chat_id, sent.message_id)


async def _render_guest_card(
    callback: CallbackQuery,
    item: dict,
    wishlist: dict,
    owner_name: str,
    cat_token: str,
    index: int,
    total: int,
) -> None:
    current_user_id = callback.from_user.id
    is_owner = wishlist["owner_id"] == current_user_id
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    caption = format_guest_item_caption(item, owner_name, current_user_id)
    kb = get_guest_card_kb(
        wishlist_id=wishlist["id"],
        item_id=item["id"],
        cat_token=cat_token,
        index=index,
        total=total,
        booker_id=item.get("booker_id"),
        current_user_id=current_user_id,
        is_owner=is_owner,
    )
    photo_id = item.get("photo_id")

    if photo_id:
        if callback.message.photo:
            try:
                await callback.message.edit_media(
                    media=InputMediaPhoto(media=photo_id, caption=caption),
                    reply_markup=kb,
                )
                await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
                return
            except TelegramBadRequest:
                pass
        else:
            await replace_bot_screen(
                callback.bot,
                chat_id,
                caption,
                reply_markup=kb,
                photo=photo_id,
                extra_delete_id=msg_id,
            )
            return

    if not callback.message.photo:
        try:
            await callback.message.edit_text(text=caption, reply_markup=kb)
            await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
            return
        except TelegramBadRequest:
            pass

    await replace_bot_screen(
        callback.bot,
        chat_id,
        caption,
        reply_markup=kb,
        extra_delete_id=msg_id,
    )


def _build_friends_list_screen(saved: list[dict]) -> tuple[str, object]:
    if not saved:
        text = (
            "👀 <b>Списки друзів порожні.</b>\n\n"
            "Коли друг надішле вам своє посилання на вішліст, перейдіть за ним — "
            "він автоматично збережеться в цьому розділі."
        )
    else:
        text = "👀 <b>Збережені вішлісти друзів:</b>\nОберіть людину для перегляду бажанок:"
    return text, get_saved_wishlists_kb(saved)


@router.message(F.text == "👀 Списки друзів")
async def show_friends_wishlists(message: Message, state: FSMContext, db_path: str) -> None:
    await delete_user_message(message)
    await state.clear()
    saved = await get_saved_wishlists(db_path, message.from_user.id)
    text, kb = _build_friends_list_screen(saved)
    await replace_bot_screen(message.bot, message.chat.id, text, reply_markup=kb)


@router.callback_query(StateFilter("*"), F.data == "nav:friends")
async def cb_nav_friends(callback: CallbackQuery, state: FSMContext, db_path: str) -> None:
    await state.clear()
    saved = await get_saved_wishlists(db_path, callback.from_user.id)
    text, kb = _build_friends_list_screen(saved)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if not callback.message.photo and not has_override_keyboard(chat_id):
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    else:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    await callback.answer()


@router.callback_query(F.data == "guest_list")
async def cb_back_to_friends_lists(callback: CallbackQuery, db_path: str) -> None:
    saved = await get_saved_wishlists(db_path, callback.from_user.id)
    text, kb = _build_friends_list_screen(saved)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    if callback.message.photo:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    else:
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("guest_cats:"))
async def cb_guest_categories(callback: CallbackQuery, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    all_items = await get_wishlist_items_for_guest(db_path, wl_id)
    cat_counts, uncat_cnt = await get_wishlist_category_counts(db_path, wl_id)
    owner_name = await _resolve_owner_name(db_path, wl, callback.from_user.id)
    is_owner = wl["owner_id"] == callback.from_user.id

    if not all_items:
        await callback.answer("У цьому вішлісті поки немає бажанок.", show_alert=True)
        return

    hint = "Оберіть категорію або відкрийте список бажанок:" if cat_counts else "Оберіть дію нижче:"
    text = f"👤 <b>Вішліст: {escape(owner_name)}</b>\n📦 Усього бажанок: <b>{len(all_items)}</b>\n{hint}"
    kb = get_guest_categories_kb(wl_id, len(all_items), cat_counts, uncat_cnt, is_owner=is_owner)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if callback.message.photo:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    else:
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("guest_list_items:"))
async def cb_guest_items_list(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, cat_token = callback.data.split(":")
    wl_id = int(wl_id_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    categories = await get_wishlist_categories(db_path, wl_id)
    category, only_uncat, safe_token, header = _resolve_category_filter(categories, cat_token)
    items = await get_wishlist_items_for_guest(
        db_path, wl_id, category=category, only_uncategorized=only_uncat
    )
    if not items:
        await callback.answer("У цій категорії поки немає бажанок.", show_alert=True)
        return

    owner_name = await _resolve_owner_name(db_path, wl, callback.from_user.id)
    text = (
        f"👤 Вішліст: <b>{escape(owner_name)}</b>\n"
        f"{header} ({len(items)})\n"
        "Оберіть бажанку зі списку:"
    )
    kb = get_guest_items_list_kb(wl_id, safe_token, items, callback.from_user.id)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if callback.message.photo:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    else:
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("guest_wl:"))
async def cb_open_guest_wishlist(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, cat_token, idx_str = callback.data.split(":")
    wl_id, index = int(wl_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    categories = await get_wishlist_categories(db_path, wl_id)
    category, only_uncat, safe_token, _ = _resolve_category_filter(categories, cat_token)
    items = await get_wishlist_items_for_guest(
        db_path, wl_id, category=category, only_uncategorized=only_uncat
    )
    if not items:
        await callback.answer("У цій категорії поки немає бажанок.", show_alert=True)
        return

    owner_name = await _resolve_owner_name(db_path, wl, callback.from_user.id)
    index = index % len(items)
    await _render_guest_card(callback, items[index], wl, owner_name, safe_token, index, len(items))
    await callback.answer()


@router.callback_query(F.data.startswith("book_toggle:"))
async def cb_toggle_booking(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, item_id_str, cat_token, idx_str = callback.data.split(":")
    wl_id, item_id, index = int(wl_id_str), int(item_id_str), int(idx_str)
    user_id = callback.from_user.id

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    categories = await get_wishlist_categories(db_path, wl_id)
    category, only_uncat, safe_token, _ = _resolve_category_filter(categories, cat_token)
    items = await get_wishlist_items_for_guest(
        db_path, wl_id, category=category, only_uncategorized=only_uncat
    )
    target = next((it for it in items if it["id"] == item_id), None)
    if not target:
        await callback.answer("Цей товар уже видалено.", show_alert=True)
        return

    current_booker = target.get("booker_id")
    if current_booker is None:
        ok = await book_item(db_path, item_id, user_id)
        alert_text = (
            "🎁 Подарунок таємно заброньовано за вами!"
            if ok
            else "⚠️ Хтось щойно встиг забронювати цей подарунок раніше!"
        )
    elif current_booker == user_id:
        await unbook_item(db_path, item_id, user_id)
        alert_text = "❌ Вашу бронь знято."
    else:
        await callback.answer("🔒 Цей подарунок уже заброньовано іншим гостем.", show_alert=True)
        return

    refreshed_items = await get_wishlist_items_for_guest(
        db_path, wl_id, category=category, only_uncategorized=only_uncat
    )
    if not refreshed_items:
        await callback.answer(alert_text, show_alert=True)
        return

    owner_name = await _resolve_owner_name(db_path, wl, user_id)
    index = index % len(refreshed_items)
    await _render_guest_card(
        callback, refreshed_items[index], wl, owner_name, safe_token, index, len(refreshed_items)
    )
    await callback.answer(alert_text, show_alert=True)


@router.callback_query(F.data.startswith("guest_unsave:"))
async def cb_unsave_friend_wishlist(callback: CallbackQuery, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    await remove_saved_wishlist(db_path, callback.from_user.id, wl_id)
    saved = await get_saved_wishlists(db_path, callback.from_user.id)

    base_text, kb = _build_friends_list_screen(saved)
    text = f"🗑 Список прибрано зі збережених.\n\n{base_text}"
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    await callback.answer("Видалено зі списків друзів")
    if callback.message.photo:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    else:
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)