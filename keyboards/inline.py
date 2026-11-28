from typing import Any
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def get_single_wishlist_kb(
    wishlist_id: int, items_count: int, categories: list[str]
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if items_count > 0:
        label = (
            f"👀 Усі бажанки ({items_count})"
            if categories
            else f"👀 Переглянути бажанки ({items_count})"
        )
        builder.button(
            text=label,
            callback_data=f"wl_cards:{wishlist_id}:ALL:0",
        )
        for idx, cat in enumerate(categories):
            builder.button(
                text=f"🏷 {cat}",
                callback_data=f"wl_cards:{wishlist_id}:{idx}:0",
            )
    builder.button(
        text="➕ Додати бажанку",
        callback_data=f"add_to_wl:{wishlist_id}",
    )
    builder.button(
        text="🔗 Моє посилання для друзів",
        callback_data=f"wl_share:{wishlist_id}",
    )
    builder.adjust(1)
    return builder.as_markup()


def get_owner_card_kb(
    wishlist_id: int,
    item_id: int,
    cat_token: str,
    index: int,
    total: int,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if total > 1:
        prev_idx = (index - 1) % total
        next_idx = (index + 1) % total
        builder.row(
            InlineKeyboardButton(
                text="⬅️",
                callback_data=f"wl_cards:{wishlist_id}:{cat_token}:{prev_idx}",
            ),
            InlineKeyboardButton(text=f"{index + 1}/{total}", callback_data="noop"),
            InlineKeyboardButton(
                text="➡️",
                callback_data=f"wl_cards:{wishlist_id}:{cat_token}:{next_idx}",
            ),
        )

    builder.row(
        InlineKeyboardButton(
            text="🗑 Видалити бажанку",
            callback_data=f"item_del:{wishlist_id}:{item_id}:{cat_token}:{index}",
        )
    )
    builder.row(
        InlineKeyboardButton(
            text="🔙 Назад до вішліста",
            callback_data=f"wl_open:{wishlist_id}",
        )
    )
    return builder.as_markup()


def get_add_mode_kb(wishlist_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔗 За посиланням (автозаповнення)", callback_data="add_mode:url")
    builder.button(text="✍️ Вручну (покроково)", callback_data="add_mode:manual")
    builder.button(text="🔙 Назад до вішліста", callback_data=f"wl_open:{wishlist_id}")
    builder.adjust(1)
    return builder.as_markup()


def get_category_pick_kb(categories: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="⏭ Без категорії", callback_data="pick_cat:NONE")
    )
    cat_buttons = [
        InlineKeyboardButton(text=f"🏷 {cat}", callback_data=f"pick_cat:{idx}")
        for idx, cat in enumerate(categories)
    ]
    for i in range(0, len(cat_buttons), 2):
        builder.row(*cat_buttons[i : i + 2])
    builder.row(
        InlineKeyboardButton(text="✍️ Своя категорія", callback_data="pick_cat:CUSTOM")
    )
    builder.row(
        InlineKeyboardButton(text="⬅️ Назад", callback_data="add_back_comment")
    )
    return builder.as_markup()


def get_saved_wishlists_kb(wishlists: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for wl in wishlists:
        builder.button(
            text=f"👤 {wl['owner_name']} ({wl['items_count']})",
            callback_data=f"guest_cats:{wl['id']}",
        )
    builder.adjust(1)
    return builder.as_markup()


def get_guest_categories_kb(
    wishlist_id: int, total_count: int, categories: list[str], is_owner: bool = False
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if total_count > 0:
        builder.button(
            text=f"👀 Усі бажанки ({total_count})",
            callback_data=f"guest_wl:{wishlist_id}:ALL:0",
        )
        for idx, cat in enumerate(categories):
            builder.button(
                text=f"🏷 {cat}",
                callback_data=f"guest_wl:{wishlist_id}:{idx}:0",
            )
    if is_owner:
        builder.button(
            text="🔙 Повернутися до мого вішліста",
            callback_data=f"wl_open:{wishlist_id}",
        )
    else:
        builder.button(
            text="🗑 Прибрати зі списків друзів",
            callback_data=f"guest_unsave:{wishlist_id}",
        )
        builder.button(
            text="🔙 До списків друзів",
            callback_data="guest_list",
        )
    builder.adjust(1)
    return builder.as_markup()


def get_guest_card_kb(
    wishlist_id: int,
    item_id: int,
    cat_token: str,
    index: int,
    total: int,
    booker_id: int | None,
    current_user_id: int,
    is_owner: bool = False,
    has_categories: bool = False,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if total > 1:
        prev_idx = (index - 1) % total
        next_idx = (index + 1) % total
        builder.row(
            InlineKeyboardButton(
                text="⬅️",
                callback_data=f"guest_wl:{wishlist_id}:{cat_token}:{prev_idx}",
            ),
            InlineKeyboardButton(text=f"{index + 1}/{total}", callback_data="noop"),
            InlineKeyboardButton(
                text="➡️",
                callback_data=f"guest_wl:{wishlist_id}:{cat_token}:{next_idx}",
            ),
        )

    if booker_id is None:
        builder.row(
            InlineKeyboardButton(
                text="🎁 Забронювати подарунок",
                callback_data=f"book_toggle:{wishlist_id}:{item_id}:{cat_token}:{index}",
            )
        )
    elif booker_id == current_user_id:
        builder.row(
            InlineKeyboardButton(
                text="❌ Зняти мою бронь",
                callback_data=f"book_toggle:{wishlist_id}:{item_id}:{cat_token}:{index}",
            )
        )

    builder.row(
        InlineKeyboardButton(
            text="❓ Запитати анонімно",
            callback_data=f"ask_q:{wishlist_id}:{item_id}:{index}",
        )
    )
    if has_categories:
        builder.row(
            InlineKeyboardButton(
                text="🏷 Обрати категорію",
                callback_data=f"guest_cats:{wishlist_id}",
            )
        )
    if is_owner:
        builder.row(
            InlineKeyboardButton(
                text="🔙 Повернутися до мого вішліста",
                callback_data=f"wl_open:{wishlist_id}",
            )
        )
    else:
        if not has_categories:
            builder.row(
                InlineKeyboardButton(
                    text="🗑 Прибрати зі списків друзів",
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
            text=f"🎁 Вішліст: {wl['owner_name']}",
            callback_data=f"ev_link_wl:{wl['id']}",
        )
    builder.button(text="⏭ Без прив'язки до вішліста", callback_data="ev_link_wl:none")
    builder.button(text="🔙 Назад до вибору дати", callback_data="ev_back_date")
    builder.adjust(1)
    return builder.as_markup()


def get_event_reminder_kb(wishlist_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="🎁 Перейти до вішліста",
        callback_data=f"guest_cats:{wishlist_id}",
    )
    return builder.as_markup()