from html import escape
from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery, InputMediaPhoto
from aiogram.utils.deep_linking import create_start_link

from db.queries import (
    get_or_create_main_wishlist,
    get_wishlist_by_id,
    get_wishlist_items,
    get_wishlist_categories,
    get_wishlist_category_counts,
    get_item_by_id,
    update_item_field,
    delete_item,
)
from keyboards.reply import get_main_menu, get_step_back_kb, get_edit_clear_kb
from keyboards.inline import (
    get_single_wishlist_kb,
    get_share_back_kb,
    get_owner_items_list_kb,
    get_owner_card_kb,
    get_edit_item_fields_kb,
    get_edit_category_pick_kb,
)
from services.parser import extract_url
from services.ui_cleaner import (
    delete_user_message,
    clear_bot_ui,
    track_bot_message,
    replace_bot_screen,
    set_main_menu_anchor,
    has_override_keyboard,
)

router = Router(name="wishlists")


class EditItemFSM(StatesGroup):
    choose_field = State()
    waiting_value = State()
    choose_category = State()
    custom_category = State()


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


def _resolve_token_after_category_change(
    categories: list[str], old_token: str, new_category: str | None
) -> str:
    if old_token == "ALL":
        return "ALL"
    if new_category and new_category in categories:
        return str(categories.index(new_category))
    return "NONE"


def format_owner_item_caption(item: dict) -> str:
    status = "🔒 Хтось уже забронював" if item["is_booked"] else "✅ Вільно"
    lines = [f"🎁 <b>{escape(item['title'])}</b>"]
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


async def _send_owner_card_with_status(
    message: Message,
    status_text: str,
    item: dict,
    wl_id: int,
    cat_token: str,
    index: int,
    total: int,
) -> None:
    chat_id = message.chat.id
    await clear_bot_ui(message.bot, chat_id)
    await set_main_menu_anchor(message.bot, chat_id, status_text, reply_markup=get_main_menu())

    caption = format_owner_item_caption(item)
    kb = get_owner_card_kb(wl_id, item["id"], cat_token, index, total)
    if item.get("photo_id"):
        try:
            m_card = await message.answer_photo(
                photo=item["photo_id"], caption=caption, reply_markup=kb
            )
            track_bot_message(chat_id, m_card.message_id)
            return
        except TelegramBadRequest:
            pass

    m_card = await message.answer(text=caption, reply_markup=kb)
    track_bot_message(chat_id, m_card.message_id)


async def _send_edit_menu_message(message: Message, item: dict, prompt: str, kb) -> None:
    chat_id = message.chat.id
    await clear_bot_ui(message.bot, chat_id)
    await set_main_menu_anchor(
        message.bot, chat_id, "Повертаємось до редагування:", reply_markup=get_main_menu()
    )

    caption = f"{format_owner_item_caption(item)}\n\n{prompt}"
    if item.get("photo_id"):
        try:
            m_card = await message.answer_photo(
                photo=item["photo_id"], caption=caption, reply_markup=kb
            )
            track_bot_message(chat_id, m_card.message_id)
            return
        except TelegramBadRequest:
            pass

    m_card = await message.answer(text=caption, reply_markup=kb)
    track_bot_message(chat_id, m_card.message_id)


async def _render_owner_card(
    callback: CallbackQuery, item: dict, wl_id: int, cat_token: str, index: int, total: int
) -> None:
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    caption = format_owner_item_caption(item)
    kb = get_owner_card_kb(wl_id, item["id"], cat_token, index, total)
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


def _build_wishlist_overview_text(items_count: int, has_categories: bool) -> str:
    hint = (
        "Оберіть категорію або відкрийте список бажанок:"
        if has_categories
        else "Оберіть дію нижче:"
    )
    return f"🎁 <b>Ваш вішліст</b>\n📦 Усього бажанок: <b>{items_count}</b>\n{hint}"


