"""Entry point: python -m bot"""
import asyncio
import logging

from .app import HomeBot
from .config import load_config


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config()
    bot = HomeBot(config)
    asyncio.run(bot.start(config.discord_token))


if __name__ == "__main__":
    main()
