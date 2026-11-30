"""Private-chat UI: home → channel → repository, plus connecting channels and adding repos."""

import asyncio
import html
import logging
import re
from contextlib import suppress
from typing import Literal

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    ChatMemberAdministrator,
    ChatMemberOwner,
    ChatMemberUpdated,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
)

from . import keyboards as kb
from .checker import Checker, ensure_baseline
from .config import Config
from .github import GitHub, Unauthorized
from .publisher import Publisher
from .repo_input import parse_many
from .storage import Channel, Storage
from .texts import TEXTS, interval_label, lang_of, plain, t

log = logging.getLogger(__name__)

router = Router(name="ui")
router.message.filter(F.chat.type == "private")

CANCEL_LABELS = {TEXTS[lang]["btn_cancel"] for lang in TEXTS}
_USERNAME = re.compile(r"^(?:@|(?:https?://)?t\.me/)([A-Za-z][A-Za-z0-9_]{3,31})/?$")


class Flow(StatesGroup):
    connect = State()
    add_repo = State()
    pick = State()


# Set from __main__: whether GitHub sign-in is configured (GITHUB_CLIENT_ID).
GH_LOGIN_ENABLED = False
_login_tasks: dict[int, asyncio.Task] = {}


# --- rendering helpers -------------------------------------------------------

async def show(msg, text: str, markup: InlineKeyboardMarkup | None, edit: bool) -> None:
    """Edit the screen in place when navigating by buttons, otherwise send a new message."""
    if not isinstance(msg, Message):  # InaccessibleMessage: a button under a very old message
        await msg.bot.send_message(msg.chat.id, text, reply_markup=markup)
        return
    if edit:
        try:
            await msg.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as e:
            if "not modified" in e.message:
                return
    await msg.answer(text, reply_markup=markup)


async def home_screen(user_id: int, lang: str, db: Storage):
    channels = await db.user_channels(user_id)
    account = await db.get_github(user_id)
    markup = kb.home(lang, channels, account[0] if account else None, GH_LOGIN_ENABLED)
    if not channels:
        return t(lang, "home_empty"), markup
    n_channels, n_repos = await db.user_counts(user_id)
    return t(lang, "home", channels=n_channels, repos=n_repos), markup


async def add_repo_screen(lang: str, ch: Channel, user_id: int, db: Storage):
    account = await db.get_github(user_id)
    gh_state = "linked" if account else ("login" if GH_LOGIN_ENABLED else None)
    return t(lang, "add_repo_prompt", title=html.escape(ch.title)), kb.add_repo(lang, ch.chat_id, gh_state)


async def channel_screen(lang: str, ch: Channel, db: Storage):
    repos = await db.channel_repos(ch.chat_id)
    if repos:
        lines = "\n".join(
            t(lang, "repo_line", repo=html.escape(r.full_name),
              tag=html.escape(r.last_tag) if r.last_tag else plain(lang, "no_releases"))
            for r in repos
        )
        body = t(lang, "channel_list", count=len(repos), lines=lines)
    else:
        body = plain(lang, "channel_empty")
    return t(lang, "channel", title=html.escape(ch.title), body=body), kb.channel(lang, ch.chat_id, repos)


Access = Literal["ok", "no_access", "gone", "lost", "error"]


async def check_access(bot: Bot, db: Storage, chat_id: int, user_id: int) -> tuple[Access, Channel | None]:
    """The channel must still be connected and the user must still be one of its admins."""
    ch = await db.get_channel(chat_id)
    if ch is None:
        return "gone", None
    try:
        admins = await bot.get_chat_administrators(chat_id)
    except TelegramAPIError as e:
        # Never let someone through when we can't verify them.
        log.warning("Cannot verify admins of %s: %s", chat_id, e)
        if bot_lost_chat(e):
            await db.delete_channel(chat_id)
            return "lost", ch
        return "error", ch
    if not any(a.user.id == user_id for a in admins):
        await db.remove_manager(chat_id, user_id)
        return "no_access", ch
    return "ok", ch


