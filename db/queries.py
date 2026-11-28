import secrets
from typing import Any
import aiosqlite

from services.backup import trigger_backup

SUGGESTED_CATEGORIES = ["Косметика", "Дороге", "Для дому"]


async def get_or_create_main_wishlist(
    db_path: str, owner_id: int, owner_name: str = "Користувач"
) -> dict[str, Any]:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, full_name) VALUES (?, ?)",
            (owner_id, owner_name),
        )
        cursor = await db.execute(
            """
            SELECT id, owner_id, title, share_code
            FROM wishlists
            WHERE owner_id = ?
            ORDER BY id ASC
            LIMIT 1
            """,
            (owner_id,),
        )
        existing = await cursor.fetchone()
        if existing:
            await db.commit()
            return dict(existing)

        while True:
            share_code = secrets.token_urlsafe(6)
            check = await db.execute(
                "SELECT id FROM wishlists WHERE share_code = ?", (share_code,)
            )
            if await check.fetchone() is None:
                break

        default_title = "Мій вішліст"
        cursor = await db.execute(
            "INSERT INTO wishlists (owner_id, title, share_code) VALUES (?, ?, ?)",
            (owner_id, default_title, share_code),
        )
        await db.commit()
        wl_id = cursor.lastrowid

    trigger_backup()
    return {
        "id": wl_id,
        "owner_id": owner_id,
        "title": default_title,
        "share_code": share_code,
    }


async def create_wishlist(
    db_path: str,
    owner_id: int,
    title: str = "Мій вішліст",
    owner_name: str = "Користувач",
) -> tuple[int, str]:
    wl = await get_or_create_main_wishlist(db_path, owner_id, owner_name)
    return wl["id"], wl["share_code"]


