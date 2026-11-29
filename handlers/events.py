from datetime import datetime
from html import escape
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery

from db.queries import (
    create_event,
    get_user_events,
    delete_event,
    get_saved_wishlists,
)
from keyboards.reply import get_main_menu, get_cancel_kb, get_step_back_kb
from keyboards.inline import get_events_kb, get_event_wishlist_link_kb
from services.scheduler import check_and_send_reminders
from services.ui_cleaner import (
    delete_user_message,
    clear_bot_ui,
    track_bot_message,
    replace_bot_screen,
    set_main_menu_anchor,
    has_override_keyboard,
)

router = Router(name="events")


class AddEventFSM(StatesGroup):
    title = State()
    date_input = State()
    wishlist_link = State()


def parse_day_month(text: str) -> tuple[int, int] | None:
    parts = text.strip().split(".")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    day, month = int(parts[0]), int(parts[1])
    try:
        datetime(2024, month, day)
    except ValueError:
        return None
    return day, month


def _format_events_list(events: list[dict]) -> str:
    if not events:
        return (
            "📅 <b>Календар важливих подій порожній.</b>\n\n"
            "Додайте важливі дати — бот нагадає про них рівно за <b>2 тижні</b>."
        )

    lines = ["📅 <b>Ваші збережені події:</b>\n"]
    for ev in events:
        date_str = f"{ev['event_day']:02d}.{ev['event_month']:02d}"
        link_note = ""
        if ev.get("wishlist_id"):
            owner = ev.get("wishlist_owner") or "друг"
            link_note = f" (🎁 вішліст: {escape(owner)})"
        lines.append(f"• <b>{date_str}</b> — {escape(ev['title'])}{link_note}")

    lines.append("\nНатисніть на подію нижче, щоб видалити її, або додайте нову:")
    return "\n".join(lines)


async def _send_event_saved_screen(
    message: Message, title: str, day: int, month: int, events: list[dict]
) -> None:
    chat_id = message.chat.id
    await clear_bot_ui(message.bot, chat_id)

    await set_main_menu_anchor(
        message.bot,
        chat_id,
        f"✅ Подію <b>«{escape(title)}»</b> ({day:02d}.{month:02d}) збережено!\n"
        "Нагадування прийде рівно за <b>2 тижні</b> до дати.",
        reply_markup=get_main_menu(),
    )

    m2 = await message.answer(
        _format_events_list(events),
        reply_markup=get_events_kb(events),
    )
    track_bot_message(chat_id, m2.message_id)


@router.message(F.text == "📅 Календар подій")
async def show_events_calendar(message: Message, state: FSMContext, db_path: str) -> None:
    await delete_user_message(message)
    await state.clear()
    events = await get_user_events(db_path, message.from_user.id)
    await replace_bot_screen(
        message.bot,
        message.chat.id,
        _format_events_list(events),
        reply_markup=get_events_kb(events),
    )


@router.callback_query(StateFilter("*"), F.data == "nav:events")
async def cb_nav_events(callback: CallbackQuery, state: FSMContext, db_path: str) -> None:
    await state.clear()
    events = await get_user_events(db_path, callback.from_user.id)
    text = _format_events_list(events)
    kb = get_events_kb(events)
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id

    if not callback.message.photo and not has_override_keyboard(chat_id):
        await callback.message.edit_text(text, reply_markup=kb)
        await clear_bot_ui(callback.bot, chat_id, keep_message_id=msg_id)
    else:
        await replace_bot_screen(callback.bot, chat_id, text, reply_markup=kb, extra_delete_id=msg_id)
    await callback.answer()


@router.callback_query(F.data == "ev_create")
async def cb_start_create_event(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddEventFSM.title)
    await replace_bot_screen(
        callback.bot,
        callback.message.chat.id,
        "✍️ Введіть назву події:",
        reply_markup=get_cancel_kb(),
        extra_delete_id=callback.message.message_id,
    )
    await callback.answer()


@router.message(AddEventFSM.title)
async def process_event_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    await delete_user_message(message)
    chat_id = message.chat.id

    if len(title) < 2 or len(title) > 80:
        await replace_bot_screen(
            message.bot,
            chat_id,
            "Назва події має містити від 2 до 80 символів. Спробуйте ще раз:",
            reply_markup=get_cancel_kb(),
        )
        return

    await state.update_data(title=title)
    await state.set_state(AddEventFSM.date_input)
    await replace_bot_screen(
        message.bot,
        chat_id,
        "📆 Введіть дату події у форматі <b>ДД.ММ</b>:",
        reply_markup=get_step_back_kb(),
    )


