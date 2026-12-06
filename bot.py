"""BILOL SCHOOL Telegram bot — webhook rejimida ishga tushirish.

    python bot.py
"""
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

import db
from branding import ensure_static_assets
from common import QUESTIONS
from config import (ADMIN_IDS, BOT_TOKEN, WEB_SERVER_HOST, WEB_SERVER_PORT, WEBHOOK_BASE_URL,
                    WEBHOOK_PATH, WEBHOOK_SECRET)
import admin_handlers as admin
import parent_handlers as parent

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

USER_COMMANDS = [
    BotCommand(command="start", description="Boshlash / kirish kodi"),
    BotCommand(command="test", description="Testni boshlash"),
    BotCommand(command="help", description="Yordam"),
]
ADMIN_COMMANDS = USER_COMMANDS + [
    BotCommand(command="admin", description="Admin panel"),
    BotCommand(command="kod", description="Yangi kirish kodi"),
    BotCommand(command="kodlar", description="Kodlar ro'yxati"),
    BotCommand(command="natijalar", description="So'nggi natijalar"),
    BotCommand(command="otaonalar", description="Ota-onalar ro'yxati"),
    BotCommand(command="hisobot", description="CSV hisobot"),
    BotCommand(command="test_yuklash", description="Yangi test yuklash"),
    BotCommand(command="savollar", description="Joriy testni ko'rish"),
]


async def on_startup(bot: Bot) -> None:
    await db.init_db()
    await QUESTIONS.load_from_db()
    ensure_static_assets()
    await bot.set_webhook(
        f"{WEBHOOK_BASE_URL}{WEBHOOK_PATH}",
        secret_token=WEBHOOK_SECRET,
        allowed_updates=["message", "callback_query"],
        drop_pending_updates=False,
    )
    await bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())
    for admin_id in ADMIN_IDS:
        try:
            await bot.set_my_commands(ADMIN_COMMANDS, scope=BotCommandScopeChat(chat_id=admin_id))
        except Exception:  # admin hali botga /start bosmagan bo'lishi mumkin
            logging.warning("Admin %s uchun buyruqlar o'rnatilmadi", admin_id)
    await bot.set_my_short_description("BILOL SCHOOL — ota-onalar uchun test boti")
    await bot.set_my_description(
        "BILOL SCHOOL ota-onalar test boti.\n\n"
        "🔑 Kirish faqat administrator bergan kod orqali.\n"
        "📝 Test topshiring, vaqt va urinishlaringiz saqlanadi."
    )
    logging.info("Webhook o'rnatildi: %s%s", WEBHOOK_BASE_URL, WEBHOOK_PATH)


async def on_shutdown(bot: Bot) -> None:
    # Webhookni o'chirmaymiz: qayta ishga tushganda yangilanishlar yo'qolmasin
    await db.close_db()
    await bot.session.close()


async def health(_: web.Request) -> web.Response:
    # cron-job.org shu manzilni har 10 daqiqada ochib, botni "uyg'oq" ushlab turadi
    return web.Response(text="ok")


def main() -> None:
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(admin.router)   # admin birinchi — admin buyruqlari ustun
    dp.include_router(parent.router)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    app = web.Application()
    app.router.add_get("/health", health)
    app.router.add_get("/", health)
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=WEBHOOK_SECRET).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    web.run_app(app, host=WEB_SERVER_HOST, port=WEB_SERVER_PORT)


if __name__ == "__main__":
    main()
