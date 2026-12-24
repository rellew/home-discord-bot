# Home Discord Bot: spec

**Goal.** A small Discord bot that lets the two people in the house (Kile and partner) run the house and track chores from Discord. It runs in Docker (`deploy/`) or as a Home Assistant app (formerly called an add-on) on the always-on box and posts in the same Discord server NightOwl already uses.

## Environment

- **Host:** Pentium N3700, 8 GB RAM, eMMC disk, Home Assistant OS. Architecture `amd64` only. Keep RAM under ~150 MB and idle CPU near zero.
- **Runtime:** Python 3.12+, `discord.py` 2.7.x (slash commands via `app_commands`), `aiohttp` for HA calls. No other heavy dependencies.
- **Packaging:** HA app in `home_discord_bot/`. The Dockerfile sets `FROM` explicitly (no `build.yaml`, no `BUILD_FROM`; Supervisor 2026.04+ no longer supplies it). Pin the base image tag.
- **Home Assistant access:** REST API at `ha_url` (default `http://homeassistant:8123`) with a long-lived access token from the app options. Do **not** depend on `SUPERVISOR_TOKEN`; HA is retiring network use of it in 2027.6. This also lets the bot run on a laptop for development.
- **Persistent state:** SQLite at `/data/bot.db` (`/data` survives app updates and restarts).
- **Discord:** a **new** bot application (not NightOwl's token), invited to the existing server. It posts in one channel (`home_channel_id`), for example `#home`.

## Configuration (app options, see `config.yaml`)

`discord_token`, `ha_url`, `ha_token`, `timezone` (IANA name, e.g. `America/New_York`; default `UTC`, set it on install), `devices` (list of `{name, entity_id}` friendly aliases), `reminder_time` (HH:MM, daily chore digest).

## Commands (slash commands, registered to `guild_id` only)

| Command | What it does |
|---|---|
| `/help` | Short guide to the commands this installation offers. Without `ha_token`, only chores are offered. |
| `/home` | Embed with the state of every configured device (on/off, TV power and app) plus HA uptime. |
| `/on <device>`, `/off <device>`, `/toggle <device>` | Calls `homeassistant.turn_on/off/toggle` on the alias's entity. Autocomplete from `devices`. Works for Tuya plugs and the BlissLights projector. |
| `/tv power` · `/tv volume up|down|mute` · `/tv app <name>` · `/tv key <home|back|play|...>` | Roku TV via HA: `media_player.*` for power, volume and `select_source`; `remote.send_command` for keys. |
| `/chore add <title> <who> <every>` | `who` = a person or `both`; `every` = `daily`, `weekly:<day>`, `every:<n>d`, or `once:<YYYY-MM-DD>`. |
| `/chore list [who]` | Due and overdue chores, grouped by person. |
| `/chore upcoming [who] [days]` | The next occurrence of each chore due after today, within `days` (default 14), grouped by person. |
| `/chore done <chore>` | Marks done, logs who did it and when, schedules the next due date. Autocomplete. |
| `/chore remove <chore>` | Deletes it after a confirm button. |
| `/chore stats` | Done counts per person for the last 7 and 30 days (lighthearted, no scoring). |

**Dashboard feed.** When `BOT_FEED_PATH` is set, the bot rewrites that JSON file every 30 s with chores due within 14 days, the last 10 completions and device states. One way, no tokens.

**Self-setup.** With only a token, the bot adopts the first server it is in, adds the owner (and the other person in a server of two, never a guess in a larger one), makes a private Home category with `#start-here`, `#chores` and `#house`, and posts instructions with a people picker. If it lacks permission it posts one Authorize button and carries on after the click. `/household add|remove|show` and `/reminder <time> [timezone]` change settings from Discord. Settings live in `house.json` next to the database.

**Reminders.** A background task posts a daily digest at `reminder_time` in `home_channel_id`: due-today and overdue chores, @-mentioning the assignee. Overdue chores get one nudge per day, no more. The digest has a **Done** button per chore.

## Rules

1. Only people in the household can run commands; everyone else gets an ephemeral "not allowed" reply.
2. Every device command replies within 3 s (defer if needed) and confirms the new state read back from HA.
3. If HA is unreachable, reply with a clear ephemeral error; never crash the bot. Retry the Discord connection with backoff.
4. Log to stdout (HA shows it in the app log). Never log tokens.
5. No secrets in the repo. `options.json` is read at `/data/options.json` in the app; locally, from `.env` / `local_options.json`.

## Out of scope for v1

Voice control (Alexa covers that), cameras, energy graphs, HA automations posting into Discord (use HA's built-in Discord integration later if wanted), multi-server support.

## Done when

- `pytest` passes, including tests for chore scheduling (`every` parsing, next-due math across month ends and DST) and the permission check.
- `ruff check` is clean.
- The app installs from the GitHub repo via HA → Settings → Apps → App store → Repositories, starts, and `/home`, `/on`, `/off`, `/tv power`, and `/chore add|list|done` work against real devices.
- `DOCS.md` explains setup: making the Discord bot, getting IDs, making the HA token, filling options.
