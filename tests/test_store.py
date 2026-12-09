import asyncio

from bot.store import ChoreStore


async def test_completion_is_atomic_and_persists(tmp_path):
    path = str(tmp_path / "chores.db")
    store = ChoreStore(path)
    await store.init()
    chore = await store.add("Water the plants", "both", "daily", "2026-12-09")

    results = await asyncio.gather(
        store.complete(chore, 42, "2026-12-10", expected_due="2026-12-09"),
        store.complete(chore, 42, "2026-12-10", expected_due="2026-12-09"),
    )
    assert sorted(results) == [False, True]

    reopened = ChoreStore(path)
    assert await reopened.list_due("2026-12-09") == []
    assert [row["id"] for row in await reopened.list_due("2026-12-10", "Kile")] == [chore]
    assert await reopened.stats("2020-01-01") == {"42": 1}


async def test_completed_one_time_chore_can_be_found_for_removal(tmp_path):
    store = ChoreStore(str(tmp_path / "chores.db"))
    await store.init()
    chore = await store.add("Pick up groceries", "Kile", "once:2026-12-09", "2026-12-09")

    assert await store.complete(chore, 42, None, expected_due="2026-12-09")
    assert await store.search("pick") == []
    assert [row["id"] for row in await store.search("PICK", include_done=True)] == [chore]
    assert await store.remove(chore)
    assert not await store.remove(chore)
    assert await store.stats("2020-01-01") == {}


async def test_digest_records_survive_restart(tmp_path):
    path = str(tmp_path / "chores.db")
    store = ChoreStore(path)
    await store.init()
    day = "2026-12-09"
    chore_id = await store.add("Laundry", "Kile", "daily", day)
    await store.mark_nudged([chore_id], day)
    await store.mark_digest_sent(day)

    reopened = ChoreStore(path)
    assert await reopened.digest_sent(day)
    assert not await reopened.digest_sent("2026-12-10")
    assert (await reopened.get(chore_id))["last_nudged"] == day
