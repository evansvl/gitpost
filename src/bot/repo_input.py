"""Parse GitHub repositories from what users type: `owner/repo` or any github.com link."""

import re

_OWNER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
_NAME = r"[A-Za-z0-9._-]{1,100}"
_PLAIN = re.compile(rf"^({_OWNER})/({_NAME})$")
_URL = re.compile(
    rf"^(?:https?://)?(?:www\.)?github\.com/({_OWNER})/({_NAME})(?:[/?#].*)?$", re.IGNORECASE
)
_SSH = re.compile(rf"^git@github\.com:({_OWNER})/({_NAME})$", re.IGNORECASE)


def parse_repo(raw: str) -> str | None:
    """Return `owner/repo` or None when the text is not a GitHub repository."""
    text = raw.strip()
    for pattern in (_PLAIN, _URL, _SSH):
        m = pattern.match(text)
        if m:
            owner, name = m.group(1), m.group(2)
            if name.endswith(".git"):
                name = name[:-4]
            if not name or name in {".", ".."}:
                return None
            return f"{owner}/{name}"
    return None


def parse_many(raw: str) -> tuple[list[str], list[str]]:
    """Split a message into repositories. Returns (parsed, unparsed) without duplicates."""
    good: list[str] = []
    bad: list[str] = []
    seen: set[str] = set()
    for chunk in re.split(r"[\s,;]+", raw):
        if not chunk:
            continue
        repo = parse_repo(chunk)
        if repo is None:
            bad.append(chunk)
        elif repo.lower() not in seen:
            seen.add(repo.lower())
            good.append(repo)
    return good, bad
