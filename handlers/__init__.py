from aiogram import Dispatcher
from handlers import start, add_item, wishlists, guest, questions, events


def register_all_routers(dp: Dispatcher) -> None:
    dp.include_router(start.router)
    dp.include_router(add_item.router)
    dp.include_router(wishlists.router)
    dp.include_router(guest.router)
    dp.include_router(questions.router)
    dp.include_router(events.router)