def bot_lost_chat(e: TelegramAPIError) -> bool:
    """Telegram says the bot is no longer in the channel (removed, or a different bot token)."""
    if isinstance(e, TelegramForbiddenError):
        return True
    return isinstance(e, TelegramBadRequest) and any(
        m in e.message.lower() for m in ("chat not found", "not a member", "kicked")
    )


ACCESS_ERRORS = {"gone": "err_gone", "no_access": "err_no_access", "lost": "err_lost"}


async def guard(cb: CallbackQuery, bot: Bot, db: Storage, chat_id: int) -> Channel | None:
    lang = lang_of(cb.from_user.language_code)
    access, ch = await check_access(bot, db, chat_id, cb.from_user.id)
    if access == "ok":
        return ch
    if access == "error":
        await cb.answer(plain(lang, "error"), show_alert=True)
        return None
    await cb.answer(plain(lang, ACCESS_ERRORS[access]), show_alert=True)
    text, markup = await home_screen(cb.from_user.id, lang, db)
    await show(cb.message, text, markup, edit=True)
    return None


# --- home, help ----------------------------------------------------------------

@router.message(CommandStart())
@router.message(Command("channels"))
async def cmd_start(message: Message, state: FSMContext, db: Storage):
    await state.clear()
    lang = lang_of(message.from_user.language_code)
    await db.touch_user(message.from_user.id, lang)
    text, markup = await home_screen(message.from_user.id, lang, db)
    await message.answer(text, reply_markup=markup)


@router.message(Command("help"))
async def cmd_help(message: Message, checker: Checker):
    lang = lang_of(message.from_user.language_code)
    await message.answer(t(lang, "help", interval=interval_label(lang, checker.interval)),
                         reply_markup=kb.back_home(lang))


@router.callback_query(kb.Nav.filter(F.to == "home"))
async def nav_home(cb: CallbackQuery, state: FSMContext, db: Storage):
    await state.clear()
    lang = lang_of(cb.from_user.language_code)
    await cb.answer()
    text, markup = await home_screen(cb.from_user.id, lang, db)
    await show(cb.message, text, markup, edit=True)


@router.callback_query(kb.Nav.filter(F.to == "help"))
async def nav_help(cb: CallbackQuery, checker: Checker):
    lang = lang_of(cb.from_user.language_code)
    await cb.answer()
    await show(cb.message, t(lang, "help", interval=interval_label(lang, checker.interval)),
               kb.back_home(lang), edit=True)


# --- connecting a channel ---------------------------------------------------------

@router.callback_query(kb.Nav.filter(F.to == "connect"))
async def nav_connect(cb: CallbackQuery, state: FSMContext):
    lang = lang_of(cb.from_user.language_code)
    await cb.answer()
    await state.set_state(Flow.connect)
    # A reply keyboard can't replace an inline one, so this is a new message.
    await cb.message.answer(t(lang, "connect_prompt"), reply_markup=kb.pick_channel(lang))


@router.message(F.chat_shared)
async def on_chat_shared(message: Message, state: FSMContext, bot: Bot, db: Storage, cfg: Config):
    await connect_channel(message, message.chat_shared.chat_id, state, bot, db, cfg)


@router.message(Flow.connect, F.text.in_(CANCEL_LABELS))
async def connect_cancel(message: Message, state: FSMContext, db: Storage):
    await state.clear()
    lang = lang_of(message.from_user.language_code)
    await message.answer(plain(lang, "connect_cancelled"), reply_markup=ReplyKeyboardRemove())
    text, markup = await home_screen(message.from_user.id, lang, db)
    await message.answer(text, reply_markup=markup)


