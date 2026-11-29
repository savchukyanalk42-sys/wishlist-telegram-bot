from typing import Any
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def _format_item_button_label(prefix: str, title: str, price: str | None) -> str:
    label = f"{prefix}{title}"
    if price:
        label = f"{label} — {price}"
    return label[:45].rstrip() + "..." if len(label) > 48 else label


def get_main_menu_inline_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🎁 Мій вішліст", callback_data="nav:my_wishlist")
    builder.button(text="➕ Додати бажанку", callback_data="nav:add_item")
    builder.button(text="👀 Списки друзів", callback_data="nav:friends")
    builder.button(text="📅 Календар подій", callback_data="nav:events")
    builder.adjust(2)
    return builder.as_markup()


def get_single_wishlist_kb(
    wishlist_id: int,
    items_count: int,
    cat_counts: list[tuple[str, int]],
    uncategorized_count: int = 0,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if items_count > 0:
        if cat_counts:
            builder.button(
                text=f"👀 Усі бажанки ({items_count})",
                callback_data=f"wl_list:{wishlist_id}:ALL",
            )
            for idx, (cat, cnt) in enumerate(cat_counts):
                builder.button(
                    text=f"🏷 {cat} ({cnt})",
                    callback_data=f"wl_list:{wishlist_id}:{idx}",
                )
            if uncategorized_count > 0:
                builder.button(
                    text=f"📋 Без категорії ({uncategorized_count})",
                    callback_data=f"wl_list:{wishlist_id}:NONE",
                )
        else:
            builder.button(
                text=f"👀 Переглянути бажанки ({items_count})",
                callback_data=f"wl_list:{wishlist_id}:ALL",
            )
    builder.button(text="➕ Додати бажанку", callback_data=f"add_to_wl:{wishlist_id}")
    builder.button(text="🔗 Моє посилання для друзів", callback_data=f"wl_share:{wishlist_id}")
    builder.button(text="🏠 Головне меню", callback_data="nav:main_menu")
    builder.adjust(1)
    return builder.as_markup()


def get_share_back_kb(wishlist_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 Назад до вішліста", callback_data=f"wl_open:{wishlist_id}")
    return builder.as_markup()


def get_owner_items_list_kb(
    wishlist_id: int,
    cat_token: str,
    items: list[dict[str, Any]],
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for idx, item in enumerate(items):
        prefix = "🔒 " if item.get("is_booked") else "🎁 "
        builder.button(
            text=_format_item_button_label(prefix, item["title"], item.get("price")),
            callback_data=f"wl_cards:{wishlist_id}:{cat_token}:{idx}",
        )
    builder.button(text="🔙 Назад до вішліста", callback_data=f"wl_open:{wishlist_id}")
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
            InlineKeyboardButton(text="⬅️", callback_data=f"wl_cards:{wishlist_id}:{cat_token}:{prev_idx}"),
            InlineKeyboardButton(text=f"{index + 1}/{total}", callback_data="noop"),
            InlineKeyboardButton(text="➡️", callback_data=f"wl_cards:{wishlist_id}:{cat_token}:{next_idx}"),
        )

    builder.row(
        InlineKeyboardButton(text="✏️ Редагувати", callback_data=f"item_edit:{wishlist_id}:{item_id}:{cat_token}:{index}"),
        InlineKeyboardButton(text="🗑 Видалити", callback_data=f"item_del:{wishlist_id}:{item_id}:{cat_token}:{index}"),
    )
    builder.row(
        InlineKeyboardButton(text="📋 Назад до списку", callback_data=f"wl_list:{wishlist_id}:{cat_token}"),
        InlineKeyboardButton(text="🔙 До вішліста", callback_data=f"wl_open:{wishlist_id}"),
    )
    return builder.as_markup()


def get_edit_item_fields_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📝 Назву", callback_data="edit_field:title"),
        InlineKeyboardButton(text="💰 Ціну", callback_data="edit_field:price"),
    )
    builder.row(
        InlineKeyboardButton(text="🏷 Категорію", callback_data="edit_field:category"),
        InlineKeyboardButton(text="🖼 Фото", callback_data="edit_field:photo"),
    )
    builder.row(
        InlineKeyboardButton(text="🔗 Посилання", callback_data="edit_field:url"),
        InlineKeyboardButton(text="💬 Коментар", callback_data="edit_field:comment"),
    )
    builder.row(InlineKeyboardButton(text="🔙 Назад до картки", callback_data="edit_back_card"))
    return builder.as_markup()


def get_edit_category_pick_kb(existing_categories: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="⏭ Без категорії", callback_data="edit_pick_cat:NONE"))
    cat_buttons = [
        InlineKeyboardButton(text=f"🏷 {cat}", callback_data=f"edit_pick_cat:{idx}")
        for idx, cat in enumerate(existing_categories)
    ]
    for i in range(0, len(cat_buttons), 2):
        builder.row(*cat_buttons[i : i + 2])
    builder.row(InlineKeyboardButton(text="✍️ Ввести назву категорії", callback_data="edit_pick_cat:CUSTOM"))
    builder.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="edit_back_menu"))
    return builder.as_markup()


