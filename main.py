import asyncio
import logging
import os
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError

from config import load_config
from db.database import init_db
from handlers import register_all_routers
from services.backup import (
    configure_backup,
    restore_db_from_telegram,
    flush_backup,
)
from services.scheduler import setup_scheduler


async def _run_with_retry(coro_factory, retries: int = 5, delay: float = 3.0):
    for attempt in range(1, retries + 1):
        try:
            return await coro_factory()
        except (TelegramNetworkError, TimeoutError) as exc:
            if attempt == retries:
                raise
            logging.warning(
                "Таймаут з'єднання з Telegram (%s). Повторна спроба %d/%d через %.0f с...",
                exc,
                attempt,
                retries,
                delay,
            )
            await asyncio.sleep(delay)


async def _health_handler(_request: web.Request) -> web.Response:
    return web.Response(text="Wishlist & Events Bot is running!")


async def _start_health_server() -> web.AppRunner | None:
    port_str = os.getenv("PORT")
    if not port_str:
        return None

    app = web.Application()
    app.router.add_get("/", _health_handler)
    app.router.add_get("/health", _health_handler)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=int(port_str))
    await site.start()
    logging.info("Health-check HTTP server started on port %s", port_str)
    return runner


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    )

    config = load_config()
    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    scheduler = None
    web_runner = None

    try:
        await _run_with_retry(
            lambda: restore_db_from_telegram(bot, config.db_path, config.backup_chat_id)
        )
        await init_db(config.db_path)
        configure_backup(bot, config.db_path, config.backup_chat_id)

        dp = Dispatcher()
        dp["db_path"] = config.db_path
        dp["config"] = config

        register_all_routers(dp)

        scheduler = setup_scheduler(
            bot=bot,
            db_path=config.db_path,
            hour=config.reminder_hour,
            weeks_before=config.reminder_weeks_before,
        )
        scheduler.start()
        web_runner = await _start_health_server()

        await _run_with_retry(lambda: bot.delete_webhook(drop_pending_updates=True))
        await dp.start_polling(bot)
    finally:
        if scheduler and scheduler.running:
            scheduler.shutdown(wait=False)
        await flush_backup()
        if web_runner:
            await web_runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())