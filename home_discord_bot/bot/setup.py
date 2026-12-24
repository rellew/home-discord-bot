"""Guided setup for python -m bot.setup. Asks for keys, checks them, and writes the options file.

Everything typed here goes only to Discord, to Home Assistant, and to the options file.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

DISCORD = "https://discord.com/api/v10"
# View Channel, Send Messages, Embed Links, Read Message History
PERMISSIONS = 1024 | 2048 | 16384 | 65536


class ApiError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}" if status else "no answer")
        self.status = status


def request(url: str, auth: str, body: dict | None = None):
    headers = {
        "Authorization": auth, "Content-Type": "application/json",
        "User-Agent": "DiscordBot (https://github.com/Rapptz/discord.py, 1.0)",
    }
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=15) as response:
            return json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        raise ApiError(error.code) from None
    except (OSError, ValueError):
        raise ApiError(0) from None


def ask(question: str, default: str = "") -> str:
    answer = input(f"{question}{f' [{default}]' if default else ''}: ").strip()
    return answer or default


def yes(question: str) -> bool:
    return input(f"{question} [y/N]: ").strip().lower() in ("y", "yes")


def pick(question: str, items: list[tuple[str, str]]) -> str:
    """Show (label, value) pairs and return the chosen value."""
    for number, (label, _) in enumerate(items, 1):
        print(f"  {number}. {label}")
    while True:
        answer = input(f"{question} (number): ").strip()
        if answer.isdecimal() and 1 <= int(answer) <= len(items):
            return items[int(answer) - 1][1]
        print("  Type one of the numbers above.")


def pick_token(saved: str) -> tuple[str, dict]:
    while True:
        hint = " Press Enter alone to keep the saved one." if saved else ""
        print(f"Paste the bot token and press Enter. Nothing shows as you paste.{hint}")
        token = re.sub(r"\s", "", getpass.getpass("Bot token: ")) or saved
        if not token:
            continue
        try:
            app = request(f"{DISCORD}/applications/@me", f"Bot {token}")
            print(f"  That token works. The bot is called {app['name']}.")
            return token, app
        except ApiError as error:
            if error.status == 401:
                print("  Discord refused that token. Use Reset Token on the Bot page and paste the new one.")
            else:
                print(f"  Couldn't check it with Discord ({error}). Try again.")


def pick_server(auth: str, app: dict) -> str:
    link = f"https://discord.com/oauth2/authorize?client_id={app['id']}&scope=bot+applications.commands"
    print(f"\nOpen this link, choose your home server and press Authorize:\n\n  {link}&permissions={PERMISSIONS}\n")
    while True:
        input("Press Enter once the bot is in your server (or if it already is). ")
        guilds = request(f"{DISCORD}/users/@me/guilds", auth)
        if len(guilds) == 1:
            print(f"  Using the server {guilds[0]['name']}.")
            return guilds[0]["id"]
        if guilds:
            return pick("Which server", [(guild["name"], guild["id"]) for guild in guilds])
        print("  The bot isn't in any server yet.")


def pick_channel(auth: str, guild: str) -> str:
    print("\nWhich channel should get the daily chore reminder? I'll post one short test message there.")
    while True:
        channels = [c for c in request(f"{DISCORD}/guilds/{guild}/channels", auth) if c["type"] == 0]
        if not channels:
            input("There are no text channels. Make one in Discord, then press Enter. ")
            continue
        channels.sort(key=lambda channel: channel["position"])
        channel = pick("Channel", [(f"#{c['name']}", c["id"]) for c in channels])
        try:
            request(f"{DISCORD}/channels/{channel}/messages", auth, {"content": "Chore reminders will go here."})
            print("  The test message is posted.")
            return channel
        except ApiError as error:
            if error.status != 403:
                raise
            print("  The bot can't post there. If the channel is private, add the bot to it, or pick another one.")


def pick_people(auth: str, guild: str) -> list[dict]:
    people: list[dict] = []
    print("\nWho lives here? Only these people can use the bot.")
    while True:
        search = ask("Start of their Discord name" + (", or Enter if that's everyone" if people else ""))
        if not search:
            if people:
                return people
            continue
        query = urllib.parse.urlencode({"query": search, "limit": 10})
        found = [
            member["user"] for member in request(f"{DISCORD}/guilds/{guild}/members/search?{query}", auth)
            if not member["user"].get("bot")
        ]
        if not found:
            print("  Nobody in that server matches. They need to join the server first.")
            continue
        labels = [(f"{user.get('global_name') or user['username']} ({user['username']})", user["id"]) for user in found]
        user = pick("Which one", [*labels, ("None of these", "")])
        if not user:
            continue
        if any(person["discord_user_id"] == user for person in people):
            print("  They're already on the list.")
            continue
        taken = {"both", *(person["name"].casefold() for person in people)}
        while not (name := ask("What should the bot call them")) or name.casefold() in taken or len(name) > 100:
            print("  Use a different name.")
        people.append({"name": name, "discord_user_id": user})


def pick_time(options: dict) -> None:
    while True:
        zone = ask("\nTime zone", options.get("timezone", "America/New_York"))
        try:
            ZoneInfo(zone)
            break
        except (ValueError, OSError, KeyError):
            print("  Use a name such as America/New_York.")
    while not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", at := ask(
        "Daily reminder time, 24-hour", options.get("reminder_time", "09:00"),
    )):
        print("  Use a time such as 09:00 or 18:30.")
    options.update(timezone=zone, reminder_time=at)


def pick_home(options: dict) -> None:
    """Connect Home Assistant, or leave the bot with chores only."""
    off = {"ha_token": "", "devices": [], "tv_media_player": "", "tv_remote": ""}
    if options.get("ha_token") and yes("\nHome Assistant is already connected. Keep it as it is?"):
        return
    if not yes("\nConnect Home Assistant now, for lights, plugs and the TV? You can do it later"):
        options.update(off)
        return
    while True:
        url = ask("Home Assistant address, such as http://192.168.1.20:8123", options.get("ha_url", "")).rstrip("/")
        print("In Home Assistant, open your profile > Security > Long-lived access tokens, and make one.")
        token = re.sub(r"\s", "", getpass.getpass("Paste it here (nothing shows): "))
        try:
            if not url.startswith(("http://", "https://")):
                raise ApiError(0)
            states = request(f"{url}/api/states", f"Bearer {token}")
            break
        except ApiError as error:
            print("  Home Assistant refused that token." if error.status == 401 else f"  Couldn't connect ({error}).")
            if not yes("Try again"):
                options.update(off)
                return

    def entities(*domains: str) -> list[tuple[str, str]]:
        return sorted(
            (f"{state['attributes'].get('friendly_name', entity)} ({entity})", entity)
            for state in states if (entity := state["entity_id"]).split(".")[0] in domains
        )

    options.update(off, ha_url=url, ha_token=token)
    devices: list[dict] = []
    left = entities("light", "switch", "fan")
    while left and yes(f"Add {'another' if devices else 'a'} light or plug"):
        entity = pick("Which one", left)
        taken = {device["name"].casefold() for device in devices}
        while not (name := ask("Name to use in Discord, such as lamp")) or name.casefold() in taken or len(name) > 100:
            print("  Use a different name.")
        devices.append({"name": name, "entity_id": entity})
        left = [item for item in left if item[1] != entity]
    options["devices"] = devices
    players, remotes = entities("media_player"), entities("remote")
    if players and yes("Add the TV"):
        options["tv_media_player"] = pick("Which is the TV", players)
        if remotes:
            options["tv_remote"] = pick("Which is its remote", [*remotes, ("None", "")])


def main() -> None:
    path = Path(os.environ.get("BOT_OPTIONS_FILE", "local_options.json"))
    options = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    token, app = pick_token(options.get("discord_token", ""))
    auth = f"Bot {token}"
    guild = pick_server(auth, app)
    channel = pick_channel(auth, guild)
    people = pick_people(auth, guild)
    options.update(
        discord_token=token, guild_id=guild, home_channel_id=channel, people=people,
        allowed_user_ids=[person["discord_user_id"] for person in people],
    )
    pick_time(options)
    pick_home(options)
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(options, file, indent=2)
    os.replace(temporary, path)
    print("\nSaved.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nStopped. Nothing was saved.") from None
    except ApiError as error:
        raise SystemExit(f"\nStopped, nothing was saved: Discord answered {error}.") from None
