"""Entry point for python -m bot."""
import asyncio
import logging
import sys

import aiohttp
import discord

from .app import HomeBot
from .config import ConfigError, load_config

log = logging.getLogger(__name__)


async def run() -> None:
    delay = 2
    while True:
        config = load_config()  # each time, because the bot saves what it learns
        try:
            async with HomeBot(config) as bot:
                await bot.start(config.discord_token, reconnect=True)
            return
        except discord.HTTPException as error:
            if error.status < 500 and error.status != 429:
                raise
        except (aiohttp.ClientConnectionError, TimeoutError, OSError):
            pass
        log.warning("Discord connection failed. Retrying in %s seconds.", delay)
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(run())
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    except discord.LoginFailure:
        raise SystemExit("Discord rejected the bot token. Check discord_token.") from None
    except discord.HTTPException as error:
        raise SystemExit(f"Discord returned HTTP {error.status}. Check the bot's guild access.") from None
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
