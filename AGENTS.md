## What lives here

You are a contributor or an agent working in this repo. After this page you can
name each top-level system, find the deep architecture guide for any subsystem,
and run the harness and the tests.

| Path | What |
| --- | --- |
| `src/harness/` | Core runtime: `Bot`, `TaskLoop` (with streaming & bounded parallel tools), approvals, pause, `ToolRunner`, HTTP API (`api.py` + `settings_routes.py`, `ops_routes.py`, `memory_routes.py`, `design_routes.py`, `room_routes.py`), ASGI auth (`auth.py`), paired phones (`phones.py`, `phone_routes.py`), `HostCheck` (`hosts.py`), entry point (`main.py`), bot sync/merge (`bot_sync.py`, `bot_merge.py`), MCP client, keys & user remote servers (`mcp_client.py`, `mcp_keys.py`, `user_mcps.py`, `host_deps.py`), conversations, routines (`scheduler.py`), onboarding, model roles & retirement (`model_retire.py`), guards & sandbox (`allowed_folders.py`, `write_guard.py`, `sandbox.py`, `magick_guard.py`, `ocr_guard.py`), design studio (`design_*.py`, `studio_*.py`), chat uploads (`chat_files.py`, `upload_routes.py`), coding-agent delegation (`agent_clis.py`, `delegation.py`), and summary context (`summary_context.py`) |
| `src/providers/` | Provider interface, registry, `providers.json` store and secrets, OpenRouter and OpenAI-compatible adapters, model listing and capability probing (`probe.py`), image/speech providers, Langfuse tracing, local context probes (`lmstudio.py`, `llamacpp.py`, `ollama.py`, `local_context.py`), retirement decisions (`retire.py`), and `HTTP_FAILURES` (`http_failures.py`) |
| `src/decider/` | Prose-free calibrated decider: interface, scorer registry, skill/MCP routing (band & floor), skill-to-bot fit, loop supervisor, and adapters (`openrouter-decision-1`, `letter-logprobs`, `systemone`) |
| `src/context/` | Compaction, protected (pinned) task block, transcript rendering, and summary-model fitting (`fit.py`) |
| `src/generation/` | Generator boundary: compaction summaries/folds, vault summaries, `image.generate` (PicassoBot only), and Read aloud (`speech.py`) |
| `src/memory/` | Secret/approval exclusion filter, append-only JSONL ledger (`ledger.py`), recall, ingest, directory import, web learning, profile memory, Hindsight store/process, and idle dreaming (`dream.py`) |
| `src/skilltuner/` | Idle skill discovery: CaseMark (`agentskills.finance`) and GitHub repository connectors, `SKILL.md` conversion, suggestion store, `<vault>-skills/discovered/` watcher, and `/skilltuner` routes |
| `src/prompttuner/` | Approval-gated idle prompt refinements: analyzes quiet one-to-one bot conversations while dreaming, queues suggestions in `<vault>-prompttuner/`, and serves `/prompttuner` routes |
| `src/rooms/` | Multi-agent rooms, turns, handoff, and the `Orchestrator` |
| `src/music/` | Music discovery: Discogs scan, taste profile, Soundlore atlas, MusicBrainz/YouTube Music lookups, album gate, digests, `music_*` tools, `/music` routes |
| `src/events/` | Built-in SQLite calendar and Google Calendar sync (`/calendar`), plus Eventbrite/FindLocal discovery, closed event-scout tools, Facebook intake, and morning digest (`/discover`, `/intake/facebook`) |
| `src/skills/` | `SKILL.md` loader, catalog, and browser skill recorder |
| `src/mail/` | AgentMail inbox settings, client, service, `/agentmail` routes, and scheduled morning digest email delivery |
| `src/telnyx/` | Telnyx SMS calendar reminders: settings, client, segment counting, daily cap, send record, `/telnyx` routes |
| `src/unifi/` | Read-only local UniFi Network & Protect monitoring, real-time doorbell watcher, SQLite alert history, multi-channel alerts (Desktop/SSE, Sonos, Telnyx), `unifi_*` tools, `/unifi` routes, and read-only `unifi-mcp-server` config |
| `src/webcam/` | Local webcam capture (`opencv-python-headless`), pinned YuNet + SFace ONNX facial recognition (`<vault>-models/webcam/`), SQLite face/event store, presence watcher & welcome-back greetings (Desktop/SSE, local computer speakers), `webcam_*` tools, and `/webcam` routes |
| `src/tailscale/` | Tailscale CLI wrapper, state reader, HTTPS serve port settings, background polling service, `/tailscale` routes |
| `src/sonos/` | Sonos control over SoCo, volume ceiling, clip server, `sonos_*` tools, `/sonos` routes |
| `src/speakers/` | Wi-Fi speaker discovery (AirPlay, Chromecast, DLNA; discovery only), `/speakers` routes |
| `src/briefing/` | Spoken morning briefings on Sonos speakers, `/briefings` routes |
| `src/kokoro/` | Local Kokoro ONNX TTS model download and 28-voice engine for Read aloud |
| `src/phonon/` | Pinned Phonon speech model files served to paired phones (`/speech/phone/...`) |
| `src/vault_settings.py` | Vault-adjacent directories (`settings_dir`, `user_bots_dir`, `user_skills_dir`, `models_dir`, `tuner_dir`, `prompt_tuner_dir`) and migration |
| `src/gui/` + `src/electron/` | React + Fluent 2 workspace GUI (built into `dist/`, with domain hooks in `src/gui/hooks/`) and Electron shell (auth gate, sandboxed preview/export, tray, managed first-launch setup, updates) |
| `bot-prompts/` | Shipped bot identities (read-only source copied/merged into `<vault>-bots/` at start) |
| `skills/` | Shipped & vendored skills (read-only at runtime; owner/discovered skills live in `<vault>-skills/`) |
| `design-systems/` & `design-fonts/` | Shipped design systems and 25 OFL woff2 font families embedded into served designs |
| `mcp.json` & `retired-models.json` | Default MCP server definitions (Claude Desktop shape) and known retired OpenRouter models |
| `scripts/` & `packaging/` | Dev launchers (`dev.sh`, `dev.ps1`), GUI build, host-dep installers, AppArmor profile, `fetch-uv.mjs`, and packaged CPU-only harness lockfile |
| `tests/` | Offline Python suite (`uv run pytest`) and Node GUI/Electron suite (`npm test`) |
| `docs/` | Architecture guides (`docs/architecture/`), screenshots, and GitHub wiki submodule (`docs/open-zenbot.wiki`) |
| `.github/workflows/` | `ci.yml` (push/PR lint, lockfile, tests, GUI build), `release.yml` (tag-driven `.deb`/`.exe` draft releases), `stale.yml` |
| `.env.example` | Every environment variable with its default; copy to `.env` (git-ignored) |

