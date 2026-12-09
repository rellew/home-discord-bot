from bot.app import is_allowed
from bot.config import Config


def make(ids):
    return Config(
        discord_token="x", guild_id=1, home_channel_id=2, allowed_user_ids=frozenset(ids),
        ha_url="http://ha", ha_token="t", timezone="UTC", reminder_time="09:00",
    )


def test_allowed():
    assert is_allowed(42, make({42}))


def test_denied():
    assert not is_allowed(7, make({42}))