@router.message(Flow.connect, F.text)
async def connect_by_username(message: Message, state: FSMContext, bot: Bot, db: Storage, cfg: Config):
    lang = lang_of(message.from_user.language_code)
    m = _USERNAME.match(message.text.strip())
    if not m:
        await message.answer(t(lang, "connect_not_channel"))
        return
    try:
        chat = await bot.get_chat(f"@{m.group(1)}")
    except (TelegramBadRequest, TelegramForbiddenError):
        await message.answer(t(lang, "err_channel_not_found"))
        return
    await connect_channel(message, chat.id, state, bot, db, cfg)


async def connect_channel(message: Message, chat_id: int, state: FSMContext, bot: Bot, db: Storage, cfg: Config):
    lang = lang_of(message.from_user.language_code)
    user_id = message.from_user.id
    try:
        chat = await bot.get_chat(chat_id)
        me = await bot.get_chat_member(chat_id, bot.id)
        admins = await bot.get_chat_administrators(chat_id)
    except (TelegramBadRequest, TelegramForbiddenError):
        await message.answer(t(lang, "err_channel_not_found"))
        return
    title = html.escape(chat.title or str(chat_id))
    if chat.type != "channel":
        await message.answer(t(lang, "err_channel_not_found"))
        return
    can_post = isinstance(me, ChatMemberOwner) or (
        isinstance(me, ChatMemberAdministrator) and me.can_post_messages
    )
    if not can_post:
        await message.answer(t(lang, "err_bot_not_admin", title=title))
        return
    if not any(a.user.id == user_id for a in admins):
        await message.answer(t(lang, "err_user_not_admin"))
        return
    mine = await db.user_channels(user_id)
    if len(mine) >= cfg.max_channels and all(c.chat_id != chat_id for c in mine):
        await message.answer(t(lang, "err_channel_limit", limit=cfg.max_channels),
                             reply_markup=ReplyKeyboardRemove())
        await state.clear()
        return

    existing = await db.get_channel(chat_id)
    await db.upsert_channel(chat_id, chat.title or str(chat_id), chat.username,
                            existing.lang if existing else lang, added_by=user_id)
    await state.clear()
    await message.answer(t(lang, "channel_connected", title=title), reply_markup=ReplyKeyboardRemove())
    ch = await db.get_channel(chat_id)
    text, markup = await channel_screen(lang, ch, db)
    await message.answer(text, reply_markup=markup)


# --- channel screen ------------------------------------------------------------------

@router.callback_query(kb.Ch.filter(F.action == "open"))
async def channel_open(cb: CallbackQuery, callback_data: kb.Ch, state: FSMContext, bot: Bot, db: Storage):
    await state.clear()
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    await cb.answer()
    text, markup = await channel_screen(lang_of(cb.from_user.language_code), ch, db)
    await show(cb.message, text, markup, edit=True)


@router.callback_query(kb.Ch.filter(F.action == "off"))
async def channel_off(cb: CallbackQuery, callback_data: kb.Ch, bot: Bot, db: Storage):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    await cb.answer()
    count = len(await db.channel_repos(ch.chat_id))
    await show(
        cb.message,
        t(lang, "confirm_disconnect", title=html.escape(ch.title), count=count),
        kb.confirm(lang, "btn_confirm_disconnect",
                   kb.Ch(action="off_yes", chat_id=ch.chat_id).pack(),
                   kb.Ch(action="open", chat_id=ch.chat_id).pack()),
        edit=True,
    )


@router.callback_query(kb.Ch.filter(F.action == "off_yes"))
async def channel_off_yes(cb: CallbackQuery, callback_data: kb.Ch, bot: Bot, db: Storage):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    await db.delete_channel(ch.chat_id)
    try:
        await bot.leave_chat(ch.chat_id)
    except (TelegramBadRequest, TelegramForbiddenError):
        pass
    await cb.answer(plain(lang, "disconnected"))
    text, markup = await home_screen(cb.from_user.id, lang, db)
    await show(cb.message, text, markup, edit=True)


# --- adding repositories ---------------------------------------------------------------