def get_add_mode_kb(wishlist_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔗 За посиланням (автозаповнення)", callback_data="add_mode:url")
    builder.button(text="✍️ Вручну (покроково)", callback_data="add_mode:manual")
    builder.button(text="🔙 Назад до вішліста", callback_data=f"wl_open:{wishlist_id}")
    builder.button(text="🏠 Головне меню", callback_data="nav:main_menu")
    builder.adjust(1)
    return builder.as_markup()


def get_category_pick_kb(existing_categories: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="⏭ Без категорії", callback_data="pick_cat:NONE"))
    cat_buttons = [
        InlineKeyboardButton(text=f"🏷 {cat}", callback_data=f"pick_cat:{idx}")
        for idx, cat in enumerate(existing_categories)
    ]
    for i in range(0, len(cat_buttons), 2):
        builder.row(*cat_buttons[i : i + 2])
    builder.row(InlineKeyboardButton(text="✍️ Ввести назву категорії", callback_data="pick_cat:CUSTOM"))
    builder.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="add_back_comment"))
    return builder.as_markup()


def get_saved_wishlists_kb(wishlists: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for wl in wishlists:
        builder.button(
            text=f"👤 {wl['owner_name']} ({wl['items_count']})",
            callback_data=f"guest_cats:{wl['id']}",
        )
    builder.button(text="🏠 Головне меню", callback_data="nav:main_menu")
    builder.adjust(1)
    return builder.as_markup()


def get_guest_categories_kb(
    wishlist_id: int,
    total_count: int,
    cat_counts: list[tuple[str, int]],
    uncategorized_count: int = 0,
    is_owner: bool = False,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if total_count > 0:
        if cat_counts:
            builder.button(
                text=f"👀 Усі бажанки ({total_count})",
                callback_data=f"guest_list_items:{wishlist_id}:ALL",
            )
            for idx, (cat, cnt) in enumerate(cat_counts):
                builder.button(
                    text=f"🏷 {cat} ({cnt})",
                    callback_data=f"guest_list_items:{wishlist_id}:{idx}",
                )
            if uncategorized_count > 0:
                builder.button(
                    text=f"📋 Без категорії ({uncategorized_count})",
                    callback_data=f"guest_list_items:{wishlist_id}:NONE",
                )
        else:
            builder.button(
                text=f"👀 Переглянути бажанки ({total_count})",
                callback_data=f"guest_list_items:{wishlist_id}:ALL",
            )
    if is_owner:
        builder.button(text="🔙 Повернутися до мого вішліста", callback_data=f"wl_open:{wishlist_id}")
    else:
        builder.button(text="🗑 Прибрати зі списків друзів", callback_data=f"guest_unsave:{wishlist_id}")
        builder.button(text="🔙 До списків друзів", callback_data="guest_list")
        builder.button(text="🏠 Головне меню", callback_data="nav:main_menu")
    builder.adjust(1)
    return builder.as_markup()


def get_guest_items_list_kb(
    wishlist_id: int,
    cat_token: str,
    items: list[dict[str, Any]],
    current_user_id: int,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for idx, item in enumerate(items):
        booker_id = item.get("booker_id")
        prefix = "💛 " if booker_id == current_user_id else ("🔒 " if booker_id is not None else "🎁 ")
        builder.button(
            text=_format_item_button_label(prefix, item["title"], item.get("price")),
            callback_data=f"guest_wl:{wishlist_id}:{cat_token}:{idx}",
        )
    builder.button(text="🔙 Назад до вішліста", callback_data=f"guest_cats:{wishlist_id}")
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
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if total > 1:
        prev_idx = (index - 1) % total
        next_idx = (index + 1) % total
        builder.row(
            InlineKeyboardButton(text="⬅️", callback_data=f"guest_wl:{wishlist_id}:{cat_token}:{prev_idx}"),
            InlineKeyboardButton(text=f"{index + 1}/{total}", callback_data="noop"),
            InlineKeyboardButton(text="➡️", callback_data=f"guest_wl:{wishlist_id}:{cat_token}:{next_idx}"),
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
    builder.row(
        InlineKeyboardButton(text="📋 Назад до списку", callback_data=f"guest_list_items:{wishlist_id}:{cat_token}"),
        InlineKeyboardButton(text="🔙 До вішліста", callback_data=f"guest_cats:{wishlist_id}"),
    )
    if is_owner:
        builder.row(
            InlineKeyboardButton(text="🏠 Повернутися до мого вішліста", callback_data=f"wl_open:{wishlist_id}")
        )

    return builder.as_markup()


def get_reply_question_kb(question_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Відповісти", callback_data=f"reply_q:{question_id}")
    return builder.as_markup()


def get_events_kb(events: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for ev in events:
        date_str = f"{ev['event_day']:02d}.{ev['event_month']:02d}"
        builder.button(text=f"🗑 {date_str} — {ev['title']}", callback_data=f"ev_del:{ev['id']}")
    builder.button(text="➕ Додати подію", callback_data="ev_create")
    if events:
        builder.button(text="🔔 Перевірити нагадування зараз", callback_data="ev_test_reminders")
    builder.button(text="🏠 Головне меню", callback_data="nav:main_menu")
    builder.adjust(1)
    return builder.as_markup()


def get_event_wishlist_link_kb(saved_wishlists: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for wl in saved_wishlists:
        builder.button(text=f"🎁 Вішліст: {wl['owner_name']}", callback_data=f"ev_link_wl:{wl['id']}")
    builder.button(text="⏭ Без прив'язки до вішліста", callback_data="ev_link_wl:none")
    builder.button(text="🔙 Назад до вибору дати", callback_data="ev_back_date")
    builder.adjust(1)
    return builder.as_markup()


def get_event_reminder_kb(wishlist_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🎁 Перейти до вішліста", callback_data=f"guest_cats:{wishlist_id}")
    return builder.as_markup()