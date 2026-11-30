import os
from dataclasses import dataclass
from pathlib import Path

BUNDLED_EMOJI = str(Path(__file__).with_name("emoji.json"))


def _int(name: str, default: int | None) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise SystemExit(f"{name} must be an integer, got {raw!r}")


@dataclass(frozen=True)
class Config:
    token: str
    admin_id: int | None
    github_client_id: str | None
    data_dir: str
    check_interval: int
    max_channels: int
    max_repos: int
    emoji_config: str | None

    @classmethod
    def from_env(cls) -> "Config":
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise SystemExit("TELEGRAM_BOT_TOKEN is not set")
        return cls(
            token=token,
            admin_id=_int("ADMIN_ID", None),
            github_client_id=os.getenv("GITHUB_CLIENT_ID", "").strip() or None,
            data_dir=os.getenv("DATA_DIR", "/data"),
            check_interval=max(30, _int("CHECK_INTERVAL", 60)),
            max_channels=_int("MAX_CHANNELS_PER_USER", 10),
            max_repos=_int("MAX_REPOS_PER_CHANNEL", 30),
            emoji_config=os.getenv("EMOJI_CONFIG", "").strip() or None,
        )

    @property
    def db_path(self) -> str:
        return os.path.join(self.data_dir, "bot.db")

    @property
    def legacy_path(self) -> str:
        return os.path.join(self.data_dir, "bot_configs.json")

    def emoji_path(self) -> str:
        """EMOJI_CONFIG, else <data>/emoji.json if present, else the file shipped with the bot."""
        if self.emoji_config:
            return self.emoji_config
        local = os.path.join(self.data_dir, "emoji.json")
        return local if os.path.exists(local) else BUNDLED_EMOJI
