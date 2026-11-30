"""SQLite storage: channels, the people who manage them, repositories and subscriptions."""

import json
import logging
import os
from dataclasses import dataclass

import aiosqlite

from .github import Release

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id         INTEGER PRIMARY KEY,
    lang       TEXT NOT NULL DEFAULT 'en',
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TABLE IF NOT EXISTS channels (
    chat_id    INTEGER PRIMARY KEY,
    title      TEXT NOT NULL,
    username   TEXT,
    lang       TEXT NOT NULL DEFAULT 'en',
    added_by   INTEGER,
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TABLE IF NOT EXISTS channel_managers (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (chat_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_managers_user ON channel_managers(user_id);
CREATE TABLE IF NOT EXISTS repos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    etag            TEXT,
    last_release_id INTEGER,
    last_tag        TEXT,
    last_url        TEXT,
    last_published  TEXT,
    initialized     INTEGER NOT NULL DEFAULT 0,
    checked_at      INTEGER
);
CREATE TABLE IF NOT EXISTS subscriptions (
    chat_id    INTEGER NOT NULL,
    repo_id    INTEGER NOT NULL,
    created_at INTEGER NOT NULL DEFAULT (unixepoch()),
    PRIMARY KEY (chat_id, repo_id)
);
CREATE INDEX IF NOT EXISTS idx_subscriptions_repo ON subscriptions(repo_id);
CREATE TABLE IF NOT EXISTS github_accounts (
    user_id    INTEGER PRIMARY KEY,
    login      TEXT NOT NULL,
    token      TEXT NOT NULL,
    invalid    INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
"""


@dataclass(frozen=True)
class Channel:
    chat_id: int
    title: str
    username: str | None
    lang: str


@dataclass(frozen=True)
class Repo:
    id: int
    full_name: str
    etag: str | None
    last_release_id: int | None
    last_tag: str | None
    last_url: str | None
    initialized: bool
    last_published: str | None = None


_REPO_COLS = "id, full_name, etag, last_release_id, last_tag, last_url, initialized, last_published"


def _repo(row) -> Repo:
    return Repo(row[0], row[1], row[2], row[3], row[4], row[5], bool(row[6]), row[7])


def _channel(row) -> Channel:
    return Channel(row[0], row[1], row[2], row[3])


class Storage:
    def __init__(self, path: str):
        self.path = path
        self.db: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.db = await aiosqlite.connect(self.path)
        await self.db.execute("PRAGMA journal_mode=WAL")
        await self.db.executescript(SCHEMA)
        await self.db.commit()

    async def close(self) -> None:
        if self.db:
            await self.db.close()

    # --- users -------------------------------------------------------------
    async def touch_user(self, user_id: int, lang: str) -> None:
        await self.db.execute(
            "INSERT INTO users(id, lang) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET lang=excluded.lang",
            (user_id, lang),
        )
        await self.db.commit()

    # --- channels ----------------------------------------------------------
    async def upsert_channel(self, chat_id, title, username, lang, added_by) -> None:
        await self.db.execute(
            """INSERT INTO channels(chat_id, title, username, lang, added_by) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title, username=excluded.username""",
            (chat_id, title, username, lang, added_by),
        )
        await self.db.execute(
            "INSERT OR IGNORE INTO channel_managers(chat_id, user_id) VALUES (?, ?)", (chat_id, added_by)
        )
        await self.db.commit()

    async def add_manager(self, chat_id: int, user_id: int) -> None:
        await self.db.execute(
            "INSERT OR IGNORE INTO channel_managers(chat_id, user_id) VALUES (?, ?)", (chat_id, user_id)
        )
        await self.db.commit()

    async def remove_manager(self, chat_id: int, user_id: int) -> None:
        await self.db.execute(
            "DELETE FROM channel_managers WHERE chat_id=? AND user_id=?", (chat_id, user_id)
        )
        await self.db.commit()

    async def get_channel(self, chat_id: int) -> Channel | None:
        async with self.db.execute(
            "SELECT chat_id, title, username, lang FROM channels WHERE chat_id=?", (chat_id,)
        ) as cur:
            row = await cur.fetchone()
        return _channel(row) if row else None

    async def user_channels(self, user_id: int) -> list[Channel]:
        async with self.db.execute(
            """SELECT c.chat_id, c.title, c.username, c.lang FROM channels c
               JOIN channel_managers m ON m.chat_id = c.chat_id
               WHERE m.user_id=? ORDER BY c.created_at, c.title""",
            (user_id,),
        ) as cur:
            return [_channel(r) for r in await cur.fetchall()]

    async def delete_channel(self, chat_id: int) -> list[int]:
        """Remove a channel with its subscriptions; returns the ids of its managers."""
        async with self.db.execute(
            "SELECT user_id FROM channel_managers WHERE chat_id=?", (chat_id,)
        ) as cur:
            managers = [r[0] for r in await cur.fetchall()]
        await self.db.execute("DELETE FROM subscriptions WHERE chat_id=?", (chat_id,))
        await self.db.execute("DELETE FROM channel_managers WHERE chat_id=?", (chat_id,))
        await self.db.execute("DELETE FROM channels WHERE chat_id=?", (chat_id,))
        await self.db.commit()
        return managers

    async def user_counts(self, user_id: int) -> tuple[int, int]:
        """(channels, subscriptions) visible to a user."""
        async with self.db.execute(
            """SELECT COUNT(DISTINCT m.chat_id), COUNT(s.repo_id) FROM channel_managers m
               LEFT JOIN subscriptions s ON s.chat_id = m.chat_id WHERE m.user_id=?""",
            (user_id,),
        ) as cur:
            row = await cur.fetchone()
        return row[0], row[1]

    # --- repos -------------------------------------------------------------
    async def upsert_repo(self, full_name: str) -> Repo:
        await self.db.execute("INSERT OR IGNORE INTO repos(full_name) VALUES (?)", (full_name,))
        await self.db.commit()
        async with self.db.execute(
            f"SELECT {_REPO_COLS} FROM repos WHERE full_name=?", (full_name,)
        ) as cur:
            return _repo(await cur.fetchone())

    async def get_repo(self, repo_id: int) -> Repo | None:
        async with self.db.execute(f"SELECT {_REPO_COLS} FROM repos WHERE id=?", (repo_id,)) as cur:
            row = await cur.fetchone()
        return _repo(row) if row else None

    async def set_release(self, repo_id: int, release: Release | None, etag: str | None) -> None:
        await self.db.execute(
            """UPDATE repos SET last_release_id=?, last_tag=?, last_url=?, last_published=?, etag=?,
               initialized=1, checked_at=unixepoch() WHERE id=?""",
            (
                release.id if release else None,
                release.tag if release else None,
                release.url if release else None,
                release.published_at if release else None,
                etag,
                repo_id,
            ),
        )
        await self.db.commit()

    async def reset_baseline(self, repo_id: int) -> None:
        """Forget the stored release: the next check records the baseline without posting."""
        await self.db.execute("UPDATE repos SET initialized=0, etag=NULL WHERE id=?", (repo_id,))
        await self.db.commit()

    async def mark_checked(self, repo_id: int) -> None:
        await self.db.execute("UPDATE repos SET checked_at=unixepoch() WHERE id=?", (repo_id,))
        await self.db.commit()

    async def tracked_repos(self) -> list[Repo]:
        """Repositories at least one channel is subscribed to, least recently checked first."""
        async with self.db.execute(
            f"""SELECT {', '.join('r.' + c.strip() for c in _REPO_COLS.split(','))} FROM repos r
                WHERE EXISTS (SELECT 1 FROM subscriptions s WHERE s.repo_id = r.id)
                ORDER BY r.checked_at IS NOT NULL, r.checked_at"""
        ) as cur:
            return [_repo(r) for r in await cur.fetchall()]

    # --- subscriptions -----------------------------------------------------
    async def subscribe(self, chat_id: int, repo_id: int) -> bool:
        cur = await self.db.execute(
            "INSERT OR IGNORE INTO subscriptions(chat_id, repo_id) VALUES (?, ?)", (chat_id, repo_id)
        )
        await self.db.commit()
        return cur.rowcount > 0

    async def unsubscribe(self, chat_id: int, repo_id: int) -> None:
        await self.db.execute(
            "DELETE FROM subscriptions WHERE chat_id=? AND repo_id=?", (chat_id, repo_id)
        )
        await self.db.commit()

    async def has_subscribers(self, repo_id: int) -> bool:
        async with self.db.execute("SELECT 1 FROM subscriptions WHERE repo_id=? LIMIT 1", (repo_id,)) as cur:
            return await cur.fetchone() is not None

    async def channel_repos(self, chat_id: int) -> list[Repo]:
        async with self.db.execute(
            f"""SELECT {', '.join('r.' + c.strip() for c in _REPO_COLS.split(','))} FROM repos r
                JOIN subscriptions s ON s.repo_id = r.id WHERE s.chat_id=?
                ORDER BY s.created_at, r.full_name""",
            (chat_id,),
        ) as cur:
            return [_repo(r) for r in await cur.fetchall()]

    async def subscribers(self, repo_id: int) -> list[Channel]:
        async with self.db.execute(
            """SELECT c.chat_id, c.title, c.username, c.lang FROM channels c
               JOIN subscriptions s ON s.chat_id = c.chat_id WHERE s.repo_id=?""",
            (repo_id,),
        ) as cur:
            return [_channel(r) for r in await cur.fetchall()]

    async def stats(self) -> dict[str, int]:
        out = {}
        for table in ("users", "channels", "repos", "subscriptions", "github_accounts"):
            async with self.db.execute(f"SELECT COUNT(*) FROM {table}") as cur:
                out[table] = (await cur.fetchone())[0]
        return out

    # --- GitHub accounts ---------------------------------------------------------
    async def set_github(self, user_id: int, login: str, token: str) -> None:
        await self.db.execute(
            """INSERT INTO github_accounts(user_id, login, token) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET login=excluded.login, token=excluded.token,
               invalid=0, created_at=unixepoch()""",
            (user_id, login, token),
        )
        await self.db.commit()

    async def get_github(self, user_id: int) -> tuple[str, str] | None:
        """(login, token) of a signed-in user."""
        async with self.db.execute(
            "SELECT login, token FROM github_accounts WHERE user_id=? AND invalid=0", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        return (row[0], row[1]) if row else None

    async def delete_github(self, user_id: int) -> None:
        await self.db.execute("DELETE FROM github_accounts WHERE user_id=?", (user_id,))
        await self.db.commit()

    async def invalidate_token(self, token: str) -> None:
        await self.db.execute("UPDATE github_accounts SET invalid=1 WHERE token=?", (token,))
        await self.db.commit()

    async def pool_tokens(self, limit: int = 20) -> list[str]:
        """Valid tokens of signed-in users, in random order."""
        async with self.db.execute(
            "SELECT token FROM github_accounts WHERE invalid=0 ORDER BY random() LIMIT ?", (limit,)
        ) as cur:
            return [r[0] for r in await cur.fetchall()]

    async def any_token(self) -> str | None:
        tokens = await self.pool_tokens(1)
        return tokens[0] if tokens else None

    async def repo_token(self, repo_id: int) -> str | None:
        """A token of someone who manages a channel following this repo."""
        async with self.db.execute(
            """SELECT g.token FROM subscriptions s
               JOIN channel_managers m ON m.chat_id = s.chat_id
               JOIN github_accounts g ON g.user_id = m.user_id
               WHERE s.repo_id=? AND g.invalid=0 ORDER BY random() LIMIT 1""",
            (repo_id,),
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    # --- migration from v1 ---------------------------------------------------
    async def import_legacy(self, path: str, owner_id: int | None, lang: str = "ru") -> int:
        """Import bot_configs.json from the single-admin version, then rename it."""
        if not os.path.exists(path):
            return 0
        try:
            with open(path) as f:
                configs = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            log.error("Cannot read legacy config %s: %s", path, e)
            return 0
        count = 0
        for cfg in configs:
            try:
                chat_id, full_name = int(cfg["channel_id"]), cfg["repo"]
            except (KeyError, TypeError, ValueError):
                continue
            await self.upsert_channel(
                chat_id, cfg.get("channel_title") or str(chat_id), None, lang, added_by=owner_id or 0
            )
            repo = await self.upsert_repo(full_name)
            await self.db.execute(
                # v1 used last_release_id=None for "not checked yet": keep that a baseline.
                "UPDATE repos SET last_release_id=?, initialized=? WHERE id=?",
                (cfg.get("last_release_id"), int(cfg.get("last_release_id") is not None), repo.id),
            )
            await self.subscribe(chat_id, repo.id)
            count += 1
        await self.db.commit()
        os.replace(path, path + ".imported")
        log.info("Imported %d legacy subscriptions from %s", count, path)
        return count
