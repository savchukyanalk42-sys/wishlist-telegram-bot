import calendar
from datetime import date, timedelta
from html import escape
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from db.queries import get_all_events_for_reminders
from keyboards.inline import get_event_reminder_kb


def is_event_in_two_weeks(
    event_day: int, event_month: int, today: date, weeks: int = 2
) -> bool:
    target_date = today + timedelta(weeks=weeks)

    if (target_date.day, target_date.month) == (event_day, event_month):
        return True

    # Якщо подія записана на 29.02, у невисокосний рік нагадуємо за 2 тижні до 28.02
    if (
        not calendar.isleap(target_date.year)
        and event_month == 2
        and event_day == 29
        and target_date.month == 2
        and target_date.day == 28
    ):
        return True

    return False


async def check_and_send_reminders(
    bot: Bot,
    db_path: str,
    weeks_before: int = 2,
    today: date | None = None,
) -> int:
    current_date = today or date.today()
    events = await get_all_events_for_reminders(db_path)
    sent_count = 0

    for ev in events:
        if not is_event_in_two_weeks(
            ev["event_day"], ev["event_month"], current_date, weeks=weeks_before
        ):
            continue

        date_str = f"{ev['event_day']:02d}.{ev['event_month']:02d}"
        text = (
            f"📅 <b>Нагадування про важливу подію!</b>\n\n"
            f"⏳ До події <b>«{escape(ev['title'])}»</b> ({date_str}) залишилося рівно <b>{weeks_before} тижні</b>!\n"
            "Саме час обрати подарунок і встигнути замовити його з доставкою."
        )

        reply_markup = None
        if ev.get("wishlist_id"):
            wl_title = ev.get("wishlist_title") or "Вішліст"
            text += f"\n\n🎁 Прив'язаний вішліст: <b>{escape(wl_title)}</b>"
            reply_markup = get_event_reminder_kb(ev["wishlist_id"])

        try:
            await bot.send_message(
                chat_id=ev["user_id"],
                text=text,
                reply_markup=reply_markup,
            )
            sent_count += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            continue

    return sent_count


def setup_scheduler(
    bot: Bot, db_path: str, hour: int = 10, weeks_before: int = 2
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        check_and_send_reminders,
        trigger=CronTrigger(hour=hour, minute=0),
        kwargs={"bot": bot, "db_path": db_path, "weeks_before": weeks_before},
        id="daily_event_reminders",
        replace_existing=True,
    )
    return scheduler