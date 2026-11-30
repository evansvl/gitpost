import pytest

from bot.checker import Checker
from bot.github import Release, ReleaseResult
from bot.storage import Storage


def rel(i):
    return Release(id=i, tag=f"v{i}", name=f"v{i}", url=f"https://g/{i}", body="", published_at=None)


class FakeGitHub:
    def __init__(self):
        self.results = {}
        self.calls = []
        self.tokens = []
        self.has_token = False
        self.exhausted = set()

    def usable(self, token, reserve=2):
        return token not in self.exhausted

    async def latest_release(self, full_name, etag=None, wait=True, token=None):
        self.calls.append((full_name, etag))
        self.tokens.append(token)
        return self.results[full_name]


class FakePublisher:
    def __init__(self, gone=()):
        self.posts = []
        self.lost = []
        self.gone = set(gone)

    async def publish(self, chat_id, lang, full_name, release):
        if chat_id in self.gone:
            return "gone"
        self.posts.append((chat_id, full_name, release.id))
        return "ok"

    async def channel_lost(self, channel, managers):
        self.lost.append((channel.chat_id, managers))


@pytest.fixture
async def env(tmp_path):
    db = Storage(str(tmp_path / "bot.db"))
    await db.connect()
    gh, pub = FakeGitHub(), FakePublisher()
    await db.upsert_channel(-1, "A", None, "ru", added_by=10)
    await db.upsert_channel(-2, "B", None, "en", added_by=20)
    repo = await db.upsert_repo("o/r")
    await db.subscribe(-1, repo.id)
    await db.subscribe(-2, repo.id)
    yield db, gh, pub, repo
    await db.close()


async def test_first_check_sets_baseline_without_posting(env):
    db, gh, pub, repo = env
    gh.results["o/r"] = ReleaseResult("ok", rel(1), '"e1"')
    await Checker(db, gh, pub).run_once()
    assert pub.posts == []
    assert (await db.get_repo(repo.id)).last_release_id == 1


async def test_new_release_posted_to_every_subscriber(env):
    db, gh, pub, repo = env
    await db.set_release(repo.id, rel(1), '"e1"')
    gh.results["o/r"] = ReleaseResult("ok", rel(2), '"e2"')
    await Checker(db, gh, pub).run_once()
    assert sorted(pub.posts) == [(-2, "o/r", 2), (-1, "o/r", 2)]
    assert gh.calls == [("o/r", '"e1"')]
    stored = await db.get_repo(repo.id)
    assert (stored.last_release_id, stored.etag) == (2, '"e2"')


async def test_not_modified_posts_nothing(env):
    db, gh, pub, repo = env
    await db.set_release(repo.id, rel(1), '"e1"')
    gh.results["o/r"] = ReleaseResult("not_modified", None, '"e1"')
    await Checker(db, gh, pub).run_once()
    assert pub.posts == []


async def test_first_ever_release_is_posted(env):
    db, gh, pub, repo = env
    await db.set_release(repo.id, None, None)  # checked: repo had no releases
    gh.results["o/r"] = ReleaseResult("ok", rel(5), None)
    await Checker(db, gh, pub).run_once()
    assert len(pub.posts) == 2


async def test_same_release_is_not_reposted(env):
    db, gh, pub, repo = env
    await db.set_release(repo.id, rel(1), None)
    gh.results["o/r"] = ReleaseResult("ok", rel(1), None)
    await Checker(db, gh, pub).run_once()
    assert pub.posts == []


async def test_lost_channel_is_disconnected(env):
    db, gh, _, repo = env
    pub = FakePublisher(gone={-2})
    await db.set_release(repo.id, rel(1), None)
    gh.results["o/r"] = ReleaseResult("ok", rel(2), None)
    await Checker(db, gh, pub).run_once()
    assert pub.posts == [(-1, "o/r", 2)]
    assert pub.lost == [(-2, [20])]
    assert await db.get_channel(-2) is None


async def test_errors_keep_state(env):
    db, gh, pub, repo = env
    await db.set_release(repo.id, rel(1), '"e1"')
    gh.results["o/r"] = ReleaseResult("error", None, None)
    await Checker(db, gh, pub).run_once()
    assert (await db.get_repo(repo.id)).last_release_id == 1


