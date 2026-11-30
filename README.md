<div align="center">

<img src="avatar.png" width="120" alt="GitPost">

<h1>GitPost</h1>

<p>Telegram bot that posts new GitHub releases to your channels.</p>

<p><a href="https://t.me/gitpostbot"><b>Open @gitpostbot</b></a></p>

![GitHub License](https://img.shields.io/github/license/evansvl/gitpost)
![GitHub Issues](https://img.shields.io/github/issues/evansvl/gitpost)
![GitHub Stars](https://img.shields.io/github/stars/evansvl/gitpost?style=flat)

</div>

GitPost watches GitHub repositories and publishes a post to your Telegram channel when one of them ships a release: the version, its name, a short excerpt of the release notes and a button to the release page.

It's free to use: open [@gitpostbot](https://t.me/gitpostbot) and press **Start**.

## How to use it

1. **Connect a channel.** Tap *Connect a channel* and pick one of your channels. Telegram adds the bot there as an admin with the "Post messages" right. You can also add the bot yourself and send the channel's `@username`.
2. **Sign in with GitHub** (optional). The bot shows a short code; enter it at github.com/login/device. After that you can pick repositories from your own and your starred lists instead of typing them.
3. **Add repositories.** Tick them in the list, or send `owner/repo` or a GitHub link. Several at once work too, one per line.

That's it. When a release comes out, the post appears in the channel within a minute or two.

- One bot, any number of people: each user manages their own channels (up to 10) and repositories (up to 30 per channel).
- Every admin of a channel can manage it; the bot checks admin rights on every action.
- Pre-releases and drafts are skipped. Releases that existed before you added a repository are not reposted.
- *Post latest release* on a repository's screen publishes the current release right away, handy to see how a post looks.
- The interface is in English and Russian, picked from your Telegram language.

### What signing in with GitHub gives the bot

The bot asks for no scopes, so the token can only read public data: your public repositories and the ones you starred. It has no access to code or private repositories. The token is also used to check releases, which spreads GitHub's request limit across the people using the bot. You can sign out in the bot or revoke access at GitHub → Settings → Applications.

## Self-hosting

You can run your own copy. You'll need a Linux server with Docker.

**1. Create the bot and (optionally) a GitHub OAuth App**

- Get a bot token from [@BotFather](https://t.me/BotFather).
- For GitHub sign-in, create an OAuth App at github.com/settings/applications/new, tick **Enable Device Flow** and leave **Expire user access tokens** off. Only the Client ID is used; the bot doesn't need the client secret.

**2. Install**

```bash
curl -sSL https://raw.githubusercontent.com/evansvl/gitpost/main/install.sh | sudo bash
```

The script installs Docker if needed, clones the repository, asks for the bot token, your Telegram ID (optional, enables `/stats` and `/emoji`) and the GitHub Client ID, then starts the bot. Run the same command again to update.

Or by hand:

```bash
git clone https://github.com/evansvl/gitpost.git && cd gitpost
cp .env.example .env   # fill in TELEGRAM_BOT_TOKEN, GITHUB_CLIENT_ID, ADMIN_ID
docker compose up -d --build
```

**Settings** (`.env`):

| Variable | Required | Meaning |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | yes | Bot token from @BotFather |
| `GITHUB_CLIENT_ID` | no | OAuth App Client ID; enables GitHub sign-in. Without it the bot checks GitHub anonymously, 60 requests per hour |
| `ADMIN_ID` | no | Your Telegram ID; enables `/stats` and `/emoji` |
| `CHECK_INTERVAL` | no | Seconds between checks, default 60 |
| `MAX_CHANNELS_PER_USER`, `MAX_REPOS_PER_CHANNEL` | no | Limits, default 10 and 30 |
| `EMOJI_CONFIG` | no | Path to a custom emoji JSON, see below |

Data lives in the `repo-update-bot_data` Docker volume (SQLite). Logs: `docker compose logs -f`.

**Premium emoji.** Messages and buttons in the private chat use custom emoji from [TgAndroidIcons](https://t.me/addemoji/TgAndroidIcons) (`src/bot/emoji.json`). Telegram shows them only if the bot's owner has Telegram Premium; otherwise the bot falls back to regular emoji by itself. Channel posts always use regular emoji, since Telegram allows custom emoji there only for bots with Fragment usernames. To use another pack, send your bot `/emoji <pack name>` from the `ADMIN_ID` account and put the IDs into `emoji.json`.

**Development**

```bash
pip install -e '.[dev]'
pytest
```

## Contributing

Found a bug or have an idea? Open an issue. Pull requests are welcome.

## Support the project

**Tribute:** https://web.tribute.tg/d/Vew

**СБП/Карта РФ:** https://yookassa.ru/my/i/aJRiTyq5D3VB/l

**CryptoBot:** https://t.me/send?start=IVftnggXmRv8

**TON:** `UQAtdMEig3Wl_D3FNx4RU3RhxnoJI3IizGxrrNj3O8Q-fDpK`

**USDT (TRC20):** `TBW9TFUh93U1G5eTT1VTsZw51L669khCiz`