@router.callback_query(kb.Ch.filter(F.action == "add"))
async def repo_add_start(cb: CallbackQuery, callback_data: kb.Ch, state: FSMContext, bot: Bot, db: Storage):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    await cb.answer()
    await state.set_state(Flow.add_repo)
    await state.set_data({"chat_id": ch.chat_id})
    text, markup = await add_repo_screen(lang, ch, cb.from_user.id, db)
    await show(cb.message, text, markup, edit=True)


@router.message(Flow.add_repo, F.text)
async def repo_add_text(message: Message, state: FSMContext, bot: Bot, db: Storage, gh: GitHub, cfg: Config):
    lang = lang_of(message.from_user.language_code)
    chat_id = (await state.get_data()).get("chat_id")
    access, ch = await check_access(bot, db, chat_id, message.from_user.id)
    if access == "error":
        await message.answer(plain(lang, "error"))
        return
    if access != "ok":
        await state.clear()
        await message.answer(plain(lang, ACCESS_ERRORS[access]))
        return

    names, unparsed = parse_many(message.text)
    if not names:
        await message.answer(t(lang, "add_repo_parse_error"), reply_markup=kb.add_repo(lang, chat_id))
        return

    progress = await message.answer(t(lang, "add_repo_checking"))
    account = await db.get_github(message.from_user.id)
    token = account[1] if account else None  # never spend someone else's quota on your lookups
    report = await apply_repos(db, gh, cfg, lang, chat_id, names, [], token, verified=False)
    if unparsed:
        report.append(t(lang, "unparsed", items=_items(unparsed[:10])))
    await state.clear()
    text, markup = await channel_screen(lang, ch, db)
    await show(progress, "\n".join(report) + "\n\n" + text, markup, edit=True)


def _items(xs: list[str], limit: int = 10) -> str:
    """Inline list of repos, capped so a report always fits in one message."""
    shown = ", ".join(f"<code>{html.escape(x)}</code>" for x in xs[:limit])
    return shown + (f" +{len(xs) - limit}" if len(xs) > limit else "")


async def apply_repos(db: Storage, gh: GitHub, cfg: Config, lang: str, chat_id: int,
                      add: list[str], remove: list[int], token: str | None, verified: bool) -> list[str]:
    """Subscribe the channel to `add` and unsubscribe it from `remove` (repo ids).
    Returns report lines. `verified` names come from GitHub's own lists: no lookup needed."""
    added, already, missing, failed, over = [], [], [], [], add[cfg.max_repos:]
    removed = []
    for repo_id in remove:
        repo = await db.get_repo(repo_id)
        await db.unsubscribe(chat_id, repo_id)
        if repo:
            removed.append(repo.full_name)
    subscribed = {r.id for r in await db.channel_repos(chat_id)}
    for name in add[:cfg.max_repos]:
        canonical = name if verified else await gh.get_repo(name, token=token)
        if canonical is None:
            missing.append(name)
            continue
        if canonical is False:
            failed.append(name)
            continue
        repo = await db.upsert_repo(canonical)
        if repo.id in subscribed:
            already.append(canonical)
            continue
        if len(subscribed) >= cfg.max_repos:
            over.append(canonical)
            continue
        await ensure_baseline(db, gh, repo, token)
        await db.subscribe(chat_id, repo.id)
        subscribed.add(repo.id)
        added.append(canonical)

    report = []
    if added:
        report.append(t(lang, "added", items=_items(added)))
    if removed:
        report.append(t(lang, "removed_list", items=_items(removed)))
    if already:
        report.append(t(lang, "already", items=_items(already)))
    if missing:
        report.append(t(lang, "not_found", items=_items(missing)))
    if failed:
        report.append(t(lang, "gh_error", items=_items(failed)))
    if over:
        report.append(t(lang, "repo_limit", limit=cfg.max_repos, items=_items(over)))
    if not report:
        report.append(plain(lang, "nothing_changed"))
    return report