@router.message(F.text.in_({"🎁 Мій вішліст", "🎁 Мої вішлісти"}))
async def show_my_wishlist(message: Message, state: FSMContext, db_path: str) -> None:
    await delete_user_message(message)
    await state.clear()
    wl = await get_or_create_main_wishlist(db_path, message.from_user.id, message.from_user.full_name)
    items = await get_wishlist_items(db_path, wl["id"])
    cat_counts, uncategorized_count = await get_wishlist_category_counts(db_path, wl["id"])

    await replace_bot_screen(
        message.bot,
        message.chat.id,
        _build_wishlist_overview_text(len(items), bool(cat_counts)),
        reply_markup=get_single_wishlist_kb(wl["id"], len(items), cat_counts, uncategorized_count),
    )


@router.callback_query(StateFilter("*"), F.data == "nav:my_wishlist")
async def cb_nav_my_wishlist(callback: CallbackQuery, state: FSMContext, db_path: str) -> None:
    await state.clear()
    wl = await get_or_create_main_wishlist(
        db_path, callback.from_user.id, callback.from_user.full_name
    )
    items = await get_wishlist_items(db_path, wl["id"])
    cat_counts, uncategorized_count = await get_wishlist_category_counts(db_path, wl["id"])
    text = _build_wishlist_overview_text(len(items), bool(cat_counts))
    kb = get_single_wishlist_kb(wl["id"], len(items), cat_counts, uncategorized_count)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if not callback.message.photo and not has_override_keyboard(chat_id):
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    else:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("wl_open:"))
async def cb_open_wishlist(callback: CallbackQuery, state: FSMContext, db_path: str) -> None:
    await state.clear()
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    items = await get_wishlist_items(db_path, wl_id)
    cat_counts, uncategorized_count = await get_wishlist_category_counts(db_path, wl_id)
    text = _build_wishlist_overview_text(len(items), bool(cat_counts))
    kb = get_single_wishlist_kb(wl_id, len(items), cat_counts, uncategorized_count)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if callback.message.photo:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    else:
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("wl_share:"))
async def cb_share_wishlist(callback: CallbackQuery, bot: Bot, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    link = await create_start_link(bot, f"wl_{wl['share_code']}")
    text = (
        f"🔗 <b>Ваше постійне посилання на вішліст:</b>\n\n"
        f"<code>{link}</code>\n\n"
        "Поділіться ним із друзями — усі додані подарунки з'являтимуться за цим одним посиланням."
    )
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if callback.message.photo:
        await replace_bot_screen(
            bot, chat_id, text, reply_markup=get_share_back_kb(wl_id), extra_delete_id=msg_id
        )
    else:
        await callback.message.edit_text(text, reply_markup=get_share_back_kb(wl_id))
        await clear_bot_ui(bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("wl_list:"))
async def cb_show_owner_items_list(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    await state.clear()
    _, wl_id_str, cat_token = callback.data.split(":")
    wl_id = int(wl_id_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    categories = await get_wishlist_categories(db_path, wl_id)
    category, only_uncat, safe_token, header = _resolve_category_filter(categories, cat_token)
    items = await get_wishlist_items(db_path, wl_id, category=category, only_uncategorized=only_uncat)
    if not items:
        await callback.answer("У цій категорії поки немає бажанок.", show_alert=True)
        return

    text = f"{header} ({len(items)})\nОберіть бажанку зі списку:"
    kb = get_owner_items_list_kb(wl_id, safe_token, items)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if callback.message.photo:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    else:
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("wl_cards:"))
async def cb_show_owner_cards(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    await state.clear()
    _, wl_id_str, cat_token, idx_str = callback.data.split(":")
    wl_id, index = int(wl_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    categories = await get_wishlist_categories(db_path, wl_id)
    category, only_uncat, safe_token, _ = _resolve_category_filter(categories, cat_token)
    items = await get_wishlist_items(db_path, wl_id, category=category, only_uncategorized=only_uncat)
    if not items:
        await callback.answer("У цій категорії поки немає бажанок.", show_alert=True)
        return

    index = index % len(items)
    await _render_owner_card(callback, items[index], wl_id, safe_token, index, len(items))
    await callback.answer()


@router.callback_query(F.data.startswith("item_del:"))
async def cb_delete_item(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    await state.clear()
    _, wl_id_str, item_id_str, cat_token, idx_str = callback.data.split(":")
    wl_id, item_id, index = int(wl_id_str), int(item_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    old_categories = await get_wishlist_categories(db_path, wl_id)
    target_category, only_uncat, _, _ = _resolve_category_filter(old_categories, cat_token)

    await delete_item(db_path, item_id)
    await callback.answer("Бажанку видалено 🗑")

    new_categories = await get_wishlist_categories(db_path, wl_id)
    if only_uncat:
        safe_token = "NONE"
        items = await get_wishlist_items(db_path, wl_id, only_uncategorized=True)
    elif target_category and target_category in new_categories:
        safe_token = str(new_categories.index(target_category))
        items = await get_wishlist_items(db_path, wl_id, category=target_category)
    else:
        safe_token = "ALL"
        items = await get_wishlist_items(db_path, wl_id)

    if not items:
        all_items = await get_wishlist_items(db_path, wl_id)
        cat_counts, uncat_cnt = await get_wishlist_category_counts(db_path, wl_id)
        text = _build_wishlist_overview_text(len(all_items), bool(cat_counts))
        kb = get_single_wishlist_kb(wl_id, len(all_items), cat_counts, uncat_cnt)
        chat_id = callback.message.chat.id
        msg_id = callback.message.message_id
        if callback.message.photo:
            await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
        else:
            await callback.message.edit_text(text, reply_markup=kb)
            await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
        return

    new_index = index % len(items)
    await _render_owner_card(callback, items[new_index], wl_id, safe_token, new_index, len(items))


# --- РЕДАГУВАННЯ БАЖАНКИ ---


@router.callback_query(F.data.startswith("item_edit:"))
async def cb_start_edit_item(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    _, wl_id_str, item_id_str, cat_token, idx_str = callback.data.split(":")
    wl_id, item_id, index = int(wl_id_str), int(item_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    item = await get_item_by_id(db_path, item_id)
    if not item or item["wishlist_id"] != wl_id:
        await callback.answer("Бажанку не знайдено.", show_alert=True)
        return

    await state.clear()
    await state.update_data(wishlist_id=wl_id, item_id=item_id, cat_token=cat_token, index=index)
    await state.set_state(EditItemFSM.choose_field)

    edit_caption = f"{format_owner_item_caption(item)}\n\n✏️ <b>Оберіть, що саме хочете змінити:</b>"
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if callback.message.photo:
        await callback.message.edit_caption(caption=edit_caption, reply_markup=get_edit_item_fields_kb())
    else:
        await callback.message.edit_text(text=edit_caption, reply_markup=get_edit_item_fields_kb())
    await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(EditItemFSM.choose_field, F.data == "edit_back_card")
async def cb_edit_back_to_card(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    data = await state.get_data()
    wl_id, item_id, cat_token, index = data["wishlist_id"], data["item_id"], data["cat_token"], data["index"]
    await state.clear()

    categories = await get_wishlist_categories(db_path, wl_id)
    category, only_uncat, safe_token, _ = _resolve_category_filter(categories, cat_token)
    items = await get_wishlist_items(db_path, wl_id, category=category, only_uncategorized=only_uncat)
    if not items:
        items = await get_wishlist_items(db_path, wl_id)
        safe_token = "ALL"

    if not items:
        await callback.answer("Бажанку не знайдено.", show_alert=True)
        return

    found_idx = next((i for i, it in enumerate(items) if it["id"] == item_id), index % len(items))
    await _render_owner_card(callback, items[found_idx], wl_id, safe_token, found_idx, len(items))
    await callback.answer()


@router.callback_query(EditItemFSM.choose_field, F.data.startswith("edit_field:"))
async def cb_edit_choose_field(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    field = callback.data.split(":")[1]
    data = await state.get_data()
    wl_id = data["wishlist_id"]

    if field == "category":
        existing = await get_wishlist_categories(db_path, wl_id)
        await state.update_data(cat_choices=existing)
        await state.set_state(EditItemFSM.choose_category)
        await callback.message.edit_reply_markup(reply_markup=get_edit_category_pick_kb(existing))
        await callback.answer()
        return

    await state.update_data(edit_field=field)
    await state.set_state(EditItemFSM.waiting_value)

    prompts = {
        "title": ("✍️ Введіть нову <b>назву</b> бажанки:", get_step_back_kb()),
        "price": ("💰 Введіть нову <b>орієнтовну ціну</b> або натисніть «🗑 Очистити поле»:", get_edit_clear_kb()),
        "photo": ("🖼 Надішліть нове <b>фото товару</b> або натисніть «🗑 Очистити поле»:", get_edit_clear_kb()),
        "url": ("🔗 Надішліть нове <b>посилання на товар</b> або натисніть «🗑 Очистити поле»:", get_edit_clear_kb()),
        "comment": ("💬 Введіть новий <b>коментар</b> або натисніть «🗑 Очистити поле»:", get_edit_clear_kb()),
    }
    prompt_text, kb = prompts[field]
    await replace_bot_screen(
        callback.bot,
        callback.message.chat.id,
        prompt_text,
        reply_markup=kb,
        extra_delete_id=callback.message.message_id,
    )
    await callback.answer()


@router.callback_query(EditItemFSM.choose_category, F.data == "edit_back_menu")
async def cb_edit_cat_back_to_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditItemFSM.choose_field)
    await callback.message.edit_reply_markup(reply_markup=get_edit_item_fields_kb())
    await callback.answer()


@router.callback_query(EditItemFSM.choose_category, F.data.startswith("edit_pick_cat:"))
async def cb_edit_pick_category(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    token = callback.data.split(":", 1)[1]
    if token == "CUSTOM":
        await state.set_state(EditItemFSM.custom_category)
        await replace_bot_screen(
            callback.bot,
            callback.message.chat.id,
            "✍️ Введіть нову назву категорії:",
            reply_markup=get_step_back_kb(),
            extra_delete_id=callback.message.message_id,
        )
        await callback.answer()
        return

    data = await state.get_data()
    wl_id, item_id, old_token = data["wishlist_id"], data["item_id"], data["cat_token"]
    choices: list[str] = data.get("cat_choices") or []

    new_cat: str | None = None
    if token != "NONE":
        try:
            idx = int(token)
            if 0 <= idx < len(choices):
                new_cat = choices[idx]
        except ValueError:
            pass

    await update_item_field(db_path, item_id, "category", new_cat)
    await state.clear()

    new_categories = await get_wishlist_categories(db_path, wl_id)
    new_token = _resolve_token_after_category_change(new_categories, old_token, new_cat)
    category, only_uncat, safe_token, _ = _resolve_category_filter(new_categories, new_token)
    items = await get_wishlist_items(db_path, wl_id, category=category, only_uncategorized=only_uncat)
    found_idx = next((i for i, it in enumerate(items) if it["id"] == item_id), 0)

    await _render_owner_card(callback, items[found_idx], wl_id, safe_token, found_idx, len(items))
    await callback.answer("✅ Категорію оновлено!")


@router.message(EditItemFSM.custom_category, F.text == "⬅️ Назад")
async def edit_custom_cat_back(
    message: Message, state: FSMContext, db_path: str
) -> None:
    await delete_user_message(message)
    data = await state.get_data()
    item = await get_item_by_id(db_path, data["item_id"])
    existing = await get_wishlist_categories(db_path, data["wishlist_id"])
    await state.update_data(cat_choices=existing)
    await state.set_state(EditItemFSM.choose_category)

    if item:
        await _send_edit_menu_message(
            message, item, "✏️ <b>Оберіть категорію:</b>", get_edit_category_pick_kb(existing)
        )


@router.message(EditItemFSM.custom_category)
async def process_edit_custom_category(
    message: Message, state: FSMContext, db_path: str
) -> None:
    await delete_user_message(message)
    cat = (message.text or "").strip()
    if len(cat) < 2 or len(cat) > 40:
        await replace_bot_screen(
            message.bot,
            message.chat.id,
            "Назва категорії має містити від 2 до 40 символів. Спробуйте ще раз:",
            reply_markup=get_step_back_kb(),
        )
        return

    data = await state.get_data()
    wl_id, item_id, old_token = data["wishlist_id"], data["item_id"], data["cat_token"]

    await update_item_field(db_path, item_id, "category", cat)
    await state.clear()

    new_categories = await get_wishlist_categories(db_path, wl_id)
    new_token = _resolve_token_after_category_change(new_categories, old_token, cat)
    category, only_uncat, safe_token, _ = _resolve_category_filter(new_categories, new_token)
    items = await get_wishlist_items(db_path, wl_id, category=category, only_uncategorized=only_uncat)
    found_idx = next((i for i, it in enumerate(items) if it["id"] == item_id), 0)

    await _send_owner_card_with_status(
        message,
        f"✅ Категорію змінено на <b>«{escape(cat)}»</b>!",
        items[found_idx],
        wl_id,
        safe_token,
        found_idx,
        len(items),
    )


@router.message(EditItemFSM.waiting_value, F.text == "⬅️ Назад")
async def edit_value_step_back(
    message: Message, state: FSMContext, db_path: str
) -> None:
    await delete_user_message(message)
    data = await state.get_data()
    item = await get_item_by_id(db_path, data["item_id"])
    await state.set_state(EditItemFSM.choose_field)

    if item:
        await _send_edit_menu_message(
            message, item, "✏️ <b>Оберіть, що саме хочете змінити:</b>", get_edit_item_fields_kb()
        )


@router.message(EditItemFSM.waiting_value)
async def process_edit_field_value(
    message: Message, state: FSMContext, db_path: str
) -> None:
    is_clear = message.text == "🗑 Очистити поле"
    raw_text = (message.text or "").strip()
    photo_file_id = message.photo[-1].file_id if message.photo else None
    await delete_user_message(message)

    data = await state.get_data()
    wl_id, item_id, cat_token, field = data["wishlist_id"], data["item_id"], data["cat_token"], data["edit_field"]
    chat_id = message.chat.id

    db_column = "photo_id" if field == "photo" else field
    new_value: str | None = None

    if is_clear:
        if field == "title":
            await replace_bot_screen(
                message.bot,
                chat_id,
                "Назва не може бути порожньою. Введіть нову назву:",
                reply_markup=get_step_back_kb(),
            )
            return
        new_value = None
    elif field == "title":
        if len(raw_text) < 2:
            await replace_bot_screen(
                message.bot,
                chat_id,
                "Назва занадто коротка. Введіть нову назву товару:",
                reply_markup=get_step_back_kb(),
            )
            return
        new_value = raw_text
    elif field == "price":
        if not raw_text:
            await replace_bot_screen(
                message.bot,
                chat_id,
                "Введіть ціну або натисніть «🗑 Очистити поле»:",
                reply_markup=get_edit_clear_kb(),
            )
            return
        new_value = raw_text
    elif field == "comment":
        if not raw_text:
            await replace_bot_screen(
                message.bot,
                chat_id,
                "Введіть коментар або натисніть «🗑 Очистити поле»:",
                reply_markup=get_edit_clear_kb(),
            )
            return
        new_value = raw_text
    elif field == "url":
        extracted = extract_url(raw_text)
        if not extracted:
            await replace_bot_screen(
                message.bot,
                chat_id,
                "Введіть коректне посилання або натисніть «🗑 Очистити поле»:",
                reply_markup=get_edit_clear_kb(),
            )
            return
        new_value = extracted
    elif field == "photo":
        if not photo_file_id:
            await replace_bot_screen(
                message.bot,
                chat_id,
                "Надішліть зображення або натисніть «🗑 Очистити поле»:",
                reply_markup=get_edit_clear_kb(),
            )
            return
        new_value = photo_file_id

    await update_item_field(db_path, item_id, db_column, new_value)
    await state.clear()

    categories = await get_wishlist_categories(db_path, wl_id)
    category, only_uncat, safe_token, _ = _resolve_category_filter(categories, cat_token)
    items = await get_wishlist_items(db_path, wl_id, category=category, only_uncategorized=only_uncat)
    if not items:
        items = await get_wishlist_items(db_path, wl_id)
        safe_token = "ALL"

    found_idx = next((i for i, it in enumerate(items) if it["id"] == item_id), 0)

    await _send_owner_card_with_status(
        message,
        "✅ Зміни збережено!",
        items[found_idx],
        wl_id,
        safe_token,
        found_idx,
        len(items),
    )


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()