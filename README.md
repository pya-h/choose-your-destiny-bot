# OpenDestinies

An AI-narrated, open-ended interactive story bot for Telegram. You pick a genre,
the bot writes a scene, and you type whatever you want to do next. There are no
fixed choice lists and no "press 1 to attack": the narrator reacts to free-form
actions, one short section at a time.

**Status: scaffold.** The design is complete and the code is being built phase by
phase. Nothing below is playable yet; this file will only list features once they
exist and are tested.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- Pango/Cairo system libraries for PDF export (needed from the export phase on)

## Quick start (once the bot exists)

```sh
cp .env.example .env    # fill in TELEGRAM_BOT_TOKEN and one provider key
uv sync
uv run python -m opendestinies
```

## Development

```sh
make fmt        # format and autofix
make lint       # formatter check + linter
make typecheck  # pyright strict
make test       # pytest, no network
make check      # lint + typecheck + test
```

## Layout

| Path | Purpose |
|---|---|
| `opendestinies/` | bot package |
| `opendestinies/bot/` | aiogram wiring, routers, streaming edits |
| `opendestinies/llm/` | OpenAI-compatible streaming client and provider router |
| `opendestinies/story/` | story state, prompts, context assembly |
| `opendestinies/db/` | SQLite connection, migrations, queries |
| `opendestinies/export/` | PDF, EPUB, Markdown and TXT output |
| `tests/` | unit and integration tests |

## License

Not decided yet.
