# Destinies

An AI-narrated, open-ended interactive story bot for Telegram. You pick a genre,
the bot writes a scene, and you type whatever you want to do next. There are no
fixed choice lists and no "press 1 to attack": the narrator reacts to free-form
actions, one short section at a time.

**Status: playable.** Phases 0-12 are implemented and tested. Remaining work
is hardening, CI and deployment packaging (Phases 13-14).

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- Pango/Cairo system libraries for PDF export (needed from the export phase on)

## Features

- Free-form actions with off-story actions rejected; one short section at a time.
- Streaming story sections (typing effect), undo, recap ("Previously on…").
- Suggest, Surprise me, Codex.
- Typographic cover image (PNG; embedded in PDF/EPUB exports).
- Achievements: first story, first ending, genre explorer, 50 turns, 10k words,
  brutal survivor; `/achievements` lists them.
- Daily challenge (`/daily`): date-seeded genre and premise, one attempt per
  day, personal best-turn score.
- Quote card (`/quote`): render a chosen passage (or `/quote <text>`) as a
  styled PNG.
- Full-text search (`/search <words>`) across your stories; read matching
  stories from the results.
- Exports: PDF, EPUB, Markdown, TXT.
- Six languages (English, Persian, Dutch, Spanish, German, French); Persian is RTL.
- Provider fallback chain (Gemini, Groq, OpenRouter, Cloudflare, Ollama) with
  per-provider rate limits and health checks.

## Quick start

```sh
cp .env.example .env    # fill in TELEGRAM_BOT_TOKEN and one provider key
uv sync
uv run python -m destinies
```

## Development

```sh
make fmt        # format and autofix
make lint       # formatter check + linter
make typecheck  # pyright strict
make test       # pytest, no network
make check      # lint + typecheck + test
```

Without Telegram or provider keys:

```sh
uv run python -m destinies --dry-run      # one scripted story against a fake provider
uv run python -m destinies --healthcheck  # config, provider key presence, DB read/write
```

`--healthcheck` exits non-zero when a check fails, so it doubles as a deployment
smoke test. It never makes a paid request and never prints key values.

## Layout

| Path | Purpose |
|---|---|
| `destinies/` | bot package |
| `destinies/bot/` | aiogram wiring, routers, streaming edits |
| `destinies/llm/` | OpenAI-compatible streaming client and provider router |
| `destinies/story/` | story state, prompts, context assembly |
| `destinies/db/` | SQLite connection, migrations, queries |
| `destinies/export/` | PDF, EPUB, Markdown, TXT, cover and quote cards |
| `tests/` | unit and integration tests |

## License

Not decided yet.
