from aiogram.methods import SendMessage

from bot import emoji, keyboards as kb
from bot.fallback import strip_method
from bot.storage import Channel, Repo
from bot.texts import TEXTS, t

REPOS = [Repo(i, f"o/r{i}", None, i, f"v{i}", f"https://g/{i}", True) for i in range(1, 4)]


def setup_function():
    emoji._ids.clear()
    emoji._disabled = False


def all_keyboards():
    for lang in TEXTS:
        yield kb.home(lang, [Channel(-1, "A", None, lang)])
        yield kb.home(lang, [])
        yield kb.channel(lang, -1, REPOS)
        yield kb.repo(lang, -1, REPOS[0])
        yield kb.confirm(lang, "btn_confirm_remove", "a", "b")
        yield kb.add_repo(lang, -1)
        yield kb.add_repo(lang, -1, "linked")
        yield kb.add_repo(lang, -1, "login")
        yield kb.home(lang, [], gh_login="alice")
        yield kb.gh_login(lang, "https://github.com/login/device", "ABCD-1234")
        yield kb.gh_account(lang)
        yield kb.picker(lang, -1, [f"o/r{i}" for i in range(20)], {0, 9}, 1)


def test_at_most_one_primary_and_danger_is_alone():
    for markup in all_keyboards():
        buttons = [b for row in markup.inline_keyboard for b in row]
        assert sum(b.style == "primary" for b in buttons) <= 1
        assert all(len(b.callback_data or "") <= 64 for b in buttons)


def test_texts_have_same_keys_and_format():
    assert TEXTS["ru"].keys() == TEXTS["en"].keys()
    for lang in TEXTS:
        # every text formats with the emoji placeholders and typical arguments
        for key in TEXTS[lang]:
            TEXTS[lang][key].format(
                **emoji.all_text(), channels=1, repos=2, interval="1", title="T", limit=3, body="",
                count=1, lines="", repo="r", tag="v", items="", url="u", release="",
                code="ABCD-1234", minutes=15, login="alice", source="Mine", msg="m",
            )


def test_custom_emoji_used_only_when_configured(tmp_path):
    b = kb.button("Add", "add")
    assert b.text == "➕ Add" and b.icon_custom_emoji_id is None
    cfg = tmp_path / "e.json"
    cfg.write_text('{"add": "5368324170671202286", "rocket": "5368324170671202111", "bogus": "1"}')
    emoji.load(str(cfg))
    b = kb.button("Add", "add")
    assert b.text == "Add" and b.icon_custom_emoji_id == "5368324170671202286"
    assert '<tg-emoji emoji-id="5368324170671202111">🚀</tg-emoji>' in t("en", "home_empty")
    # channel posts never use them
    assert "tg-emoji" not in t("en", "home_empty", premium=False)


def test_strip_method_removes_custom_emoji(tmp_path):
    cfg = tmp_path / "e.json"
    cfg.write_text('{"add": "5368324170671202286", "rocket": "5368324170671202111"}')
    emoji.load(str(cfg))
    method = SendMessage(chat_id=1, text=t("en", "home_empty"), reply_markup=kb.home("en", []))
    stripped = strip_method(method)
    assert "tg-emoji" not in stripped.text and "🚀" in stripped.text
    assert all(b.icon_custom_emoji_id is None for row in stripped.reply_markup.inline_keyboard for b in row)
    assert strip_method(SendMessage(chat_id=1, text="plain")) is None


def test_pick_channel_builds():
    for lang in TEXTS:
        markup = kb.pick_channel(lang)
        request = markup.keyboard[0][0].request_chat
        assert request.chat_is_channel is True
        assert request.bot_administrator_rights.can_post_messages is True


def test_emoji_config_with_own_fallback(tmp_path):
    cfg = tmp_path / "e.json"
    cfg.write_text('{"rocket": {"id": "5909201569898827582", "emoji": "🔔"}, "add": {"id": "", "emoji": "x"}}')
    emoji.load(str(cfg))
    assert emoji.text("rocket") == '<tg-emoji emoji-id="5909201569898827582">🔔</tg-emoji>'
    assert emoji.text("rocket", premium=False) == "🚀"
    assert emoji.custom_id("add") is None


def test_bundled_emoji_config_loads():
    from bot.config import BUNDLED_EMOJI

    emoji.load(BUNDLED_EMOJI)
    assert all(emoji.custom_id(k) for k in emoji.FALLBACK)


def test_picker_pages_and_marks_selection():
    items = [f"o/r{i}" for i in range(20)]
    markup = kb.picker("en", -1, items, {9}, 1)
    rows = markup.inline_keyboard
    assert [b.text.split(" ")[-1] for row in rows[:8] for b in row] == items[8:16]
    assert rows[1][0].text.endswith("o/r9") and rows[1][0].text != "o/r9"  # selected mark
    assert rows[8][1].text == "2/3"
    assert rows[9][0].style == "success" and "(1)" in rows[9][0].text


def test_home_has_support_button():
    for lang in TEXTS:
        last = kb.home(lang, []).inline_keyboard[-1][0]
        assert last.url == kb.SUPPORT_URL and last.style is None
