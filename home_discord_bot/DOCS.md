# Home Discord Bot

## Set up Discord

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create a new application for Home Discord Bot. Open **Bot** and use **Reset Token** to get its token. Save it somewhere private.
2. Under **Installation**, enable **Guild Install** and configure the `bot` and `applications.commands` scopes. Use the install link to add the bot to the server that hosts NightOwl. Give it **View Channel**, **Send Messages**, **Embed Links**, and **Read Message History** in the channel where it will post reminders. The bot uses slash commands and requires no privileged intents.
3. In Discord, enable **User Settings → Advanced → Developer Mode**. Right-click the server, the reminder channel, and each household member to copy their IDs. Use the server ID for `guild_id`, the channel ID for `home_channel_id`, and the member IDs for `allowed_user_ids` and `people`.

## Set up Home Assistant

1. In your Home Assistant profile, open **Security → Long-lived access tokens** and create a token for this bot. The user that owns the token needs access to read and control the configured entities.
2. Find entity IDs under **Settings → Devices & services → Entities**. For Roku, find its `media_player` and `remote` entities. Use the exact Roku source name shown by Home Assistant for `/tv app`.
3. Add the **Uptime** integration for `/home` and make sure its timestamp sensor has the entity ID `sensor.uptime`.
4. On an amd64 Home Assistant OS host, go to **Settings → Apps → App store → Repositories** and add `https://github.com/rellew/home-discord-bot`. Install **Home Discord Bot**, fill in its configuration, and start the app. In the log, look for `Slash commands synced to guild` followed by your server ID.

| Option | What to enter |
| --- | --- |
| `discord_token` | The bot token from the new Discord application. |
| `guild_id`, `home_channel_id` | The Discord server and reminder channel IDs. |
| `allowed_user_ids` | The IDs of everyone permitted to use commands or buttons. |
| `ha_url`, `ha_token` | The Home Assistant base URL and long-lived access token. Without a token the bot offers chores only. In the app, the default URL is `http://homeassistant:8123`. |
| `timezone`, `reminder_time` | An IANA time zone such as `America/New_York` and the local digest time in 24-hour `HH:MM` format. |
| `devices` | A list of friendly `name` and `entity_id` pairs. Use each name once. |
| `people` | A list of household members with unique `name` values and a `discord_user_id` each. The name `both` is reserved for shared chores. |
| `tv_media_player`, `tv_remote` | Optional Roku entities, for example `media_player.living_room_roku` and `remote.living_room_roku`. |

Keep both tokens private. For local development, copy `local_options.example.json` to the ignored `local_options.json`, fill it with development values, and point `ha_url` at a Home Assistant instance reachable from your machine. Use a separate development Discord bot and server to avoid overwriting the running bot's command registrations.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check .
cd home_discord_bot
BOT_OPTIONS_FILE=../local_options.json BOT_DB_PATH=../dev.db ../.venv/bin/python -m bot
```

## Chores and reminders

- `/help` shows the commands this installation offers. Device and TV commands appear only when `ha_token` is set (and `tv_media_player`, for the TV).
- `/chore add` suggests how often as you type, and accepts `daily`, `weekly:mon` through `weekly:sun`, `every:3d` (replace 3 with a positive number of days), or `once:YYYY-MM-DD`.
- Daily and interval chores are first due today. Weekly chores are first due on the chosen weekday, including today if it matches. You can complete chores early. Recurring chores advance from their scheduled due date to the first later occurrence after today, skipping any missed dates. One-time chores can be completed before or after their due date.
- At the configured local reminder time, the bot posts due and overdue chores with a **Done** button and mentions for the assignees. If the bot starts after reminder time, it catches up that day if the digest has yet to run. Completed occurrences cannot be completed again from an old button.
- `/chore list` shows chores due today or overdue. `/chore upcoming` shows the next date of each chore due after today, 14 days ahead by default. Set `days` (1 to 365) to change how far it looks.
- `/chore stats` counts recorded completions over the last 7 and 30 days. Confirming `/chore remove` deletes the chore and its completion history. The app keeps its database in `/data/bot.db` across restarts.

## Verify the installation

- Run `/home` and check device states, Roku power and app, and Home Assistant uptime.
- Run `/on` and `/off` on a safe test device. Check the device changes and Discord reports the state it read back.
- Run `/tv power` and verify the Roku and the reported power state. Try `volume`, `app`, and `key` if the Roku supports them.
- Add a daily chore, confirm it appears in `/chore list`, and complete it using `/chore done`. Check `/chore stats`.
- Check that the digest mentions the assignee and that **Done** works. Restart the app and confirm the digest does not repeat that day.
- Try a slash command and a reminder button from an account outside `allowed_user_ids`. Check that Discord shows a private denial. With a development HA endpoint unavailable, check that a device command returns a private error and the bot keeps running.