def test_interval_adapts_to_rate_budget():
    assert Checker.interval_for(repos=10, base=60, has_token=True) == 60
    # 55 requests/hour without a token: 110 repos -> one pass every 2 hours
    assert Checker.interval_for(repos=110, base=60, has_token=False) == 7200


class ExplodingPublisher(FakePublisher):
    async def publish(self, chat_id, lang, full_name, release):
        if chat_id == -1:
            raise RuntimeError("telegram 5xx")
        return await super().publish(chat_id, lang, full_name, release)


async def test_publish_crash_does_not_cause_reposts(env):
    db, gh, _, repo = env
    pub = ExplodingPublisher()
    await db.set_release(repo.id, rel(1), None)
    gh.results["o/r"] = ReleaseResult("ok", rel(2), None)
    await Checker(db, gh, pub).run_once()
    assert pub.posts == [(-2, "o/r", 2)]
    assert (await db.get_repo(repo.id)).last_release_id == 2


def dated(i, when):
    return Release(id=i, tag=f"v{i}", name=f"v{i}", url=f"https://g/{i}", body="", published_at=when)


async def test_deleted_latest_release_does_not_repost_older(env):
    db, gh, pub, repo = env
    await db.set_release(repo.id, dated(2, "2026-11-02T00:00:00Z"), None)
    gh.results["o/r"] = ReleaseResult("ok", dated(1, "2026-11-01T00:00:00Z"), None)
    await Checker(db, gh, pub).run_once()
    assert pub.posts == []
    gh.results["o/r"] = ReleaseResult("ok", dated(3, "2026-11-03T00:00:00Z"), None)
    await Checker(db, gh, pub).run_once()
    assert len(pub.posts) == 2


async def test_refresh_baseline_when_repo_had_no_subscribers(env):
    from bot.checker import ensure_baseline

    db, gh, pub, repo = env
    await db.set_release(repo.id, rel(1), '"old"')
    await db.unsubscribe(-1, repo.id)
    await db.unsubscribe(-2, repo.id)
    gh.results["o/r"] = ReleaseResult("ok", rel(9), '"new"')
    await ensure_baseline(db, gh, await db.get_repo(repo.id))
    assert (await db.get_repo(repo.id)).last_release_id == 9
    # a repo that still has subscribers keeps its state
    await db.subscribe(-1, repo.id)
    gh.results["o/r"] = ReleaseResult("ok", rel(10), None)
    await ensure_baseline(db, gh, await db.get_repo(repo.id))
    assert (await db.get_repo(repo.id)).last_release_id == 9


async def test_baseline_reset_when_github_fails(env):
    from bot.checker import ensure_baseline

    db, gh, pub, repo = env
    await db.set_release(repo.id, rel(1), '"old"')
    await db.unsubscribe(-1, repo.id)
    await db.unsubscribe(-2, repo.id)
    gh.results["o/r"] = ReleaseResult("error", None, None)
    await ensure_baseline(db, gh, await db.get_repo(repo.id))
    await db.subscribe(-1, repo.id)
    gh.results["o/r"] = ReleaseResult("ok", rel(5), None)
    await Checker(db, gh, pub).run_once()
    assert pub.posts == []  # the checker takes the baseline silently
    assert (await db.get_repo(repo.id)).last_release_id == 5


async def test_checker_uses_subscriber_token_and_drops_revoked(env):
    db, gh, pub, repo = env
    await db.set_github(10, "alice", "tok")
    await db.set_release(repo.id, rel(1), None)
    gh.results["o/r"] = ReleaseResult("unauthorized", None, None)
    await Checker(db, gh, pub).run_once()
    assert gh.tokens == ["tok"]
    assert await db.get_github(10) is None


async def test_exhausted_manager_token_falls_back_without_waiting(env):
    db, gh, pub, repo = env
    await db.set_github(10, "alice", "tok-alice")  # manages channel -1
    await db.set_github(99, "bob", "tok-bob")  # stranger with quota
    await db.set_release(repo.id, rel(1), None)
    gh.results["o/r"] = ReleaseResult("not_modified", None, None)
    checker = Checker(db, gh, pub)
    await checker.run_once()
    assert gh.tokens == ["tok-alice"]
    gh.exhausted = {"tok-alice"}
    await checker.run_once()
    assert gh.tokens[-1] == "tok-bob"
    gh.exhausted = {"tok-alice", "tok-bob"}
    await checker.run_once()
    assert gh.tokens[-1] is None
