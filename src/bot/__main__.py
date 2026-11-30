import asyncio
import logging
from contextlib import suppress

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from dotenv import load_dotenv

from . import admin, emoji, handlers
from .checker import Checker
from .config import Config
from .fallback import CustomEmojiFallback
from .github import GitHub
from .publisher import Publisher
from .storage import Storage
from .texts import TEXTS

log = logging.getLogger("bot")


async def set_profile(bot: Bot) -> None:
    """Commands, name and descriptions per language. Failures here must not stop the bot."""
    for lang in TEXTS:
        code = None if lang == "en" else lang
        tx = TEXTS[lang]
        try:
            await bot.set_my_commands([
                BotCommand(command="start", description=tx["cmd_start"]),
                BotCommand(command="help", description=tx["cmd_help"]),
            ], language_code=code)
            if (await bot.get_my_name(language_code=code)).name != tx["bot_name"]:
                await bot.set_my_name(name=tx["bot_name"], language_code=code)
            if (await bot.get_my_short_description(language_code=code)).short_description != tx["bot_short"]:
                await bot.set_my_short_description(short_description=tx["bot_short"], language_code=code)
            if (await bot.get_my_description(language_code=code)).description != tx["bot_description"]:
                await bot.set_my_description(description=tx["bot_description"], language_code=code)
        except Exception as e:  # e.g. flood limits on profile edits
            log.warning("Cannot update bot profile (%s): %s", lang, e)


async def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    cfg = Config.from_env()

    emoji.load(cfg.emoji_path())
    db = Storage(cfg.db_path)
    await db.connect()
    await db.import_legacy(cfg.legacy_path, cfg.admin_id)

    bot = Bot(cfg.token, default=DefaultBotProperties(parse_mode="HTML", link_preview_is_disabled=True))
    bot.session.middleware(CustomEmojiFallback())

    if not cfg.github_client_id:
        log.warning("GITHUB_CLIENT_ID is not set: no GitHub sign-in, checks run anonymously (60 requests/hour)")

    handlers.GH_LOGIN_ENABLED = bool(cfg.github_client_id)
    async with GitHub(client_id=cfg.github_client_id) as gh:
        publisher = Publisher(bot)
        checker = Checker(db, gh, publisher, cfg.check_interval)
        dp = Dispatcher(storage=MemoryStorage(), db=db, gh=gh, cfg=cfg, checker=checker, publisher=publisher)
        if cfg.admin_id:
            dp.include_router(admin.build(cfg.admin_id))
        dp.include_router(handlers.router)

        await set_profile(bot)
        me = await bot.get_me()
        log.info("Started as @%s", me.username)
        task = asyncio.create_task(checker.run_forever())
        try:
            await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
        finally:
            task.cancel()
            await db.close()
            await bot.session.close()


if __name__ == "__main__":
    with suppress(KeyboardInterrupt):
        asyncio.run(main())
