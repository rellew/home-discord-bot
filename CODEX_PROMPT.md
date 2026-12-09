Paste this into ChatGPT Codex with the repo connected:

---

Implement the Home Discord Bot described in SPEC.md, following AGENTS.md.
The skeleton is already in place: fill in every TODO(codex) and NotImplementedError in
home_discord_bot/bot/, make the existing tests in tests/ pass, add the missing tests the
spec's "Done when" section lists, and write home_discord_bot/DOCS.md.

Constraints:
- Python 3.12, discord.py 2.7.x slash commands (app_commands), aiohttp, stdlib sqlite3. No new dependencies without asking.
- Home Assistant via REST with the long-lived token from options; do not use SUPERVISOR_TOKEN.
- Pin the base image tag in home_discord_bot/Dockerfile.
- `pytest` and `ruff check .` must pass. Open one PR with a short summary and a manual test checklist.
