from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def get_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Мій вішліст"), KeyboardButton(text="➕ Додати бажанку")],
            [KeyboardButton(text="👀 Списки друзів"), KeyboardButton(text="📅 Календар подій")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Оберіть розділ меню...",
    )


def get_cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Скасувати")]],
        resize_keyboard=True,
    )


def get_step_back_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⬅️ Назад"), KeyboardButton(text="❌ Скасувати")],
        ],
        resize_keyboard=True,
    )


def get_skip_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⏭ Пропустити")],
            [KeyboardButton(text="⬅️ Назад"), KeyboardButton(text="❌ Скасувати")],
        ],
        resize_keyboard=True,
    )


def get_edit_clear_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🗑 Очистити поле")],
            [KeyboardButton(text="⬅️ Назад"), KeyboardButton(text="❌ Скасувати")],
        ],
        resize_keyboard=True,
    )