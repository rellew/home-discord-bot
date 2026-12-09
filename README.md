# Home Discord Bot

Discord bot for the house: control plugs, the galaxy light and the Roku TV through Home Assistant,
see home status, and share chore reminders. Runs as a Home Assistant app on the always-on box.

- **SPEC.md**: what to build (hand this to Codex)
- **CODEX_PROMPT.md**: the prompt to paste into Codex
- **AGENTS.md**: how to run, test, and lint
- **home_discord_bot/**: the Home Assistant app (config.yaml, Dockerfile, bot code)

## Install on Home Assistant (after it's built)
1. The repo URL is already set in repository.yaml and home_discord_bot/config.yaml.
2. HA > Settings > Apps > App store > ⋮ > Repositories > add the repo URL.
3. Install "Home Discord Bot", fill in the options, start it, and watch the Log tab.
