"""All user-facing strings (ru/en). Values passed to t() must already be HTML-escaped."""

from . import emoji

RU_LIKE = {"ru", "uk", "be", "kk"}


def lang_of(language_code: str | None) -> str:
    return "ru" if (language_code or "").split("-")[0].lower() in RU_LIKE else "en"


TEXTS: dict[str, dict[str, str]] = {
    "ru": {
        # home
        "home": (
            "{e_rocket} <b>Релизы GitHub — в твои каналы</b>\n\n"
            "Как только в репозитории выходит новый релиз, я публикую пост в подключённые каналы.\n\n"
            "Каналов: <b>{channels}</b> · репозиториев: <b>{repos}</b>"
        ),
        "home_empty": (
            "{e_rocket} <b>Релизы GitHub — в твои каналы</b>\n\n"
            "Как только в репозитории выходит новый релиз, я публикую пост в твой канал.\n\n"
            "Начни с подключения канала — это займёт полминуты."
        ),
        "help": (
            "{e_help} <b>Как это работает</b>\n\n"
            "1. Подключи канал — я добавлюсь туда админом с правом публикации.\n"
            "2. Добавь репозитории GitHub: <code>owner/repo</code> или ссылку.\n"
            "3. Когда выходит новый релиз, я публикую пост в канал.\n\n"
            "Проверяю обновления примерно раз в {interval}. Пре-релизы и черновики не публикую.\n"
            "Управлять каналом могут все его администраторы."
        ),
        "btn_connect": "Подключить канал",
        "btn_help": "Как это работает",
        "btn_support": "Поддержать проект",
        "btn_home": "К каналам",
        "btn_back": "Назад",
        "btn_cancel": "Отмена",
        # connect channel
        "connect_prompt": (
            "{e_channel} <b>Подключение канала</b>\n\n"
            "Нажми «Выбрать канал» внизу и укажи канал — я добавлюсь туда админом "
            "с правом публикации.\n\n"
            "Уже добавил меня вручную? Просто пришли @username канала."
        ),
        "btn_pick_channel": "Выбрать канал",
        "connect_cancelled": "Подключение отменено.",
        "connect_not_channel": "{e_warn} Пришли @username канала или нажми «Выбрать канал» внизу.",
        "err_channel_not_found": (
            "{e_warn} Не нашёл такой канал. Проверь @username и что я добавлен туда администратором."
        ),
        "err_bot_not_admin": (
            "{e_warn} У меня нет права публиковать в «{title}». Сделай меня администратором "
            "с правом «Публикация сообщений» и попробуй ещё раз."
        ),
        "err_user_not_admin": "{e_warn} Подключать канал могут только его администраторы.",
        "err_channel_limit": "{e_warn} Можно подключить не больше {limit} каналов.",
        "channel_connected": "{e_ok} Канал «{title}» подключён. Теперь добавь репозитории.",
        # channel
        "channel": "{e_channel} <b>{title}</b>\n\n{body}",
        "channel_empty": "Репозиториев пока нет. Добавь первый — и я начну следить за его релизами.",
        "channel_list": "Слежу за репозиториями ({count}):\n{lines}",
        "repo_line": "• <code>{repo}</code> — {tag}",
        "no_releases": "релизов пока нет",
        "btn_add_repo": "Добавить репозиторий",
        "btn_disconnect": "Отключить канал",
        "confirm_disconnect": (
            "{e_warn} <b>Отключить «{title}»?</b>\n\n"
            "Я перестану публиковать туда релизы ({count} репоз.) и выйду из канала."
        ),
        "btn_confirm_disconnect": "Да, отключить",
        "disconnected": "Канал отключён",
        "err_no_access": "У тебя больше нет прав администратора в этом канале.",
        "err_gone": "Этот канал уже отключён.",
        "err_lost": "У меня больше нет доступа к этому каналу — меня удалили или лишили прав. Канал отключён, подключи его заново.",
        # add repo
        "add_repo_prompt": (
            "{e_repo} <b>Добавление репозитория</b>\n\n"
            "Пришли <code>owner/repo</code> или ссылку на GitHub. Можно несколько — "
            "каждый с новой строки.\n\nКанал: «{title}»"
        ),
        "add_repo_checking": "{e_wait} Проверяю на GitHub…",
        "add_repo_parse_error": (
            "{e_warn} Не понял. Пришли <code>owner/repo</code> или ссылку вида "
            "<code>https://github.com/owner/repo</code>"
        ),
        "added": "{e_ok} Добавлено: {items}",
        "already": "Уже было: {items}",
        "not_found": "{e_fail} Не нашёл на GitHub (или репозиторий приватный): {items}",
        "gh_error": "{e_warn} GitHub не ответил, попробуй позже: {items}",
        "repo_limit": "{e_warn} Лимит — {limit} репозиториев на канал. Не добавлено: {items}",
        "unparsed": "Не похоже на репозиторий: {items}",
        # repo
        "repo": "{e_repo} <b>{repo}</b>\n\nКанал: «{title}»\n{release}",
        "repo_release": "Последний релиз: <a href=\"{url}\">{tag}</a>",
        "repo_no_release": "Релизов пока нет — опубликую первый, как только он выйдет.",
        "btn_publish": "Опубликовать последний релиз",
        "btn_open_github": "Открыть на GitHub",
        "btn_remove_repo": "Убрать из канала",
        "confirm_remove": (
            "{e_warn} <b>Убрать {repo} из «{title}»?</b>\n\n"
            "Посты о его новых релизах перестанут выходить в этом канале."
        ),
        "btn_confirm_remove": "Да, убрать",
        "removed": "Репозиторий убран",
        "published": "Опубликовано в канал",
        "publish_failed": "Не получилось опубликовать. Проверь, что я всё ещё админ канала.",
        "publish_no_release": "У репозитория пока нет релизов",
        "gh_unavailable": "GitHub сейчас не отвечает, попробуй позже",
        # notices
        "channel_lost": (
            "{e_warn} Я больше не могу публиковать в «{title}» — меня удалили или лишили прав. "
            "Канал отключён; подключи его заново, если это ошибка."
        ),
        "error": "Что-то пошло не так. Попробуй ещё раз.",
        # GitHub sign-in
        "btn_gh_login": "Войти через GitHub",
        "btn_gh_open": "Открыть GitHub",
        "btn_gh_copy": "Скопировать код",
        "gh_login": (
            "{e_link} <b>Вход через GitHub</b>\n\n"
            "1. Нажми «Открыть GitHub».\n"
            "2. Введи код: <code>{code}</code>\n\n"
            "{e_wait} Жду подтверждения, код действует {minutes} мин."
        ),
        "gh_login_ok": (
            "{e_ok} GitHub подключён: <b>{login}</b>\n\n"
            "Теперь при добавлении репозитория его можно выбрать из списка."
        ),
        "gh_login_failed": "{e_warn} Вход не завершён: код истёк или доступ отклонён. Попробуй ещё раз.",
        "gh_login_unavailable": "Вход через GitHub сейчас недоступен, попробуй позже.",
        "gh_account": (
            "{e_link} <b>GitHub: {login}</b>\n\n"
            "Я вижу только публичные данные. Твой вход помогает проверять релизы в твоих каналах "
            "чаще: у каждого аккаунта свой лимит запросов к GitHub.\n\n"
            "Отозвать доступ можно здесь или на github.com → Settings → Applications."
        ),
        "btn_gh_logout": "Выйти из GitHub",
        "gh_logged_out": "Ты вышел из GitHub",
        "gh_expired": "Доступ к GitHub истёк, войди заново.",
        # picker
        "btn_pick_own": "Мои репозитории",
        "btn_pick_star": "Со звёздочкой",
        "pick_own": "Мои репозитории",
        "pick_star": "Со звёздочкой",
        "pick": (
            "{e_repo} <b>{source}</b> · «{title}»\n\n"
            "Отметь репозитории, за релизами которых следить в этом канале.\nВыбрано: <b>{count}</b>"
        ),
        "pick_empty": "Здесь пусто: публичных репозиториев не нашёл.",
        "btn_save": "Сохранить",
        "removed_list": "Убрано: {items}",
        "nothing_changed": "Ничего не изменилось.",
        "e_warn_line": "{e_warn} {msg}",
        # channel post
        "post_open": "Открыть релиз",
        # commands
        "bot_name": "GitPost",
        "bot_short": "Публикую новые релизы GitHub в твои Telegram-каналы.",
        "bot_description": (
            "Подключи канал, выбери репозитории GitHub — и я буду публиковать пост "
            "о каждом новом релизе. Бесплатно, для любых публичных репозиториев."
        ),
        "cmd_start": "Мои каналы",
        "cmd_help": "Как это работает",
        "min": "мин",
        "hour": "ч",
    },
    "en": {
        "home": (
            "{e_rocket} <b>GitHub releases — in your channels</b>\n\n"
            "When a repository ships a new release, I post it to your connected channels.\n\n"
            "Channels: <b>{channels}</b> · repositories: <b>{repos}</b>"
        ),
        "home_empty": (
            "{e_rocket} <b>GitHub releases — in your channels</b>\n\n"
            "When a repository ships a new release, I post it to your channel.\n\n"
            "Start by connecting a channel — it takes half a minute."
        ),
        "help": (
            "{e_help} <b>How it works</b>\n\n"
            "1. Connect a channel — I join it as an admin allowed to post.\n"
            "2. Add GitHub repositories: <code>owner/repo</code> or a link.\n"
            "3. When a new release comes out, I post it to the channel.\n\n"
            "I check for updates about every {interval}. Pre-releases and drafts are skipped.\n"
            "Any admin of the channel can manage it."
        ),
        "btn_connect": "Connect a channel",
        "btn_help": "How it works",
        "btn_support": "Support the project",
        "btn_home": "My channels",
        "btn_back": "Back",
        "btn_cancel": "Cancel",
        "connect_prompt": (
            "{e_channel} <b>Connect a channel</b>\n\n"
            "Tap “Choose channel” below and pick one — I'll join it as an admin allowed to post.\n\n"
            "Already added me yourself? Just send the channel's @username."
        ),
        "btn_pick_channel": "Choose channel",
        "connect_cancelled": "Cancelled.",
        "connect_not_channel": "{e_warn} Send the channel's @username or tap “Choose channel” below.",
        "err_channel_not_found": (
            "{e_warn} I can't find that channel. Check the @username and that I'm an admin there."
        ),
        "err_bot_not_admin": (
            "{e_warn} I can't post in “{title}”. Make me an admin with the “Post messages” right "
            "and try again."
        ),
        "err_user_not_admin": "{e_warn} Only the channel's admins can connect it.",
        "err_channel_limit": "{e_warn} You can connect up to {limit} channels.",
        "channel_connected": "{e_ok} “{title}” is connected. Now add some repositories.",
        "channel": "{e_channel} <b>{title}</b>\n\n{body}",
        "channel_empty": "No repositories yet. Add the first one and I'll start watching its releases.",
        "channel_list": "Watching {count} repositories:\n{lines}",
        "repo_line": "• <code>{repo}</code> — {tag}",
        "no_releases": "no releases yet",
        "btn_add_repo": "Add repository",
        "btn_disconnect": "Disconnect channel",
        "confirm_disconnect": (
            "{e_warn} <b>Disconnect “{title}”?</b>\n\n"
            "I'll stop posting releases there ({count} repos) and leave the channel."
        ),
        "btn_confirm_disconnect": "Yes, disconnect",
        "disconnected": "Channel disconnected",
        "err_no_access": "You're no longer an admin of this channel.",
        "err_gone": "This channel is already disconnected.",
        "err_lost": "I no longer have access to this channel — I was removed or lost my rights. It's disconnected; connect it again.",
        "add_repo_prompt": (
            "{e_repo} <b>Add a repository</b>\n\n"
            "Send <code>owner/repo</code> or a GitHub link. Several at once work too — "
            "one per line.\n\nChannel: “{title}”"
        ),
        "add_repo_checking": "{e_wait} Checking GitHub…",
        "add_repo_parse_error": (
            "{e_warn} I didn't get that. Send <code>owner/repo</code> or a link like "
            "<code>https://github.com/owner/repo</code>"
        ),
        "added": "{e_ok} Added: {items}",
        "already": "Already there: {items}",
        "not_found": "{e_fail} Not found on GitHub (or private): {items}",
        "gh_error": "{e_warn} GitHub didn't respond, try later: {items}",
        "repo_limit": "{e_warn} The limit is {limit} repositories per channel. Not added: {items}",
        "unparsed": "Doesn't look like a repository: {items}",
        "repo": "{e_repo} <b>{repo}</b>\n\nChannel: “{title}”\n{release}",
        "repo_release": "Latest release: <a href=\"{url}\">{tag}</a>",
        "repo_no_release": "No releases yet — I'll post the first one as soon as it's out.",
        "btn_publish": "Post latest release",
        "btn_open_github": "Open on GitHub",
        "btn_remove_repo": "Remove from channel",
        "confirm_remove": (
            "{e_warn} <b>Remove {repo} from “{title}”?</b>\n\n"
            "Its new releases will no longer be posted to this channel."
        ),
        "btn_confirm_remove": "Yes, remove",
        "removed": "Repository removed",
        "published": "Posted to the channel",
        "publish_failed": "Couldn't post. Check that I'm still an admin of the channel.",
        "publish_no_release": "This repository has no releases yet",
        "gh_unavailable": "GitHub isn't responding, try later",
        "channel_lost": (
            "{e_warn} I can no longer post in “{title}” — I was removed or lost my rights. "
            "The channel is disconnected; connect it again if that was a mistake."
        ),
        "error": "Something went wrong. Please try again.",
        "btn_gh_login": "Sign in with GitHub",
        "btn_gh_open": "Open GitHub",
        "btn_gh_copy": "Copy code",
        "gh_login": (
            "{e_link} <b>Sign in with GitHub</b>\n\n"
            "1. Tap “Open GitHub”.\n"
            "2. Enter the code: <code>{code}</code>\n\n"
            "{e_wait} Waiting for confirmation, the code works for {minutes} min."
        ),
        "gh_login_ok": (
            "{e_ok} GitHub connected: <b>{login}</b>\n\n"
            "You can now pick repositories from a list when adding them."
        ),
        "gh_login_failed": "{e_warn} Sign-in didn't finish: the code expired or access was denied. Try again.",
        "gh_login_unavailable": "GitHub sign-in is unavailable right now, try later.",
        "gh_account": (
            "{e_link} <b>GitHub: {login}</b>\n\n"
            "I only see public data. Signing in lets me check releases for your channels more "
            "often: every account has its own GitHub request limit.\n\n"
            "You can revoke access here or at github.com → Settings → Applications."
        ),
        "btn_gh_logout": "Sign out of GitHub",
        "gh_logged_out": "Signed out of GitHub",
        "gh_expired": "GitHub access expired, sign in again.",
        "btn_pick_own": "My repositories",
        "btn_pick_star": "Starred",
        "pick_own": "My repositories",
        "pick_star": "Starred",
        "pick": (
            "{e_repo} <b>{source}</b> · “{title}”\n\n"
            "Tick the repositories whose releases this channel should get.\nSelected: <b>{count}</b>"
        ),
        "pick_empty": "Nothing here: no public repositories found.",
        "btn_save": "Save",
        "removed_list": "Removed: {items}",
        "nothing_changed": "Nothing changed.",
        "e_warn_line": "{e_warn} {msg}",
        "post_open": "Open release",
        "bot_name": "GitPost",
        "bot_short": "I post new GitHub releases to your Telegram channels.",
        "bot_description": (
            "Connect a channel, pick GitHub repositories, and I'll post every new release "
            "there. Free, for any public repository."
        ),
        "cmd_start": "My channels",
        "cmd_help": "How it works",
        "min": "min",
        "hour": "h",
    },
}


def t(lang: str, key: str, *, premium: bool = True, **kw) -> str:
    """Format a string. `premium=False` forces Unicode emoji (channel posts)."""
    template = TEXTS.get(lang, TEXTS["en"])[key]
    return template.format(**emoji.all_text(premium), **kw)


def plain(lang: str, key: str) -> str:
    """A string with no placeholders, e.g. a button label or a toast."""
    return TEXTS.get(lang, TEXTS["en"])[key]


def interval_label(lang: str, seconds: int) -> str:
    minutes = max(1, round(seconds / 60))
    if minutes < 60:
        return f"{minutes} {plain(lang, 'min')}"
    return f"{round(minutes / 60)} {plain(lang, 'hour')}"
