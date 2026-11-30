"""Emoji registry: Telegram custom (premium) emoji with Unicode fallbacks.

Custom emoji work only in messages the bot sends to private chats and groups, and only
while the bot's owner has Telegram Premium (or the bot owns Fragment usernames).
Channel posts therefore always use the Unicode fallback.

IDs are never guessed: get them with the admin command /emoji (send the bot premium
emoji, or `/emoji <pack name>`), then put them into EMOJI_CONFIG (JSON: {"key": "id"}).
"""

import html
import json
import logging
import os
import re

log = logging.getLogger(__name__)

# key -> Unicode fallback. Keys are what texts and buttons refer to.
FALLBACK: dict[str, str] = {
    "rocket": "🚀",
    "channel": "📣",
    "repo": "📦",
    "add": "➕",
    "back": "◀️",
    "help": "💡",
    "ok": "✅",
    "warn": "⚠️",
    "fail": "❌",
    "trash": "🗑",
    "send": "📤",
    "link": "🔗",
    "tag": "🏷",
    "wait": "⏳",
    "home": "🏠",
    "support": "❤️",
}

_ids: dict[str, str] = {}
_alts: dict[str, str] = {}  # the custom emoji's own Unicode emoji, used as its fallback
_disabled = False


def load(path: str | None) -> None:
    """Load custom emoji ids from a JSON file. Unknown keys and blanks are ignored."""
    _ids.clear()
    _alts.clear()
    if not path or not os.path.exists(path):
        return
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        log.error("Cannot read emoji config %s: %s", path, e)
        return
    for key, value in data.items():
        if key not in FALLBACK or not value:
            continue
        if isinstance(value, dict):  # {"id": "...", "emoji": "🔔"}
            cid, alt = str(value.get("id") or ""), value.get("emoji")
        else:
            cid, alt = str(value), None
        if cid.isdigit():
            _ids[key] = cid
            if alt:
                _alts[key] = alt
    log.info("Custom emoji loaded: %s", ", ".join(sorted(_ids)) or "none")


def disable(reason: str) -> None:
    """Called when Telegram rejects custom emoji (e.g. the owner's Premium lapsed)."""
    global _disabled
    if not _disabled:
        log.warning("Custom emoji disabled, using Unicode fallbacks: %s", reason)
    _disabled = True


def custom_id(key: str) -> str | None:
    return None if _disabled else _ids.get(key)


def text(key: str, premium: bool = True) -> str:
    """Emoji for HTML message text."""
    cid = custom_id(key) if premium else None
    if cid:
        return f'<tg-emoji emoji-id="{cid}">{html.escape(_alts.get(key, FALLBACK[key]))}</tg-emoji>'
    return FALLBACK[key]


def all_text(premium: bool = True) -> dict[str, str]:
    return {f"e_{k}": text(k, premium) for k in FALLBACK}


_TG_EMOJI = re.compile(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>', re.S)


def strip(html_text: str) -> str:
    """Replace custom emoji tags with their fallbacks."""
    return _TG_EMOJI.sub(r"\1", html_text)
