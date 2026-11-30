"""Background loop: poll GitHub for every tracked repository and publish new releases."""

import asyncio
import logging
import math
import time

from .github import Release
from .storage import Repo, Storage

log = logging.getLogger(__name__)

# Requests per hour we allow ourselves. With a token, 304 answers are free, so the
# budget only matters for real changes; without one GitHub gives 60/hour per IP.
BUDGET_WITH_TOKEN = 4000
BUDGET_ANONYMOUS = 55
# A signed-in user's quota is theirs first: borrow it for other people's repos only
# while plenty is left.
POOL_RESERVE = 1000


def is_newer(release: Release, repo: Repo) -> bool:
    """A different release that isn't older than what we saw (a deleted latest release
    makes /releases/latest fall back to the previous one, which must not be reposted)."""
    if release.id == repo.last_release_id:
        return False
    if repo.last_published and release.published_at:
        return release.published_at > repo.last_published
    return True


async def ensure_baseline(db: Storage, gh, repo: Repo, token: str | None = None) -> None:
    """Before the first subscription (or a re-subscription after everyone left), remember
    the current latest release so it isn't posted as new."""
    if repo.initialized and await db.has_subscribers(repo.id):
        return
    res = await gh.latest_release(repo.full_name, None, wait=False, token=token)
    if res.status == "ok":
        await db.set_release(repo.id, res.release, res.etag)
    elif res.status == "no_release":
        await db.set_release(repo.id, None, None)
    else:
        await db.reset_baseline(repo.id)


class Checker:
    def __init__(self, storage: Storage, github, publisher, base_interval: int = 60, concurrency: int = 4):
        self.db = storage
        self.gh = github
        self.pub = publisher
        self.base_interval = base_interval
        self._sem = asyncio.Semaphore(concurrency)
        self.interval = base_interval
        self._anonymous = 0

    @staticmethod
    def interval_for(repos: int, base: int, has_token: bool) -> int:
        budget = BUDGET_WITH_TOKEN if has_token else BUDGET_ANONYMOUS
        return max(base, math.ceil(repos * 3600 / budget))

    async def run_forever(self) -> None:
        while True:
            started = time.monotonic()
            try:
                count = await self.run_once()
            except Exception:
                log.exception("Release check failed")
                count = 0
            # Repos checked with a user's or the bot's token are cheap; anonymous ones are not.
            anonymous = 0 if getattr(self.gh, "has_token", False) else self._anonymous
            self.interval = max(self.interval_for(count - anonymous, self.base_interval, True),
                                self.interval_for(anonymous, self.base_interval, False))
            await asyncio.sleep(max(1.0, self.interval - (time.monotonic() - started)))

    async def run_once(self) -> int:
        repos = await self.db.tracked_repos()
        self._anonymous = 0
        results = await asyncio.gather(*(self._check(r) for r in repos), return_exceptions=True)
        for repo, result in zip(repos, results):
            if isinstance(result, BaseException):
                log.error("Check of %s failed", repo.full_name, exc_info=result)
        return len(repos)

    async def pick_token(self, repo_id: int) -> str | None:
        """A channel manager's token, else another signed-in user's with quota to spare,
        else anonymous (None)."""
        token = await self.db.repo_token(repo_id)
        if token and self.gh.usable(token):
            return token
        for pooled in await self.db.pool_tokens():
            if self.gh.usable(pooled, POOL_RESERVE):
                return pooled
        return None

    async def _check(self, repo: Repo) -> None:
        token = await self.pick_token(repo.id)
        if token is None:
            self._anonymous += 1
        async with self._sem:
            # Never sleep on a rate limit here: one exhausted token would stall every check.
            res = await self.gh.latest_release(repo.full_name, repo.etag, wait=False, token=token)
        if res.status == "unauthorized":
            log.info("A GitHub token was revoked; signing its owner out")
            await self.db.invalidate_token(token)
            return
        # The request may have waited on the rate limit; compare against the current row.
        repo = await self.db.get_repo(repo.id)
        if repo is None:
            return
        if res.status == "not_modified":
            await self.db.mark_checked(repo.id)
            return
        if res.status == "no_release":
            if not repo.initialized or repo.last_release_id is not None:
                await self.db.set_release(repo.id, None, None)
            else:
                await self.db.mark_checked(repo.id)
            return
        if res.status != "ok":
            await self.db.mark_checked(repo.id)
            return

        release = res.release
        if repo.initialized and is_newer(release, repo):
            log.info("New release %s %s", repo.full_name, release.tag)
            # Remember the release first: a crash while posting must never cause reposts.
            await self.db.set_release(repo.id, release, res.etag)
            for ch in await self.db.subscribers(repo.id):
                try:
                    outcome = await self.pub.publish(ch.chat_id, ch.lang, repo.full_name, release)
                    if outcome == "gone":
                        managers = await self.db.delete_channel(ch.chat_id)
                        await self.pub.channel_lost(ch, managers)
                except Exception:
                    log.exception("Posting %s to %s failed", repo.full_name, ch.chat_id)
            return
        await self.db.set_release(repo.id, release, res.etag)