# --- picking repositories from the user's GitHub lists ---------------------------------------

def _pick_text(lang: str, data: dict) -> str:
    source = plain(lang, "pick_star" if data["pick_src"] == "star" else "pick_own")
    return t(lang, "pick", source=source, title=html.escape(data["title"]), count=len(data["sel"]))


@router.callback_query(kb.Ch.filter(F.action.in_({"own", "star"})))
async def pick_open(cb: CallbackQuery, callback_data: kb.Ch, state: FSMContext, bot: Bot, db: Storage, gh: GitHub):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    account = await db.get_github(cb.from_user.id)
    if not account:
        await cb.answer(plain(lang, "gh_expired"), show_alert=True)
        return
    await cb.answer()  # before the GitHub calls: a late answer is rejected by Telegram
    problem = None
    try:
        items = await gh.user_repos(account[1], starred=callback_data.action == "star")
    except Unauthorized:
        await db.invalidate_token(account[1])
        items, problem = [], "gh_expired"
    except Exception as e:
        log.warning("Cannot list repos for %s: %s", cb.from_user.id, e)
        items, problem = [], "gh_unavailable"
    if not items:
        text, markup = await add_repo_screen(lang, ch, cb.from_user.id, db)
        await show(cb.message, f"{t(lang, 'e_warn_line', msg=plain(lang, problem or 'pick_empty'))}\n\n{text}",
                   markup, edit=True)
        return
    current = {r.full_name.lower() for r in await db.channel_repos(ch.chat_id)}
    data = {
        "chat_id": ch.chat_id, "title": ch.title, "pick_src": callback_data.action, "items": items,
        "sel": [i for i, name in enumerate(items) if name.lower() in current], "page": 0,
    }
    await state.set_state(Flow.pick)
    await state.set_data(data)
    await show(cb.message, _pick_text(lang, data),
               kb.picker(lang, ch.chat_id, items, set(data["sel"]), 0), edit=True)


@router.callback_query(Flow.pick, kb.Pk.filter())
async def pick_action(cb: CallbackQuery, callback_data: kb.Pk, state: FSMContext, bot: Bot, db: Storage,
                      gh: GitHub, cfg: Config):
    lang = lang_of(cb.from_user.language_code)
    data = await state.get_data()
    sel = set(data["sel"])
    if callback_data.action == "x":
        await cb.answer()
        return
    if callback_data.action == "t" and 0 <= callback_data.i < len(data["items"]):
        sel.symmetric_difference_update({callback_data.i})
        data["sel"] = sorted(sel)
    elif callback_data.action == "p":
        data["page"] = callback_data.i
    elif callback_data.action == "s":
        ch = await guard(cb, bot, db, data["chat_id"])
        if not ch:
            return
        await cb.answer()
        chosen = {data["items"][i].lower(): data["items"][i] for i in sel}
        in_list = {name.lower() for name in data["items"]}
        current = await db.channel_repos(ch.chat_id)
        add = [name for key, name in chosen.items() if key not in {r.full_name.lower() for r in current}]
        remove = [r.id for r in current if r.full_name.lower() in in_list and r.full_name.lower() not in chosen]
        account = await db.get_github(cb.from_user.id)
        token = account[1] if account else None
        report = await apply_repos(db, gh, cfg, lang, ch.chat_id, add, remove, token, verified=True)
        await state.clear()
        text, markup = await channel_screen(lang, ch, db)
        await show(cb.message, "\n".join(report) + "\n\n" + text, markup, edit=True)
        return
    await state.set_data(data)
    await cb.answer()
    await show(cb.message, _pick_text(lang, data),
               kb.picker(lang, data["chat_id"], data["items"], sel, data["page"]), edit=True)


@router.callback_query(kb.Pk.filter())
async def pick_stale(cb: CallbackQuery, db: Storage):
    """A picker button pressed after the bot restarted or the flow ended."""
    lang = lang_of(cb.from_user.language_code)
    await cb.answer()
    text, markup = await home_screen(cb.from_user.id, lang, db)
    await show(cb.message, text, markup, edit=True)


