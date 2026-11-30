"""If Telegram rejects custom emoji (owner's Premium lapsed, not eligible), resend the
request with Unicode emoji and switch custom emoji off for the rest of the run."""

import logging

from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

from . import emoji

log = logging.getLogger(__name__)


def _strip_markup(markup):
    if isinstance(markup, InlineKeyboardMarkup):
        rows, attr = markup.inline_keyboard, "inline_keyboard"
    elif isinstance(markup, ReplyKeyboardMarkup):
        rows, attr = markup.keyboard, "keyboard"
    else:
        return markup, False
    changed = any(getattr(b, "icon_custom_emoji_id", None) for row in rows for b in row)
    if not changed:
        return markup, False
    new_rows = [[b.model_copy(update={"icon_custom_emoji_id": None}) for b in row] for row in rows]
    return markup.model_copy(update={attr: new_rows}), True


def strip_method(method):
    """A copy of the API call without custom emoji, or None if it had none."""
    update = {}
    for field in ("text", "caption"):
        value = getattr(method, field, None)
        if isinstance(value, str) and "<tg-emoji" in value:
            update[field] = emoji.strip(value)
    markup, changed = _strip_markup(getattr(method, "reply_markup", None))
    if changed:
        update["reply_markup"] = markup
    return method.model_copy(update=update) if update else None


class CustomEmojiFallback(BaseRequestMiddleware):
    async def __call__(self, make_request, bot, method):
        try:
            return await make_request(bot, method)
        except TelegramBadRequest as e:
            if "not modified" in e.message.lower():
                raise
            stripped = strip_method(method)
            if stripped is None:
                raise
            result = await make_request(bot, stripped)  # raises again if emoji weren't the cause
            emoji.disable(e.message)
            return result
