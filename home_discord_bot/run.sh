#!/bin/sh
set -e
# Options from the HA UI are written to /data/options.json by Supervisor.
export BOT_OPTIONS_FILE="${BOT_OPTIONS_FILE:-/data/options.json}"
export BOT_DB_PATH="${BOT_DB_PATH:-/data/bot.db}"
exec /opt/venv/bin/python -m bot
