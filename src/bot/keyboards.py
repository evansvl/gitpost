"""Inline keyboards. Colors follow meaning: primary = the main step of a screen,
success = commit, danger = destructive (always behind a confirmation)."""

from typing import Literal

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    ChatAdministratorRights,
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    KeyboardButtonRequestChat,
    ReplyKeyboardMarkup,
)

from . import emoji
from .storage import Channel, Repo
from .texts import plain

Style = Literal["primary", "success", "danger"] | None

# Direct Mini App link: Telegram opens Tribute's donation page inside the app.
SUPPORT_URL = "https://t.me/tribute/app?startapp=dVew"


class Nav(CallbackData, prefix="nav"):
    to: str  # home | help | connect | gh | gh_login | gh_cancel | gh_logout


class Ch(CallbackData, prefix="ch"):
    action: str  # open | add | off | off_yes | own | star
    chat_id: int


class Rp(CallbackData, prefix="rp"):
    action: str  # open | post | del | del_yes
    chat_id: int
    repo_id: int


def _label(label: str, key: str | None, premium: bool) -> tuple[str, str | None]:
    """Custom emoji go into icon_custom_emoji_id; otherwise the Unicode emoji prefixes the label."""
    if key is None:
        return label, None
    cid = emoji.custom_id(key) if premium else None
    if cid:
        return label, cid
    return f"{emoji.FALLBACK[key]} {label}", None


def button(label: str, key: str | None = None, style: Style = None, premium: bool = True, **action):
    text, icon = _label(label, key, premium)
    return InlineKeyboardButton(text=text, icon_custom_emoji_id=icon, style=style, **action)


class Pk(CallbackData, prefix="pk"):
    action: str  # t (toggle) | p (page) | s (save) | x (no-op)
    i: int


def home(lang: str, channels: list[Channel], gh_login: str | None = None,
         gh_enabled: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [button(ch.title, "channel", callback_data=Ch(action="open", chat_id=ch.chat_id).pack())]
        for ch in channels
    ]
    rows.append([button(plain(lang, "btn_connect"), "add", "primary",
                        callback_data=Nav(to="connect").pack())])
    if gh_login:
        rows.append([button(f"GitHub: {gh_login}", "link", callback_data=Nav(to="gh").pack())])
    elif gh_enabled:
        rows.append([button(plain(lang, "btn_gh_login"), "link", callback_data=Nav(to="gh_login").pack())])
    rows.append([button(plain(lang, "btn_help"), "help", callback_data=Nav(to="help").pack())])
    rows.append([button(plain(lang, "btn_support"), "support", url=SUPPORT_URL)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_home(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [button(plain(lang, "btn_home"), "home", callback_data=Nav(to="home").pack())]
    ])


def channel(lang: str, chat_id: int, repos: list[Repo]) -> InlineKeyboardMarkup:
    rows = [[button(plain(lang, "btn_add_repo"), "add", "primary",
                    callback_data=Ch(action="add", chat_id=chat_id).pack())]]
    repo_buttons = [
        button(r.full_name, "repo", callback_data=Rp(action="open", chat_id=chat_id, repo_id=r.id).pack())
        for r in repos
    ]
    rows += [repo_buttons[i:i + 2] for i in range(0, len(repo_buttons), 2)]
    rows.append([button(plain(lang, "btn_disconnect"), "trash", "danger",
                        callback_data=Ch(action="off", chat_id=chat_id).pack())])
    rows.append([button(plain(lang, "btn_home"), "back", callback_data=Nav(to="home").pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm(lang: str, yes_key: str, yes_data: str, no_data: str) -> InlineKeyboardMarkup:
    # No icons on the destructive confirmation itself: the color and the words carry it.
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=plain(lang, yes_key), style="danger", callback_data=yes_data)],
        [InlineKeyboardButton(text=plain(lang, "btn_cancel"), callback_data=no_data)],
    ])


