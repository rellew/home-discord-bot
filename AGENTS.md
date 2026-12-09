# Notes for coding agents

- Read SPEC.md first. It is the source of truth; ask before changing scope.
- App code lives in home_discord_bot/bot/. Tests in tests/ (conftest adds home_discord_bot to sys.path).
- Run: `pip install -r requirements-dev.txt && pytest && ruff check .`
- Run locally: `cp local_options.example.json local_options.json`, fill it, then
  `cd home_discord_bot && BOT_OPTIONS_FILE=../local_options.json BOT_DB_PATH=../dev.db python -m bot`
- Keep bot/schedule.py pure (no I/O). Never log tokens. Never commit local_options.json.
- Bump `version` in home_discord_bot/config.yaml on every release; HA uses it to offer updates.
