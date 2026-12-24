# Standalone image for any Docker machine. Home Assistant uses home_discord_bot/Dockerfile instead.
FROM python:3.12-alpine
WORKDIR /app
COPY home_discord_bot/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY home_discord_bot/bot ./bot
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    BOT_OPTIONS_FILE=/config/options.json BOT_DB_PATH=/data/bot.db BOT_FEED_PATH=/feed/home.json
USER 1000:1000
CMD ["python", "-m", "bot"]
