# Home Discord Bot

Discord bot for the house: control plugs, the galaxy light and the Roku TV through Home Assistant,
see home status, and share chore reminders. Runs on any Docker machine, or as a Home Assistant app.
Without Home Assistant it offers chores only.

- **SPEC.md**: what to build (hand this to Codex)
- **CODEX_PROMPT.md**: the prompt to paste into Codex
- **AGENTS.md**: how to run, test, and lint
- **deploy/**: the Docker install
- **home_discord_bot/**: the Home Assistant app (config.yaml, Dockerfile, bot code)

## Install on a Docker machine

You need a bot token from the [Discord Developer Portal](https://discord.com/developers/applications): make an
application, then open **Bot** and use **Reset Token**. On the Docker machine:

```sh
curl -fsSLO https://raw.githubusercontent.com/rellew/home-discord-bot/main/deploy/install.sh
sudo bash install.sh
```

It asks for the token, gives you a link to add the bot to your server, and lets you pick the channel and people from
lists. Run it again to update; settings and chores are kept. Use `sudo bash install.sh --setup` to change settings or
connect Home Assistant. The bot can make its own Home category with #start-here, #chores and #house: say yes during
setup, or run `sudo bash install.sh --channels` later. That needs the Manage Channels permission, which you can remove
from the bot's role afterwards. Everything lives in `/opt/home-bot`. Back up its `config` and `data` folders, and keep `config`
private because it holds the tokens.

`/opt/home-bot/feed/home.json` is a snapshot of chores and device states, rewritten every 30 seconds, for a local
dashboard to read. It holds no tokens. Run only one copy of the bot per token.

## Install on Home Assistant
1. The repo URL is already set in repository.yaml and home_discord_bot/config.yaml.
2. HA > Settings > Apps > App store > ⋮ > Repositories > add the repo URL.
3. Install "Home Discord Bot", fill in the options, start it, and watch the Log tab.
