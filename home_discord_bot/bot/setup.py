"""Asks for the two things the bot can't find out itself, checks them, and saves them in the options file.

python -m bot.setup asks for the bot token. python -m bot.setup home connects Home Assistant.
What is typed goes only to Discord or Home Assistant, and to the options file.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

DISCORD = "https://discord.com/api/v10"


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


def pick_token() -> str:
    while True:
        print("Paste the bot token and press Enter. Nothing shows as you paste.")
        token = re.sub(r"\s", "", getpass.getpass("Bot token: "))
        if not token:
            continue
        try:
            app = request(f"{DISCORD}/applications/@me", f"Bot {token}")
            print(f"  That token works. The bot is called {app['name']}.")
            return token
        except ApiError as error:
            if error.status == 401:
                print("  Discord refused that token. Use Reset Token on the Bot page and paste the new one.")
            else:
                print(f"  Couldn't check it with Discord ({error}). Try again.")


def pick_home(options: dict) -> None:
    """Connect Home Assistant and choose what the bot may control."""
    off = {"ha_token": "", "devices": [], "tv_media_player": "", "tv_remote": ""}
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
                raise SystemExit("Nothing was changed.") from None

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


def save(path: Path, options: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(options, file, indent=2)
    os.replace(temporary, path)
    print("\nSaved.")


def main(home: bool = False) -> None:
    path = Path(os.environ.get("BOT_OPTIONS_FILE", "local_options.json"))
    options = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if home and options.get("discord_token"):
        pick_home(options)
    else:
        options["discord_token"] = pick_token()
    save(path, options)


if __name__ == "__main__":
    try:
        main(home=sys.argv[1:] == ["home"])
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nStopped. Nothing was saved.") from None
    except ApiError as error:
        raise SystemExit(f"\nStopped, nothing was saved: Discord answered {error}.") from None
