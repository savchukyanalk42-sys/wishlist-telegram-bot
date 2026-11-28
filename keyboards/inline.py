from typing import Any
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def get_wishlists_kb(wishlists: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for wl in wishlists:
        builder.button(
            text=f"🎁 {wl['title']} ({wl['items_count']})",
            callback_data=f"wl_open:{wl['id']}",
        )
    builder.button(text="➕ Створити новий вішліст", callback_data="wl_create")
    builder.adjust(1)
    return builder.as_markup()


def get_wishlist_manage_kb(wishlist_id: int, items_count: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if items_count > 0:
        builder.button(
            text=f"👀 Переглянути картки ({items_count})",
            callback_data=f"wl_cards:{wishlist_id}:0",
        )
    builder.button(
        text="➕ Додати бажанку сюди",
        callback_data=f"add_to_wl:{wishlist_id}",
    )
    builder.button(
        text="🔗 Посилання для друзів",
        callback_data=f"wl_share:{wishlist_id}",
    )
    builder.button(
        text="🗑 Видалити вішліст",
        callback_data=f"wl_del:{wishlist_id}",
    )
    builder.button(
        text="🔙 До всіх списків",
        callback_data="wl_list",
    )
    builder.adjust(1)
    return builder.as_markup()


def get_owner_card_kb(
    wishlist_id: int, item_id: int, index: int, total: int
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if total > 1:
        prev_idx = (index - 1) % total
        next_idx = (index + 1) % total
        builder.row(
            InlineKeyboardButton(text="⬅️", callback_data=f"wl_cards:{wishlist_id}:{prev_idx}"),
            InlineKeyboardButton(text=f"{index + 1}/{total}", callback_data="noop"),
            InlineKeyboardButton(text="➡️", callback_data=f"wl_cards:{wishlist_id}:{next_idx}"),
        )

    builder.row(
        InlineKeyboardButton(
            text="🗑 Видалити бажанку",
            callback_data=f"item_del:{wishlist_id}:{item_id}:{index}",
        )
    )
    builder.row(
        InlineKeyboardButton(
            text="🔙 Назад до вішліста",
            callback_data=f"wl_open:{wishlist_id}",
        )
    )
    return builder.as_markup()


def get_choose_wishlist_for_item_kb(wishlists: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for wl in wishlists:
        builder.button(
            text=f"🎁 {wl['title']}",
            callback_data=f"add_to_wl:{wl['id']}",
        )
    builder.button(text="➕ Створити новий список", callback_data="wl_create")
    builder.button(text="🔙 Назад", callback_data="nav_close")
    builder.adjust(1)
    return builder.as_markup()


def get_add_mode_kb(wishlist_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔗 За посиланням (автозаповнення)", callback_data="add_mode:url")
    builder.button(text="✍️ Вручну (покроково)", callback_data="add_mode:manual")
    builder.button(text="🔙 Назад до вішліста", callback_data=f"wl_open:{wishlist_id}")
    builder.adjust(1)
    return builder.as_markup()
def get_saved_wishlists_kb(wishlists: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for wl in wishlists:
        builder.button(
            text=f"👤 {wl['owner_name']} — {wl['title']} ({wl['items_count']})",
            callback_data=f"guest_wl:{wl['id']}:0",
        )
    builder.adjust(1)
    return builder.as_markup()


def get_guest_card_kb(
    wishlist_id: int,
    item_id: int,
    index: int,
    total: int,
    booker_id: int | None,
    current_user_id: int,
    is_owner: bool = False,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if total > 1:
        prev_idx = (index - 1) % total
        next_idx = (index + 1) % total
        builder.row(
            InlineKeyboardButton(text="⬅️", callback_data=f"guest_wl:{wishlist_id}:{prev_idx}"),
            InlineKeyboardButton(text=f"{index + 1}/{total}", callback_data="noop"),
            InlineKeyboardButton(text="➡️", callback_data=f"guest_wl:{wishlist_id}:{next_idx}"),
        )

    if booker_id is None:
        builder.row(
            InlineKeyboardButton(
                text="🎁 Забронювати подарунок",
                callback_data=f"book_toggle:{wishlist_id}:{item_id}:{index}",
            )
        )
    elif booker_id == current_user_id:
        builder.row(
            InlineKeyboardButton(
                text="❌ Зняти мою бронь",
                callback_data=f"book_toggle:{wishlist_id}:{item_id}:{index}",
            )
        )

    builder.row(
        InlineKeyboardButton(
            text="❓ Запитати анонімно",
            callback_data=f"ask_q:{wishlist_id}:{item_id}:{index}",
        )
    )

    if is_owner:
        builder.row(
            InlineKeyboardButton(
                text="🔙 Повернутися в режим власника",
                callback_data=f"wl_open:{wishlist_id}",
            )
        )
    else:
        builder.row(
            InlineKeyboardButton(
                text="🗑 Прибрати список зі збережених",
                callback_data=f"guest_unsave:{wishlist_id}",
            )
        )
        builder.row(
            InlineKeyboardButton(
                text="🔙 До списків друзів",
                callback_data="guest_list",
            )
        )

    return builder.as_markup()
def get_reply_question_kb(question_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="💬 Відповісти",
        callback_data=f"reply_q:{question_id}",
    )
    return builder.as_markup()
def get_events_kb(events: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ev in events:
        date_str = f"{ev['event_day']:02d}.{ev['event_month']:02d}"
        builder.button(
            text=f"🗑 {date_str} — {ev['title']}",
            callback_data=f"ev_del:{ev['id']}",
        )
    builder.button(text="➕ Додати подію", callback_data="ev_create")
    if events:
        builder.button(
            text="🔔 Перевірити нагадування зараз",
            callback_data="ev_test_reminders",
        )
    builder.adjust(1)
    return builder.as_markup()


def get_event_wishlist_link_kb(saved_wishlists: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for wl in saved_wishlists:
        builder.button(
            text=f"🎁 {wl['owner_name']} — {wl['title']}",
            callback_data=f"ev_link_wl:{wl['id']}",
        )
    builder.button(text="⏭ Без прив'язки до вішліста", callback_data="ev_link_wl:none")
    builder.button(text="🔙 Назад до вибору дати", callback_data="ev_back_date")
    builder.adjust(1)
    return builder.as_markup()


def get_event_reminder_kb(wishlist_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="🎁 Перейти до вішліста іменинника",
        callback_data=f"guest_wl:{wishlist_id}:0",
    )
    return builder.as_markup()