async def get_wishlist_by_id(db_path: str, wishlist_id: int) -> dict[str, Any] | None:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id, owner_id, title, share_code FROM wishlists WHERE id = ?",
            (wishlist_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def add_item(
    db_path: str,
    wishlist_id: int,
    title: str,
    category: str | None = None,
    price: str | None = None,
    url: str | None = None,
    photo_id: str | None = None,
    comment: str | None = None,
) -> int:
    clean_category = (category or "").strip() or None
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            """
            INSERT INTO items (wishlist_id, title, category, price, url, photo_id, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (wishlist_id, title, clean_category, price, url, photo_id, comment),
        )
        await db.commit()
        item_id = cursor.lastrowid
    trigger_backup()
    return item_id


async def get_wishlist_categories(db_path: str, wishlist_id: int) -> list[str]:
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            """
            SELECT DISTINCT TRIM(category) AS cat
            FROM items
            WHERE wishlist_id = ?
              AND category IS NOT NULL
              AND TRIM(category) != ''
            """,
            (wishlist_id,),
        )
        rows = await cursor.fetchall()

    found = [r[0] for r in rows if r[0]]
    ordered: list[str] = []
    for cat in SUGGESTED_CATEGORIES:
        if cat in found and cat not in ordered:
            ordered.append(cat)
    for cat in sorted(found, key=str.lower):
        if cat not in ordered:
            ordered.append(cat)
    return ordered


async def get_wishlist_items(
    db_path: str, wishlist_id: int, category: str | None = None
) -> list[dict[str, Any]]:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        if category and category != "ALL":
            cursor = await db.execute(
                """
                SELECT
                    i.id,
                    i.wishlist_id,
                    i.title,
                    NULLIF(TRIM(i.category), '') AS category,
                    i.price,
                    i.url,
                    i.photo_id,
                    i.comment,
                    CASE WHEN b.id IS NOT NULL THEN 1 ELSE 0 END AS is_booked
                FROM items i
                LEFT JOIN bookings b ON b.item_id = i.id
                WHERE i.wishlist_id = ?
                  AND TRIM(i.category) = ?
                ORDER BY i.id ASC
                """,
                (wishlist_id, category),
            )
        else:
            cursor = await db.execute(
                """
                SELECT
                    i.id,
                    i.wishlist_id,
                    i.title,
                    NULLIF(TRIM(i.category), '') AS category,
                    i.price,
                    i.url,
                    i.photo_id,
                    i.comment,
                    CASE WHEN b.id IS NOT NULL THEN 1 ELSE 0 END AS is_booked
                FROM items i
                LEFT JOIN bookings b ON b.item_id = i.id
                WHERE i.wishlist_id = ?
                ORDER BY i.id ASC
                """,
                (wishlist_id,),
            )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def delete_item(db_path: str, item_id: int) -> None:
    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA foreign_keys = ON;")
        await db.execute("DELETE FROM items WHERE id = ?", (item_id,))
        await db.commit()
    trigger_backup()


async def get_wishlist_by_code(db_path: str, share_code: str) -> dict[str, Any] | None:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT
                w.id,
                w.owner_id,
                w.title,
                w.share_code,
                COALESCE(u.full_name, 'Власник вішліста') AS owner_name,
                u.username AS owner_username
            FROM wishlists w
            LEFT JOIN users u ON u.user_id = w.owner_id
            WHERE w.share_code = ?
            """,
            (share_code,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def save_friend_wishlist(db_path: str, user_id: int, wishlist_id: int) -> None:
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            """
            INSERT OR IGNORE INTO saved_wishlists (user_id, wishlist_id)
            VALUES (?, ?)
            """,
            (user_id, wishlist_id),
        )
        await db.commit()
    trigger_backup()


async def get_saved_wishlists(db_path: str, user_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT
                w.id,
                w.title,
                COALESCE(u.full_name, 'Друг') AS owner_name,
                COUNT(i.id) AS items_count
            FROM saved_wishlists sw
            JOIN wishlists w ON w.id = sw.wishlist_id
            LEFT JOIN users u ON u.user_id = w.owner_id
            LEFT JOIN items i ON i.wishlist_id = w.id
            WHERE sw.user_id = ?
            GROUP BY w.id
            ORDER BY sw.saved_at DESC
            """,
            (user_id,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def remove_saved_wishlist(db_path: str, user_id: int, wishlist_id: int) -> None:
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "DELETE FROM saved_wishlists WHERE user_id = ? AND wishlist_id = ?",
            (user_id, wishlist_id),
        )
        await db.commit()
    trigger_backup()


async def get_wishlist_items_for_guest(
    db_path: str, wishlist_id: int, category: str | None = None
) -> list[dict[str, Any]]:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        if category and category != "ALL":
            cursor = await db.execute(
                """
                SELECT
                    i.id,
                    i.wishlist_id,
                    i.title,
                    NULLIF(TRIM(i.category), '') AS category,
                    i.price,
                    i.url,
                    i.photo_id,
                    i.comment,
                    b.booker_id
                FROM items i
                LEFT JOIN bookings b ON b.item_id = i.id
                WHERE i.wishlist_id = ?
                  AND TRIM(i.category) = ?
                ORDER BY i.id ASC
                """,
                (wishlist_id, category),
            )
        else:
            cursor = await db.execute(
                """
                SELECT
                    i.id,
                    i.wishlist_id,
                    i.title,
                    NULLIF(TRIM(i.category), '') AS category,
                    i.price,
                    i.url,
                    i.photo_id,
                    i.comment,
                    b.booker_id
                FROM items i
                LEFT JOIN bookings b ON b.item_id = i.id
                WHERE i.wishlist_id = ?
                ORDER BY i.id ASC
                """,
                (wishlist_id,),
            )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def book_item(db_path: str, item_id: int, booker_id: int) -> bool:
    async with aiosqlite.connect(db_path) as db:
        try:
            await db.execute(
                "INSERT INTO bookings (item_id, booker_id) VALUES (?, ?)",
                (item_id, booker_id),
            )
            await db.commit()
        except aiosqlite.IntegrityError:
            return False
    trigger_backup()
    return True


async def unbook_item(db_path: str, item_id: int, booker_id: int) -> bool:
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            "DELETE FROM bookings WHERE item_id = ? AND booker_id = ?",
            (item_id, booker_id),
        )
        await db.commit()
        deleted = cursor.rowcount > 0
    if deleted:
        trigger_backup()
    return deleted


async def get_item_with_owner(db_path: str, item_id: int) -> dict[str, Any] | None:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT
                i.id AS item_id,
                i.title AS item_title,
                w.id AS wishlist_id,
                w.title AS wishlist_title,
                w.owner_id AS owner_id
            FROM items i
            JOIN wishlists w ON w.id = i.wishlist_id
            WHERE i.id = ?
            """,
            (item_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def create_anon_question(
    db_path: str, item_id: int, asker_id: int, question: str
) -> int:
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            """
            INSERT INTO anon_questions (item_id, asker_id, question, is_answered)
            VALUES (?, ?, ?, 0)
            """,
            (item_id, asker_id, question),
        )
        await db.commit()
        q_id = cursor.lastrowid
    trigger_backup()
    return q_id


async def get_anon_question_by_id(
    db_path: str, question_id: int
) -> dict[str, Any] | None:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT
                q.id,
                q.item_id,
                q.asker_id,
                q.question,
                q.answer,
                q.is_answered,
                i.title AS item_title,
                w.id AS wishlist_id,
                w.title AS wishlist_title,
                w.owner_id AS owner_id
            FROM anon_questions q
            JOIN items i ON i.id = q.item_id
            JOIN wishlists w ON w.id = i.wishlist_id
            WHERE q.id = ?
            """,
            (question_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def save_anon_answer(db_path: str, question_id: int, answer: str) -> None:
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            """
            UPDATE anon_questions
            SET answer = ?, is_answered = 1
            WHERE id = ?
            """,
            (answer, question_id),
        )
        await db.commit()
    trigger_backup()


async def create_event(
    db_path: str,
    user_id: int,
    title: str,
    event_day: int,
    event_month: int,
    wishlist_id: int | None = None,
) -> int:
    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            """
            INSERT INTO events (user_id, title, event_day, event_month, wishlist_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, title, event_day, event_month, wishlist_id),
        )
        await db.commit()
        ev_id = cursor.lastrowid
    trigger_backup()
    return ev_id


async def get_user_events(db_path: str, user_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT
                e.id,
                e.title,
                e.event_day,
                e.event_month,
                e.wishlist_id,
                w.title AS wishlist_title,
                u.full_name AS wishlist_owner
            FROM events e
            LEFT JOIN wishlists w ON w.id = e.wishlist_id
            LEFT JOIN users u ON u.user_id = w.owner_id
            WHERE e.user_id = ?
            ORDER BY e.event_month ASC, e.event_day ASC, e.id ASC
            """,
            (user_id,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def delete_event(db_path: str, event_id: int, user_id: int) -> None:
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "DELETE FROM events WHERE id = ? AND user_id = ?",
            (event_id, user_id),
        )
        await db.commit()
    trigger_backup()


async def get_all_events_for_reminders(db_path: str) -> list[dict[str, Any]]:
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT
                e.id,
                e.user_id,
                e.title,
                e.event_day,
                e.event_month,
                e.wishlist_id,
                w.title AS wishlist_title
            FROM events e
            LEFT JOIN wishlists w ON w.id = e.wishlist_id
            """
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]