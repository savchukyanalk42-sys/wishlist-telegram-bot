from html import escape
from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InputMediaPhoto
from aiogram.utils.deep_linking import create_start_link

from db.queries import (
    get_or_create_main_wishlist,
    get_wishlist_by_id,
    get_wishlist_items,
    get_wishlist_categories,
    delete_item,
)
from keyboards.inline import (
    get_single_wishlist_kb,
    get_owner_card_kb,
)

router = Router(name="wishlists")


def _resolve_category(categories: list[str], cat_token: str) -> tuple[str | None, str]:
    if cat_token == "ALL":
        return None, "ALL"
    try:
        idx = int(cat_token)
        if 0 <= idx < len(categories):
            return categories[idx], str(idx)
    except ValueError:
        pass
    return None, "ALL"


def format_owner_item_caption(item: dict) -> str:
    status = "🔒 Хтось уже забронював" if item["is_booked"] else "✅ Вільно"
    lines = [f"🎁 <b>{escape(item['title'])}</b>"]
    if item.get("category"):
        lines.append(f"🏷 Категорія: <b>{escape(item['category'])}</b>")
    lines.append(f"📌 Статус: {status}")
    if item.get("price"):
        lines.append(f"💰 Орієнтовна ціна: <b>{escape(item['price'])}</b>")
    if item.get("comment"):
        lines.append(f"💬 Коментар: {escape(item['comment'])}")
    if item.get("url"):
        lines.append(f"🔗 <a href=\"{escape(item['url'])}\">Посилання на товар</a>")
    return "\n".join(lines)


async def _render_owner_card(
    callback: CallbackQuery,
    item: dict,
    wl_id: int,
    cat_token: str,
    index: int,
    total: int,
) -> None:
    caption = format_owner_item_caption(item)
    kb = get_owner_card_kb(wl_id, item["id"], cat_token, index, total)
    photo_id = item.get("photo_id")

    if photo_id:
        if callback.message.photo:
            try:
                await callback.message.edit_media(
                    media=InputMediaPhoto(media=photo_id, caption=caption),
                    reply_markup=kb,
                )
                return
            except TelegramBadRequest:
                pass
        else:
            try:
                await callback.message.answer_photo(
                    photo=photo_id,
                    caption=caption,
                    reply_markup=kb,
                )
                await callback.message.delete()
                return
            except TelegramBadRequest:
                pass

    if not callback.message.photo:
        try:
            await callback.message.edit_text(text=caption, reply_markup=kb)
            return
        except TelegramBadRequest:
            pass

    await callback.message.answer(text=caption, reply_markup=kb)
    try:
        await callback.message.delete()
    except TelegramBadRequest:
        pass


def _build_wishlist_overview_text(items_count: int, has_categories: bool) -> str:
    hint = (
        "Оберіть категорію для перегляду або додайте нову бажанку:"
        if has_categories
        else "Оберіть дію нижче:"
    )
    return (
        f"🎁 <b>Ваш вішліст</b>\n"
        f"📦 Усього бажанок: <b>{items_count}</b>\n"
        f"{hint}"
    )


@router.message(F.text.in_({"🎁 Мій вішліст", "🎁 Мої вішлісти"}))
async def show_my_wishlist(message: Message, state: FSMContext, db_path: str) -> None:
    await state.clear()
    wl = await get_or_create_main_wishlist(
        db_path, message.from_user.id, message.from_user.full_name
    )
    items = await get_wishlist_items(db_path, wl["id"])
    categories = await get_wishlist_categories(db_path, wl["id"])

    await message.answer(
        _build_wishlist_overview_text(len(items), bool(categories)),
        reply_markup=get_single_wishlist_kb(wl["id"], len(items), categories),
    )


@router.callback_query(F.data.startswith("wl_open:"))
async def cb_open_wishlist(callback: CallbackQuery, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    items = await get_wishlist_items(db_path, wl_id)
    categories = await get_wishlist_categories(db_path, wl_id)
    text = _build_wishlist_overview_text(len(items), bool(categories))
    kb = get_single_wishlist_kb(wl_id, len(items), categories)

    if callback.message.photo:
        await callback.message.answer(text, reply_markup=kb)
        await callback.message.delete()
    else:
        await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("wl_share:"))
async def cb_share_wishlist(callback: CallbackQuery, bot: Bot, db_path: str) -> None:
    wl_id = int(callback.data.split(":")[1])
    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Вішліст не знайдено.", show_alert=True)
        return

    link = await create_start_link(bot, f"wl_{wl['share_code']}")
    await callback.message.answer(
        f"🔗 <b>Ваше постійне посилання на вішліст:</b>\n\n"
        f"<code>{link}</code>\n\n"
        "Поділіться ним із друзями — усі додані подарунки з'являтимуться за цим одним посиланням.",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("wl_cards:"))
async def cb_show_owner_cards(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, cat_token, idx_str = callback.data.split(":")
    wl_id, index = int(wl_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    categories = await get_wishlist_categories(db_path, wl_id)
    category, safe_token = _resolve_category(categories, cat_token)
    items = await get_wishlist_items(db_path, wl_id, category=category)
    if not items:
        await callback.answer("У цій категорії поки немає бажанок.", show_alert=True)
        return

    index = index % len(items)
    await _render_owner_card(callback, items[index], wl_id, safe_token, index, len(items))
    await callback.answer()


@router.callback_query(F.data.startswith("item_del:"))
async def cb_delete_item(callback: CallbackQuery, db_path: str) -> None:
    _, wl_id_str, item_id_str, cat_token, idx_str = callback.data.split(":")
    wl_id, item_id, index = int(wl_id_str), int(item_id_str), int(idx_str)

    wl = await get_wishlist_by_id(db_path, wl_id)
    if not wl or wl["owner_id"] != callback.from_user.id:
        await callback.answer("Доступ заборонено.", show_alert=True)
        return

    old_categories = await get_wishlist_categories(db_path, wl_id)
    target_category, _ = _resolve_category(old_categories, cat_token)

    await delete_item(db_path, item_id)
    await callback.answer("Бажанку видалено 🗑")

    new_categories = await get_wishlist_categories(db_path, wl_id)
    if target_category and target_category in new_categories:
        safe_token = str(new_categories.index(target_category))
        items = await get_wishlist_items(db_path, wl_id, category=target_category)
    else:
        safe_token = "ALL"
        items = await get_wishlist_items(db_path, wl_id)

    if not items:
        text = _build_wishlist_overview_text(0, False)
        kb = get_single_wishlist_kb(wl_id, 0, [])
        if callback.message.photo:
            await callback.message.answer(text, reply_markup=kb)
            await callback.message.delete()
        else:
            await callback.message.edit_text(text, reply_markup=kb)
        return

    new_index = index % len(items)
    await _render_owner_card(callback, items[new_index], wl_id, safe_token, new_index, len(items))


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()