## Architecture guides

Detailed design notes, invariants, edge cases, and test maps live in `docs/architecture/`. Read the relevant guide before changing a subsystem:

| Guide | Covers |
| --- | --- |
| [docs/architecture/auth-and-remote.md](docs/architecture/auth-and-remote.md) | Signing in to the harness API (tokens, signed URLs, ASGI auth), reaching ZenBot from a phone over Tailscale |
| [docs/architecture/security-and-guards.md](docs/architecture/security-and-guards.md) | Allowed Folders, private vault-adjacent folders, shell workspace check & optional OS sandbox, `magick` and `paddleocr` guards, coding-agent delegation (`delegate`) |
| [docs/architecture/mcp.md](docs/architecture/mcp.md) | Built-in `mcp.json` servers (API keys, host binaries/`requires`), and user-added remote HTTP/SSE MCP servers |
| [docs/architecture/models-and-context.md](docs/architecture/models-and-context.md) | Local decision models, summary model context fitting, token-based compaction, streaming & parallel tools, retiring discontinued models, task stop diagnosis |
| [docs/architecture/bots-and-chat.md](docs/architecture/bots-and-chat.md) | Bot prompts beside the vault (3-way merge), attaching files in chat, pictures in chat |
| [docs/architecture/design-studio.md](docs/architecture/design-studio.md) | Design studio sites, versions, helpers, user edits, tweaks, fonts, sandboxed preview & export |
| [docs/architecture/memory-and-skills.md](docs/architecture/memory-and-skills.md) | Idle dreaming, SkillTuner discovery/suggestions, and approval-gated PromptTuner refinements |
| [docs/architecture/events-and-calendar.md](docs/architecture/events-and-calendar.md) | Built-in calendar, Google Calendar sync, Eventbrite/FindLocal event discovery |
| [docs/architecture/notifications-and-mail.md](docs/architecture/notifications-and-mail.md) | AgentMail inbox & morning digest email, Telnyx SMS reminders, spoken morning briefings |
| [docs/architecture/audio-and-speakers.md](docs/architecture/audio-and-speakers.md) | Music tools & album gate, Sonos control, Wi-Fi speakers, Read aloud (Kokoro/hosted), speech on the phone (Phonon) |
| [docs/architecture/installed-app.md](docs/architecture/installed-app.md) | Packaged `.deb`/`.exe` installers, managed first-launch setup, `pins.json`, tray, updates, and release process |

