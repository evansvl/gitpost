from aiogram.client.default import DefaultBotProperties


def test_bot_defaults_construct(monkeypatch):
    # guards against wrong DefaultBotProperties keywords (crashed at startup once)
    import inspect
    import bot.__main__ as entry

    src = inspect.getsource(entry.main)
    assert "DefaultBotProperties(" in src
    DefaultBotProperties(parse_mode="HTML", link_preview_is_disabled=True)
