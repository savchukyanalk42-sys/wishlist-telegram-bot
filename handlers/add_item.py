from html import escape
from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery, BufferedInputFile

from db.queries import get_user_wishlists, get_wishlist_by_id, add_item
from keyboards.reply import get_main_menu, get_step_back_kb, get_skip_kb
from keyboards.inline import (
    get_choose_wishlist_for_item_kb,
    get_add_mode_kb,
    get_wishlist_manage_kb,
)
from services.parser import fetch_product_info, extract_url

router = Router(name="add_item")


class AddItemFSM(StatesGroup):
    choose_mode = State()
    url_input = State()
    title = State()
    photo = State()
    price = State()
    manual_url = State()
    comment = State()


@router.message(StateFilter("*"), F.text == "❌ Скасувати")
async def cancel_any_fsm(message: Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    await state.clear()
    if current_state is None:
        await message.answer("Головне меню:", reply_markup=get_main_menu())
        return
    await message.answer("❌ Дію скасовано. Повертаємось у головне меню.", reply_markup=get_main_menu())


@router.callback_query(F.data == "nav_close")
async def cb_close_inline_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    try:
        await callback.message.delete()
    except TelegramBadRequest:
        pass
    await callback.answer()


@router.message(F.text == "➕ Додати бажанку")
async def start_add_item_menu(message: Message, state: FSMContext, db_path: str) -> None:
    await state.clear()
    wishlists = await get_user_wishlists(db_path, message.from_user.id)
    if not wishlists:
        await message.answer(
            "Спочатку створіть хоча б один вішліст, куди ми додамо бажанку:",
            reply_markup=get_choose_wishlist_for_item_kb([]),
        )
        return

    await message.answer(
        "🎁 Оберіть вішліст, до якого хочете додати бажанку:",
        reply_markup=get_choose_wishlist_for_item_kb(wishlists),
    )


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
    await state.update_data(wishlist_id=wl_id, wishlist_title=wl["title"])
    await state.set_state(AddItemFSM.choose_mode)

    text = (
        f"➕ Додавання бажанки у список <b>«{escape(wl['title'])}»</b>.\n\n"
        "Оберіть спосіб заповнення картки:"
    )
    if callback.message.photo:
        await callback.message.answer(text, reply_markup=get_add_mode_kb(wl_id))
        await callback.message.delete()
    else:
        await callback.message.edit_text(text, reply_markup=get_add_mode_kb(wl_id))
    await callback.answer()


@router.callback_query(AddItemFSM.choose_mode, F.data == "add_mode:url")
async def cb_mode_url(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddItemFSM.url_input)
    await callback.message.answer(
        "🔗 Надішліть посилання (або поділіться товаром із додатка магазину):",
        reply_markup=get_step_back_kb(),
    )
    await callback.answer()


@router.callback_query(AddItemFSM.choose_mode, F.data == "add_mode:manual")
async def cb_mode_manual(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(flow="manual")
    await state.set_state(AddItemFSM.title)
    await callback.message.answer(
        "✍️ Введіть назву бажаного подарунка:",
        reply_markup=get_step_back_kb(),
    )
    await callback.answer()


# --- ОБРОБКА КНОПКИ «⬅️ Назад» НА КОЖНОМУ КРОЦІ ---


@router.message(AddItemFSM.url_input, F.text == "⬅️ Назад")
@router.message(AddItemFSM.title, F.text == "⬅️ Назад")
async def back_to_choose_mode(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    wl_id = data["wishlist_id"]
    wl_title = data["wishlist_title"]
    await state.set_state(AddItemFSM.choose_mode)
    await message.answer("Повертаємось до вибору способу:", reply_markup=get_main_menu())
    await message.answer(
        f"➕ Додавання бажанки у список <b>«{escape(wl_title)}»</b>.\n\n"
        "Оберіть спосіб заповнення картки:",
        reply_markup=get_add_mode_kb(wl_id),
    )


@router.message(AddItemFSM.photo, F.text == "⬅️ Назад")
async def back_to_title(message: Message, state: FSMContext) -> None:
    await state.set_state(AddItemFSM.title)
    await message.answer(
        "✍️ Введіть назву бажаного подарунка:",
        reply_markup=get_step_back_kb(),
    )


@router.message(AddItemFSM.price, F.text == "⬅️ Назад")
async def back_from_price(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if data.get("flow") == "opengraph":
        await state.set_state(AddItemFSM.url_input)
        await message.answer(
            "🔗 Надішліть нове посилання на товар:",
            reply_markup=get_step_back_kb(),
        )
    else:
        await state.set_state(AddItemFSM.photo)
        await message.answer(
            "🖼 Надішліть <b>фото товару</b> або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )


@router.message(AddItemFSM.manual_url, F.text == "⬅️ Назад")
async def back_to_price_from_url(message: Message, state: FSMContext) -> None:
    await state.set_state(AddItemFSM.price)
    await message.answer(
        "💰 Вкажіть <b>орієнтовну ціну</b> (або натисніть «Пропустити»):",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.comment, F.text == "⬅️ Назад")
async def back_from_comment(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if data.get("flow") == "opengraph":
        await state.set_state(AddItemFSM.price)
        await message.answer(
            "💰 Вкажіть <b>орієнтовну ціну</b> (або натисніть «Пропустити»):",
            reply_markup=get_skip_kb(),
        )
    else:
        await state.set_state(AddItemFSM.manual_url)
        await message.answer(
            "🔗 Вставте <b>посилання на магазин</b> (опціонально) або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )


# --- ОСНОВНІ КРОКИ ДОДАВАННЯ БАЖАНКИ ---


@router.message(AddItemFSM.url_input)
async def process_opengraph_url(message: Message, state: FSMContext) -> None:
    raw_text = (message.text or "").strip()
    extracted = extract_url(raw_text)
    if not extracted:
        await message.answer("Не бачу посилання в повідомленні. Надішліть URL товару (наприклад, https://...):")
        return

    wait_msg = await message.answer("⏳ Зчитую інформацію про товар за посиланням...")
    product = await fetch_product_info(raw_text)
    await wait_msg.delete()

    final_url = product.extracted_url or extracted

    if not product.success or not product.title:
        await state.update_data(flow="manual", url=final_url)
        await state.set_state(AddItemFSM.title)
        await message.answer(
            "⚠️ Сайт заблокував автоматичне зчитування або не містить OpenGraph-тегів.\n"
            "Посилання збережено! Введіть <b>назву товару</b> вручну:",
            reply_markup=get_step_back_kb(),
        )
        return

    await state.update_data(
        flow="opengraph",
        title=product.title,
        photo_id=None,
        url=final_url,
    )
    await state.set_state(AddItemFSM.price)

    preview_text = (
        f"✅ <b>Знайдено товар:</b>\n"
        f"🎁 {escape(product.title)}\n\n"
        "💰 Вкажіть <b>орієнтовну ціну</b> (наприклад, <i>1 500 грн</i>) або натисніть «Пропустити»:"
    )

    if product.image_bytes:
        try:
            sent = await message.answer_photo(
                photo=BufferedInputFile(product.image_bytes, filename="product.jpg"),
                caption=preview_text,
                reply_markup=get_skip_kb(),
            )
            await state.update_data(photo_id=sent.photo[-1].file_id)
            return
        except TelegramBadRequest:
            pass

    if product.image_url:
        try:
            sent = await message.answer_photo(
                photo=product.image_url,
                caption=preview_text,
                reply_markup=get_skip_kb(),
            )
            await state.update_data(photo_id=sent.photo[-1].file_id)
            return
        except TelegramBadRequest:
            pass

    await message.answer(preview_text, reply_markup=get_skip_kb())


@router.message(AddItemFSM.title)
async def process_manual_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) < 2:
        await message.answer("Назва занадто коротка. Введіть назву товару:")
        return

    await state.update_data(title=title)
    await state.set_state(AddItemFSM.photo)
    await message.answer(
        "🖼 Надішліть <b>фото товару</b> або натисніть «Пропустити»:",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.photo)
async def process_manual_photo(message: Message, state: FSMContext) -> None:
    if message.photo:
        await state.update_data(photo_id=message.photo[-1].file_id)
    elif message.text == "⏭ Пропустити":
        await state.update_data(photo_id=None)
    else:
        await message.answer("Надішліть зображення або натисніть кнопку «⏭ Пропустити»:")
        return

    await state.set_state(AddItemFSM.price)
    await message.answer(
        "💰 Вкажіть <b>орієнтовну ціну</b> (або натисніть «Пропустити»):",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.price)
async def process_price(message: Message, state: FSMContext) -> None:
    price = None if message.text == "⏭ Пропустити" else (message.text or "").strip()
    await state.update_data(price=price)

    data = await state.get_data()
    if data.get("url"):
        await state.set_state(AddItemFSM.comment)
        await message.answer(
            "💬 Додайте <b>коментар</b> (розмір, колір, об'єм тощо) або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )
    else:
        await state.set_state(AddItemFSM.manual_url)
        await message.answer(
            "🔗 Вставте <b>посилання на магазин</b> (опціонально) або натисніть «Пропустити»:",
            reply_markup=get_skip_kb(),
        )


@router.message(AddItemFSM.manual_url)
async def process_manual_url(message: Message, state: FSMContext) -> None:
    if message.text == "⏭ Пропустити":
        await state.update_data(url=None)
    else:
        extracted = extract_url(message.text or "")
        if not extracted:
            await message.answer("Введіть коректне посилання або натисніть «⏭ Пропустити»:")
            return
        await state.update_data(url=extracted)

    await state.set_state(AddItemFSM.comment)
    await message.answer(
        "💬 Додайте <b>коментар</b> (розмір, колір, побажання) або натисніть «Пропустити»:",
        reply_markup=get_skip_kb(),
    )


@router.message(AddItemFSM.comment)
async def process_comment_and_save(
    message: Message, state: FSMContext, db_path: str
) -> None:
    comment = None if message.text == "⏭ Пропустити" else (message.text or "").strip()
    data = await state.get_data()

    await add_item(
        db_path=db_path,
        wishlist_id=data["wishlist_id"],
        title=data["title"],
        price=data.get("price"),
        url=data.get("url"),
        photo_id=data.get("photo_id"),
        comment=comment,
    )
    wl_id = data["wishlist_id"]
    wl_title = data["wishlist_title"]
    await state.clear()

    await message.answer(
        f"✅ Бажанку <b>«{escape(data['title'])}»</b> додано до списку <b>«{escape(wl_title)}»</b>!",
        reply_markup=get_main_menu(),
    )
    await message.answer(
        "Що робимо далі?",
        reply_markup=get_wishlist_manage_kb(wl_id, 1),
    )