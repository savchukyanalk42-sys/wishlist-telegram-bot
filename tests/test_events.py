from datetime import date
from unittest.mock import AsyncMock
import aiosqlite
import pytest

from db.database import init_db
from db.queries import create_wishlist, create_event
from handlers.events import parse_day_month
from services.scheduler import is_event_in_two_weeks, check_and_send_reminders


def test_parse_day_month_valid_and_invalid() -> None:
    assert parse_day_month("18.10") == (18, 10)
    assert parse_day_month("5.9") == (5, 9)
    assert parse_day_month("29.02") == (29, 2)
    assert parse_day_month("31.04") is None
    assert parse_day_month("32.01") is None
    assert parse_day_month("18/10/2026") is None


def test_is_event_in_two_weeks_exact_match() -> None:
    today = date(2026, 10, 4)
    assert is_event_in_two_weeks(18, 10, today, weeks=2) is True
    assert is_event_in_two_weeks(17, 10, today, weeks=2) is False
    assert is_event_in_two_weeks(19, 10, today, weeks=2) is False


def test_is_event_in_two_weeks_year_rollover() -> None:
    # 25 грудня + 2 тижні (14 днів) = 8 січня наступного року
    today = date(2026, 12, 25)
    assert is_event_in_two_weeks(8, 1, today, weeks=2) is True


def test_is_event_in_two_weeks_leap_day_in_non_leap_year() -> None:
    # У невисокосному 2026 році нагадування для 29.02 спрацьовує за 2 тижні до 28.02 (14.02)
    today = date(2026, 2, 14)
    assert is_event_in_two_weeks(29, 2, today, weeks=2) is True


@pytest.mark.asyncio
async def test_check_and_send_reminders_with_linked_wishlist(tmp_path) -> None:
    db_file = str(tmp_path / "test_wishlist.db")
    await init_db(db_file)

    async with aiosqlite.connect(db_file) as db:
        await db.execute(
            "INSERT INTO users (user_id, username, full_name) VALUES (?, ?, ?)",
            (1001, "yana", "Яна Савчук"),
        )
        await db.execute(
            "INSERT INTO users (user_id, username, full_name) VALUES (?, ?, ?)",
            (2002, "anton", "Антон Шимчук"),
        )
        await db.commit()

    wl_id, _ = await create_wishlist(db_file, owner_id=2002, title="День народження")
    await create_event(
        db_path=db_file,
        user_id=1001,
        title="День народження Антона",
        event_day=12,
        event_month=12,
        wishlist_id=wl_id,
    )
    await create_event(
        db_path=db_file,
        user_id=1001,
        title="Новий рік",
        event_day=31,
        event_month=12,
        wishlist_id=None,
    )

    mock_bot = AsyncMock()
    sent_count = await check_and_send_reminders(
        bot=mock_bot,
        db_path=db_file,
        weeks_before=2,
        today=date(2026, 11, 28),
    )

    assert sent_count == 1
    mock_bot.send_message.assert_awaited_once()
    call_kwargs = mock_bot.send_message.await_args.kwargs
    assert call_kwargs["chat_id"] == 1001
    assert "День народження Антона" in call_kwargs["text"]
    assert "2 тижні" in call_kwargs["text"]
    assert call_kwargs["reply_markup"] is not None