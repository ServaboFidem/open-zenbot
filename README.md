# open-zenbot

<p align="center">
  <img src="src/assets/zenbot-logo.png" alt="OpenZenBot logo" width="220">
</p>

<p align="center">
  <a href="https://github.com/ServaboFidem/open-zenbot/actions/workflows/ci.yml"><img src="https://github.com/ServaboFidem/open-zenbot/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/ServaboFidem/open-zenbot/releases"><img src="https://img.shields.io/github/v/release/ServaboFidem/open-zenbot?include_prereleases" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>

**An open-source, local-first AI agent harness for your desktop** — self-learning, approval-gated, bring-your-own-models, and built to be genuinely useful in daily life.

> **Just want to run it?** [Download the 1.0.0 installer](https://github.com/ServaboFidem/open-zenbot/releases/tag/v1.0.0) for Windows (`.exe`) or Ubuntu/Debian (`.deb`) — no Python, Node.js, or developer tools required. To run from source, see [Run from source](#run-from-source).
>
> **On Android?** Pair with [zenbot-mobile](https://github.com/ServaboFidem/zenbot-mobile) over your own [Tailscale](https://tailscale.com) tailnet.
>
> **Status: experimental.** open-zenbot is a passion project built in spare time. Expect rough edges and rapid iteration. See the [wiki](https://github.com/ServaboFidem/open-zenbot/wiki), [AGENTS.md](AGENTS.md), and the [Architecture Guides & Diagrams](#architecture-guides--interactive-diagrams) below.

![The Overview page: your bots, your routines, and what is waiting for your approval](docs/screenshots/overview.png)

---

## What the Harness Does

open-zenbot is not a chat wrapper around a single model. It is a **local multi-agent runtime** (`127.0.0.1:8765`) paired with an Electron + React Fluent 2 desktop workspace where specialist bots run real tools, collaborate in rooms, execute scheduled routines, learn over time, and record every step in a redacted append-only ledger.

### Why It's Useful

- **Local-first & private by construction.** Your vault, conversations, calendar, music database, and memory live under `~/.zen-agents/` on your own disk. API keys, settings, bot definitions, skills, and tuner queues stay in **vault-adjacent private folders** (`vault-settings/`, `vault-ledger/`, `vault-bots/`, `vault-skills/`, `vault-prompttuner/`, etc.) that bots cannot read or overwrite.
- **Progressive disclosure via a calibrated decider.** Instead of stuffing every skill manual, MCP tool schema, and remembered fact into every prompt, a calibrated scoring model (`microsoft/microsoft-decision-1` on OpenRouter, or experimental local `letter-logprobs` / `systemone` scorers) scores each capability and memory item per task — loading only what actually helps.
- **Fast, resilient execution.** `TaskLoop` streams tokens live over SSE to the GUI, runs independent non-approval tool calls concurrently under a bounded semaphore, pins the user's goal during provider-calibrated token compaction, and monitors long runs with a loop supervisor that nudges or pauses rather than silently failing.
- **You stay in charge.** Destructive or out-of-bounds shell commands, protected-folder reads, and memory/prompt/skill changes pause for explicit approval. An optional OS shell sandbox (`ZEN_SHELL_SANDBOX`, Linux `bwrap` / macOS `sandbox-exec`) can confine shell commands further, and coding jobs can be delegated to Claude Code or Codex inside scoped job folders.
- **Bring any model, bring any MCP server.** Mix hosted providers (OpenRouter, NVIDIA NIM, OpenAI, Groq, etc.) with local servers (LM Studio, Ollama, vLLM, llama.cpp) on your machine or Tailscale network — with automatic capability fingerprinting (vision, tools, JSON, reasoning, context length). Add built-in `mcp.json` servers or connect custom remote HTTP/SSE MCP servers right from **Settings > MCP servers** with automatic transport and auth probing.
- **Self-learning while you're away (Dreaming).** Backed by a local [Hindsight](https://github.com/vectorize-io/hindsight) knowledge graph, idle **Dreaming** extracts lasting facts from your own messages, **SkillTuner** discovers and converts matching skills from CaseMark and GitHub repositories for your approval, and **PromptTuner** proposes approval-gated refinements to your bots' instructions.
- **Useful for daily life, not just code.**
  - **Design Studio:** Co-create multi-page offline HTML sites beside the chat with point-and-click comments, direct text/image edits, theme tweaks, immutable version history, and a zero-network preview sandbox.
  - **Events & Calendar:** Local SQLite master calendar with optional Google Calendar sync, weekly Eventbrite/FindLocal event discovery, and an observe-only Facebook helper extension.
  - **Music Discovery:** Scan your Discogs collection onto a Soundlore genre taste map and get weekly verified album recommendations.
  - **Mail, SMS & Audio:** Dedicated AgentMail inbox + morning digest email, capped Telnyx SMS calendar reminders, Sonos speaker control + spoken morning briefings, and local Kokoro ONNX Read Aloud / Phonon phone speech.

---

## System Architecture

![OpenZenBot System Architecture Overview](docs/architecture/diagrams/system-overview.svg)

> Open the live interactive **[System Architecture Overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)** in your browser to inspect node details, zoom/pan, and click any subsystem to drill directly into its dedicated diagram (offline copies also live in [`docs/architecture/diagrams/`](docs/architecture/diagrams/)).

### Architecture Guides & Interactive Diagrams

Each subsystem has a detailed engineering guide in [`docs/architecture/`](docs/architecture/) (with an inline SVG diagram) and a live interactive [Archify](https://github.com/tt-a1i/archify) diagram hosted on GitHub Pages:

| Subsystem | Architecture Guide | Interactive Diagram | Covers |
| --- | --- | --- | --- |
| **System Overview** | [AGENTS.md](AGENTS.md) | [system-overview.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html) | Top-level runtime layout, trust boundaries, and clickable drilldowns into every subsystem |
| **Auth & Remote Phone** | [auth-and-remote.md](docs/architecture/auth-and-remote.md) | [auth-and-remote.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/auth-and-remote.html) | `--token-stdin`, ASGI `AuthMiddleware`, HMAC signed URLs, paired Android phones over Tailscale |
| **Security & Guards** | [security-and-guards.md](docs/architecture/security-and-guards.md) | [security-and-guards.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/security-and-guards.html) | Allowed Folders, private `vault-*` folders, shell write guard, optional OS sandbox, `magick`/`paddleocr` gates, coding-agent delegation |
| **MCP Servers** | [mcp.md](docs/architecture/mcp.md) | [mcp.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/mcp.html) | Built-in `mcp.json` servers, `mcp_keys.json`, host binary `requires`, and user-added remote HTTP/SSE MCP servers |
| **Models & Context** | [models-and-context.md](docs/architecture/models-and-context.md) | [models-and-context.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/models-and-context.html) | Providers, fingerprinting, local decision models, SSE streaming, parallel tools, token-calibrated compaction, retirement, stop diagnosis |
| **Bots & Chat** | [bots-and-chat.md](docs/architecture/bots-and-chat.md) | [bots-and-chat.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/bots-and-chat.html) | Bot prompts beside the vault (`vault-bots/` 3-way merge), multi-agent rooms, chat file uploads, vision pictures |
| **Design Studio** | [design-studio.md](docs/architecture/design-studio.md) | [design-studio.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/design-studio.html) | Multi-page sites, immutable `.versions/`, helper bots, direct edits & tweaks, embedded OFL fonts, zero-network preview sandbox |
| **Memory, Dreaming & Tuners** | [memory-and-skills.md](docs/architecture/memory-and-skills.md) | [memory-and-skills.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/memory-and-skills.html) | Hindsight graph, idle dreaming, SkillTuner discovery & watcher, and approval-gated PromptTuner refinements |
| **Events & Calendar** | [events-and-calendar.md](docs/architecture/events-and-calendar.md) | [events-and-calendar.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/events-and-calendar.html) | Built-in SQLite calendar, user-owned Google Calendar OAuth sync, Eventbrite/FindLocal event scout, Facebook helper intake |
| **Notifications & Mail** | [notifications-and-mail.md](docs/architecture/notifications-and-mail.md) | [notifications-and-mail.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/notifications-and-mail.html) | AgentMail inbox & morning digest email, Telnyx SMS reminders & caps, spoken morning briefings |
| **Audio & Speakers** | [audio-and-speakers.md](docs/architecture/audio-and-speakers.md) | [audio-and-speakers.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/audio-and-speakers.html) | Discogs/Soundlore music discovery & album gate, Sonos control, Wi-Fi speakers, local Kokoro ONNX TTS & Phonon phone speech |
| **Installed App & Releases** | [installed-app.md](docs/architecture/installed-app.md) | [installed-app.html](https://servabofidem.github.io/open-zenbot/architecture/diagrams/installed-app.html) | `.deb`/`.exe` packaging, managed first-launch setup, `pins.json` SHA-256 verification, system tray, updates, release workflow |

---

## Quick Start

### Install (Desktop App)

1. Download the `.exe` (Windows) or `.deb` (Ubuntu/Debian) from [Releases](https://github.com/ServaboFidem/open-zenbot/releases).
2. Run the installer (`OpenZenBot-Setup-<version>.exe` on Windows, or `sudo apt install ./OpenZenBot_<version>_amd64.deb` on Ubuntu/Debian).
3. On first launch, OpenZenBot automatically sets up its isolated Python + Node runtime (about 5 GB of free disk space required) and prompts for an [OpenRouter](https://openrouter.ai/) key (used for the decider; your bots can use OpenRouter, NVIDIA NIM, or any local OpenAI-compatible server).

### Run from Source

Requires [git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/getting-started/installation/), and [Node.js](https://nodejs.org/) (24+ recommended).

**Windows (PowerShell):**
```powershell
.\scripts\install-deps.ps1      # once: install host tools required by MCP servers
.\scripts\dev.ps1               # builds GUI, starts harness + Electron with auto run token
```

**Linux:**
```sh
./scripts/install-deps.sh               # once: host tools required by MCP servers
./scripts/ubuntu-apparmor-profile.sh    # Ubuntu 23.10+ once: allow Electron user namespaces
./scripts/dev.sh                        # builds GUI, starts harness + Electron
```

Dev runs default to an isolated vault (`~/.zen-agents/dev-vault`) unless `ZEN_VAULT` is set in `.env` or your shell. Copy `.env.example` to `.env` to customize ports or environment defaults.

---

## Models & Providers

Add any combination of hosted and local providers in **Settings > Models > Providers**:

| Provider | Default Address | Key Required |
| --- | --- | --- |
| OpenRouter | `https://openrouter.ai/api` | Yes |
| NVIDIA NIM | `https://integrate.api.nvidia.com/v1` | Yes (free tier at [build.nvidia.com](https://build.nvidia.com)) |
| vLLM | `http://localhost:8000/v1` | Optional |
| LM Studio | `http://localhost:1234/v1` | No |
| Ollama | `http://localhost:11434/v1` | No |
| Any OpenAI-compatible server | Custom URL (including LAN / Tailscale) | Optional |

Assign separate models per role (**chat**, **summary**, **decision**, **dream**, **image**, **speech**) or per individual bot.

---

## Development & Testing

```sh
uv sync --group dev
uv run pytest                       # offline Python test suite (no API key needed)
uv run ruff check src               # Python lint check
npm test                            # GUI & Electron Node test suite
npm run build                       # build GUI bundle into dist/
```

---

## About

open-zenbot is built and maintained by Gordon Mott ([@ServaboFidem](https://github.com/ServaboFidem) · [gordon.mott@gmail.com](mailto:gordon.mott@gmail.com)). Issues, ideas, and pull requests are welcome.

## Credits

### Vendored Skills

| Skill(s) | Upstream | License |
| --- | --- | --- |
| `skills/anthropic/` | [anthropics/skills](https://github.com/anthropics/skills) by Anthropic | Apache-2.0 |
| `skills/archify/` | [tt-a1i/archify](https://github.com/tt-a1i/archify) by tt-a1i and Cocoon AI | Apache-2.0 |
| `skills/typography/` | [jpoindexter/typography-skills](https://github.com/jpoindexter/typography-skills) by Jason Poindexter | MIT |
| `skills/prompt-master/` | [nidhinjs/prompt-master](https://github.com/nidhinjs/prompt-master) by Nidhin Joseph Nelson | MIT |
| `skills/design-studio/references/` | Adapted from [nexu-io/open-design](https://github.com/nexu-io/open-design) | Apache-2.0 |

### Data & Speech

- **Music Taste Map:** [Soundlore](https://github.com/aydearcas/Soundlore) genre atlas (CC0 for MusicBrainz/Wikidata entity data; [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/) for MusicBrainz genre votes — non-commercial use).
- **Local Read Aloud:** [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) ONNX via [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (Apache-2.0 / MIT), `phonemizer` (GPL-3.0-or-later), and `espeak-ng` (GPL-3.0-or-later).

## License

[MIT](LICENSE), except the vendored skills, downloaded data, and speech components noted above, which retain their own licenses.
