#!/bin/bash
# Installs or updates the bot on a Docker machine, in /opt/home-bot. It opens no ports.
#   sudo bash install.sh                    asks for the bot token once; the bot does the rest itself
#   sudo bash install.sh --home-assistant   connect Home Assistant, for lights, plugs and the TV
#   sudo bash install.sh --token            replace the bot token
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
# Servers are often set to UTC, which would post reminders at odd hours. Change it later with /reminder.
zone=$(timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || true)
case "$zone" in ""|UTC|Etc/*) zone=America/New_York;; esac
echo "BOT_TIMEZONE=$zone" > .env
rm -f compose.override.yaml
if ! docker compose --progress plain build >build.log 2>&1; then tail -n 40 build.log; stop "the build failed. Send Claude the lines above."; fi

# Containers can be cut off from DNS, for example when this machine lists only IPv6 name servers. Use public DNS if so.
online() { docker compose run --rm --no-deps -T home-bot python -c 'import socket; socket.create_connection(("discord.com", 443), 10)' </dev/null >net.log 2>&1; }
if ! online; then
  echo "The bot can't look up Discord through this machine's DNS, so I'm trying public DNS."
  printf 'services:\n  home-bot:\n    dns: [1.1.1.1, 8.8.8.8]\n' > compose.override.yaml
  online || { tail -n 3 net.log; echo "This machine's DNS settings:"; cat /etc/resolv.conf; stop "the bot is built, but it can't reach Discord from this machine. Send Claude the lines above."; }
fi

echo "2 of 3: the bot token"
ask() { docker compose run --rm --no-deps home-bot python -m bot.setup "$@" </dev/tty || stop "that didn't finish, so nothing was changed. Run this again when you're ready."; }
if [ "${1:-}" = --token ] || [ ! -s config/options.json ]; then ask
else echo "Already saved, so I'm keeping it along with your chores and settings."
fi
[ "${1:-}" != --home-assistant ] || ask home

echo "3 of 3: starting the bot. It sets itself up in your Discord server."
since=$(date +%s)
docker compose up -d --force-recreate
shown=""
for _ in $(seq 1 300); do
  log=$(docker logs --since "$since" home-bot 2>&1 || true)
  if [[ $log == *"The house is ready."* ]]; then
    docker image prune -f --filter label=com.docker.compose.project=home-bot >/dev/null || true
    echo; echo "DONE. Look for the Home channels in your Discord server. Everything else is explained in #start-here."; exit 0
  fi
  wait=$(grep -o 'Waiting .*' <<<"$log" | tail -n 1 || true)
  if [ -n "$wait" ] && [ "$wait" != "$shown" ]; then
    shown=$wait; link=${wait##*Open }
    echo; echo "Discord needs one click from you. Open this link, choose your server and press Authorize. The bot carries on by itself."; echo; echo "  $link"; echo
  fi
  if [ -z "$shown" ] && [ "$(docker inspect -f '{{.RestartCount}}' home-bot)" -gt 2 ]; then break; fi
  sleep 2
done
if [ -n "$shown" ]; then echo "Still waiting for that click. You can close this: the bot keeps running and finishes once you've pressed Authorize."; exit 0; fi
docker logs --tail 20 home-bot
stop "the bot didn't connect to Discord. Send Claude the lines above. They don't contain your token."
