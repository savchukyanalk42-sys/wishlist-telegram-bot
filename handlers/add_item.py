from html import escape
from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery, BufferedInputFile

from db.queries import (
    get_or_create_main_wishlist,
    get_wishlist_by_id,
    get_wishlist_categories,
    get_wishlist_category_counts,
    get_wishlist_items,
    add_item,
)
from keyboards.reply import get_main_menu, get_step_back_kb, get_skip_kb
from keyboards.inline import (
    get_add_mode_kb,
    get_category_pick_kb,
    get_single_wishlist_kb,
    get_main_menu_inline_kb,
)
from services.parser import fetch_product_info, extract_url
from services.ui_cleaner import (
    delete_user_message,
    clear_bot_ui,
    track_bot_message,
    replace_bot_screen,
    set_main_menu_anchor,
    has_override_keyboard,
)

router = Router(name="add_item")


class AddItemFSM(StatesGroup):
    choose_mode = State()
    url_input = State()
    title = State()
    photo = State()
    price = State()
    manual_url = State()
    comment = State()
    category = State()
    custom_category = State()


@router.message(StateFilter("*"), F.text == "❌ Скасувати")
async def cancel_any_fsm(message: Message, state: FSMContext) -> None:
    await delete_user_message(message)
    current_state = await state.get_state()
    await state.clear()
    chat_id = message.chat.id

    status = "Головне меню:" if current_state is None else "❌ Дію скасовано."
    await clear_bot_ui(message.bot, chat_id)
    await set_main_menu_anchor(message.bot, chat_id, status, reply_markup=get_main_menu())

    menu_msg = await message.answer(
        "🏠 <b>Головне меню</b>\n\nОберіть потрібний розділ нижче:",
        reply_markup=get_main_menu_inline_kb(),
    )
    track_bot_message(chat_id, menu_msg.message_id)


@router.message(F.text == "➕ Додати бажанку")
async def start_add_item_menu(message: Message, state: FSMContext, db_path: str) -> None:
    await delete_user_message(message)
    await state.clear()
    wl = await get_or_create_main_wishlist(db_path, message.from_user.id, message.from_user.full_name)
    await state.update_data(wishlist_id=wl["id"])
    await state.set_state(AddItemFSM.choose_mode)

    await replace_bot_screen(
        message.bot,
        message.chat.id,
        "➕ <b>Додавання бажанки у ваш вішліст</b>\n\nОберіть спосіб заповнення картки:",
        reply_markup=get_add_mode_kb(wl["id"]),
    )


@router.callback_query(StateFilter("*"), F.data == "nav:add_item")
async def cb_nav_add_item(callback: CallbackQuery, state: FSMContext, db_path: str) -> None:
    await state.clear()
    wl = await get_or_create_main_wishlist(
        db_path, callback.from_user.id, callback.from_user.full_name
    )
    await state.update_data(wishlist_id=wl["id"])
    await state.set_state(AddItemFSM.choose_mode)

    text = "➕ <b>Додавання бажанки у ваш вішліст</b>\n\nОберіть спосіб заповнення картки:"
    kb = get_add_mode_kb(wl["id"])
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if not callback.message.photo and not has_override_keyboard(chat_id):
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    else:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    await callback.answer()