def add_repo(lang: str, chat_id: int, gh_state: str | None = None) -> InlineKeyboardMarkup:
    """gh_state: "linked" shows the pickers, "login" offers to sign in, None shows neither."""
    rows = []
    if gh_state == "linked":
        rows.append([
            button(plain(lang, "btn_pick_own"), "repo", "primary",
                   callback_data=Ch(action="own", chat_id=chat_id).pack()),
            button(plain(lang, "btn_pick_star"), "tag", callback_data=Ch(action="star", chat_id=chat_id).pack()),
        ])
    elif gh_state == "login":
        rows.append([button(plain(lang, "btn_gh_login"), "link", callback_data=Nav(to="gh_login").pack())])
    rows.append([button(plain(lang, "btn_cancel"), "back",
                        callback_data=Ch(action="open", chat_id=chat_id).pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows)


PAGE_SIZE = 8


def picker(lang: str, chat_id: int, items: list[str], selected: set[int], page: int) -> InlineKeyboardMarkup:
    pages = max(1, -(-len(items) // PAGE_SIZE))
    page = min(max(page, 0), pages - 1)
    rows = []
    for i in range(page * PAGE_SIZE, min(len(items), (page + 1) * PAGE_SIZE)):
        if i in selected:
            rows.append([button(items[i], "ok", callback_data=Pk(action="t", i=i).pack())])
        else:
            rows.append([InlineKeyboardButton(text=items[i], callback_data=Pk(action="t", i=i).pack())])
    if pages > 1:
        rows.append([
            InlineKeyboardButton(text="‹", callback_data=Pk(action="p", i=(page - 1) % pages).pack()),
            InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data=Pk(action="x", i=0).pack()),
            InlineKeyboardButton(text="›", callback_data=Pk(action="p", i=(page + 1) % pages).pack()),
        ])
    rows.append([button(f"{plain(lang, 'btn_save')} ({len(selected)})", "ok", "success",
                        callback_data=Pk(action="s", i=0).pack())])
    rows.append([button(plain(lang, "btn_back"), "back", callback_data=Ch(action="add", chat_id=chat_id).pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def gh_login(lang: str, url: str, code: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [button(plain(lang, "btn_gh_open"), "link", "primary", url=url)],
        [button(plain(lang, "btn_gh_copy"), "tag", copy_text=CopyTextButton(text=code))],
        [button(plain(lang, "btn_cancel"), "back", callback_data=Nav(to="gh_cancel").pack())],
    ])


def gh_account(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [button(plain(lang, "btn_gh_logout"), "trash", callback_data=Nav(to="gh_logout").pack())],
        [button(plain(lang, "btn_home"), "back", callback_data=Nav(to="home").pack())],
    ])


def repo(lang: str, chat_id: int, r: Repo) -> InlineKeyboardMarkup:
    rows = []
    if r.last_release_id:
        rows.append([button(plain(lang, "btn_publish"), "send", "success",
                            callback_data=Rp(action="post", chat_id=chat_id, repo_id=r.id).pack())])
    rows.append([button(plain(lang, "btn_open_github"), "link", url=f"https://github.com/{r.full_name}")])
    rows.append([button(plain(lang, "btn_remove_repo"), "trash", "danger",
                        callback_data=Rp(action="del", chat_id=chat_id, repo_id=r.id).pack())])
    rows.append([button(plain(lang, "btn_back"), "back",
                        callback_data=Ch(action="open", chat_id=chat_id).pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows)


CHANNEL_REQUEST_ID = 1

_NO_RIGHTS = dict(
    is_anonymous=False, can_manage_chat=False, can_delete_messages=False,
    can_manage_video_chats=False, can_restrict_members=False, can_promote_members=False,
    can_change_info=False, can_invite_users=False, can_post_stories=False,
    can_edit_stories=False, can_delete_stories=False, can_send_welcome_messages=False,
)


def pick_channel(lang: str) -> ReplyKeyboardMarkup:
    text, icon = _label(plain(lang, "btn_pick_channel"), "channel", True)
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(
                text=text,
                icon_custom_emoji_id=icon,
                style="primary",
                request_chat=KeyboardButtonRequestChat(
                    request_id=CHANNEL_REQUEST_ID,
                    chat_is_channel=True,
                    bot_administrator_rights=ChatAdministratorRights(**_NO_RIGHTS, can_post_messages=True),
                    user_administrator_rights=ChatAdministratorRights(**_NO_RIGHTS, can_post_messages=True),
                    request_title=True,
                    request_username=True,
                ),
            )],
            [KeyboardButton(text=plain(lang, "btn_cancel"))],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
