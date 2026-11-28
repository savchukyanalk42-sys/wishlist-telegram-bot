from datetime import datetime
from html import escape
from aiogram import Router, F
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


@router.message(F.text == "📅 Календар подій")
async def show_events_calendar(message: Message, state: FSMContext, db_path: str) -> None:
    await state.clear()
    events = await get_user_events(db_path, message.from_user.id)
    await message.answer(_format_events_list(events), reply_markup=get_events_kb(events))


@router.callback_query(F.data == "ev_create")
async def cb_start_create_event(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddEventFSM.title)
    await callback.message.answer("✍️ Введіть назву події:", reply_markup=get_cancel_kb())
    await callback.answer()


@router.message(AddEventFSM.title)
async def process_event_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) < 2 or len(title) > 80:
        await message.answer("Назва події має містити від 2 до 80 символів. Спробуйте ще раз:")
        return

    await state.update_data(title=title)
    await state.set_state(AddEventFSM.date_input)
    await message.answer("📆 Введіть дату події у форматі <b>ДД.ММ</b>:", reply_markup=get_step_back_kb())


@router.message(AddEventFSM.date_input, F.text == "⬅️ Назад")
async def back_to_event_title(message: Message, state: FSMContext) -> None:
    await state.set_state(AddEventFSM.title)
    await message.answer("✍️ Введіть назву події:", reply_markup=get_cancel_kb())


@router.callback_query(AddEventFSM.wishlist_link, F.data == "ev_back_date")
async def cb_back_to_event_date(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddEventFSM.date_input)
    await callback.message.answer("📆 Введіть дату події у форматі <b>ДД.ММ</b>:", reply_markup=get_step_back_kb())
    await callback.answer()


@router.message(AddEventFSM.date_input)
async def process_event_date(message: Message, state: FSMContext, db_path: str) -> None:
    parsed = parse_day_month(message.text or "")
    if not parsed:
        await message.answer("⚠️ Некоректна дата. Введіть день і місяць у форматі <b>ДД.ММ</b>:")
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
        await message.answer(_format_events_list(events), reply_markup=get_events_kb(events))
        return

    await state.update_data(event_day=day, event_month=month)
    await state.set_state(AddEventFSM.wishlist_link)
    await message.answer(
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

    await callback.message.answer(
        f"✅ Подію <b>«{escape(title)}»</b> ({day:02d}.{month:02d}) збережено!\n"
        "Нагадування прийде рівно за <b>2 тижні</b> до дати.",
        reply_markup=get_main_menu(),
    )
    await callback.message.answer(_format_events_list(events), reply_markup=get_events_kb(events))
    await callback.answer()


@router.callback_query(F.data.startswith("ev_del:"))
async def cb_delete_event(callback: CallbackQuery, db_path: str) -> None:
    event_id = int(callback.data.split(":")[1])
    await delete_event(db_path, event_id, callback.from_user.id)
    events = await get_user_events(db_path, callback.from_user.id)

    await callback.answer("Подію видалено 🗑")
    await callback.message.edit_text(_format_events_list(events), reply_markup=get_events_kb(events))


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