"""Owner-only commands: /stats and /emoji (collect custom emoji ids for emoji.json)."""

import html
import json

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from . import emoji
from .checker import Checker
from .github import GitHub
from .storage import Storage


def build(admin_id: int) -> Router:
    router = Router(name="admin")
    router.message.filter(F.chat.type == "private", F.from_user.id == admin_id)

    @router.message(Command("stats"))
    async def stats(message: Message, db: Storage, gh: GitHub, checker: Checker):
        s = await db.stats()
        await message.answer(
            "<b>Stats</b>\n"
            f"users: {s['users']}\nchannels: {s['channels']}\nrepos: {s['repos']}\n"
            f"subscriptions: {s['subscriptions']}\n"
            f"check interval: {checker.interval}s\n"
            f"GitHub accounts: {s['github_accounts']}"
        )

    @router.message(Command("emoji"))
    async def emoji_ids(message: Message, command: CommandObject, bot: Bot):
        """Send premium emoji after /emoji, or /emoji <pack name | t.me/addemoji/link>."""
        found: list[tuple[str, str]] = []
        for ent in message.entities or []:
            if ent.type == "custom_emoji":
                found.append((ent.extract_from(message.text), ent.custom_emoji_id))
        if not found and command.args:
            name = command.args.strip().rstrip("/").split("/")[-1]
            try:
                pack = await bot.get_sticker_set(name)
            except TelegramBadRequest as e:
                await message.answer(f"Pack not found: {html.escape(e.message)}")
                return
            found = [(s.emoji or "?", s.custom_emoji_id) for s in pack.stickers if s.custom_emoji_id]
        if not found:
            await message.answer(
                "Send <code>/emoji</code> followed by premium emoji, or "
                "<code>/emoji pack_name</code>.\n\nKeys: " + ", ".join(emoji.FALLBACK)
            )
            return
        lines = [f'<tg-emoji emoji-id="{cid}">{html.escape(e)}</tg-emoji> <code>{cid}</code>'
                 for e, cid in found[:80]]
        await message.answer("\n".join(lines))
        template = {key: "" for key in emoji.FALLBACK}
        await message.answer("<pre>" + html.escape(json.dumps(template, indent=1)) + "</pre>")

    return router
