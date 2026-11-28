import re
from datetime import date, timedelta
from html import escape
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery

from db.queries import (
    create_event,
    get_user_events,
    delete_event,
    get_saved_wishlists,
)
from keyboards.reply import get_main_menu, get_cancel_kb
from keyboards.inline import get_events_kb, get_event_wishlist_link_kb
from services.scheduler import check_and_send_reminders

router = Router(name="events")

DATE_PATTERN = re.compile(r"^(\d{1,2})\.(\d{1,2})$")


class AddEventFSM(StatesGroup):
    title = State()
    date_input = State()
    wishlist_link = State()


def parse_day_month(raw_text: str) -> tuple[int, int] | None:
    match = DATE_PATTERN.match(raw_text.strip())
    if not match:
        return None
    day, month = int(match.group(1)), int(match.group(2))
    try:
        # Перевіряємо коректність числа та місяця (2024 — високосний рік, щоб дозволити 29.02)
        date(2024, month, day)
        return day, month
    except ValueError:
        return None


def format_events_list(events: list[dict]) -> str:
    if not events:
        return (
            "📅 <b>Календар важливих дат порожній.</b>\n\n"
            "Додайте дні народження друзів або річниці — бот щодня о 10:00 "
            "перевірятиме календар і нагадає вам за <b>2 тижні</b> до події."
        )

    lines = ["📅 <b>Ваші збережені події (нагадування за 2 тижні):</b>\n"]
    for ev in events:
        date_str = f"{ev['event_day']:02d}.{ev['event_month']:02d}"
        link_info = (
            f" → 🎁 <i>{escape(ev['wishlist_title'])}</i>"
            if ev.get("wishlist_title")
            else ""
        )
        lines.append(f"• <b>{date_str}</b> — {escape(ev['title'])}{link_info}")

    lines.append("\nНатисніть на подію нижче, щоб видалити її, або додайте нову:")
    return "\n".join(lines)


@router.message(F.text == "📅 Календар подій")
async def show_events_calendar(message: Message, state: FSMContext, db_path: str) -> None:
    await state.clear()
    events = await get_user_events(db_path, message.from_user.id)
    await message.answer(
        format_events_list(events),
        reply_markup=get_events_kb(events),
    )


@router.callback_query(F.data == "ev_create")
async def cb_start_create_event(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddEventFSM.title)
    await callback.message.answer(
        "✍️ Введіть назву події або ім'я іменинника (наприклад: <i>День народження Аліни</i>):",
        reply_markup=get_cancel_kb(),
    )
    await callback.answer()


@router.message(AddEventFSM.title)
async def process_event_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) < 2 or len(title) > 80:
        await message.answer("Назва події має містити від 2 до 80 символів. Спробуйте ще раз:")
        return

    await state.update_data(title=title)
    await state.set_state(AddEventFSM.date_input)

    hint_date = (date.today() + timedelta(weeks=2)).strftime("%d.%m")
    await message.answer(
        f"📆 Введіть дату події у форматі <b>ДД.ММ</b> (наприклад, <code>18.10</code> або <code>{hint_date}</code> для тесту нагадування за 2 тижні):",
       reply_markup=get_step_back_kb(),
    )

@router.message(AddEventFSM.date_input, F.text == "⬅️ Назад")
async def back_to_event_title(message: Message, state: FSMContext) -> None:
    await state.set_state(AddEventFSM.title)
    await message.answer(
        "✍️ Введіть назву події або ім'я іменинника:",
        reply_markup=get_cancel_kb(),
    )
    
@router.callback_query(AddEventFSM.wishlist_link, F.data == "ev_back_date")
async def cb_back_to_event_date(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddEventFSM.date_input)
    await callback.message.answer(
        "📆 Введіть нову дату події у форматі <b>ДД.ММ</b>:",
        reply_markup=get_step_back_kb(),
    )
    await callback.answer()
@router.message(AddEventFSM.date_input)
async def process_event_date(
    message: Message, state: FSMContext, db_path: str
) -> None:
    parsed = parse_day_month(message.text or "")
    if not parsed:
        await message.answer(
            "⚠️ Некоректна дата. Введіть день і місяць у форматі <b>ДД.ММ</b> (наприклад, <code>05.09</code>):"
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
        await message.answer(
            f"✅ Подію <b>«{escape(data['title'])}»</b> ({day:02d}.{month:02d}) збережено!\n"
            "Нагадування прийде рівно за <b>2 тижні</b> до дати.",
            reply_markup=get_main_menu(),
        )
        await message.answer(
            format_events_list(events),
            reply_markup=get_events_kb(events),
        )
        return

    await state.update_data(event_day=day, event_month=month)
    await state.set_state(AddEventFSM.wishlist_link)
    await message.answer(
        "🔗 Бажаєте прив'язати збережений вішліст друга до цієї події, щоб отримати швидку кнопку у нагадуванні?",
        reply_markup=get_event_wishlist_link_kb(saved_wishlists),
    )


@router.callback_query(AddEventFSM.wishlist_link, F.data.startswith("ev_link_wl:"))
async def cb_finish_event_with_wishlist(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    raw_wl = callback.data.split(":")[1]
    wishlist_id = None if raw_wl == "none" else int(raw_wl)

    data = await state.get_data()
    await create_event(
        db_path=db_path,
        user_id=callback.from_user.id,
        title=data["title"],
        event_day=data["event_day"],
        event_month=data["event_month"],
        wishlist_id=wishlist_id,
    )
    await state.clear()

    events = await get_user_events(db_path, callback.from_user.id)
    await callback.message.answer(
        f"✅ Подію <b>«{escape(data['title'])}»</b> ({data['event_day']:02d}.{data['event_month']:02d}) додано в календар!",
        reply_markup=get_main_menu(),
    )
    await callback.message.answer(
        format_events_list(events),
        reply_markup=get_events_kb(events),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("ev_del:"))
async def cb_delete_event(callback: CallbackQuery, db_path: str) -> None:
    event_id = int(callback.data.split(":")[1])
    await delete_event(db_path, event_id, callback.from_user.id)
    events = await get_user_events(db_path, callback.from_user.id)

    await callback.answer("Подію видалено 🗑")
    await callback.message.edit_text(
        format_events_list(events),
        reply_markup=get_events_kb(events),
    )


@router.callback_query(F.data == "ev_test_reminders")
async def cb_test_reminders_now(
    callback: CallbackQuery, bot: Bot, db_path: str
) -> None:
    sent = await check_and_send_reminders(bot, db_path, weeks_before=2)
    if sent == 0:
        hint_date = (date.today() + timedelta(weeks=2)).strftime("%d.%m")
        await callback.answer(
            f"На сьогодні подій через 2 тижні ({hint_date}) не знайдено.",
            show_alert=True,
        )
    else:
        await callback.answer(f"Надіслано нагадувань: {sent} ✅")