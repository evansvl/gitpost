"""Channel post for a release. Channels can't show custom emoji (no Fragment usernames),
so posts use Unicode emoji only."""

import html
import re

from aiogram.types import InlineKeyboardMarkup

from .github import Release
from .keyboards import button
from .texts import plain

EXCERPT_LIMIT = 700

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_BULLET = re.compile(r"^\s*[-*+]\s+", re.M)
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`)(?=\S)(.+?)(?<=\S)\1")
_BLANKS = re.compile(r"\n{3,}")


def excerpt(markdown: str | None, limit: int = EXCERPT_LIMIT) -> str:
    """Release notes as short plain text (not escaped)."""
    if not markdown:
        return ""
    text = markdown.replace("\r\n", "\n")
    text = _COMMENT.sub("", text)
    text = _IMAGE.sub("", text)
    text = _LINK.sub(r"\1", text)
    text = _HTML_TAG.sub("", text)
    text = _HEADING.sub("", text)
    text = _BULLET.sub("• ", text)
    text = _EMPHASIS.sub(r"\2", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = _BLANKS.sub("\n\n", text).strip()
    if len(text) > limit:
        cut = text[:limit]
        space = cut.rfind(" ")
        text = (cut[:space] if space > limit * 0.6 else cut).rstrip() + "…"
    return text


def release_post(full_name: str, release: Release, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    tag = release.tag or release.name
    lines = [f"🚀 <b>{html.escape(full_name)}</b> · <code>{html.escape(tag)}</code>"]
    if release.name and release.name.strip() != tag:
        lines.append(f"<b>{html.escape(release.name.strip())}</b>")
    notes = excerpt(release.body)
    if notes:
        lines.append("")
        lines.append(f"<blockquote expandable>{html.escape(notes)}</blockquote>")
    markup = InlineKeyboardMarkup(inline_keyboard=[[
        button(plain(lang, "post_open"), "link", "primary", premium=False, url=release.url)
    ]])
    return "\n".join(lines), markup
