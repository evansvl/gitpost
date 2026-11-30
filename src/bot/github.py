"""Minimal GitHub client: repositories, latest releases (with ETag caching), the user's
repository lists and the OAuth device flow. Every call can use its own token."""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Literal

import aiohttp

log = logging.getLogger(__name__)

API = "https://api.github.com"


@dataclass(frozen=True)
class Release:
    id: int
    tag: str
    name: str
    url: str
    body: str | None
    published_at: str | None

    @classmethod
    def from_api(cls, data: dict) -> "Release":
        return cls(
            id=data["id"],
            tag=data.get("tag_name") or "",
            name=data.get("name") or data.get("tag_name") or "",
            url=data.get("html_url") or "",
            body=data.get("body"),
            published_at=data.get("published_at"),
        )


Status = Literal["ok", "not_modified", "no_release", "unauthorized", "error"]


@dataclass(frozen=True)
class ReleaseResult:
    status: Status
    release: Release | None
    etag: str | None


@dataclass(frozen=True)
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int


class Unauthorized(Exception):
    """The user's GitHub token was revoked or expired."""


_NET_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError)


class GitHub:
    LIST_LIMIT = 200  # repositories shown in the picker

    def __init__(self, token: str | None = None, client_id: str | None = None):
        self.default_token = token or None
        self.client_id = client_id or None
        self._session: aiohttp.ClientSession | None = None
        # token ("" = anonymous) -> (remaining, reset epoch)
        self._rate: dict[str, tuple[int, int]] = {}

    @property
    def has_token(self) -> bool:
        return self.default_token is not None

    @property
    def rate_remaining(self) -> int | None:
        return self._rate.get(self.default_token or "", (None, 0))[0]

    async def __aenter__(self):
        self._session = aiohttp.ClientSession(
            headers={"User-Agent": "repo-update-bot"}, timeout=aiohttp.ClientTimeout(total=15)
        )
        return self

    async def __aexit__(self, *exc):
        if self._session:
            await self._session.close()

    def _headers(self, token: str | None, extra: dict | None = None) -> dict:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if extra:
            headers.update(extra)
        return headers

    def usable(self, token: str | None, reserve: int = 2) -> bool:
        """True unless this token is known to have fewer than `reserve` requests left."""
        remaining, reset = self._rate.get(token or "", (None, 0))
        return remaining is None or remaining >= reserve or reset <= time.time()

    async def _ready(self, wait: bool, token: str | None) -> bool:
        """When this token's rate limit is about to run out: sleep until it resets
        (background checker) or report "not now" right away (user-facing handlers)."""
        remaining, reset = self._rate.get(token or "", (None, 0))
        if remaining is None or remaining >= 2:
            return True
        delay = reset - time.time() + 1
        if delay <= 0:
            self._rate.pop(token or "", None)
            return True
        if not wait:
            return False
        log.warning("GitHub rate limit exhausted, sleeping %.0fs", delay)
        await asyncio.sleep(delay)
        self._rate.pop(token or "", None)
        return True

    def _track(self, resp: aiohttp.ClientResponse, token: str | None) -> None:
        try:
            self._rate[token or ""] = (
                int(resp.headers["X-RateLimit-Remaining"]), int(resp.headers["X-RateLimit-Reset"])
            )
        except (KeyError, ValueError):
            pass

    # --- repositories and releases ------------------------------------------------

    async def get_repo(self, full_name: str, wait: bool = False, token: str | None = None) -> str | None | Literal[False]:
        """Canonical `owner/repo`, None when it doesn't exist, False on a transport error."""
        token = token or self.default_token
        if not await self._ready(wait, token):
            return False
        try:
            async with self._session.get(f"{API}/repos/{full_name}", headers=self._headers(token)) as resp:
                self._track(resp, token)
                if resp.status == 404:
                    return None
                if resp.status != 200:
                    log.warning("GitHub %s for repo %s", resp.status, full_name)
                    return False
                data = await resp.json()
                if data.get("private"):
                    return None
                return data["full_name"]
        except _NET_ERRORS as e:
            log.warning("GitHub request failed for %s: %s", full_name, e)
            return False

    async def latest_release(self, full_name: str, etag: str | None = None, wait: bool = True,
                             token: str | None = None) -> ReleaseResult:
        token = token or self.default_token
        if not await self._ready(wait, token):
            return ReleaseResult("error", None, None)
        headers = self._headers(token, {"If-None-Match": etag} if etag else None)
        try:
            async with self._session.get(f"{API}/repos/{full_name}/releases/latest", headers=headers) as resp:
                self._track(resp, token)
                new_etag = resp.headers.get("ETag")
                if resp.status == 304:
                    return ReleaseResult("not_modified", None, etag)
                if resp.status == 404:
                    # No published releases (or the repository is gone): nothing to post either way.
                    return ReleaseResult("no_release", None, None)
                if resp.status == 401 and token and token != self.default_token:
                    return ReleaseResult("unauthorized", None, None)
                if resp.status != 200:
                    log.warning("GitHub %s for %s releases", resp.status, full_name)
                    return ReleaseResult("error", None, None)
                return ReleaseResult("ok", Release.from_api(await resp.json()), new_etag)
        except (*_NET_ERRORS, KeyError, ValueError) as e:
            log.warning("GitHub release request failed for %s: %s", full_name, e)
            return ReleaseResult("error", None, None)

    # --- the signed-in user ------------------------------------------------------------

    async def _get_json(self, url: str, token: str, params: dict | None = None):
        async with self._session.get(url, headers=self._headers(token), params=params) as resp:
            self._track(resp, token)
            if resp.status == 401:
                raise Unauthorized()
            resp.raise_for_status()
            return await resp.json()

    async def get_login(self, token: str) -> str:
        return (await self._get_json(f"{API}/user", token))["login"]

    async def user_repos(self, token: str, starred: bool = False) -> list[str]:
        """Public repositories of the user (owned, collaborator, org member) or starred ones,
        most recently active first. Raises Unauthorized, aiohttp errors."""
        if starred:
            url, params = f"{API}/user/starred", {"sort": "updated", "per_page": 100}
        else:
            url, params = f"{API}/user/repos", {
                "sort": "pushed", "per_page": 100,
                "affiliation": "owner,collaborator,organization_member",
            }
        names: list[str] = []
        for page in range(1, self.LIST_LIMIT // 100 + 1):
            batch = await self._get_json(url, token, {**params, "page": page})
            names += [r["full_name"] for r in batch if not r.get("private") and not r.get("archived")]
            if len(batch) < 100:
                break
        return names[: self.LIST_LIMIT]

    # --- OAuth device flow (no callback server needed) ------------------------------------

    async def start_device_flow(self) -> DeviceCode:
        async with self._session.post(
            "https://github.com/login/device/code",
            data={"client_id": self.client_id, "scope": ""},
            headers={"Accept": "application/json"},
        ) as resp:
            data = await resp.json(content_type=None)
        if "device_code" not in data:
            raise RuntimeError(f"device flow refused: {data.get('error') or data}")
        return DeviceCode(data["device_code"], data["user_code"], data["verification_uri"],
                          int(data["expires_in"]), int(data.get("interval", 5)))

    async def poll_device_flow(self, code: DeviceCode) -> str | None:
        """Wait until the user enters the code. Returns the token, or None if denied/expired."""
        interval = code.interval
        deadline = time.monotonic() + code.expires_in
        while time.monotonic() < deadline:
            await asyncio.sleep(interval)
            try:
                async with self._session.post(
                    "https://github.com/login/oauth/access_token",
                    data={
                        "client_id": self.client_id,
                        "device_code": code.device_code,
                        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    },
                    headers={"Accept": "application/json"},
                ) as resp:
                    data = await resp.json(content_type=None)
            except _NET_ERRORS as e:
                log.warning("Device flow poll failed: %s", e)
                continue
            if data.get("access_token"):
                return data["access_token"]
            error = data.get("error")
            if error == "authorization_pending":
                continue
            if error == "slow_down":
                interval = int(data.get("interval", interval + 5))
                continue
            log.info("Device flow ended: %s", error)
            return None
        return None
