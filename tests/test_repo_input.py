import pytest

from bot.repo_input import parse_repo, parse_many


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("owner/repo", "owner/repo"),
        ("  aiogram/aiogram  ", "aiogram/aiogram"),
        ("https://github.com/Owner/Repo", "Owner/Repo"),
        ("https://github.com/owner/repo/", "owner/repo"),
        ("https://github.com/owner/repo/releases/tag/v1.0", "owner/repo"),
        ("github.com/owner/repo.git", "owner/repo"),
        ("http://www.github.com/owner/my.repo", "owner/my.repo"),
        ("git@github.com:owner/repo.git", "owner/repo"),
        ("evansvl/vless-shopbot", "evansvl/vless-shopbot"),
    ],
)
def test_parse_repo_accepts(raw, expected):
    assert parse_repo(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "foo", "https://gitlab.com/a/b", "a/b/c", "/repo", "owner/", "own er/repo", "-bad/repo"],
)
def test_parse_repo_rejects(raw):
    assert parse_repo(raw) is None


def test_parse_many_splits_and_dedupes():
    good, bad = parse_many("a/b\nhttps://github.com/c/d, e/f\nA/B\nnonsense")
    assert good == ["a/b", "c/d", "e/f"]
    assert bad == ["nonsense"]