# --- GitHub sign-in (OAuth device flow) -------------------------------------------------------

@router.callback_query(kb.Nav.filter(F.to == "gh_login"))
async def gh_login(cb: CallbackQuery, db: Storage, gh: GitHub):
    lang = lang_of(cb.from_user.language_code)
    if not gh.client_id:
        await cb.answer(plain(lang, "gh_login_unavailable"), show_alert=True)
        return
    try:
        code = await gh.start_device_flow()
    except Exception as e:
        log.error("Device flow start failed: %s", e)
        await cb.answer(plain(lang, "gh_login_unavailable"), show_alert=True)
        return
    await cb.answer()
    msg = await cb.message.answer(
        t(lang, "gh_login", code=html.escape(code.user_code), minutes=max(1, code.expires_in // 60)),
        reply_markup=kb.gh_login(lang, code.verification_uri, code.user_code),
    )
    user_id = cb.from_user.id
    old = _login_tasks.pop(user_id, None)
    if old:
        old.cancel()
    _login_tasks[user_id] = asyncio.create_task(_finish_login(msg, user_id, lang, code, gh, db))


async def _finish_login(msg: Message, user_id: int, lang: str, code, gh: GitHub, db: Storage) -> None:
    try:
        token = await gh.poll_device_flow(code)
        login = await gh.get_login(token) if token else None
        if login:
            await db.set_github(user_id, login, token)
            await msg.edit_text(t(lang, "gh_login_ok", login=html.escape(login)), reply_markup=kb.back_home(lang))
        else:
            await msg.edit_text(t(lang, "gh_login_failed"), reply_markup=kb.back_home(lang))
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("GitHub sign-in failed for %s", user_id)
        with suppress(TelegramAPIError):
            await msg.edit_text(t(lang, "gh_login_failed"), reply_markup=kb.back_home(lang))
    finally:
        if _login_tasks.get(user_id) is asyncio.current_task():
            _login_tasks.pop(user_id, None)


@router.callback_query(kb.Nav.filter(F.to == "gh_cancel"))
async def gh_cancel(cb: CallbackQuery, db: Storage):
    task = _login_tasks.pop(cb.from_user.id, None)
    if task:
        task.cancel()
    lang = lang_of(cb.from_user.language_code)
    await cb.answer()
    text, markup = await home_screen(cb.from_user.id, lang, db)
    await show(cb.message, text, markup, edit=True)


@router.callback_query(kb.Nav.filter(F.to == "gh"))
async def gh_account(cb: CallbackQuery, db: Storage):
    lang = lang_of(cb.from_user.language_code)
    account = await db.get_github(cb.from_user.id)
    await cb.answer()
    if not account:
        text, markup = await home_screen(cb.from_user.id, lang, db)
    else:
        text, markup = t(lang, "gh_account", login=html.escape(account[0])), kb.gh_account(lang)
    await show(cb.message, text, markup, edit=True)


@router.callback_query(kb.Nav.filter(F.to == "gh_logout"))
async def gh_logout(cb: CallbackQuery, db: Storage):
    lang = lang_of(cb.from_user.language_code)
    await db.delete_github(cb.from_user.id)
    await cb.answer(plain(lang, "gh_logged_out"))
    text, markup = await home_screen(cb.from_user.id, lang, db)
    await show(cb.message, text, markup, edit=True)


# --- repository screen -------------------------------------------------------------------

async def _repo_view(lang: str, ch: Channel, repo) -> tuple[str, InlineKeyboardMarkup]:
    if repo.last_tag and repo.last_url:
        release = t(lang, "repo_release", url=html.escape(repo.last_url), tag=html.escape(repo.last_tag))
    else:
        release = plain(lang, "repo_no_release")
    text = t(lang, "repo", repo=html.escape(repo.full_name), title=html.escape(ch.title), release=release)
    return text, kb.repo(lang, ch.chat_id, repo)


async def _subscribed_repo(db: Storage, chat_id: int, repo_id: int):
    return next((r for r in await db.channel_repos(chat_id) if r.id == repo_id), None)


@router.callback_query(kb.Rp.filter(F.action == "open"))
async def repo_open(cb: CallbackQuery, callback_data: kb.Rp, bot: Bot, db: Storage):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    repo = await _subscribed_repo(db, ch.chat_id, callback_data.repo_id)
    await cb.answer()
    if repo is None:
        text, markup = await channel_screen(lang, ch, db)
    else:
        text, markup = await _repo_view(lang, ch, repo)
    await show(cb.message, text, markup, edit=True)


@router.callback_query(kb.Rp.filter(F.action == "post"))
async def repo_post(cb: CallbackQuery, callback_data: kb.Rp, bot: Bot, db: Storage, gh: GitHub,
                    publisher: Publisher):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    repo = await _subscribed_repo(db, ch.chat_id, callback_data.repo_id)
    if repo is None:
        await cb.answer()
        return
    account = await db.get_github(cb.from_user.id)
    res = await gh.latest_release(repo.full_name, wait=False, token=account[1] if account else None)
    if res.status == "no_release":
        await cb.answer(plain(lang, "publish_no_release"), show_alert=True)
        return
    if res.status != "ok":
        await cb.answer(plain(lang, "gh_unavailable"), show_alert=True)
        return
    outcome = await publisher.publish(ch.chat_id, ch.lang, repo.full_name, res.release)
    await cb.answer(plain(lang, "published" if outcome == "ok" else "publish_failed"),
                    show_alert=outcome != "ok")


@router.callback_query(kb.Rp.filter(F.action == "del"))
async def repo_del(cb: CallbackQuery, callback_data: kb.Rp, bot: Bot, db: Storage):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    repo = await db.get_repo(callback_data.repo_id)
    await cb.answer()
    if repo is None:
        return
    await show(
        cb.message,
        t(lang, "confirm_remove", repo=html.escape(repo.full_name), title=html.escape(ch.title)),
        kb.confirm(lang, "btn_confirm_remove",
                   kb.Rp(action="del_yes", chat_id=ch.chat_id, repo_id=repo.id).pack(),
                   kb.Rp(action="open", chat_id=ch.chat_id, repo_id=repo.id).pack()),
        edit=True,
    )


@router.callback_query(kb.Rp.filter(F.action == "del_yes"))
async def repo_del_yes(cb: CallbackQuery, callback_data: kb.Rp, bot: Bot, db: Storage):
    ch = await guard(cb, bot, db, callback_data.chat_id)
    if not ch:
        return
    lang = lang_of(cb.from_user.language_code)
    await db.unsubscribe(ch.chat_id, callback_data.repo_id)
    await cb.answer(plain(lang, "removed"))
    text, markup = await channel_screen(lang, ch, db)
    await show(cb.message, text, markup, edit=True)


# --- bot removed from a channel -------------------------------------------------------------

@router.my_chat_member(F.chat.type == "channel")
async def on_my_chat_member(event: ChatMemberUpdated, db: Storage, publisher: Publisher):
    member = event.new_chat_member
    can_post = isinstance(member, ChatMemberOwner) or (
        isinstance(member, ChatMemberAdministrator) and member.can_post_messages
    )
    if can_post:
        return
    ch = await db.get_channel(event.chat.id)
    if ch is None:
        return
    managers = await db.delete_channel(ch.chat_id)
    await publisher.channel_lost(ch, managers)


# --- anything else in private chat: show the home screen ---------------------------------------

@router.message(StateFilter(None))
async def fallback(message: Message, db: Storage):
    lang = lang_of(message.from_user.language_code)
    text, markup = await home_screen(message.from_user.id, lang, db)
    await message.answer(text, reply_markup=markup)
