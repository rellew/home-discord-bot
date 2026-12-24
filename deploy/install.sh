#!/bin/bash
# Installs or updates the bot on a Docker machine, in /opt/home-bot. It opens no ports.
#   sudo bash install.sh           install, or update and keep your settings and chores
#   sudo bash install.sh --setup   change the settings, such as adding Home Assistant
#   sudo bash install.sh --channels   have the bot make its own channels
set -euo pipefail
REPO=rellew/home-discord-bot; REF=${REF:-main}; DIR=/opt/home-bot
stop() { echo; echo "STOPPED: $*"; exit 1; }
[ "$(id -u)" = 0 ] || stop "run this with sudo."
docker compose version >/dev/null 2>&1 || stop "Docker isn't available here. Is this the Docker machine?"

echo "1 of 3: downloading and building the bot (a few minutes the first time)"
mkdir -p "$DIR"/{config,data,feed}
new=$(mktemp -d "$DIR/new.XXXXXX"); trap 'rm -rf "$new"' EXIT
if [ -n "${SRC:-}" ]; then cp -r "$SRC/." "$new"   # a local copy, for testing
else curl -fsSL "https://codeload.github.com/$REPO/tar.gz/$REF" | tar xz --no-same-owner --strip-components=1 -C "$new" || stop "couldn't download the bot from GitHub."
fi
[ -f "$new/deploy/compose.yaml" ] || stop "that version has no Docker files."
chmod 755 "$new"; rm -rf "$DIR/src"; mv "$new" "$DIR/src"
cp "$DIR/src/deploy/compose.yaml" "$DIR/compose.yaml"
chown 1000:1000 "$DIR"/{config,data,feed}; chmod 700 "$DIR"/{config,data}; chmod 755 "$DIR" "$DIR/feed"
cd "$DIR"
rm -f compose.override.yaml
if ! docker compose --progress plain build >build.log 2>&1; then tail -n 40 build.log; stop "the build failed. Send Claude the lines above."; fi

# Containers can be cut off from DNS when this machine also runs AdGuard Home or Tailscale. Use public DNS if so.
online() { docker compose run --rm --no-deps -T home-bot python -c 'import socket; socket.create_connection(("discord.com", 443), 10)' </dev/null >net.log 2>&1; }
if ! online; then
  echo "The bot can't look up Discord through this machine's DNS, so I'm trying public DNS."
  printf 'services:\n  home-bot:\n    dns: [1.1.1.1, 8.8.8.8]\n' > compose.override.yaml
  online || { tail -n 3 net.log; echo "This machine's DNS settings:"; cat /etc/resolv.conf; stop "the bot is built, but it can't reach Discord from this machine. Send Claude the lines above."; }
fi

echo "2 of 3: settings"
if [ "${1:-}" = --setup ] || [ ! -s config/options.json ]; then
  docker compose run --rm --no-deps home-bot python -m bot.setup </dev/tty || stop "setup didn't finish. Run this again when you're ready."
elif [ "${1:-}" = --channels ]; then
  docker compose run --rm --no-deps home-bot python -m bot.setup channels </dev/tty || stop "the channels weren't finished. Run this again when you're ready."
else echo "Keeping your settings. To change them, add --setup."
fi

echo "3 of 3: starting the bot"
since=$(date +%s)
docker compose up -d --force-recreate
for _ in $(seq 1 45); do
  if docker logs --since "$since" home-bot 2>&1 | grep -q "Slash commands synced"; then
    docker image prune -f --filter label=com.docker.compose.project=home-bot >/dev/null || true
    echo; echo "DONE. The bot is online. Type /help in your Discord server to try it."; exit 0
  fi
  sleep 1
done
docker logs --tail 20 home-bot
stop "the bot didn't connect to Discord. Send Claude the lines above. They don't contain your tokens."
