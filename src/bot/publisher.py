"""Sends release posts to channels and tells managers when a channel is lost."""

import asyncio
import html
import logging
from typing import Literal

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)

from .github import Release
from .render import release_post
from .storage import Channel
from .texts import t

log = logging.getLogger(__name__)

Outcome = Literal["ok", "gone", "error"]

# Bad Request texts meaning the bot can no longer post to the chat.
_GONE_MARKERS = ("chat not found", "rights", "not a member", "bot was kicked", "chat_write_forbidden")


class Publisher:
    def __init__(self, bot: Bot):
        self.bot = bot

    async def publish(self, chat_id: int, lang: str, full_name: str, release: Release) -> Outcome:
        text, markup = release_post(full_name, release, lang)
        for _ in range(3):
            try:
                await self.bot.send_message(chat_id, text, reply_markup=markup)
                return "ok"
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except TelegramForbiddenError:
                return "gone"
            except TelegramBadRequest as e:
                if any(m in e.message.lower() for m in _GONE_MARKERS):
                    return "gone"
                log.error("Cannot post %s to %s: %s", full_name, chat_id, e.message)
                return "error"
            except TelegramNetworkError as e:
                log.warning("Network error posting to %s: %s", chat_id, e)
                await asyncio.sleep(3)
        return "error"

    async def channel_lost(self, channel: Channel, managers: list[int]) -> None:
        log.info("Channel %s (%s) lost, notifying %d managers", channel.chat_id, channel.title, len(managers))
        for user_id in managers:
            try:
                await self.bot.send_message(
                    user_id, t(channel.lang, "channel_lost", title=html.escape(channel.title))
                )
            except Exception as e:  # the user may have blocked the bot; nothing else to do
                log.info("Cannot notify %s: %s", user_id, e)