## Development and testing

```sh
uv sync --group dev
uv run python -m src.harness.main   # starts harness on http://127.0.0.1:8765
uv run pytest                       # offline Python test suite (no key needed)
uv run ruff check src               # Python lint check
npm test                            # GUI and Electron Node tests
npm run build                       # build GUI bundle into dist/
```

For full desktop development (harness + Electron window with automatic run token), run `.\scripts\dev.ps1` (Windows) or `./scripts/dev.sh` (Linux). See [README.md](README.md) for setup details.

## Core invariants

- **Never commit secrets.** Keep keys in `.env` (git-ignored) or `vault-settings/*_keys.json`. Never write real keys into `mcp.json`, tests, or docs.
- **Keep harness state out of the vault.** Bots can read and write `<vault>/`. Settings, secrets, ledger, bots, skills, models, calendar, and music databases live in vault-adjacent private folders (`vault-settings/`, `vault-ledger/`, `vault-bots/`, `vault-skills/`, `vault-models/`, `vault-calendar/`, `vault-music/`, `vault-skilltuner/`, `vault-prompttuner/`).
- **Catch `HTTP_FAILURES`, never bare `httpx.HTTPError`.** Raw `ssl.SSLError` escapes `httpx` unmapped; import `HTTP_FAILURES` from `src/providers/http_failures.py` and catch it before `OSError` (enforced by `tests/test_http_failures.py`).
- **Keep `bot-prompts/` and `skills/` read-only at runtime.** Runtime edits go to `<vault>-bots/` and `<vault>-skills/`.
- **Keep offline tests hermetic.** Never hit real external APIs, real CLIs, or real hardware in default test runs; use the stand-ins and `httpx.MockTransport` fixtures under `tests/`.
- **Pin GitHub Actions by full 40-char SHA** and keep `packaging/harness/pyproject.toml` dependencies synced with `pyproject.toml` (`tests/test_packaged_deps.py`).

<!-- graft:start -->
## Graft — repo context graph

This repo is indexed in `graft/`: small linked markdown nodes that explain each
system and carry exact file:line spans, kept in sync with the code through git.

For ANY task here — understanding how something works, finding where code lives,
or scoping a change — get context from the graph before grepping or opening
source files. Re-ask freely (it's cheap) and reuse literal identifiers you
already have (symbol, error string, file name) as the query. New to this repo?
Run `graft map` first — a token-budgeted orientation (dir clusters, hubs,
hotspots), no LLM, no key.

- Run `graft ask "<your question>" --source` → ranked nodes with the relevant
  code spans inlined (each hit's ≤8-line crux by default; `--full` for whole
  definitions when the crux isn't enough). Match the tool to the task shape:
  for understanding or editing, the top node IS the answer — cite its
  `covers:` file:line spans and edit straight from `--source`. For
  exhaustive tasks ("every occurrence / every caller of this pattern"), ranked
  results are top-N, not complete — run `graft grep "<literal>"` instead
  (exhaustive over indexed files, grouped by enclosing symbol), falling back
  to raw `grep -rn` only for unindexed files.
- `graft skeleton <file>` → every definition's signature + span, ~10× cheaper
  than reading the file; use it to skim an API surface.
- `graft callers <symbol>` gives precomputed, exact edges — who calls this.
  Add `--direction out` for what it calls, or `--depth N` to walk
  transitively for the full blast radius. For structural questions, skip
  ranking and use this directly.
- Or browse: `graft/INDEX.md` lists every node; follow the links.
- Monorepos and folders of multiple repos rank fairly across sub-projects —
  hits carry `[scope/]` labels naming which one they're from. Narrow with
  `graft ask "<task>" --in <scope>/` once you know where you're working.

If a returned span is truncated ("+N more lines"), open the file at that exact
range before finalizing. Only open source files when a node genuinely lacks a
needed detail, and then at the exact file:line the node points to — never
re-read whole files.

After big code changes, refresh the graph with `graft build` (deterministic,
no API key, $0).
<!-- graft:end -->

`graft/` is git-ignored: a local cache, not committed. On a fresh clone it is
missing until you run `graft build` (the graft CLI is not a repo dependency).
