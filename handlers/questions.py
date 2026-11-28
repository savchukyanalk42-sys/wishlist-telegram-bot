from html import escape
from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery

from db.queries import (
    get_item_with_owner,
    create_anon_question,
    get_anon_question_by_id,
    save_anon_answer,
)
from keyboards.reply import get_main_menu, get_cancel_kb
from keyboards.inline import get_reply_question_kb

router = Router(name="questions")


class AnonQuestionFSM(StatesGroup):
    waiting_question = State()
    waiting_answer = State()


@router.callback_query(F.data.startswith("ask_q:"))
async def cb_start_anon_question(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    _, _, item_id_str, _ = callback.data.split(":")
    item_id = int(item_id_str)

    item_info = await get_item_with_owner(db_path, item_id)
    if not item_info:
        await callback.answer("Цей товар уже видалено власником.", show_alert=True)
        return

    await state.clear()
    await state.update_data(
        item_id=item_info["item_id"],
        item_title=item_info["item_title"],
        wishlist_title=item_info["wishlist_title"],
        owner_id=item_info["owner_id"],
    )
    await state.set_state(AnonQuestionFSM.waiting_question)

    await callback.message.answer(
        f"❓ <b>Анонімне питання щодо подарунка:</b>\n"
        f"🎁 <i>{escape(item_info['item_title'])}</i>\n\n"
        "Напишіть ваше уточнення (наприклад: <i>«Який саме розмір або колір потрібен?»</i>).\n"
        "Власник вішліста отримає повідомлення без вашого імені:",
        reply_markup=get_cancel_kb(),
    )
    await callback.answer()


@router.message(AnonQuestionFSM.waiting_question)
async def process_anon_question_text(
    message: Message, state: FSMContext, bot: Bot, db_path: str
) -> None:
    question_text = (message.text or "").strip()
    if len(question_text) < 2 or len(question_text) > 1000:
        await message.answer("Питання має містити від 2 до 1000 символів. Спробуйте ще раз:")
        return

    data = await state.get_data()
    question_id = await create_anon_question(
        db_path=db_path,
        item_id=data["item_id"],
        asker_id=message.from_user.id,
        question=question_text,
    )
    await state.clear()

    await message.answer(
        "✅ Ваше анонімне питання надіслано власнику вішліста!\n"
        "Щойно надійде відповідь, бот перешле її вам у цей чат.",
        reply_markup=get_main_menu(),
    )

    owner_text = (
        f"🕵️ <b>Нове анонімне питання щодо вашого вішліста!</b>\n\n"
        f"📁 Список: <b>{escape(data['wishlist_title'])}</b>\n"
        f"🎁 Товар: <b>{escape(data['item_title'])}</b>\n"
        f"❓ Питання: <i>«{escape(question_text)}»</i>\n\n"
        "Натисніть кнопку нижче, щоб відповісти дарувальнику:"
    )

    try:
        await bot.send_message(
            chat_id=data["owner_id"],
            text=owner_text,
            reply_markup=get_reply_question_kb(question_id),
        )
    except (TelegramForbiddenError, TelegramBadRequest):
        await message.answer(
            "⚠️ Питання збережено, але не вдалося доставити сповіщення власнику (можливо, він заблокував бота)."
        )


@router.callback_query(F.data.startswith("reply_q:"))
async def cb_start_reply_question(
    callback: CallbackQuery, state: FSMContext, db_path: str
) -> None:
    question_id = int(callback.data.split(":")[1])
    q_record = await get_anon_question_by_id(db_path, question_id)

    if not q_record:
        await callback.answer("Питання не знайдено в базі даних.", show_alert=True)
        return

    if q_record["owner_id"] != callback.from_user.id:
        await callback.answer("Ви не є власником цього вішліста.", show_alert=True)
        return

    if q_record["is_answered"]:
        await callback.answer("Ви вже надіслали відповідь на це питання.", show_alert=True)
        return

    await state.clear()
    await state.update_data(
        question_id=question_id,
        asker_id=q_record["asker_id"],
        item_title=q_record["item_title"],
        question_text=q_record["question"],
        notif_chat_id=callback.message.chat.id,
        notif_message_id=callback.message.message_id,
    )
    await state.set_state(AnonQuestionFSM.waiting_answer)

    await callback.message.answer(
        f"💬 <b>Відповідь на анонімне питання:</b>\n"
        f"🎁 Товар: <b>{escape(q_record['item_title'])}</b>\n"
        f"❓ Питання: <i>«{escape(q_record['question'])}»</i>\n\n"
        "Введіть текст вашої відповіді:",
        reply_markup=get_cancel_kb(),
    )
    await callback.answer()


@router.message(AnonQuestionFSM.waiting_answer)
async def process_anon_answer_text(
    message: Message, state: FSMContext, bot: Bot, db_path: str
) -> None:
    answer_text = (message.text or "").strip()
    if len(answer_text) < 1 or len(answer_text) > 1000:
        await message.answer("Відповідь має містити від 1 до 1000 символів. Спробуйте ще раз:")
        return

    data = await state.get_data()
    await save_anon_answer(db_path, data["question_id"], answer_text)
    await state.clear()

    try:
        await bot.edit_message_reply_markup(
            chat_id=data["notif_chat_id"],
            message_id=data["notif_message_id"],
            reply_markup=None,
        )
    except TelegramBadRequest:
        pass

    await message.answer(
        "✅ Вашу відповідь успішно надіслано автору питання!",
        reply_markup=get_main_menu(),
    )

    asker_text = (
        f"💌 <b>Надійшла відповідь від власника вішліста!</b>\n\n"
        f"🎁 Товар: <b>{escape(data['item_title'])}</b>\n"
        f"❓ Ваше питання: <i>«{escape(data['question_text'])}»</i>\n"
        f"💬 Відповідь: <b>{escape(answer_text)}</b>"
    )

    try:
        await bot.send_message(chat_id=data["asker_id"], text=asker_text)
    except (TelegramForbiddenError, TelegramBadRequest):
        await message.answer(
            "⚠️ Відповідь збережено в базі, але користувач недоступний у Telegram."
        )