@router.callback_query(F.data.startswith("add_to_wl:"))
async def cb_select_wishlist_for_item(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    await state.clear()
    await state.update_data(wishlist_id=wl_id)
    await state.set_state(AddItemFSM.choose_mode)

    text = "➕ <b>Додавання бажанки у ваш вішліст</b>\n\nОберіть спосіб заповнення картки:"
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    if callback.message.photo:
        await replace_bot_screen(
            callback.bot, chat_id, text, reply_markup=get_add_mode_kb(wl_id), extra_delete_id=msg_id
        )
    else:
        await callback.message.edit_text(text, reply_markup=get_add_mode_kb(wl_id))
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    await callback.answer()


@router.callback_query(AddItemFSM.choose_mode, F.data == "add_mode:url")
async def cb_mode_url(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddItemFSM.url_input)
    await replace_bot_screen(
        callback.bot,
        callback.message.chat.id,
        "🔗 Надішліть посилання на товар:",
        reply_markup=get_step_back_kb(),
        extra_delete_id=callback.message.message_id,
    )
    await callback.answer()


@router.callback_query(AddItemFSM.choose_mode, F.data == "add_mode:manual")
async def cb_mode_manual(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(flow="manual")
    await state.set_state(AddItemFSM.title)
    await replace_bot_screen(
        callback.bot,
        callback.message.chat.id,
        "✍️ Введіть назву бажаного подарунка:",
        reply_markup=get_step_back_kb(),
        extra_delete_id=callback.message.message_id,
    )
    await callback.answer()


@router.message(AddItemFSM.url_input, F.text == "⬅️ Назад")
@router.message(AddItemFSM.title, F.text == "⬅️ Назад")
async def back_to_choose_mode(message: Message, state: FSMContext) -> None:
    await delete_user_message(message)
    data = await state.get_data()
    wl_id = data["wishlist_id"]
    chat_id = message.chat.id
    await state.set_state(AddItemFSM.choose_mode)

    await clear_bot_ui(message.bot, chat_id)
    await set_main_menu_anchor(
        message.bot, chat_id, "Повертаємось до вибору способу:", reply_markup=get_main_menu()
    )

    m2 = await message.answer(
        "➕ <b>Додавання бажанки у ваш вішліст</b>\n\nОберіть спосіб заповнення картки:",
        reply_markup=get_add_mode_kb(wl_id),
    )
    track_bot_message(chat_id, m2.message_id)


@router.message(AddItemFSM.photo, F.text == "⬅️ Назад")
async def back_to_title(message: Message, state: FSMContext) -> None:
    await delete_user_message(message)
    await state.set_state(AddItemFSM.title)
    await replace_bot_screen(
        message.bot,
        message.chat.id,
        "✍️ Введіть назву бажаного подарунка:",
        reply_markup=get_step_back_kb(),
    )


@router.message(AddItemFSM.price, F.text == "⬅️ Назад")
async def back_from_price(message: Message, state: FSMContext) -> None:
    await delete_user_message(message)
    data = await state.get_data()
    if data.get("flow") == "opengraph":
        await state.set_state(AddItemFSM.url_input)
        await replace_bot_screen(
            message.bot,
            message.chat.id,
            "🔗 Надішліть посилання на товар:",
            reply_markup=get_step_back_kb(),
        )
    else:
        await state.set_state(AddItemFSM.photo)
        await replace_bot_screen(
            message.bot,
            message.chat.id,
            "🖼 Надішліть <b>фото товару</b> або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )


@router.message(AddItemFSM.manual_url, F.text == "⬅️ Назад")
async def back_to_price_from_url(message: Message, state: FSMContext) -> None:
    await delete_user_message(message)
    await state.set_state(AddItemFSM.price)
    await replace_bot_screen(
        message.bot,
        message.chat.id,
        "💰 Вкажіть <b>орієнтовну ціну</b> або натисніть «Пропустити»:",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.comment, F.text == "⬅️ Назад")
async def back_from_comment(message: Message, state: FSMContext) -> None:
    await delete_user_message(message)
    data = await state.get_data()
    if data.get("flow") == "opengraph":
        await state.set_state(AddItemFSM.price)
        await replace_bot_screen(
            message.bot,
            message.chat.id,
            "💰 Вкажіть <b>орієнтовну ціну</b> або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )
    else:
        await state.set_state(AddItemFSM.manual_url)
        await replace_bot_screen(
            message.bot,
            message.chat.id,
            "🔗 Вставте <b>посилання на товар</b> або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )


@router.callback_query(AddItemFSM.category, F.data == "add_back_comment")
async def back_from_category_to_comment(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddItemFSM.comment)
    await replace_bot_screen(
        callback.bot,
        callback.message.chat.id,
        "💬 Додайте <b>коментар</b> або натисніть «Пропустити»:",
        reply_markup=get_skip_kb(),
        extra_delete_id=callback.message.message_id,
    )
    await callback.answer()


@router.message(AddItemFSM.custom_category, F.text == "⬅️ Назад")
async def back_to_category_pick(message: Message, state: FSMContext, db_path: str) -> None:
    await delete_user_message(message)
    data = await state.get_data()
    existing = await get_wishlist_categories(db_path, data["wishlist_id"])
    await state.update_data(cat_choices=existing)
    await state.set_state(AddItemFSM.category)
    await replace_bot_screen(
        message.bot,
        message.chat.id,
        "🏷 Оберіть категорію або натисніть <b>«⏭ Без категорії»</b>:",
        reply_markup=get_category_pick_kb(existing),
    )


@router.message(AddItemFSM.url_input)
async def process_opengraph_url(message: Message, state: FSMContext) -> None:
    raw_text = (message.text or "").strip()
    await delete_user_message(message)
    chat_id = message.chat.id

    extracted = extract_url(raw_text)
    if not extracted:
        await replace_bot_screen(
            message.bot,
            chat_id,
            "Не бачу посилання в повідомленні. Надішліть коректне посилання:",
            reply_markup=get_step_back_kb(),
        )
        return

    wait_msg = await message.answer("⏳ Зчитую інформацію про товар за посиланням...")
    product = await fetch_product_info(raw_text)
    try:
        await wait_msg.delete()
    except TelegramBadRequest:
        pass

    final_url = product.extracted_url or extracted

    if not product.success or not product.title:
        await state.update_data(flow="manual", url=final_url)
        await state.set_state(AddItemFSM.title)
        await replace_bot_screen(
            message.bot,
            chat_id,
            "⚠️ Сайт заблокував автоматичне зчитування або не містить OpenGraph-тегів.\n"
            "Посилання збережено! Введіть <b>назву товару</b> вручну:",
            reply_markup=get_step_back_kb(),
        )
        return

    await state.update_data(flow="opengraph", title=product.title, photo_id=None, url=final_url)
    await state.set_state(AddItemFSM.price)

    preview_text = (
        f"✅ <b>Знайдено товар:</b>\n🎁 {escape(product.title)}\n\n"
        "💰 Вкажіть <b>орієнтовну ціну</b> або натисніть «Пропустити»:"
    )

    if product.image_bytes:
        sent = await replace_bot_screen(
            message.bot,
            chat_id,
            preview_text,
            reply_markup=get_skip_kb(),
            photo=BufferedInputFile(product.image_bytes, filename="product.jpg"),
        )
        if sent.photo:
            await state.update_data(photo_id=sent.photo[-1].file_id)
        return

    if product.image_url:
        sent = await replace_bot_screen(
            message.bot,
            chat_id,
            preview_text,
            reply_markup=get_skip_kb(),
            photo=product.image_url,
        )
        if sent.photo:
            await state.update_data(photo_id=sent.photo[-1].file_id)
        return

    await replace_bot_screen(message.bot, chat_id, preview_text, reply_markup=get_skip_kb())


@router.message(AddItemFSM.title)
async def process_manual_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    await delete_user_message(message)
    chat_id = message.chat.id

    if len(title) < 2:
        await replace_bot_screen(
            message.bot,
            chat_id,
            "Назва занадто коротка. Введіть назву товару:",
            reply_markup=get_step_back_kb(),
        )
        return

    await state.update_data(title=title)
    await state.set_state(AddItemFSM.photo)
    await replace_bot_screen(
        message.bot,
        chat_id,
        "🖼 Надішліть <b>фото товару</b> або натисніть «Пропустити»:",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.photo)
async def process_manual_photo(message: Message, state: FSMContext) -> None:
    photo_id = message.photo[-1].file_id if message.photo else None
    is_skip = message.text == "⏭ Пропустити"
    await delete_user_message(message)
    chat_id = message.chat.id

    if photo_id:
        await state.update_data(photo_id=photo_id)
    elif is_skip:
        await state.update_data(photo_id=None)
    else:
        await replace_bot_screen(
            message.bot,
            chat_id,
            "Надішліть зображення або натисніть кнопку «⏭ Пропустити»:",
            reply_markup=get_skip_kb(),
        )
        return

    await state.set_state(AddItemFSM.price)
    await replace_bot_screen(
        message.bot,
        chat_id,
        "💰 Вкажіть <b>орієнтовну ціну</b> або натисніть «Пропустити»:",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.price)
async def process_price(message: Message, state: FSMContext) -> None:
    is_skip = message.text == "⏭ Пропустити"
    price = None if is_skip else (message.text or "").strip()
    await delete_user_message(message)
    chat_id = message.chat.id

    await state.update_data(price=price)
    data = await state.get_data()

    if data.get("url"):
        await state.set_state(AddItemFSM.comment)
        await replace_bot_screen(
            message.bot,
            chat_id,
            "💬 Додайте <b>коментар</b> або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )
    else:
        await state.set_state(AddItemFSM.manual_url)
        await replace_bot_screen(
            message.bot,
            chat_id,
            "🔗 Вставте <b>посилання на товар</b> або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )


@router.message(AddItemFSM.manual_url)
async def process_manual_url(message: Message, state: FSMContext) -> None:
    is_skip = message.text == "⏭ Пропустити"
    raw_text = message.text or ""
    await delete_user_message(message)
    chat_id = message.chat.id

    if is_skip:
        await state.update_data(url=None)
    else:
        extracted = extract_url(raw_text)
        if not extracted:
            await replace_bot_screen(
                message.bot,
                chat_id,
                "Введіть коректне посилання або натисніть «⏭ Пропустити»:",
                reply_markup=get_skip_kb(),
            )
            return
        await state.update_data(url=extracted)

    await state.set_state(AddItemFSM.comment)
    await replace_bot_screen(
        message.bot,
        chat_id,
        "💬 Додайте <b>коментар</b> або натисніть «Пропустити»:",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.comment)
async def process_comment_ask_category(
    message: Message, state: FSMContext, db_path: str
) -> None:
    is_skip = message.text == "⏭ Пропустити"
    comment = None if is_skip else (message.text or "").strip()
    await delete_user_message(message)
    chat_id = message.chat.id

    await state.update_data(comment=comment)
    data = await state.get_data()
    existing = await get_wishlist_categories(db_path, data["wishlist_id"])
    await state.update_data(cat_choices=existing)
    await state.set_state(AddItemFSM.category)

    await replace_bot_screen(
        message.bot,
        chat_id,
        "🏷 За бажанням додайте категорію або натисніть <b>«⏭ Без категорії»</b>:",
        reply_markup=get_category_pick_kb(existing),
    )


async def _finalize_item_save(
    message: Message, state: FSMContext, db_path: str, category: str | None
) -> None:
    data = await state.get_data()
    wl_id = data["wishlist_id"]
    chat_id = message.chat.id

    await add_item(
        db_path=db_path,
        wishlist_id=wl_id,
        title=data["title"],
        category=category,
        price=data.get("price"),
        url=data.get("url"),
        photo_id=data.get("photo_id"),
        comment=data.get("comment"),
    )
    await state.clear()

    all_items = await get_wishlist_items(db_path, wl_id)
    cat_counts, uncat_cnt = await get_wishlist_category_counts(db_path, wl_id)

    await clear_bot_ui(message.bot, chat_id)
    cat_note = f" у категорію <b>«{escape(category)}»</b>" if category else ""
    await set_main_menu_anchor(
        message.bot,
        chat_id,
        f"✅ Бажанку <b>«{escape(data['title'])}»</b> додано{cat_note}!",
        reply_markup=get_main_menu(),
    )

    m2 = await message.answer(
        f"🎁 <b>Ваш вішліст</b>\n📦 Усього бажанок: <b>{len(all_items)}</b>",
        reply_markup=get_single_wishlist_kb(wl_id, len(all_items), cat_counts, uncat_cnt),
    )
    track_bot_message(chat_id, m2.message_id)


@router.callback_query(AddItemFSM.category, F.data.startswith("pick_cat:"))
async def cb_pick_category(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    token = callback.data.split(":", 1)[1]
    if token == "NONE":
        await callback.answer()
        await _finalize_item_save(callback.message, state, db_path, None)
        return

    if token == "CUSTOM":
        await state.set_state(AddItemFSM.custom_category)
        await replace_bot_screen(
            callback.bot,
            callback.message.chat.id,
            "✍️ Введіть назву категорії:",
            reply_markup=get_step_back_kb(),
            extra_delete_id=callback.message.message_id,
        )
        await callback.answer()
        return

    data = await state.get_data()
    choices: list[str] = data.get("cat_choices") or []
    category: str | None = None
    try:
        idx = int(token)
        if 0 <= idx < len(choices):
            category = choices[idx]
    except ValueError:
        pass

    await callback.answer()
    await _finalize_item_save(callback.message, state, db_path, category)


@router.message(AddItemFSM.custom_category)
async def process_custom_category(
    message: Message, state: FSMContext, db_path: str
) -> None:
    cat = (message.text or "").strip()
    await delete_user_message(message)

    if len(cat) < 2 or len(cat) > 40:
        await replace_bot_screen(
            message.bot,
            message.chat.id,
            "Назва категорії має містити від 2 до 40 символів. Спробуйте ще раз:",
            reply_markup=get_step_back_kb(),
        )
        return

    await _finalize_item_save(message, state, db_path, cat)