@router.message(AddEventFSM.date_input, F.text == "⬅️ Назад")
async def back_to_event_title(message: Message, state: FSMContext) -> None:
    await delete_user_message(message)
    await state.set_state(AddEventFSM.title)
    await replace_bot_screen(
        message.bot,
        message.chat.id,
        "✍️ Введіть назву події:",
        reply_markup=get_cancel_kb(),
    )


@router.callback_query(AddEventFSM.wishlist_link, F.data == "ev_back_date")
async def cb_back_to_event_date(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddEventFSM.date_input)
    await replace_bot_screen(
        callback.bot,
        callback.message.chat.id,
        "📆 Введіть дату події у форматі <b>ДД.ММ</b>:",
        reply_markup=get_step_back_kb(),
        extra_delete_id=callback.message.message_id,
    )
    await callback.answer()


@router.message(AddEventFSM.date_input)
async def process_event_date(message: Message, state: FSMContext, db_path: str) -> None:
    raw_text = message.text or ""
    await delete_user_message(message)
    chat_id = message.chat.id

    parsed = parse_day_month(raw_text)
    if not parsed:
        await replace_bot_screen(
            message.bot,
            chat_id,
            "⚠️ Некоректна дата. Введіть день і місяць у форматі <b>ДД.ММ</b>:",
            reply_markup=get_step_back_kb(),
        )
        return

    day, month = parsed
    data = await state.get_data()
    saved_wishlists = await get_saved_wishlists(db_path, message.from_user.id)

    if not saved_wishlists:
        await create_event(
            db_path=db_path,
            user_id=message.from_user.id,
            title=data["title"],
            event_day=day,
            event_month=month,
            wishlist_id=None,
        )
        await state.clear()
        events = await get_user_events(db_path, message.from_user.id)
        await _send_event_saved_screen(message, data["title"], day, month, events)
        return

    await state.update_data(event_day=day, event_month=month)
    await state.set_state(AddEventFSM.wishlist_link)
    await replace_bot_screen(
        message.bot,
        chat_id,
        "🎁 Бажаєте прив'язати до цієї події збережений вішліст друга, щоб одразу відкрити його з нагадування?",
        reply_markup=get_event_wishlist_link_kb(saved_wishlists),
    )


@router.callback_query(AddEventFSM.wishlist_link, F.data.startswith("ev_link_wl:"))
async def cb_link_wishlist_to_event(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    token = callback.data.split(":")[1]
    wishlist_id = None if token == "none" else int(token)

    data = await state.get_data()
    day, month, title = data["event_day"], data["event_month"], data["title"]

    await create_event(
        db_path=db_path,
        user_id=callback.from_user.id,
        title=title,
        event_day=day,
        event_month=month,
        wishlist_id=wishlist_id,
    )
    await state.clear()
    events = await get_user_events(db_path, callback.from_user.id)
    await _send_event_saved_screen(callback.message, title, day, month, events)
    await callback.answer()


@router.callback_query(F.data.startswith("ev_del:"))
async def cb_delete_event(callback: CallbackQuery, db_path: str) -> None:
    event_id = int(callback.data.split(":")[1])
    await delete_event(db_path, event_id, callback.from_user.id)
    events = await get_user_events(db_path, callback.from_user.id)

    await callback.answer("Подію видалено 🗑")
    await callback.message.edit_text(_format_events_list(events), reply_markup=get_events_kb(events))
    await clear_bot_ui(
        callback.bot,
        callback.message.chat.id,
        keep_message_id=callback.message.message_id,
    )


@router.callback_query(F.data == "ev_test_reminders")
async def cb_test_reminders(callback: CallbackQuery, db_path: str) -> None:
    sent_count = await check_and_send_reminders(callback.bot, db_path)
    if isinstance(sent_count, int):
        if sent_count > 0:
            await callback.answer(f"🔔 Надіслано нагадувань: {sent_count}", show_alert=True)
        else:
            await callback.answer(
                "ℹ️ На сьогодні немає подій, до яких залишилось рівно 2 тижні.",
                show_alert=True,
            )
    else:
        await callback.answer("🔔 Перевірку нагадувань виконано!", show_alert=True)