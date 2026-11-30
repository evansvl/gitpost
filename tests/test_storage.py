import json

import pytest

from bot.github import Release
from bot.storage import Storage


@pytest.fixture
async def db(tmp_path):
    s = Storage(str(tmp_path / "bot.db"))
    await s.connect()
    yield s
    await s.close()


def rel(i, tag="v1"):
    return Release(id=i, tag=tag, name=tag, url=f"https://g/{i}", body="", published_at=None)


async def test_channels_and_managers(db):
    await db.upsert_channel(-100, "Chan", "chan", "ru", added_by=1)
    await db.upsert_channel(-200, "Other", None, "en", added_by=2)
    assert [c.chat_id for c in await db.user_channels(1)] == [-100]
    await db.add_manager(-200, 1)
    assert sorted(c.chat_id for c in await db.user_channels(1)) == [-200, -100]
    ch = await db.get_channel(-100)
    assert ch.title == "Chan" and ch.lang == "ru"


async def test_repo_upsert_is_case_insensitive(db):
    a = await db.upsert_repo("Owner/Repo")
    b = await db.upsert_repo("owner/repo")
    assert a.id == b.id
    assert b.full_name == "Owner/Repo"


async def test_subscriptions(db):
    await db.upsert_channel(-100, "Chan", None, "ru", added_by=1)
    repo = await db.upsert_repo("o/r")
    assert await db.subscribe(-100, repo.id) is True
    assert await db.subscribe(-100, repo.id) is False
    assert [r.full_name for r in await db.channel_repos(-100)] == ["o/r"]
    assert [r.id for r in await db.tracked_repos()] == [repo.id]
    assert [s.chat_id for s in await db.subscribers(repo.id)] == [-100]
    await db.unsubscribe(-100, repo.id)
    assert await db.tracked_repos() == []


async def test_release_state(db):
    repo = await db.upsert_repo("o/r")
    assert repo.initialized is False
    await db.set_release(repo.id, rel(7, "v7"), etag='"e1"')
    repo = await db.get_repo(repo.id)
    assert (repo.last_release_id, repo.last_tag, repo.etag, repo.initialized) == (7, "v7", '"e1"', True)
    await db.set_release(repo.id, None, etag=None)
    repo = await db.get_repo(repo.id)
    assert repo.initialized is True and repo.last_release_id is None


async def test_delete_channel_cleans_everything(db):
    await db.upsert_channel(-100, "Chan", None, "ru", added_by=1)
    repo = await db.upsert_repo("o/r")
    await db.subscribe(-100, repo.id)
    managers = await db.delete_channel(-100)
    assert managers == [1]
    assert await db.get_channel(-100) is None
    assert await db.user_channels(1) == []
    assert await db.tracked_repos() == []


async def test_counts(db):
    await db.upsert_channel(-100, "Chan", None, "ru", added_by=1)
    for name in ("a/b", "c/d"):
        r = await db.upsert_repo(name)
        await db.subscribe(-100, r.id)
    assert await db.user_counts(1) == (1, 2)
    assert await db.user_counts(999) == (0, 0)


async def test_import_legacy(db, tmp_path):
    legacy = tmp_path / "bot_configs.json"
    legacy.write_text(json.dumps([
        {"repo": "evansvl/telegram-stars-bot", "channel_id": -100500,
         "channel_title": "Stars", "last_release_id": 42},
    ]))
    imported = await db.import_legacy(str(legacy), owner_id=797)
    assert imported == 1
    assert not legacy.exists()
    repo = (await db.channel_repos(-100500))[0]
    assert repo.full_name == "evansvl/telegram-stars-bot"
    assert repo.last_release_id == 42 and repo.initialized is True
    assert [c.chat_id for c in await db.user_channels(797)] == [-100500]
    assert await db.import_legacy(str(legacy), owner_id=797) == 0


async def test_github_accounts_and_repo_token(db):
    await db.upsert_channel(-100, "Chan", None, "ru", added_by=1)
    repo = await db.upsert_repo("o/r")
    await db.subscribe(-100, repo.id)
    assert await db.repo_token(repo.id) is None
    await db.set_github(1, "alice", "tok-a")
    assert await db.get_github(1) == ("alice", "tok-a")
    assert await db.repo_token(repo.id) == "tok-a"
    await db.invalidate_token("tok-a")
    assert await db.repo_token(repo.id) is None
    assert await db.get_github(1) is None  # invalid tokens count as signed out
    await db.set_github(1, "alice", "tok-b")
    assert await db.repo_token(repo.id) == "tok-b"
    await db.delete_github(1)
    assert await db.get_github(1) is None


async def test_repo_token_prefers_managers_and_pool_is_separate(db):
    await db.upsert_channel(-100, "Chan", None, "ru", added_by=1)
    repo = await db.upsert_repo("o/r")
    await db.subscribe(-100, repo.id)
    await db.set_github(2, "bob", "tok-bob")  # bob doesn't manage this channel
    assert await db.repo_token(repo.id) is None
    assert await db.any_token() == "tok-bob"
    await db.set_github(1, "alice", "tok-alice")
    assert await db.repo_token(repo.id) == "tok-alice"
    await db.invalidate_token("tok-bob")
    await db.invalidate_token("tok-alice")
    assert await db.any_token() is None
