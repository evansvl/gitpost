from bot.github import Release
from bot.render import excerpt, release_post


def make_release(**kw):
    data = dict(
        id=1,
        tag="v1.2.0",
        name="Big update",
        url="https://github.com/o/r/releases/tag/v1.2.0",
        body="## What's new\n* **Fast** mode\n* Fix [bug](https://x.y/1)\n\n<!-- c -->",
        published_at="2026-11-30T10:00:00Z",
    )
    data.update(kw)
    return Release(**data)


def test_excerpt_strips_markdown():
    text = excerpt("## What's new\n* **Fast** mode\n* Fix [bug](https://x.y/1)\n<!-- hidden -->")
    assert text == "What's new\n• Fast mode\n• Fix bug"


def test_excerpt_truncates_on_limit():
    text = excerpt("word " * 400, limit=50)
    assert len(text) <= 51
    assert text.endswith("…")


def test_excerpt_empty():
    assert excerpt(None) == ""
    assert excerpt("   \n  ") == ""


def test_release_post_escapes_and_links():
    rel = make_release(name="<b>evil</b>", body="a < b & c")
    text, markup = release_post("o/r", rel, lang="en")
    assert "&lt;b&gt;evil&lt;/b&gt;" in text
    assert "a &lt; b &amp; c" in text
    assert "<code>v1.2.0</code>" in text
    button = markup.inline_keyboard[0][0]
    assert button.url == rel.url
    assert button.style == "primary"


def test_release_post_skips_name_equal_to_tag():
    rel = make_release(name="v1.2.0", body="")
    text, _ = release_post("o/r", rel, lang="ru")
    assert text.count("v1.2.0") == 1
    assert "blockquote" not in text


def test_release_post_never_uses_custom_emoji_in_channels():
    text, markup = release_post("o/r", make_release(), lang="ru")
    assert "tg-emoji" not in text
    assert markup.inline_keyboard[0][0].icon_custom_emoji_id is None
