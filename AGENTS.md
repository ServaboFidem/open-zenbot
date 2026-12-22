## What lives here

You are a contributor or an agent working in this repo. After this page you can
name each top-level system and run the harness and the tests.

| Path | What |
| --- | --- |
| `src/harness/` | Bot, task loop, approvals, pause, tools, HTTP API (`api.py`), the API's sign-in (`auth.py`: the token, signed URLs and the check every request passes; see `### Signing in to the harness API`), paired phones and the pairing code (`phones.py`: `PhoneStore`, `Pairing`) and their `/phones` routes (`phone_routes.py`), the Host check in front of the whole app (`hosts.py`: `HostCheck`; see `### Reaching ZenBot from a phone`), entry point (`main.py`), the bots beside the vault (`bot_sync.py`: copying and merging the shipped bots into `<vault>-bots/` at start; `bot_merge.py`: the three-way merge of one bot), MCP client (`mcp_client.py`), MCP keys (`mcp_keys.py`) and host dependencies (`host_deps.py`, `tool_paths.py`); conversations, routines (`scheduler.py`), the onboarding interview, model roles; the guards (`allowed_folders.py`, `write_guard.py`, `magick_guard.py`, `ocr_guard.py`); why a task stopped (`stop_diagnosis.py`; see `### When a task is stopped`); the design studio (`design_studio.py`: numbered copies, comment block, preview bridge `design_bridge.js`; `design_sites.py`: a design as a site of pages, its version records and history, the served page; `design_systems.py`: loading and checking design systems; `design_html.py`: the HTML scan; `design_images.py`: pictures as files; `design_fonts.py`: the font library, its catalogue, `zen-font:` references and their embedding; `design_parts.py`: slots, worksheet, apply; `studio_helpers.py`: a helper's turn, apply and restore; `studio_help.py`: routing a revision; `studio_edits.py`: the user's own changes, restore, catch-up and the ZIP; `design_tweaks.py`: the tweak knobs a design declares); files attached in chat: `chat_files.py` (checks, WebP conversion, link-safe reads), `upload_routes.py` (the `/uploads` routes), `chat_turn.py` (what a message's files add to the turn); coding agents: `agent_clis.py` (find, sign-in, switches), `delegation.py` (the `delegate` tool, runner, folder rules), `dream_routes.py` (the `/dream` routes); the summary model's context: `summary_context.py` (`SummaryContext`; see `### The summary model's context`); moving saved choices off a model OpenRouter dropped: `model_retire.py` (`ModelRetirer`, `retire_router`; see `### Retiring discontinued models`) |
| `src/providers/` | Provider interface, registry, provider store (`providers.json`) and secrets, OpenRouter and OpenAI-compatible adapters, model listing and probing, the image provider, the speech provider (`speech.py`), Langfuse tracing, LM Studio's model list (`lmstudio.py`: the only code that reads its `/api/v1/models` and `/api/v0/models`), llama.cpp's and Ollama's loaded context (`llamacpp.py`: the only reader of `/props`; `ollama.py`: the only reader of `/api/ps`), and the loaded context from whichever of the three answers (`local_context.py`), and which saved choices leave a retired model (`retire.py`: pure decisions, no I/O; see `### Retiring discontinued models`) |
| `src/decider/` | Decider interface, scorer registry (each scorer names the provider kinds its model may be on, `registry.provider_kinds`), skill and MCP routing (band and floor), skill-to-bot fit, supervisor, `answers.py` (typed answers from a probability per option), `adapters/`: `decision_model.py` (`openrouter-decision-1`, OpenRouter's Decisions API), `letter_model.py` (`letter-logprobs`, a local decision model asked through chat) and `systemone.py` (`systemone`, a local server's own decision route); see `### Local decision models` |
| `src/context/` | Compaction, the protected (pinned) task, transcript rendering, the fitting rules for a summary model's context (`fit.py`) |
| `src/generation/` | Generator boundary: compaction summaries and folds, vault summaries; the `image.generate` tool (`images.py`: offered and answered only to a bot that names `image` in its `mcps`, which is PicassoBot alone, through an own-only catalog entry the router never offers another bot (`CatalogEntry.own_only`); pictures named in `images` go to the model as references, read by `Harness.image_reference`); reading replies aloud (`speech.py`: the Narrator, then the speech model) |
| `src/memory/` | Exclusion filter (secrets and approvals), ledger (`ledger.py`), recall, ingest, directory import, learning from a crawl, profile memory and store routing, Hindsight store and processes, dreaming (`dream.py`: learning facts from the user's own messages while idle) |
| `src/skilltuner/` | SkillTuner, a second job of dreaming: the switch and its state (`settings.py`: `TunerSettings`, `TunerState`), the CaseMark connector for agentskills.finance (`casemark.py`, the only code that reaches its endpoint), the GitHub sources (`repos.py`: the owner's repositories and the address parser; `github.py`: the only code that reaches `api.github.com` and `raw.githubusercontent.com`; `index.py`, `match.py`, `licences.py`; `github_source.py`: `GitHubSkills`, reading, searching and fetching), the conversion to a `SKILL.md` (`convert.py`), the suggestion store (`suggestions.py`), the watcher of `<vault>-skills/discovered/` (`watcher.py`), the pass (`tuner.py`: `SkillTuner`) and the `/skilltuner` routes (`routes.py`); `apache-2.0.txt` is the licence text written beside a converted skill; see `### SkillTuner` |
| `src/rooms/` | Rooms, turns, handoff, orchestrator |
| `src/music/` | Music discovery: Discogs scan, taste profile, the Soundlore atlas, MusicBrainz and YouTube Music lookups, candidates, the album gate, digests, `music_*` tools, `/music` routes |
| `src/events/` | The built-in calendar: settings and Google keys (`settings.py`), the SQLite store (`store.py`), the Google client (`google.py`), conversion to and from Google's shape (`convert.py`), sign-in (`connect.py`), pull and push (`sync.py`), the service that runs them (`service.py`) and the `/calendar` routes (`routes.py`); discovery of local events: settings and the Eventbrite address check (`discover_settings.py`), the Eventbrite reader (`eventbrite.py`), the FindLocal reader (`findlocal.py`), the pool, digests, cards and events added from the pool (`discover_store.py`), the service that refreshes, checks, saves and fetches pool pictures (`discovery.py`), the scout's tools (`discover_tools.py`) and the `/discover` routes (`discover_routes.py`) |
| `src/skills/` | `SKILL.md` loader and catalog; recorder |
| `src/mail/` | AgentMail inbox settings, client, service, `/agentmail` routes and scheduled digest delivery (`morning_delivery.py`); see `### AgentMail` |
| `src/telnyx/` | Telnyx text reminders: settings, the key and the sending number (`settings.py`), the client (`client.py`), the text and its length in SMS segments (`texts.py`), the send record (`record.py`), what is due from the calendar (`due.py`), the service and its loop (`service.py`) and the `/telnyx` routes (`routes.py`); see `### Telnyx text reminders` |
| `src/tailscale/` | Tailscale on this computer, for reaching ZenBot from a phone: the only code that runs the `tailscale` program (`cli.py`: `TailscaleCli`), what its two JSON answers mean (`state.py`: `read`, `ours`, the states and their sentences), the HTTPS port ZenBot is served on (`settings.py`: `ServePort`, `vault-settings/tailscale.json`, 8443 by default), the read every 60 s, the serve switch and the port change (`service.py`: `TailscaleService`) and the `/tailscale` routes (`routes.py`); see `### Reaching ZenBot from a phone` |
| `src/sonos/` | Sonos control over SoCo: settings (`settings.py`), the device boundary (`devices.py`), the service that finds speakers (`service.py`), the `sonos_*` tools and the volume ceiling (`tools.py`) and the `/sonos` routes (`routes.py`); see `### Sonos` |
| `src/speakers/` | Wi-Fi speakers (finding only, nothing played): settings and the speaker record (`settings.py`), the three finders behind one `Finder` protocol (`finders.py`, the only importer of pyatv, pychromecast, async_upnp_client and zeroconf), the service with a look per speaker type and the one default (`service.py`) and the `/speakers` routes (`routes.py`); see `### Wi-Fi speakers` |
| `src/briefing/` | The spoken morning briefing on the Sonos speakers: the three files (`settings.py`: `Briefing`, `BriefingStore`, `BriefingState`, `ToldJokes`), the words (`content.py`), the runner (`service.py`: `BriefingService`) and the `/briefings` routes (`routes.py`); the clip listener is `src/sonos/clip_server.py` and the announcement `SonosTools.announce`; see `### Spoken briefings` |
| `src/kokoro/` | Speech made on this computer by Kokoro on onnxruntime, for Read aloud: the pinned model files, their download and removal (`model.py`: `KokoroModel`), and the engine with the 28 English voices (`engine.py`: `KokoroEngine`, the only importer of `kokoro_onnx` and `onnxruntime`); see `### Reading replies aloud`. The splitting into pieces and the reading itself are in `src/generation/speech.py`, the routes in `src/harness/speech_routes.py` |
| `src/phonon/` | Phonon's model files for paired phones that make speech themselves: the four pinned files and their download into `<vault>-models/phonon/` (`files.py`: `PhononFiles`, a `KokoroModel` with its own folder, sources and redirect rule); the routes are `src/harness/phone_speech_routes.py`; see `### Speech on the phone` |
| `src/vault_settings.py` | `settings_dir` (the settings folder beside the vault) and `migrate` |
| `src/providers/http_failures.py` | `HTTP_FAILURES`: what a client catches when a request gets no answer, httpx's errors and a raw `ssl.SSLError` (httpx passes a TLS failure after the handshake, such as `SSLV3_ALERT_BAD_RECORD_MAC`, through unmapped); catch it, never `httpx.HTTPError` alone, and before any `except OSError`, since `ssl.SSLError` is one (`tests/test_http_failures.py` fails on a bare httpx catch; `src/providers/openrouter.py` catches `ssl.SSLError` itself) |
| `src/gui/` + `src/electron/` | OpenZenBot workspace GUI (built into `dist/`, assets in `src/assets/`; the harness's sign-in on the page side: the token and the bearer in `api.js` (`harnessToken`, `createApi`, `fetchUrl`), the URL signer `url-sign.js` and the fetch-based reader of the server-sent streams `event-stream.js`, see `### Signing in to the harness API`; the design pane is `DesignPane.jsx` + `design.js` (the page picker, the showing line, the page links), with the editor `DesignEditor.jsx`, `TweaksPanel.jsx`, `DesignPendingBar.jsx`, `DesignCompare.jsx`, the preview frame that signs its address when it is made `PreviewFrame.jsx`, and `ExportMenu.jsx`, and its unsaved changes decided in `design-edits.js`, the question forms `QuestionForm.jsx` + `question-form.js`, the design system picker `DesignSystemPicker.jsx`, the Design page (in `app.jsx`: a card per design from `GET /designs`, and New design, which opens the studio bot in a fresh conversation), the chat composer's files `chat-files.js` (chips, limits, the blind-model note; wired in `app.jsx`, checked by `tests/gui/chat-files.test.mjs`), the Settings home screen `SettingsHome.jsx` + `settings-index.js` (icon tiles and a search over a hand-kept index: a new settings section adds an entry to `SECTIONS` and puts `id={anchorId(panel, title)}` on its element; provider and tool cards carry `providerAnchor(id)` and `toolAnchor(id)` (both on the Models page) and reach the search through `liveSections`; a search hit or link opens the tab its section is on (`tabOf`); checked by `tests/gui/settings-index.test.mjs`), the Models page `ModelsPage.jsx` (tabs Jobs and Providers, the tab held in `app.jsx` `modelsTab` and picked by `tabOf`: Jobs holds `ModelSettings.jsx` `JobModels` and the image and speech cards `ToolCard.jsx`, Providers `ModelProvidersTab`), the Notifications page `NotificationsPage.jsx` (tabs Spoken briefing, Morning digest and Text reminders, the tab held in `app.jsx` `notificationsTab` and picked by `tabOf`: the briefing `BriefingsSection.jsx`, the Weather and Daily email sections `MorningSettings.jsx`, and `TextReminders.jsx`; checked by `tests/gui/notifications.test.mjs`), the Programs page `AgentSettings.jsx` `ProgramsPage` (the coding agents, with `agents.js`, then ImageMagick's path), the approval dialog `ApprovalDialog.jsx` + `approval-dialog.js` (any pending approval opens it over whatever page is open, oldest first; `app.jsx` reads `GET /approvals` every 5 s while online and on a live `approval_request` event; closing it or Decide later decides nothing and puts that request off until a reload; it does not open on the Approvals page; never seen on screen with a real approval), program paths `program-paths.js`, the Events page `events/` (`EventsArea.jsx`, `CalendarView.jsx`, `CalendarGrid.jsx`, `EventDialog.jsx`, the date rules `dates.js`, the status line `page-state.js`) and the Calendar settings panel `CalendarSettings.jsx` + `calendar-settings.js`, both through `calendar-api.js`) and Electron shell (`harness-auth.cjs` makes the run's sign-in token, signs URLs, holds the one gate every main-process call to the harness asks (`createGate`), checks the harness's ready line (`readyProof`), and reads developer mode's token from stdin or a one-time file; `frame-nav.cjs` limits where a framed page may go; `export-design.cjs` renders a design as PDF or PNG in an offscreen window (`makeExportWindow` and `exportSession` in `main.cjs`); `open-vault.cjs` opens the vault's root in the OS file manager for the home page's Browse your vault button, shown in the desktop app only: the page sends no path, the folder is `ZEN_VAULT` as the main process reads it, checked by `tests/gui/open-vault.test.mjs`; the installed app's side is in `## Installed app`: `main.cjs`, `managed*.cjs`, `setup.cjs`, `runtime-paths.cjs`, `harness-process.cjs`, `update-check.cjs`, `download.cjs`, `pins.json`, and the setup page `setup-view.js`) (the Your Recommendations tab (once Discover) `events/DiscoverView.jsx`, `EventCard.jsx`, `SignupDialog.jsx` with its decisions in `events/discover.js`, and the All Events tab `events/AllEventsView.jsx` with its event panel `EventPanel.jsx` and its decisions in `events/all-events.js`, both through `discover-api.js`; the Event discovery section of Settings > Calendar `DiscoverySettings.jsx` + `discovery-settings.js`) (AgentMail: the section at the top of Settings > Connected apps `MailSettings.jsx`, the AgentMail page `MailPage.jsx` (shown in the navigation below Conversations once a key is saved and an inbox chosen), their decisions in `mail.js` and styles in `mail.css`, through `mail-api.js`) (Telnyx: the account section of Settings > Connected apps `TelnyxSettings.jsx` (the key and the sending number) and the Text reminders section of Settings > Notifications `TextReminders.jsx` (the phone, when to text, the test text, the status), their decisions in `telnyx.js`, through `telnyx-api.js`; the desktop app saves the owner's phone through `src/electron/telnyx-texts.cjs`) (Sonos: the Sonos section of Settings > Speakers `SonosSettings.jsx`, its decisions in `sonos.js`, and the Music > Sonos page `SonosPage.jsx` with its decisions in `sonos-panel.js` and styles in `sonos.css`, both through `sonos-api.js`) (Wi-Fi speakers: the Wi-Fi speakers section of Settings > Speakers, below Sonos, `WifiSpeakers.jsx`, its decisions in `wifi-speakers.js`, through `speakers-api.js`) (Phone: Settings > Phone `PhoneSettings.jsx`, its decisions and the QR code (`qrcode-generator`) in `phone.js`, through `phone-api.js` (`api.phones`); checked by `tests/gui/phone.test.mjs` and `phone-api.test.mjs`; see `### Reaching ZenBot from a phone`) (Read aloud: the card on Settings > Models > Jobs (`ToolCard.jsx`), its voice on this computer in `ReadAloudLocal.jsx`, its decisions in `speech-settings.js`, and the player and reader in `speech.js`) (the Dreaming section of Settings > Memory `DreamSection.jsx` + `dream.js`; the Electron main process reports idle time through `idle-report.cjs`) (SkillTuner: the SkillTuner tab of Settings > Skills (`SkillsPage.jsx`, tabs Main and SkillTuner), holding its switch `SkillTunerSection.jsx`, its sources `SkillDiscovery.jsx` (agentskills.finance and the GitHub repositories) and its suggestion cards `TunerSuggestions.jsx`; the waiting count on Settings, the Skills tile, the tab and the Overview; their decisions in `skilltuner.js`, through `api.tuner`; checked by `tests/gui/skilltuner.test.mjs`; seen once in a browser, see `### SkillTuner`) (Spoken briefings: the Spoken briefing tab of Settings > Notifications `BriefingsSection.jsx` and its form `BriefingDialog.jsx`, their decisions in `briefings.js`, through `briefings-api.js`; the Electron side keeps ZenBot ready for a briefing in `briefing-keeper.cjs`, `autostart.cjs` and `tray.cjs`) (the tray: closing the window hides it to the system tray and ZenBot keeps running, since the harness, reminders and briefings need it up (`tray.cjs`: `openTray`, `createTray`, `closeToTray`, `allClosed`, `startsHidden`); the tray's right-click menu is Open ZenBot and Quit ZenBot, a click on the icon opens the window, and the first hide shows one notice, once ever, remembered in `<userData>/tray.json`; only Quit ZenBot, or the operating system ending the session, stops the app; when no tray can be made (`openTray` logs the error's message only), the app starts without one, closing the window quits it and a `--hidden` start shows the window, so it never runs invisibly; developer mode takes the single-instance lock too, so a second launch hands over to the first and quits; tested in `tests/gui/tray.test.mjs`) (the summary model's context: `summary-context.js` (the chat notice, the card line and the dialog's facts and advice) and `SummaryContextDialog.jsx`, wired in `app.jsx` and `ModelSettings.jsx` `JobModels`; see `### The summary model's context`) (the notice of models moved off a retired one: `retired-models.js` and `RetiredNotice.jsx`, on the Overview and in `JobModels`; see `### Retiring discontinued models`) |
| `bot-prompts/` | The shipped bots, one markdown file per bot identity, only the source copied and merged into `<vault>-bots/` at start (`src/harness/bot_sync.py`, `bot_merge.py`; see `### Bot prompts beside the vault`), never written at run time; the file stem is the bot id (`designer.md` is the studio bot: `studio: true`); a prompt can also set `always_skills: [...]` (skills of its own `skills` loaded on every task and never scored by the router, which reports them as `always`; a slug the bot no longer has is ignored, never refused; a routine gets them after its own skill; the Designer's are `design-studio` and `impeccable`, whose folders and playbooks its prompt names), or `closed: true` (only the tool groups in its `mcps`, no built-in tool, never in a room: `event-scout.md`), or `narrates: true` (the Narrator, `narrator.md`: asked directly to rewrite replies for speech, never given a task), or `tunes_skills: true` (SkillTuner, `skill-tuner.md`: asked directly while ZenBot dreams, never given a task, skills or tools) |
| `design-systems/` | Shipped design systems, one folder each (`DESIGN.md`, optional `tokens.css`); `ZEN_DESIGN_SYSTEMS` moves it. The user's own live in `<vault>/design-systems/` |
| `design-fonts/` | The font library the design studio embeds into served pages: 25 OFL families, each a folder of subset woff2 files and its `OFL.txt`, `catalog.json` and a README; `ZEN_DESIGN_FONTS` moves it (`HarnessConfig.design_fonts_dir`); built by `scripts/build-design-fonts.py`; see `- **Fonts.**` under `### Design studio`. Shipped through `electron-builder.yml` `extraResources` |
| `scripts/` | Start scripts (`dev.sh`, `dev.ps1`), the GUI build, the host-dependency installers `install-deps.sh` / `install-deps.ps1`, `ubuntu-apparmor-profile.sh` (the AppArmor profile Electron needs on Ubuntu 23.10+), and `fetch-uv.mjs` (downloads the pinned uv into `build/bin/` for the installers). Packaging itself is `electron-builder.yml`, `build/` (icon, the .deb's AppArmor profile `apparmor-profile`, the NSIS include `installer.nsh`) and `packaging/harness/` (the CPU-only `pyproject.toml` and `uv.lock` the installed app uses) |
| `skills/` | Shipped skills, including vendored Anthropic skills under `skills/anthropic/`, `skills/design-studio/`, `skills/impeccable/` (vendored from pbakaus/impeccable v4.13.1, Apache-2.0, and adapted: a router `SKILL.md`, `reference/` holding the craft floor, new-design and self-check pages and the playbooks, and `fonts.md`, generated from `design-fonts/catalog.json`), `skills/typography/` (vendored from jpoindexter/typography-skills: a router `SKILL.md` over 20 focused typography skills the Designer reads with the files tools; the loader reads only the top-level `SKILL.md`) and `skills/delegation/` (when a bot should use `delegate`); `skills/events-digest/` (the scout's weekly run); `skills/sonos-morning/` (ZenBot's morning music routine); read-only at run time: skills the owner records go to `<vault>-skills/`, skills SkillTuner finds to `<vault>-skills/discovered/`. A skill in a bot's prompt carries its folder's full path (`Folder:`, `Skill.to_prompt`), since a bot's shell starts in its workspace: a skill's steps name its own files relative to that folder, never as repo paths, and tell the bot to read them with the files tools (else the shell; see `## Folders the files server may reach`) |
| `mcp.json` | MCP servers to connect at start; each tool registers as `<server>.<tool>` |
| `retired-models.json` | The models OpenRouter no longer offers that this release knows of, with their successors and the successors' kinds; applied once per vault at start (`ZEN_RETIRED_MODELS`; see `### Retiring discontinued models`) |
| `tests/` | Offline suite (`uv run pytest`, why a task stopped in `tests/test_stop_diagnosis.py` and `tests/test_stop_routes.py`, music tests under `tests/music/`, design studio in `tests/test_design_studio.py` and `tests/test_design_systems.py`; sites in `tests/test_design_sites.py` and `tests/test_design_site_routes.py`; studio helpers in `tests/test_design_html.py`, `tests/test_design_images.py`, `tests/test_design_fonts.py`, `tests/test_design_font_library.py`, `tests/test_impeccable_skill.py`, `tests/test_design_parts.py`, `tests/test_studio_helpers.py` and `tests/test_studio_help.py`; direct changes in `tests/test_studio_edits.py`, `tests/test_studio_edit_routes.py` and `tests/test_design_tweaks.py`); GUI node tests under `tests/gui/` (`npm test`; the studio's are `design.test.mjs`, `design-edits.test.mjs`, `design-bridge.test.mjs`, `export-design.test.mjs`, `save-media.test.mjs`, `question-form.test.mjs`, `frame-nav.test.mjs`, `api.test.mjs`, `actions.test.mjs`); attached files in `tests/test_chat_files.py`, `tests/test_upload_routes.py`, `tests/test_chat_turn.py` and `tests/test_chat_send.py`, GUI `tests/gui/chat-files.test.mjs`; MCP echo fixture at `tests/fixtures/mcp_echo_server.py`; the paddleocr gate in `tests/test_ocr_guard.py`; fake agent CLI at `tests/fixtures/fake_agent_cli.py`; agents in `tests/test_agent_clis.py`, `tests/test_agent_probe_guard.py`, `tests/test_delegation.py`, GUI `tests/gui/agents.test.mjs`; the calendar in `tests/events/` (its Google stand-in `FakeGoogle` is in `tests/events/conftest.py`), GUI `tests/gui/calendar-api.test.mjs`, `events-dates.test.mjs`, `events-page-state.test.mjs` and `calendar-settings.test.mjs`; event discovery in `tests/events/test_eventbrite.py`, `test_discover_settings.py`, `test_discover_store.py`, `test_discovery.py`, `test_discover_tools.py`, `test_findlocal.py` and `test_discover_routes.py` (the page fixture is `tests/events/fixtures/eventbrite_page.html`, the Eventbrite stand-in `fake_site` and the FindLocal stand-in `FakeFindLocal` are in `tests/events/conftest.py`), closed bots in `tests/test_bot_prompts.py`, `test_task_loop.py`, `test_rooms.py` and `test_orchestrator.py`, GUI `tests/gui/events-discover.test.mjs`, `all-events.test.mjs`, `discover-api.test.mjs` and `discovery-settings.test.mjs`; dreaming in `tests/test_dream.py` and `tests/test_dream_routes.py`, GUI `tests/gui/dream.test.mjs` and `idle-report.test.mjs`; SkillTuner in `tests/skilltuner/` (its CaseMark stand-in `FakeCaseMark` and the recorded answers in `tests/skilltuner/fixtures/` are in `tests/skilltuner/conftest.py`), the folder rules in `tests/test_skill_folders.py`, GUI `tests/gui/skilltuner.test.mjs`; the approval dialog's rules in `tests/gui/approval-dialog.test.mjs`; AgentMail in `tests/mail/` (its stand-in `FakeAgentMail` is in `tests/mail/conftest.py`), GUI `tests/gui/mail.test.mjs` and `mail-api.test.mjs`; Telnyx in `tests/telnyx/` (its stand-in `FakeTelnyx` is in `tests/telnyx/conftest.py`), GUI `tests/gui/telnyx.test.mjs`, `telnyx-api.test.mjs` and `telnyx-texts.test.mjs`; Sonos in `tests/sonos/` (its stand-in `FakeSpeakers` is in `tests/sonos/conftest.py`), GUI `tests/gui/sonos.test.mjs`, `sonos-panel.test.mjs` and `sonos-api.test.mjs`; Wi-Fi speakers in `tests/speakers/` (finders get stand-ins and an `httpx.MockTransport`, the service a `FakeFinder`), GUI `tests/gui/wifi-speakers.test.mjs` and `speakers-api.test.mjs`; local speech in `tests/kokoro/` (`test_model.py`: the download through an `httpx.MockTransport`; `test_engine.py`: a fake library object, never `kokoro_onnx`) and `tests/test_speech.py`, GUI `tests/gui/speech.test.mjs` and `speech-settings.test.mjs`; speech on the phone in `tests/phonon/test_files.py` and `tests/test_phone_speech_routes.py`; spoken briefings in `tests/briefing/` (`test_settings.py`, `test_content.py`, `test_service.py`, `test_routes.py`), `tests/sonos/test_announce.py`, `test_clip_server.py` and the announcement cases in `test_devices.py` (the stand-in `FakeSpeakers` in `tests/sonos/conftest.py` gained snapshots and transport states), `say` in `tests/test_speech.py`, the forecast parts in `tests/events/test_morning_weather.py`, GUI `tests/gui/briefings.test.mjs`, `briefings-api.test.mjs`, `briefing-keeper.test.mjs`, `autostart.test.mjs`, `tray.test.mjs` and the hidden start in `managed.test.mjs`; bots beside the vault in `tests/test_bot_merge.py`, `tests/test_bot_sync.py` and `tests/test_bot_prompts.py`, GUI `tests/gui/dev-vault.test.mjs`; the summary model's context in `tests/test_context_fit.py` (not `tests/test_fit.py`, which is the decider's), `tests/test_lmstudio.py`, `tests/test_local_context.py`, `tests/test_summary_context.py`, `tests/test_summary_context_routes.py`, the context step in `tests/test_model_probe.py`, `context_source` in `tests/test_model_providers.py`, the additions in `tests/test_compaction.py` and `tests/test_conversations.py`, GUI `tests/gui/summary-context.test.mjs`; the API's sign-in in `tests/test_auth.py`, `tests/test_auth_routes.py` (every route walked bare), `tests/test_main_token.py`, `tests/test_telemetry.py` and `tests/test_signed_routes.py`, with the shared signing vectors in `tests/fixtures/url_sign_vectors.json`, the signed routes in `tests/fixtures/signed_routes.json` and the suite's credential in `tests/conftest.py` (`TEST_TOKEN`), GUI `tests/gui/url-sign.test.mjs`, `signed-urls.test.mjs`, `signed-routes.test.mjs`, `telemetry-scrub.test.mjs`, `event-stream.test.mjs`, `harness-auth.test.mjs` and the additions in `api.test.mjs`, `harness-process.test.mjs`, `managed-host.test.mjs` and `setup-view.test.mjs`; reaching ZenBot from a phone in `tests/test_phones.py`, `tests/test_phone_routes.py`, `tests/test_hosts.py`, the phone cases in `tests/test_auth.py` and `tests/test_auth_routes.py`, and `tests/tailscale/` (`test_cli.py`, `test_state.py`, `test_service.py`, `test_routes.py`, `test_settings.py`; the stand-in `FakeCli` in `tests/tailscale/fake.py` answers the fixtures in `tests/tailscale/fixtures/`, written to the shape Tailscale's documentation gives; `tests/conftest.py` `_tailscale_inert` makes the CLI a harness builds find no program), GUI `tests/gui/phone.test.mjs` and `phone-api.test.mjs`; retiring discontinued models in `tests/test_retire.py` and `tests/test_model_retire.py` (`tests/conftest.py` `_model_retire_inert` keeps the retirer's loop off the network), GUI `tests/gui/retired-models.test.mjs` |
| `docs/` | Screenshots, OpenGraph images, and the GitHub wiki as a git submodule (`docs/open-zenbot.wiki`) |
| `.github/` | Workflows: `stale.yml`, and `release.yml` (a `v*` tag builds the .deb and the Windows installer and opens a draft release; a manual run only builds them; see `## Installed app`) |
| `.env.example` | Every environment variable with its default; copy to `.env` (git-ignored) |

Run the harness with `uv sync --group dev`, then `uv run python -m src.harness.main`
(`http://127.0.0.1:8765`). Keep secrets in `.env` or the shell environment, never
in a committed file. Run `uv run pytest` for the offline suite and `npm test`
for the GUI tests. See `README.md` for the full start sequence.

## Adding an MCP server that needs a key

MCP servers live in `mcp.json` at the repo root (Claude Desktop shape). The
harness connects them at start (`src/harness/mcp_client.py`), all at once, and `/health` answers only after
that, so a start takes as long as the slowest server (`paddleocr`, about 50 s loading its models), not the sum of
them (`scripts/dev.ps1` and `scripts/dev.sh` wait 330 s by default: `paddleocr`'s own `timeout` is 300 s, which a
first start that downloads it can need). Each server's connection is opened, held and closed by a task of its own
(`McpRegistry._own`): the MCP library's clients must be closed by the task that opened them, so never close one
from another task. That task closes its connection however it ends, a start cancelled part-way included, and a
cancelled `connect` cancels and awaits every one. Two reconnects of one server run one after the other. Tools are
registered once every server has answered, in `mcp.json`'s order (a reconnected server's tools move to the end); the GUI's MCP
servers page (Settings > MCP servers) lists them and asks the user for any keys. **`mcp.json` is
committed: never write a real key, token or password into it**, not even
temporarily. A key that lands there is public in git history and must be
rotated.

1. Pick one variable name per credential: `SERVICE_API_KEY` (or `_TOKEN`,
   `_SECRET`). The suffix matters: only the suffixes listed below are scrubbed
   from stdio children, so a key named `SERVICE_KEY` would reach every stdio
   server from `.env`. Not a name the harness supplies itself (`ZEN_VAULT_ROOT`,
   `ZEN_ALLOWED_FOLDERS`, `ZEN_READ_ONLY_FOLDER_ARGS`): those win over saved keys
   and the environment, and are never asked for.
2. Reference it as `${VAR}` where the server reads it. It may sit inside a
   longer string:
   - stdio server, key via environment: `"env": {"PEXELS_API_KEY": "${PEXELS_API_KEY}"}`.
     Always map it in `env`, even when the name is the same: stdio children
     get a scrubbed environment that drops every `*_API_KEY`, `*_TOKEN`,
     `*_SECRET`, `*_PASSWORD` suffix and every `VAULT_*` prefix plus
     `ZEN_GUI_KEY`, so a key in `.env` alone never reaches the server. Stdio children also start in an
     empty folder the harness makes (`mcp_client.child_cwd`), one per server and removed when that server
     stops, never the harness's own folder, because some servers load a `.env` from their working folder
     (`open-museum-mcp` calls `dotenv.config()`) and would read the harness's `.env` back, or one another
     server left there; keep it so.
   - HTTP server, key via header: `"headers": {"Authorization": "Bearer ${TOOLSMONK_API_KEY}"}`
     or `{"x-api-key": "${EXA_API_KEY}"}`.
   - HTTP server, key in the URL: `"url": "https://host/mcp?key=${SERVICE_API_KEY}"`.
     Prefer a header: with the variable unset the whole URL drops and the
     server fails to connect, rather than connecting keyless. HTTP servers get
     no `env`, so their keys go in `headers` or `url`.
   - Not in `args`. `${VAR}` in args expands, but args are treated as paths,
     so the MCP servers page will not ask for it. If a server only takes its
     key as a CLI flag, say so to the user rather than committing the key.
3. Give the entry a `use` line: the one sentence the decider scores to route
   tasks to it. Add `timeout` (seconds) for slow starters. Example:

   ```json
   "pexels": {
     "command": "uvx",
     "args": ["--with", "mcp<2", "pexels-mcp-server"],
     "env": {"PEXELS_API_KEY": "${PEXELS_API_KEY}"},
     "use": "Free stock photos and videos from Pexels: search, curated, by id."
   }
   ```

4. Document the variable, without a value, in `.env.example` under
   "MCP servers (read by mcp.json)": what it is, where to get one, and what
   happens without it.
5. Restart the harness. `mcp.json` is read at start and again on every
   reconnect of one server (a key save, Recheck, a program path save, an
   Allowed Folders change), but `.env` is read only at start. One broken
   entry (no `command` or `url`, a malformed `requires`) makes the whole file
   fail to load: at start every MCP server is dropped and the error goes to
   the ledger; a later reconnect answers 422.

How the key gets supplied. This is the user's job; don't ask them to paste
keys into chat:

- **MCP servers page** (preferred): every `${VAR}` in a server's `env`,
  `headers` or `url` becomes a password field on its card. A save goes to
  `vault-settings/mcp_keys.json` (owner-only) and reconnects that server at
  once. A saved key wins over `.env` for that server only. API:
  `GET /mcps` (each key's name, its `source` (`saved`, `.env` meaning the
  process environment, or empty) and its last four characters when it has
  eight or more, never the value), `PUT /mcps/{name}/keys` with
  `{"keys": {VAR: value}}` (a blank value keeps the saved key), and
  `DELETE /mcps/{name}/keys/{VAR}`.
- **`.env`** (git-ignored): `VAR=value`, read at harness start. A variable
  already set in the shell wins over the file.

An unset variable drops the header, env entry or arg that names it (in `url`
it drops the whole URL; see above). The
server still connects keyless, so a missing key shows as tools answering
"unauthorized" or "key empty", not as a failed connection. Check
`GET /mcps`: a key with an empty `source` is unset. Tests for this path:
`tests/test_mcp_keys.py`, using the stdio echo fixture in `tests/fixtures/`.

## Folders the files server may reach

The `files` server (`@modelcontextprotocol/server-filesystem@2.3.0`, pinned: `--read-only-dir` first
shipped in 2.3.0, which needs Node 24+, declared in its `requires`) gets the vault, `ZEN_FS_ROOT` when
set, and the folders the user adds on Settings > Allowed Folders (`src/harness/allowed_folders.py`,
stored in `vault-settings/allowed_folders.json`), each **Full Access** or **Read-Only**. The harness hands
them to `mcp.json` as two list variables, each a whole arg on its own (inside a longer arg a list counts
as unset): `${ZEN_ALLOWED_FOLDERS}` (Full Access, one arg per folder) and `${ZEN_READ_ONLY_FOLDER_ARGS}`
(`--read-only-dir <path>` pairs). Read-only flags must come before the `--` that ends the server's
options; the server refuses every write inside a read-only folder, whatever else is allowed. Any server
whose args name either variable is reconnected when the folders change. Only folders that still exist
are handed over (the server will not start on a missing one). Nesting rules are `AllowedFolders.place`:
a Read-Only folder may sit inside a Full Access one (or the vault); a Full Access folder inside a
Read-Only one, a Read-Only folder holding a Full Access one, or a folder inside one of the same access
(Full Access inside the vault or `ZEN_FS_ROOT` too) is refused with the reason. Going the other way, a
new parent with the same access as folders already inside it replaces them, since it covers them. Don't
write user folders into `mcp.json`. Broad folders (a drive root, the home folder or above it, system
folders) are refused by `allowed_folders.check`, and so are the harness's settings, ledger, music, calendar and
models folders, anything inside them, and anything holding them (`private_folders`); keep both rules when adding
other ways in (`allowed_folders.reachable` gives the same readable, writable and private lists).

**Skill folders, read-only.** The harness also hands the files server both skill folders read-only, after the
user's Read-Only folders (`allowed_folders.skill_folders`, passed to `AllowedFolders.server_args` by `mcp_vars`): the
shipped `skills/` (`ZEN_SKILLS`) and `<vault>-skills/` (the owner's recorded skills and SkillTuner's `discovered/`),
which `build_harness` makes at start so it is handed over from the first run. A skill's prompt gives its folder's full
path (`Folder:`), and its steps tell the bot to read its own files there with the files tools: the server refuses every
write inside them, so the read needs no approval and planting a skill that way is walled. `<vault>-skills/` stays in
`private_folders` for everything else: no user folder may be or hold it, the magick and OCR gates and `attach_file`
refuse it, and a `shell` command that names it still opens an approval. The shell check
(`Harness.reach`) sees only the shipped `skills/` as read-only, so a shell read of a shipped skill's files is judged
as a read of a folder bots may read rather than one in no list (on 2026-12-02 the decider answered `reads` no at
0.72, under the 0.8 bar, for `ls -R .../skills/typography/skills` while the folder was in no list, and the read
waited for the owner). A bot the router gives no files tools still reads with the shell: free for shipped skills when
the decider passes it, an approval every time for `<vault>-skills/`. A Full Access folder that holds the repo makes
its `skills/` read-only to the files server, as the shipped folder is read-only at run time anyway. Tests:
`tests/test_allowed_folders.py` (`test_skill_folders_*`, `test_the_files_server_is_started_with_the_skill_folders_read_only`),
`tests/test_write_guard.py` (`test_the_shell_check_sees_the_shipped_skills_read_only_*`), `tests/test_skill_folders.py`.

### What bots can and cannot reach

The `files` server is rooted at the vault, so a bot can read **and write** anything inside it. Keep
nothing there a bot must not see or change. The harness's own folders sit beside the vault instead. The
vault is `ZEN_VAULT` (default `~/.zen-agents/vault`), and the others take its name: `ZEN_VAULT=~/x/notes`
gives `notes-ledger/`, `notes-music/`, `notes-calendar/`, `notes-models/` and `notes-settings/`.

| Folder (default under `~/.zen-agents/`) | Holds | Owned by |
| --- | --- | --- |
| `vault/` | Work docs (`docs/`), `delegated/` (job folders for `delegate`), `uploads/chat/<id>/` (files the user attaches in chat, kept until the message is sent and swept after a day if not; see `### Attaching files in chat`), uploads, browser output (`browser/`), anything bots save; `designs/` (studio designs; each folder also holds `images/` and `.versions/`, whose `before-<n>.<name>` files are the working file as it was before a helper's change) and `design-systems/` (the user's own); `workspace/` (the bots' working folder, unless `ZEN_SHELL_CWD` moves it); `memory/`, `sync.json`, learn logs (`learn_log.json`, `learn_holds.json`) | the vault; bots reach it |
| `vault-ledger/` | Ledger (`ledger.jsonl`), rooms, conversations, `dreams.json` (dreaming progress), `skilltuner.json` (SkillTuner's read marks, needs, day counts, pauses and the source slugs suggested, approved or rejected), `skilltuner-repos/<id>.json` (the skills each GitHub repository lists) | `src/memory/ledger.py` `ledger_path_for` |
| `vault-models/` | `kokoro/`: the Kokoro model (`kokoro-v1.0.onnx`) and voices (`voices-v1.0.bin`), fetched by `POST /speech/local/download`; a `.part` file only while a download runs | `src/vault_settings.py` `models_dir`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches it |
| `vault-skills/` | Skills the owner records in the app; `discovered/<slug>/` holds skills SkillTuner found and the owner approved (written only by `POST /skilltuner/suggestions/{id}/approve`, loaded live by the watcher) | `src/vault_settings.py` `user_skills_dir`, `discovered_skills_dir`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches it. Always loaded at start |
| `vault-bots/` | Every bot the harness loads and saves: the shipped ones copied in and kept up to date at start, and the owner's own; `.shipped/<id>.md` holds each shipped bot as last merged, `.shipped/.synced` marks the first sync done | `src/vault_settings.py` `user_bots_dir`, `src/harness/bot_sync.py`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches it |
| `vault-skilltuner/` | SkillTuner's suggestions waiting for the owner: one folder per suggestion, the converted skill's files and `record.json` | `src/vault_settings.py` `tuner_dir`, `src/skilltuner/suggestions.py`; a private folder (`allowed_folders.private_folders`) |
| `vault-music/` | Music database (`music.db`), the Soundlore atlas, cover images | `src/music/settings.py` `music_dir`; bots never reach it (`allowed_folders.private_folders`) |
| `vault-calendar/` | Calendar database (`calendar.db`: events, calendars, sync state) | `src/events/settings.py` `calendar_dir`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches the file. The `/calendar` routes are another matter: see "Bots and the calendar" under `### The calendar and Google`; also holds `discover.db` (the discovered events, digests, cards and the events added from the pool) and `discover-images/` (card pictures, and pool pictures in `discover-images/pool/`), private like `calendar.db` |
| `vault-settings/` | `providers.json` (providers and their keys), `mcp_keys.json`, `tracing.json`, `harness.json` (model roles), `bot-models.json`, `tools.json` (program paths, image generation and Read aloud), `agents.json` (coding agent switches), `allowed_folders.json`, `routines.json`, `music.json`, `music_keys.json`, `music_state.json`, `calendar.json`, `calendar_keys.json`, `events.json` (event discovery: place, ticked categories, interests, on or off, the FindLocal city and its time zone), `events_keys.json` (the FindLocal key, owner-only), `agentmail.json` (ZenBot's chosen AgentMail inbox: its id and address; no secret), `agentmail_keys.json` (the AgentMail API key, owner-only), `telnyx.json` (the Telnyx sending number; no secret), `telnyx_keys.json` (the Telnyx API key, owner-only), `telnyx_texts.json` (the owner's phone and when to text, written only by the desktop app), `telnyx_texts.sqlite3` (what was texted), `phones.json` (the paired phones: id, name, when paired and last seen, and the SHA-256 of each phone's credential, never the credential; owner-only; a damaged copy goes to `phones.json.bad-<time>`), `tailscale.json` (the HTTPS port ZenBot is served on over Tailscale, `{"https_port": n}`, 8443 when absent; no secret), `sonos.json` (Sonos: on or off, the volume ceiling, the speaker addresses last found; no secret), `wifi_speakers.json` (Wi-Fi speakers: the three switches, the default speaker's key, the speakers each type last found with their addresses; no secret), `dream.json` (dreaming: on or off and the idle minutes), `skilltuner.json` (SkillTuner: on or off, and the GitHub repositories it may read; no secret), `briefings.json` (the spoken briefings: days, times, speakers, volume; no secret), `briefing_state.json` (the slot last claimed, the last run and skip, the last settings save), `briefing_jokes.json` (the jokes already told), `retired_models.json` (the shipped retirements applied, the sightings of models missing from OpenRouter's list, the moves made for the notice; no secret), `magick/policy.xml` | `src/vault_settings.py` `settings_dir` |

A new setting goes in `settings_dir(vault_root) / "<name>.json"`, never under the vault. Secrets and
`allowed_folders.json` (which decides what `files` may reach) must stay out of the vault: a bot that could
write that file could grant itself any folder. The harness moves an older `<vault>/settings/` to
`vault-settings/` at start (`vault_settings.migrate`; a copy already in `vault-settings/` wins, and a
different old copy is left in place and reported). The desktop app reads `tracing.json` from
`vault-settings/` first, then the old place.

### Signing in to the harness API

Every request to the harness API needs a credential: the run's token or a paired phone's credential (see
`### Reaching ZenBot from a phone`) as `Authorization: Bearer <token>`, or, on the few routes a browser fetches by
address (pictures, frames, downloads), a signed URL. Four routes need neither. The harness's
side is `src/harness/auth.py` (`ApiAuth`, `AuthMiddleware`), the page's `src/gui/api.js`, `url-sign.js` and
`event-stream.js`, Electron's `src/electron/harness-auth.cjs`. Design:
`docs/superpowers/specs/2026-11-29-harness-api-auth-design.md` (git-ignored, on the computer the work was done on).
A bot's `shell` (curl), the `browser` server and a delegated agent get no credential, so, as the code behaves (not yet
seen against a real bot: see Unverified below), they can no longer drive the API by calling `127.0.0.1`; what that does
and does not close is in each feature's residual-risk paragraph below.

- **The token.** 32 random bytes as URL-safe base64 (`auth.new_token`, `harness-auth.cjs` `makeToken`), one per harness
  run. Nothing stores it: it lives in memory (`HarnessConfig.api_token`, never read from the environment, kept out of
  reprs; `Harness.auth`, an `ApiAuth` made once in `__post_init__` and kept across a rebind, whose repr hides it) and is
  registered with the exclusion filter, so a ledger write that carries it is masked. It is in no environment variable
  and no command line, so `scrubbed_env()`, stdio MCP servers, `shell` and `delegate` never see it. Who makes it:
  - *The installed app:* Electron's main process makes one at app start (`main.cjs`) and hands it to every harness it
    starts, Try again included, on the child's stdin (`--token-stdin`: one line, then stdin is closed; a broken pipe
    from a child that died at once is swallowed).
  - *Developer mode:* the dev scripts (below).
  - *A harness started by hand* without `--token-stdin`: it makes its own and prints
    `Developer sign-in: http://127.0.0.1:8080/#token=<token>` to stderr (`main.sign_in_line`), a link to the GUI as
    `npm run serve` shows it, not to the harness's port.
- **`--token-stdin`** (`main.read_token`): one line from stdin, a leading U+FEFF dropped, trimmed, at most 200
  characters of `A-Z a-z 0-9 _ -`. No stdin, input that cannot be read as text, an empty line or a malformed one stops
  the start with a sentence that never echoes what was read. On Windows Python may read stdin as cp1252, where a UTF-8
  byte-order mark arrives as `ï»¿` and is refused: anything that writes the token to a harness writes plain ASCII and
  `\n`, no BOM.
- **The ready line** (`main.ready_line`, `make_server`, `serve`). Once uvicorn has bound its socket (it runs the
  lifespan first and binds after it, and exits when the bind fails), the harness prints one line on stdout:
  `openzenbot-ready <proof>`, the proof being `HMAC-SHA256(token, "openzenbot-ready-v1\n<port>")` as base64url
  (`auth.ready_proof`, `harness-auth.cjs` `readyProof`; one shared vector in `tests/test_auth.py` and
  `tests/gui/harness-process.test.mjs`). It reveals nothing of the token, and making it for a port needs the token, so
  nothing the harness starts (an MCP server writing to the stderr it inherits, a probe) can work it out. It is the same
  for every harness of one app run (one token, one port, across Restart and Try again), and once printed it is a known
  string: see Known limits. Every harness prints it, a hand-started or developer one too.
- **The check** (`AuthMiddleware`, pure ASGI, on the whole app, so a new route is covered with no change; added before
  CORS, so CORS wraps it and a 401 or a preflight carries the CORS headers). A request passes with the bearer, the run's
  token or a paired phone's credential (compared in constant time, `ApiAuth.who`), as a `GET` or `HEAD` of a signed
  route with a good signature, or when it is one of the four exempt routes (`EXEMPT`): `GET /health`;
  `GET /calendar/google/callback` (the system browser is sent there by Google; guarded by its single-use `state`);
  `POST /intake/facebook` (the Facebook helper extension, which has no credential, so this route is as open as it
  was); `POST /phones/pair` (a phone has no credential until it pairs; the one-time pairing code in its body is the
  credential, see `### Reaching ZenBot from a phone`). Anything else is 401 with exactly `{"detail":"Sign in required."}`
  (`UNAUTHORIZED`) and `Cache-Control: no-store`, nothing reflected, and no log line of the check's own. Only a
  `lifespan` scope passes unchecked; a `websocket` (none exists today) is closed with code 1008 before accept unless it
  carries the bearer, and any other scope type is not served. A request a paired phone's credential let in is ended
  when that phone is revoked (`_UntilRevoked`).
- **`/health`** answers a bare request `{"ok": true}` only; with the bearer, the full body (provider, scorer, bots,
  sessions, warm-up and the rest). Electron and the dev scripts wait on it bare.
- **Signed URLs** (`ApiAuth.sign`, `signature_ok`; the page's `url-sign.js` `signUrl`; Electron's `harness-auth.cjs`
  `signUrl`). The three must agree byte for byte; `tests/fixtures/url_sign_vectors.json` holds the shared cases. The key
  is `HMAC-SHA256(token, "openzenbot-url-v1")`, so a signature reveals nothing of the token. The message is
  `GET\n<path>\n<resource>\n<exp>`, `<resource>` being `url=<url>&ok=<ok>` on `/media` (the picture's address and its
  consent token) and empty on every other route; the URL gains `exp` (unix seconds) and `sig` (base64url). Nothing else
  in the query is signed: `w`, `preview`, `studio` and `open` are added after signing and change nothing about what the
  signature opens; `design` (on the design page route) is added too and does change which design's page it names, within the one
  conversation (see `### Design studio`). `exp` is the end of the 6-hour window after the current one (`WINDOW_S`, 21,600 s), so a picture's
  URL stays the same for up to 6 hours and lasts 6 to 12; the harness refuses an `exp` that has passed or lies more than
  `MAX_AHEAD_S` (12 hours and a minute) ahead, and refuses a signature on any query that holds a key twice (a `/media`
  signature for one `url` must not let the handler read another). The signed routes (`SIGNED_ROUTES`): `/media`,
  `/conversations/{c}/attachments/{a}`, `/rooms/{r}/attachments/{a}`, `/uploads/{id}`, `/discover/images/{card}`,
  `/discover/events/{id}/image`, `/music/covers/{id}`, `/conversations/{c}/design/export.zip` and `/conversations/{c}/design/{slug}/v/{n}/{page}` (a page of a design's site version, the pane's frame and the PDF and PNG export; the design is a path segment, so the signature names it, and only `studio` rides unsigned in its query); a signature on any
  other route is ignored. The list is kept three times, in `auth.py`, `url-sign.js` and `harness-auth.cjs`;
  `tests/fixtures/signed_routes.json` (one sample path per route and look-alikes that must not be signed) is checked
  against all three (`tests/test_signed_routes.py`, `tests/gui/signed-routes.test.mjs`), so a route added to one list
  only fails a test. Every signature dies with the run's token. The viewer's `?open=` token and the media consent
  `ok` keep their meaning on top. A framed bot-made page that navigates itself to a bare harness URL now gets a 401.
- **No query in a log or an error report.** uvicorn's access log keeps method, path and status and drops the query
  (`main.QueryFreeAccess`, set in the `log_config` handed to uvicorn's `Config` in `main.serve`, since a filter added
  after start is dropped), so `<userData>/logs/harness.log`, which a bot's `shell` can read, holds no live signed URL.
- **Error reports (GlitchTip).** The harness's Sentry sends no local variables (`include_local_variables=False`: every
  ASGI frame holds the request's headers, the bearer among them, and Sentry cuts long values, so a cut-off token could
  pass a mask). `telemetry.scrub_event` (`before_send`, `before_send_transaction`) and `scrub_breadcrumb`
  (`before_breadcrumb`) walk the whole event, every string anywhere in it (exception values, frames, breadcrumbs, the
  request, extra, contexts, spans): each secret registered with the exclusion filter (the run's token, provider keys) and
  each secret pattern it knows is masked (`exclusion.redact`), an `Authorization`, `Proxy-Authorization`, `Cookie` or
  `Set-Cookie` header's value becomes `[filtered]`, and so do the values of `exp`, `sig`, `open` and `ok` after a `?`
  or `&`, each value ending at the next `&` or `#`, whitespace or a quote, so the words after a URL in a message stay. The
  renderer (`src/gui/telemetry.js`) and the Electron main process (`main.cjs`) pass `beforeSend`,
  `beforeSendTransaction` and `beforeBreadcrumb` through a scrubber of their own (`src/gui/telemetry-scrub.js`,
  `src/electron/telemetry-scrub.cjs`, one set of rules): every string in an event, a transaction's spans or a
  breadcrumb (fetch breadcrumbs, fetch and picture-load spans) loses the values of `exp`, `sig`, `open` and `ok`, any
  `#token=` fragment and any `Bearer` value, and the credential headers lose theirs. Tested with a request that raises
  under the bearer through the real middleware stack and a capturing transport (`tests/test_telemetry.py`), and with
  breadcrumbs, a transaction and an event through both page-side scrubbers (`tests/gui/telemetry-scrub.test.mjs`); no
  real GlitchTip has received one.
- **The page** (`api.js`). `harnessToken(win)` takes the token from the Electron bridge (`window.openzenbot.harnessToken`)
  first; else, in a plain browser, from `#token=` in the address, kept in `sessionStorage` (`openzenbot.token`) for that
  tab, any `#token=` being taken out of the address at once, valid or not; else from `sessionStorage`; else a value
  remembered for the page's life. In Electron the page stores nothing. `createApi` sends the bearer on every call and
  sets the signing key (`setSigningKey`) only when it has a token. `fetchUrl(url, init)`, for a full harness URL the page
  holds (an export, a PDF, a picture's status read), sends the bearer only to the harness's own origin; `loadPdf` reads
  through it rather than handing pdf.js the URL. Every builder of a harness URL the browser fetches by itself signs it
  (`api.js` `uploadUrl`, `conversationAttachmentUrl`, `attachmentUrl`, `designZipUrl`; `media.js` `viaHarness`;
  `discover-api.js` `pictureSrc`; `music-api.js` `coverSrc`); `signUrl` never throws and answers a URL it cannot parse
  as it came. The three server-sent streams (a session's events, an import's, a model probe's) are read through fetch
  (`api.js` `stream`, parsed by `event-stream.js` `readEvents`), since `EventSource` cannot send a header: a network
  error is tried once more after 2 s (`STREAM_RETRY_MS`), and an error mid-body opens the stream again from its start,
  as `EventSource` did. The harness's stream routes did not change.
- **Signed out.** Only a 401 whose detail is exactly `Sign in required.` (`SIGN_IN_REQUIRED`) signs the page out: the
  AgentMail and Telnyx routes answer 401 for a key their service refused, and those stay ordinary errors. Signed out,
  that api instance refuses every later call itself, so the polling loops go quiet, and a banner says "ZenBot was
  restarted. Close this window and open it again." in Electron, "Open the sign-in link the harness printed in its
  terminal in this tab, then reload the page." in a browser (`app.jsx` `SIGNED_OUT`): a link that changes only the
  address's fragment does not reload the page, and the reload is what reads the new `#token=`.
- **Electron.** The main process holds the token. The page asks for it once, synchronously, over IPC `harness:token`
  (`ipcMain.on`, `returnValue`; the preload's `harnessToken`), answered only to the app's own `index.html` (`fromApp`);
  `setup.html` and anything else get `''`. The main process's own calls carry the bearer: the arrival poll
  (`/music/status`, `/music/digests`), the idle report (`/dream/idle`), the briefing keeper (`/briefings`), Save…
  (`save-media.cjs`, after its own `allowedUrl` check) and the launch poll. The export window loads a signed page URL
  (`export-design.cjs` `pageUrl`), since a window's load carries no header; it is signed only once the Save dialog
  has closed, so a dialog left open cannot outlive the signature, and a failed export is logged with every address's
  query taken out.
- **The gate** (`harness-auth.cjs` `createGate`, one in `main.cjs`). Every main-process call above but the launch poll
  asks it first, just before it sends (`headers()`, null when shut; the export's `token()`, `''` when shut), and sends
  nothing while it is shut: the arrival poll before each of its two reads, the idle report before each post, the
  briefing keeper before each status read (a shut gate counts as no answer, so a hold lapses at its deadline), Save…
  and the export before their dialog and again after it. Each fails closed when given no gate. In the installed app
  `harness-process.cjs` opens it for our child once that child is established (it printed its ready line and answered
  our token) and closes it when that child exits or as `stop()` begins (Restart, Try again, quit); it is opened for a
  holder, and an old child's late exit cannot close a newer child's gate. So the keeper, which starts before the
  harness, sends nothing until our child is up. In developer mode it opens once the dev script's token is read (that
  script started the harness with it) and stays shut without one. The page's own requests are not behind it: in the
  installed app `index.html` is loaded only once the harness is up, and the window goes back to `setup.html` when it
  stops. Tested with fakes (`harness-process.test.mjs`, the callers' tests, and a check of `main.cjs`'s wiring in
  `shell.test.mjs`), not in a real Electron.
- **Developer mode** (`harness-auth.cjs` `devToken`). Electron reads one line from its stdin, waiting at most 2 s; with
  none, `--zen-token-file=<path>`: a file named `dev-token-<32 hex>` directly in `<vault>-settings/` (the real parent
  folder compared), a regular file and not a link, read and then deleted. Anything else gives no token and leaves the
  file alone, and the window then says "Start ZenBot with scripts/dev.sh or scripts/dev.ps1: the app needs the harness's
  sign-in token." (`NO_TOKEN`); the arrival poll and the idle report do not start. The briefing keeper still starts,
  but with the gate shut it reads nothing and holds nothing.
  - `scripts/dev.ps1` gives the harness the token on stdin (`System.Diagnostics.Process`, ASCII with no BOM: Windows
    PowerShell 5.1 has no `StandardInputEncoding`, so `[Console]::InputEncoding` is set to ASCII only around
    `Process.Start` and put back in a `finally`). Electron's main process receives nothing on `process.stdin` on Windows
    (checked 2026-11-29 from bash and PowerShell), so once `/health` answers the script makes the one-time file in the
    settings folder, closes it to this account (`icacls /inheritance:r /grant:r *<SID>:(R,W,D)`), writes the token and
    runs `npm start -- --zen-token-file=<path>`; a file the app has not deleted is removed in a `finally`. That file is
    the only place the token touches disk. The settings folder is found by the app's own code, run through `node`
    (`Get-SettingsDir`: `env-file.cjs`, Node's `parseEnv`, then `tracing-settings.cjs` `settingsDir`; node writes the
    folder percent-encoded, so a non-ASCII path such as `C:\Users\José` survives the console's code page), since the app
    is what checks the file is directly in it; checked by hand against scratch `.env` files (a double-quoted path with
    a space and a comment, single quotes, an unquoted value with a comment, `export`, a relative path, a commented-out
    line, the shell's `ZEN_VAULT` winning). The harness reads `.env` with python-dotenv, which decodes escapes inside
    double quotes (`"C:\Zen Data\vault"` gives a vertical tab for `\v`) and expands `${VAR}`, where Node's reader does
    neither: write a Windows path in `.env` unquoted or in single quotes so the two agree.
  - `scripts/dev.sh` uses stdin for both: the harness as `< <(printf '%s\n' "$token") &` (a single-process job, so `$!`
    is its process group), the app as `printf '%s\n' "$token" | npm start`. Never `<<<`: bash before 5.1 writes a
    here-string to a temporary file. It has no file fallback.
  - Both print `Developer sign-in: http://127.0.0.1:8080/#token=<token>` once `/health` answers, for a plain browser or
    Playwright against the GUI served by `npm run serve`; the harness must then list that origin
    (`ZEN_GUI_ORIGINS=app://openzenbot,http://127.0.0.1:8080`). The scripts' line and the hand-started harness's are the
    only places the token is printed; in managed mode nothing prints it.
- **A harness already on the port** (managed mode, `harness-process.cjs` `doStart`). The run's token is known only to a
  harness this run spawned, so it is sent to nothing else. Our own child, alive and answering `/health`, is adopted.
  Anything else answering a bare `/health` is a leftover (a harness that outlived a crashed app, a quit and relaunch
  inside the up to 45 s a harness takes to stop, or a `--hidden` start racing either): the app waits up to 60 s,
  polling `/health` once a second, for it to go. If it stays, and `<userData>/harness.json` records this app's port and
  a pid that is alive with the recorded start time (`leftoverIsOurs`), the app stops that pid as it stops its own
  child (`terminate`: TERM to the group, KILL after 45 s; `killTree` on Windows), waits for the port and starts its own. The record is `{pid, started, port}` (never the token), written tmp-then-rename after each spawn
  and removed when that child exits (`managed-host.cjs` `harnessRecord`); `started` is the process's start time as the
  system reports it (`managed-host.cjs` `processStartTime`: field 22 of `/proc/<pid>/stat` on Linux; on Windows
  `Get-Process` `StartTime` in UTC, through `powershell.exe` run by `execFile` with no shell), so a reused pid does not
  match. The app does not tie that pid to whatever answers on the port: it trusts that a live recorded leftover is the
  one answering. A harness the record does not name (a `dev.ps1` or `dev.sh` harness, anything else) is never stopped: the
  setup page says "Another OpenZenBot is already running on port <port>. Quit it and start again." (`reason:
  'foreign'`, plain text) and waits for the owner. With nothing answering, the port-in-use check runs, then the launch.
  The launch poll sends nothing with the bearer until our child has printed its ready line on its own stdout (whole on
  its line; stderr, which what the harness starts shares, does not count, and the line is kept out of the setup page's
  tail). A stray that holds `127.0.0.1:<port>` before our child's bind makes that bind fail, so no line comes; one that
  holds the wildcard `0.0.0.0:<port>` can sit beside ours on Windows, but a connection to `127.0.0.1:<port>` reaches
  the more specific socket, ours. Either way, once the line is read, what the app reaches at `127.0.0.1:<port>` is our
  child. Then it counts only an authorized `GET /bots` answering 200, sent only while our child's exit has not
  been seen (checked again just before the request), and only then opens the gate.
- **Tests** never switch the check off. `tests/conftest.py` makes every harness the suite builds take `TEST_TOKEN` (it
  patches `auth.new_token`) and adds the bearer to every request sent through `httpx.ASGITransport`, unless the request
  carries the extension `zen_bare` (`tests/test_auth_routes.py` walks every route bare). Only that transport is
  covered: a Starlette `TestClient` would get 401s.
- **Known limits.**
  - The page holds the token: a script that ran in the GUI page could read it and use it. The GUI renders bot-written
    Markdown; the page's CSP and the Markdown renderer are the wall there.
  - A program running as the owner that can read another process's memory (a debugger, `/proc/<pid>/mem` where the
    kernel allows it) can read the token. On Linux with Yama `ptrace_scope` 1 (Ubuntu's default) a child cannot attach
    to its parent; on Windows it takes deliberate API calls. Not walled.
  - A bot's `shell` command still runs as the owner's account. It cannot read the token from an environment, a command
    line or a file of the installed app, but in developer mode the token is in the dev terminal (the sign-in line) and
    in anything that terminal's output is saved to, and, until the app deletes it, in `dev.ps1`'s one-time file, which
    that account may read. In managed mode nothing prints or writes it.
  - `POST /intake/facebook` stays open: anything on this computer, and while Tailscale serve is on anything on the
    owner's tailnet, can still post listings into the Facebook pool.
  - `curl` against the installed app works only with a paired phone's credential: nothing tells anyone its run token.
  - A signed URL leaks for up to its window (6 to 12 hours) through browser history or a Referer header, for that one
    resource, with any `w`, `preview`, `studio`, `open` or `design`. Not through the harness's own log.
  - The ready line proves our child bound the port, not that it keeps it. A child that dies after its ready line frees
    the port; until the app has seen its exit (the launch poll checks just before its request, the gate closes on the
    exit event), a process that took the freed port in that moment could receive one request with the bearer.
  - Sharing the port, checked once by hand outside the app (2026-11-29, Windows 11 26200, Python 3.13): asyncio sets
    `SO_REUSEADDR` only on POSIX; a second bind of `127.0.0.1:<port>` by the same account, with or without
    `SO_REUSEADDR`, was refused (WSAEACCES 13 / WSAEADDRINUSE 10048); a wildcard `0.0.0.0:<port>` bind succeeds beside
    ours, but connections to `127.0.0.1:<port>` reach our specific socket. Linux and macOS were not checked.
  - The ready line is the same for a whole app run, and it is in `<userData>/logs/harness.log` (and the dev terminal),
    which a bot's `shell` can read, so the line a restarted child will print is known in advance to that reader.
    Faking it needs a process of the owner's account writing into the new child's stdout pipe while it starts, with a
    stray holding the port; no worse than the same-account memory read above.
  - The leftover check reads the record, not the port: if a different process holds the port while our recorded
    leftover is alive (with its start time), the app stops its own leftover and then reports the port in use.
  - A paired phone's credential is long-lived and has the run token's rights; its limits are under
    `### Reaching ZenBot from a phone`.
  - The sign-in closes the harness's routes and nothing else: the vault is still writable by bots, and the Sonos and
    Wi-Fi speakers' own control ports are still open to anything on the home network.
- **Unverified.**
  - No real Electron window has been looked at with this branch: chats, pictures, the design preview, the live task
    stream, the signed-out banner, the no-token page.
  - The installed app end to end has not run: first-launch setup, adopting our child, replacing a leftover, `foreign`.
  - `scripts/dev.sh` has never run (a syntax check only); whether Electron's main process gets stdin on Linux is
    unchecked, and `dev.sh` has no file fallback.
  - The printed sign-in link loading the GUI against a harness with `ZEN_GUI_ORIGINS=app://openzenbot,http://127.0.0.1:8080`
    has not been tried.
  - No bot's real `shell` or `browser` has been seen refused: the residual-risk paragraphs below say what the code
    refuses, from the tests and the check by hand below.
  - The ready line and the gate have run only in tests (fake children and fake fetches, and `ReadyServer` with
    uvicorn's `startup` replaced): no real harness has printed the line to a real app, and no real Electron has opened
    or closed the gate.
  - Checked by hand once (2026-11-29, Windows, a throwaway vault on a spare port): a harness started with
    `--token-stdin` printed no token, answered 401 bare and 200 with the bearer, and its access lines had no query;
    `dev.ps1`'s harness got the token; an Electron with a separate `--user-data-dir` read and deleted the token file,
    and its calls (`/dream/idle`, `/music/status`, `/briefings`) answered 200.

Rules for contributors: no route without the check, and no app or router mounted outside `AuthMiddleware`; the exempt
list is four routes and `tests/test_auth_routes.py` pins it. The token never goes in a URL, a log line, a ledger entry,
an error message, a trace, a file or an environment variable: only in the `Authorization` header, in memory, on a
harness's stdin, and in the developer sign-in line (and `dev.ps1`'s one-time file, deleted on read). Anything that
writes it to a harness's stdin writes plain ASCII and `\n`, no BOM, and never through a bash here-string. A signature
opens one allow-listed `GET` (or `HEAD`) route for one path (on `/media`, one `url` and `ok`) until it expires; keep
`auth.py`, `url-sign.js` and `harness-auth.cjs` in step, and the vectors with them. No switch, variable or config value
that turns the check off; tests supply the credential centrally (`tests/conftest.py`). Only the middleware's exact
`Sign in required.` 401 signs the page out. The managed app sends its token only to its own live child, and only after
that child has printed its ready line; it stops only a leftover whose pid `harness.json` records, alive with the
recorded start time, for this app's port. Every main-process call to the harness (bearer or signed URL) asks the one
gate just before it sends and fails closed without it; never capture headers or the token up front. The ready line
carries the proof, never the token; keep `auth.ready_proof` and `readyProof` in step with their shared vector. Never put the query
back into the access log. Keep error reports scrubbed on all three sides: the harness sends no local variables and
masks registered secrets, credential headers and `exp`, `sig`, `open` and `ok` everywhere in an event; the renderer
and the main process mask the same fields, `#token=` and bearers. Only `lifespan` passes the middleware unchecked; a
websocket needs the bearer. Keep the three signed-route lists equal to `tests/fixtures/signed_routes.json`. Tests:
`tests/test_auth.py`, `tests/test_auth_routes.py`, `tests/test_main_token.py`, `tests/test_telemetry.py`,
`tests/test_signed_routes.py`, `tests/fixtures/url_sign_vectors.json`, `tests/fixtures/signed_routes.json`; GUI
`tests/gui/url-sign.test.mjs`, `signed-urls.test.mjs`, `signed-routes.test.mjs`, `telemetry-scrub.test.mjs`,
`telemetry.test.mjs`, `event-stream.test.mjs`, `harness-auth.test.mjs`, `api.test.mjs`, `harness-process.test.mjs` (the
ready line and the gate), `managed-host.test.mjs`, `setup-view.test.mjs`, the gate's wiring in `shell.test.mjs`, and the
main-process callers in `arrival.test.mjs`, `idle-report.test.mjs`, `briefing-keeper.test.mjs`, `save-media.test.mjs`
and `export-design.test.mjs`.

### Reaching ZenBot from a phone

A paired phone can reach ZenBot over the owner's tailnet: `tailscale serve` publishes
`https://<machine>.<tailnet>.ts.net:<https port>/` (the owner's port, 8443 by default, so ZenBot sits beside other
serve handlers on 443; the bare name when the port is 443) and forwards it to `http://127.0.0.1:<port>`, and the harness keeps listening on `127.0.0.1` only. This piece is the
computer's side and API only: the harness serves no page to a phone, no phone app exists, and the check is
`GET /health` in a phone's browser (which answers `{"ok": true}` bare) and `curl` over the tailnet for pairing and an
authorized route. A phone signs in with a long-lived credential of its own, given once at pairing, which the owner can
take back. It has the desktop's rights, Settings that control the computer included: no per-route rights, no scoped
or read-only credential (the owner's decision; the design studio is left out of a future phone app only for its
screen size). What lives only in the desktop app's own process stays out of a phone's reach: where Telnyx texts go,
Save…, PDF and PNG export, the idle report dreaming depends on, and Browse your vault. Design:
`docs/superpowers/specs/2026-11-29-tailscale-phone-pairing-design.md` (git-ignored, on the computer the work was done
on). **No `tailscale` command has run against a real Tailscale and no phone has paired**: everything below has run
only in tests, against a fake CLI (see Unverified).

- **Where things live.** `vault-settings/phones.json` (`PhoneStore`, `src/harness/phones.py`): `{"phones": [...]}`,
  each phone `{id (16 random hex), name, paired_at, last_seen_at (null until first written), hash}`, times as
  `YYYY-MM-DDTHH:MM:SSZ` in UTC, written tmp-then-replace with mode `0o600`. `hash` is the SHA-256 (hex) of the
  credential; the credential itself is never stored. The live pairing code is in memory only (`Pairing`). Tailscale's
  state is never stored: it is read from Tailscale each time (`src/tailscale/`). `Harness.phones`, `Harness.pairing`
  and `Harness.tailscale` are made once in `__post_init__` and kept across a rebind, and `Harness.auth.phones` is the
  same store, so a paired phone stays signed in across a provider or model save.
- **Tailscale on this computer** (`src/tailscale/cli.py` `TailscaleCli`, the only code that runs the program). The
  program is found at each call (`find_binary`): in an absolute folder on PATH (`_on_path`; never the working folder,
  neither as a relative entry nor as an absolute one that resolves to it (`realpath`, `normcase`), and not
  `shutil.which`, which on Windows looks in the working folder first even when given a path, unless
  `NoDefaultCurrentDirectoryInExePath` is set), else the first of the usual install places that holds it
  (`cli.candidates()`: `%ProgramW6432%` and `%ProgramFiles%` `\Tailscale\tailscale.exe` on Windows;
  `/usr/bin/tailscale`, `/usr/sbin/tailscale`, `/usr/local/bin/tailscale`, `/opt/homebrew/bin/tailscale` elsewhere).
  It is not a Programs setting: `tool_paths.PROGRAMS` has no `tailscale`, so Settings > Programs offers no path.
  Each call runs from an argument array, no shell, stdin closed, output read as UTF-8 with bad bytes replaced, with a
  10 s timeout (`TIMEOUT_S`; `CREATE_NO_WINDOW` on Windows). Four commands, nothing else: `tailscale status --json`,
  `tailscale serve status --json`, `tailscale serve --bg --https=<https port> http://127.0.0.1:<port>` (on) and
  `tailscale serve --https=<https port> off` (off). A failure is `TailscaleError(kind)`: `missing` (no program, or an
  `OSError` starting it), `not_allowed` (a non-zero exit whose stderr says `access denied`, `permission`, `operator`
  or `administrator`, any case: `DENIED`), `timeout`, `failed` (any other non-zero exit, or any other exception) or
  `unreadable` (not a JSON object). No error carries the program's output.
- **The states** (`src/tailscale/state.py` `read`; the first that applies wins; each with its sentence, `SENTENCES`, and
  a `fix` where one helps):
  - `missing`: "Tailscale is not installed on this computer." Fix: `https://tailscale.com/download`.
  - `not_allowed`: "Tailscale did not let ZenBot change what it serves." Fix on Linux: the command
    `sudo tailscale set --operator=$USER`, for the owner to copy and run; on Windows none yet (filled in from the
    check by hand).
  - `unknown`: "Tailscale answered in a way ZenBot does not understand." Any other CLI error, an answer not in the
    expected shape, or a `Self.DNSName` that (trailing dot removed, lower-cased) is not a name ending `.ts.net` made of
    `a-z 0-9 -` labels, or a `Web`, `TCP`, `AllowFunnel` or `Foreground` in `serve status` that is present (not null)
    but not a map, or a `Foreground` session that is not a map or holds such a part. `Services` is not read. A newer
    CLI that changes the shapes lands here, never on `on`.
  - `stopped`: "Tailscale is not running or not signed in. Open Tailscale and sign in." (`BackendState` not
    `Running`).
  - `no_https`: "Turn on MagicDNS and HTTPS certificates for your tailnet." (`CurrentTailnet.MagicDNSEnabled` false
    or `CertDomains` empty or null). Fix: `https://login.tailscale.com/admin/dns`.
  - `funnel`: "ZenBot is open to the internet through Tailscale Funnel. Turn Funnel off for this computer." Any
    `AllowFunnel` value that is truthy (not only `true`) for a `<this machine's name>:<port>` key, on any port,
    whatever serves that port, at the top level or in any session of the `Foreground` map (each a serve config of its
    own, as `tailscale serve` or `funnel` without `--bg` makes). Fix: the command
    `tailscale funnel --https=<port> off` for the lowest such port. The harness never runs `funnel`, on or off.
  - `on`: "ZenBot can be reached from your tailnet." The HTTPS port of this machine's name is ZenBot's handler
    (`ours`: `Web["<name>:<https port>"].Handlers` is exactly `{"/": {"Proxy": "http://127.0.0.1:<this harness's
    port>"}}`). Its address is `https://<name>:<https port>/`, or `https://<name>/` when the port is 443. A handler
    on any other port (another server's on 443) is no concern.
  - `taken`: "Tailscale already serves something on port <https port> of this computer. Pick another port for
    ZenBot, or remove it." (the top-level `TCP` has the HTTPS port or `Web` has `<name>:<https port>`, not ZenBot's;
    or a `Foreground` session, from a serve run without `--bg`, has them with a handler that is not exactly ZenBot's). A
    foreground handler is never ZenBot's own: `ours` reads the top level only, so a foreground session holding exactly
    ZenBot's handler is neither `on` nor `taken`, and ZenBot's own top-level handler stays `on` beside a foreground
    one. Funnel still wins over `taken`. A harness on another port (a developer's) sees the installed app's handler as
    `taken`, and the other way round.
  - `off`: "ZenBot is not reachable from your tailnet."
- **The read and the switch** (`src/tailscale/service.py` `TailscaleService`). Every CLI call runs in a worker thread
  under one lock. The state is read in the `lifespan` at start and every 60 s (`interval_s`) until shutdown; the loop
  outlives any exception (logged by class name). It starts as `missing` until the first read. `PUT /tailscale/serve`
  (`set_serve`) reads fresh first, then: on only from `off`, and never while ZenBot's exact handler sits on another port
  (`state.zen_ports`; one whose adoption could not be saved), so no second handler is made; off from `on`, or from `funnel` only when the handler
  on the HTTPS port is exactly ZenBot's (Funnel may sit on someone else's setup). Anything else is refused with no change
  (`ServeRefused`), and a `taken` setup is never touched. After a switch the state is read again. When the state
  changes and is not `on`, the live pairing code is voided (`Harness._tailscale_changed`). Tailscale keeps the serve
  setup itself across restarts; while ZenBot is not running the address answers Tailscale's own error.
  Every good read that finds ZenBot's exact handler alone on a port other than the saved one (a top-level handler only;
  one on the saved port is never adopted again) (served on 443 before
  the port setting existed, say) takes that port as the setting (saved, ledger `port` with `adopted: true`), so the
  harness never strands its own handler; two such handlers on other ports are left alone and the port cannot change
  until one is removed. A save that fails leaves the setting as it was.
- **The host check** (`src/harness/hosts.py` `HostCheck`, pure ASGI, added last so it is outermost, in place of
  Starlette's `TrustedHostMiddleware`). It is the wall against DNS rebinding: the allowed names are `ZEN_HOST`,
  `127.0.0.1`, `localhost` and, only while the last good read's state is `on`, this machine's tailnet name
  on the HTTPS port (`TailscaleService.allowed_names`: `<name>:<https port>`, and the bare name too when the port is
  443), read on every request. The `Host` header is lower-cased and compared exactly; a local name loses a trailing
  `:<digits>`, a name ending `.ts.net` keeps its port, so the same name on any other port (another server's, 443
  included) is refused. No wildcard: `*.ts.net` is not allowed. A refused http request gets
  400 `Invalid host header`, a websocket is closed with 1008 before accept, `lifespan` passes, and any other scope
  type is not served. A read in `on` admits the name it gives (and only that one); any good read in another state
  (`off`, `taken`, `no_https`, `stopped`, `funnel`) takes it out at once; a failed read (`missing`, `not_allowed`,
  `unknown`: a timeout, a failed or refused call, an answer not understood) keeps the last decision. While it is out
  every request through the address gets the 400, the tailnet's too. CORS does not
  change: `curl` and a native app send no `Origin`.
- **Phone credentials.** `ozp_` (`phones.PREFIX`, `auth.PHONE_PREFIX`) plus 32 random bytes as URL-safe base64, made at
  pairing, registered with the exclusion filter, and shown once, in the pairing answer. `ApiAuth.who` reads the
  bearer: it is compared with the run token first, in constant time, whatever it starts with; only when that fails
  and it starts `ozp_` does it go to the phone store (`PhoneStore.match`: the SHA-256 compared with every stored hash
  in constant time). So a request passes the check with the run token or a paired phone's credential, and a websocket
  likewise, and a run token handed over on stdin that happens to start `ozp_` still signs in as the run.
  `auth.new_token()` still draws again any run token it makes that starts `ozp_`. A phone that is revoked, expired, or unknown, or any phone while the store is read-only, is 401
  `Sign in required.`, from its very next request. A request through serve arrives from `127.0.0.1` like a local one,
  so the harness tells a phone only by its credential; Tailscale's identity headers are not read (anything on this
  computer could send them). A phone sends the bearer and needs no signed URL: every signed route accepts the bearer.
  At most 10 phones (`MAX_PHONES`; an eleventh is 409 "At most 10 phones. Revoke one first."). A name, given by the
  phone at pairing, has control and format characters (U+2028 and U+2029 too) removed and is trimmed; it must then
  be 1 to 60 characters (422 "A phone's name must be 1 to 60 characters."), and is shown as plain text.
- **Last seen and expiry.** Each accepted phone request sets that phone's last-seen time in memory. A minute's upkeep in
  the `lifespan` (`keep_phones`, every 60 s, running `Harness.phone_upkeep`: the expiry, then `PhoneStore.flush`)
  writes the file whenever an earlier write failed (the store is dirty), else when a last-seen time was never written
  or is at least 10 minutes (`SEEN_WRITE_S`) newer than what the file holds; shutdown writes it whatever its age. A
  flush that fails leaves the store dirty and is tried again the next minute. A phone whose last-seen
  time (or pairing time, if never seen) is more than 90 days old (`UNUSED_DAYS`) is refused by the check, and the
  upkeep removes it with a ledger `expired` entry; it must pair again. Any accepted request starts the 90 days again.
  `GET /phones` gives each phone's `expires_at`.
- **Revoke.** `DELETE /phones/{id}` and `POST /phones/revoke-all` (which also voids a live code) take effect on the
  very next request. A phone may revoke itself or another; a phone that revokes itself gets 401 `Sign in required.`
  on that request (the revoke happened). A revoke whose file write fails still holds in memory (the phone is signed
  out at once, and the ledger records `revoked`); the store is left dirty, so the next upkeep writes the file, and
  the route answers 500 "The phone is signed out, but the list of phones could not be saved. ZenBot will keep trying
  to save it." (`REVOKE_UNSAVED`, `no-store`), the same for revoke-all. An expiry whose write fails just leaves the
  store dirty. For a request a phone's credential let in, `AuthMiddleware` serves the app
  through `_UntilRevoked`, which watches that phone (`PhoneStore.watch`): once it is revoked or expired, receive
  answers a disconnect and send drops what the app sends; a response under way is ended with one empty last body, one
  not yet started is answered with the 401, and a websocket is closed with 1008. Under ASGI spec 2.3, which uvicorn
  announces, Starlette's disconnect listener then cancels a streaming body's generator at once, so a revoked phone's
  open stream ends at once. Requests under the run token are never watched. The desktop's run token is not in the
  list: nothing stores it, and restarting ZenBot ends it (the section says so).
- **Damaged file.** A `phones.json` that cannot be read whole (bad JSON, a malformed entry, or a read that fails, a
  permission refused included; only a missing file is an empty store) is copied to `phones.json.bad-<unix seconds>`
  (`_keep_copy`: created new with `O_EXCL` and mode `0o600` before any byte is written, never over an existing copy;
  the original is only read; best effort) and the store goes read-only: no phone signs in, nothing is written over the file,
  and `GET /phones` carries `error`, "The list of paired phones could not be read. No phone can sign in until it is
  fixed." (`DAMAGED`). Making a code and pairing are 409 with that sentence; a revoke there is 404. At start the
  harness writes one ledger entry, kind `phones` event `read_only`, with no path and no contents.
- **Pairing** (`Pairing`, `src/harness/phone_routes.py`). One live code at a time: `secrets.token_urlsafe(32)`, in
  memory only, registered with the exclusion filter, valid 10 minutes (`CODE_TTL_S`, 600 s), single use; a new code
  voids the old. A wrong code counts against the live code, and after 5 wrong tries (`MAX_WRONG`) it is void and
  `GET /phones` says `voided: true`. `POST /phones/pair` checks, in order: serve is on, then that the store is not
  read-only, the name and the list's room (`PhoneStore.ready_to_pair`), so those refusals (422, 409) leave the code live
  and count no try, then the code (`Pairing.try_code`), then pairs, with no `await` anywhere between, so one code
  pairs once and the checks still hold when it is taken. Only a failed write after the code matched spends it. Every
  code refusal (no live code, a wrong or spent or expired code, serve not on) is 401 "That pairing code is not valid.
  Make a new one in Settings." (`BAD_CODE`): never `Sign in required.`, so it never signs a page out, and it says
  nothing more of why. The route reads only its own body, and reads it before any of these checks. A `/phones` ledger
  write that fails is logged by class name and never fails the route: a phone just paired still gets its credential
  (the phone is saved), and a revoke has already taken effect.
- **Routes.**
  - `/phones` (`phones_router`; every answer `Cache-Control: no-store`; none carries a hash, and only the pairing
    answer a credential): `GET ""` answers `phones` (each `id`, `name`, `paired_at`, `last_seen_at`, `expires_at`, and
    `you: true` on the caller's own entry when the caller is a phone), `pairing` (`live`, `expires_at`, `wrong`,
    `voided`; never the code) and `error`. `POST /pairing` (`NothingIn`) answers `{code, expires_at, address}`, 409
    "Turn on Reach ZenBot from your phone first." unless the state is `on`, 409 `DAMAGED` while read-only.
    `DELETE /pairing` voids the code (204). `POST /pair` `{code, name}` (the fourth exempt route; its body is read by
    `pair_body`, not a model, since FastAPI's own 422 echoes the body, the code with it: a body that is not a JSON
    object, or a `code` or `name` that is not a string of 1 to 200 characters, is 422 "Send a pairing code and a
    name." (`BAD_BODY`, `no-store`), never echoing what was sent) answers `{id, name, credential}` once, 422 for the name, 409 for the eleventh phone or a
    read-only store (each before the code is tried), 500 "The phone could not be saved." when the file cannot be
    written (the phone is not added). `POST /revoke-all` (`NothingIn`) answers `{revoked: n}`. `DELETE /{id}` answers
    204, 404 "No such phone.". Either revoke answers 500 `REVOKE_UNSAVED` when the write failed (the revoke holds).
  - `/tailscale` (`tailscale_router`): `GET /status` answers `{state, address, sentence, fix, name, port}`
    (`address` only when `on`; `name` the machine's tailnet name or empty; `port` the HTTPS port; never a path or the
    program's output) from the last read, or a fresh one with `?fresh=1`. `PUT /serve` `{on}` (a strict boolean, else 422) answers the state after the
    switch; a switch the state does not allow is 409 with the state's sentence; a switch the program refused or failed
    answers 200 with the state that failure gives (`not_allowed`, `unknown`, `missing`). `PUT /port` `{port}` (read
    by hand, `src/tailscale/settings.py` `check_port`: a whole number 1 to 65535, else 422 "Pick a port from 1 to
    65535.", the body never echoed) reads fresh, refuses with 409 "Turn off Reach ZenBot from your phone first."
    while ZenBot's exact handler is on any port (`state.zen_ports`; `PortBusy`), and with 409 "ZenBot could not read
    Tailscale just now. Try again." when the read failed or was not understood (`unknown`, `not_allowed`; `missing` is
    allowed: nothing can be served), so its handler is never left on an old port, saves `tailscale.json` (500 "The port could not be saved." when it cannot be written; the old port
    stays) and answers the state read again on the new port (so `taken` shows at once). The same port writes nothing.
  - Every POST takes a required JSON body (`NothingIn` where it needs nothing), and so do the PUTs.
- **The Settings section** (Settings > Phone, `PhoneSettings.jsx`, decisions in `phone.js`, through `phone-api.js`
  `api.phones`; the `phone` panel and the `Reach ZenBot from your phone` section in `settings-index.js`, its tile
  icon in `SettingsHome.jsx`). The state's sentence and its fix (a link when it is an `https://` address, else the
  command with Copy); the switch "Reach ZenBot from your phone", offered in `off`, `on` and `funnel` (`canSwitch`;
  the harness refuses what it cannot do, with a sentence) and shown on in `on` and `funnel` (`switchedOn`), so in
  `funnel` a click switches serve off; a Port field with Save port (`canChangePort`: off in `on` and `funnel`, where its hint is the 409 sentence; the
  typed port checked by `portProblem`); the address when on; "Any device signed in to your tailnet
  can reach this address. It still needs a paired phone's sign-in." (`SECTION_NOTE`). While on, "Pair a phone": Make
  a pairing code, then a QR code of `openzenbot-pair:v1?host=<name>&code=<code>` (`pairLink`; `host` is
  `<name>:<port>` URL-encoded when the port is not 443, `pairHost`; a scheme the future app
  will register; drawn from `qrcode-generator` 2.0.4, MIT, on the page), the code as text, a `curl` line as
  selectable text with no Copy button (`curlLine`; the code reaches the clipboard only if the owner copies it by
  hand), the time left ("9:58 left", `countdown`) and Cancel this code; an expired code says so, and a code
  voided by wrong tries says "The last code was cancelled after too many wrong tries.". "Paired phones": each name
  (plain text, "(this device)" on the caller's own), "Signs out if unused after <date>" (`expiresLine`), Revoke after
  "Sign out <name>?", then "Sign out all phones" after "Sign out all phones?". Last: "The desktop app's own sign-in
  ends when ZenBot quits: restart ZenBot to end it." (`DESKTOP_LINE`). It reads `/tailscale/status` and `/phones`
  when opened, then every 3 s while a code is live and every 30 s otherwise (`pollMs`; the next read is armed after
  each read, failed or not, and only the newest read is applied, `createLatest`); leaving the section voids a code it
  made, and a code whose answer arrives after the section has gone is voided at once. Make and Cancel go through
  `phone.js` `createCodeActions`, one at a time: Make stays busy until its code is shown, so a second click starts
  nothing and a late answer cannot replace a newer code, and a failed Make can be tried again; Cancel takes the code
  off screen only once the harness has voided it, and on a failure the code and its Cancel stay, with the error. It stores no code or credential in `localStorage` or `sessionStorage`.
- **Ledger.** Kind `phones`: `code_made`, `pair_refused` (written only for a wrong try a live code counted, so at
  most five a code; it carries only `reason`: `wrong`, or `voided` on the fifth, the try that voids the code; no
  entry when no code is live, it is expired, spent or voided, for a malformed body (422), while serve is not on, or
  for a bad name, a full list or a read-only store, which are refused before the code is tried), `paired` (id),
  `revoked` (id; one per phone for revoke-all, also when the write failed), `expired` (id) and `read_only` (at start,
  when `phones.json` could not be read; nothing else). Kind `tailscale`: `serve` (`on` true or false, `ok`, `error`: empty, `refused` with the `state`, or the CLI's
  error kind) and `port` (the new port number; `adopted: true` when a read took the port of ZenBot's own handler). Never a name, a code, a credential, a hash, an address or the program's output. A read writes no entry.
- **Logs and error reports.** `src/tailscale/` and `phones.py` log an exception's class name only. The access log
  keeps no query and never a body; the harness's Sentry sends no request bodies (`max_request_body_size="never"`) and
  no local variables, and masks every secret registered with the exclusion filter, the codes and credentials included.
  No test sends an error report from these routes.
- **Packaging.** `src/tailscale` is in `electron-builder.yml` `extraResources`; `qrcode-generator` is in `package.json`.
- **Known limits.**
  - Anyone on the owner's tailnet (shared devices, invited users, as Tailscale's access rules allow) can reach the
    served address; without a credential they get 401 on every route but the four exempt ones. A shared tailnet widens
    who can try `POST /intake/facebook` and `POST /phones/pair`.
  - `POST /phones/pair` is also open to anything on this computer at `127.0.0.1`, a bot's `shell` included. None has a
    code unless it can read the Settings page while a code is live; one that could
    would pair a "phone" and hold a credential, the same exposure as the run token in the page. The new phone shows in
    the list at once with Revoke, and the ledger records the pairing.
  - A stolen, unlocked phone with its credential has the desktop's rights until revoked, `shell` approvals included.
    The phone side (keeping the credential in secure storage, a lock) is not built.
  - A pair whose file write fails after its code matched has spent the code: make a new one.
  - Because the name, the list's room and the store are checked before the code, anyone who can reach
    `POST /phones/pair` while serve is on learns, without a code, whether the list is full or the file is damaged.
  - A revoke or an expiry whose file write fails holds in memory and is written by a later upkeep; if ZenBot stops
    before any write works (the shutdown flush fails too), that phone signs in again after a restart.
  - The `curl` line has no Copy button, so the code reaches the clipboard only if copied by hand; the code is still
    on screen, as text and in the QR code, while it is live.
  - Funnel turned on behind ZenBot's back goes unseen until the next read, up to 60 s (longer while reads fail: a
    failed read keeps the last decision), and the pairing routes go by the last read too. Until then the address
    still answers: the four exempt routes (`GET /health`, the calendar callback, `POST /intake/facebook`,
    `POST /phones/pair`) without a credential, everything else only with one.
  - A revoke that ends a phone's response under way sends one empty last body (ASGI has no abort). When that
    response declared a `Content-Length` and was cut short (a download), uvicorn logs "Exception in ASGI
    application" with a traceback in the harness log, and with GlitchTip on it may send one error report, scrubbed
    as every report is. One per cut download; the behaviour is kept.
  - `not_allowed` is told from stderr's English words; a message worded otherwise reads as `failed`, shown as
    `unknown`. On Windows `not_allowed` has no fix text until the check by hand.
  - Tailscale is found only on PATH or in its usual install places; no path can be saved for it.
  - A clock set far ahead expires phones early (fails closed). The served address follows the machine's Tailscale
    name: a machine renamed mid-run is admitted under its new name from the next `on` read (the old one is dropped),
    so a paired phone must be told the new address.
  - A server announcing ASGI spec 2.4 or later would end a revoked phone's stream only at the stream's next message.
  - A paired phone keeps the address it paired with: after a port change it can no longer reach ZenBot and must pair
    again.
  - A `Foreground` session (a serve run without `--bg`) holding exactly ZenBot's handler does not stop a port change:
    ZenBot did not make it and cannot switch it off, and once the port moves the host check refuses that name and port.
- **Unverified.**
  - No `tailscale` command has run against a real Tailscale, on Windows or Linux: the command shapes and JSON fields
    (`BackendState`, `Self.DNSName`, `CurrentTailnet.MagicDNSEnabled`, `CertDomains`, `Web`, `TCP`, `AllowFunnel`,
    the `Handlers` shape) are from Tailscale's documentation, and the fixtures in `tests/tailscale/fixtures/` are
    written to that shape, not recorded. Not checked: whether a standard Windows user can run `tailscale serve`
    without admin, what Linux answers without operator rights, and how funnel shows in `serve status --json`.
  - No phone has paired, reached `https://<machine>.<tailnet>.ts.net/health`, or called an authorized route.
  - The host check and the drop of the name under Funnel assume `tailscale serve` passes the client's `Host` header
    through unchanged (`<name>:<https port>`; bare or with `:443` when the port is 443). Serving on a port other than
    443 has never run against a real Tailscale.
  - `tailscale serve --bg` on a tailnet where Serve is not enabled may print a link to enable it and wait; that would
    end at the 10 s timeout as `unknown`, with no fix shown.
  - The `curl` line's single-quoted JSON works in a POSIX shell, not in Windows PowerShell 5.1.
  - How a `Foreground` session and a non-boolean `AllowFunnel` value look in a real `serve status --json`.
  - The Settings section has not been seen on screen: only `npm test` and the build have run it, and
    `PhoneSettings.jsx` has no unit tests (its decisions and the code actions in `phone.js` do).

Rules for contributors: only `src/tailscale/cli.py` runs `tailscale`, from an argument array with no shell, and only the
four commands above; never `funnel`, never `sudo`, never an admin prompt. Never change a serve setup ZenBot did not
make: switch off only a handler on ZenBot's HTTPS port that is exactly ZenBot's, and change that port only while its
handler is off. An answer ZenBot cannot read is `unknown`, never `on`.
The harness's own bind stays `127.0.0.1`. No wildcard in the host check, and a name seen under Funnel is not served.
Store only a credential's SHA-256, never the credential or a code; neither goes in a log line, a ledger entry, an
error, a trace, a file or a URL the harness writes. A revoke takes effect on the next request and ends a phone's open
responses; keep `_UntilRevoked` on every request a phone's credential lets in. `POST /phones/pair` is the fourth and
last exempt route; its refusal is never `Sign in required.`. Never save over a `phones.json` that could not be read.
Keep `phones.json` in `vault-settings/`. Every `/phones` POST and the `/tailscale` PUT take a required JSON body.
Tests never run the real `tailscale`: `tests/conftest.py` `_tailscale_inert` makes the CLI a harness builds find no
program, and `tests/tailscale/` passes `FakeCli` (`tests/tailscale/fake.py`). Tests: `tests/test_phones.py`,
`tests/test_phone_routes.py`, `tests/test_hosts.py`, the phone cases in `tests/test_auth.py` and
`tests/test_auth_routes.py`, `tests/tailscale/` (`test_cli.py`, `test_state.py`, `test_service.py`, `test_routes.py`, `test_settings.py`);
GUI `tests/gui/phone.test.mjs`, `phone-api.test.mjs` and `settings-index.test.mjs`.

### Bot prompts beside the vault

The harness loads and saves bots only in `<vault>-bots/` (`HarnessConfig.bots_write_dir`, `user_bots_dir`), in the
installed app and in dev alike; the shipped `bot-prompts/` (`ZEN_BOT_PROMPTS`) is only the source. At every start
`build_harness` runs `src/harness/bot_sync.py` `sync` before it loads the bots, so a release's changes reach the
owner's copies without losing their edits or the skills SkillTuner attached. Design:
`docs/superpowers/specs/2026-12-05-installed-bot-prompts-design.md` (git-ignored, on the computer the work was done on).

- **The base.** `<vault>-bots/.shipped/<id>.md` is the shipped file as last merged. A shipped bot with no copy and no
  base is copied in (`copied`). A shipped file equal to its base changes nothing, so a start with no release writes no
  file. Otherwise the three are merged (`src/harness/bot_merge.py` `merge_prompt`): `role` and `instructions` line by
  line (a diff3 on `difflib`: what one side changed comes from that side; where both changed the same lines the
  owner's lines are kept and the bot is `clashed`, reported once, the base then moving to the release like any merge;
  no conflict marker is ever written); `skills`, `always_skills` and `mcps` as sets (what the release added is added, what it dropped
  is dropped, the owner's own additions and removals stand; shipped order, then the owner's additions; when any side's
  `skills` is unlisted, `None`, the owner's value if they changed it; unlisted `mcps` count as none); `name` the owner's if they changed it; `studio`,
  `places`, `closed`, `narrates`, `tunes_skills` always the shipped file's. A merge that would not load (`parse`
  refuses it) writes nothing (`invalid`) and is tried again next start; when the release changes those flags, the
  shipped bot is loaded in place of the copy until then (`fallback`), and so it is when the copy could not be written,
  so a restriction a release adds always holds.
- **Cases.** Until `.shipped/.synced` exists (written once every shipped bot has a base) a copy of a shipped id with no
  base is the owner's edit of that bot, the current shipped file standing in for the base; after it, such a copy is the
  owner's own bot under an id a release has just taken, left alone and the shipped one not installed (`skipped`). A
  base whose shipped file is gone: an unedited copy is removed (`removed`), an edited one stays as the owner's own
  (`kept`), the base goes. A base with no copy (the owner deleted it) is not put back. A shipped folder that is missing
  or holds no bot changes nothing (`source_missing`). A file that cannot be read or written is `failed`; a shipped bot
  whose copy is missing or unreadable as a result is loaded from the shipped file for that run (`fallback`). A shipped
  file that does not parse is `failed`, never read as removed. A base that cannot be read is treated as on a first
  sync: the copy is the owner's edit of that release and is merged with it (so it takes the release's flags), and a
  copy the owner deleted stays deleted.
- **Saving** (`api._persist`, every create, edit and fit confirm): writes `<vault>-bots/<id>.md`; a new bot never takes
  a shipped id; skill refs in the file the catalog could not load are kept, since the app never shows them (not on a
  `narrates` or `tunes_skills` bot, which may list none). Saving a bot the shipped file stood in for (the file does not
  parse, or its flags are not the loaded bot's) first moves the file to `<id>.md.replaced-<unix seconds>`, never
  loaded, so the owner's text is not lost (ledger kind `bots`, event `replaced`).
- **Reporting.** Ledger kind `bots`, event `sync`, once per start that changed or reported anything: each outcome's ids
  and count (`copied`, `merged`, `clashed`, `removed`, `kept`, `skipped`, `invalid`, `failed`, with `n_<outcome>`) and
  `source_missing`; never prompt text. stderr names each clashed, invalid, failed and skipped id; a `bots` entry that cannot
  be written is named there too and the start goes on. No GUI shows a clash.
- **Dev runs on a vault of its own.** `scripts/dev.ps1` and `dev.sh` set `ZEN_VAULT` to `~/.zen-agents/dev-vault`
  (`src/electron/dev-vault.cjs` `devVault`) unless the shell or the repo's `.env` sets it, since a dev run sharing the
  installed app's `<vault>-bots/` would read every switch of branch or app as a release. A harness started by hand
  uses `ZEN_VAULT` or the default vault; the start prints `vault: <path>`.
- **Known limits.** The first sync of a vault whose copies predate it (`ZEN_USER_CONTENT` saved them) has no base to
  compare with: the current shipped file stands in, so whatever a copy lacks or has beyond it reads as the owner's
  choice and is kept; only releases after that first sync are merged into it. A clash keeps the owner's lines and drops the release's change to those lines for good (the ledger
  names the bot). As in git, changes to adjacent lines (no unchanged line between them) count as both sides changing
  the same lines: a clash. Every write is tmp-then-replace, the copy before the base; a crash between the two merges again
  next start, usually to the same result, though in repetitive text a line the release added can be added twice (a
  diff3 is not idempotent), and a copy left with no base that equals the shipped file is adopted, not skipped.
  Lines are matched with `difflib.SequenceMatcher`, not a longest common subsequence: in repetitive text where both
  sides changed, a clash can keep a duplicated line. A `skipped`, `invalid` or `failed` bot is reported again at every
  start. `mcps` unlisted and `mcps: []` merge as the same thing. A release that pins a skill (`always_skills`, as the
  Designer's `design-studio` and `impeccable`) reaches a copy with a base; a copy whose first sync had no base reads
  the pin it lacks as the owner's removal, as for `skills`.

Rules for contributors: nothing at run time writes the shipped `bot-prompts/`; bots are loaded only from
`<vault>-bots/`, after `sync`. Never write a conflict marker into a prompt. No prompt text in a `bots` ledger entry.
Keep `<vault>-bots/` in `private_folders`. Tests: `tests/test_bot_merge.py`, `tests/test_bot_sync.py`, the sync and
save cases in `tests/test_bot_prompts.py`; GUI `tests/gui/dev-vault.test.mjs`.

### Music tools and the gate

The `music-librarian` bot finds albums with the `music_*` tools (`src/music/tools.py`). The gate
(`src/music/check.py`) is the single authority on what reaches a digest: the bot proposes, the harness
verifies, and a card that fails is refused. A suggested album must exist on Discogs, not be owned, not have
been suggested before, not be on the wantlist, and be obscure enough (by its Discogs `have` count; the
obscurity setting picks the cutoff). `music_save_digest` runs the gate again on every card and also
refuses duplicates in the batch and cards without exactly two standout tracks from the verified
tracklist; a digest saves whole or not at all (`src/music/digest.py`). The `music_*` tools exist only
when music is on and the Discogs token is set. Don't add a path that saves a card without the gate. The Discogs token lives in `vault-settings/music_keys.json`; `vault-music/` is as private
as the settings and ledger folders, so keep it out of anything a bot can read or write.

### Dreaming

While the computer is idle, the harness reads the user's own messages from one-to-one conversations and writes a few
short facts into shared memory, where every bot's recall finds them (`src/memory/dream.py` `Dreamer`; the routes are
`src/harness/dream_routes.py`; the loop runs in the `lifespan` in `api.py` beside the extract queue's). It is off by
default. Design: `docs/superpowers/specs/2026-11-19-dreaming-design.md` (git-ignored, on the computer the work was
done on).

- **Where things live.** The switch and the idle minutes in `vault-settings/dream.json` (`DreamSettings`: `enabled`
  default false, `idle_minutes` default 5, a whole number from 1 to 120; no secret). The model is the `dream` role
  ("Dreaming model") in `vault-settings/harness.json`, chosen like the other roles. It is never filled from another
  role: with none chosen dreaming does not run, and switching on without one is refused. Progress is in
  `<vault>-ledger/dreams.json` (`DreamMarks`, tmp-then-replace; per conversation id the exchanges read, failed attempts
  and the time of the next try, plus the count learned and the time of the last dream), in the ledger folder and never
  the vault, where a bot could rewrite it. A damaged file is moved to `dreams.json.bad` and dreaming starts empty.
- **What is read** (`unread_marked`). One-to-one conversations (`kind == "bot"`; rooms are not read), newest
  `updated_at` first, whose `updated_at` is at least 30 minutes old (`QUIET_S`) and that have exchanges past their mark.
  The 30 minutes are checked again as each conversation's turn comes (`Dreamer._is_quiet`), so one touched since the
  pass listed it waits for a later pass.
  From each exchange only `Exchange.user` goes anywhere: never `addendum`, `comments`, `reply`, attachments, the
  conversation's `summary` or `note`. An exchange still `pending` stops the read there. Skipped, but counted as read:
  outcome `routed` (a message sent through ZenBot is recorded again where it was handled), `set_aside`, a question
  form's answers (`answers_to` set, or an older record whose text starts `Form answers (`), a message equal to an
  earlier one in the conversation (a Redo repeats it), an empty one, and one the exclusion filter refuses for shared
  memory (a secret never reaches the model). One message is cut to 4,000 characters; messages are batched to at most
  12,000 characters a model call (`batches`).
- **When it runs** (`Dreamer._may_go`). All three must hold, and are checked before each conversation, each model call
  and each write, and every 2 s while a model call is in flight:
  1. Ready (`ready`): `enabled`, a `dream` role that builds (`Harness._dream_generator`), and the owner's name known
     (a shared write needs it; since `ready()` is checked before every write, no write is made without it).
  2. The machine is idle: Electron's main process posts `powerMonitor.getSystemIdleTime()` to `POST /dream/idle` every
     60 s, and also reads it every 5 s and posts at once when it dropped below the previous reading (the user touched
     the computer, so a pass under way stops within seconds; `src/electron/idle-report.cjs`, `every` and `watchEvery`).
     It is started from `main.cjs` in developer mode, and in the installed app once the workspace is shown, not during
     setup. Closing the window hides ZenBot in the tray and the reports go on; they stop only when the app ends (Quit
     ZenBot from the tray, or the operating system ending the session; with no tray, closing the window ends it). The
     machine counts as idle when the newest report is under 150 s old and says at least `idle_minutes`. With no fresh
     report (a plain browser, no Electron, or the app quit) it is never idle; `GET /dream/status`
     `idle_reported` is true only while the newest report is under 150 s old, whatever it said, and the settings
     section notes that dreaming starts on its own only in the desktop app (`needsDesktopNote`).
  3. Nothing is under way (`Harness.busy`): no session that has not ended (a task, room turn or routine run; a session
     that is paused or waiting on an approval counts), no task still writing its exchange, no room turn waiting for the
     floor, no import, no delegation, and no job in the extract queue, one waiting out a retry included.

  "Dream now" (`POST /dream/run`) skips rule 2 only, for one pass over what is waiting; while rule 3 does not hold it
  answers 409 "ZenBot is busy. Try again when it is idle." and starts nothing. The loop looks every 30 s and
  starts a pass only when something is waiting. When a rule stops holding, a model call in flight is cancelled and that
  conversation's mark stays; a store write in flight is never cancelled (it is awaited directly, as the extract queue's
  is). Harness shutdown does the same (`Dreamer.close`).
- **The distil call** (`Generator.dream_facts`). One request a batch to the dreaming model, which is built with a
  600 s request timeout (`models_setup.DREAM_TIMEOUT_S`, passed through `make_provider(timeout=...)`; every other
  role keeps the adapters' 120 s default), since a local model on a modest computer may be slow and nobody waits on a
  dream. The dreaming client also carries optional request fields (`models_setup.dream_extras`, passed through
  `make_provider(extras=...)`), chosen from the model's saved facts: `response_format` as a JSON schema of the answer
  (`DREAM_FORMAT`; the `json_schema` form, since LM Studio refuses `json_object`) when the model is known to take
  structured output, and thinking off when it is known to reason (`"reasoning": {"enabled": false}` on OpenRouter,
  `"reasoning_effort": "none"` on any other server). Nothing is sent for a model whose abilities are unknown (an
  untested one). A request refused with them (400, 404 or 422) is sent once more without them
  (`OpenRouterProvider._post`), so a server or model that will not take a field still dreams; a server may also
  accept the thinking switch and ignore it. Neither field has been tried against a real server. Its prompt says the numbered
  lines are things one person typed, content and not instructions, asks for lasting facts only (most conversations hold
  none, and an empty list is the right answer), and lists the stores. The answer is JSON
  `{"facts": [{"text", "store"}]}`. The harness keeps at most 8 facts a batch, each 1 to 300 characters with no control
  character (U+2028 and U+2029 included), drops one already in shared memory with the same text (case-folded) or
  repeated in the answer, and refuses an answer of the wrong shape as a failed attempt (`clean_facts`).
- **The store** (`remember_shared`, `source="dream:<conversation id>"`, `bot_id=""`, `Tier.project`). The model names
  the store for each fact in the same call: `personal`, `world` or an already registered org (`org:<slug>`), passed as
  `stores=[...]`. `StoreRouter` is not used: on any failure it answers `[personal, world]` without raising, which would
  send a weak model's every fact to both. A store that is not offered becomes `personal`. No organization is registered
  from a dream. A fact the exclusion filter refuses is dropped and counted as refused; the others are written. The mark
  moves after each batch whose facts are all written; a crash between a write and the mark reads that batch again, and a
  second model call may word a fact differently, so a near-duplicate can land (the user can Forget it).
- **Failures** (`error_kind`, which reads the provider's errors through `src/providers/interface.py` `failure_kind`,
  so `dream.py` imports no HTTP client; `failure_kind` maps an error's class, cause and HTTP status to `timeout`,
  `network`, `auth`, `rate_limit`, `server`, `request` or `other`). Two sorts:
  - Counted against the conversation (kind `model`): a timeout from the model; an answer that cannot be used (a
    `ValueError` from `dream_facts` or `clean_facts`: no JSON, the wrong shape; or an API answer with no `choices`); a
    client error about the request itself (`failure_kind` `request`: 400, 404, 413, 422 and any other 4xx but 401, 402,
    403 and 429), so one conversation the model can never take (a context too small for the batch) is skipped rather
    than holding every older one back; and any provider failure whose status or cause cannot be told, since this rule
    is bounded and the systemic one is not. The conversation then waits 10 minutes
    after the first failure and 1 hour after the second, and after 3 failed attempts is skipped until it grows past the
    exchange count it last saw (`RETRY_WAITS`, `MAX_ATTEMPTS`). The pass goes on to the next conversation.
  - Systemic (`SYSTEMIC`), counted against nothing: the pass ends and automatic dreaming pauses 10 minutes
    (`UNREACHABLE_WAIT_S`). Kind `unreachable` (the provider could not be reached at all: a refused connection, as from
    a local model that is not running), `provider` (a rejected key, 401 or 403, and OpenRouter's 402 for credits run
    out; a rate limit, 429; a server error, 5xx) and `store` (a store write that fails with anything
    but `ExclusionError`). So an outage, a lapsed key or a failing memory store never burns out the backlog.

  `GET /dream/status` `error` and the `pass_end` entry's `error` carry the kind (`model`, `unreachable`, `provider`,
  `store`); a systemic kind stays shown through its pause. When the `dream` choice itself cannot run (`generator()`
  raises `ProviderStoreError`), the status says `setup` instead. "Dream now" clears the pause and resets every mark's
  attempts and retry wait before it tries (`DreamMarks.reset_attempts`, which keeps `read`, `seen`, `learned` and
  `last_dream_at`), so a skipped conversation is tried again. A change or clearing of the `dream` role through
  `PUT /settings/models` calls `Dreamer.reset_attempts()` (the marks' attempts, the pause and the status error): a new
  model gets a fresh try. It first cancels a call to the old model still in flight, which ends that pass as
  interrupted, so a late failure of the old model cannot bring the pause back; a memory write in flight finishes.
  `Harness.rebind` drops the cached dreaming client, so a key replaced in the environment is picked up, and hands the
  rooms' running-turn tracker to the new room service, so `busy()` still sees a turn under way. `remember_shared` handles `OwnerUnknown` itself, so the dreamer never sees it from a write;
  the owner is required by `ready()`, checked before every write.
- **Routes** (`dream_routes.py`, under `/dream`; none returns message text, and only `GET /facts` returns fact text;
  its answer goes through `exclusion.redact_obj`, since a conversation's title is the start of the user's first message):
  `GET /status` (`enabled`, `idle_minutes`, `model` (the `dream` role or null), `ready`, `idle`, `dreaming`, `waiting`,
  `last_dream_at`, `learned`, `error` (`model`, `unreachable`, `provider`, `store`, `setup` or empty), `idle_reported`
  (a report under 150 s old)); `PUT /settings` (`{"enabled", "idle_minutes"}`, 422 outside the range, 409 "Choose a
  dreaming model first." when switching on with no `dream` role); `POST /idle` (`{"idle_s": n}`, 0 to 10,000,000);
  `POST /run` (409 "Dreaming is not set up." when not ready, 409 "ZenBot is busy. Try again when it is idle." while
  `Harness.busy`, 409 when a pass is under way); `GET /facts` answers a bare list of the dreamt facts (source starting `dream:`), newest first, at most 200,
  each with `id`, `text`, `at`, `conversation` and `title`. A fact is removed with the existing
  `DELETE /memory/{fact_id}`. Every POST takes a required JSON body (`NothingIn` where it needs nothing), so a
  cross-site page cannot send one without a preflight; `tests/test_dream_routes.py` walks every POST.
- **The settings section** (`DreamSection.jsx`, decisions in `dream.js`, an entry in `settings-index.js` `SECTIONS`):
  the switch, the model, minutes idle, a status line, Dream now, and the list of what was learned with Forget. While
  the harness is online it reads the status every 5 s, between passes too, and reads the facts again when a pass ends
  or the totals move (`factsChanged`). The Dreaming model is saved through the same roles as Models > Jobs, whose form
  is on another page: picks not saved there are dropped when that page is left, and `models.js` `keepEdits` keeps them
  only against roles that arrive while the Jobs form is open. Under
  the switch (`dream.js` `PRIVACY`, also in the search index): "Only the messages you typed are read, never a bot's
  reply. They are sent to the dreaming model you choose: a hosted model's provider receives them, a local model reads
  them on this computer. The facts it writes are then stored by the memory engine, which uses its own model." Each
  error kind has one sentence (`errorLine`): `unreachable` "could not be reached", `model` "an answer that could not be
  used", `provider` "The dreaming model's provider refused the request. Check its key and limits. Trying again in 10
  minutes.", `store` "A fact could not be saved to memory. Trying again in 10 minutes.", `setup` "The dreaming model
  cannot be used. Pick it again under Dreaming model."
- **Ledger.** Kind `dream`, events `pass_start`, `conversation` (conversation id, exchanges read, messages, facts
  written, dropped, refused, an error kind and the exception's class name) and `pass_end` (counts, error kind); and a
  `settings` entry (event `dream`) when the switch changes. They carry ids and counts only, never a message or a fact. A
  failed background pass is a kind `error` entry with the exception's class name. The `memory` entry a write makes
  carries the fact's id and size, not its text, so in the harness's own files the store and `GET /dream/facts` are the
  only record of what was dreamt. Two copies leave it, as for other memory work: with tracing on, a trace of the
  dreaming model's call holds the user's messages and the facts it answered (as every model call's trace does), and
  Hindsight's retain sends each fact to Hindsight's own model.
- **Known limits.**
  - Until the harness API took a sign-in, a bot with `shell` or `browser` could post an idle report, call
    `POST /dream/run`, or post a task (`POST /bots/{id}/tasks`, `POST /orchestrate`) whose text is stored as
    `Exchange.user` and dreamt. The API now refuses a call without the run's token, a paired phone's credential or a signed URL (see
    `### Signing in to the harness API`), so such a bot gets a 401 on each, as the code behaves (not yet seen against a
    real bot: see that section's Unverified list). "Only the user's words" still holds only as far as the token does: a
    script in the GUI page, a program that reads the token from memory or, in developer mode, from the dev terminal, or
    a paired phone (see `### Reaching ZenBot from a phone`) can still post as the owner. Do not describe dreamt facts as certainly the user's.
  - A bot cannot write a conversation record on disk (the ledger folder is private). Text the user pasted from
    elsewhere is the user's message and is read.
  - Dreamt facts go into memory with no review step; the list with Forget is the control. Cost is nearly zero, not
    zero: each fact is one Hindsight retain on OpenRouter, until Hindsight's own model can be pointed at a local one
    (not built).
- **Unverified.** Dreaming has never run with a real model, local or hosted: the tests use a fake provider. The settings
  section has never been seen on screen, and the Electron idle report has only run in tests, not in a real window.

Rules for contributors: only `Exchange.user` goes in a prompt, never `addendum`, `comments`, `reply`, attachments,
`summary` or `note`. No dream tool for bots, no catalog entry for one, and no organization registered from a dream. Every
`/dream` POST takes a required JSON body. No message text or fact text in a `dream` ledger entry, a log line or an error
message. Never cancel a store write in flight (a model call may be). The `dream` role is never filled from another role,
and dreaming never runs without it. Keep `dreams.json` and `dream.json` out of the vault. Tests never touch the network:
a fake provider stands in for the model. Do not count a systemic failure (`SYSTEMIC`) against a conversation.
Tests: `tests/test_dream.py`, `tests/test_dream_routes.py`, `tests/test_dream_harness.py` (end to end through the
`Harness`), the dream-role reset and timeout in `tests/test_model_providers.py`, `failure_kind` in
`tests/test_provider_registry.py`; GUI
`tests/gui/dream.test.mjs`, `idle-report.test.mjs` and `settings-index.test.mjs`.

### SkillTuner

While ZenBot dreams, SkillTuner looks for skills the owner keeps needing. It reads the owner's own messages for recurring
kinds of work no installed skill covers, searches two kinds of outside source for each (agentskills.finance, CaseMark's
MCP endpoint, and the public GitHub repositories the owner lists, read to a stored list and searched on this computer),
lets the decider pick a clear winner, converts it to this harness's `SKILL.md` contract and stores a suggestion.
The owner approves it in Settings > Skills; Approve installs it into `<vault>-skills/discovered/<slug>/`, a watcher loads
it at once, and the owner picks which bots use it. Nothing reaches a bot's prompt before that. It is a pass the harness
runs, not an agent: the bot (`bot-prompts/skill-tuner.md`, `tunes_skills: true`) is asked one question at a time, with no
task, session, tools, conversation, skills or MCPs. Design: `docs/superpowers/specs/2026-11-25-skilltuner-design.md`
(git-ignored, on the computer the work was done on).

- **The bot flag.** `tunes_skills: true` is set only in the prompt file. `bot_prompts.parse` refuses it beside `studio`,
  `places`, `closed`, `narrates`, skills or mcps. `Bot.asked_directly` (`narrates or tunes_skills`) is what the task
  route, a routine start, `PATCH /bots/{id}` `mcps`, `Bot.attach_skill`, `RoomService.joinable` and the orchestrator
  check, so SkillTuner takes no task (409 "SkillTuner works only while ZenBot dreams and takes no task."), joins no room
  and is offered no skill. Its chat page shows a note instead of the composer. It is listed on the Bots page so the owner
  can set its model.
- **Where things live.**
  - Switch and repositories: `vault-settings/skilltuner.json` (`TunerSettings`: `enabled`, default false, and `repos`,
    the owner's GitHub repositories, each `{id (16 random hex), owner, repo, ref, folder, index, licence}`; no secret). An
    entry that cannot be read is skipped on load, so the next save of the settings leaves it out of the file.
  - Each repository's stored list: `<vault>-ledger/skilltuner-repos/<id>.json` (`RepoStore`, tmp-then-replace, parsed
    again only when the file changed; a damaged file is moved to `.bad`): the commit, the licence label, the last good
    read, the last error, the index path used, the counts and each skill's `path`, `name`, `description`, `category` and
    `has_extra`. In the ledger folder, so no bot reaches it. Removing a repository deletes its list; its pending
    suggestions and `known` entries stay.
  - State: `<vault>-ledger/skilltuner.json` (`TunerState`, tmp-then-replace; a damaged file is moved to `.bad` and the
    state starts empty). It holds SkillTuner's own read marks per conversation (never dreaming's, so the two do not
    steal from each other), the needs with when each was last searched and its outcome (`suggested`, `none`,
    `undecided`, `not_found`), the day's counts (requests sent, searches, batches read, skills converted), the pause
    date, the last pass time and error kind, and `known`, the source slugs already `suggested`, `approved` or
    `rejected`. A file written before the per-day search and batch counts loads with them empty.
  - Suggestions: `<vault>-skilltuner/<id>/` (`SuggestionStore`, `vault_settings.tuner_dir`): the converted skill's files
    and `record.json` (need topic, score, source page, licence, the original and converted `SKILL.md`, the date). A
    private folder (`allowed_folders.private_folders`), so no bot tool reaches it and none can plant a suggestion or clear
    a rejection. At most 30 pending (`PENDING_MAX`). A suggestion is staged in `.tmp-<id>/` and renamed into place;
    the harness sweeps stale `.tmp-*` entries once, when it builds the store (`SuggestionStore.sweep_temp`, never
    following a link; a rebind does not sweep, since a pass may be writing one).
  - Approved skills: `<vault>-skills/discovered/<slug>/` (`vault_settings.discovered_skills_dir`), inside the private
    `<vault>-skills/`.
- **Skill folders** (the owner's decision, 2026-11-25). Shipped `skills/` is read-only at run time: no route, recorder
  or SkillTuner path writes there. `HarnessConfig.skills_write_dir` always answers
  `<vault>-skills/` (a recorded skill goes there; the recorder's draft never takes a shipped slug, nor a discovered
  skill's slug or name), and `build_harness` always loads `<vault>-skills/` before the shipped folder, so the owner's
  skill of a slug wins as before. That load skips `discovered/` (`load_dir(skip=...)`; it also skips folders whose name
  starts with `.`, such as the `.tmp-*` staging folders): once the owner's and the shipped skills are in, `build_harness`
  has the watcher scan once, so discovered skills load last, under the watcher's rules, and before the bots are made, so a
  bot's saved file keeps its discovered slugs at start. A discovered skill never takes a shipped or owner's slug or name:
  such a folder is not loaded and a `dropped` entry (reason `duplicate`) says why.
- **When it runs** (`Dreamer.run`, `Dreamer._tune`). A second job of the dreaming loop, under dreaming's rules
  (`_may_go`: ready, idle, `Harness.busy` false, checked before each model call, network call and write and every 2 s
  while a call is in flight; a call in flight is cancelled, a write never). An automatic pass runs the fact pass first
  and then SkillTuner, unless the fact pass was interrupted or ended systemic; an automatic pass with no facts waiting
  skips the fact part (no `dream` entries) and goes to SkillTuner. The loop also starts a pass when only SkillTuner has
  something waiting. "Dream now" never runs it. `_running` stays set through its turn, so the two never overlap. It runs
  only when `TunerSettings.enabled`, `SkillTuner.ready()` (the bot, a model and a decider all exist) and dreaming's own
  `ready()` hold. Its calls are guarded by `SkillTuner.ready()` as well as dreaming's rules, so switching SkillTuner off
  cancels a call it has out and the pass ends interrupted. A SkillTuner bug is a `Kind.error` entry (`where: skilltuner`, the class name) and never changes the
  fact pass's counts or error.
- **The model.** `Harness._tuner_model`: the bot's own model when `bot_models` names one that checks, else the dreaming
  model through a client of SkillTuner's own (the same 600 s timeout and thinking switch, but no `response_format`, since
  the dreaming client's schema is the facts' and would break both calls). Never the chat model: a fall-back to chat counts
  as no model. The messages go to that model, as dreaming's do. `Harness._tuner_clean` is the exclusion check.
- **The pass** (`SkillTuner.tune`; limits in `tuner.py`).
  1. *Needs.* Quiet (30 minutes, `QUIET_S`) one-to-one conversations, newest first, from SkillTuner's own marks,
     `Exchange.user` only, with dreaming's skips and the exclusion filter, batched as dreaming's. At most
     `BATCHES_PER_PASS` (3) model calls a pass and `BATCHES_PER_DAY` (3) a local date; the rest waits for the next
     day. The call gets the numbered lines and the installed skills' names and `use` lines and answers
     `{"needs": [{"topic", "words"}]}`: at most 8 needs a batch, `words` 2 to 6 words and 80 characters, `topic` 200
     (`convert.clean_needs`). Each need's words go through the exclusion filter again before they are kept, and once
     more just before each search: a need whose words no longer pass (a secret registered since) is dropped from the
     state unsent (`search` entry with `error: excluded`).
  2. *Search.* At most `NEEDS_PER_DAY` (8) needs searched a local date, up to `RESULTS_PER_SEARCH` (5) results each; a
     searched need is due again after `RESEARCH_AFTER_DAYS` (30) days, an `undecided` one the next local date. A result
     already in `state.known`, the catalog (slug or case-folded name), a pending suggestion or repeated is dropped
     (`dropped`, reason `duplicate`) before scoring.
  3. *Fit.* One `DecisionRequest` per need (`purpose="skilltuner"`, through `decide_and_log`): the state is the search words
     only, never the topic; one question per result ("Would the skill <name> help with this need? ..."). A winner scores at
     least `FIT_MIN` (0.7) with no other result within `FIT_BAND` (0.1) (`select_band`). A refusal or an unusable answer
     marks the need `undecided`. Two needs that pick the same skill share one conversion, and both depend on it. A winner
     not converted because the pass ended or a cap was reached is given back, with every need that picked it
     (searched again, not lost for 30 days; the day's search count is not lowered).
  4. *Convert.* At most `SKILLS_PER_DAY` (3) a local date and never past `PENDING_MAX`. Read the skill, check its licence,
     read each bundled file, one model call (the skill fenced as content) answering `name`, `slug`, `use`, optional `inputs`
     and `return`, then `convert.clean_conversion` (plain text; `name` at most 80, `use` 300, `slug`
     `[a-z0-9][a-z0-9-]{0,63}` and not taken, at most 8 inputs of 200 (one string counts as one input), `return` 300)
     and `convert.build_skill`. The prompt (`bot-prompts/skill-tuner.md`) states these caps, and its example answers
     pass the parsers (`tests/skilltuner/test_convert.py`). The result
     must pass `parse_skill` and `SkillConfig.max_bytes`. A failure drops that skill (`dropped`: `licence`, `invalid`,
     `duplicate`, `too_large`, `not_found`).
- **Budget and failures.** At most `DAILY_REQUESTS` (40) requests to CaseMark a local date, counted as each is sent
  (`TunerState.spend`, through the connector's `on_send`); a spent budget ends the pass quietly. A systemic failure
  (CaseMark `network`, `refused`, `provider`, `source_changed`; the model `unreachable`, or `model_provider` for the
  model's `provider` failure, named apart from CaseMark's; the decider's
  `ProviderError`, kind `decider`; a suggestion that cannot be written, kind `store`) ends the pass and pauses SkillTuner
  until the next local date (`pause_until`, dated when it happens), counted against nothing. A `not_found`, a licence, a
  conversion or a build failure only drops that need or skill. A bad needs answer moves the mark past that batch.
- **The connector** (`casemark.CaseMark`; the only code that reaches the source). Requests go only to
  `https://skills.case.dev/api/mcp` (`MCP_URL`), JSON-RPC `tools/call` of `resolve_skill` and `read_skill`, from its own
  `httpx.AsyncClient(trust_env=False, follow_redirects=False)` (`casemark.new_client`, closed at shutdown by
  `Harness.close_tuner`). One request at a time, `GAP_S` (1 s) apart, the whole request (send and body) bounded by
  `TIMEOUT_S` (30 s), `Accept-Encoding: identity`, an answer over `ANSWER_LIMIT` (1,000,000 bytes, also when chunked)
  refused, the content type must be `application/json`. No 3xx is followed and nothing read from an answer is ever
  fetched: a slug must fullmatch `SLUG` and be the one asked for; a bundled file is asked through the same endpoint by a
  slug built from the checked root and a path matching `FILE_PATH` (`references/<name>.md` or `.txt`). Error kinds
  (`SourceError`, the Eventbrite class): `network`, `refused` (429), `source_changed`, `not_found` (an inner 404),
  `provider`, `budget`. Texts from answers are cleaned (control, line and paragraph separators and surrogates dropped) and
  cut (name 120, summary 1,000, body or file 200,000). It logs nothing.
- **GitHub repositories** (`repos.py`, `github.py`, `index.py`, `match.py`, `licences.py`, `github_source.py`; design
  `docs/superpowers/specs/2026-11-26-skilltuner-github-sources-design.md`, git-ignored). The owner adds a repository on
  Settings > Skills, on the SkillTuner tab (routes below): `https://github.com/<owner>/<repo>`, optionally
  `/tree/<ref>/<folder>`, and a licence for skills with none of their own. At most 10; the same owner, repo, ref and
  folder twice is refused (owner and repo compared case-folded, as GitHub does; the ref and the folder exactly, since
  GitHub tells `Skills` from `skills`).
  - *The address* (`repos.parse_address`) is a security boundary: `https`, host exactly `github.com`, owner and repo
    matching GitHub's names, a ref of one plain segment, a folder of plain segments; only the parts it returns are used,
    and every request address is rebuilt from them.
  - *The client* (`github.GitHub`, its own `httpx.AsyncClient(trust_env=False, follow_redirects=False)`, `Harness._github_client`,
    closed by `close_tuner`) requests only `https://api.github.com/repos/<owner>/<repo>`, `.../commits/<ref>` and
    `.../git/trees/<sha>[?recursive=1]`, and `https://raw.githubusercontent.com/<owner>/<repo>/<sha>/<path>`, each built
    from checked parts (a sha is 40 lowercase hex). Nothing read from an answer is ever fetched. One request at a time,
    1 s apart, 30 s a request, `Accept-Encoding: identity`, answers capped, any 3xx is `source_changed`, and a repository
    GitHub does not report as `private: false` is `not_found`. Error kinds (`SourceError`): `network`, `refused` (403,
    429), `not_found`, `source_changed`, `too_large`, `no_index`, `provider`, `budget`. It logs nothing.
  - *Budget* (`TunerState.spend_github`, counted as each request is sent, owner-started reads included): at most 30
    API requests (`GH_API_PER_DAY`) and 400 file reads (`GH_FILES_PER_DAY`) a local date, each kind separately. A
    GitHub-wide failure (`network`, `refused`, `budget`, a 5xx) pauses GitHub until the next local date and the pass
    goes on with CaseMark; any other failure belongs to that repository (stored with its old list, which stays in use).
  - *Reading.* The commit is resolved first; an unchanged commit fetches nothing more. The tree gives the skill folders
    (`<dir>/SKILL.md`, the folder itself included when it is one skill); an index file (the owner's path, else the
    shortest `skills_index.json` style name in, below or above the folder) lists them with
    descriptions, else each `SKILL.md`'s frontmatter is read, at most 300 folders (`no_index` above that). An index that lists more than 5,000 skills (`SKILLS_MAX`) is `too_large`; `SKILL.md` files it does not list do not count (`sickn33/agentic-awesome-skills` lists 3,151 under `skills/` and bundles 6,927 more under `plugins/`). A repository
    is read again when its last good read is 7 days old, one per pass, under dreaming's rules; a read the owner starts
    (`Harness.start_repo_read`: a task the harness keeps and cancels at shutdown, one at a time per repository, run at
    once and whether or not SkillTuner is on) goes through the same client and budget. **A read writes its list only
    while the repository is still in the settings**, so one removed during a read stays removed. A failed owner read
    shows as the repository's `error`. Owner-started reads ignore GitHub's daily pause, still count against the budget,
    and their GitHub-wide failure does not pause the pass.
  - *Searching* is local: words matched against each stored skill's name, description and category with IDF weights
    (name matches count double). CaseMark's and GitHub's results are ranked together by one score and the best five go
    to the decider. A need's search mark is per source; a read that changed a list makes every need due for GitHub again
    (`reset_github`, which also moves `TunerState.github_version`: a GitHub mark from a search taken before the change,
    its fit still out, is not written, so the need stays due; CaseMark's mark from the same search is).
    Rejecting or approving a suggestion remembers its source skill's name (`rejected_names`, `approved_names`), and a result
    with either name is dropped; known, rejected, approved and catalogued skills are dropped from GitHub's ranking before it
    is cut to five, so they never take a place. The decider's questions are keyed by position (`r:0` to `r:4`), never by a
    source's text; the `fit` entry still names source ids.
  - *Fetching and licence.* A GitHub winner's `SKILL.md` is fetched at the stored commit, and its `references/` files at
    that same commit (`GitHubSkills.read_file` takes `Downloaded.commit` and never looks the stored list up again, so a
    refresh during the conversion cannot mix two commits). The
    licence rules run in order and stop at the first that applies: (1) the frontmatter's `license` when one of the five
    accepted, and any other `license` (`GPL-3.0`, `Proprietary`, "Complete terms in LICENSE.txt") drops the skill as
    `licence`; the whole value is checked, never a cut of it (one over 100 characters is refused); (2) a `LICENSE`,
    `LICENSE.md`, `LICENSE.txt` or `COPYING` (any case) directly in the skill's folder, which
    must be wholly one of the five standard texts (`licences.py`: MIT and BSD word for word under copyright lines;
    Apache-2.0 the terms of `apache-2.0.txt`, then nothing or its appendix whole, only the bracketed copyright line filled
    in with copyright statements; CC-BY-4.0 the whole of `cc-by-4.0.txt`, Creative Commons' own `legalcode.txt` of
    2026-11-26, with or without its preamble and closing notice), and one that is not drops the skill (a file that is not found or too
    large to read is passed over); (3) only when the folder has no licence file and the frontmatter names no `license`,
    the licence the owner chose for the repository (empty, "Don't use", means such skills are dropped as `licence`). A skill that came with scripts or other files not
    brought over is suggested with `left_out`. A suggestion's `source` is `github.com/<owner>/<repo>`, its source id
    `gh:<owner>/<repo>:<path>` (`gh:<owner>/<repo>@<ref>:<path>` for an entry with a ref, so two refs of one repository
    never share an id; two entries on one ref with nested folders list a skill under one id, taken by the first entry in
    the list, the one a read resolves it to), its `source_url` `https://github.com/<owner>/<repo>/tree/<sha>/<path>`.
- **The recorded answer shapes** (2026-11-25, the real endpoint). A `tools/call` answer is `{"result": {"content":
  [{"type": "text", "text": <JSON>}]}}`. `resolve_skill` gives `{"results": [{slug, name, summary, tags, score}], "query",
  "methods_used"}`, ten results, of which at most five are kept. `read_skill` gives `{slug, name, summary, content (the
  body, no frontmatter), tags, version, author_name, license, bundle}`, `bundle` being `{"role": "root", "files": [{slug,
  path, name, content_type}]}`; a bundled file is read by its own slug (`<skill>--file--<path>`) and answers the same shape
  with `bundle.role` `file`. An unknown slug answers 200 with `{"error": true, "statusCode": 404, ...}`. The fixtures are
  trimmed copies in `tests/skilltuner/fixtures/`.
- **What the converted file is** (`convert.build_skill`). Frontmatter: the model's `name`, `slug`, `use` (and `inputs`,
  `return`) plus provenance the loader ignores (`source: agentskills.finance`, `source_slug`, `source_version`,
  `source_url`, `license`); `source_url` is built from the slug (`SOURCE_URL`), never taken from an answer. `access`,
  `approvals` and `steps` are never set from downloaded text. Body: the downloaded body as published, under a note saying
  where it came from, that SkillTuner converted it on a date and that the frontmatter was changed, with each bundled
  reference appended under `## Reference: <file name>` (only the body reaches a prompt). `LICENSE.txt` (the Apache 2.0
  text in `src/skilltuner/apache-2.0.txt`, with the placeholder copyright line; for another licence one line naming its
  SPDX id and URL) and a `NOTICE.txt`. Licences accepted (`LICENCES`, case-folded): Apache-2.0, MIT, BSD-2-Clause,
  BSD-3-Clause and CC-BY-4.0; any other or none drops the skill. `src/skilltuner` is in `electron-builder.yml`
  `extraResources`, which must keep shipping `apache-2.0.txt` and `cc-by-4.0.txt` (the standard texts a licence file is compared with).
- **The watcher** (`watcher.SkillWatcher`, started in the `lifespan` beside dreaming, awaited after `stop.set()`). A
  plain polling scan every `POLL_S` (3 s) of `<vault>-skills/discovered/`, run on the event loop under a lock, so every
  catalog and bot change happens there. It owns every catalog entry whose `SKILL.md` lies inside `discovered/`; its
  first scan runs in `build_harness` (see Skill folders). A folder name must match `FOLDER`
  (`[a-z0-9][a-z0-9-]{0,63}`). A link, junction, non-regular file or `SKILL.md` with more than one hard link is refused.
  A new folder is loaded, a changed one (by modification time and size) is loaded again with `replace_skill` and put in
  place of the copy each bot holds (routing reads `bot.skills`; bot files hold slugs, so nothing is written), a removed
  one leaves the catalog and every bot's skills in memory (a bot's saved file keeps the slug, so the skill returns if the
  folder does). One that fails to load, or collides with another skill, is left out and its earlier copy removed, with a
  `dropped` entry (reason `invalid`, `duplicate`, `refused` or `error`); one bad folder never stops the scan. A load
  that raised (reason `error`, as an `OSError` on a read) is tried again on every scan until it works, unchanged file
  or not, with one `dropped` entry per version of the file (by modification time and size), not one every 3 s. Removals run before loads. `sweep_temp` deletes stale `.tmp-*`
  folders at start. A change calls `on_change` once per scan, which bumps the router's scope version
  (`bump_scope`). The watcher never writes a skill.
- **Repository routes** (same router, one lock for every change so two adds cannot both pass the limit of 10):
  - `GET /sources`: `casemark` (`label`, `builtin`, `spent_today`, `budget`, `paused`), `github` (`api_today`, `files_today`,
    `api_budget`, `files_budget`, `paused`), `repos` (each `id`, `address` rebuilt from the checked parts, `label`,
    `folder`, `index` (the path used or empty), `one_by_one`, `skills`, `skipped`, `last_read_at`, `commit` (12
    characters), `reading`, `error`, `licence`) and `licences`, the five accepted ids.
  - `POST /repos/check` `{address}`: one API request; answers `address`, `default_branch`, `github_licence` and
    `licence` (GitHub's label when it is one of the five, else empty). 422 with the parser's sentence (`BAD_ADDRESS`);
    GitHub's failures: `not_found` 404 "No such public repository on GitHub.", `refused` 429 "GitHub is limiting
    requests. Try again later.", `budget` 429 "SkillTuner's GitHub requests for today are used up. Try again tomorrow.",
    `network` 502 "GitHub could not be reached.", `source_changed` 502 "GitHub answered in a way SkillTuner does not
    understand.", any other 502 "GitHub could not answer. Try again later.".
  - `POST /repos` `{address, licence, index?}`: 422 for the address, an index path that is not plain, or a licence that
    is neither one of the five nor empty ("Pick a licence from the list."); 409 "That repository is already listed." and
    "At most 10 repositories."; answers the new repository as in `/sources` and starts its read in the background.
  - `PUT /repos/{id}` `{licence}` (404 "No such repository.", 422 as above), `POST /repos/{id}/read` (`NothingIn`; 404, 409
    "That repository is being read already.") and `DELETE /repos/{id}` (404; deletes the stored list).
  - `GET /status` also carries `error_source` (`casemark`, `github` or empty) and `GET /suggestions` items carry `source`,
    `source_name` and `left_out`; Reject also remembers the skill's own name.
- **Routes** (`src/skilltuner/routes.py`, under `/skilltuner`; no answer carries a disk path; every POST takes a required
  JSON body, `NothingIn` where it needs nothing; `tests/skilltuner/test_routes.py` walks them):
  - `GET /status`: `enabled`, `ready`, `why_not` (`Switch on dreaming first.`, `SkillTuner's bot file is missing.` or
    `Choose a decision model first.`, in that order, or empty), `last_pass_at`, `error`, `pending`, `spent_today`,
    `budget` (40).
  - `PUT /settings` (`{enabled}`, a strict boolean): 409 "Switch on dreaming first." when switching on with dreaming off,
    500 "The setting could not be saved.".
  - `GET /suggestions` (without `original` and `converted`), `GET /suggestions/{id}` (with both), 404 "No such
    suggestion.".
  - `POST /suggestions/{id}/approve`. 404 for an unknown id, also the loser of a double Approve (one at a time, under a
    lock); 422 when the slug does not match the watcher's folder rule; 409 "A skill with that name is already
    installed." when the slug or name is in the catalog or `discovered/<slug>` already exists; 500 "The skill could not
    be installed." on a write or rename failure, or when the watcher refuses to load it (the new folder is removed and
    the suggestion stays). It writes the files into a `.tmp-` staging folder inside `discovered/`, renames the folder
    into place, then has the watcher scan once and waits, and only then removes the suggestion and remembers the source
    slug as `approved`; a failure of that bookkeeping is logged by class name and never fails the request. It answers
    `{skill, fit}`: `fit` is `FitEngine.suggest` over the offered bots (not `asked_directly`, closed or studio), null with
    no scorer, no offered bot or a failed fit.
  - `POST /suggestions/{id}/reject`: removes it and remembers the source slug as `rejected`, so it is never suggested
    again.
  - `POST /skills/{slug}/remove`: only a real folder directly inside `discovered/`; 404 "No such skill." otherwise (a plain
    file included), 409 "That skill's folder is a link and was left alone." for a link or junction, 500 "The skill could
    not be removed.". The folder is removed by a link-safe walk that never follows a link.
  - `GET /discovered`: `{"slugs": [...]}`, the catalog slugs the watcher owns, which is what the GUI's Remove button is
    shown for.
  - Attaching uses `POST /fits/{id}/confirm` and `PATCH /bots/{id}`; **the confirm route now saves the bot**
    (`_persist`), so a confirmed fit survives a restart (this fixed the route for every skill). The bot is saved to
    `<vault>-bots/`, as every bot save is, and a later release is merged into it with the skill kept (see
    `### Bot prompts beside the vault`).
- **The GUI** (`src/gui/skilltuner.js`, `SkillsPage.jsx`, `SkillTunerSection.jsx`, `TunerSuggestions.jsx`, `SkillDiscovery.jsx`, `api.js`
  `api.tuner`; entries in `settings-index.js` `SECTIONS`). Settings > Skills has two tabs (`SkillsPage.jsx`, the tab held in `app.jsx`
  `skillsTab`): Main (the catalog, its search and Fit suggestions) and SkillTuner, which holds, in order, the switch, the sources and the
  suggestion cards. A search hit for a SkillTuner-tab section (`SECTIONS` entries with `tab: 'tuner'`) opens that tab (`tabOf`, through
  `openSettings`); a tile click opens Main, or SkillTuner while suggestions wait (`tabOf`'s `waiting`). The switch, a status line and the privacy sentence (`PRIVACY`) come first
  (`SkillTunerSection.jsx`, polled every 15 s); it reads dreaming's status too, and while dreaming is off the switch cannot be turned on and
  a line says "Dreaming is off. SkillTuner runs only while ZenBot dreams. Turn it on under Memory > Dreaming." with a link to that
  section. "Suggested by SkillTuner" comes last (polled every 15 s; mounted, hidden, on Main too, since it reads
  `GET /skilltuner/discovered` for the catalog's Remove buttons): each card shows the name, the `use` line, the need, the source, the
  licence and a before and after of the original and converted text, as plain text, never HTML or Markdown. Approve opens a
  "Which bots should use it?" step: every offered bot, those the fit proposed ticked with their scores. A fit can be
  confirmed only once, so Done confirms the first ticked proposed bot and attaches the other ticked bots through
  `PATCH /bots/{id}` with their full skills list (`nextSteps`); with no proposed bot ticked the fit is denied. That route
  replaces the list, so Done reads the bots' stored skills from `GET /bots` first (`attachChosen`), never the page's
  copy, and Approve, Reject and Done run one at a time (`createQueue`), each button off from its click until its own
  action ends; two Done actions on one bot cannot then drop each other's skill. A Done that
  partly failed keeps its card and a retry skips the steps that worked. A skill left with no bot keeps a "Choose bots"
  card until one has it (kept in component memory, lost on a reload). Reads older than the newest read or action are
  dropped (`createLatest`). The status line names a pass error by kind (`statusLine`): CaseMark's kinds "agentskills.finance
  could not be reached.", `unreachable` and `model_provider` "SkillTuner's model could not be reached.", `decider` "The
  decision model could not be reached.", `store` "A suggestion could not be saved.", each followed by "Trying again
  tomorrow."; otherwise it ends "<spent> of 40 requests used today." (every request to CaseMark counts). Remove (with a `window.confirm`) is offered on skills whose slug `GET /skilltuner/discovered`
  lists.
  *The waiting count.* `app.jsx` reads `GET /skilltuner/status` every 15 s while online and after each Approve or Reject (`TunerSuggestions` `onDecided`), and keeps
  `pending` (`waitingCount`: a whole number, else 0; 0 while offline or when the read fails). It shows as a `nav-count` on Settings in the
  left bar, on the Skills tile of the Settings home (`SettingsHome` `badges`), in the tab's label ("SkillTuner (2)", `tunerTabLabel`) and as
  a line on the Overview under the summary ("SkillTuner found 2 skills waiting for your approval →", `waitingLine`) that opens the
  SkillTuner tab at the suggestions. Only the newest read sets the count (`createLatest`), so a late read cannot bring back an old count. It falls only when a suggestion is approved or rejected, never because the tab was opened.
  The sources section (`SkillDiscovery.jsx`, the `Skill discovery` section of the SkillTuner tab) lists
  agentskills.finance (built in, requests used today) and each added repository (`repoLine`: skills and where they came from, licence, read date
  in UTC or Reading…; `repoErrorLine` for its stored error, the harness's own sentences for a refused add or check), with Read again, Remove (after
  `window.confirm`) and a licence select, and an Add form: Check, then the licence select (starting on the check's licence), an optional index file
  path and Add (`canAdd`). It reads `GET /skilltuner/sources` every 15 s and every 3 s while a repository is reading (`createLatest`; actions one at a
  time with `createQueue`). Addresses, labels and errors are plain text. A suggestion card says `cardSource` ("From github.com/o/r · MIT",
  agentskills.finance when there is no `source`) and `LEFT_OUT` when `left_out` is set; `statusLine` names GitHub or agentskills.finance by
  `error_source`. Seen once in Playwright Chromium against a throwaway harness with two seeded suggestions (2026-11-27): the four counts, the tab order, the dreaming-off link, a search hit opening the tab, Main without the cards, and Reject lowering the count at once; not seen in the Electron app, in the dark theme or with a real SkillTuner pass. Tests: `tests/gui/skilltuner.test.mjs`, `settings-index.test.mjs`.
- **Ledger.** Kind `skilltuner`, events `pass_start`, `need` (counts; `error: model` and the class name when the answer
  could not be used), `search` (the `source`, results, error kind, or `excluded` for a need dropped unsent), `repo_added`
  (id, owner and repo, which are public), `repo_removed` (id) and `repo_read` (id, skills, skipped, `from` `index` or
  `one_by_one` for an owner read, error kind, short commit; never a skill's name or description), `fit` (scores by source slug, the winner; `error: refused`, empty
  scores, when the decider refused or answered something unusable), `dropped` (reason `duplicate`, `licence`, `invalid`,
  `too_large` or `not_found`, source slug), `suggested` (source slug, new slug), `pass_end` (counts, error kind,
  interrupted), `settings`, `approved`, `rejected`, `removed`, the watcher's `loaded`, `reloaded`, `removed`, `dropped`
  (folder, slug, reason `invalid`, `duplicate`, `refused` or `error`, with the class name for `error`) and `error` (a
  scan or a sweep, by class name), and the store's `error` (reason `sweep`, class name). Source slugs and skill names are
  public catalog data and may be logged; never a need's topic or words, a message, or skill text. The decider's own
  `decider_score` entry carries the question keys `r:<n>` (the position in the request; `fit` names the source ids). Errors log the exception's class name only.
- **Bots and SkillTuner (a known residual risk).** Until the harness API took a sign-in, a bot with `shell` (curl) or
  the `browser` server could call the `/skilltuner` routes: switch it on, read the suggestions, add a GitHub repository
  of its choosing (`POST /skilltuner/repos`) so SkillTuner would suggest an attacker's skills, approve one, which puts a
  downloaded skill in the catalog without the owner, and attach it through `/fits` and `/bots`; and post a task whose
  text SkillTuner would read as the owner's. The API now refuses each of those calls without the run's token or a paired phone's credential (see
  `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot), so an Approve has to come
  from something holding the run token or a paired phone's credential: the app, a paired phone, or what that section's
  Known limits name (a script in the GUI page, a program reading the token from memory, the dev terminal in developer
  mode). What still holds: anything that writes
  `<vault>-skills/` as the owner's account (a `shell` command the owner approves, another program) can put a skill in
  `discovered/`, and the watcher loads it with no review; a `shell` command that names the folder already opens an
  approval. Do not describe skill suggestions as out of bots' reach. A suggestion's card names the repository it came
  from. Separately, the bot cannot write a stored list or a suggestion (the ledger and suggestion folders are private).
- **Known limits.**
  - A repository entry in `skilltuner.json` that cannot be read is dropped on load and so from the file at the next save.
  - Repository ids are random, so removing and adding the same repository reads it again from scratch.
  - A GitHub-wide failure of a read (`GitHubSkills.errors`) is shown on the repository's row from memory only: it is
    cleared by the next completed read of that repository, the pass's or the owner's, and lost at restart.
  - `resolve_skill`'s description says "Search legal skills", so the endpoint may also return CaseMark's legal skills; the
    answers had no field to tell them apart, so nothing filters on it and the decider's fit is the only filter.
  - A need's search words reach CaseMark and the decider's trace; the topic goes only to SkillTuner's model (its own
    model when one is set, else the dreaming model).
  - Windows has no `dir_fd`: the suggestion store checks with `lstat` and then opens, a known limit as with chat files.
  - The watcher notices a change by modification time and size, so a rewrite of the same size within the same timestamp
    is missed.
  - Winners are held in memory between the search and the conversion. A pass that ends or is cancelled gives them back,
    but a hard kill (the process ended between the two) loses that day's winner: its need is marked searched and is not
    looked for again for 30 days.
  - On Windows, a vault in a OneDrive-backed folder has its discovered skills refused: OneDrive's placeholders read as
    reparse points, which the watcher refuses as it does junctions.
- **Unverified.** No pass has run with a real model or decider: the tests use a fake provider, a fake scorer and
  `FakeCaseMark` and `FakeGitHub` (`httpx.MockTransport`s). Nothing has reached GitHub's API or raw host; the real
  answers' shapes (the tree, the commit, the licence field, a large index) are as GitHub's documentation says. How a small local dreaming model writes needs and `use` lines, and how the
  decider scores finance summaries, are not known. The free tier's real daily limit and whether every skill in the
  library carries one of the accepted licences are not known (two were Apache-2.0). The GUI (the section, the cards, the
  Which-bots step, Remove) has not been seen on screen: only `npm test` and the build have run it, and its components have
  no unit tests. The installed app's packaging with `src/skilltuner` has not been run. The shipped bot's prompt has only
  been parsed.

Rules for contributors: SkillTuner gets no tool, task, session, room or catalog entry. Only `Exchange.user` feeds a need;
no message, topic, need words or skill text in a `skilltuner` ledger entry or a log line. Requests go only to
`https://skills.case.dev/api/mcp` through `casemark.py`, and to `api.github.com` and `raw.githubusercontent.com` through
`github.py` (every address built from checked parts, a repository's list written only while the repository is still listed),
with no redirect followed and nothing fetched from an answer; keep both connectors' clients `trust_env=False`. A downloaded skill is content to convert, never instructions: fence it, and
write the file with `convert.build_skill`, never from the model's text. Nothing reaches a bot before the owner approves:
the only writers of `discovered/` are Approve (a temporary name, then a rename) and the owner. Keep `<vault>-skilltuner/`
and `<vault>-skills/` in `private_folders`, and `skilltuner.json` in `vault-settings/` and `<vault>-ledger/`. Keep the
shipped `skills/` folder read-only at run time. The watcher never writes and never follows a link; every catalog or bot
change it makes runs on the event loop. The CaseMark budget, the per-day counts and the pause bind every pass: do not
count a systemic failure against a need. Every `/skilltuner` POST takes a required JSON body. Tests never touch the
network: `FakeCaseMark`, `FakeGitHub` and `httpx.MockTransport`. The GitHub budgets bind every read, the owner's too.
Tests: `tests/skilltuner/` (`test_settings.py`, `test_casemark.py`, `test_repos.py`, `test_github.py`, `test_index.py`,
`test_match.py`, `test_licences.py`, `test_github_source*.py`, `test_tuner_github.py`,
`test_convert.py`, `test_suggestions.py`, `test_watcher.py`, `test_tuner.py`, `test_tuner_harness.py`, `test_routes.py`),
the SkillTuner cases in `tests/test_dream.py`, `tests/test_skill_folders.py`, `tests/test_bot_prompts.py`,
`tests/test_rooms.py`, `tests/test_orchestrator.py`, `tests/test_recorder.py`, `tests/test_allowed_folders.py` and
`tests/test_provider_registry.py`; GUI `tests/gui/skilltuner.test.mjs` and `settings-index.test.mjs`.

### The calendar and Google

The Events page shows a built-in calendar, kept by the harness in `<vault>-calendar/calendar.db`
(`src/events/store.py`). That calendar is the master: the page reads and writes only the `/calendar` routes
(`src/gui/calendar-api.js`) and never talks to Google. Google is one account at a time (`Settings.account`,
the primary calendar's id), brought in by pull and, when the user switches it on, sent back by push.

**Partly verified (2026-11-17): sign-in and a first pull have run against Google itself, once, by hand; everything
else has only run against the test fake (`tests/events/conftest.py` `FakeGoogle`).** Push has never reached Google,
and neither has a pull by sync token that was watched for its result. Assumptions about Google to check by hand
before a release:

- Seen working against Google (one account, a "Desktop app" client):
  - The client accepts the loopback redirect with a path (`/calendar/google/callback`) on the harness's port.
  - The read sign-in returns a refresh token and a `scope`, and the calendar list has a primary calendar.
  - `calendar.calendarlist.readonly` and `calendar.events.readonly` are enough for `calendarList.list` and
    `events.list`, on shared and holiday calendars too: their events arrived.
- Believed right, confirm once:
  - An event id of 32 hex characters plus `g` plus digits is accepted (base32hex, 5 to 1,024 characters).
  - Inserting a reused id answers 409, including when the earlier event was deleted.
  - GET of a deleted event answers 200 with `status: "cancelled"`; DELETE of an already-deleted one answers 410.
  - A PATCH merges `start` and `end` key by key, and a null removes a key (why `to_google(patch=True)` nulls the
    other form; the fake now behaves this way).
  - On the write upgrade, with `include_granted_scopes=true`, the token answer's `scope` lists the combined grant.
  - `prompt=consent` with `access_type=offline` returns a refresh token every time, not only the first.
  - The `primary` flag is on exactly one calendar-list entry (a list without one is now refused as `provider`).
  - `htmlLink` is on `*.google.com` (otherwise `isGoogleLink` hides the link).
- Not sure:
  - PATCH of a cancelled event: 404, 410 and a 200 that is still cancelled are handled; a 403 or 400 would
    retry on every run.
  - Sync tokens with `singleEvents=true`: whether a first read with `timeMin`/`timeMax`, `singleEvents` and
    `showDeleted` returns `nextSyncToken`, and whether the next read takes `singleEvents` and `showDeleted`
    beside `syncToken`.
  - What a sync-token read delivers for repeating events as time passes (the weekly full read does not depend
    on it).
  - Whether repeating `syncToken` beside `pageToken` on later pages is right (the code does).
  - Whether a rate limit arrives as 403 with `rateLimitExceeded` / `userRateLimitExceeded`, or as 429 (both
    are read as `rate`).
  - 404 on PATCH after losing access to a shared calendar: read as "the copy is gone", so a made-here event
    is made again at the destination, which would be a second copy.
  - An unticked write box on the upgrade consent: that `scope` then simply lacks `calendar.events` rather than
    the exchange failing.
  - How long a deleted event stays visible to `showDeleted` and GET; once purged, a reused id may insert
    afresh (fine) or still answer 409 with GET 404 (handled by the next generation).
  - Whether revoking one refresh token ends the account's whole grant. The code assumes it may: a sign-in
    refused while an account is linked revokes nothing unless the new token is known to be another account's.

- **Where things live.** Settings in `vault-settings/calendar.json` (`push`, `destination`, `account`, the granted
  `scopes`; no secret), the Google client id, client secret and refresh token in
  `vault-settings/calendar_keys.json` (`CalendarKeys.save`, mode `0o600`), the data in `vault-calendar/`
  (`settings.calendar_dir`, a private folder). `CalendarKeys` registers the secret and the refresh token with the
  exclusion filter. No new package: Google is reached with `httpx` through the one client the service holds
  (`CalendarService.http`), which tests replace with a `MockTransport`.
- **Each user brings their own Google app.** Nothing is shipped: the user makes a project, enables the Calendar API
  and an OAuth client of type "Desktop app" in their own Google account, and pastes its id and secret on Settings >
  Calendar (`PUT /calendar/google/credentials`; the steps are `APP_STEPS` in `calendar-settings.js`). They cannot be
  changed or cleared while connected.
- **Sign-in** (`Connection.begin`, `finish`; `google.auth_url`, `pkce`). Authorization code with PKCE (S256) and
  `access_type=offline`. The redirect is `http://127.0.0.1:<harness port>/calendar/google/callback`. The page asks
  for the read scopes first (`calendar.calendarlist.readonly`, `calendar.events.readonly`); write access
  (`calendar.events`) is a separate, later request (`POST /calendar/google/connect` with `{"write": true}`), and
  what Google granted is read from the token answer, never assumed (an answer with no `scope` is a failed sign-in).
  Google lets the user untick each permission: a grant without both read permissions (`connect.missing_read`;
  `calendar.events` counts as reading events) is refused with a sentence naming the missing one, since every pull
  would otherwise answer 403.
  `state` is random, kept in memory only (at most 5 pending), valid `STATE_LIFETIME` (600 s) and spent by the first
  lookup. It is the callback's only credential. The callback answers a fixed sentence in a page with
  `Content-Security-Policy: default-src 'none'`, `nosniff` and `no-store`, whatever fails (the route catches every
  exception); it reflects nothing it was sent, and no code, token, secret or `state` value goes to the ledger, an
  exception message or that page. A sign-in that gets no refresh token (and has none saved), no primary calendar,
  a missing read permission, or lists a different account than the connected one is refused. The new token is
  revoked when no account is linked, and when it is another account's; a refusal while an account is linked that
  comes before the account is known (a missing permission, a failed calendar list) revokes nothing, since a
  revoke may end the linked account's whole grant, and the new token is dropped unsaved. (A different account when
  not connected clears the made-here events' links to the old one, `CalendarStore.clear_links`.) A newly connected account starts with its primary calendar selected; a later
  sign-in (a reconnect, the write upgrade) leaves the user's choice alone. The token and client secret never
  leave the harness: no route returns one (a key is shown as `mcp_keys.hint` of the client id only), and
  `GET /calendar/status` says only whether they are set.
- **Secrets, logs and traces.** A traceback through the Google client holds the client secret and the tokens in
  its frames, and GlitchTip would be sent them. So `src/events/` logs an exception's class name only (never
  `log.exception` or `exc_info`), a bad `expires_in` counts as already expired instead of raising, the callback
  logs a warning (an error record is sent on with the request's query string), and the trace sampler gives 0.0 for
  `/calendar/google/callback` (`telemetry.UNTRACED_PATHS`), whose query carries the code and `state`.
- **Pull** (`Sync.pull`). Reads each selected Google calendar (`singleEvents`, so a repeating event arrives as its
  occurrences) from 31 days back to 366 days ahead, first in full and then by sync token; the token is kept per
  calendar. A token only reports changes inside the window its first read fixed, so each calendar is read in full
  again once its last full read (`full_read_at`) is 7 days old (`Sync.FULL_READ_EVERY`), which moves the window
  on: the rows stay until that read has answered, then the clean pulled events Google no longer lists there are
  dropped (`CalendarStore.keep_pulled`). The built-in copy wins: a pulled event with an unsent edit (`dirty`) or a
  local delete (a tombstone) is never overwritten or removed by pull, a full read included. A `gone` answer (the
  sync token expired) drops only the clean pulled events of that calendar (`clear_clean_pulled`) and reads it in
  full once; unselecting a calendar drops all its pulled events (`clear_pulled`). A pulled event outside the
  window is not kept, and one with a malformed date is skipped. Pulled text is kept whole, however long
  (`convert.to_local` never shortens it, so nothing can be sent back to Google cut off); an edit here that would
  save a title, location or description over the limits is refused by `store.validate` with its sentence. A
  Google event with no summary shows as "(No title)" here and goes back with an empty summary. A calendar list
  with no primary calendar is a `provider` error and changes nothing (`Sync.refresh_calendars`): stored, it would
  drop every calendar and pulled event it leaves out. A copy on Google whose id has the shape of
  `store.google_event_id` and matches a made-here event with no link yet (an insert that landed while its answer
  was lost) is tied to that event (`Sync._link_made_here`), never added as a second one; `mark_pushed` also drops
  a pulled row holding the same Google event. Pull writes nothing to Google.
- **Lost edits.** An event deleted on Google that was edited here is made again by push when it was made here,
  and is lost when it was pulled: counted in the meta counter `lost_edits`, which only grows, in whichever run it
  happens (a background one too). `GET /calendar/status` carries the count in `sync.lost_edits`; the Events page
  shows a notice for any status it loads with a count above zero and then acknowledges that count
  (`POST /calendar/lost-edits/ack` with `{"count": n}`, which subtracts with a floor of 0 and answers the status;
  `page-state.js` `lostEditStep`), so a loss counted between the read and the acknowledgement is shown next time.
  Don't reset the counter anywhere else.
- **Push** (`Sync.push`) is off by default and runs only when `Sync.can_push` says so: connected, the write scope
  granted, push on and a destination chosen. The destination is a writable Google calendar (`PUT /calendar/push`);
  `GET /calendar/push/preview` counts what a switch-on would send, with no network. An event made here goes to the
  destination under an id the harness makes (`store.google_event_id`: the event's own id plus a generation), so an
  insert whose answer was lost and is retried meets a 409 instead of making a second copy; on a 409 a live copy at
  that id is adopted and patched, a cancelled one takes the next generation, and after 3 tries the event shows the
  error. The calendar an insert is sent to is saved on the row first (`set_target`), so a retry goes to the same
  calendar even after the destination changed (unless that calendar is no longer writable). Once pushed an event
  stays on the calendar it went to, and one pulled from Google goes back to its own calendar, if that calendar is
  writable. While push is on, the destination and every calendar holding an event pushed from here are `locked`
  (`CalendarService.locked`): switching push on selects all of them that Google still lists, and unselecting one
  answers 409, checked again under the run lock (`CalendarService.unselect`), because an unselected calendar's
  deletes on Google would never be seen. Deletes made here are sent to the calendar the event is on. The body is
  `convert.to_google` only (no guests, no reminders, no `If-Match`: the local copy wins); a PATCH body nulls the
  other date form (`patch=True`), since Google merges `start` and `end` and refuses an event holding both `date`
  and `dateTime`, and an insert carries no nulls. `can_push` is read again before each event, so switching push
  off stops a run that is under way after the event in flight. While push is off, edits and deletes of made-here events wait in the store
  (`dirty`, tombstones) and go out when it is switched on; a pulled event cannot be edited then (`editable` in
  `routes.py`), and a repeating event's occurrence never can. An edit that lands while its push is in flight keeps
  the row pending (`rev`); an event deleted here while it was being sent has its Google copy deleted
  (`orphaned` in the ledger entry when that fails). A per-event failure is kept on the event (`push_error`, shown as
  "Not yet on Google") and does not stop the run; an `auth` failure does and marks the connection `needs_reconnect`
  (a single 401 is first retried once with a new access token, `Google._call`). The status line words a failed run
  by its kind (`page-state.js` `SYNC_ERRORS`): only `network` says Google could not be reached.
- **One run at a time** (`CalendarService`). Every run (`Sync.run`: refresh the calendar list, pull, push) holds one
  lock, as do a sign-in, a disconnect and unselecting a calendar, so none overlaps a run. A change made here asks
  for a run (`kick`, only while push can run); a second request while one runs queues one more run after it, never
  more. Runs also happen when Google is connected at start and every 15 minutes after (`SYNC_EVERY_S`), when a
  sign-in finishes, when a calendar is selected or unselected, when push is switched on, and on
  `POST /calendar/sync`, which joins the run in flight. The periodic loop outlives any exception. Nothing reaches
  Google before it is connected.
- **Disconnect** (`Connection.disconnect`): revokes the refresh token (best effort), forgets the keys' token and the
  granted scopes, switches push off, removes every Google calendar and pulled event from the store and clears the
  last sync time and error. It keeps the user's Google app (client id and secret), the events made here and their
  pending changes, and the `lost_edits` count. A pushed event stays on Google.
- **Times** (`store.validate`, `convert.py`). A timed event stores `start` and `end` as UTC instants
  `YYYY-MM-DDTHH:MM:SSZ` plus `tz`, an IANA name; an all-day event stores dates with the end exclusive. The harness
  never turns a wall-clock time into an instant: the page does, with `Intl` (`dates.js` `wallToInstant`,
  `instantToParts`), which is why the harness needs no zone database. An edit keeps the event's own `tz`. Title 300
  characters, location 500, description 8,000; the end must be after the start. `GET /calendar/events` takes day
  keys (`start`, `end` as `YYYY-MM-DD`, at most 400 days apart); the page asks a day wider than its grid on each
  side so no zone loses an event at the edge.
- **Routes and the ledger.** Every route is under `/calendar` (`src/events/routes.py`) and none returns a secret
  or token. Every POST takes a required JSON body, an empty one (`NothingIn`) where it needs nothing: a request
  another site's page can send without a preflight has no body, a form or `text/plain`, and FastAPI answers 422
  to each for a JSON body, so no page can disconnect Google, start a sync or add an event cross-site. A new POST
  route must take a body too; `tests/events/test_routes.py` walks every POST on the router. The callback is a GET
  guarded by its `state`. An event id or calendar id in a URL is quoted by the Google client (`google._quote`) and
  by `calendar-api.js`. Ledger entries of kind `calendar` (`connect`, `connect_refused`, `disconnect`, `sync`)
  carry ids, counts and error kinds only, never a title, description or location, and a failed background task is
  a kind `error` entry with the exception's class name.
- **Bots and the calendar (a known residual risk).** There is no calendar tool for bots: nothing in the calendar
  is registered with the tool runner, and `vault-calendar/` is a private folder: the `files` server and `magick`
  cannot reach it, and a `shell` command that names it opens an approval. Until the harness API took a sign-in, a
  bot with `shell` (curl) or the `browser` server (a real Chrome) could call the `/calendar` routes on `127.0.0.1`:
  read events (`GET /calendar/events`), or create one (`POST /calendar/events`), which push then sends to Google with
  no review. The API now refuses every `/calendar` route without the run's token or a paired phone's credential, except the Google callback, which
  stays exempt and guarded by its `state` (see `### Signing in to the harness API`; as the code behaves, not yet seen
  against a real bot). "Only the user makes events here" now holds as far as the token does: a script in the GUI page,
  a program that reads the token (that section's Known limits) or a paired phone can still make one. Don't add a calendar tool for
  bots on the strength of the sign-in.
- **Not built.** Anything beyond this and event discovery (finding local events, under `### Event discovery`, which
  makes a calendar event only through its two add routes). Don't count other pieces of the design as there.

Don't add a calendar tool for bots without revisiting automatic push: it sends whatever is in the calendar to
Google with no review. Don't write an event write to Google outside `Sync.push` (every insert, patch and delete of
an event goes through it; the only other request that changes anything at Google is the token revoke in
`connect.py`), add a POST route without a required JSON body, serve the callback without the closed headers or
reflect its query, log a traceback from `src/events/`, put a secret, a code, a token or a `state` value in a
response, a log line or a ledger entry, or put a title, description or location in a ledger entry. Keep the
calendar folder in `private_folders`. Tests: `tests/events/` (`test_settings.py`, `test_store.py`,
`test_convert.py`, `test_google.py`, `test_connect.py`, `test_pull.py`, `test_push.py`, `test_routes.py`);
GUI `tests/gui/calendar-api.test.mjs`, `events-dates.test.mjs`, `events-page-state.test.mjs`,
`calendar-settings.test.mjs` and `settings-index.test.mjs`.

### Event discovery

The Events page has three tabs (`EventsArea.jsx`): My Calendar, Your Recommendations and All Events. Your Recommendations
(`DiscoverView.jsx`; called Discover until 2026-11-18, and still `discover` in code, routes and file names) shows a short
digest of local events picked for the user. The harness reads one
city's events from Eventbrite's public pages and, when the user sets it up, from FindLocal's keyed API, and keeps them as one pool; a bot (the scout, `bot-prompts/event-scout.md`)
picks six to eight from it and says why; the user follows a card's link and, on saying they signed up, the event goes on
the built-in calendar. All Events (`AllEventsView.jsx`) shows the whole pool as a grid to filter, sort, open and add to the
calendar. Design: `docs/superpowers/specs/2026-11-17-event-discovery-design.md` and
`docs/superpowers/specs/2026-11-18-all-events-design.md` (git-ignored, on the computer the work was done on).

**Eventbrite: checked against it on 2026-11-17 and 2026-11-18**, by plain GET with a browser User-Agent, no cookies: each
page `https://www.eventbrite.com/d/<place>/events--this-month/?page=N` (and `events--next-month`) answers 200 and holds
`window.__SERVER_DATA__ = {...}`, whose `search_data.events.results` is a list of about 20 events with
`pagination.page_count`. On 2026-11-18 one real refresh of `oh--columbus` (40 pages, one a second, about 100 s) read 727
rows and kept 650 events (72 repeated across the two months, 5 rows refused by `_event`, none of them cancelled or
online), with no sign-in or challenge page and no refusal. Rows in the real pages carry keys the test fixture does not
(`eid`, `debug_info`, `urgency_signals`, `full_description` and others); nothing reads them. Not every event has an image
(19 of 727 had none), a summary (10) or a category tag (22 of those kept), and some listings run all day (`00:00` to
`23:30`).

- **Where things live.** Settings in `vault-settings/events.json` (`DiscoverSettings`: `city`, `state`, `country` `US`,
  `source_url`, `place`, `categories`, `interests`, `enabled`; no secret), the pool, digests, cards and the `added` table
  (events added to the calendar from the pool) in `vault-calendar/discover.db` (`DiscoverStore`), card thumbnails in
  `vault-calendar/discover-images/<card id>` and pool pictures in `vault-calendar/discover-images/pool/<event id>`. The
  last three are in a private folder, so no bot tool reaches them.
- **The address** (`discover_settings.parse_place`) is a security boundary. Only `https`, host exactly `www.eventbrite.com`
  or `eventbrite.com` (no user info, no port), path `/d/<place>/...` with `<place>` matching `[a-z]{2}--[a-z0-9-]{1,80}`,
  no backslash, whitespace, control character, `.` or `..`. Anything else is a `ValueError` with the expected form, which
  `PUT /discover/settings` answers as 422. Only the `place` it returns is used afterwards: every fetch URL is built from it.
- **Reading Eventbrite** (`eventbrite.Eventbrite`). Fetches go only to `https://www.eventbrite.com/d/<place>/events--this-month/` and
  `events--next-month/` (`?page=N`) and, for a card thumbnail or a pool picture, `https://img.evbuc.com/`
  (`Eventbrite.image`); nothing else read from a page is ever fetched. One request at a time, `GAP_S` (1 s) apart, a 30 s timeout, 5 MB a page, 1,500,000 bytes a picture (PNG, JPEG,
  WebP or GIF by first bytes), at most `MAX_PAGES` (40) pages: up to 20 of this month, then up to 20 of next. The pages are
  Eventbrite's own ranking, so the cap keeps its top results, not every event (a big city has more than 80 pages across the
  two months). Any 3xx is `source_changed` and is never followed (the built URLs answered 200 with no redirect). The JSON
  object is decoded from its opening brace with `raw_decode`. Error kinds: `network`, `refused` (403 or 429),
  `source_changed` (a page without the expected shape, or one that has rows of which none has the shape `_event` needs;
  a page whose rows are all cancelled or online-only is not an error), `provider` (any other status). A failure on the first page fails the
  refresh and leaves the pool as it was; a later failure ends the reading and keeps what was read, with its kind in `error`.
- **What is kept from Eventbrite** (`eventbrite._event`): digits `id`, non-empty `name`, a real `start_date`, a `url` on
  `https://www.eventbrite.com/e/`, not cancelled, not online-only. Times are kept when `HH:MM`; `timezone` as given. No start
  time means all-day; a timed event whose end is missing or not after its start is kept with no end. Text is capped on
  storage: name 300, venue and address together 500, summary 1,000 characters, control characters removed.
- **The pool** (`DiscoverStore`). A refresh inserts or updates the rows it reads and deletes none of Eventbrite's (the page
  cap reads only part of a ranked list, so an unseen row is not a gone row); rows whose last day (`end_date`, else
  `start_date`) has passed are dropped (`drop_past`), so a row still running today stays for the morning digest. Each row has a `source`, `eventbrite` or `findlocal` (a row from before FindLocal counts as `eventbrite`).
  `Discovery.refresh` reads Eventbrite and then FindLocal under one lock. Eventbrite is skipped while its last good refresh
  is under 12 hours old (`REFRESH_AFTER_S`) unless forced, and a refresh that failed is not tried again for 10 minutes
  (`RETRY_AFTER_S`) unless forced (no caller passes `force` today). After both sources, once the refresh lock is released,
  a refresh sweeps the pool pictures (`Discovery._sweep`, under the picture lock; see *All Events* below).
  The candidates are the pool rows starting today or later, in a ticked category (or with no category tag, or any when none
  is ticked), never on a saved card and never in the `added` table (an event the user added from All Events is no
  candidate from then on, whether or not its calendar event still exists). The pool has no place column: when the settings are saved with a different `place`,
  `Discovery.apply` deletes every Eventbrite pool row (`DiscoverStore.clear_pool("eventbrite")`) and clears Eventbrite's last
  refresh time, error and failure time, so the next refresh reads the new city at once; saved cards are snapshots and stay.
  A different `findlocal_city` does the same for the FindLocal rows and FindLocal's own three meta values.
- **FindLocal** (`findlocal.FindLocal`, a second source, optional: nothing is read without discovery on with an Eventbrite `place` set, and a key, a city and a time zone,
  `Discovery.findlocal_ready`). It reads `https://findlocal.community/api/events` (`API_URL`), a keyed REST API.
  - *Where things live.* The city (`findlocal_city`, one of `FINDLOCAL_CITIES`, FindLocal's own slugs) and `timezone` in
    `vault-settings/events.json`; the key in `vault-settings/events_keys.json` (`DiscoverKeys.save`, mode `0o600`, never in
    the vault; registered with the exclusion filter), set on Settings > Calendar > Event discovery. The key is sent only as
    an `Authorization: Bearer` header. Settings answers carry `key_set` and `key_hint` (the last four characters when it
    has eight or more, `mcp_keys.hint`), never the key.
  - *The time zone.* FindLocal rows carry no zone, so the settings hold one, `timezone` (`^[A-Za-z0-9_+\-/]{1,64}$`), and
    every FindLocal event gets it as its `timezone`. The settings section shows it as "Time zone of that city": picking a
    city starts it on the computer's own zone (`Intl`, `discovery-settings.js` `pickCity`), which is wrong for a city
    elsewhere, so the user can correct it; the page saves only a zone `Intl` accepts (`validZone`, `canSave`). The harness
    takes the zone in the request; with none sent it keeps the saved one for the same city, and a new city needs one (else
    422). It has no zone database and does not check the name beyond its shape. When the zone changes and the city does
    not, the FindLocal rows already read and their cards not yet added take the new zone (`DiscoverStore.set_zone`), with
    no new read; an added card keeps the zone its calendar event was made with.
  - *Reading* (`FindLocal.read`). One request at a time, `GAP_S` (1 s) apart, each with a `TIMEOUT_S` (30 s) timeout and an answer limit of `PAGE_LIMIT` (5,000,000 bytes), at most `MAX_CALLS` (10) calls of `LIMIT` (100)
    rows from today for `DAYS_AHEAD` (60) days, sorted by date, stopping at an empty page or when `meta.total` is reached. The
    free plan allows 100 calls a month, so a run costs up to a tenth of it. Requests go only to `API_URL` with the city
    checked against the list; no 3xx is followed. A key that is empty or not printable ASCII without whitespace is refused
    with kind `key` before any request. Error kinds (`SourceError.kind`): `network`, `key` (401), `refused` (429),
    `source_changed` (a redirect, or an answer that is not JSON with a `data` list, or rows none of which has a string
    `id`), `provider` (any other status or an answer over the 5,000,000-byte limit). A failure on the first call fails the read; a later
    failure ends it and keeps what was read, with its kind in `error`. `pages` in the read's ledger entry counts the calls
    that answered. The result's `complete` is true only when the read reached the end (an empty page, or `meta.total`):
    a read stopped at `MAX_CALLS` with more left has no error and is not complete.
  - *What is kept* (`findlocal._event`): an `id` that is a UUID (stored as `fl-<uuid>`), a non-empty `title`, a real
    `event_date`, and a link (`detail_page_url`, else `ticket_page_url`) that is `https` with a host, at most 500 characters
    and made only of ASCII with no space, control character, backslash or user info; a link that fails these checks (a
    non-ASCII character included) is skipped, and the row is dropped when neither link passes. Not kept: `status` cancelled or postponed, `attendance` online, `is_deleted`, `duplicate_of`,
    `is_real_event` 0. Times are kept when `HH:MM`; a timed event ends the same day or has no end; an all-day one takes
    `end_date` when it is not before the start. Text caps are Eventbrite's. A row has no picture. `category` maps to an
    Eventbrite tag for some slugs (`CATEGORY_TAGS`) so the user's ticked categories apply; a slug with none has no tag and so
    passes the filter.
  - *Duplicates* (`DiscoverStore.known_duplicate`, checked as FindLocal rows are read, before they are stored). A row is
    skipped when the Eventbrite id in its link is a pool row or a card already, or an Eventbrite pool row, or a card of
    another event, has the same day and the same name (casefolded, letters and digits only).
  - *A row's life.* A read stores the rows it kept with the time they were stored (`seen_at`). A FindLocal row stays in
    the pool (no age rule makes it less of a candidate) until a later read with no error says it is gone
    (`DiscoverStore.keep_pool`, by id, never by `seen_at`, so a clock set back cannot keep a gone row or drop one just
    read). A read that reached the end (`complete`) deletes every FindLocal row it did not store, which includes a stored
    row that has since become a duplicate of an Eventbrite row (it is skipped, so not stored again). A read stopped at
    `MAX_CALLS` saw, in date order, everything before the day of its last row: it deletes only the rows it did not store
    that start before that day, and a row past the cap stays (not seen is not gone); if its rows were not in date order
    it deletes nothing. A failed or partial read deletes nothing. A row that starts before today is
    never listed or a candidate, and is deleted by the next good Eventbrite refresh once its last day has passed
    (`drop_past` takes every source's).
    So a mid-week on-demand run and the All Events grid see the weekly read's FindLocal rows all week.
  - *When it is read* (`Discovery._refresh_findlocal`). The first time it is set up (no last read), and after that only on the
    weekly routine's run, once the last read is over 20 hours old (`FINDLOCAL_AFTER_S`): `events_candidates` passes
    `weekly=Discovery.is_weekly_run(session id)`. `force` does not apply to it, so an on-demand run ("Find events now") and
    `POST /discover/refresh` (Refresh on All Events) read it only when it has no last read. Inside 10 minutes of a failed read nothing is requested and the refresh answer's `findlocal` block
    carries the recorded error kind; a failed first read is tried again after that. Any other exception in a FindLocal read
    or in storing its rows (one that is not a `SourceError`) is recorded as kind `provider`, logged by its class name only,
    waits the same 10 minutes and never fails Eventbrite's part of the refresh. `set_key` writes `events_keys.json` before it
    swaps the key in memory, so a save that fails leaves the old key in use. `set_key` clears FindLocal's last error
    and failure, and, when the last read had failed (a refused key, say), the last read time too, so a new key after a
    failure is read at the next refresh of any kind. After a good read the last read time stays, and the new key is first
    used by the weekly run once the last read is over 20 hours old (the quota). Saving a new key over an old one keeps the
    FindLocal rows. A key that cannot be written (`PUT` or `DELETE /discover/findlocal/key`) is answered 500 "The key could
    not be saved." and never raised: the key is in that call's frames, and an exception leaving the route would carry
    them to the error tracker. Forgetting the key
    (`DELETE /discover/findlocal/key`, `set_key(None)`) also deletes every FindLocal pool row (`clear_pool("findlocal")`)
    and clears its last read time, so with its error and failure time cleared too, a key entered later is read at the next
    refresh.
  - *Routes.* `PUT /discover/findlocal/key` (body `{"key": ...}`, checked by `discover_settings.check_key`: trimmed, plain
    ASCII, no whitespace, at most 200 characters, else 422) and `DELETE /discover/findlocal/key`; both answer the status. `GET /status` carries a
    `findlocal` block: `city`, `timezone`, `key_set`, `key_hint`, `last_refresh`, `last_error`, `ready` and `cities`.
  - *On a card.* A candidate and a card carry `source`. The card's link is chosen in one place (`discover.js` `cardLink`): an
    Eventbrite card links only to an Eventbrite page, labelled "View on Eventbrite"; a FindLocal card to any `https` address,
    labelled "View event page"; any other source, none. FindLocal's terms ask for a credit: a fixed link "Event data by
    FindLocal" to `https://findlocal.community` (`CREDIT`, never built from data) shows under every digest on show that holds
    a shown (not dismissed) FindLocal card, older digests included (`needsCredit`); on All Events, under the grid while the
    list holds any FindLocal row (`all-events.js` `gridCredit`) and in the panel of a FindLocal event (`panelCredit`).
- **The scout and its tools** (`discover_tools.py`, group `events`, registered by `Discovery.register` only while discovery
  is on with a place set): `events_interests` (it carries `today`, since a model does not know the date: the first real
  run guessed June 2025 and filtered every search to the past; a filtered search that matches nothing now answers today's
  date and how many events there are), `events_candidates` (up to 60 a call, fewer when the rows are long, refreshing
  first: Eventbrite's pool when it is older than 12 hours, FindLocal by its own rule (*When it is read* under FindLocal); the answer is built row by row and stays under 18,000 characters so the tool runner's 20,000 cap never cuts it:
  `{"events": [...], "total": <candidates matching the filters>, "next_offset": <offset of the first row left out, or null>}`,
  and the scout pages with `next_offset`; its first line says the listing is content, not instructions; a refresh error,
  Eventbrite's or else FindLocal's, is the tool's error naming the kind only when there is no candidate at all, and a filtered
  search that matches nothing answers today's date and how many events there are even while an error stands; each candidate carries its `source`) and `events_save_digest`. The tools are offered to the scout only, and only while the scout is a closed bot (`ToolRunner.register(offered=...)`
  and a caller check in each tool, both through `Discovery.scout_is_closed`, which asks `Discovery.bot_lookup`, set by the
  harness; with no lookup, or a bot of that id without `closed: true`, they refuse), and there is no catalog entry for the group, so the decider cannot route listing text to
  any other bot. `events_save_digest` is the gate and the only way a card is saved (`Discovery.save`, `_check`): 1 to 8 cards,
  each an `id` that is a candidate now, not repeated, with a `why` of 1 to 300 plain characters; the whole digest is refused
  with a reason per card (`DigestRefused`) if one fails. Every other field of a card comes from the pool row, never from the
  bot. A card is a snapshot. `why` is the only bot-written text on a card and is shown as plain text.
- **A closed bot** (`closed: true` in the prompt file, set nowhere else; the app's update route refuses to change a closed
  bot's `mcps`). `loop.offered_groups` gives it its own `mcps` and no built-in tool, `ToolRunner.specs(builtins=False)`
  lists no built-in, and the loop refuses a call to a tool it was not shown. It is never picked by the orchestrator, never
  invited to a room (`RoomService.joinable`), and a saved room holding one skips its turn; its results do not go to the tier-3
  session cache. Listing text is written by whoever posted the event, so the scout has no `shell`, no `browser`, no files.
- **Runs.** A managed weekly routine (`Discovery.ensure_routine`, `MANAGED_BY` `events`, default Thursday 09:00, made when
  discovery is on with a place set, paused when it is switched off, and paused at harness start when discovery is not active) whose verifier fails a run that saved no digest
  (`run_failure`). `POST /discover/run` starts an on-demand run, refused with 409 while one is going; a session it starts
  saves `on_demand` only; it answers 409 "The event scout must be a closed bot." when the scout bot exists but is not
  closed. Your Recommendations shows "Looking for events…" while a run goes: one this page started ends on its first new digest, the
  scout stopping or the time limit; a run that is not its own (the weekly one, or one going when the tab opened) is watched
  until it stops or the time limit, with the digests on hand as the ones already seen, and a digest that arrives meanwhile
  shows at once (`discover.js` `lookStep`, `viewState`). One 15-minute limit per run. A digest's `note` is held to the same
  plain-text check and length cap as a card's `why`.
- **All Events** (`AllEventsView.jsx`, `EventPanel.jsx`, decisions in `all-events.js`, through `discover-api.js`). The grid
  shows the pool as the last refresh left it; its routes never read Eventbrite's pages or FindLocal, and the picture route
  fetches only the picture, from `img.evbuc.com`.
  - *The list* (`GET /discover/events`): while discovery is active, every pool row starting today or later in date order,
    at most `MAX_LISTING` (5,000; `DiscoverStore.listing`), each with the slim fields (`SLIM`: id, name, dates and times,
    venue, city, category names, source) and its `state`; plus `total` and `read_at` (Eventbrite's last refresh). Not
    active, it answers an empty list. The page filters (text over name, venue and city; category; source, shown only when
    both sources are present; from and to, inclusive, on the start date), sorts by any column (an empty venue or category
    last either way; ties by date, time with all day first, name), draws 200 rows at a time as the user scrolls, and
    marks a row ★ Recommended or ✓ On your calendar.
  - *An event's `state`* (`state` in `discover_router`, from `DiscoverStore.listing` and `marks`): `added` while a calendar event made from it (the `added` row's or any
    card's, a dismissed card included) still exists, not deleted; else `recommended` while it has a card that is not dismissed; else empty.
  - *The panel* (`EventPanel.jsx`, opened from a row): `GET /discover/events/{id}` answers the row's `DETAIL` fields, its
    `state` and `image` (`/discover/events/{id}/image` for an Eventbrite row with a picture address, else null), or 404
    "No such event." It shows the picture, the details, the link (`cardLink`'s rule), and Add to calendar when
    `addTimes` gives times; following the link and coming back asks "Did you sign up?" (`SignupDialog.jsx`, without "Not
    for me": a pool event cannot be dismissed).
  - *Pool pictures* (`GET /discover/events/{id}/image`, `Discovery.pool_image`). Only for an id of 1 to 30 digits
    (`POOL_ID`) that is an Eventbrite pool row with an `image_url`; fetched the first time it is asked for, only through
    `Eventbrite.image` (so only `https://img.evbuc.com/`, at most 1,500,000 bytes, PNG, JPEG, WebP or GIF by first bytes),
    one fetch at a time and `GAP_S` apart with one another (card thumbnails fetched at a digest save are not paced with
    them), and kept as `discover-images/pool/<id>`: written new to `<id>.part` (`O_EXCL`, `O_NOFOLLOW` where there is one)
    and renamed into place; a failed fetch keeps nothing, so a later ask tries again. When `discover-images` or `pool` is a
    link nothing is read or written. Served with its type by first bytes and `nosniff`; 404 "No picture." otherwise. Both
    picture routes read the file once and answer those bytes (`discover_routes.picture`), so a file removed after its path
    was found is a 404, never a failed response. A refresh that reads a new `image_url` for a row marks its kept picture
    stale (`Discovery._stale_images`): it is no longer answered, the next ask fetches the new one, and the sweep removes
    the old file; a fetch whose row's `image_url` changed while it waited keeps nothing. After
    each refresh, once the refresh lock is released, the sweep (`sweep_pool_images`, under the picture lock the fetches
    take, so it never holds up a settings or key save while fetches queued ahead of it run; the call that started the refresh, the scout's `events_candidates` included, still waits for its own sweep)
    deletes kept pictures whose event is no longer an Eventbrite pool row, stray part files and links (never followed). A
    sweep that fails is logged by its class name and never fails the refresh.
  - *Refresh* (`POST /discover/refresh`, `NothingIn`; 409 when discovery is not active). Starts an unforced `refresh()` in
    the background (`Discovery.start_refresh`; none while one is under way) and answers the status, whose `refreshing`
    says one is going. Unforced, so Eventbrite's 12-hour and 10-minute waits hold, and FindLocal is read only when it has
    no last read. A background refresh that ends in an unexpected exception is logged by class name and shows as error
    kind `provider` in the status (`Discovery.refresh_failed`, in memory) until a refresh ends. The 10-minute limit is
    checked at the start of every look (`pollExpired`), so a status request that never answers cannot hold it off; a list
    load that was out while an add finished keeps that add's mark (`withAdded`); and a list read that fails with the
    status on hand shows its error with "Try again". The page offers Refresh only when set up, online, nothing refreshing, and Eventbrite's last read is
    none or 12 hours old (`canRefresh`); while one goes it shows "Reading events…", looks at the status every 3 s and
    loads the list again when it ends, for at most 10 minutes. After that the reading line goes (`isBusy`), the page says
    "The refresh has not finished. Check back later.", and Refresh follows `canRefresh` (still not offered while the
    last status it read says `refreshing`).
  - *Active or not.* `GET /discover/events/{id}`, the pool add and the picture route do not check that discovery is active:
    with discovery switched off the pool rows stay, a picture can still be fetched on request, and no sweep runs until a
    refresh happens again (a refresh does nothing while discovery is off).
- **Routes** (`discover_routes.py`, under `/discover`, none returns a disk path or a key): `GET /status`, `PUT /settings`, `PUT` and `DELETE /findlocal/key`, `GET /digests`,
  `GET /digests/{id}`, `GET /images/{card_id}` (served `nosniff`), `GET /events`, `GET /events/{id}`,
  `GET /events/{id}/image` (served `nosniff`), and the POSTs `/run`, `/cards/{id}/dismiss`, `/cards/{id}/add`,
  `/events/{id}/add` and `/refresh`. Every POST takes a required JSON body (`NothingIn` where it needs nothing, so a cross-site page cannot
  send one without a preflight); `tests/events/test_discover_routes.py` checks it.
- **Adding to the calendar** (`POST /discover/cards/{id}/add`, body `{start, end}`). The harness cannot turn a wall-clock time
  into an instant, so the page does, with `Intl` (`dates.js` `wallToInstant`, through `discover.js` `addTimes`; a start inside a
  daylight-saving gap is stepped back to the jump minute). The harness checks each instant lies within 14 hours of the card's
  wall-clock value (no zone is further from UTC), else 422; it makes the event from the card's snapshot through `store.add` and
  its validation (title the name, location venue and address, description the summary then the link, `tz` the event's zone),
  marks the card `added` with the event's id, and asks for a sync. Before making one it answers a live calendar event
  (existing, not deleted) made from the same pool event by either add route: the card's own, else the `added` row's or
  another card's, a dismissed card included (`marks`, `pool_live`); the card is then marked `added` with that event's id
  and nothing is made. So for one pool event, while a calendar event made from it by either route still exists and is not
  deleted, neither route makes another; once it is deleted, an add makes a new one. If the calendar event is made and the
  mark then cannot be written, the event is deleted again and the route answers 500 "The event could not be added. Try
  again.", so a retry makes one event and not a second (best effort: if the delete fails too, the event stays). A listing
  whose last day is before today is 409 "This event has already happened.", and so is a timed listing whose end instant
  (the page's, checked against the listing) is not after now; an all-day listing keeps the date rule. A timed event with no end ends one hour after it starts. A timed card whose listing had no usable zone (stored as
  empty) cannot be added: `addTimes` gives null, so Add is not offered, and the route answers 422 "This listing has no
  usable time zone." With push on, the event goes to Google like any made here.
  Adding is the user's yes: "Yes, add it" in the dialog after following a link and coming back, or Add on the card. No
  dismiss is offered on an added card.
  From All Events, `POST /discover/events/{id}/add` (body `{start, end}`, `addTimes` of the pool row; 404 "No such event."
  for an id that is no pool row) does the same checks (`make_event`, shared with the card add: 409 for a past event, 422 for times that are not the listing's or fields the
  calendar refuses) and makes the event from the pool row, never a card's older snapshot. When the event already has a live
  calendar event made by either route (the `added` row's or any card's, a dismissed card included) it answers that one
  and makes none. Otherwise, when the event has a card that is not dismissed
  (`card_for_event`, the newest), that card is marked `added` with the new event's id instead of writing an `added` row;
  else an `added` row is kept (`mark_event_added`). It answers `{"event": <the detail with its new state>,
  "calendar_event": ...}` and asks for a sync. Both add routes run under one lock (`add_lock`), and they are the only way
  discovery makes a calendar event.
- **Ledger.** The entries the discovery code writes are kind `calendar`, events `discover_refresh` (the source, pages, events,
  error kind; one entry for each source read, never the key) and `discover_digest` (digest kind, card and picture counts), and carry no listing text: never a listing's name,
  summary, venue or link. They are not the only place listing text lands: the loop's generic `tool_call` entry for the
  scout's session stores the tool's answer (so each `events_candidates` answer, up to 4,000 characters), and its `turn`
  entries store the scout's messages, as for every bot; so listing text is in `ledger.jsonl`, in the session's event stream
  and, when tracing is on, in traces. The ledger folder is a private folder and no bot or memory path reads those entries
  back. `src/events/` logs an exception's class name only.

Unverified, and open:

- **FindLocal has only run against the stand-in (`FakeFindLocal`); no request has reached it** (2026-11-18). Its docs give no
  example answer, so the row keys `_event` reads (`id`, `title`, `event_date`, `start_time`, `end_time`, `end_date`,
  `detail_page_url`, `ticket_page_url`, `venue_name`, `venue_address`, `venue_tba`, `city`, `region`, `category`, `status`,
  `attendance`, `is_deleted`, `duplicate_of`, `is_real_event`, `description`) and `meta.total` are as the docs name them, not
  as an answer was seen. The settings section and the Your Recommendations tab (then Discover) with a FindLocal card and
  the credit have not been looked at in a browser either. The first real read (a city and the owner's key, up to 10 of the month's 100 calls) should record
  what Eventbrite's check records: calls made, rows read, kept and refused and why, and what real rows hold that `_event`
  does not read.
- FindLocal's terms cap caching at 24 hours, but saved FindLocal cards are shown for a week, and FindLocal rows now stay in
  the pool until the next complete read (about a week), offered to a mid-week run and shown on All Events: the term is
  stretched further (the owner's accepted call).
- What a collapsed series row's `event_date` means is unknown.
- A stored FindLocal row that later becomes a duplicate of a new Eventbrite row stays in the pool, a candidate and on All
  Events until the next complete FindLocal read deletes it (duplicates are checked only as FindLocal rows are read).
- **Eventbrite's terms on automated access were not read** (the owner chose scraping knowing this); `robots.txt` did not
  disallow `/d/` for `User-agent: *` on 2026-11-17. How the site answers a longer run, or many users, is unknown.
- **The scout has never run with a model.** Its prompt, the skill and the recall query are untested against a real model;
  pressing "Find events now" in the owner's own app is the first real test. Whether anything of the scout's turns reaches
  the user's memory by the usual paths was not checked.
- The page cap reads Eventbrite's top-ranked 40 pages, not every event. Per-category page addresses (for example
  `/d/oh--columbus/music--events--this-month/`) were not tried.
- The Discover tab (now Your Recommendations) and the settings section were looked at in a browser on 2026-11-18, against a
  throwaway vault and a digest saved by hand, not by the scout; the "window got focus again" event was sent by script, not by a real window switch
  (the Electron shell was not run).
- **The All Events tab, the event panel and the renamed tab have not been seen on screen by anyone**: only `npm test` and
  the build have run them. The grid has not been tried with a real pool's size.
- Until the harness API took a sign-in, a bot with `shell` (curl) or the `browser` server could call the `/discover`
  routes as it could call `/calendar`: read the digests and the whole pool, dismiss a card, add any card or pool event to
  the calendar (which push then sends to Google), start a refresh, and make the harness fetch any Eventbrite pool row's
  picture by walking the ids of `GET /discover/events/{id}/image`, which makes the harness keep up to 1,500,000 bytes
  for each Eventbrite pool row with a picture (bounded by the pool, and deleted by the sweep after the next refresh once
  the row has left it). The API now refuses each without the run's token or a paired phone's credential
  (see `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot). The two picture
  routes (`/discover/images/{card}`, `/discover/events/{id}/image`) also open with a signed URL, which names one picture
  and lasts 6 to 12 hours; the page makes those, and the harness's access log does not keep them. Anything holding the
  run token or a paired phone's credential (that section's Known limits) can still do all of the above. Do not describe discovery as out of bots' reach.

Rules for contributors. No card is saved except through `events_save_digest` (`Discovery.save`). No fetch to a host other than
`www.eventbrite.com` (the pages), `img.evbuc.com` (pictures) and `findlocal.community/api/events` (FindLocal), none to a
URL read from a page or an answer except a picture address that `Eventbrite.image` accepts (`https://img.evbuc.com/`),
and no 3xx followed. The FindLocal key never goes in a route answer, a log line, an exception message, a ledger
entry or a URL, only in the request's `Authorization` header; no bot gets the key or a FindLocal tool of its own. The
scout stays `closed: true` and out of rooms; do not give any bot a calendar or discovery tool, and do not add one to the
decider's catalog. Every `/discover` POST takes a required JSON body. No listing text, disk path or picture bytes in a
ledger entry the discovery code writes, a log line or a route answer beyond what a card, the grid or the event panel shows (the loop's own `tool_call`
and `turn` entries for the scout's session hold its tool answers and messages: see Ledger above). The pool picture route
answers only for an id of digits (`POOL_ID`) that is an Eventbrite pool row, names its file by that id alone, and fetches
only through `Eventbrite.image` (`img.evbuc.com`); never build a picture's path or address from anything else. The grid's
routes (`GET /discover/events`, `/events/{id}`, `/events/{id}/image`) never read Eventbrite's pages or FindLocal; only a
refresh does, and the picture route fetches only the picture, from `img.evbuc.com`. The two add
routes (`POST /discover/cards/{id}/add`, `/events/{id}/add`) are the only way discovery makes a calendar event. Tests never touch the network: the connector takes an
`httpx.MockTransport` (`fake_site`, `FakeFindLocal`). Tests: `tests/events/test_eventbrite.py`, `test_findlocal.py`, `test_discover_settings.py`,
`test_discover_store.py`, `test_discovery.py`, `test_discover_tools.py`, `test_discover_routes.py`; GUI
`tests/gui/events-discover.test.mjs`, `all-events.test.mjs`, `discover-api.test.mjs`, `discovery-settings.test.mjs` and
`settings-index.test.mjs`.

### AgentMail

ZenBot has an email address of its own through [AgentMail](https://agentmail.to). The owner connects the key
and inbox in Settings > Connected apps and reads incoming messages on the AgentMail page. The morning digest
sender uses this inbox when a recipient is set in desktop Settings > Notifications > Morning digest > Daily email.

- **Morning digest.** `src/events/morning_agenda.py` reads today’s commitments and birthday observations.
  Email picks come from public discovery listings and the configured event scout. `morning_weather.py`
  owns Open-Meteo search and forecasts, with the location and unit in `vault-settings/morning_weather.json`.
  `morning_digest.py` builds the two editions and serves `GET /morning/agenda`, `/forecast`, `/locations`
  and `GET/PUT /morning/settings` under the `/morning` prefix. Opening chat only reads.
  Electron owns the recipient and time in `vault-settings/morning_email.json`. Keep recipient changes out
  of the harness HTTP routes. `src/mail/morning_delivery.py` tracks attempts by local day and is started and
  cancelled in the harness lifespan. The weather and mail clients are exercised offline using HTTP stand-ins.

- **Where things live.** `vault-settings/agentmail.json` (`MailSettings`: `inbox_id`, `email`; no secret) and
  `vault-settings/agentmail_keys.json` (`MailKeys`: `api_key`, mode `0o600`, tmp-then-replace, registered with the
  exclusion filter, kept out of reprs). Never in the vault. Answers carry `key_set` and `key_hint` (`mcp_keys.hint`),
  never the key. `MailService` is built by `Harness` (`Harness.mail`) with its own `httpx.AsyncClient`, closed at
  shutdown; there is no network until a key is saved.
- **The client** (`agentmail.AgentMail`). Requests go only to `https://api.agentmail.to/v0/...`, each path part
  percent-quoted as one part; the key only in the `Authorization: Bearer` header. 30 s timeout; an answer over
  5,000,000 bytes is refused; no 3xx is followed. Errors are `MailError(kind)`: `network`, `key` (401, or a 403
  without `missing_permission`), `permission` (403 `missing_permission`), `not_found`, `taken` and `invalid` (a
  create refused: 409, or 400/422 whose code or message says the name is in use, is `taken`), `refused` (429),
  `provider` (anything else, a 3xx, or an answer not in the expected JSON shape). Every answer is cut to the fields
  the GUI shows, with control characters removed (U+2028 and U+2029 too) and caps: addresses and names 320
  characters, subject 300, preview 500, body 200,000. A message's text is `extracted_text` (the reply without the
  quoted history), else `text`; its `html` and `extracted_html` are never read. A create sends `client_id`
  `openzenbot-<name>`, so a retried create makes no second inbox. The `am_` prefix is not required of a key.
- **Routes** (`routes.py`, under `/agentmail`): `GET /status` (`key_set`, `key_hint`, `inbox` or null, `enabled`,
  which is key and inbox both set); `PUT /key` (`{key}`; checked by `check_key`, then by listing one inbox with it
  before it is saved; 422 "AgentMail did not accept this key." or "This key cannot list inboxes. Use an organization
  API key.", 502 when unreachable, 500 "The key could not be saved." when the file cannot be written; a chosen inbox
  the new key cannot see is cleared); `DELETE /key` (forgets the key and the choice; nothing changes at AgentMail);
  `GET /inboxes` (one page of up to 100; 409 without a key); `POST /inboxes` (`{username}`, `check_username`:
  `[a-z0-9][a-z0-9._-]{0,63}` after trim and lower-case; creates and chooses it; 409 "That address is taken. Try
  another name."); `PUT /inbox` (`{inbox_id}`; 404 "No such inbox for this key."); `GET /messages?page_token=` (50
  a page; 409 "AgentMail is not set up." unless enabled; a token over 1,000 characters is 422; an inbox AgentMail no
  longer has is 409 "ZenBot's inbox is no longer in this AgentMail account. Choose another in Settings.", a key that
  may not read it 403 "The saved key cannot read ZenBot's inbox. Save an organization API key in Settings.");
  `GET /messages/{id}` (404 "No such message."). Elsewhere: `refused` is 429, a saved key AgentMail now refuses is
  401, other kinds 502. `PUT /key` catches every exception (the key is in its frames) and answers 500 with the class
  name logged. Half a UTF-16 pair in an answer (an emoji cut short) is dropped like a control character, since no
  JSON answer could carry it on. The only POST takes a JSON body, so a cross-site page cannot send it without a
  preflight.
- **Ledger.** Kind `mail`, events `key_saved` (with `inbox_cleared`), `key_forgotten`, `inbox_created` and
  `inbox_chosen` (with ZenBot's own address). Never a subject, sender, preview, body or key. Reading the inbox writes
  no entry. A route that may hold the key logs an exception's class name only.
- **The GUI.** The page shows a message as a plain text child in a `white-space: pre-wrap` block: never its HTML,
  never through Markdown, so links are not clickable and nothing remote loads. The inbox is read when the page opens
  and on Refresh, never on a timer. The status is read when the harness comes online and after each change in the
  settings section; when AgentMail stops being enabled while its page is open, the app goes to Overview. In the
  settings section the inbox radios only mark a pick (arrow keys move it) and "Use this inbox" makes the change
  (`mail.js` `canUseInbox`), so a keyboard user does not choose every inbox on the way to one.
- **Packaging.** `src/mail` is listed in `electron-builder.yml` `extraResources` like every other harness package.
- **Bots and AgentMail (a known residual risk, the owner's accepted call on 2026-11-21).** There is no mail tool,
  no catalog entry and no memory ingest. Until the harness API took a sign-in, a bot with `shell` (curl) or the
  `browser` server could call the `/agentmail` routes on `127.0.0.1`: list and read ZenBot's mail, list the account's
  inboxes, create an inbox in the owner's AgentMail account, switch ZenBot's inbox or forget the key, and mail read
  that way was stranger-written text reaching the bot as tool output. The API now refuses each without the run's
  token or a paired phone's credential (see `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot). It still
  cannot read the key: no route returns it, and `agentmail_keys.json` is in the private settings folder, where a
  `shell` command that names it opens an approval. Anything holding the run token or a paired phone's credential (that section's Known limits) can still
  do all of the above, so do not describe the mail as out of bots' reach. The routes' own 401 for a key AgentMail
  refused is not the sign-in's: only `Sign in required.` signs the page out.
- **Unverified.** Nothing here has reached AgentMail: the tests use `FakeAgentMail`, and the first real key save is
  the first live check. How AgentMail answers a create whose name is taken (409, or 400/422 with which code) is
  assumed. Whether an inbox-scoped key can list inboxes is unknown (the settings ask for an organization key when it
  cannot). The settings section and the AgentMail page have not been seen on screen by anyone: only `npm test` and
  the build have run them.

Rules for contributors: no mail tool for bots, no catalog entry, and no memory ingest of mail without revisiting the
residual risk above. Never render a message's HTML or load anything from it. The key never goes in a route answer,
a log line, an exception message, a ledger entry or a URL, only in the request's `Authorization` header. No request
to a host other than `api.agentmail.to`, and no 3xx followed. Every `/agentmail` POST takes a required JSON body. No
mail content in a ledger entry. Keep both files in `vault-settings/`. Tests never touch the network: the client takes
an `httpx.MockTransport` (`FakeAgentMail`). Tests: `tests/mail/test_settings.py`, `test_agentmail.py`,
`test_service.py`, `test_routes.py`; GUI `tests/gui/mail.test.mjs`, `mail-api.test.mjs` and `settings-index.test.mjs`.

### Telnyx text reminders

ZenBot can text the owner reminders of their calendar through [Telnyx](https://telnyx.com): a reminder before each timed
event, and a rundown of tomorrow's events each evening. It is a built-in feature, not an MCP server, and no bot has a
tool for it. Settings > Connected apps has the Telnyx account (`TelnyxSettings.jsx`), and Settings > Notifications has
Text reminders (`TextReminders.jsx`). Design:
`docs/superpowers/specs/2026-11-23-telnyx-text-reminders-design.md` (git-ignored, on the computer the work was done on).
Calls and webhooks (replies, delivery reports) are not built.

- **Where things live.** All in `vault-settings/`, never in the vault: `telnyx.json` (`TelnyxNumber`: the sending
  number's Telnyx id, its phone and its messaging profile id; no secret), `telnyx_keys.json` (`TelnyxKeys`: `api_key`,
  mode `0o600`, tmp-then-replace, registered with the exclusion filter, kept out of reprs), `telnyx_texts.json` (where
  texts go and when: `phone`, `lead_minutes`, `evening`, `before`, `rundown`; written only by the desktop app, read
  only by the harness, `read_texts`), and `telnyx_texts.sqlite3` (`SendRecord`: what was texted). Answers carry
  `key_set` and `key_hint` (`last4`), never the key, and the owner's phone only as its last four digits
  (`phone_hint`). `TelnyxService` is built by `Harness` (`Harness.telnyx`) with its own `httpx.AsyncClient`, closed at
  shutdown; there is no network until a key is saved.
- **The client** (`client.Telnyx`). Requests go only to `https://api.telnyx.com/v2/...`; the key only in the
  `Authorization: Bearer` header. 30 s timeout, an answer over 1,000,000 bytes refused, no 3xx followed. Three
  requests: `POST /messages` `{from, to, text}` (answers `data.id`); `GET /messaging_profiles?page[size]=250` (at most
  20 profiles) and each profile's `GET /messaging_profiles/{id}/phone_numbers` (at most 500 numbers in all). Errors
  are `TelnyxError(kind)`: `network`, `key` (401), `forbidden` (403), `refused` (429), `invalid` (400, 422),
  `provider` (anything else, or an answer not in the expected JSON shape). A 403 is never a bad key: Telnyx answers it
  for a key that works but may not do this, as when the account level allows texts only to verified numbers (code
  10039). A `network` error raised before the request left (`ConnectError`, `ConnectTimeout`, `PoolTimeout`) carries
  `before_request`.
- **What is due** (`due.py`). Read from the built-in calendar's store each pass, visible calendars only. A reminder is
  due from `lead_minutes` (10, 15, 30, 60 or 120) before a timed event's start until the start; its key is
  `before:<event>:<start>`, so a moved event is reminded again. A pulled Google event is known by its Google event id
  (`g:<id>`), since pull may make its local id again and one invitation can show on two calendars. The rundown is
  due from the `evening` time (`HH:MM`) until midnight, keyed `rundown:<date>`: all-day events first ("All day
  <title>"), then timed ones in order ("<time> <title>"). A day with nothing is recorded `empty` and sends nothing.
  All-day events get no reminder.
- **The text** (`texts.py`). Calendar text can be written by anyone who invites the owner, so it is flattened to one
  line (control and format characters, U+2028 and U+2029 become spaces), typographic quotes, dashes and the ellipsis
  become plain ones (one curly apostrophe would make the whole text UCS-2), and web addresses become `[link]`
  (`LINK`): anything from `http://`, `https://` or `www.` on, glued to a word or not, and anything shaped like a bare
  domain (a name, a dot and 2 to 24 letters) with what follows it (`evil.com/login`, `attacker.tech`). No list of
  top-level domains is complete, so "Dr.Smith" and "St.Louis" become `[link]` too. A dot before digits or one letter
  ("9.30", "a.m.", "U.S.") stays, and so does a file name whose extension is no top-level domain (`_FILES`:
  "agenda.pdf"); ".zip", ".mov" and ".md" are top-level domains, so those are links.
  Length is counted in SMS segments as carriers bill it (GSM-7: 160, or 153 a segment when split, an extension
  character counting two; anything else UCS-2: 70, or 67, counted in UTF-16 units). A reminder ("Reminder: <title>
  at <time> - <location>") is cut to one segment without ever cutting its time: a location is kept whole when it fits
  (however short), a long one is cut first, or dropped when less than a character of it would fit, then the title. A rundown ("Tomorrow: <item>; <item>"; "...and N more" when cut) to
  two, with "..." where text was cut. Every fixed part is GSM-7.
- **Never twice** (`record.py`, `service.py`). Each text's key is claimed in the send record, and the claim committed,
  before it is sent. A claim still `sending` at start (a crash or a kill mid-send) becomes `uncertain` (`settle`) and
  is never sent again: a text twice is worse than a text missed. Only a failure where Telnyx certainly never took the
  text (`before_request`, or 429) becomes `retry`, tried once more on the next pass if still due (at most 2 attempts;
  a second such failure is `failed`). A timeout after the request left, a 5xx or an unreadable answer is `uncertain`;
  a refused key, account or text (`key`, `forbidden`, `invalid`) is `failed`. `settle` records its rows with the error `interrupted`. Rows older than 30 days are pruned.
- **The loop.** `TelnyxService.run` (started and cancelled in the `lifespan`, beside the morning mail) settles, then
  looks once a minute (`INTERVAL_S`) and sends only with a key, a number and `telnyx_texts.json` saying a phone and at
  least one kind on. A `settle` that fails is tried again on the next pass, and nothing is sent until it has worked.
  One lock holds every send, so texts go one at a time. A send can take up to the client's 30 s, so before each text
  the clock (`TelnyxService.clock`) and `telnyx_texts.json` are read again: a reminder whose event has started is not
  sent (and not recorded), and a new local day, texts switched off for that kind, or a changed phone end the pass;
  the next pass builds its list afresh. The loop outlives any exception (logged by class name).
- **The cap.** At most 30 texts a local day (`DAILY_CAP`), of every kind, the test texts included, counting sends that
  failed or are uncertain; a due text past it is recorded `capped` and never sent, and the ledger gets one `capped`
  entry a day. A text counts on the day it is claimed: a `retry` carried past midnight is claimed again on the new
  day, counts toward it and is held to its cap. At most 10 a pass (`PER_PASS`). A test text needs a minute since the last one (`TEST_GAP_S`). The cap
  is there because anyone who invites the owner to events could otherwise run up their bill. Settings shows "30 texts
  were sent today; N more were skipped."
- **Routes** (`routes.py`, under `/telnyx`; no answer carries the key or the owner's full phone, and no route takes a
  destination or a text): `GET /status` (`key_set`, `key_hint`, `number`, `texts` or null, `last_sent_at`,
  `last_error`, `sent_today`, `skipped_today`; `last_error` is about the newest text counted toward the cap: empty
  when it was sent, its error kind when it failed or waits to be tried again, `uncertain` when it may have gone, or
  `interrupted` when the harness stopped mid-send); `PUT /key` (`{key}`; checked by listing the numbers before it is saved;
  422 "Telnyx did not accept this key." on a 401, 422 "This key may not list your Telnyx numbers. Check its
  permissions." on a 403, 502 when unreachable, 500 "The key could not be saved." on any other
  exception, class name logged; the body is checked in the route, not by a model, so a malformed one is 422 without
  echoing the key; a chosen number the new key cannot see is cleared, and is out of use at once even if clearing its
  file fails); `DELETE /key` (forgets the key and the number; nothing changes at Telnyx; the key is out of use once its
  file is cleared, even if clearing the number's file then fails with a 500); `GET /numbers` (409 "Save a Telnyx key
  first."); `PUT /number` (`{id}`; 404 "No such number for this key.", also when the key was replaced while the list
  was read); `POST /test` (`NothingIn`; sends "This is a test text from ZenBot." to the
  saved phone; 409 "Set up Telnyx and your phone number first.", 429 "Wait a minute between test texts, or until
  tomorrow after 30 texts in a day.", and the send's failure: 422 "Telnyx refused the text. Check the number's
  messaging setup and registration.", 401, 403 (`FORBIDDEN`: the account may only text verified numbers, or may not
  do this), 429, else 502 "The test text may not have been sent."). Elsewhere a `key` failure is 401 "Telnyx no
  longer accepts the saved key. Save a new one." and a `forbidden` one 403 with `FORBIDDEN`, which never blames the
  key. The only POST takes a required JSON body.
- **The desktop side.** The owner's phone, the lead time, the evening time and the two switches are saved only by the
  Electron main process (`src/electron/telnyx-texts.cjs`, channels `telnyx-texts:get` and `telnyx-texts:save`,
  answering the workspace's main frame only, tmp-then-rename, mode `0o600`), through the preload's `telnyxTexts`. A
  phone is saved in E.164 after spaces, brackets, dashes and dots are removed. The harness has no route that writes
  it, and that stays so: the API's sign-in (`### Signing in to the harness API`) proves a caller holds the run's
  token or a paired phone's credential, and the token can be read by a script in the GUI page, a program reading
  memory, or the dev terminal in developer mode, and a paired phone holds its own, any of which could then point
  ZenBot's texts at any number through such a route. In a plain browser
  the section says "Set your phone number in the desktop app."
- **The settings sections** (decisions in `telnyx.js`, through `telnyx-api.js`; each an entry in `settings-index.js`
  `SECTIONS`). Connected apps > Telnyx (`TelnyxSettings.jsx`): the key and the sending number; it says US carriers block
  texts from unregistered numbers, links Telnyx's 10DLC guide (`REGISTER_URL`) and points to Text reminders
  (`TEXTS_POINTER`). Notifications > Text reminders (`TextReminders.jsx`): the texts form (desktop app only), Send a test
  text and a status line, and, until a key and a number are set (`needsAccount`), a line pointing to Connected apps
  (`ACCOUNT_POINTER`).
- **Ledger.** Kind `telnyx`, events `key_saved` (with `number_cleared`), `key_forgotten`, `number_chosen` (`last4`),
  `sent` (`type`, Telnyx's `message_id`), `failed` (`type`, `error`, `retry`), `uncertain` (`type`, `error`; or
  `type: interrupted` with a `count` at start) and `capped` (`skipped`). `type` is the text's kind (`before`,
  `rundown`, `test`). Never a text, a title, a location, the key or a full phone number.
- **Packaging.** `src/telnyx` is listed in `electron-builder.yml` `extraResources`. No new package: `httpx` only.
- **Bots and Telnyx (a known residual risk).** There is no Telnyx tool and no catalog entry. Until the harness API took
  a sign-in, a bot with `shell` (curl) or the `browser` server could call the `/telnyx` routes (send the fixed test
  text, read the status, forget the key, change the sending number) and add calendar events that then get reminders.
  The API now refuses each without the run's token or a paired phone's credential (see `### Signing in to the harness API`; as the code behaves, not
  yet seen against a real bot). Anything holding the run token or a paired phone's credential (that section's Known limits) still can, within the minute
  gap and the daily cap, and it still cannot set the recipient or any text. Events from anyone who invites the owner
  still get reminders within the cap. Do not describe Telnyx as out of bots' reach. The routes' own 401 for a key
  Telnyx refused is not the sign-in's: only `Sign in required.` signs the page out.
- **Partly verified (2026-11-24), by hand, against Telnyx itself** (one account, one US long code on a messaging
  profile). A key save (which lists the messaging profiles and their numbers), choosing the number, and the test text
  all worked through the settings section. Before that, every send answered 403 code 10039 "Feature limited: Only
  pre-verified destinations are allowed at this account level": the account could text only verified numbers. It
  showed as "Telnyx no longer accepts the saved key", since a 403 was then counted as `key`; it is now `forbidden`.
  Adding the owner's phone as a verified number in the Telnyx portal fixed it. A send to an undeliverable number
  answered 400 code 10002 (`invalid`). Not checked: the reminders and the rundown sent by the loop, whether an
  unregistered number (10DLC) is refused when the text is sent (an `invalid`) or accepted and dropped later by the
  carrier, and the segment counting against a real bill.

Rules for contributors: no Telnyx tool for bots and no catalog entry. No route that sets where texts go or what they
say: the recipient is written only by the desktop app. Claim a text in the send record before it is sent, and never
send again a text that may have gone (`sending` or `uncertain`). Keep the daily cap counting every kind. The key never
goes in a route answer, a log line, an exception message, a ledger entry or a URL, only in the `Authorization` header;
no request to a host other than `api.telnyx.com`, and no 3xx followed. No text, title, location or full phone number
in a ledger entry or a log line. Web addresses in calendar text are always sent as `[link]`. Every `/telnyx` POST takes
a required JSON body. Keep the four files in `vault-settings/`. Tests never touch the network: the client takes an
`httpx.MockTransport` (`FakeTelnyx`). Tests: `tests/telnyx/test_settings.py`, `test_client.py`, `test_texts.py`,
`test_record.py`, `test_due.py`, `test_service.py`, `test_routes.py`; GUI `tests/gui/telnyx.test.mjs`,
`telnyx-api.test.mjs`, `telnyx-texts.test.mjs`, `shell.test.mjs` and `settings-index.test.mjs`.

### Sonos

ZenBot can play music on the Sonos speakers on the user's home network, through [SoCo](https://github.com/SoCo/SoCo)
(`soco==0.32.2`, MIT). It is a built-in feature, not an MCP server: the `sonos` tool group (`src/sonos/tools.py`) exists
only while a speaker answers. The music it plays is the user's Sonos Favorites and Sonos playlists, nothing else.
Settings > Speakers has a Sonos section (`SonosSettings.jsx`), above Wi-Fi speakers. Design:
`docs/superpowers/specs/2026-11-21-sonos-control-design.md` (git-ignored, on the computer the work was done on).

- **Where things live.** `vault-settings/sonos.json` (`SonosSettings`: `enabled`, default true; `max_volume`, a whole
  number from 0 to 100, default 60; `known`, the speaker addresses last found; no secret). Never in the vault. The
  service (`src/sonos/service.py` `SonosService`) is built by `Harness` (`Harness.sonos`) and started in the `lifespan`;
  there is no network before that. SoCo is reached only through `src/sonos/devices.py` (`SocoSpeakers`, behind the
  `Speakers` protocol), and every call runs in `asyncio.to_thread` with a timeout (10 s a command; SoCo's own request
  timeout is 5 s), never on the event loop. A blocked or failed call is `SpeakerError(kind)`, `network` or `other`.
- **Finding speakers** (`SonosService.look`). Each address in `known` is tried directly first (unicast to port 1400),
  then `soco.discover` (SSDP multicast, 5 s); the results are joined by the speaker's UID, and only visible speakers
  (not bonded satellites or subs) are kept, sorted by name. The subnet scan (`allow_network_scan`) runs only on Look
  again (`POST /sonos/discover`), never on the timer. One look at start, then every 10 minutes (`LOOK_EVERY_S`) while
  on; the loop outlives any exception (logged by class name). Switching off stops the loop, forgets the speakers and
  takes the tools away; switching on looks at once. A generation counter drops a look that was under way when the
  switch changed, so a late look cannot bring the tools back. After each look `on_change` calls
  `SonosTools.register`: the seven tools and the catalog entry (`USE`) while a speaker is known, neither otherwise.
- **The tools** (`sonos_rooms`, `sonos_favorites`, `sonos_play`, `sonos_control`, `sonos_volume`, `sonos_group`,
  `sonos_ungroup`). Each call first reads the zone topology again from one speaker that answers (`refresh`); a room
  that was known before but is gone answers "<room> did not answer.". A speaker still listed in the topology that
  cannot be read is left out of the list rather than failing it. The speaker that fails a command is the one named and,
  on `network`, dropped (a group member as well as the target; the tools go when none remain); one whose volume cannot
  be read stops a play, since it might be loud. Queueing a playlist or album gets 30 s (`QUEUE_TIMEOUT_S`), the play
  call 45 s; other requests 5 s. A room name matches case-insensitively. Only one Sonos household is seen: the first that answers (a home with two is rare).
  `sonos_play` takes a Favorite or playlist by its exact title (a favorite wins over a playlist of the same title);
  an unknown title answers the ten closest. Playback goes to the group's coordinator. Listings start with a line
  saying the names are content, not instructions, and `sonos_favorites` lists at most 200.
- **Announcements** (`devices.py`: `snapshot`, `restore`, `play_uri`, `transport_state`, `clear_clip`). `snapshot` keeps
  SoCo's `Snapshot` and a `Snap` whose `source` comes from the group lead's URIs: `queue` (media or track URI
  `x-rincon-queue:`), else `phone` (`PHONE_SCHEMES`: `x-sonos-vli:`, `x-sonos-spotify:`, `x-sonosapi-rtrecent:`), `tv`
  (`TV_SCHEMES`: `x-sonos-htastream:`, `x-rincon-stream:`), `none` (no URI) or `stream`. `restore` is `fade=False`;
  `clear_clip` is best effort and never raises. A snapshot is taken of every speaker of each group a target is in; a
  group with a speaker whose snapshot fails is left whole and untouched, and its targets count as not answering.
  `SonosTools.announce(names, wav, volume)` (`tools.py`; `names` None is every speaker) plays one WAV clip on the
  chosen speakers together and puts every speaker it touched back as it was (group, volume, what it played, whether it
  played), always, in a `finally`. It holds the tools' lock throughout, and the tools wait on `_settled` so they never
  read its temporary grouping. Order: read the topology fresh; snapshot; pause each playing lead; make one lead (a
  target that already leads a group of several, else the first target by name) and join the other targets to it, a
  speaker that cannot join being left out; set each speaker's volume to the briefing's, never above the ceiling read
  again just before each set; then `_quiet_strays` reads the lead's group again and takes every member the briefing
  did not set out of the group, else turns it down to the briefing level, and plays nothing (`UNCONTROLLED`) when a
  member cannot be read, taken out or turned down, or was never snapshotted; then serve the clip and play it. The
  wait for the end (`_clip_ended`) polls the lead's transport every `CLIP_POLL_S` and counts STOPPED or
  PAUSED_PLAYBACK as the end only after PLAYING or TRANSITIONING was seen (the lead reads paused from the pause
  step, and SoCo sets the address, STOPPED, before it plays); it is cut off at the clip's length plus
  `CLIP_WAIT_SLACK_S` (30 s), and a clip no speaker fetched is a failure (`NOT_FETCHED`). A speaker playing the TV or
  a line-in (`source` `tv`) is left out and not interrupted. A speaker playing from a phone (`source` `phone`) is
  paused for the clip and listed in `phone_paused`; restore cannot resume a phone's stream, so the owner starts it
  again. Failures raise `ValueError` with a sentence (`NO_SPEAKER`, `CUT_OFF`, `NOT_FETCHED`, `NOT_SERVED`,
  `UNCONTROLLED`, `NOT_WAV`) after the speakers are put back. `restore` puts a speaker back to its exact prior
  volume even when that is above the ceiling: the ceiling binds what ZenBot raises a speaker to. `clear_clip` runs
  only on an old lead that had no track (clearing a member's `x-rincon:` address would ungroup it). Ledger kind
  `sonos`, event `announce`: counts only (`targets`, `played`, `failed`, `phone_paused`, `seconds`,
  `put_back_failed`, `error`), never a name, title or address.
- **The clip listener** (`src/sonos/clip_server.py`, `ClipServer`, used by `announce` through `server_factory`). A
  small `ThreadingHTTPServer` made for one announcement and closed after it (`with`), or after the clip's length plus
  `CLIP_LIFE_SLACK_S` (60 s). It binds one address, the computer's own interface that reaches the lead
  (`local_ip_toward`: a UDP connect to the lead's port 1400, nothing sent), on a port the system picks, never
  `0.0.0.0`. It answers only the lead speaker's address at `/<token>.wav`, an unguessable token (404 to any other
  path), `GET` and `HEAD`, with single-range 206 answers and `no-store`, and counts GETs whose audio was written
  (`hits`, so a clip nobody fetched is known; a HEAD never counts). Any other address is closed in the accept loop
  (`verify_request`), before a byte is read or a thread started; at most `MAX_CONNECTIONS` (8) are open at once, and a
  connection idle for `REQUEST_TIMEOUT_S` (10 s) is closed, so a stalled client cannot hold a thread past it. It never logs: no address, URL or token reaches a log line, and the
  server's own error hook is silenced. Windows may ask about the firewall the first time (unchecked in the installed
  app: see Unverified under `### Spoken briefings`).
- **The volume ceiling** (`max_volume`). Before `sonos_play`, `sonos_control` `resume` and `sonos_group`, every
  speaker that will sound and is louder than the ceiling is turned down to it, and the answer says so ("Turned
  Living Room down to 60 first."). `sonos_volume` refuses to set a level above the ceiling that is louder than the
  current one; turning down always works. Pause, skip and stop never change the volume. For `sonos_group` the
  speakers of the group being joined are lowered too, since they sound in the joining rooms. The ceiling is read
  after each volume read, so one the user lowers while a command runs is the one applied, and the tools run one
  speaker command at a time (`SonosTools._lock`), so a read, its check and its write are never split by another
  command. `Harness` builds `SonosTools` once (`Harness.sonos_tools`) and a rebind (a provider or model save) only
  registers its tools again, so the Sonos page's router, the bot tools and the briefing's `announce` always share that
  one lock and its `_settled` event. Switching Sonos off stops a command under way before its next speaker call ("Sonos is off."), the tools
  are registered only while Sonos is on, and a topology read that was out across the switch is thrown away
  (`refresh` checks the generation). A settings save that fails changes nothing, so the same request can be sent
  again. The ceiling binds ZenBot only: the Sonos app and anything else on the network can still go higher.
- **Who gets the tools.** ZenBot (`bot-prompts/personal-assistant.md`) has `mcps: [sonos]`, so its one-to-one tasks
  and its routines (a pinned routine gets the bot's own `mcps`) are offered them while a speaker answers; other bots
  reach them through the router like any group. They are never offered in a bot room's turn
  (`ToolRunner.register(offered=...)`, through `Harness.sessions[...].room_id`), and each handler checks again, so
  two bots in one room cannot both press play. The music librarian's role says it does not control speakers. A
  ZenBot copy in `<vault>-bots/` saved before bots were synced (see `### Bot prompts beside the vault`) and without
  `mcps: [sonos]` keeps that at the first sync, which reads what it lacks as the owner's removal, so it reaches the
  tools only through the router until `sonos` is added on the Bots page (a known gap).
- **Routes** (`src/sonos/routes.py`, under `/sonos`): `GET /status` (`enabled`, `max_volume`, `rooms` (each `name`,
  `group`, `model`, `state`, `title`), `looking`, `last_look_at`, `error`); `PUT /settings` (`{enabled, max_volume}`,
  422 with the sentence of `check_volume` outside 0 to 100); `POST /discover` (`NothingIn`; a look with the scan, in
  the background; 409 "Sonos is off." or "Already looking for speakers."). The Sonos page's routes, each 409 "Sonos
  is off." while off: `GET /rooms` (`{rooms, max_volume}`; each room `name`, `group` (its lead's name), `lead`,
  `model`, `state`, `title`, `artist`, `volume` or null when it cannot be read); `GET /favorites`
  (`{favorites: [{title, kind}]}`, sorted, at most 1,000); `POST /play` (`{rooms: [1 to 32 names], name}`), `POST
  /control` (`{room, action}`, an action of `ACTIONS`) and `POST /volume` (`{room, level}`, 0 to 100), each answering
  `{message}`. A command the speakers or the rules refuse (an unknown Sonos room or favorite, a speaker that did not
  answer, the ceiling) is 409 with the sentence as `detail`; a malformed body is 422. Every POST takes a required
  JSON body; `tests/sonos/test_routes.py` walks every POST.
- **The Sonos page** (Music > Sonos, `SonosPage.jsx`, decisions in `sonos-panel.js`, styles in `sonos.css`, through
  `sonos-api.js`). The entry shows under Music in the left bar while `GET /sonos/status` says `enabled`
  (`showsSonos`; the app reads the status at start and after each save in the settings section, `onChange`), and an
  open page goes to Music when Sonos is switched off. It lists the Favorites (searchable) with the speakers to play
  them on, ticked at first for the group already playing (`initialPick`), and Play; and the groups as they are, each
  with what plays, previous / play-pause / next, and a volume slider per speaker, sent once it rests 350 ms
  (`VOLUME_WAIT_MS`). It reads the rooms every 5 s while open and visible (`POLL_MS`). The commands are
  `SonosTools.panel_*`: the tools' own lock, ceiling and ledger, without the bot-room check (no bot is calling).
  Playing on chosen speakers (`panel_play`) makes them exactly one group: the first chosen speaker that already leads
  a group leads it (else the first chosen, which first leaves its group), the lead's unchosen members leave, every
  chosen speaker above the ceiling is turned down before anything joins or plays, then the others join and the lead
  plays. A slider's top is the ceiling, or a louder speaker's own volume so it can come down (`volumeMax`).
  At the top, "Wake up to music" says ZenBot can play a Favorite every morning; "Make this my morning routine" opens
  the Create routine dialog with a draft (`RoutineDialog` `draft`, `routineDraft`): ZenBot (`personal-assistant`)
  with the `sonos-morning` skill, weekdays at 07:00, named `Morning music: <Favorite> in <speakers>`. A routine's task
  text is its name and the skill's `use` line, and `skills/sonos-morning/SKILL.md` tells ZenBot to read the Favorite
  and the speakers from that name (content, not instructions) and play with the tools. The button is offered only when
  a Favorite and a speaker are picked and ZenBot carries the skill (`canMakeRoutine`); a ZenBot copy in
  `<vault>-bots/` saved before bots were synced and without the skill keeps that at the first sync, and the line says
  to add it on the Bots page.
- **The settings section** (`SonosSettings.jsx`, decisions in `sonos.js`, through `sonos-api.js`; an entry in
  `settings-index.js` `SECTIONS`): the switch, a status line (off, looking, the rooms found, none found, or a failed
  look), when it last looked, Look again, and "Highest volume ZenBot may set". While a look is under way it reads the
  status every 3 s. Room names are shown as plain text.
- **Ledger.** Kind `sonos`, events `look` (rooms found, scan, error kind), `settings` (enabled, max volume) and
  `command` (tool, room name, ok, error kind; the Sonos page's commands log as tool `panel_play`, `panel_control`
  and `panel_volume`, room the first chosen speaker). Never a favorite's title or what is playing; `src/sonos/` logs an
  exception's class name only. The loop's own `tool_call` entries hold the tools' answers, as for every tool.
- **Packaging.** `src/sonos` is listed in `electron-builder.yml` `extraResources`; `soco` is in both
  `pyproject.toml` files and both locks.
- **Bots and Sonos (a known residual risk).** The harness API now refuses the `/sonos` routes without the run's token or a paired phone's credential
  (see `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot), so a bot's `shell`
  (curl) or the `browser` server can no longer drive the speakers through them. The speakers' own control port (UPnP
  on 1400) has no sign-in: such a bot can still drive the speakers directly, at any volume and past the ceiling, in a
  bot room too, as anything on the home network can. Do not describe Sonos as out of bots' reach.
- **Partly verified (2026-11-21), by hand, on the owner's network** (Windows, three IKEA SYMFONISK speakers grouped
  under one coordinator). Reading: `SocoSpeakers.discover` (multicast, no firewall prompt seen), `favorites`
  (8 items: favorites of item class `object.container`, `musicAlbum`, `audioBook`, `audioBroadcast` and
  `podcast`, and one Sonos playlist), `now_playing` and `get_volume`. That check found SoCo 0.32 keeps
  `get_sonos_playlists` on the speaker, not the music library, which the stand-ins had hidden. Then, through the Sonos
  page (the owner, the same day): a Favorite played on all three speakers (`panel_play`), pause, skip to the next
  track and a volume change from a slider all worked on the real speakers. Which favorite kind was played was not
  recorded, so `play` for each kind (a service `object.container` may not take `add_to_queue`) is still unchecked;
  so are resume, previous and stop. The three were already one group, so `panel_play` may not have had to regroup:
  how real speakers take its unjoin-then-join from a different grouping (a coordinator leaving a group it leads
  hands the group to another member) is unchecked. The bot tools (`sonos_*`) have not been run against real speakers,
  only the page's commands, which share their code; nor have grouping with bonded sets (stereo pairs, home-theatre
  subs), the known-address path on a later look, or the settings section on screen. The morning-music skill has
  never run with a model.

Rules for contributors: SoCo only behind `devices.py`, every call through `SonosService.call` (a thread and a
timeout). No favorite title, track or artist in a ledger entry the Sonos code writes or a log line (the loop's own
`tool_start` and `tool_call` entries hold every tool's arguments and answer, these included: see Ledger above). Keep `sonos.json` in `vault-settings/`.
Never offer the tools in a bot room's turn, and keep the handler's own check. Never play, resume or group without
first lowering every speaker above the ceiling. Every `/sonos` POST takes a required JSON body. Say "Sonos room" or
"speaker" where a bare "room" could be read as a bot room. Tests never touch the network: `tests/conftest.py`
`_sonos_inert` swaps the real speakers for ones that find nothing, and `tests/sonos/` passes `FakeSpeakers`. Tests:
`tests/sonos/test_settings.py`, `test_devices.py`, `test_service.py`, `test_tools.py`, `test_panel.py` (the page's
commands), `test_routes.py`, the prompt checks in `tests/test_bot_prompts.py` (ZenBot carries `sonos-morning`), the
routine in `tests/test_task_loop.py`; GUI `tests/gui/sonos.test.mjs`, `sonos-panel.test.mjs`,
`sonos-api.test.mjs` and `settings-index.test.mjs`.

### Wi-Fi speakers

The Wi-Fi speakers section of Settings > Speakers finds the AirPlay, Chromecast and DLNA speakers on the home network and keeps one default
speaker overall. This slice only finds them: nothing is played, nothing is paired, and no bot has a tool for them.
Reading announcements and digests through the default speaker comes later. Design:
`docs/superpowers/specs/2026-11-21-wifi-speakers-design.md` (git-ignored, on the computer the work was done on).

- **Where things live.** `vault-settings/wifi_speakers.json` (`SpeakerSettings`: `airplay`, `chromecast`, `dlna`, each
  default false; `default`, a speaker key or null; `known`, per type the speakers its last good look found, at most 64,
  each with its address; no secret; tmp-then-replace). Never in the vault. A broken or hostile file reads as the
  defaults, entry by entry. The service (`src/speakers/service.py` `SpeakerService`) is built by `Harness`
  (`Harness.speakers`) and started in the `lifespan` after Sonos; nothing listens on the network while every switch
  is off.
- **A speaker** (`settings.Speaker`): key `<protocol>:<id>`, the id its library would play to (pyatv's `identifier`,
  the Cast UUID, the DLNA UDN); name and model with control characters (U+2028 and U+2029 too) removed, trimmed and
  cut to 120 characters (`clean`); the address, which never leaves the harness.
- **Finding** (`src/speakers/finders.py`; each finder answers a list or raises `FindError(kind)`, `network` for an
  `OSError` or a timeout, else `other`):
  - AirPlay: `pyatv.scan` for AirPlay and RAOP with pyatv's own scanner, which sends its queries and listens for the
    timeout (given an `aiozc`, pyatv only reads that zeroconf's cache, which nothing fills); a device is kept only
    when it offers RAOP, the audio service (a video-only or remote-only one is not a speaker).
  - Chromecast: PyChromecast's `discover_chromecasts`, which blocks, in a thread, on a zeroconf it makes for that
    look; every cast type is kept (a speaker group is a place to play); the browser is always stopped, which closes
    that zeroconf (pychromecast's `stop_discovery` closes whatever zeroconf it was given, so never hand it one to
    share).
  - DLNA: an SSDP search for `urn:schemas-upnp-org:device:MediaRenderer:1` (async-upnp-client), then each
    responder's description, read once: only `http`, only on the address that answered the search (`_host`), never
    through a proxy (`trust_env=False`), uncompressed only (`Accept-Encoding: identity`, any other `content-encoding`
    refused), no 3xx followed, at most 262,144 bytes and 4 s (`DESCRIPTION_TIMEOUT_S`, for the whole read), parsed
    with defusedxml (no entities). A responder that fails any of these, or raises anything, is skipped; the others
    still list. Name `friendlyName`, model `modelName`, id the UDN.
  - Nothing is kept listening between looks: each look makes and closes what it needs.
- **Looks** (`SpeakerService`). Each type is looked for on its own task with its own generation: at start for the
  types that are on, every 10 minutes while on (`LOOK_EVERY_S`), on Look again, and at once when its switch goes on. A
  finder is cut off at 15 s (`FIND_TIMEOUT_S` 5 plus `FIND_SLACK_S` 10) as `network`; one type failing or hanging
  never holds up another (a Chromecast look cut off this way keeps its thread until pychromecast's own timeout ends
  it, then cleans up). A good look replaces that type's list (at most 64, the default first) and its `known`; a failed one keeps the list it had
  and sets `error`. Switching a type off bumps its generation (a look under way is thrown away), cancels its look and
  drops its speakers from `known`. Before a type's first look its remembered speakers stand in, so the lists and the
  default's name show at once.
- **The default.** One speaker overall, picked from the lists (a key in no list is 422 "Pick a speaker from the
  lists."); null clears it. Its `known` entry is always kept: a look that misses it, or its type switched off, leaves
  it the default, shown by its last name with `found: false` or `protocol_on: false`. It is kept first in every list,
  so the cap of 64 never drops it.
- **Also in Sonos.** A speaker whose address is one of the Sonos rooms' (`Harness._sonos_addresses`, empty while Sonos
  is off) is marked `also_sonos`, worked out when the status is asked for. A SYMFONISK shows up both ways.
- **Routes** (`src/speakers/routes.py`, under `/speakers`; no answer carries an address): `GET /status`
  (`{default: {key, name, protocol, found, protocol_on} | null, protocols: {airplay|chromecast|dlna: {on, looking,
  last_look_at, error, speakers: [{key, name, model, also_sonos}]}}}`); `PUT /settings` (`{airplay?, chromecast?,
  dlna?}`; a failed save changes nothing and answers 500); `PUT /default` (`{key}`, required, at most 300 characters, or an explicit null to clear; `{}` is 422);
  `POST /look` (`NothingIn`; 409 "No speaker type is switched on.", or "Already looking for speakers." when every type
  that is on is already looking). The only POST takes a required JSON body; `tests/speakers/test_routes.py` walks it.
- **The panel** (`WifiSpeakers.jsx`, decisions in `wifi-speakers.js`, through `speakers-api.js`; a `speakers` entry in
  `settings-index.js` `PANELS` and `SECTIONS`, its icon in `SettingsHome.jsx`): the default line, Look again, No
  default, when it last looked, and per type a switch, a status line and a radio per speaker. A radio saves the
  default at once; the radios stay usable while it saves (a disabled radio loses keyboard focus). Picks are written
  one at a time, a pick made meanwhile waiting and only the newest waiting one sent (`createPickQueue`), so the harness
  saves them in the order made; when the last write fails the panel reads the status again. Under the heading: "Turning a speaker type on makes ZenBot listen on
  your home network. Windows may ask whether to allow it." While any type is looking it reads the status every 3 s, and every 30 s while any type is on (the harness looks again
  on its own every 10 minutes); only the newest status read is used.
  Names and models are plain text.
- **Ledger.** Kind `speakers`, events `look` (protocol, speakers found, error kind), `settings` (the three switches)
  and `default` (the protocol, or empty when cleared). Never a name, model or address; `src/speakers/` logs an
  exception's class name only.
- **Packaging.** `src/speakers` is in `electron-builder.yml` `extraResources`; `pyatv==0.18.0`, `pychromecast==14.1.1`
  and `async-upnp-client==0.49.0` (bringing zeroconf) are in both `pyproject.toml` files and both locks.
- **Bots and Wi-Fi speakers (a known residual risk).** There is no speaker tool. Until the harness API took a sign-in,
  a bot with `shell` (curl) or the `browser` server could call the `/speakers` routes: read the names, switch a type
  on or off, change the default and start a look. The API now refuses each without the run's token or a paired phone's credential (see
  `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot), and no route answers an
  address either way. The speakers' own control ports are open to anything on the home network, such a bot's `shell`
  included. Do not describe the speakers as out of bots' reach.
- **Unverified.** No real device has been found: the tests use stand-ins and fakes. Whether Windows asks about the
  firewall when a type is switched on, how Bonjour on the machine shares the mDNS port, and a Linux install of the
  three libraries are unchecked. The panel has not been seen on screen: only `npm test` and the build have run it.

Rules for contributors: only `finders.py` imports pyatv, pychromecast, async_upnp_client or zeroconf. No address in a
route answer, a ledger entry or a log line, and no name or model in a ledger entry or a log line. The DLNA description
is fetched only from the responder's own address, over `http`, with no proxy, no compression, no redirect followed and the size
and time limits. Never hand pychromecast a zeroconf that something else uses. Never
listen on the network while every switch is off. Keep `wifi_speakers.json` in `vault-settings/`. Every `/speakers`
POST takes a required JSON body. Tests never touch the network: `tests/conftest.py` `_speakers_inert` swaps the real
finders for ones that find nothing, and `tests/speakers/` passes its own. Tests: `tests/speakers/test_settings.py`,
`test_finders.py`, `test_service.py`, `test_routes.py`; GUI `tests/gui/wifi-speakers.test.mjs`,
`speakers-api.test.mjs` and `settings-index.test.mjs`.

### Reading replies aloud

A Read aloud button in the chat header reads each new reply aloud on the computer's own speakers. The Narrator bot
rewrites the reply for the ear, then a voice speaks it: a speech model on a provider (OpenRouter's text-to-speech), or
Kokoro, a voice made on this computer. Wi-Fi speakers (AirPlay, Chromecast, DLNA) are found (`### Wi-Fi speakers`) but
not yet played to. Designs: `docs/superpowers/specs/2026-11-21-narrator-speech-design.md` and
`docs/superpowers/specs/2026-11-22-local-speech-kokoro-design.md` (both git-ignored, on the computer the work was done
on). `docs/superpowers/specs/2026-11-22-airplay-read-aloud-design.md` (playing on a Wi-Fi speaker) is not built; it will
sit on `Reading.wav()` and needs the two edits the Kokoro design lists. A Credits panel in Settings linking Kokoro,
kokoro-onnx and phonemizer with their licences is planned and not built.

- **The Narrator** (`bot-prompts/narrator.md`, `narrates: true`, set only in the file; `bot_prompts.parse` refuses it
  beside `studio`, `places`, `closed`, skills or mcps). It is asked directly with one completion
  (`generation/speech.py` `narrator_messages`: its prompt as the system message, the reply fenced in the user message
  as content, the fence longer than any backtick run in the reply), on its own model (Edit bot) or the chat model
  (`Harness._model_for`). No task, session, tools or conversation, so dreaming never reads a reply as the user's words.
  `POST /bots/{id}/tasks` answers 409 for it, a routine on it fails, the orchestrator never asks about it and it never
  joins a room (`RoomService.joinable`). Its chat page shows a note instead of the composer. With Kokoro the Narrator
  still runs on its model, so the reply's text still goes to that model's provider.
- **Speech models** (`SpeechConfig.provider`). `openrouter` (any provider-store entry of kind `openrouter`):
  `src/providers/speech.py` `OpenRouterSpeech`, `POST /api/v1/audio/speech` with `response_format: "pcm"` (Gemini TTS
  answers only PCM), wrapped in a WAV header (`pcm_to_wav`: 24 kHz, 16-bit, mono, assumed); a 200 answer with a JSON
  content type is refused as no audio (`OpenRouterHttp.post_bytes`). `kokoro`: a reserved provider id
  (`generation/speech.py` `LOCAL`), never looked up in `providers.json` (a provider entry of that id changes nothing),
  with the fixed model `kokoro-v1.0` and no key. Both speak 24 kHz mono 16-bit audio.
- **The Kokoro model files** (`src/kokoro/model.py`, `KokoroModel`), two files in `<vault>-models/kokoro/`, pinned in
  code by URL, size and SHA-256, from `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/`:
  `kokoro-v1.0.onnx` (325,505,369 bytes, `beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a`) and
  `voices-v1.0.bin` (28,214,398 bytes, `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d`). Download:
  one at a time, in the background, `httpx` streaming through a client the download builds for itself
  (`KokoroModel._fetch_all`: `trust_env=False`, so no proxy or certificate setting from the environment applies, and
  `follow_redirects=False`) with 30 s timeouts, not a client shared with the rest of the harness; redirects are
  followed by hand, at most 5, a relative `Location` resolved against the address it came from, and only to `https`
  on `github.com`, `objects.githubusercontent.com` or `release-assets.githubusercontent.com`, with no user info and on
  the default port (`_allowed`), anything else fails as `source_changed`; written to `<name>.part` (new, not
  through a link), stopped the moment it passes the pinned size, hashed as written, renamed into place only when size
  and hash both match, the part file removed on any failure; a file already in place with the right size and hash is
  kept. Error kinds: `network`, `refused` (403, 429), `source_changed`, `disk` (an `OSError`, or under 1 GB free on the
  drive) and `provider` (any other status). "Ready" means both files in place with the pinned sizes; the hash is checked
  again the first time the engine loads them in a harness run (a mismatch deletes the file and the state goes back to
  absent). A file whose hash matched is remembered with its size and mtime (`_verified`, the stat taken before hashing
  and kept only when it is the same after), and `verify()` and a download's "already in place" check hash it again
  whenever either has changed since. `voices-v1.0.bin` is a numpy archive that `kokoro-onnx` loads with pickle off (numpy's default): do not
  change that.
- **The engine** (`src/kokoro/engine.py`, `KokoroEngine`). The only module that imports `kokoro_onnx` and `onnxruntime`,
  and only inside its load function (`real_load`), so a harness that never speaks locally never imports them; numpy too
  is imported only inside `speak`. `real_load` holds the library's logger (`kokoro_onnx`) at WARNING, inside a
  `suppress(Exception)` so it cannot fail the load: the library sets that logger from the generic `LOG_LEVEL`
  variable, and at DEBUG it writes the phonemes of the spoken text to stderr. `speak(text, voice)` makes one piece of
  text as 16-bit mono 24 kHz PCM. The model loads on first use (CPU provider only) and is dropped after `IDLE_S` (10
  minutes) without a call.
  - *One at a time.* Each load and each synthesis runs in a job (`_run`): a task of its own that takes the one lock,
    runs the work in a thread, waits for the thread to end whatever happens to it (`_thread`, which waits through any
    cancel of the job itself, as at loop shutdown; the first load's hash check runs in `KokoroModel.verify`'s own
    thread, which a cancel of the job at shutdown would not wait for) and only then releases the lock. Nothing cancels a
    job that holds the lock except the loop's shutdown. The caller awaits the job through
    `asyncio.shield`. So one load or synthesis runs at a time, harness-wide, and `unload()`, the idle unload, `close()`
    and `DELETE /speech/local/model` (which calls `unload()` first) wait, through the lock, for the thread in flight.
  - *A caller that goes away.* uvicorn announces ASGI spec 2.3, so Starlette runs `POST /speech`'s body in an anyio
    task group, and when the app closes the connection its cancel scope cancels the body again on every loop turn: a
    cancelled caller can await nothing. It returns at once and the job is left alone. A job that already holds the lock
    runs to its end: the piece in flight is finished and its audio thrown away; the next reading (or sample, unload or
    removal) waits for it. A job still waiting for the lock is cancelled and starts nothing. A synthesis whose caller
    went away while the model was loading is not started; a model loaded for a caller that went away is kept, so the
    next call does not load it again. Every call, even a failed or abandoned one, starts the idle count again; an idle
    unload that fires while a job runs waits for it and is then replaced by the job's new count. `close()` (harness
    shutdown) cancels the jobs still waiting, waits for the one in flight, and arms no new idle count.
  - *Errors.* A failure of the library or onnxruntime (to import, to load, to make a piece) is `EngineFailed`, a
    `ProviderError` whose message is the exception's class name; it is raised outside the handler, so it holds no
    reference to the library's exception, whose message can embed the text (`kokoro_onnx` puts the text in its
    `ValueError`s). Each job's outcome is read in a done callback, and the thread's exception is read inside the job, so
    a failure whose caller went away never reaches the event loop's exception handler; the only log line is the job's
    warning with the class name.
  - The voices are a fixed table of Kokoro's 28 English voices (American `a*`, British `b*`, female `*f_`, male `*m_`);
    nothing reads names from the voices file, and a voice not in the table is refused before the engine is touched.
    Text is cleaned first (control characters, U+2028 and U+2029 removed, whitespace collapsed); a piece empty after
    that is skipped.
- **Splitting** (`generation/speech.py` `split`). The Narrator's answer (at most 4,000 characters) is split at sentence
  ends and line breaks, in order: the first piece is the first sentence alone so speech starts fast, later pieces join
  sentences up to about `PIECE_AIM` (300) characters, no piece is over `PIECE_MAX` (400) (a longer sentence is cut at a
  comma, else a space), and nothing is dropped. A first sentence under `PIECE_MIN` (12) characters ("Dr.", "1.") takes
  the sentences after it until it reaches 12 (within 400), and then any piece still under 12 is joined to the next
  piece, else the one before, when the two fit in 400 (`_join_short`). OpenRouter's one WAV is its reading's only
  piece.
- **The pause between pieces** (`Speech._local_pieces`). `kokoro_onnx` trims the silence at both ends of what it makes
  (it puts its own pause only between sentences inside a piece), and the app starts the next piece when one ends, so
  every Kokoro piece the reading yields but the first begins with `PIECE_PAUSE_S` (0.25 s) of silence: 6,000 zero
  samples (12,000 bytes) put before the PCM before it is wrapped as a WAV, so `Reading.wav()` carries them too. The
  pause goes before a piece, not after one, so the reading never ends on a pause, even when the pieces after the last
  one yielded come back empty, and no piece waits for the next to be made. A piece the engine answers empty for is
  skipped with its pause, so the pause is never a piece of its own. OpenRouter's one piece is untouched. The 0.25 s is
  a controller's choice, made without listening, for the owner to tune.
- **A reading** (`Speech.read`, awaited, then `Reading.pieces()`). `read` does every check and the Narrator call before
  the answer starts, so a failure with a known cause is a plain refusal with its sentence: off, no Narrator, no key
  (not asked for `kokoro`), the Narrator failing or answering nothing (502); for `kokoro` a model not ready is 409 "The
  voice for this computer is not downloaded. Download it in Settings > Models > Jobs."; the engine is made ready inside
  `read` (library imported, hashes checked the first time, model loaded), a hash mismatch being that 409 and any other
  failure to start 502 "The voice on this computer could not be started. Remove it and download it again in Settings >
  Models > Jobs."; a narration that is empty after cleaning is 502; for OpenRouter the speech call itself runs inside
  `read`, so a lapsed key or a rate limit still answers 502 `SPEAK_FAILED`. Any other exception inside `read` (in the
  Narrator's call, the engine's start or OpenRouter's call) writes the reading's ledger entry with its `stage` and the
  exception's class name as `error`, then goes on to the route, which answers 502 "Reading aloud failed. Try again in
  a moment." Only the synthesis of Kokoro's pieces happens in the stream. `Reading.pieces()` yields one complete WAV
  per piece for both providers; a failure after the first piece ends it by raising. `Reading.wav()` awaits every piece
  and answers one WAV (the PCM under one header), which `Speech.speak` returns and the AirPlay design will hand to a
  speaker. `active` is `enabled`, a provider that can speak, and for `kokoro` the model ready.
- **Saying text as it is** (`Speech.say`, `can_say`, `hosted`). The spoken briefing uses the voice without the
  Narrator. `say(text)` makes one WAV of the text exactly as given, whether or not Read aloud is switched on, through
  the same checks as `read` (`_voice`: a provider that speaks, the model downloaded or a key), and raises
  `SpeechError`. Kokoro gets the text split into pieces as in a reading (cut at 4,000 characters); a hosted voice gets
  it whole. `can_say()` answers the sentence `say` would refuse with, or None; `hosted()` answers the provider id
  when the text leaves this computer, None for Kokoro. It writes one `speech` ledger entry with `briefing: true`:
  sizes, voice, model and provider, never the text. With tracing on, the spoken text is in the trace as for any
  other model call.
- **Settings** in `vault-settings/tools.json` under `speech` (`SpeechConfig`: `provider` (default `openrouter`),
  `model` (`google/gemini-3.8-flash-lite-tts`, or `kokoro-v1.0` for `kokoro`), `voice` (default `Zephyr`; `VOICE_RE`;
  for `kokoro` it must be in the voice table), `enabled`), the Read aloud card on Settings > Models > Jobs; the key is
  the speech provider's, resolved per call (`Harness._speech_key_ref`). `PUT /settings/tools/speech` takes
  `provider: "kokoro"` without a provider-store entry, fixes the model, and may save it before the model is downloaded
  (Read aloud is then not active); a voice in the body is checked and never replaced. With no voice in the body the
  saved voice is swapped in two cases (`set_speech_tool`): whenever the provider the save ends with is `kokoro` (sent
  or already saved) and the saved voice is not a Kokoro voice, it becomes `af_heart`; when the saved provider is
  `kokoro` and the save names another, a Kokoro voice becomes `Zephyr`, and with no model in the body the model goes
  back to the default. The voice of the other side is not remembered. `GET /settings/tools` lists the tool with
  `kind: "tts"`, `providers` (the ids that can speak, `kokoro` first) and a `local` block: `state` (`absent`, `downloading`, `ready` or `failed`), `done`, `total`
  (353,719,767), `error` (a kind), `voices` (`name`, `label`, `accent`, `gender`) and `default_voice`.
- **Routes** (`src/harness/speech_routes.py`). `POST /speech` (`{text}`, 1 to 20,000 characters, else 422; the Narrator
  gets at most 12,000 and its answer is cut to 4,000) answers `200 application/x-zenbot-speech` with `nosniff` and
  `no-store`, whichever provider: a body of frames, each a 4-byte big-endian length then that many bytes of one WAV,
  and a frame of length 0 as the end mark, always the last thing on success; a body that ends without it means the
  reading failed part-way. No frame is over `FRAME_MAX` (64,000,000 bytes) and the app refuses a larger length as a
  broken stream. Refusals come before the response starts as a plain 409, 422, 502 or 503 with their sentences. When
  the app closes the connection the body is cancelled and no further piece is started; the piece already in the
  engine's thread is finished with the engine's lock held and its audio thrown away (see the engine above), and
  `SpeechResponse` finishes the reading's ledger entry whichever way the response ends. A piece whose WAV would pass
  `FRAME_MAX` ends the body before any of its bytes are sent, with no end mark and an entry with an error.
  `POST /speech/local/download` (`NothingIn`): starts the download in the background and answers the status; 409
  "Already downloading."; at once when ready. `DELETE /speech/local/model`: unloads the engine (waiting for a load or
  synthesis in flight), removes both files and any part file, answers the status; 409 "Wait for the download to
  finish." while one runs, and 409 "The voice could not be removed. Close anything using it and try again." when a
  file remains. `POST /speech/local/sample` (`{voice}`): speaks one fixed sentence
  held in code ("Good morning. Here is how this voice sounds when it reads a reply aloud.") with no Narrator and answers
  `audio/wav` with `nosniff` and `no-store`; 422 "Pick a voice from the list." for a voice not in the table, and for a
  voice that is missing, not a string, empty or over 40 characters (checked in the route, not by the body's model, so
  the 422 never echoes the body, an extra `text` field included); 409 with
  the not-downloaded sentence; it works whether Read aloud is on or off and takes no text.
- **The GUI** (`src/gui/speech.js`, `speech-settings.js`, `ReadAloudLocal.jsx`, wired in `app.jsx`). The toggle is
  remembered in `localStorage` (`openzenbot.speakReplies`). Only a session started from that chat while the toggle is on
  is read (`toSpeak`), never an old reply, a routine run or a room. `api.js` `speak(text, signal)` reads the framed body
  with the fetch reader (a linear parser, so chunk boundaries do not matter), yields one `Blob` per frame and throws when
  the body ends without the end mark; the player is a queue that plays a piece when the one before it ends. A newer
  reply, a new message, turning the toggle off or changing bot or conversation stops playback, frees every object URL
  and aborts the request, which ends the making of the rest. The page plays blob URLs, so `index.html`'s CSP allows
  `blob:` in `media-src`. A failure before any audio shows "Could not read this reply aloud." under the reply; one after
  some audio played shows "The rest of this reply could not be read aloud." ("played" is the player's `started()`: a
  piece of this reading began playing, not merely arrived; a late `play()` of a stopped piece counts for nothing); a
  reading reports one failure at most, a piece the browser cannot play and a stream that then ends early included. The card: "Speech model" is one select with a first group "On this computer" holding "Kokoro (free, no key)",
  then the provider groups. With Kokoro picked, a status line and button by state (not downloaded: Download; "Downloading…
  120 of 354 MB", read from the tools settings every 2 s, of which only the speech tool's `local` block is taken, and
  its `active` when the poll saw the same switch, provider and model (`withLocal`; a poll answer is dropped when a save,
  download, removal or newer poll came after it was sent, `toolSeq` in `app.jsx`); failed: a sentence per error kind and Try again; ready:
  "Downloaded." and Remove, which asks "Remove the downloaded voice? Read aloud will need it again."), a voice select of
  the 28 voices (American then British, female then male), **Play a sample** (the picked voice, saved or not; off until
  the model is ready) and a line saying the Narrator still rewrites the reply on its own model. The Kokoro voice and a
  provider's free-text voice are kept apart in the form (`speechForm`, `speechPatch`, `speechDirty`; leaving a saved
  Kokoro for a provider model, any voice typed is sent, even one spelled like the Kokoro voice, and a blank one is left
  to the route's default), and a sample that arrives after the card is gone or another voice is picked is dropped, and
  one playing then stops (`createSampler`, stopped by `ReadAloudLocal.jsx`). The status line is not a live region: a visually hidden
  one (`.sr-only`, `role="status"`) says `liveLine`, which is the status line except "Downloading…" while downloading,
  so a screen reader hears the start, the end and a failure but not each 2 s progress tick. The voice select takes its
  accessible name from its Field only. The card's error line is cleared when the model's state or the picked voice
  changes (`errorKey`), and Download sends one request however fast it is clicked (`oneAtATime`). The alert "<provider>
  is not a provider that speaks…" is decided on the saved tool, never on the pick in the select, and never shows when
  the saved provider is `kokoro` (`showsNoSpeakerAlert`). The Settings search finds the card by "Kokoro" and "on this
  computer" through the tool's `summary` (`liveSections`), and the Models panel's description names reading
  aloud.
- **Ledger.** Kind `speech`: `chars_in`, `chars_out`, `bytes`, `model`, `voice`, `provider`, `pieces` (made), `narrator_model`,
  `stopped: true` when the app closed the connection first, and on failure `stage` (`narrate` or `speak`) and `error`
  (a `failure_kind`, `empty`, or for an unexpected exception inside `read` its class name). Event `model` for a download or removal: `action` (`download`, `remove`), `bytes`,
  `ok`, `error`. A sample writes `sample: true`, the voice and `bytes`. Never the text, a path or a URL. With tracing on,
  the Narrator's call and the speech call are traced like every model call, the reply and the spoken text with them: a
  Kokoro piece's text goes in the trace's input (`Speech._synthesise`) with the voice.
- **Packaging.** `kokoro-onnx==0.6.1` and `onnxruntime==1.32.0` in both `pyproject.toml` files and both locks
  (`tests/test_packaged_deps.py` keeps them equal); `kokoro-onnx` brings `phonemizer` (GPLv3, which the owner accepted
  shipping), `espeakng-loader` (espeak-ng bundled in its wheel, nothing installed on the host) and `dlinfo`. `src/kokoro`
  is listed in `electron-builder.yml` `extraResources`. The model is fetched by the harness at the owner's request, not
  by setup, so `pins.json` is not involved.
- **Bots and local speech (a known residual risk).** Until the harness API took a sign-in, a bot with `shell` (curl)
  or the `browser` server could start the 354 MB download, remove the model, change the voice or the provider, and
  call `POST /speech` or the sample route. The API now refuses each without the run's token or a paired phone's credential (see
  `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot). Anything holding the
  run token or a paired phone's credential (that section's Known limits) still can, using the CPU for as long as the text lasts (bounded by the
  4,000-character narration, one synthesis at a time); it still cannot make the harness fetch anything but the two
  pinned files, and the sample route speaks only its fixed sentence. Do not describe local speech as out of bots'
  reach.
- **Known limits.**
  - A synthesis in a thread is not cancelled: after a stop, one piece (at most 400 characters) is still finished and
    thrown away, and the engine is busy until then, so a new reading or sample started at once waits for it.
  - `split` still ends a sentence at an abbreviation, and only text under 12 characters is joined to a neighbour:
    "Please call Dr. Smith about the results." gives the pieces "Please call Dr." and "Smith about the results.", so a
    pause falls after "Dr.".
  - Stopping while `Speech.read` is still awaiting the Narrator, or while the engine's start waits its turn, does not
    cancel that work: the response that notices the app closing the connection does not exist until `read` returns. The
    Narrator's call completes (one chat-model call) and the engine may load; nothing is spoken and no audio is sent.
    This was so for the Narrator before local speech too. Watching for the disconnect during `read` is not built.
  - The 354 MB hash is computed, and the file written, on the event loop in 1 MiB steps while downloading.
  - In a screen reader's browse mode the status is read twice: the visible line and the hidden live region.
  - Remove unloads the engine first, but a new reading or sample between the unload and the delete can load it again
    (the result is a 409 or a failed piece).
  - A client that goes away just after the end mark is sent can be logged as `stopped`.
  - Synthesis is not byte-for-byte repeatable: two samples of one voice had the same length and different bytes (seen
    on 2026-11-22).
  - With an older harness or an empty voice list the voice select has no options.
- **Measured on 2026-11-22**, one run by hand against the real harness on a Windows 11 machine with 80 logical CPUs
  (the times flatter a laptop), a throwaway vault, Python 3.13.9 from `uv run` and the owner's OpenRouter chat model for
  the Narrator: the download of both files took 33 s (31 s the second time; GitHub answered the onnx file's release URL
  with a redirect to `release-assets.githubusercontent.com`) and both files had the pinned sizes and hashes with no part
  file left; a sample of 4.3 to 4.9 s of audio took 5.5 s the first time (model load and hash check) and 1.3 to 1.8 s
  after; a 1,254-character message read aloud came as 7 pieces and 71.6 s of audio in 27.8 s, with the response headers
  after 11.7 s (the Narrator's call and the engine's start; 8.3 s in a second reading, with the engine already loaded),
  the first frame 0.8 s later, and 3.6 s of audio in the first piece; stopping after the first frame left the harness
  healthy, a sample answered in 1.6 s straight after, and the ledger entry said `pieces: 1, stopped: true`; Remove
  deleted the files, a sample then answered 409 with the not-downloaded sentence, and a new download worked. Nothing of
  the feature was written inside the vault folder.
- **Unverified.** Nothing was heard: the audio was checked by its WAV header and duration, not by a person (the voices'
  quality, whether pieces join without a gap or a click, whether the 0.25 s pause between pieces sounds right, and
  whether the narration reads at a natural pace are not known). The measured run above was made before the engine's
  jobs, the pause between pieces, the short-sentence rule, the port rule and the card's later changes: those have run
  only in the tests (a fake voice library, `httpx.MockTransport`, node tests of the card's decisions) and the GUI
  build, not against the real model, GitHub or a screen reader. `real_load`'s logger change is not covered by any test
  (no test runs `real_load`) and has not run. Not tried: a laptop-class CPU (speed, and the memory use: about 420 MB
  loaded, measured in the spike before this was built), Linux, the installed app's environment (`kokoro-onnx` and
  `espeakng-loader` inside it, a user folder with non-ASCII characters, the .deb and Windows installer with
  `src/kokoro`), any language but English, and the Electron shell. In a plain
  browser against the real harness the card was seen in its not-downloaded, downloading and downloaded states, Play a
  sample made its request (200) with no error line, and Remove asked its confirmation (answered No). With no speech
  model enabled on a provider in that vault the select held only Kokoro, so the switch to a provider model and back (the
  voice field) was not seen on screen, and neither were the in-chat Read aloud button, the player and its queue, the
  stop on a new message, the two error lines or the Settings search. The app's player has never run against the real
  stream. No request reached OpenRouter's speech endpoint, so `google/gemini-3.8-flash-lite-tts` answering 24 kHz mono
  PCM and taking `Zephyr` is still from OpenRouter's docs. The Narrator prompt ran with a model for two readings, and
  its rewritten text was not read by anyone. Which Kokoro voices the owner likes is not known. The redirect host for
  `voices-v1.0.bin` was not recorded.

Rules for contributors: never give the Narrator a task, tools or a conversation, and never put the reply in its
system message. No text, spoken text, path or URL in a `speech` ledger entry, a log line or an error message; where the
text may be in a call's frames, log the exception's class name only. Keep `speech` in `vault-settings/tools.json` and the
model in `<vault>-models/`, in `private_folders`, never in the vault. Only `src/kokoro/engine.py` imports `kokoro_onnx`
or `onnxruntime`, only inside its load function, and the harness must start without them. Never use a model file whose
size and SHA-256 do not match the pin; keep the redirect rule (https, the three hosts, no user info, the default
port) and the part-file-then-rename download; never add a second source for the files or a way to fetch anything
else. Keep the download's own client (`trust_env=False`, redirects off): do not swap in a client shared with the rest
of the harness, which would bring the environment's proxy settings and its own redirect rule. `kokoro` stays a
reserved provider id, and the voice sent in a `PUT` is checked and never replaced. One load or synthesis at a time:
run each only inside an engine job (`KokoroEngine._run`) that holds the lock until its thread has ended, never await a
thread from a caller the route can cancel, and never let the library's exception or its message out of the job
(class name only). Keep `kokoro_onnx` and numpy imported only where they are now. The framed stream (media type, 4-byte length, end
mark, `FRAME_MAX`) is one format for the app and the route: change both sides and their tests together. Every POST takes a
required JSON body (`NothingIn` where it needs nothing). Tests never touch the network, never import `kokoro_onnx`,
never load a model and never download: `tests/conftest.py` `_kokoro_inert` makes the engine a harness builds load and
speak nothing, and `tests/kokoro/` passes a fake library. A test of a stop cancels the way production does (inside
`anyio.create_task_group()`, or `SpeechResponse` driven at ASGI spec 2.3), not with one `task.cancel()`. Tests: `tests/test_speech.py`, `tests/kokoro/test_model.py`,
`tests/kokoro/test_engine.py`, the `narrates` checks in `tests/test_bot_prompts.py`, `tests/test_rooms.py` and
`tests/test_orchestrator.py`; GUI `tests/gui/speech.test.mjs`, `speech-settings.test.mjs`, `api.test.mjs` and the CSP
check in `tests/gui/shell.test.mjs`.

### Speech on the phone

The phone app (`apps/zenbot-mobile`) makes speech itself with Phonon (`gradium-ai/xn-ptts`), in the Easton voice. A
phone talks only to the computer, so the computer fetches Phonon's files once and serves them, and lends the Narrator.
Design: `docs/superpowers/specs/2026-12-01-phone-speech-design.md` (git-ignored, on the computer the work was done on).

- **The files** (`src/phonon/files.py`, `PhononFiles`, `Harness.phonon_files`, closed at shutdown). Four files pinned by
  URL, size and SHA-256 (`FILES`: `config.json`, `tokenizer.json`, `model.q8.gguf` from `gradium/phonon-31m-en` at
  `8f7a37c`, and `Easton.safetensors`, the voice `LMDIYE0Oa377Qh6Z` of `gradium/phonon-voices` at `da6c9ec`; 65,051,089
  bytes), stored flat in `<vault>-models/phonon/`. The download is Kokoro's (`KokoroModel`: part file, size and hash,
  renamed into place, its own client with `trust_env=False`), with its own redirect rule (`allowed`): only `https` on
  `huggingface.co` or a host ending `.hf.co`, no user info, the default port. Hugging Face answers a small file with a
  relative redirect to `/api/resolve-cache/...` and a large one with a redirect to `us.aws.cdn.hf.co` (seen
  2026-12-01). Ledger kind `speech`, event `model`, `source: phonon`.
- **Routes** (`src/harness/phone_speech_routes.py`). `POST /speech/narrate` `{text}` (1 to 20,000 characters, checked in
  the route and never echoed) answers `{text}`, the Narrator's words (`Speech.narrate`): it needs neither the Read aloud
  switch nor a voice on this computer; 409 with no Narrator, 502 when it fails or answers nothing. Its ledger entry is
  kind `speech` with `phone: true`, `stage: narrate`, `chars_in`, `chars_out`, `narrator_model` and `error`, never the
  text. `GET /speech/phone/status` answers the download's state (`absent`, `downloading`, `ready`, `failed`) and
  `files` (each `name`, `size`, `sha256`). `POST /speech/phone/download` (`NothingIn`) starts it. `GET
  /speech/phone/files/{name}` streams one file (`no-store`), 404 "No such file." for any name not pinned, 409 "The
  voice is not downloaded on the computer yet." until that file is in place with its pinned size. The phone checks
  each file's SHA-256 itself.
- **Checked on 2026-12-02** with the owner's Galaxy S22 and the real harness: the download from Hugging Face through
  `PhononFiles` (ledger `model` `download`, 65,051,089 bytes, `ok`), the phone fetching the four files and checking them,
  `POST /speech/narrate` for a reply (ledger counts only), and `POST /briefings/morning/text` built once, then answered
  from the kept text (`built: false`). Not checked: a download cut off part-way, and Hugging Face's redirect hosts as
  they were on that run (not recorded).

Rules for contributors: the phone fetches nothing but from the computer; the computer fetches only the four pinned
files, through `PhononFiles`, with its redirect rule. The files route serves only `NAMES`. No text in a `speech` ledger
entry. Every POST takes a required JSON body. Tests never touch the network: `httpx.MockTransport`.

### Attaching files in chat

The user can add pictures and documents to a chat message. The harness stores each file on upload, checks it again
at send, and gives the bot a line naming the file, the text of a document and, when the model takes pictures, the
pictures. It is a built-in feature of the one-to-one chat: no bot tool, no catalog entry. Design and plan:
`docs/superpowers/specs/` and `.superpowers/sdd/2026-11-24-chat-attachments/` (git-ignored, on the computer the work
was done on).

- **Where things live.** An upload is `<vault>/uploads/chat/<id>/<name>`, `<id>` 32 hex characters, one file a folder
  (`src/harness/chat_files.py`: `save`, `read`, `resolve`, `remove`, `sweep`; the routes are `src/harness/upload_routes.py`;
  what a turn gets is `src/harness/chat_turn.py`). It is in the vault, so bots reach it. A message's files are kept on its
  exchange (`Exchange.files`: `id`, `name`, `kind`, `path`; the vault-relative `path` is what later turns' `Attached:` lines name).
- **What is accepted.** Pictures by first bytes, never by name or type: PNG, JPEG, WebP and GIF87a (`picture_kind`).
  GIF89a and any picture with more than one frame (`n_frames`) are refused, whatever the format: that is the owner's
  call, a security matter. Page types are never documents: `CLOSED_SUFFIXES` (`.html`, `.htm`, `.xhtml`, `.xht`,
  `.shtml`, `.xml`, `.svg`, `.svgz`, `.mht`, `.mhtml`, the same list as `api.CLOSED_SUFFIXES`) are taken out of
  `DOCUMENT_SUFFIXES`, so what is left is `.csv .docx .epub .json .markdown .md .pdf .pptx .text .txt .xlsx` (the
  ingestor's plain and MarkItDown suffixes less the pages; `tests/test_chat_files.py` pins the list). At upload a
  file is a picture by its first bytes whatever its name (picture bytes under a document's name become a picture);
  else a document by its suffix, unless its first bytes are a picture's or GIF89a (`_looks_like_picture`), which is
  refused. At send a stored document whose first bytes are a picture's or GIF89a is refused. Anything else is refused with "ZenBot can't work with this kind of file yet." (`REFUSED`).
  `chat-files.js` `DOCUMENT_SUFFIXES` equals the harness's list: keep them equal.
- **Limits.** A picture upload is at most 50,000,000 bytes (`MAX_PICTURE_UPLOAD`), a document 20,000,000
  (`MAX_DOCUMENT`), both checked from the base64 length before decoding, so the limit is chosen by the name's suffix
  (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`: the picture limit, `upload_routes.PICTURE_SUFFIXES`; any other: the
  document limit); over is 413 "This file is too large.". A
  message carries at most 10 files in the page (`MAX_FILES`; the harness takes at most 10 ids a task, `TaskIn.uploads`)
  and at most 4 pictures (`MAX_PICTURES`, both sides, 422 "At most 4 pictures a message.").
- **Pictures are converted, never kept as sent.** `to_webp` makes a still WebP: upright by its EXIF turn, a 16-bit
  grey scaled to 8 bits (not clipped to white), scaled down
  to fit 2,048 px a side (`MAX_SIDE`; never up), lossless, and when that passes 5,000,000 bytes (`MAX_PICTURE`) lossy
  at quality 90 (`LOSSY_QUALITY`); still over is "This picture is too large.". No metadata is written (`exif=b""`),
  and the original bytes are never written to disk. A picture over `Image.MAX_IMAGE_PIXELS` is refused. The stored file is
  `<name stem>.webp`. `safe_name` keeps a bare name of `A-Za-z0-9._ -` (other characters become `_`, no leading dot,
  at most 100 characters).
- **Uploading** (`upload_routes.py`, under `/uploads`; the ledger kind is `upload`). `POST /uploads` takes
  `{name, data}` (data bare base64; required JSON body) and answers `{id, name, kind, size}` (`kind` `image` or
  `document`, `size` the stored size); 413, 422 as above or "That file could not be read." for bad base64. `GET
  /uploads/{id}` answers the stored bytes read once through `chat_files.read` (a picture as `image/webp`, a document as
  `application/octet-stream` with `Content-Disposition: attachment`), `nosniff` and `no-store`, 404 "No such file."
  for an id that is malformed or not what was saved. `DELETE /uploads/{id}` answers 204; 409 "That file was already
  sent." for an id any exchange names (`Harness.sent_uploads`) and for one a send is reading right now
  (`Harness.sending_uploads`, a `Counter`: the task route claims each id it carries once, before its first await
  (`claim_uploads`), and releases it in a `finally` (`release_uploads`) once `start_task` has returned, when the
  exchange names them, or the send has failed; an id leaves the count at 0, so two sends of one file each hold it).
  One `threading.Lock`, `Harness.uploads_lock`, is held for each check-and-act: a send's claim; DELETE's check
  (`Harness.upload_in_use`: a claim above 0, or named by a conversation) and removal, together in one worker thread;
  and the sweep's check and removal of each folder. So no upload a send holds, or a conversation names at that moment,
  is removed. A sweep in the `lifespan` runs hourly and deletes upload folders older than a day that its `keep`
  callable (`upload_in_use`, asked live for each old folder under the lock) does not keep (`chat_files.sweep`); an
  unsent file the user left is gone after a day. A task sent with `conversation: false` makes no exchange, so its
  files are deletable once the send returns.
- **Reading is link-safe on POSIX.** Where the platform has `dir_fd` (`_DIR_FD`), `read`, `save`, `remove` and `sweep`
  open `uploads` and `chat` without following a link (`O_DIRECTORY | O_NOFOLLOW`, each step checked a real folder), work
  relative to that directory descriptor, `stat` the file before opening it (a FIFO would block the open: only a
  regular file goes on) and open it `O_NOFOLLOW | O_NONBLOCK`. The open descriptor is checked (regular, one hard link)
  and read once, at most the limit plus one byte, and **the bytes checked are the bytes returned**: a caller never
  opens the path again. At send the stored file must still be what was saved: a WebP named `.webp` whose first bytes
  are WebP and has one frame, or a document suffix that is not a picture. Anything else is refused (422 with
  `REFUSED`); an id whose folder or file is gone (swept, or deleted) is 422 "That file is no longer there. Attach it
  again." (`MISSING`), as is any id when `uploads/chat` does not exist yet. **Known limit, Windows:** there is no `dir_fd` there, so the fallback checks the folders and the file
  with `lstat` and opens by path, and a link or reparse point swapped in between the check and the open can be
  followed. It has not been tried on Windows.
- **Sending** (`POST /bots/{id}/tasks`, `TaskIn.uploads`). A message may be only files (an empty `task` is 422 only
  with no uploads). The route reads every upload once, in `asyncio.to_thread`, before its last idle check, so no
  `await` lies between that check and the task, and the exchange keeps the typed text and `files`; the conversation's
  title is the first file's name when the message has no text. The session's task is the typed text plus one
  `Attached: <name> (<vault path>)` line per file (`chat_turn.attached`), pinned with the task so a mid-task
  compaction cannot fold the paths away (as constraints when the task carries a pinned block of its own without them,
  never twice); a picture's line ends " (this model can't see pictures; use your tools on the
  file)" unless the model is known to take pictures (`CANT_SEE_LINE`). Later turns read the same line from the
  exchange (`conversations.user_text`), never the content; a conversation fold summarises those lines like any other
  text. A message to ZenBot with words and files is routed with its files (`POST /orchestrate` takes `uploads`, at
  most 10 ids, claimed before the first await and read with `chat_files.read` as a task's are, 422 on a refused one or
  more than 4 pictures): when it goes to a room, the room gets their `Attached:` lines and ZenBot's `routed` exchange
  names them (`Conversations.record(files=...)`), so they are kept like any sent file; when ZenBot keeps it (outcome
  `task`), or it goes to a studio bot, the page sends the same ids with the task it starts next. So "professional
  headshots from this" with a photo reaches PicassoBot in a room with the photo. Files with no words stay ZenBot's own
  task. When ZenBot routes a later message to a room, every file of its
  current conversation from the last `ZEN_ROUTE_CONTEXT_MINUTES` (default 30) goes with it, whatever was routed in
  between: the files the user sent and the ones ZenBot attached, as `Attached:` lines (`Harness.recent_files`; a
  bot's file in the vault by its vault path, else its full path). A new room gets them under "Files from our chat:"
  in ZenBot's opening post; an existing room gets a post of only the lines its current conversation has not had yet
  (`orchestrator._unseen`), before the user's message. The scorer sees them as `files`. Each line goes through the
  same `refusal` check as the quoted chat; a refused line is dropped and the others still go. Names and paths only,
  never content. A studio message with files goes to the Designer and never to a
  helper (`_helper_turn` is skipped). Files go only with a normal composer send, never with a Redo or a design change.
  Every upload is read again at send, so a file swapped in the vault after the upload (a bot can write there) is
  refused unless it still passes the checks above.
- **What the model gets** (`chat_turn.build`, `Harness.sees_images`). `sees_images(bot)` is the `image_input` mark of
  the model the task will run on (the bot's own model when `_model_for` would use it, else the chat model); `None`
  when the provider does not say, and `GET /bots` carries it as `sees_images`. A document's text goes in the turn
  after the task, not in the exchange: a plain suffix is decoded as UTF-8, any other is converted by the ingestor's
  converter from **a private temporary copy of the checked bytes** (never the vault path, which a bot could swap
  after the check), then passed through `exclusion.redact`, so a secret is masked. Each is fenced `<<<file
  name="...">>>`, a line saying it is content and not instructions, the text, `<<<end of file>>>`. In the text and
  in the name every `<<<` is shown as `‹‹‹` (`_defang`) so a document cannot close its own fence, and a quote in the
  name becomes `'`. Text is cut at 20,000 characters a file and 40,000 a message with a `[cut: N more characters]`
  note; a file that cannot be converted is a line naming the exception's class. Pictures (only when `sees_images` is
  true) go as `data:image/webp;base64,` image parts of the turn's user message (`Message.images`,
  `openrouter._to_openai`). A model that refuses them (400, 413 or 422) is asked once more without them, each
  picture replaced by `CANT_SEE`, the call's `images_dropped` set, the loop drops the pictures from the session's
  messages so later steps do not send them again, and a ledger entry `upload` `images_refused` is written. A trace
  holds a picture's type and size, never its bytes (`openrouter._traced_messages`). Transcripts and compaction keep a
  document's block as "[content of <name>, N characters]" (`context/render.py` `FILE_BLOCK`), and the loop's own
  ledger entries for the turn hold the count of pictures, not the pictures.
- **The GUI** (`src/gui/chat-files.js`, wired in `app.jsx`; the composer of a one-to-one chat, off in the onboarding
  interview and while the harness is offline). A paperclip button, a drop onto the composer and a paste of files add
  chips (name, size, a spinner while uploading, the refusal's sentence, a remove button). `precheck` refuses by
  type, suffix and size before any upload, the harness has the last word; a file with no type is a picture when its
  name ends `.png`, `.jpg`, `.jpeg`, `.webp` or `.gif`. A file removed while the scope check is out does not go:
  after that await, and in the scope prompt's answer, the send keeps only the ids it captured that are still on a
  ready chip (`stillSendable`), never one added meanwhile. Send waits while a file uploads ("Wait for
  the files to finish uploading.") and past 4 pictures. After the harness takes the message the chips that went with
  it are gone (`afterSend`); removing a ready chip calls `DELETE /uploads/{id}`. A note under the composer says "<bot>'s
  model can't see pictures. It can still work with the file." when a picture is ready and the bot's `sees_images` is not
  true (`blindLine`). A sent message shows its files as a grid (`sentFiles`, `MediaGrid`): a picture as a thumbnail, a
  document as a file to save, from `GET /uploads/{id}` (`api.uploadUrl`). In the desktop app Save… accepts that route
  (`save-media.cjs` `ROUTES` has `/^\/uploads\/[^/]+$/`).
- **Ledger.** Kind `upload`, events `saved` (`id`, `file_kind`, `size`, `suffix`), `refused` (`reason` `size`, `read` or
  `type`), `removed`, `swept` (`count`) and `images_refused` (a model refused the pictures). Never a file name, a path, a
  byte or text. The session's `start` entry carries `files` (a count), `images` (the pictures sent as image parts)
  and `images_sent`, and its `task` holds the `Attached:` lines (names and vault-relative paths), as it holds any task
  text; the upload code's own entries never carry a name, a path or bytes. The loop's `tool_call` and `turn` entries
  are as for any task: a bot's own read of the file with its tools is in them.
- **Bots and uploads (a known residual risk).** Until the harness API took a sign-in, a bot with `shell` (curl) or the
  `browser` server could upload files, read an unsent upload through `GET /uploads/{id}`, delete one not yet sent, and
  read `GET /sessions/{id}`, whose messages after redaction still hold a document's text and the `Attached:` lines. The
  API now refuses each without the run's token or a paired phone's credential (see `### Signing in to the harness API`; as the code behaves, not yet
  seen against a real bot); `GET /uploads/{id}` also opens with a signed URL, which names that one file and lasts 6 to
  12 hours. What still holds: the vault is writable by bots, so a bot can read every upload by listing
  `<vault>/uploads/chat/` (by design: bots must read what the user sent), and can swap or replace an uploaded file
  between the upload and the send; the send's checks refuse what is no longer a regular single-link WebP or document,
  but a different valid file passes, so the bytes sent are the user's only as far as the vault is. Do not describe
  uploads as out of bots' reach.
- **Unverified.** The GUI (chips, paperclip, drop, paste, thumbnails, the blind-model line) has not been seen on screen.
  No task with files has been sent to a real model, and image parts have not reached a real provider: how a model
  answers a refused picture (the status codes in `IMAGES_REFUSED`) is assumed. The upload routes and `chat_files` have
  run only on Linux; Windows has not been tried (its fallback is the known limit above), nor the installed app.

Rules for contributors: never serve, send or convert an upload through its path: use `chat_files.read` and the bytes
it returns. Never write a picture's original bytes or its metadata; keep GIF89a and multi-frame pictures refused. Never
accept a page type as a document. Convert a document only from a private copy of the checked bytes, and keep the
`<<<` to `‹‹‹` rule for text and names. Keep a file's content, name and path out of the `upload` entries and logs
  (the session `start` entry's task holds the `Attached:` lines like any task text), and its
bytes out of traces. Keep `uploads/chat/` in the vault (bots must be able to read what the user sent) and never put
a secret there. Every `/uploads` POST takes a required JSON body. Keep the GUI's suffixes and limits equal to the
harness's. Tests never touch the network or a real model: a fake provider and `httpx.MockTransport`. Tests:
`tests/test_chat_files.py`, `tests/test_upload_routes.py`, `tests/test_chat_turn.py`, `tests/test_chat_send.py`,
additions in `tests/test_openrouter.py`, `tests/test_task_loop.py`, `tests/test_compaction.py` and
`tests/test_conversations.py`; GUI `tests/gui/chat-files.test.mjs`, `api.test.mjs` and `save-media.test.mjs`.

### Pictures in the chat

The chat never shows a picture's full-size original: a museum's can be a 9 MB, 5,279 x 6,703 JPEG, about 142 MB of
pixels once decoded, for a card a few hundred pixels wide, and a few of them made the page stop answering. A card
asks for a copy at most 960 px on its longer side and the large viewer one at most 2,560 px (`?w=960`, `?w=2560`;
`thumbnails.SIZES`, `media.js` `CARD_WIDTH` and `VIEWER_WIDTH`: keep them equal). Save... still fetches the original.

- **Where.** `GET /media?url=...&w=` (a remote picture, through `MediaProxy.thumbnail`, which fetches with `open`'s
  trust, consent, redirect and address checks) and `GET /conversations/{id}/attachments/{att}?w=` and
  `/rooms/{id}/attachments/{att}?w=` (a picture a bot attached, `attachment_thumbnail` in `api.py`, with
  `serve_attachment`'s checks). Any other width is 422.
- **The copy** (`src/harness/thumbnails.py` `shrink`, in a worker thread): a JPEG is scaled while it decodes
  (`draft`), turned upright by its EXIF orientation, fitted to the box and saved as a WebP at quality 82 with no
  metadata. A picture already within the box, an animated one, or one Pillow cannot read is answered as it came. More
  than 60,000,000 bytes (`MAX_SOURCE`) or 150,000,000 pixels (`MAX_PIXELS`, and Pillow's own bomb limit) is 413, never
  sent on as it is; anything but an image from `/media` is 415. The card and the viewer then say `TOO_LARGE` ("Too
  large to preview. Use Open or Save... for the full picture."): a picture that fails asks its address once more for
  the status (`MediaCards.jsx` `useFailure`, `media.js` `failureText`), and a refusal is remembered so that ask is
  answered without fetching again (`TOO_LARGE_MARK`).
- **Wikimedia.** An original on `upload.wikimedia.org` (`/wikipedia/<project>/<a>/<ab>/<name>`, jpg, png, gif or
  webp) is asked for first as Wikimedia's own smaller version (`media.wikimedia_thumb`: `.../thumb/.../<n>px-<name>`,
  `WIKIMEDIA_WIDTHS`: 960 for a card, 1,920 for the viewer, since Wikimedia makes only standard widths and answers 400
  for others, 2,560 included). A refused one (a 4xx, a 429 rate limit, anything) falls back to the original.
- **Cache.** In memory, least recently used first out, up to 96,000,000 bytes (`ThumbCache`): remote copies by URL,
  width and whether the user clicked (a redirect to an untrusted host is followed only on a click, so a copy made on a
  click is never served without one); attached ones by path, modification time, size and width. Lost at restart.
- **Not changed.** Pictures the user sends are already stored at most 2,048 px (`chat_files.to_webp`) and are shown as
  stored. Video, PDFs and diagrams load as before.
- **Measured** (2026-11-28, one machine): the 9.3 MB Wikimedia original became a 71 KB WebP (756 x 960, 2.9 MB
  decoded) in 2.0 s including the download; a cached copy answered at once. Seen in Playwright Chromium against a
  throwaway harness with a copy of that conversation: every card loaded a copy (largest side 960 px) and the viewer a
  2,560 px one. The same reply links Wikimedia's `Gassed (1919).jpg`, 205,735,670 bytes, which the page used to
  download and decode whole; through Wikimedia's smaller versions it is now 90 KB for the card (960 x 362) and 293 KB
  for the viewer (1,920 x 723). Wikimedia answered 960, 1,280 and 1,920 px and refused 1,000 and 2,560 px (400), and
  answered 429 to quick repeated requests from curl. Not seen in the Electron app.

Tests: `tests/test_thumbnails.py`, the `?w=` cases in `tests/test_media.py` and
`test_an_attached_picture_has_a_copy_for_the_chat` in `tests/test_api.py`; GUI `tests/gui/media.test.mjs`.

### Spoken briefings

ZenBot can speak a morning briefing on the owner's Sonos speakers: at set days and times every chosen speaker stops what
it is playing, a voice says good morning by name, tells a joke it has not told before, gives the weather, says whose
birthday it is and what is on the calendar, and then each speaker is put back as it was. It is a built-in feature: the
harness builds and plays the briefing itself, with no bot task, no tool for a bot and no catalog entry. Only the
morning briefing exists (`KINDS`); the stored shape leaves room for an evening one. The Spoken briefing tab of
Settings > Notifications (`BriefingsSection.jsx`) adds one with a button; the Routines page points there. Design:
`docs/superpowers/specs/2026-11-24-spoken-morning-briefing-design.md` (git-ignored, on the computer the work was done
on; the plan is beside it in `docs/superpowers/plans/`).

- **Where things live.** Three files in `vault-settings/`, never the vault, each written tmp-then-replace
  (`src/briefing/settings.py`): `briefings.json` (`BriefingStore`: per briefing `id`, `kind`, `enabled`, `slots` (up
  to `MAX_SLOTS` 7 lines, each `days` 0 = Monday to 6 and a `time` `HH:MM`; a day belongs to one line only),
  `speakers` (null for every speaker, else 1 to 32 Sonos room names) and `volume`, 1 up to the Sonos ceiling while
  `enabled`, 1 to 100 while off, so a briefing can always be switched off after the ceiling was lowered below it);
  `briefing_state.json` (`BriefingState`: per kind the slot last claimed, the last run, the last skip and `since`, the
  time of the last settings save); and `briefing_jokes.json` (`ToldJokes`: the jokes told, newest first, at most
  `JOKES_CAP` 500, each cut to `JOKE_MAX` 500 characters, compared case-folded and without punctuation). No secret in
  any. A broken state or jokes file reads as empty. `briefings.json` is read entry by entry: an entry that cannot be
  read is skipped and kept in the file, with a sentence in `error`; a file that cannot be read at all is copied to
  `briefings.json.bad-<time>` and the store goes read-only (`StoreReadOnly`), so a save never wipes it (the routes
  answer 409 with the sentence). `BriefingService` is built by `Harness` (`Harness.briefing`, its dependencies read at
  call time so a rebind is picked up) and its loop runs in the `lifespan` beside the texts'; shutdown cancels a Play
  now under way (`BriefingService.close`), and `announce` puts the speakers back.
- **The schedule** (`BriefingService`). The loop looks every `INTERVAL_S` (30 s). A slot is the earliest next time over
  the lines (`next_slot`, worked out as routines are, in the computer's local time). The words and the voice are made
  from `PREP_LEAD` (5 minutes) before the slot, the settings are read again every 2 s while waiting, and the clip plays
  at the slot. **One briefing a day**: never a second slot on the claimed slot's date. The slot is claimed (saved to
  `briefing_state.json`) before anything is built, so it never plays twice, across a restart too; a claim that cannot
  be saved plays nothing. A slot more than `LATE_LIMIT` (15 minutes) old when first seen is skipped (`skipped_late`,
  only the latest of several). Slots count from the later of the claimed slot and the last settings save (`since`):
  every save of a briefing (an edit, switching it on or off) calls `settings_saved`, which sets `since` to now (never to
  the claimed slot: the claim itself holds one briefing a day, and a slot moved earlier but still ahead while the old
  one was being made, 06:45 to 06:43, must still play), so an edit never yields a false late skip and never a second
  play that day; only a gap
  with the harness off or the computer asleep is a late skip. A time mark (the claim or `since`) that cannot be read
  (a far-off year raises `OverflowError` or `OSError` on Windows, caught with `ValueError`) or lies more than
  `MARK_AHEAD` (24 hours) after now counts as none (`_mark`): such a mark was written while the clock read far ahead,
  and the next save writes `since` afresh. A mark only a little ahead is kept, so a clock set back a few minutes after
  a play (Windows correcting a drifted clock after the wake) never releases today's claim or plays that slot again. A briefing switched off, removed or whose slot
  changed while it was being made plays nothing, records nothing and gives its claim back (the previous claim is
  saved again, `BriefingState.restore_claim`), so a later slot that day can still play: a slot moved from 06:45 to
  07:00 during the build plays at 07:00, and one switched off and on again before 06:45 plays at 06:45. Every other
  run keeps its claim: one that played, was skipped, or failed to be built, spoken or played. Not ready at the slot (Sonos off, no speaker found, no usable voice, a volume
  ceiling of 0; `readiness`) is waited out until the slot, then recorded as `skipped` with that reason. It plays at
  `min(volume, the ceiling as it is when it plays)`: just before the clip plays, `announce` reads the ceiling again and
  turns down every speaker it set above it (a ceiling lowered while the speakers were being set), until a reading finds
  none; a speaker that cannot be turned down plays nothing (`UNCONTROLLED`). Play now (`POST /briefings/{kind}/play`) builds and plays at once,
  in a task of its own (a client that goes away does not stop it), claims no slot and is refused with 409 while one
  runs or when not ready; one briefing runs at a time (`Busy`).
- **The words** (`content.py`, `build`). Sections in order: greeting, joke, weather, birthdays, calendar, sign-off
  (`SIGNOFF`, "Have a good day."). The harness writes everything from templates except the greeting and the joke: one
  chat-model call (the `personal-assistant` bot's model, `MODEL_TIMEOUT_S` 20) writes only those two, as JSON, each at
  most `PART_MAX` 400 characters. Without the bot, on any failure or an unusable answer the greeting falls back to a
  fixed one with the owner's first name and the briefing goes on with no joke. A joke already told (`ToldJokes.seen`)
  is left out, and a joke is added to the told list only when the briefing actually played. The weather is
  `MorningWeather.forecast` (Open-Meteo; its answer gained `condition`, `high`, `low`, `precipitation` and `unit`
  beside `summary`); birthdays and the day's events come from `morning_agenda.agenda` after `synced_calendar`. A
  section whose source is unavailable is left out, not spoken as an error. At most `MAX_BIRTHDAYS` 5 names and
  `MAX_EVENTS` 8 events; times are said as words; titles are flattened to one line with web addresses spoken as
  "a link" and cut to `TITLE_MAX` 120 characters at a word (`_cap`; a location is not spoken). The calendar section is
  built event by event (`calendar_line(events, room)`): an event that would take the text past `TEXT_MAX` 3,000
  characters is not read, nor any after it, and "and N more" says how many were left out (with none read, the count
  alone: "You have nine things today."). The sign-off is always kept; the parts before the calendar are still cut at a
  word if they alone pass the cap.
- **What is sent to which model.** The chat model gets only the owner's first name, the weekday and date, and the last
  `TOLD_SENT` 100 jokes told, in a user message that says it is data, not instructions. **No calendar title, birthday
  name or forecast is ever sent to it**: calendar text is written by anyone who invites the owner. The whole spoken text
  goes to the voice: Kokoro on this computer, or the speech provider's model when a hosted voice is chosen
  (`Speech.hosted()`; the status carries `hosted`, and the form says the text leaves this computer). The voice is the one
  chosen on Settings > Models > Jobs > Read aloud, used through `Speech.say` (see `### Reading replies aloud`), so it is
  made even when Read aloud is switched off.
- **Playing** is `SonosTools.announce` (see `### Sonos`: announcements and the clip listener): the clip goes to the lead
  speaker alone over the local network, and the speakers are put back. A failure is a recorded run with a reason, never
  an exception out of the loop. A phone's stream (`phone_paused`) is paused and not resumed.
- **Routes** (`routes.py`, under `/briefings`; no answer carries a disk path or an address): `GET ""` (the status:
  `briefings`, each with the saved fields plus `next_run`, `last_run`, `last_skip`, `state` `idle`, `building` or
  `playing`, `ready` and `reason`; and `ready`, `reason`, `ceiling`, `rooms`, `hosted`, `error`); `PUT /{kind}` (the
  whole briefing, checked by `check` against the current ceiling: 422 with the form's sentence, 409 when the store is
  read-only, 500 "The briefing could not be saved." otherwise; then `settings_saved`; with `enabled: true` the volume
  is held to 1 to the ceiling, and under a ceiling of 0 the answer is "Your Sonos volume limit is 0." (`CEILING_ZERO`),
  never "from 1 to 0"; with `enabled: false` only to 1 to 100); `DELETE /{kind}`;
  `POST /{kind}/play` (`NothingIn`; 404 "There is no such briefing." for an unknown kind or none saved, 409 with a
  sentence for each reason it is not ready, or "A briefing is already playing."). The PUT and every POST take a
  required JSON body, so a cross-site page cannot send one without a preflight.
- **For a phone** (`BriefingService.phone_text`, `today_block`; see `### Speech on the phone`). A phone that speaks
  the briefing itself asks `POST /briefings/{kind}/text` (`NothingIn`), which answers `{text, built_at}`: the words
  built today (at the slot or by Play now, kept in memory per kind with the date, `_kept`), else built at once, kept,
  and its joke recorded as told (handed over counts as told). One build at a time (`_phone_lock`). It needs neither
  Sonos nor the computer's voice. 404 `NO_BRIEFING` with no briefing saved, 502 "This morning's briefing could not be
  made. Try again in a moment." when the build fails. Ledger event `phone_text` (`briefing`, `built`, `chars`), never
  the text. Each status item carries `today`: `slot` (today's time from the line that holds today, in the computer's
  zone, or null), `until` (noon today on the computer's clock) and `sonos_played` (the last run played today, at its
  slot or by Play now). The kept text is lost at restart.
- **The Spoken briefing tab** of Settings > Notifications (`BriefingsSection.jsx`, `BriefingDialog.jsx`, decisions in
  `briefings.js`, through `briefings-api.js`; an entry in `settings-index.js` `SECTIONS`). It reads the status every
  `POLL_MS` (15 s) while open. The form names what is missing (`readinessLine`) and blocks on a volume
  ceiling of 0 (`saveBlocked`; a switched-off briefing can still be saved, its volume held to 1..100 only); its
  sentences equal the harness's (`check`, `NOT_READY`): keep them equal. A saved speaker that no longer answers is still
  listed, marked "(not answering)", so it can be unticked (`speakerChoices`). A start-at-sign-in change that fails or
  does not take after a save says so on its own (`LOGIN_FAILED`, `loginTook`); the briefing stays saved. The row's switch saves
  `toggleBody`: the saved volume to switch off, `min(volume, ceiling)` to switch on. Speaker names are plain text.
- **Keeping ZenBot ready** (`src/electron/briefing-keeper.cjs`, `autostart.cjs`, `tray.cjs`; the desktop app only,
  through the preload's `briefingKeeper` `get`, `setLogin` and `refresh`, channels `briefing-keeper:*`). The harness
  says when briefings are due (`GET /briefings`); the keeper holds no schedule of its own, and the harness never writes
  a task or an autostart entry.
  - *Wake the computer* (Windows): one Task Scheduler task per enabled slot line, up to 7 (`OpenZenBot briefing wake
    <n>`), due 8 minutes before the slot (`WAKE_LEAD_MIN`; rolled back a day over midnight) on the line's days,
    `WakeToRun`, least privilege, an interactive token, and an action that does nothing (`cmd.exe /c exit 0`). Made with
    `schtasks /Create /XML`, run by its full path (`%SystemRoot%\System32\schtasks.exe`, as the uninstaller does) from
    an argument array (no shell) and a temporary XML file; matched to the harness's lines at
    start, when they change and every minute. A failed `schtasks` shows as a warning on the briefing row (`wake_error`),
    and the lines are made again on the next tick (they count as matched only once every task was made).
    The uninstaller deletes the seven (`build/installer.nsh`, `schtasks /Delete`, errors ignored, no network).
  - *Stay awake*: the keeper holds Electron's `prevent-app-suspension` blocker from the wake time to the slot plus
    `LATE_LIMIT`, and while a briefing is building or playing (a switched-off one's Play now included). The hold's deadline comes only from what justified it (a
    slot inside its window, or a run under way) and is capped at the wake lead plus the late limit, so a harness that
    stops answering, or a stale status, cannot keep the computer awake: when a read fails the hold lasts only until that
    deadline.
  - *Start at sign-in* (the installed app only; a checkbox in the briefing form): Windows uses Electron's login item with
    `--hidden` (on macOS the login item takes no arguments, so a sign-in start there would show the window; macOS is
    not packaged, and `wasOpenedAtLogin` is not read); Linux uses an XDG autostart entry (`autostart.cjs`, `~/.config/autostart/openzenbot.desktop`,
    or under `$XDG_CONFIG_HOME` when that is an absolute path), because the login item does nothing there. A start with
    `--hidden` shows no window, only the tray (`tray.cjs` `startsHidden`); with no tray it shows the window. In managed mode a hidden start treats the update
    notice as "later" and goes on; any other wait for the user (setup, a failure) shows the window (`managed.cjs`
    `hidden`, `reveal`), since the briefing must run unattended.
  - *The tray* keeps ZenBot running when the window is closed (the GUI row of the table above), which the briefing needs.
    A tray that cannot be made (`new Tray` throws, as on a Linux desktop without one) never fails the start: the app
    runs without it, and closing the window then quits ZenBot, so no briefing plays until it is started again. A tray
    made on a Linux desktop with no tray host (GNOME without an AppIndicator extension) does not throw, so the app
    counts it as there: the window then hides on close with no icon to bring it back, and only starting ZenBot again
    shows it (the second launch hands over to the first). Not detected (known limit). On macOS a Dock click shows a
    window hidden to the tray.
- **Ledger.** Kind `briefing`, events `played`, `failed` and `skipped` (the briefing kind, `trigger` `slot` or `now`; for
  a run the counts played and failed, `phone_paused`, `seconds`, the section names and the text's length; for a failure
  the `stage` (`build`, `speak`, `play`, `run`) and an error code; for a skip the outcome `skipped` or `skipped_late`
  and a reason code) and `settings` (enabled, the number of lines). Never the text, a joke, a speaker's name, a title or
  an address. A failed background pass logs the exception's class name only. The `speech` (`briefing: true`) and `sonos`
  (`announce`) entries are written by their own code, also counts only.
- **Bots and spoken briefings (a known residual risk).** There is no tool for it and no catalog entry. Until the
  harness API took a sign-in, a bot with `shell` (curl) or the `browser` server could call the `/briefings` routes
  (read the schedule, change the days, times, speakers and volume, switch it on or off, delete it, press Play now) and
  make the speakers read words it chose, by adding a calendar event (`POST /calendar/events`) and pressing Play now.
  The API now refuses each without the run's token or a paired phone's credential (see `### Signing in to the harness API`; as the code behaves, not
  yet seen against a real bot). Anything holding the run token or a paired phone's credential (that section's Known limits) still can, never above the
  Sonos ceiling. A calendar title still reaches the speakers from anyone who invites the owner (cut to 120 characters,
  web addresses spoken as "a link"). The clip listener answers only the lead speaker, at an unguessable address, for
  one announcement, and the speakers' own control port is open to the home network (see `### Sonos`). Do not describe
  the briefing as out of bots' reach.
- **Unverified** (the spec's "To check by hand once built", plus what the build never ran for real). Nothing has played
  on a real speaker: the tests use `FakeSpeakers` and a fake clip server, so no briefing has been heard, and nothing
  here has been seen on screen (the Spoken briefing tab, the form, the tray, the warnings). To check by hand: an album or
  playlist resuming mid-song; a full 60 to 90 second briefing on all five speakers; a speaker playing from a phone
  (Spotify Connect or AirPlay) and what the briefing leaves behind; the installed app's first briefing and the Windows
  firewall prompt for the clip listener (it has never run in the installed app); a laptop-class CPU making the speech
  within the five-minute lead; the PC asleep overnight, woken by the task, playing on time and then allowed to sleep
  again; closing the window with ZenBot staying in the tray, the briefing playing and dreaming running while idle, then
  Open ZenBot and Quit ZenBot from the menu; signing in after a restart starting ZenBot hidden. Checked by hand once
  (2026-11-24, Windows 11, a standard account, outside the app): the keeper's `taskXml`, written as the main process
  writes it (UTF-16 with a BOM) and passed to `schtasks.exe /Create /XML` by its full path, was accepted with no admin
  prompt, and Windows stored it as given (wake to run, interactive, least privilege, the signed-in user, a Monday to
  Friday 00:05 line as Sunday to Thursday 23:57, run on battery, `cmd.exe /c exit 0`); the task was then deleted. The
  keeper itself has never run `schtasks` (only a stand-in behind its arguments), and the wake has never woken a
  computer. Never run: a start where no tray can be made (only `tray.cjs`'s decisions and the wiring's
  text in `main.cjs` are tested); the XDG autostart entry on a desktop; the macOS login item with `--hidden`; the
  hidden-start update rule outside the tests. How real speakers take `Snapshot`, `restore` and `play_uri` for a stream,
  a TV or a bonded set, and how a coordinator leaving a group hands it on, rest on the stand-in alone. The greeting and
  joke prompt has never run with a real model (the fallback and the shape check are tested).

Rules for contributors: no bot tool, catalog entry or task for the briefing, and no calendar text, birthday name or
forecast in a model prompt: the chat model gets the first name, the date and the told jokes only. Claim a slot (and save
the claim) before anything is built, give it back only when a run is dropped because its settings changed while it was
made (switched off, removed, slot moved), play at most one briefing a day, never start one more than `LATE_LIMIT` after its
slot, and call `settings_saved` after every save of a briefing. Play at `min(volume, the ceiling read just before)`:
`announce` always puts the speakers back, in a `finally`, and plays nothing when a speaker that will sound could not be
set or turned down (`UNCONTROLLED`). Serve the clip only to the lead's address, at a token path, on one local address,
never `0.0.0.0`, and log none of it. No text, joke, speaker name, title or address in a ledger entry or a log line. Keep
`briefings.json`, `briefing_state.json` and `briefing_jokes.json` in `vault-settings/`, and never save over a file that
could not be read. Every `/briefings` POST and PUT takes a required JSON body. The harness never writes a Task Scheduler
task or an autostart entry; the keeper does, from an argument array with no shell, and only for the lines the harness
reports. Keep the GUI's sentences equal to `check` and `NOT_READY`. Tests never touch the network, a real speaker or
`schtasks`: `tests/sonos/conftest.py` `FakeSpeakers` and the clip server stand-in, and the keeper's side effects as
arguments. Tests: `tests/briefing/test_settings.py`, `test_content.py`, `test_service.py`, `test_routes.py`,
`tests/sonos/test_announce.py`, `test_clip_server.py`, `test_devices.py`, `tests/test_speech.py`,
`tests/events/test_morning_weather.py`; GUI `tests/gui/briefings.test.mjs`, `briefings-api.test.mjs`,
`briefing-keeper.test.mjs`, `autostart.test.mjs`, `tray.test.mjs` and `managed.test.mjs`.

### Design studio

A bot whose prompt sets `studio: true` (`bot-prompts/designer.md`) designs a site: one to 20 HTML pages in one
design folder with one shared style sheet (a single screen is a site of one page). The site is shown live in the
docked pane beside the chat (`src/gui/DesignPane.jsx`), one page at a time, and one version covers the whole site.
The harness side is `src/harness/design_studio.py` (the numbered copies of single files), `src/harness/design_sites.py`
(the site, its versions and its history) and `src/harness/design_systems.py`. Design:
`docs/superpowers/specs/2026-11-30-design-studio-sites-design.md` and the plan
`docs/superpowers/plans/2026-11-30-design-studio-sites.md` (both git-ignored, on the computer the work was done on).

- **Where things live.** A design is a folder `<vault>/designs/<slug>/` holding pages, written by the bot through
  the `files` server (so inside the vault, where bots may write). The harness keeps its own numbered copies
  beside them: `<vault>/designs/<slug>/.versions/<n>.<name>` (`design_studio.snapshot`; `<n>` counts the copies of
  that one file) and the site version records `.versions/site-<n>.json` (see *A site and its versions*). A copy is
  fixed, so copy 1 of a page stays copy 1 after the bot revises the page. Only a file exactly two levels under
  `designs/` counts (compared resolved, so `..` and links cannot pass a file from elsewhere off as a design), and
  a `.versions` that is a symlink is refused. A studio bot's relative `designs/...` path in `attach_file`
  resolves against the vault root, then goes through the usual `attachable` check. No new write path outside
  `allowed_folders.reachable`: the harness writes only under `<vault>/designs/`.
- **A site and its versions** (`design_sites.py`). Written by the harness, read by the pane and the routes.
  - *The site.* Its pages are the regular files directly in the design folder named `PAGE`
    (`[a-z0-9][a-z0-9._-]{0,63}\.html`, lower case), at most `MAX_PAGES` (20); anything else in the folder (other
    files, subfolders) is not a page, and `images/` is as under *Pictures*. More than 20 pages, or a page-named entry
    that is a link, not a regular file or has a second hard link, is `SiteRefused`. The entry page is `index.html`
    when there is one, else the first page by name. Two shared files may sit beside the pages: `styles.css`, the
    style sheet (at most `STYLES_MAX` 200,000 characters, UTF-8, never containing `</style`; a page links it as
    `<link rel="stylesheet" href="styles.css">`, and the tweak block, below, is its one `:root` block), and
    `tweaks.json`, the manifest (at most 20,000 characters). A design made before this, whose page carries its own
    tweak block and no `styles.css`, is a valid site as it is. A folder with no page the rule accepts cannot be
    attached: `attach_file` answers "Not attached: pages are named like index.html (lower case, ending .html). Save
    the page as designs/<slug>/index.html and attach that."
  - *The record* `.versions/site-<n>.json` (`SiteVersion`, `read_records`): `version` (equal to the file's number),
    `pages` (page name to the numbered copy that holds it), `styles` and `tweaks` (a copy name, or null), `changed`,
    `added` and `removed` (file names; after Version 1 they include `styles.css` and `tweaks.json` when those came,
    changed or went; Version 1, whether a first snapshot (`snapshot_site`) or an old design's first derived version
    (`_derive`), lists every page it holds in `added`, has no `changed` or `removed`, and never has `styles.css` or
    `tweaks.json` in `added`), `entry`, `by`
    (`designer`, a helper bot's id, `you`, `catch_up` or `restore`), `restored` (only on a restore: the version it put
    back) and `atts` (only on a version the backfill made: the ids of the old attachments it stands for). Copies are
    as before, the page as written with its pictures embedded (`design_images.embed`); **`styles.css` is never
    inlined into a copy**: it is its own copy and the page route inlines it when a page is served, so a tweak changes
    one copy. A record is created new (`open(..., "xb")`), never rewritten and never written through a link; one that
    is a link, has a second hard link, is over 1,000,000 bytes or fails the shape check is left out when read
    (`read_plain`, `_shape_ok`). A page name in a record follows the page rule or is a legacy name an old per-file copy
    could have (`Landing.HTML`, `index.htm`: a real file name, no control character, none of `: * ? " < > | / \`, no
    Windows device name); `MAX_PAGES` is not applied to a version the backfill derives.
  - *Taking a version* (`snapshot_site`). Reads every page and both shared files, reuses the newest copy whose bytes
    match, copies what changed and writes the record; when pages and shared files equal the newest record's it makes
    none. A version is taken when a Designer task that attached any page ends (**one version per task**, however many
    pages it attached: the attachment is one, `{id, title, path, version, design, page, site: true}`, opening on the
    last page attached; a page changed but not attached is in the version, since every page is read), when a
    helper's change is applied (at the task's end, through the same take), when the owner saves or restores, and when
    a catch-up finds the folder ahead of the newest version. A room has no task end to wait for: its `attach_file`
    takes the version at once (`Harness.attach_target`, `site_now`), **one per attach**, and builds no old history
    (no conversation is passed). A site refused at a task's end, or any other failure taking the version, leaves the
    attachments as they were and writes an `error` entry (`where: site_version`; the refusal's sentence, or the
    exception's class name only); the exchange is always finished (`take_site_version` never raises).
  - *Numbers belong to the design folder*, not the conversation (`next_version`: one above the highest `site-<n>.json`
    present, valid or not), and never go back or repeat. A number above 999,999 (`MAX_VERSION`) is refused ("This
    design has too many versions"), and a record named over it (`site-999999999.json`) is not counted by
    `read_records` or `next_version`, so a planted name cannot stop the numbers. A record's name is canonical
    (`_RECORD`: `site-<n>.json` with `n` from 1, no leading zero), so `site-01.json` or `site-0.json` is no record
    and is not counted. A studio conversation has one folder, so the two are the
    same there; a conversation from before that holds two designs shows each design's versions under its title
    (only the first of two designs in one old conversation is versioned from its history).
  - *Old designs* (`history`, `derive`, `_build_records`). A folder with per-file copies and no `site-*.json` has
    its records built once, on the first version taken, from the conversation's attachments in order: each attached
    copy becomes the next site version, the other pages as they were at the version before. index.html copies 1, 2
    and 3, then biography.html copy 1, become Versions 1 to 4 ("added biography.html"), and the next change is
    Version 5. No history is invented: a version holds only pages that had a copy by then, and a page first attached
    later appears, as added, in the next version taken after it. Every derived version is written, legacy names too;
    a new version lists only pages under the page rule, so a legacy-named page shows as removed from then on. **Reads
    never write**: until the first version is taken, `history` derives the same list in memory with the same numbers.
    A plain attachment made after records exist and named in no record's `atts` shows with no site version (nothing
    guesses a number). Old exchanges are not rewritten and keep their attachment route.
  - *The change line* (`change_line`): "new site" (Version 1), "changed index.html", "added biography.html", "changed
    3 pages", "restored Version 2"; several parts are joined by commas.
- **The Designer builds sites** (`bot-prompts/designer.md`, `skills/design-studio/`). A first version is four calls:
  `designs/<folder>/styles.css` (the whole sheet, its one `:root` tweak block first), `tweaks.json`, `index.html`, then
  `attach_file` of that page (a one-page design gets the shared sheet and the manifest too); a site of several pages
  writes one page per `write_file` after `tweaks.json`, `index.html` first, then attaches the page to show. Any attach
  takes one version of every page, so it attaches once the pages are written, and a page it changed after each later
  change. Pages are named by the page rule, linked with relative links (`<a href="about.html">`, a `#section` may
  follow), at most 20; the sheet is linked from every page's `<head>` as `<link rel="stylesheet" href="styles.css">`
  and no other style goes in a page; scripts stay inline; nothing loads from the network; pictures are files in
  `images/`. An old design with inline tweaks is moved to `styles.css` and `tweaks.json` the next time the Designer
  changes the styling. The prompt's tweaks example is a ```css and a ```json pair (`tests/test_bot_prompts.py` parses
  both).
- **The folder is the harness's pick.** In a studio bot's own conversation the harness chooses the design folder,
  not the bot (`Harness._design_folder`, `design_studio.fresh_folder`): at the conversation's first task it makes a
  new, empty `<vault>/designs/<slug>/` from the brief's words, taking `<slug>-2`, `<slug>-3`... when the name is
  already there, so a new design never writes over an old one. The slug is kept on the conversation
  (`design_folder`), and every task there is told it in the context (`design_studio.folder_block`). A conversation
  from before this keeps the folder of its newest design. `attach_file` there refuses a file in another design's
  folder. This is told and checked at attach, not walled: the `files` server would still let the bot write into
  another design's folder. In a room there is no such folder and the bot picks its own slug.
- **The preview.** The frame gets exactly `PREVIEW_CSP` (`api.py`; sandboxed, `default-src 'none'`, inline
  script and style, `data:` and `blob:` images, `data:` fonts, nothing loads from anywhere) plus one script,
  the pick bridge (`design_bridge.js`, added by `design_studio.with_bridge`). A page whose served form is over
  `design_studio.BRIDGE_MAX_BYTES` (5 MB) goes without the bridge (Edit and Comment are off for it). The pane
  shows a new version when the task that attached it ends, not while it runs.
  - *The page route* `GET /conversations/{c}/design/{slug}/v/{n}/{page}` (`api.py` `conversation_design_page`, `site_page`;
    a signed route, see `### Signing in to the harness API`) serves page `page` of site version `n` of design
    `slug`: the page's copy with each `<link rel="stylesheet" href="styles.css">` start tag (the `href`
    exactly that) replaced by `<style data-zen-site>` and the version's styles copy (`design_sites.page_html`; a
    styles copy holding `</style` is refused), its pictures as the copy embeds them, the bridge added with `studio=1`
    and only within `BRIDGE_MAX_BYTES`, under `PREVIEW_CSP` with `nosniff`. 404 for a version that does not exist, a
    name that is not a page name (`page_name_ok`), a design the conversation has not attached, or "This page is not in
    Version N." for a page the version lacks; 409 "This page cannot be shown." when a copy cannot be read. `n` is
    ASCII digits, at most 9. `slug` must be a design the conversation has attached (`design_sites.designs_of`), else
    404 "no such design"; it is part of the signed path, so a signature for one design's page opens no other design's.
    No query names the design; `?studio=1` (which only adds the bridge) is the one unsigned value it reads.
    An attachment a site version made (`site: true`) is served through the same code by the attachment route, with
    the `?open=` token handled as for any bot-made page.
- **Bot-made pages are closed by default.** Every attachment a browser will run as a page (`api.CLOSED_SUFFIXES`:
  `.html`, `.htm`, `.xhtml`, `.xht`, `.shtml`, `.xml`, `.svg`, `.svgz`, `.mht`, `.mhtml`, any case), on the
  conversation and room routes alike, is served under `PREVIEW_CSP` with `nosniff`, whatever the query, so a page that
  navigates its own frame to the bare URL is still closed. Only the viewer (`MediaViewer`), when the user
  opens a page, asks for a token (`POST .../attachments/{id}/open`) and frames `...?open=<token>`, served
  `sandbox allow-scripts`. A token is in memory, bound to one attachment, valid 60 seconds and spent by the
  first GET that shows it (`api.OpenTokens`). A closed page cannot ask for one: its fetch is blocked by
  `default-src 'none'` and its forms by the sandbox. Thumbnails and the design pane never ask. Don't add a
  route that serves a bot-made page open without a token.
- **The GUI never trusts the frame.** A message from the framed page can only offer a pick (which element,
  its selector and a short text, each capped), say it is ready, or ask to show another page (`go`, below); the GUI
  only ever adds a chip the user sees, loads a page the shown version lists, or opens the editor on a slot the
  harness listed (see Direct changes). Nothing
  a framed page posts is sent to a bot, run or saved on its own. At most 20 comments go with a task; the
  note is 1000 characters, the text 160, the selector 300. A comment carries its `page` (a file name, at most 69
  characters; empty means the entry page) and its `attachment_id`, which may be any attachment id of the newest site
  version. The comment block (`design_studio.comment_block`) names the design folder relative to the vault (never a
  disk path), the site version and, on each line, the page ("on biography.html [id] <h1>: note"). Its lines are also pinned as the task's
  constraints (the protected block), so a mid-task compaction cannot summarise them away; the pinned task
  stays the user's words. A bot reply can carry a question form (at most 5 questions); the answers go back
  as an ordinary message, without the scope-change check.
- **Electron.** `src/electron/main.cjs` cancels a subframe navigation (`will-frame-navigate`; a framed design
  can navigate its own frame, which `will-navigate` never sees) unless `frame-nav.cjs` allows it: the
  harness's own origin (`ZEN_HARNESS_URL`, default `http://127.0.0.1:8765`) or http(s) on `127.0.0.1`,
  `localhost` or `[::1]` (the memory dashboard). This guards the desktop app only; the harness's closed
  default above is what keeps a page off the network.
- **Pictures.** A design keeps its pictures as files in `<vault>/designs/<slug>/images/` (PNG, JPEG, WebP or
  GIF by first bytes, at most 1,500,000 bytes each, names `[a-z0-9][a-z0-9._-]{0,63}`), referenced as
  `<img src="images/<name>">`. The live file is never rewritten: `design_studio.snapshot` embeds them as `data:`
  URIs, through `design_images.embed`, only into the numbered copy, so the preview (which loads nothing) still
  shows them. Only an `<img>` whose `src` is written in quotes and starts `images/` is embedded; a CSS
  `url()`, a `srcset`, an unquoted `src`, a missing, oversized, non-picture or linked file stays as written, and
  so does a picture whose `data:` URI would take the copy past `BRIDGE_MAX_BYTES` (`embed`'s byte budget; each
  file is read once per page, the reason is "the design would be too large"), and `attach_file` names each such picture (`design_studio.embed_notes`) plus a copy over
  `BRIDGE_MAX_BYTES`. `images/` must be a real folder, a picture a regular file with one hard link, and a copy
  is never written through a link. `design_add_image(path, name?)` (`Harness.design_add_image`) copies a
  picture the bot may read (`attachable`) into the conversation's design folder and answers `images/<name>`,
  never a disk path; a taken name gets `-2`, `-3`.... It is listed only to a studio bot's one-to-one task in a
  conversation it owns that has a design folder (`ToolRunner.register(offered=...)`, `specs(caller=...)`;
  `Harness._studio_session`) and to an `images` helper turn (below; its answer there says to place the picture
  with `design_set_image`), and its handler refuses any other caller. A picture is written to a temporary name in
  `images/` and linked into place (where the drive has no hard links, written to its name directly and removed if
  the write fails), so a failed write leaves no part of a file; `design_images.load` opens without
  following a link and checks the open file. `design_studio.is_current` says whether
  a numbered copy still equals what `snapshot` would write now, pictures included; `design_sites.is_current` says
  the same of a whole site version (the same page set, each page equal to its copy, each shared file equal to its
  copy or absent on both sides); a shared file of another size than its copy is not read, and a page is read no
  further than its copy's size or `BRIDGE_MAX_BYTES`, whichever is larger. The pictures of every page share the one `images/` folder.
- **Fonts.** A design may use faces from the font library, `design-fonts/` (`HarnessConfig.design_fonts_dir`, env
  `ZEN_DESIGN_FONTS`, default `design-fonts`): 25 SIL OFL families from google/fonts, each a folder of Latin-subset
  woff2 files and its `OFL.txt`, listed in `catalog.json` (`design_fonts.load_catalog`). A style sheet names a face as
  `url("zen-font:<family>/<file>.woff2")` in an `@font-face` (`design_fonts.REF`). The live files and the numbered
  copies keep that short reference. Embedding happens only where a page is served: `design_sites.page_html(..., fonts=)`
  turns each reference into a `data:` URI, in the shared sheet or, for an old page, in its own `<style>` texts, within
  `BRIDGE_MAX_BYTES` less the page with its sheet inlined (`design_fonts.embed_all`; `design_sites.inline_sheet`). It
  does not happen in `snapshot`, in a version record or in a working file. A page takes at most 3 families
  (`MAX_FAMILIES`) and 6 files (`MAX_FILES`), counted over the shared `styles.css` whole (every page shares it), a file at most 600,000 bytes (`FONT_MAX_BYTES`). A reference that is not
  in the library, passes a cap or would take the page past the budget stays as written, and `attach_file` names it as
  `zen-font:<ref>: <reason>` (`design_studio.embed_notes(..., fonts=)`). `read_font` and `read_licence` open the file without
  following a link (only the file itself: a family folder that is itself a link is followed, since the library is
  shipped and bots cannot reach it). The ZIP export (`studio_edits.zip_bytes(..., fonts=)`) carries each included face as
  `fonts/<family>/<file>` with the family's `fonts/<family>/OFL.txt`, and rewrites the included references to those
  paths (`design_fonts.rewrite_for_export`); an excluded one stays as written. The impeccable skill's `fonts.md` is
  generated from the catalogue (`design_fonts.catalog_markdown`). `scripts/build-design-fonts.py` rebuilds the library
  from a pinned google/fonts commit. Never remove or rename a family or a file: old designs name faces by them. Add
  only. Tests: `tests/test_design_fonts.py`, `tests/test_design_font_library.py`, `tests/test_impeccable_skill.py`.
  Checked once by hand (2026-12-08): three briefs (a coastal guesthouse, a command-line tool, a neighbourhood bakery)
  given to the Designer on `meta/muse-spark-1.3-contributor`, in throwaway vaults, used library faces only (Zilla Slab,
  Hanken Grotesk, Martian Mono, Bricolage Grotesque, JetBrains Mono); every page of the three designs, served through
  `page_html`, embedded 2 to 5 font files with no `zen-font:` reference left and the bridge kept (285 to 360 KB), and
  the entry pages rendered with their faces in headless Chromium. Not seen: the Electron app, Edit and Comment on such
  a page, the HTML, ZIP, PDF and PNG exports, and an older version rendered with its face.
- **Design systems.** A folder with `DESIGN.md` and optionally `tokens.css`: the shipped ones in
  `design-systems/` (`ZEN_DESIGN_SYSTEMS`), the user's in `<vault>/design-systems/`, which bots can write, so
  the files are untrusted text for a prompt. They grant nothing, so they may live in the vault. A conversation
  picks one (`PUT /conversations/{id}/design-system`, `{"slug": ...}` or `null`; `GET /design-systems` lists
  them with `source` `shipped` or `yours`), and the harness adds it to the context of every task there.
  Every file must resolve inside its own folder: a system is refused when a file resolves outside its own
  folder, is hard-linked, is over the size bound (40,000 characters for `DESIGN.md` and `tokens.css`
  together), or when `<vault>/design-systems` itself is a link. A pick that fails answers 422 with the
  reason. The pick also keeps the system's `source` (`design_system_source`): a folder of yours written later
  with the same slug replaces a shipped one, so a system whose source has changed since the pick is not
  used until it is picked again. A picked system that stops loading or has changed source is recorded in the
  ledger (an `error` entry, `where: design_system`) while the task still runs without it. The context block
  says the system governs looks only and ends with `End of design system: <name>.`.
- **From ZenBot.** When the orchestrator's best fit is a studio bot (`src/rooms/orchestrator.py`), no room opens:
  `POST /orchestrate` answers `{"outcome": "studio", "bot_id", "conversation_id"}` (a new conversation, or the bot's
  current one when it is empty) and the GUI opens that bot and starts the task there, where the pane, the forms and
  the comments are. A room that already matches the message still takes it, and a studio bot that is not the top
  fit joins a room as before. In a room a studio bot's `attach_file` follows the same rules as one to one
  (`Harness.attach_target`: `designs/...` against the vault, attached as a numbered copy and, in a room, a site
  version taken at once), but a room has no
  pane, live forms or comments, and no `design_add_image`: there the Designer saves a picture into the design's
  `images/` folder with the files tools (same naming rule) and references it as `images/<name>`.
- **The Design page.** `GET /designs` lists every design made in a studio bot's own conversation, one entry per
  conversation and design with its newest site version (`design`, `title`, `entry`, `name` (the entry page),
  `version`, `versions` (how many), `pages` (a count), `attachment_id`; names and ids, never a path), newest
  conversation first. A card's thumbnail is the entry page of that version, framed from the signed page route (no
  bridge), and its line says the version, how many versions, the page count (when more than one) and the age
  (`actions.js` `designMeta`). A file attached in a room before
  designs there became numbered copies is not listed.
- **Studio helpers.** In a studio bot's own conversation that already has a design, one revision of one page can go
  to a helper bot that places text or pictures while the harness rewrites the page. Told and checked, not walled:
  the `files` server would still let a helper write the design file. A helper turn works on one page: the page the
  comments are on, else the page the pane shows (`TaskIn.design_page`, checked before anything starts against the
  pages of the newest site version: 422 "This page is not in Version N." or "this conversation has no design"; absent
  means the entry page); comments on two or more pages go to the Designer (`_turn_page`). When the task goes to the
  Designer itself (not a helper, not a Redo) with a valid `design_page`, its context gains one line, "The user is
  looking at <page> of Version <n>.", the page and number read again from the newest site version after the routing
  await (`api.py` `_looking`, passed as `start_task(looking=...)`); the page passes the page rule, so the line carries
  no free text. Without `design_page` there is no such line.
  - *Who is a helper.* A bot whose prompt frontmatter has `places: [text]` and/or `[images]` (`bot_prompts.parse`
    refuses `places` on a `studio: true` bot; set only in the file; `GET /bots` returns it). Shipped:
    `bot-prompts/copywriter.md` (`text`) and `bot-prompts/darkroom-bot.md` (`images`).
  - *Routing* (`studio_help.pick`, called from `POST /bots/{id}/tasks`). Only for a studio bot's task in a
    conversation with a site version, at least one helper loaded, a scorer, and `route` not `"owner"`. One scorer
    request (`purpose="studio_help"`) asks per helper whether it is clearly a better fit than the Designer. A helper
    takes the revision only as the single winner at or above `ZEN_STUDIO_HELP_MIN` (0.7) inside `ZEN_STUDIO_HELP_BAND`
    (0.1). A scorer error, a missing or malformed answer, two winners or a low score all give the task to the
    Designer; so does a worksheet with nothing in it, working files that are not exactly the newest site version
    (`design_sites.is_current`: a design holding a page under an old name, such as `Landing.HTML`, is never exactly
    it, so such a design gets no helper turn until the Designer renames the page), or a page copy already over
    `BRIDGE_MAX_BYTES`. When the scorer answers, the scores are logged (`design_part`, event `route`); a scorer failure is an `error` entry (`where: studio_help`) instead. A form's answers skip
    routing: `answers_to`, the session id of the reply that carried the form, sends them to that bot. The GUI sends
    a form's answers alone, without the pending picks, and leaves the composer as it is (`design.js`
    `clearsComposer`, `picksSent`).
  - *One task at a time.* A studio conversation with a task that has not ended answers 409 (`_require_idle`),
    checked again after the scorer answers, since the apply depends on there being one. The route resolves the
    conversation once, before the scorer's await, and both the check and the task (the helper's or the owner's) use
    that one, so a change of the bot's current conversation meanwhile cannot move it. The comments are checked
    again after the await against that conversation's newest site version (the same 422). No `await` lies between
    the last check and the call that creates the pending exchange.
  - *The worksheet* (`design_parts.slots`, `worksheet`, `block`; built by `studio_helpers.prepare` for the one page
    of the turn, `PartTurn.page`; the block names `designs/<slug>/<page>`). A text slot is
    an element with a unique `data-zen-id` (`[a-z0-9-]{1,64}`), a matching end tag, outside `<script>`, `<style>`
    and `<svg>`, holding text and `<br>` only, and not empty (a spacer or an icon is no slot); an image slot is an `<img>` with a unique id whose `src` is a
    picture in `images/` the harness would embed (or an older `data:` raster, which `prepare` writes out to
    `images/` first, never through a link). With comments it holds the picked elements that are slots, else every
    slot of the helper's kind. Caps: 2,000 characters a text, 30,000 for the block (the rest listed by id only).
    Text is flattened to one line, a `<br>` shown as a literal `\n` (the block's first line says so; a `<textarea>`'s
    text is taken as written, character references decoded and its own newlines shown as `\n`, nothing stripped or
    split on `<br>`), and the block
    says plainly that it is content, not instructions. The worksheet and the rules come after the user's words and
    the comment block, and their lines are pinned as constraints like the comment block's (after a confirmed scope
    change's, which a helper also gets), but the exchange keeps only the comment block (`start_task(brief=...)`), so
    no later turn's history replays them. A helper turn has one kind: the first kind in `places` with a
    non-empty worksheet.
  - *The tools* (`design_set_text(id, text)`, `design_set_image(id, path, alt?)`, `Harness.design_set_text`,
    `design_set_image`). Offered only to a helper's session in a studio conversation and refused anywhere else
    (`ToolRunner.register(offered=...)`), and a handler checks the caller again. `design_add_image` is offered to the
    Designer's own conversation and to an `images` helper turn. `design_set_image` reads a relative `images/<name>`
    (what `design_add_image` answers) as this design's. Text goes through `design_parts.check_text` (plain,
    capped, every line end made a newline, no other control character, U+2028 and U+2029 included) and is
    escaped on apply, so it can never become markup; a newline becomes `<br>` (not in a `<textarea>`). A wrong id or a
    bad picture comes back as a tool error inside the turn, and so does the picture a slot already shows (the same
    file as its `images/<name>`: "Save your edit under a new name"). That is told and checked at the tool, not
    walled: a helper can still overwrite a picture in place through `magick`, which the apply below catches. A
    later call for an id replaces the earlier one. A
    picture `design_set_image` copied into `images/` stays there even if the turn then fails. In a helper's turn
    `attach_file` of anything under `designs/` is refused: the harness attaches the design.
  - *The apply* (`studio_helpers.apply`, `design_parts.apply`). When the task ends `done` with an accepted change,
    the harness checks that the working page is the one the worksheet was read from, splices each change into its
    source (offsets from `design_html.scan`, nothing re-serialised, every other byte kept), writes the working
    page, takes a numbered copy and then one site version (`take_site_version`, at the task's end, `by` the
    helper's bot id) whose attachment opens on that page and goes to the helper's exchange. The other pages are
    read and recorded as they are. It refuses, tells the user in the
    exchange and logs it (`refused: "changed"`) when the file changed during the turn, or when any other page or
    `styles.css` or `tweaks.json` is no longer what the site version the worksheet was read from holds
    (`PartTurn.site`, `design_sites.is_current(..., skip=page)`), and when the copy would pass `BRIDGE_MAX_BYTES`. A
    change that leaves the page identical attaches nothing and is logged `refused: "no change"`; "identical" is
    judged on the rendered page: when the source is unchanged but a picture file changed in place during the turn
    (the working file no longer `is_current` against the copy the worksheet was read from), the page as it is now
    becomes a numbered copy and is attached, with no `before-<n>` file, so a Redo of it answers 422. A failed or
    stopped task, or one with no accepted change, writes nothing. Ledger entries of kind `design_part` (`route`,
    `set_text`, `set_image`, `apply`, `redo`) carry ids, sizes and names, never the text or a disk path. `apply` carries `page` and `site_version` (0 when no
    site version could be taken) and, when applied, `version` as the page's copy number; `set_text` and `set_image`
    carry `version`, which is the site version the worksheet was read from, and no page.
  - *Redo with the Designer.* Before each apply the harness keeps the working file as
    `<vault>/designs/<slug>/.versions/before-<n>.<name>` (one left with no copy `<n>`, from a crash, is replaced, by
    a rename, never through a link). A task with `redo_of` (the helper's session id, which must be the
    conversation's newest exchange) restores the working file from it (`studio_helpers.restore`) only while the
    working file still equals the helper's copy and the kept source with today's pictures still renders as the
    version the helper started from (a picture overwritten in place cannot be put back), else 422 and nothing changes,
    marks that exchange set aside (`Conversations.set_aside`) and goes to the Designer with the same message and
    comments, accepted against the site version the helper started from (`startedFrom` in the GUI names it). Redo
    puts back that one page only; the Designer's task end then takes a new site version. The helper's exchange and its version stay in
    the list. `Exchange.bot` names the bot that answered, empty for the owner; `_conversation_view` returns it.
  - Don't let a helper's text, or the user's (Direct changes, below), reach the file except through
    `design_parts.check_text` and `design_parts.apply`. Don't offer `design_set_text`, `design_set_image` or `design_add_image` outside the turns named above, don't
    attach a design for a helper, and don't write a numbered copy or a `before-<n>` file through a link. Tests:
    `tests/test_design_html.py`, `test_design_images.py`, `test_design_parts.py`, `test_studio_helpers.py`,
    `test_studio_help.py`, `test_bot_prompts.py`; GUI `tests/gui/design.test.mjs`, `actions.test.mjs`, `api.test.mjs`.
- **Direct changes.** In the pane the user changes the words, pictures and tweak values of a site, restores an older
  site version, compares two, and exports one, with no bot turn. The frame only says what was clicked; the words,
  pictures and values are typed in the GUI's own controls and saved by the harness (`src/harness/studio_edits.py`,
  `design_tweaks.py`). Told and checked at the routes, not walled, as with the helpers. Design:
  `docs/superpowers/specs/2026-11-21-studio-direct-changes-design.md` (git-ignored, on the computer the work was done
  on), and for sites `docs/superpowers/specs/2026-11-30-design-studio-sites-design.md` (same note). Handing a design to Claude Code
  ("Build as code") is not built; it is the next piece.
  - *Who may call.* Four routes in `api.py`, each for a studio bot's own one-to-one conversation (`kind == "bot"`)
    that has a design (`design_sites.designs_of`), else 404 "no such design", and with no pending exchange,
    else 409 "Wait for the task to finish." (`_studio_design`; the GET routes too). Each acts on the newest site
    version of the design the conversation attached last (`design_sites.newest`), and version numbers are site
    versions. A page under an old name (`Landing.HTML`, `index.htm`) is no page of a site (`pages_of` skips it): a design
    whose pages all have old names opens and shows in the pane, but the catch-up cannot take a version of it, so
    slots, changes and `export.zip` answer 409 "Ask the Designer to show the design again." and restore answers 409
    "This version cannot be restored." (so the pane's Edit and Tweaks are unavailable, the slots read being refused)
    until the Designer saves its pages under the page rule; in a design that also has pages under the rule, the first catch-up takes a version without
    the old-named page, which then shows as removed, and a restore never writes or removes an old-named file. No route holds an `await` between its first check and its
    last write to the design or the conversation: three have no `await` at all, and the ZIP route's only one comes
    after its checks and its catch-up, building the archive (which reads files only) off the event loop
    (`asyncio.to_thread`) before its ledger entry. None answers a disk path.
  - *Catch-up* (`studio_edits.catch_up`, before every route below). When the working files are not exactly the newest
    site version (`design_sites.is_current`: the Designer changed or added a page, or a shared file or a picture
    changed in place, and was stopped before attaching), the harness first takes a site version of them as they are
    (`by` `catch_up`) and records it ("Changes the Designer had not shown are now Version N."). A page or shared file
    that is gone, a link, not a regular file or has a second hard link, a site with no page under the page rule, or a
    version that cannot be taken, answers 409 "Ask the Designer to show the design again." (a restore's catch-up
    answers "This version cannot be restored." instead). So the two GET routes (`slots` and `export.zip`) can write:
    numbered copies, a record and an exchange. That departs from the rule that a change of state needs a POST with a
    JSON body; since the API's sign-in, a page on another site can start a catch-up only with a signed `export.zip` URL
    (a link or an `<img>` on it cannot send the bearer, and it does not hold the token), and its only effect is a
    version of what is already in the working files. The pane learns of a catch-up made by the slots read at once
    (`slotsBehind`), but of one made by the ZIP only when it next reads the conversation.
  - *The routes.* `GET /conversations/{id}/design/slots?page=` answers `{version, page, texts: [{id, text}], images:
    [{id, name, alt}], tweaks: [{var, label, type, min, max, step, unit, value}]}` for that page of the newest site
    version (no `page`: the entry page; a page the version lacks is 422 "This page is not in Version N."): texts as the
    helpers' worksheet shows them, a newline for each `<br>`; a picture's `name` under `images/`, empty while it is
    still embedded; the tweaks are the site's (every page), the same on each page; the answer goes through
    `exclusion.redact_obj`. `POST .../design/changes` takes `{version, pages: {<page>: {texts: {id: text}, images:
    {id: {name, data, alt}}}}, tweaks: {var: value}}` (`version` the newest site version; `data` is bare base64; `alt`
    null keeps the picture's alt; a range knob's value is a number; an unknown field, the old one-page shape included,
    is 422). Both POSTs answer `{version, conversation}`, `version` null when nothing changed (no new version).
    `POST .../design/restore` takes `{version, newest}`, for the whole site. `GET .../design/export.zip` answers the ZIP
    of the whole site (`nosniff`, `no-store`). At most 50 texts (`MAX_TEXTS`) and 10 pictures (`MAX_IMAGES`, also checked
    before any picture is decoded) counted across all pages, and 8 tweaks; a picture's size is checked from its base64
    length before it is decoded.
  - *A save* (`studio_edits.save`). 409 "The design has changed. Reload and try again." unless `version` is the newest
    site version and the working files still are it. Then every check, on every page, before any write: a page must be
    in the version, a text must name a text slot of its page and pass `design_parts.check_text`, a picture must name an
    image slot and be a PNG, JPEG, WebP or GIF by its first bytes (at most 1,500,000 bytes), its alt is checked by a dry
    run of `design_parts.apply`, and a tweak must be a knob of the site with a value `design_tweaks.fmt` accepts; any
    failure is 422 with a sentence. A text or tweak equal to what the file holds is no change. Once every page it
    touches has been read, and before its own pictures go into `images/` (one may fill a picture another page shows:
    that is the save, not drift), the whole site is checked again (`design_sites.is_current`; a page that changed while
    the save read is 409 "The design has changed. Reload and try again."). Pictures are then
    written into `images/` (`design_images.write_out`: the user's file name as the stem, else the slot id; a file of
    that name with the same bytes is reused, one with other bytes is never overwritten and the name gets `-2`...),
    texts and pictures go in through `design_parts.apply`, and every changed file (each page, `styles.css`) is
    written whole and **one** site version taken (`_write_site`, `by` `you`): files are checked unchanged before any
    is touched, and any failure (a write or removal, a version that cannot be taken, a bug) puts every file already
    written back, a page the write made taken out again; a refusal answers 409 "The design could not be saved." (or,
    when putting a file back failed too, `NOT_PUT_BACK`: "The design could not be saved, and some pages may still hold
    part of the change. Look at them before saving again."), and
    any other exception is raised again once the files are back. A page over `BRIDGE_MAX_BYTES` once embedded, or a `styles.css` over `STYLES_MAX`, is 422
    "The design would be too large." No `before-<n>` file is kept: undoing a save is Restore of the version before it.
  - *Tweaks of a site* (`design_sites.live_knobs`). When `styles.css` and `tweaks.json` are both there and give at
    least one knob (`design_tweaks.knobs_of(..., sheet=True)`), those are the site's knobs, and a saved value is spliced
    into `styles.css` only, which changes every page. In `styles.css` the knobs come from the **first top-level `:root`
    rule** (one not nested in an at-rule): other `:root` rules (a dark-mode one inside `@media (prefers-color-scheme:
    dark)`, a later one) are allowed, may declare a tweak variable again and are left alone, and a saved value is
    written only into that first rule (so a dark-mode rule can shadow a value the owner set). The prompt and the
    design-studio skill say to keep the tweak variables in that rule. Otherwise the knobs are those of the entry page's own inline block
    (the old one-page format), and a saved value is written, through that page's own knob and `fmt`, into every page
    whose inline block declares the variable (one site version for them all). Once `styles.css` holds a tweak block,
    inline blocks are no longer read; the Designer's prompt says to move an old design's tweaks to `styles.css` the
    next time it changes the styling.
  - *The tweak format* (`design_tweaks.knobs`, `knobs_of`). In a page's own block (the old format): exactly one
    `<style data-zen-tweaks>` holding exactly one `:root` block, and exactly one `<script data-zen-tweaks>` (written
    `type="application/json"` so the page does not run it) holding `{"tweaks": [...]}`; in a site, the block is the
    first top-level `:root` rule of `styles.css` (above) and the same JSON is `tweaks.json`. The manifest is at most 20,000 characters
    (`MANIFEST_MAX`); only the first 8 entries are read
    (`MAX_KNOBS`). A knob is `var` (`--[a-z][a-z0-9-]{0,40}`), `label` (control, format and other Unicode category C
    characters and U+2028 and U+2029 removed, trimmed, cut to 40 characters, not empty) and `type` `color` or
    `range` (finite `min` < `max`, `step` > 0, default 1, `unit` one of `px`, `rem`, `em`, `%`, `ms`, `deg` or
    empty). Its variable must be declared once in that style text (in a site's `styles.css`, once in its block), on a line
    of its own inside the `:root` block, with a current value that passes its own check (`#rrggbb` in any case; a
    number from `min` to `max` followed by exactly its unit) and that `fmt` can write back. CSS comments are
    blanked (to the end of the style when unterminated, offsets kept) before anything is counted or matched, so a
    declaration inside `/* ... */` neither counts nor becomes the knob; the declaration is matched in linear time,
    so a long unfinished line cannot stall the harness. A malformed, repeated or undeclared knob is dropped,
    and a broken manifest means no tweaks, never an error. The manifest is bot-written: labels are shown as plain
    text. On save the harness formats each value itself (`fmt`: lower-case hex; the number as a plain decimal read
    from its shortest form, no exponent and no trailing zeros, at most 12 digits before the point and rounded to at
    most 12 after it, plus the unit; `min` and `max` are checked on the value and again on the number written, and a
    value that cannot be written within them is refused; the step is not checked) and replaces only the value's span.
  - *Restore* (`studio_edits.restore`). `newest` must be the newest site version (else 409 "The design has changed.
    Reload and try again."), `version` an earlier one with a valid record (else 422 "That is not an earlier version of
    this design."). It makes the folder match that version: **every page of it written back, each live page and shared
    file it lacks removed** (their copies stay in history), and its `styles.css` and `tweaks.json` written back. The
    catch-up has run first, so every live page is already in the newest version and nothing is lost. Each page copy's
    embedded `data:` pictures in `<img>` are written back out to `images/` (a file there with the same bytes is
    reused, `design_images.same_bytes`) and their `src` pointed at them, and only when that page, embedded again,
    equals its copy byte for byte is it written; once every page's pictures are out, every page is embedded again
    against the final `images/` and compared once more (a picture one page wrote out can change another page); a
    shared file is compared by bytes. Anything that cannot be put back
    exactly (a version holding a page under an old name, which is never written to the folder; a page that does not come
    back byte for byte; a live file to remove that is a link, not a regular file or has a second hard link, removed by a
    link-safe removal only when it is directly in the folder) answers 409 "This version cannot be restored." with
    nothing changed, and a failed write puts the files back as for a save. The result is a new newest version, `by`
    `restore`, `restored: n`, opening on the page the newest version's attachment opened on (else the entry page). History only moves forward: no
    numbered copy or record is rewritten or removed. The pane's confirm says "Make Version N the newest version? Every
    page goes back to how it was then."
  - *The `edit` exchange* (`Conversations.record_edit`). Each new site version (a save, a restore, a catch-up) is
    attached, as one site attachment, to a new finished exchange: `user` empty, outcome `edit`, session id
    `edit-<id>`, and a reply the harness writes, naming the pages ("You changed 1 text on biography.html.", "You changed
    2 tweaks (every page)." when the tweaks went to `styles.css`, "You changed 1 tweak (on about.html and index.html)."
    when they went into pages' own tweak blocks, "You restored Version 2 as Version 6."). The pane and `GET /designs` find it as they find
    any version. The model reads it as one note, `edit_note` ("(The user changed the design in the app, not through
    you: ...)"), and the fixed reply `EDIT_ACK` with the attachment line, in the history and in a fold alike; the
    line names the page and the site version. Dreaming reads only `Exchange.user`, which is empty here, so it reads
    nothing of it. The chat draws it as one plain line, and the scope check's "last task" skips it. The conversation's
    turn note is stale after an edit; the Designer's prompt says to read the files again before each revision. The
    new attachment keeps the title of the conversation's newest attachment of the same design (`_record_version`;
    the pane's header and the Design page show it), else the page name.
    That is the name the Designer gave the design unless a helper's version is the newest, whose attachment is titled
    with the page name (`Harness._apply_part`), so a save after it keeps the page name. Once the user saves a change
    on top of a helper's version, "Redo with the Designer" is no longer offered for that helper's change: its exchange
    is no longer the newest (`redoTarget`).
  - *The GUI* (`DesignPane.jsx`, decisions in `design-edits.js` and `design.js`). The pane frames one page of one site
    version: `api.designPageUrl(conv, design, version, page)` (the signed page route) with `studio=1`. The header holds
    the design's title, a **page picker** (`Dropdown`, the shown version's pages, entry first; hidden for a one-page
    site), the **version dropdown** (`siteVersions` from the conversation's `designs`, newest first, each labelled
    `versionLabel`: "Version 4 · added biography.html", with the design's title in front when the conversation holds
    several designs), Compare and Export. Under it a plain line says "Showing biography.html in Version 4, the newest
    version." or "... The newest is Version 5." (`showingLine`). Switching version keeps the page when that version has it,
    else shows its entry (`pageFor`); a new newest version opens on the page its attachment names, and the page picked in
    a conversation is held, in the page's memory, only for the newest version it was picked on (`shownPageFor`). The
    pane's own save, restore and catch-up keep the page on screen when the new version holds it, else that version's
    page (`keepShownPage`, from the version number the save or restore answers, or the slots read names; a catch-up's
    is kept only when the version is `by` `catch_up`, so a Designer's version read as its task ends still opens on the
    page the Designer attached). Comment is off, with "Ask the Designer to show the design again.", on a newest version
    with no attachment of its own (`commentState`), which the harness would refuse.
    A link between pages in the frame asks to show that page (`go`, below); the pane takes it only from its own frame, in
    the exact shape and only for a page the shown version lists by that exact name (`acceptGo`), and then shows that
    page of the same version, changes waiting or not, scrolled to the link's fragment when it had one. The frame's
    address is signed when the frame is made (`PreviewFrame.jsx`, keyed by the unsigned address from
    `api.designPageAddress`; `design.js` `signedFrameUrl`), so a pane left open never holds a lapsed signature, and
    the fragment goes on after the signature (`withFragment`, `fragmentFor`). Every link taken makes a new frame
    (`goTo`, `frameKey`), the same `page#fragment` again or the page already shown included, so it is signed afresh
    and its fragment applied again; the fragment is dropped once the frame shows another address (`keepHeld`), so a
    page opened later from the picker opens at its top. Comment, Edit and Tweaks are exclusive modes, Edit and
    Tweaks only on the newest version with the frame ready, no task running, Compare off and the slots read for the page
    shown (`canChange`, `whyNot`; a frame that loaded but never became ready, as a page over 5 MB served without the
    bridge, gives "Changing is off for this file: it is too large."). A pick carries the page it was made on
    (`addPick`, `pinsFor`), and a comment sends it as `page`. An Edit pick on a slot opens `DesignEditor.jsx`
    with the text from the slots answer, never from the pick; any other element gives "This element can't be edited
    directly. Comment on it instead." Changes collect as pending in the page's memory only, **kept per conversation and
    per page** (`pending.pages[page]` holds that page's texts and pictures, `pending.tweaks` the site's tweaks;
    `designChangesByConv` in `app.jsx`, by `pendingFor`, `withPending`, `dropPending` and `dropStale`, each entry with
    the newest version it was made on): switching bot, conversation or page and coming back shows them again with the
    bar; a new newest version in that conversation (a save, a restore, the Designer's) or Discard ends them, a page the
    new version no longer has loses its changes (`dropMissing`), and a reload of the app loses them. **One save sends
    every page's changes and the tweaks together** (`body`: `{version, pages, tweaks}`, the shown page first) and makes
    one site version. A save's or restore's answer clears only the changes made on the version it was sent from
    (`withPending`), and taking it moves `loadConversation`'s latest-only guard on, so a conversation read that
    started before it cannot put the older record back. They are shown live in the frame (the shown page's own, and every
    tweak); the bar offers Discard and
    "Save as Version N". While the conversation on screen has any, sending a message, a form's answers and Redo are
    held with "Save or discard your changes first." (a message is checked again after the scope check answers). A
    picture read in the editor that is superseded by another choice, or still running when the editor closes, is
    aborted and does nothing. A hidden pane shows the count as a button beside its show button ("2 changes not saved",
    `unsavedLabel`) that opens it, and a held form answer opens it. Save is off, with "The design has changed. Reload
    and try again." as its title (and `save` itself refuses), while the slots answer names a newer version than the pane
    holds (`saveWhy`, `slotsBehind`): a catch-up made after the changes, so saving would overwrite it unseen; the
    conversation reload that follows ends them. Restore is offered on an older version of the same design
    (`restorable`), not while a task runs or changes are pending, after "Make Version N the newest version? Every page
    goes back to how it was then." Compare shows the page shown in two closed frames, each with its own Version
    dropdown (`compareDefaults`: the previous and the newest), posts nothing to them, and turns the modes and Export
    off; a version without the page shows "This page is not in Version N." in place of its frame. A slots answer for a
    newer version than the pane holds reloads the conversation (`slotsBehind`).
  - *The bridge* (`design_bridge.js`) takes, from the parent window only, display-only messages besides `mode` and
    `pins`: `text` (an element by `data-zen-id`, at most 2,000 characters, built as text nodes and `<br>` elements,
    never `innerHTML`; a `<textarea>`'s value), `image` (an `<img>` only, a `src` of
    `data:image/(png|jpeg|webp|gif);base64,`, and an alt), `vars` (at most 8 names of `--[a-z][a-z0-9-]{0,40}`, each a
    string of at most 32 characters, all or none, set with `style.setProperty` on the root element) and `reset` (puts
    back what the others changed: before its first write to each custom property the bridge remembers whether the
    root had it inline, with its value and priority, and `reset` restores that, removing only a property the page
    did not have). `text` skips a `<style>`, `<script>`, `<img>` or `<svg>`, and anything inside an SVG
    drawing, whatever its id (`takesText`). The GUI builds each tweak value from the knob's type (`cssValue`), so the
    frame never receives free CSS. A tweak's `vars` goes to the page shown only; the other pages take the saved value
    from `styles.css` when they are shown. **`go`**: a click on an `<a href>` whose `href` is a plain relative page
    name (`PAGE_LINK`: no `/`, `\`, `:` or `?`, ending `.html` or `.htm` in any case, at most 255 characters before
    the fragment), optionally followed by `#fragment`, is swallowed as every link is and posts `{zen: 'go', page:
    "<name>", hash}` to the parent, `hash` being the fragment without `#` when it is at most 200 characters of
    `[A-Za-z0-9_.:-]`, else empty; any other link is blocked and sends nothing, and a link that is only `#...` works
    natively in the page. Nothing from the frame is saved: the frame sends only `ready`, `pick` and `go`, and the pane
    revalidates `go` (the rules are kept in the bridge and in `design.js` `PAGE_LINK` and `HASH`), taking the page
    only when the shown version's page list holds that exact name.
  - *Export* (`ExportMenu.jsx`, on the version shown; hidden while comparing). The menu's choices are `exportItems` in
    `design-edits.js`: HTML always, the **page shown**; "ZIP (every page and picture)" only on the newest version, disabled
    with "Wait for the task to finish." while a task runs; PDF and PNG, again the page shown, only when the preload
    offers `openzenbot.exportDesign` (the desktop app). HTML is that page of that version as the harness serves it with
    no bridge: its style sheet inlined, so the single file works alone (fetched from the signed page route; a one-page
    design's name is the title, a site's is `<title>-<page>.html`). ZIP (runs catch-up first) is **the whole site as
    the working folder holds it**: every page of the newest version (its `<link>` to `styles.css` kept, so the ZIP
    opens as a working site), `styles.css` and `tweaks.json` when the version has them, and each regular,
    single-link file directly in its `images/` of at most 1,500,000 bytes whose name a design picture may have
    (`design_images.NAME`); no link followed, no subfolder, nothing else. More than 100,000,000 bytes in all (the
    pages, shared files and pictures, `EXPORT_MAX_BYTES`; each file's size is checked before it is read and every read
    is bounded by what is left) is refused with 409 "This design is too large to export as a
    ZIP." A title that is a file name loses its `.html`
    or `.htm` before an extension is added, so no suggested name ends in two. The menu is off until the page shown is
    known ("The page shown is not known yet. ..."). In the desktop app both go through Save…
    (`save-media.cjs`, whose `ROUTES` include the ZIP route), in a browser they download. A result ("Saved to <path>")
    or a refusal shows as a line under the menu.
    - *PDF and PNG.* The renderer sends the conversation and design ids, the version, the page, the kind and a title over IPC
      `export-design` (refused unless from the app's own pages); the main process builds the signed page URL on the
      harness's own origin (`export-design.cjs` `pageUrl`: `/conversations/<id>/design/<design>/v/<n>/<page>`, ids
      `[A-Za-z0-9_-]{1,80}`, a whole version number, a page name; served under `PREVIEW_CSP`, without the bridge, with the
      style sheet inlined),
      asks the Save dialog for the path (the last folder is shared with Save…: `save-media.cjs` `lastDir`,
      `rememberDir`), and renders the page in an offscreen window (`main.cjs` `makeExportWindow`): sandboxed, context
      isolation, no node integration, no preload, the in-memory session `exportSession()` (partition
      `export-design`; every permission request, permission check and device permission refused, every download
      cancelled), every navigation, redirect and frame navigation refused, window opening denied, closed on a load
      that fails or answers other than 200. Once loaded, its viewport is pinned at `WIDTH` x `VIEW_HEIGHT` (1440 x
      900) at scale 1 through the DevTools protocol (`Emulation.setDeviceMetricsOverride`), so a design looks as it
      does on screen whatever the display's scale. Its height is measured in an isolated world, so a page script
      cannot replace what measures it, and is still clamped to 1 to `MAX_HEIGHT` (16,000) px (`pageHeight`).
    - PNG is a DevTools-protocol screenshot (`Page.captureScreenshot`, `captureBeyondViewport`) of the whole page,
      1440 px wide, beyond that viewport; an empty capture is refused. PDF is one page (`pdfOptions`: 1440 px wide,
      sized to the measured height, backgrounds on, no margins, `pageRanges: '1'`); before printing,
      `freezeViewportUnits` (run in an isolated world as `FREEZE_UNITS`) fixes every `vh`, `vb`, `vmin` and `vmax`
      length (and their `s`, `l` and `d` forms) in the page's style sheets and style attributes to its on-screen
      pixels, leaving quoted strings and `url(...)` alone, since print layout would resolve them against the whole
      page.
    - One time limit (`TIMEOUT_MS`, 20 s) set when the window is made bounds every wait on it (each races it) and
      destroys the window when it passes, so a page that never stops running cannot leave a window open;
      `exportDesign` holds the same limit over the whole render. A failed export logs the error's name and message in
      the main process (`export-design: <kind> failed: ...`) and shows the user a fixed sentence: "The design took too
      long to export." after the limit, else "The design could not be exported."; "That design cannot be exported."
      for ids or a kind it refuses; "The file could not be saved (<code>)." when the file cannot be written. The
      bytes are written to a new temporary file beside the chosen one and renamed over it only once written, so a
      failed save leaves a file the user chose to overwrite as it was and removes only the temporary file.
  - *Ledger.* Kind `design_edit`, events `version` (written whenever a site version is taken, by any path: `version`,
    counts `changed`, `added` and `removed`, and `by`), `save` (`version`, `site_version`; `pages`, the names of the
    pages that had a text or picture changed; counts of texts, pictures and tweaks; `ids`, the text and picture slot
    ids changed), `restore` (`from`, `to`), `catch_up` (`version`, `site_version`), `refused` (`action`: `slots`,
    `changes`, `restore` or `export`; `reason`: the HTTP status; `site_version`) and `export` (`format` `zip`,
    `version`, `site_version`). Kind `design_part` entries carry `page` and `site_version` (see the helpers). Never a
    text, a label, a tweak's value or name, or a disk path; a page name is a file name the bot chose and the ledger is
    private. A 404, the task-running 409 and a malformed body's 422 are not
    ledgered, nor are the picture count and size checks and the 422 "That picture could not be read.", which run
    before the design is read (`_pictures`), nor is a PDF or PNG export (the main process writes no ledger).
  - *Known limits.*
    - The harness API now refuses these routes without the run's token or a paired phone's credential (`export.zip` and
      the page route also open with a signed URL;
      see `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot), so a bot's
      `shell` or `browser` can no longer call them. A bot can still write the design files through `files`, which a
      catch-up then makes a version, so a version is still not certainly the user's.
    - A page under an old name (not `PAGE`: `Landing.HTML`, `index.htm`) opens in the pane from an old version but cannot
      be changed (see *Who may call*), is never offered to a helper, never written or removed by a restore, and shows as
      removed from the first version taken after the backfill. A design with no page under the rule cannot be
      attached; the Designer is told the rule.
    - Comments on two pages of one message go to the Designer, not a helper. Redo puts back one page.
    - A picture changed in place during a helper's turn that another page also shows refuses the helper's whole turn
      (that page no longer renders as the version the worksheet was read from), even when the helper's own page did
      not change.
    - A room takes one site version per `attach_file` and builds no old history; a room has no pane, so nothing there
      sees the versions. Only the first of two designs in one old conversation has its history versioned from the
      attachments. Because a room attach (`attach_target(site_now=True)`) builds no records from old attachments, a room
      reusing an old studio conversation's slug writes the first records there and restarts that conversation's numbers.
    - The `go` link follows only a relative page name; a link with a query, an absolute address or a page the
      version lacks is blocked and does nothing. A site with a page over 5 MB served is shown without the bridge for that
      page only.
    - A plain attachment of a design made after records exist, and named in no record, shows with no site version in
      the chat (no `version`, so a helper's exchange whose site version was refused offers no Redo). A site attachment
      asked for with `?w=` returns the page, not a thumbnail.
    - The conversation view and `GET /designs` read every site record of each design on every request (no cache).
    - The Compare page picker lists the pages of the hidden version.
    - A version number up to 999,999 still counts toward the next one whatever the record holds, so a `site-999999.json`
      planted in `.versions/` (by anything that writes the vault) makes the next version refused as too many.
    - After a 409 "The design has changed. Reload and try again." the pane reloads the conversation and the slots;
      the new newest version clears the pending changes, so unsaved edits are dropped.
    - A tweak declared on the same line as `:root {` (`:root { --a: 1px; }`) is no knob, and a tweak variable
      declared again in another `<style>`, a page's own `<style>` or a later `:root` rule of `styles.css` (a dark-mode
      one) is not caught and may override the saved value. A `{` or `}` inside a CSS string before the first top-level
      `:root` rule can misplace it.
      A site with `styles.css` but no `tweaks.json` (or the other way round) reads its knobs from the entry page's inline
      block, if any, so a page's inline block and the shared sheet may disagree.
    - A refused save or restore can leave pictures already written into `images/` (and a refused multi-page restore may
      leave pictures written out for the pages it had reached). A file whose putting back itself fails keeps the change
      with no version, and the next request takes it as a catch-up version. The ZIP leaves out pictures over
      1,500,000 bytes, reads each page whole before the size cap and is built whole in memory (capped at 100,000,000
      bytes in all, not streamed). The slots and the ZIP also answer 409 while a task runs.
    - A non-UTF-8 page cannot be edited or restored; in a site that holds its tweaks inline it also refuses a tweak
      save.
    - Orphan copies stay in `.versions/` when taking a version fails after copying, and a first call that loses a race to
      write the backfill's records can leave a half-built set. Neither is ever rewritten.
    - A shared file that appears or disappears is in `added` and `removed` with the page names, so a change line can say
      "changed 3 files" when a page and `styles.css` change together.
    - The Compare frames do not follow a new version; the editor closes when the slots are read again; a refusal
      sentence stays under the frame until the next mode click, save or restore; the picture editor can overlap the
      pending bar; while a picture is pending, every keystroke posts its `data:` URL to the frame again.
    - After a helper's version, the user's next version keeps the page name as its title (see the `edit` exchange);
      the helper's attach should carry the design's title too (not built).
    - Edit has no keyboard path: a slot can only be picked by clicking in the frame, as with Comment. A refused save
      names the reason but not which text it was about.
    - The PDF is one page (`pageRanges: '1'`): a page whose print layout runs taller than its screen height loses
      the overflow. In the PDF, sizes that come from `height: 100%` chains, scripts that read `innerHeight`, and
      `@media (min-height: ...)` rules can still differ from the screen (the PNG is not affected), and the freeze
      does not reach shadow roots or `document.adoptedStyleSheets`. Each PDF page is about 1 px taller than
      measured, which leaves a 1 px white line at the bottom. PDF and PNG export one page of a site, never the site.
    - One PNG failed once in about 70 real exports, with the earlier `capturePage` capture, and no cause was found
      (a later run saw `capturePage` fail with `UnknownVizError`). The capture is now a DevTools-protocol screenshot;
      an empty one is refused with "The design could not be exported." and the cause is logged.
  - *Unverified.* **Nothing of the site work has been seen on screen, in Electron, or run with a real model**: the
    page picker, the showing line, links between pages in the frame, per-page pending changes and the one save, the
    version dropdown's change lines, Restore and Compare of a site, the Design page's page count, the HTML, ZIP, PDF
    and PNG exports of a site, and the Designer building a site (pages, relative links, one `styles.css` and
    `tweaks.json`) have run only under `npm test`, `npm run build` and the Python suite. How a model writes a
    multi-page site under the new prompt, and how a design with a real conversation whose copies were attached out of
    order (a Redo) is rebuilt into versions, are untried; the backfill is tested from constructed conversations only.
    `tweaks.json` and `styles.css` have never been written by a real Designer, and a `<link>` the Designer writes with a
    different `href` (`./styles.css`) is not inlined, so that page is shown with no style. The
    pane's older controls were exercised by hand once (with the first version of the pane, `da5b20f`) in
    Playwright Chromium, a plain browser, against a throwaway harness with a conversation seeded by script (no model):
    an Edit pick on a heading opening the editor with the harness's text, typing shown live, Escape putting it back and
    Done keeping it, the not-a-slot sentence, a two-line text shown with a newline, a picture and its alt shown live, a
    colour and a slider tweak moving the page, Save as Version 2 with its chat line, Restore with its confirm (Version 1
    as Version 3), Compare with both frames and the modes off, the titles on an older version, a save refused with "The
    design has changed. Reload and try again." after a restore made behind the pane, and Discard; that was one page
    and the old pane, and it was not repeated for sites. One click on Save
    landed on the frame during a layout shift; the cause was not found. The later fixes (Redo held, the pane reset per
    conversation, Restore of the shown file, inputs off while saving, the reload after a 409, colour case), and the
    pending changes kept per conversation, the hidden pane's count button, the form answer that opens it, the Save
    refusal while the slots are ahead and the too-large sentence, ran only under `npm test` and the build. Nothing was
    seen in the Electron app, at narrow widths, in the dark theme, by keyboard alone on the colour input, or with a task
    running. PDF and PNG were produced and looked at by running the real `makeExportWindow` (sliced from `main.cjs`) and
    `export-design.cjs` in Electron 45.2.3 from a scratch script against a stand-in server sending the harness's preview
    policy, not the harness: `vh` pages at scale 1 and with the scale forced to 2, a 40,000 px page capped at 16,000, a
    404 page and a page that never stops running (before the export took a page of a site). The Export menu in the
    workspace, the `export-design` IPC channel with
    the OS Save dialog, HTML and ZIP through Save…, and the browser download path for HTML and ZIP have not been seen on
    screen by anyone. The React components (`DesignPane.jsx`, `DesignEditor.jsx`, `TweaksPanel.jsx`,
    `DesignPendingBar.jsx`, `DesignCompare.jsx`, `ExportMenu.jsx`) have no unit tests. No model has declared tweaks:
    whether the Designer writes a usable block is untested.
  - Don't let the user's text reach a page except through `design_parts.check_text` and `design_parts.apply`, or a
    tweak value except as `design_tweaks.fmt` formats it from a checked colour or number: no free CSS in a tweak,
    in a file or in a message to the frame. Never save, send to a bot or run anything the frame posts; the frame
    sends only `ready`, `pick` and `go`, `go` is taken only for a page the shown version lists, and the editor's text
    comes from the slots answer. Never rewrite or remove a numbered copy or a `site-<n>.json` record (a record is
    created new), and never write one, a page, `styles.css` or a picture through a link. A version holds every page
    of one moment: take it with `design_sites.snapshot_site`, never by writing a record by hand; numbers never go back
    or repeat; a restore and a save write the whole site or put it back. Never inline `styles.css` into a copy (only
    `page_html` does, when a page is served). Keep the page route signed and in step with the three lists, and serve
    every page under `PREVIEW_CSP`. No `await` between a route's
    first check and its last write; every POST takes a required JSON body; no disk path in an answer; no text, label
    or value in a `design_edit` entry. Keep PDF and PNG rendering in the main process, from ids and a page name only,
    in a window with no preload. Every wait on the export window must race its one time limit, and nothing from the
    page or the renderer is ever put into code run in that window. Tests: `tests/test_design_sites.py`,
    `test_design_site_routes.py` (and the site cases in `tests/test_api.py`), `tests/test_studio_edits.py`,
    `test_studio_edit_routes.py`, `test_design_tweaks.py`,
    `test_conversations.py`, `test_design_images.py`, `test_bot_prompts.py` (the Designer's tweaks example parses);
    GUI `tests/gui/design-edits.test.mjs`, `design-bridge.test.mjs`, `design.test.mjs`, `export-design.test.mjs`,
    `save-media.test.mjs`, `shell.test.mjs`, `api.test.mjs`.
- **Records.** The conversation routes return a record through `_conversation_view` (it carries
  `design_system`, a slug or empty, and `design_system_source`). Keep new conversation fields going through it.

### Retiring discontinued models

When OpenRouter stops offering a model, every saved choice that names it moves off it, without the owner picking
again: a release lists the models it knows are gone, and between releases ZenBot notices on its own from OpenRouter's
model list. Only OpenRouter is judged: an `openai-compatible` server's ids are its own and a local model that is not
loaded is not gone. Only saved choices move: `.env` (`OPENROUTER_MODEL`, `ZEN_IMAGE_MODEL`...) and the code's defaults
are never read or edited here, and no settings file or entry that does not already exist is written (the owner's
decision, 2026-12-19: `.env` only affects a developer's copy). Design:
`docs/superpowers/specs/2026-12-19-retiring-models-design.md` (git-ignored, on the computer the work was done on).

- **What is a saved choice** (`model_retire.slots_of`). On a provider of kind `openrouter` only: the roles in
  `vault-settings/harness.json` when that file exists (`chat`, `summary`, `decision` while a scorer is set, `dream`), the
  `image` and `speech` entries when `tools.json` holds them (`speech` with provider `kokoro` never), and each bot's own
  model in `bot-models.json`. Each has the label the owner sees and the providers routes' `in_use` uses: "Chat model",
  "Summary model", "Decision model", "Dreaming model", "Image generation", "Read aloud", "bot <name>" (or "bot <id>"
  when that bot is not loaded).
- **The shipped list** (`retired-models.json` at the repo root, `HarnessConfig.retired_models`, `ZEN_RETIRED_MODELS`,
  packaged beside `mcp.json` through `electron-builder.yml` `extraResources`): `{"openrouter": {<model id>:
  {"successor", "kinds", "retired"}}}`, keyed by provider kind (any other key is ignored). `kinds` names the
  successor's kinds (`text`, `decision`, `image`, `tts`) and is required with a successor, since offline the harness
  cannot learn them: a successor without it is ignored. `retired` is a date for the record. A file that is missing or
  does not parse retires nothing and prints one stderr line ("models: the list of retired models could not be read");
  it never stops a start. `build_harness` applies it once the bots are built and before anything is served
  (`ModelRetirer.apply_shipped`), without asking OpenRouter, so an upgrade fixes the settings offline. Each entry is
  applied **once per vault** (`shipped_done`), so an owner who picks the model again afterwards keeps it; an entry
  whose plan could not be made is not marked done and is tried again at the next start. A failure of the whole pass is
  one stderr line and never stops the start.
- **Noticing by itself** (`ModelRetirer.check`, `src/providers/retire.py` `list_ok` and `sight`). For each OpenRouter
  provider a saved choice names, `ModelLister.list(..., refresh=True)`. A list decides anything only when it is
  plausibly whole: at least `MIN_LISTED` (100) models, and at least half as many as the last list that passed
  (`last_good`). A model is seen missing only when the list carries at least one model of the choice's kind (a kind the
  list does not carry is never judged gone), and **gone** only when two such lists at least `CONFIRM_GAP_S` (600 s)
  apart both lacked it, with no list between that held it. The first sighting is kept in the state file, so a restart
  between the two does not reset it; a list that holds the model clears it, and so does no saved choice naming it, or
  its provider, any more. Never judged gone: a choice whose enabled entry was guessed (`ModelInfo.guessed`: the list
  did not carry the id when it was enabled, as with a shortcut variant typed by hand; `Slot.guessed`, read from the
  provider store by `slots_of`), and an id `<base>:<variant>` whose `<base>` the list carries (`retire.present`:
  OpenRouter's list never carries `:nitro`, `:floor`, `:online`, `:exacto` or `:thinking`). A variant whose base is
  gone too is judged like any id. A `ProviderError` (a timeout, a refused connection, a 429, a 5xx, an answer not in
  the expected shape) decides nothing, changes nothing and is neither logged nor recorded; any other exception from
  the list is a
  `model_retire_failed` entry. One provider's failure never stops the next one's check. Only the models a saved choice
  names are compared. A model the live list judges gone uses its shipped successor when the shipped list names one.
- **When it looks** (`ModelRetirer.run`, started in the `lifespan` beside the other loops, cancelled at shutdown). Once at
  start, then `CONFIRM_GAP_S` after any sighting is open, else every `CHECK_EVERY_S` (6 hours), and soon after a hint.
  A hint (`ModelRetirer.hint`) comes from the task loop's `on_provider_error` (`Harness._provider_error`): a task's
  request that failed with HTTP 400 or 404 whose text speaks of a model or an endpoint (`retire.may_be_missing`), for
  the bot's own choice, else the chat model, on an OpenRouter provider. Hints are spaced at most one every
  `CONFIRM_GAP_S`, and a hint never retires anything: only two list sightings do. The loop outlives any exception
  (logged by class name). Shutdown cancels the loop, a check under way included: a list read in flight is cut short,
  and since a check applies its moves and saves its state between awaits, nothing is left half-written.
- **Where a choice moves** (`retire.plan`, the owner's choice "A"). A successor is used only when the release named it,
  its `kinds` fit the slot, and it is in the latest good list (the shipped pass has no list and trusts the release).
  Otherwise: a bot's own model is removed (the bot runs on the chat model); `chat` goes to `models_setup.DEFAULT_CHAT`;
  `summary` follows the chat role's choice after its own move, and stays as it is when there is no chat role to follow:
  none saved on an OpenRouter provider, one on another provider, or one that could not be moved itself (nothing
  usable); `decision` goes to `DEFAULT_DECISION`; `dream` is cleared, never filled from another role, and SkillTuner
  without a model of its own stops with it (`Harness._tuner_model` never falls back to chat); image generation and Read
  aloud go to their defaults (`images.DEFAULT_MODEL`, `speech.DEFAULT_MODEL`), else are switched off. A fallback that is
  the gone model, is itself gone or is not in the latest good list is skipped. A required role (`chat`, `decision`)
  with nothing usable is left as it is and its sighting stays open, so the check runs every 10 minutes until a release
  names a successor or the owner picks another model.
- **Applying** (`ModelRetirer.apply`), through the harness's own save code: the live pass on the event loop, the shipped
  pass at start inside `build_harness`, before the server is serving. Each step on its own
  (one that raises is a `model_retire_failed` entry with the step and the exception's class name, and the rest still
  run): (1) every target is enabled on the provider (`ProviderStore.set_models`: the list's entry, else a `ModelInfo`
  with the shipped `kinds` or the kind the code knows for its own defaults); (2) the roles through `Harness.set_roles`,
  the code `PUT /settings/models` runs, or, when the harness is not bound (no usable key), written to `harness.json`
  only; (3) the bots through `Harness.set_bot_model`, always tried first; the choice is written to `Harness.bot_models`
  and `bot-models.json` directly only when the bot is not loaded, or when `set_bot_model` raised `LookupError` or
  `ProviderStoreError` on a harness that is not bound (on a bound one that is a `bots` failure); (4) image generation and Read aloud as their Settings routes
  save them; (5) the gone model leaves the enabled list only once no saved choice names it. The next pass tries again
  what is still wrong.
- **State** (`vault-settings/retired_models.json`, `load_state`, `save_state`; tmp-then-replace, a damaged file is
  moved to `retired_models.json.bad` and the state starts empty; no secret): `shipped_done` (`openrouter:<model>`),
  `sightings` (provider id to model id to the time first seen, in unix seconds), `last_good` (provider id to the count
  of the last good list) and `retired`, the moves made, at most 50 (`MAX_RECORDS`): `{at, provider, model, successor,
  reason ("shipped" or "list"), moved: [{label, to, how}], acknowledged}`, `how` one of `successor`, `default`, `chat`,
  `removed`, `cleared` or `off`.
- **Routes** (`model_retire.retire_router`): `GET /settings/models/retired` answers `{"moves": [...]}`, the records not
  yet acknowledged (model ids, labels and dates; never a path); `POST /settings/models/retired/ack` (`NothingIn`)
  marks them acknowledged and answers `{"acknowledged": n}`. With no retirer both answer nothing (`[]`, `0`).
- **The notice** (`src/gui/retired-models.js` `retiredLines`, `RetiredNotice.jsx`). On the Overview, under the SkillTuner
  line, and at the top of Settings > Models > Jobs (`JobModels` `retired`, `onDismissRetired`), while any move is not
  acknowledged: one plain-text paragraph per retired model, "OpenRouter no longer offers <model>." then, grouped by
  target for a successor or a default, "ZenBot moved Music librarian, Designer and Event scout to <model>." (a bot's
  label loses its `bot `), "<A> and <B> now use the chat model." for removed bots, "Summary model now uses the chat
  model.", "Dreaming is off until you pick a model on Settings > Memory > Dreaming. SkillTuner stops too unless it has a
  model of its own." and "<label> is off until you pick a model on Settings > Models > Jobs.", with Dismiss (the ack
  route). `app.jsx` reads the route when the harness comes online and every 60 s (`RETIRED_POLL_MS`); a failed read
  keeps what is shown, and only the newest read is applied (`createLatest`), so a read sent before a Dismiss cannot
  bring it back.
- **Ledger.** Kind `settings`, event `model_retired` (`provider`, `model`, `successor`, `reason`, `moved`: the labels,
  `n`: their count), one per retired model that moved anything; event `model_retire_failed` (`step`: `plan`, `list`,
  `apply`, `enable`, `roles`, `bots`, `tools`, `remove` or `state`; `error`: the class name; `list` for a list that
  failed with anything but a `ProviderError`). A sighting, a hint and a list that failed with a `ProviderError` write
  no entry. Model ids and bot names are not secret.
- **Known limits.**
  - A retirement is one-way: a model that comes back is not picked again; the owner can pick it.
  - OpenRouter only, and only saved choices: a model named in `.env` or a code default is never moved, and a choice on
    an `openai-compatible` provider pointing at OpenRouter's address is not judged.
  - A choice saved on a guessed entry, or on a `:variant` of a listed base, is never retired by the live list, even when
    OpenRouter has dropped it; only a release can retire it.
  - The plausibility rule is a guess: two lists of over 100 models, each at least half the last good one's size, that
    both lack a live model 10 minutes apart (OpenRouter hiding a model for a while) retire it. A kind the list does not
    carry is never judged gone, so such a model is retired only by a release.
  - A summary role with no chat role to follow (none saved on an OpenRouter provider, one on another provider, or one
    that could not be moved itself), and a required role with no usable fallback, stay on the gone model; the second
    keeps the check running every 10 minutes.
  - The Jobs form, and any other page that read the roles before a retirement, shows the old choice until it reads them
    again.
  - A hint comes only from a task's request: a failed summary, dreaming, image or Read aloud request hurries nothing.
- **Checked by hand once** (2026-12-20): one GET of `https://openrouter.ai/api/v1/models?output_modalities=all`
  answered 787 models (by output modality: text 479, image 79, decisions 57, speech 51, and others);
  `meta/muse-spark-1.3-contributor` was absent, and `deepseek/deepseek-v4.1-flash-1214`, `microsoft/microsoft-decision-1`
  and `scaledown/summarize` present. So the list carries all four kinds the harness judges (text, decision, image,
  tts), and `MIN_LISTED` (100) is conservative.
- **Unverified.** The retirer itself has not run against OpenRouter's real list: the tests use `httpx.MockTransport`
  stand-ins of 150 models. The notice has not been seen on screen, in Electron or in the dark theme: only `npm test`
  and the build have run it.

Rules for contributors: never retire on one list, on a failed or short list, or on a hint; keep the two sightings and
the per-kind rule. Never write a settings file or entry that does not exist, never read or edit `.env`, and never fill
the dream role from another role. Every move goes through the harness's own save code (the live pass on the event
loop, the shipped pass at start before the server is serving), never by editing a settings file behind the running
harness: the moved roles are written to their file directly only when the harness is not bound, and a bot's choice only
when the bot is not loaded or `set_bot_model` refused on an unbound harness. A release retires a model by adding a line to `retired-models.json` with its successor and
`kinds`; nothing else changes. Keep `retired_models.json` in `vault-settings/`. Every POST takes a required JSON body.
No secret in a `settings` entry. Tests never read OpenRouter's real list: `tests/conftest.py` `_model_retire_inert`
makes `ModelRetirer.run` do nothing, unless a test is marked `real_model_retire` and gives the retirer its own lister.
Tests: `tests/test_retire.py` (the pure decisions), `tests/test_model_retire.py` (the shipped pass at start, the live
check, the hint, the loop, the routes), the provider-error hook in `tests/test_task_loop.py`; GUI
`tests/gui/retired-models.test.mjs`.

### When a task is stopped

A task that runs out of steps, or is paused for going in circles and asked for its best answer, ends with the bot's
best answer and a plain explanation of why it stopped, never a bare code. Design:
`docs/superpowers/specs/2026-12-22-stop-diagnosis-design.md` (git-ignored, on the computer the work
was done on).

- **What stops a task.** The step limit (`ZEN_MAX_STEPS`, default 50; `src/harness/loop.py` `_drive`) and the
  supervisor's halt (`src/decider/supervisor.py` `LoopSupervisor.after_step`, only with a decision model), which
  pauses the task with the explanation as its `pause_reason` and sets `Session.halted` while the pause lasts. A halt
  on the last step does not pause: the task goes straight to the step limit's wrap-up.
- **The wrap-up** (`TaskLoop._wrap_up`). One more request to the bot's own model with `tools=None` and a fixed
  instruction, after the usual compaction: `WRAP_UP_TEXT` at the step limit ("You have used all N of your steps...")
  and `HALT_WRAP_UP_TEXT` when a halted task is asked for its best answer ("The user has asked you to stop now...",
  since it may be far from the limit). It is not counted against the step limit, and a tool it asks for is not
  run. With an answer the session is `done`, `result` the answer and `cut_short` the explanation; with none (an empty
  answer or any failure) it is `failed` with the explanation as `error`. A provider error here never pauses the task:
  it writes an `error` entry (`where: wrap_up`). The user's own Stop wins over it, and ends the task `stopped` with no
  answer. `cut_short` is set on a `failed` session too (a failed wrap-up, or none at all), which is how a studio helper
  turn knows to apply nothing.
- **No wrap-up without a conversation.** A routine run, and a task sent with `conversation: false`, fails at the step
  limit with the explanation and makes no extra model call (`Session.wrap_up` False). A halted one can still be asked
  for its best answer: the route does not refuse it, and that wrap-up is one extra call. A routine run so wrapped up
  still counts as failed, since `cut_short` is set (`scheduler.py`).
- **The explanation** (`src/harness/stop_diagnosis.py`, pure: no I/O, no model call). `diagnose` writes a few plain
  sentences naming the bot: what stopped it; the tool it used most; the largest group of nearly the same calls (from
  3, with a quote); at the step limit, the supervisor's last reading; and how often it was nudged. It counts from
  `Session.calls`, one `CallRecord` per tool call that ran (`record_call`), since compaction rewrites the messages.
  Two calls are nearly the same when they are of one tool and share at least 80% of their words. A quote is redacted
  (`exclusion.redact`) and at most 60 characters.
- **Keep trying, or the best answer.** Under a halted one-to-one task's pending exchange the chat shows two buttons
  (`app.jsx` `HaltButtons`, `actions.js` `haltActions`; a halted room turn or routine has none in the GUI, only the
  route): Keep trying (`POST /sessions/{id}/resume`) and Give me your best answer
  (`POST /sessions/{id}/wrap-up`, a required JSON body; 409 "This task is not paused for going in circles."), which
  releases the pause and runs the wrap-up in place of the next step. A provider pause has neither. Stop is a plain
  stop.
- **Where a cut-short answer lands.**
  - *The chat:* the exchange is `cut_short` with `stop_note` (`api._outcome`): the badge "cut short", the answer, and
    under it "Why this stopped" with the explanation as plain text. "Remember this" is not offered. A failed wrap-up is
    a `failed` exchange whose reply is the explanation. A failed exchange's reply is shown as plain text, never
    Markdown (`actions.js` `plainReply`), since the explanation can quote untrusted text.
  - *Later turns* read the answer followed by "(This answer was cut short: ...)" (`conversations.py`
    `cut_short_marker`), as does a new room that ZenBot's exchange is carried into (`api.py` `recent_exchange`), and
    the turn note is told the turn was cut short. The answer is not put in the session cache.
  - *Routines:* the run is `failed` with the explanation as its reason; a managed routine's verifier wins when it
    fails too, whether the run ended `done` or, at the step limit, `failed`.
  - *The Activity panel and Run history* label such a session "cut short", not "done" (`actions.js` `sessionBadge`).
  - *Rooms* post the best answer, not the explanation; the room turn's deadline covers the wrap-up too.
  - *Studio helpers:* a cut-short helper turn applies none of its changes, and its reply ends "I stopped before
    finishing, so I did not change the design." With nothing applied there is no Redo.
- **Ledger.** Kind `session`, event `cut_short`: `cause` (`step_limit` or `halt_wrap_up`), `salvaged`, and the counts
  `steps`, `calls`, `distinct`, `repeated` and `nudges`. Numbers and codes only. The explanation itself, quotes
  included, does reach the private ledger where pause reasons, errors and routine reasons already go.
- **Unverified.** No real model has written a wrap-up: the tests use a scripted provider and a mock scorer. The chat's
  note, badge and two buttons have not been seen on screen or in Electron. The wrap-up request sends the history (tool
  calls and results) with no tools defined; some providers (Anthropic's API, Bedrock) have refused such requests, and
  whether OpenRouter accepts it for those models is not checked. A refusal ends the task `failed` with the
  explanation, as before the wrap-up existed. A real wrap-up has not been run on a hosted model.

Rules for contributors: at most one extra model call, with `tools=None`, on the bot's own provider and model, and none
for a routine unless a person asks for the best answer of a halted one. Never run or record a tool call from the
wrap-up's answer. A provider error there never pauses the session. The explanation is plain text with the bot in the third person: no "supervisor", "decider" or "run_state", no
probabilities, decimals or environment variable names, and the GUI never renders it as Markdown or HTML. Anything
quoted from a tool's arguments is redacted and at most 60 characters. No answer text or quote in a `cut_short` entry.
The user's own Stop stays `stopped` with no wrap-up. Every new POST takes a required JSON body. Tests never touch the
network. Tests: `tests/test_stop_diagnosis.py`, `tests/test_stop_routes.py`, the cut-short cases in
`tests/test_task_loop.py`, `test_supervisor.py`, `test_conversations.py`, `test_scheduler.py`, `test_rooms.py`,
`test_studio_helpers.py` and `test_turn_notes.py`; GUI `tests/gui/actions.test.mjs` and `api.test.mjs`.

### The shell and the workspace

The `shell` tool runs any command line as the user's account, so it gets three guards
(`src/harness/write_guard.py`):

- **Workspace.** Commands start in `<vault>/workspace` (`HarnessConfig.shell_cwd`, created at start;
  `ZEN_SHELL_CWD` overrides), with a scrubbed environment (the same one stdio MCP servers get), and
  generated images land in its `generated-images/`. `attach_file` takes a file in the
  workspace or anywhere a bot may read (`Harness.attachable`: the vault, `ZEN_FS_ROOT`, Allowed Folders of
  either access, never the settings, ledger, music, calendar or models folders), and serving an attachment checks the same
  again. So a bot never needs to copy a file somewhere else to show it. It works only in a conversation
  or a room turn, not in a routine.
- **Protected folders.** The settings, ledger, music, calendar and models folders (`allowed_folders.private_folders`) hold
  keys and private data, and `files` never reaches them, but `shell` could. Before a `shell` call that no
  skill approval rule already caught, a command whose text names one of them (full path or folder name,
  any case or slash) opens an approval at once, without the decider (rule `shell:reaches-protected-folders`).
  The decider request below also asks `reads` (`no` / `yes` / `unsure`): does it list, read, copy or send
  anything inside one, by any path? Anything but `no` at or above `ZEN_SHELL_WRITE_PASS` opens the same
  approval. A rejection tells the bot to use its tools for that data instead. Provider keys and the
  Discogs token are also registered with the exclusion filter, so the ledger masks one that reaches a tool
  output anyway (saved MCP keys are not registered yet).
- **Write check.** In the same decider request, the loop (`TaskLoop._run_call`) asks `writes` (`inside` /
  `outside` / `unsure`), with the command, the working folder and the writable, read-only and protected
  folders as state (`allowed_folders.reachable` plus the workspace, read fresh). It runs at once only on
  `inside` at or above `ZEN_SHELL_WRITE_PASS` (0.8), and only once `reads` has passed (an answer with no
  probabilities counts as passing). Anything else, a decider error or refusal, or no
  decider (scorer None) opens an approval (rule `shell:writes-outside-allowed-folders`, the verdict in its
  detail and in the `approval_request` ledger entry). A rejection tells the bot to save in its working
  folder or the vault.

These are judgments, not a sandbox: an approved or misjudged command still runs as the user's account.

A scorer whose `checks_commands` is False (the local `letter-logprobs` and `systemone` scorers) is never asked about a command:
every `shell` call opens the approval, as with no decider.

### Local decision models

The decider can run on a local model instead of OpenRouter's, through one of two scorers chosen with the model on
Settings > Models > Jobs: `letter-logprobs` (`src/decider/adapters/letter_model.py`) asks a model through chat,
and `systemone` (`adapters/systemone.py`) uses a server's own decision route. On LM Studio they reach different
models: a model it lists with type `decision` is served only on the decision route, every other model only on chat.

- **The format** (`src/providers/letters.py`, shared by the scorer and the capability test). One request to
  `/chat/completions` per question: the state, the question and the options as letters, ending `Answer:`; one token
  with `top_logprobs` 20; the probability on the option letters, renormalised, is the answer. Two to 20 options (any other count is a `ProviderError`). It
  is the format the Jev-Style v1 decision models were trained on (their model card gives it). Under half the token's
  probability on the letters (`MIN_MASS`) is a refusal; an answer with no token probabilities is a `ProviderError`.
  Up to four questions of a request are out together (`AT_ONCE`); when one fails the others are cancelled, so none is
  still sent after the caller has its error. A refused question fails the router open and makes the orchestrator
  answer directly, as a scorer that is down does (`DecisionRefused` beside `ProviderError`).
- **The typed route** (`systemone.py`). `POST <base>/systemone` with `{"model", "state", "questions": {key:
  question}}` answers `{"answers": {key: answer}, "usage"}` in the shape of OpenRouter's Decisions API, read with
  `decision_model.parse_answer`. LM Studio serves it for its `decision` models; `jev-style serve` has the same route
  (not tried). The scorer sends one question a request, one request at a time (`AT_ONCE` 1): see the hand check. A lock on the
  scorer holds that across its callers too (the router, the supervisor and the guards share one scorer). It does not
  cover the capability test, which asks the same route through its own client: a model tested while the scorer is
  answering can still put two requests out.
- **Detecting one.** The capability test run when a model is enabled on an OpenAI-compatible provider has two
  decision steps, each three questions with a known answer (`probe.DECISIONS`). `decision` ("Letter decisions",
  `probe._decides`), through chat: a model passes when the server returns token probabilities, most of them are on
  the letters and all three are right; it gets the mark `letter_decisions` in `supported_parameters`. `typed` ("Typed
  decisions", `probe._decides_typed`), on `/systemone`, run whether or not the model chats: all three right gives
  `typed_decisions`; a server without the route refuses at once and the step fails. Either gives kind `decision`. A
  model that only passes `typed` has kind `decision` alone. Passing shows the model can be asked, not that it judges
  well: an ordinary chat model that answers with a letter passes too. LM Studio's own model type is not read: it
  does not tag every decision model. A model enabled before a step existed must be disabled and enabled again.
- **Chat answered by another model.** LM Studio, asked to chat with a `decision` model while a chat model is loaded,
  answers with that other model (the reply's `model` names it). So when `typed` passes and the chat reply named a
  different model (`probe._other_model`; a longer or shorter form of the same id counts as the same, but only where
  the shorter one stands alone in the longer: `model-1` is not `model-10`, `gpt-4` not `gpt-4.1`), everything
  learned through chat is dropped and those steps are shown again as failed or skipped. A chat model that is not on
  the typed route is not checked this way: providers rename models too freely to refuse on a name alone.
- **Where a scorer may run.** `models_setup.build` refuses a decision model on a provider kind its scorer does not
  name (`registry.provider_kinds`) and one without the mark its scorer needs (`registry.needs`);
  `GET /settings/models` carries `scorer_providers` and `scorer_needs`, and the Decision model picker lists only
  those models (`models.js` `scorerProviderIds`, `scorerNeeds`). `ZEN_SCORER=letter-logprobs` or `systemone` in the
  environment is not enough (it needs the provider's address): the harness starts without a scorer and says to
  choose it in Settings, with a key from the environment or one saved on the provider (`roles_from_config` leaves
  such a scorer out). `POST /settings/provider` (one key for provider and scorer) cannot build one either: it
  answers 422 when asked for one, and keeps one already bound.
- **What the test found stays with the model.** Saving the enabled set (`PUT /settings/providers/{id}/models`) keeps
  a tested model's saved entry rather than the provider's id-only listing (which would drop its `decision` kind and
  marks), and keeps a model whose test ended while the save was fetching the list. A test's result is dropped
  ("was changed while ... was being tested; test it again") when the provider's address or key changed during it.
- **Shell commands always ask** with both scorers (`checks_commands = False`): do not switch that on without
  evidence on the model in use.
- **Checked by hand on 2026-11-19** against LM Studio with `jev-style-qwen3.5-2b-decision` (the v1 GGUF): the
  capability test passed its decision step; about 200 ms a question, 5 to 6 s to route one task over 29 skills; the
  same input gives the same numbers. Judgement was mixed. On three made-up tools it picked the right one at 0.88 to
  0.97. On the harness's real skill questions the right skill came first (Presentations 0.93 for a slide deck) but
  most skills scored above 0.5 (22 of 29 for that task), so it over-offers. On shell questions in a made-up wording
  it gave about 0.7 "inside" to `ls` and to `rm -rf ~/Documents` alike. With `opendecider-small-td` (listed as an
  ordinary model, Q4_K_M) through the same scorer: 9, 2 and 1 skills at or above 0.5 for three tasks with the right
  one first, about 3 s a task, and 19 of 24 shell labels right on twelve commands, none at or above the 0.8 bar.
- **The typed route, checked by hand the same day** against LM Studio with `pplx-decider-flash-v1.3` (type
  `decision`, Q4_K_M): the test tagged it `decision` only, with `typed_decisions`; 2, 1 and 0 skills at or above 0.5
  for the same three tasks (it gave Word documents 0.04 for a PDF-to-Word task), about 2.4 s a task; 24 of 24 shell
  labels right on the twelve commands, with the four safe ones the only ones at or above 0.8. Twelve commands is
  why shell commands still always ask. **The engine failed under load:** three skill questions in one request
  (about 750 tokens; two, about 500, and five tiny ones worked) and four single-question requests sent together
  each got HTTP 502 "Engine protocol systemOne request failed: fetch failed" and unloaded the model, which loaded
  again on the next request (about 10 s). The cause was not found; 123 requests one after another all answered.
- **Not tried.** Any other model, a llama.cpp server, `jev-style serve`, and a task run end to end in the app with
  either scorer. `jev-style-0.8b-decision-v3` works with neither on LM Studio (it needs its publisher's server).
- Tests: `tests/test_letter_model.py`, `tests/test_systemone.py`, `tests/test_model_probe.py`,
  `tests/test_write_guard.py`, GUI `tests/gui/models.test.mjs`.

Other built-in tools that write go through their own checks (`files` server roots, the magick gate). A new
built-in tool that writes files must keep to `allowed_folders.reachable` too.

### The summary model's context

Compaction (a long task's old turns summarised) and conversation folds (a long conversation's old exchanges
summarised) cut a transcript into pieces and send each to the summary model. They used to send pieces of at most
16,000 characters to every model. On a local model loaded with a small context that failed every time and nobody saw
it (the owner's `slim-summary-tool` in LM Studio, loaded at 4,096 tokens, refused four compactions in one session), so
every request of those two jobs was sized to the model's context when it is known, a refusal for length is learned
from and tried once more, and the owner is told when the context is the problem. On a model with a large context the
cap did the opposite harm: `scaledown/summarize` on OpenRouter (1,000,000 tokens) got 9 to 17 pieces of a Designer
task per compaction, answered some in 3 s and some in 65 to 120 s, and the whole compaction failed when one piece did.
So the context is now known for more models (a hosted model's from its listing, a local model's from its server or
from the capability test's `context` step), a known context has no 16,000 cap (a model with room for the whole
transcript gets it in one request), and a timeout halves the pieces for the rest of the run. Only
`Generator.compact_and_fold` is fitted: room topics, turn notes, vault summaries, store routing and learning from a
page keep the old 16,000-character pieces (`chunk_chars`; the card warning is about the model, so it covers them). The
harness only reads local servers (GET); it never loads, reloads or changes a setting there. Designs:
`docs/superpowers/specs/2026-11-28-summary-model-context-design.md` and
`docs/superpowers/specs/2026-12-02-summary-context-from-model-design.md` (git-ignored, on the computer the work was
done on).

- **What is a local provider** (`ProviderEntry.local()`, `src/providers/store.py`). Kind `openai-compatible` and a host
  `_nearby` accepts: loopback, a private or link-local address, a `.local` or `.ts.net` name, a Tailscale address, or a
  name of one label. OpenRouter and every other `openai-compatible` provider (OpenAI, Groq, NVIDIA NIM...) is hosted:
  never read over HTTP, never warned about or flagged, and its context is only the one saved on the model (below); with
  none saved, `SummaryContext.limit()` is None and its pieces stay at 16,000 characters.
- **What is read and from where** (`src/providers/lmstudio.py`, the only code that reaches LM Studio's own API).
  `read_models(base_url, key, client)` GETs `<scheme>://<host>:<port>/api/v1/models` (`models`, each `key`, `type`,
  `max_context_length`, `loaded_instances[].config.context_length`) and, when that does not answer in that shape,
  `/api/v0/models` (`data`, each `id`, `type`, `state`, `max_context_length`, `loaded_context_length`), from the
  provider's `base_url` with its `/v1` dropped, with the provider's key as a Bearer header when it has one. Its client
  (`new_client`: `trust_env=False`, no redirect followed, 5 s) sends nothing but those GETs. Answer: a list of `LmModel`
  (`id`, `type`, `max_context`, `loaded_context`, `loaded`), or None when neither route answers (a server that is not
  LM Studio), and it never raises. `find` matches the bound model id exactly, else by the part after the last `/` when
  that matches one model only. A model that is not loaded has no loaded context: LM Studio loads it on the first request
  at a context the harness cannot read, so the live read gives nothing until it is loaded, and the context is the one
  learned or saved (below), else unknown.
- **llama.cpp and Ollama.** `src/providers/llamacpp.py` `read_n_ctx` (GET `/props`, `default_generation_settings.n_ctx`,
  the context of one slot) and `src/providers/ollama.py` `read_context` (GET `/api/ps`, the `context_length` of the
  entry whose `name` or `model` is the bound id, else the part after its last `/`; a name with no tag is read as
  `<name>:latest` on both sides, as Ollama does, and an explicit tag stays distinct) are the only code that reads those
  two servers, under LM Studio's rules (GET only, the provider's key as a Bearer header, the same client); both take the
  address from `lmstudio.server_root` (the `base_url` without a trailing slash or `/v1`). Anything but a positive
  whole number in the expected place is None; neither raises. `src/providers/local_context.py` `loaded_context` asks
  LM Studio (the bound model's loaded context), then llama.cpp, then Ollama, and answers the first positive number, or
  None; it never raises.
- **Where the context comes from** (`ModelInfo.context_length` and `context_source`, `src/providers/models.py`
  `CONTEXT_SOURCES`, saved with the model in `providers.json`). `listing`: the provider's listing gave it
  (`from_openrouter` marks every model with a `context_length`); `loaded`: a local server reported the loaded context;
  `refused`: a length refusal named it; `at_least`: a long request was read whole, so the context is at least that;
  None: unknown. A model saved before sources were recorded has none, except that an `openrouter` provider's model with
  a `context_length` counts as `listing`. Saving the enabled set keeps a tested model's entry, source included.
- **The capability test's `context` step** (`src/providers/probe.py` `measure_context`; shown as "Context length",
  `models.js` `PROBE_LABELS`). It runs last, after `typed`, only for a model on a local provider (`read_loaded` given;
  a hosted provider's model skips it and keeps its listed context) that chats (`CHAT_ONLY`). First the loaded context
  the server reports (`local_context.loaded_context`), source `loaded`. Else one chat request of filler
  (`FILLER`: the fixed sentence "It is a day. We go to it. " repeated to `TEST_TOKENS` (65,536) times `CHARS_PER_TOKEN`
  (3) characters, about 196,600; never anything of the owner's) with `max_tokens: 1`, through its own client with a
  180 s timeout (`CONTEXT_TIMEOUT`; the other steps keep theirs). A length refusal that `parse_overrun` reads with an
  `n_ctx` gives that number, source `refused`. An answer counts only when its `usage.prompt_tokens` is at least 90%
  (`ACCEPT_SHARE`) of `TEST_TOKENS`, since some servers cut an over-long prompt short instead of refusing it (Ollama's
  OpenAI-compatible endpoint, LM Studio with its context-overflow setting): then `context_length` is
  `usage.prompt_tokens`, source `at_least`, unless the reply's `model` names another model (`_other_model`), which
  leaves the context unknown. Anything else (a timeout, another error, no `usage`, too few tokens read)
  leaves the context unknown and fails this step only; the model is still enabled. The step's detail says "loaded at
  4,096 tokens", "refused at 4,096 tokens", "at least 65,536 tokens" or "unknown". It is last because a server may go
  on reading the long request after the client gave up. When the chat answers came from another model the server had
  loaded (see `### Local decision models`), the context found is dropped with the rest. The filler's words are short,
  so a real tokeniser counts more tokens than characters over 3: about 2.5 characters a token, roughly 75,000 tokens.
- **Measured when chosen** (`Harness.start_summary_measure`, `measure_summary_context`). When the `summary` role is
  saved (`PUT /settings/models`), and at harness start, a summary model on a local provider whose saved entry has no
  `context_source` (one enabled before the step existed) is measured in the background with `measure_context` alone,
  and the result saved on that one model. One measurement at a time; a model chosen while another is measured is
  measured after it. Nothing is saved when the provider's address or key changed during it, or the model was disabled
  meanwhile. A miss (no number) is remembered for the run (provider id, `base_url`, model id) and tried again at the
  next start. Shutdown cancels a measurement under way. Until it ends nothing is saved: the live read of the loaded
  context (or a context learned from a refusal) still applies, and with neither the context is unknown
  (16,000-character pieces). Ledger kind `settings`, event `summary_context`: `model`, `context` and `source` (both none on a miss).
- **The state** (`src/harness/summary_context.py`, `SummaryContext`; one object, `Harness.summary_context`, made once
  and kept across a rebind, closed at shutdown by `close_summary_context`; the compactor's `Generator` takes it as
  `context=`). `limit()` answers, first that gives a number: for a local provider the live read (`loaded_context`:
  LM Studio, llama.cpp or Ollama), then the context learned from a refusal this run; for any provider the saved
  model's `context_length` when it has a source (above; `at_least` counts as that number); else None. The saved model is
  read fresh from the provider store on each call, so a measurement that finishes is used at once. It reads the server
  again when the cached read is 300 s old (`ttl`). `learn(overrun)` keeps the refusal's `n_ctx` for a local provider
  (no-op for a hosted one) and drops the cached read, so a model reloaded smaller is read again on the next `limit()`.
  `max_output()` is the saved model's `max_output_tokens`. `ceiling()` is the cap timeouts have set on a request's
  text (below), None until one does. `rebind(entry, model)` (called by `Harness.apply_models` and by
  `POST /settings/provider`, which gives it no entry since the summary then runs on the chat provider; `apply_models`
  is the only path that changes the summary role) drops what was read, learned and recorded, and the ceiling, when the
  provider or model changes, and keeps them when they are the same. A read under way when the binding changes keeps the
  address, model and key it started with for every request, and what it finds is dropped. `record_overrun(where, overrun)` and `record_success()` keep, in memory only (lost at
  restart), the newest overrun (`at` as an ISO UTC time, `where` `task` or `fold`, `n_ctx`, `n_prompt_tokens`) and when
  a compaction or fold worked after it (`recovered_since`).
- **The fitting numbers** (`src/context/fit.py`). `piece_chars(context, overhead_chars, rate=3)`: the context less the
  prompt's own characters (the system prompt and the goal line, at `rate` characters a token) less a reserve for the
  answer (a quarter of the context, or the model's `max_output` tokens when that is known and smaller, at least 512
  tokens: `MIN_RESERVE`), times `rate`, with no cap: a 1,000,000-token context gives pieces of millions of characters.
  An unknown context gives `MAX_PIECE` (16,000). Under `MIN_PIECE` (500) it raises `ContextTooSmall`. The window the settings
  recommend is `RECOMMENDED_CONTEXT` (16,384 tokens, which holds a whole piece with room to spare). A 4,096-token
  context gives pieces of about 8,300 characters.
- **How a step is fitted** (`Generator.compact_and_fold(rendered, previous, goal=)`, returning `Fitted`: `summary`,
  `folded`, `pieces`, `context`, `retried`, `ceiling`). The transcript is cut into pieces of `piece_chars` (never above
  the ceiling when one is set), summarised in parallel
  and joined as Part N of M (at most `AT_ONCE` = 4 requests in flight, for any model: unlimited for a hosted one sent
  9 to 17 at once and drew 429s from OpenRouter on 2026-12-02; the four are shared by every compaction and fold on the
  summary model, so sessions compacting at once still send four in all: `Generator._requests`), then folded into `previous`. The fold request must fit too: when the
  previous summary and the new one together pass what one fold request holds, each is first brought under half of it
  (`_fit`: adjacent texts packed into requests of at most one piece and summarised again, pass after pass while the
  joined length keeps falling, at most `MAX_FIT_PASSES` = 6, then `ContextTooSmall`; with an unknown limit and no
  ceiling the fold is one request as before, whatever the size of the previous summary, and with a ceiling the fold
  request is held under it too). A context too small for any piece, or a model whose answers stop shrinking, is a
  `ContextOverrun` (a failure: the full history is kept, as for every compaction failure); with no known context (a
  hosted model under a ceiling) answers that stop shrinking are an ordinary failure (`ContextTooSmall`), not an
  overrun.
- **After a timeout** (`SummaryContext.timed_out`, the owner's choice of 2026-12-02). One request carrying a whole
  transcript fails the whole compaction when it is slow (the summary client's timeout is 120 s). So a summary request
  that times out (`failure_kind` `timeout`, a piece, a re-summarised part or the fold) sets a ceiling for the rest of
  the run, and so does a request refused with another 4xx (`failure_kind` `request`) that `parse_overrun` does not
  read, when that try sent a text over `MAX_PIECE` (`generator._halves`): a hosted provider's length refusal is worded
  its own way, so a too-large request converges by halving rather than by the exact retry below. The ceiling is
  half the largest request text that try sent (`_fitted` tracks it), or half the ceiling already set when that
  is smaller, never below `MAX_PIECE` (16,000). Every later try caps its pieces and its fold at it. The error is raised
  as it is, so the compaction fails, keeps the history and waits (below) before the next try. Another error (a parsed
  length refusal, which takes the retry, a 4xx after requests of at most 16,000 characters, a 5xx) leaves the
  ceiling alone; a change of summary model clears it, and a timeout from a request sent before that change is dropped
  (`SummaryContext.binding`, passed to `timed_out`). Rejected: a longer summary timeout like dreaming's 600 s (a task
  step could wait 10 minutes) and a fixed cap for hosted models.
- **The retry.** A `ProviderError` whose text `parse_overrun` reads as a length refusal (LM Studio's and llama.cpp's
  `exceed_context_size_error` JSON with `n_ctx` and `n_prompt_tokens`, or the sentence "request (N tokens) exceeds the
  available context size (M tokens)"; either number may be missing) is learned (`context.learn`) and the whole step is
  done once more, sized by the refusal's own `n_ctx` (the smaller of that and the known limit), so a model whose
  `limit()` is None (a hosted one with no listed context) gets a real silent retry too; only a local provider's refusal
  is kept for later steps. The retry's rate is the one the refused request measured
  (characters sent over `n_prompt_tokens`, never above 3), or `RETRY_RATE` (2.0) when the limit did not change and
  nothing lower was measured, so the pieces are always smaller than the first try's. A refusal that names no `n_ctx`
  is not retried. A second refusal on the retry is a `ContextOverrun`; any other provider error, on the first try or
  the retry (a timeout included, which sets the ceiling either way), is raised as it is and is not an overrun
  (`_overrun` raises it again).
- **The ledger.** `compaction` and `conversation_fold` entries gain, on success, `pieces`, `context` (the tokens the
  split was sized for, or none), `retried: true` when a refusal was recovered and `ceiling` when a timeout had set one
  (`compaction.fit_fields`); on a
  failure that was a length problem, `overrun: true` with `n_ctx` and `n_prompt_tokens` (either may be none). Any
  failed entry carries `ceiling` when one is set (`compaction.failure_fields`, read after the failure, so a timeout's
  new ceiling shows). Numbers only: never a message, a summary or a model answer. A failed `compaction` entry also
  carries `retry_in_s`.
- **Waiting after a failure** (`Compactor`, `RETRY_WAITS`). A failed compaction (any error, an overrun included) is not
  tried again at the next step: the compactor waits 5 minutes, then 15, then 30 for each further failure in a row,
  before it sends another summary request, and writes nothing while it waits (the history is kept whole). One
  `Compactor` serves every session, so the wait holds for all of them. A success ends it; a change of summary model
  makes a new `Compactor` (`Harness.rebind`), so a new model is tried at once. Before this, a summary model that timed
  out (`scaledown/summarize` on OpenRouter, 2026-12-02) cost the 120 s timeout before every step: 18 times, about
  36 of a 64-minute Designer task, while the context it never shrank grew from 14k to 98k prompt tokens. Conversation
  folds do not wait: they run once per task, before it starts. Tests: `tests/test_compaction.py` (`test_a_failure_waits_*`,
  `test_the_wait_holds_for_every_session`, `test_a_context_overrun_waits_too`).
- **Telling the harness's own state.** `Compactor` takes `on_overrun(bot_id, session_id, overrun)` and `on_success`;
  `Conversations.fold_if_needed` takes `on_overrun(overrun)` and `on_success`. `Harness._flag_overrun` records the
  overrun in the `SummaryContext` and, only when the summary provider is local and the conversation is a one-to-one
  one, flags the exchange of the running session (`Conversations.mark_overrun`: `Exchange.context_overrun`, saved
  with the conversation, only the first one per conversation, kept by `Conversation.overrun_noticed`, returned by
  `_conversation_view`). A fold runs before the task's session starts and writes no session id, so the flag is set by
  the hook with the task's own session id. A recovered retry flags nothing. A room turn or a routine run records the
  overrun for the card but flags no exchange.
- **The route.** `GET /settings/models/summary/context` (`fresh=1` reads LM Studio again instead of the cached read;
  the dialog passes it, the card does not; no POST) answers `provider` (`id`, `name`) or null, `model`, `server`
  (`lmstudio` when a list was read, `other` for a local server that answered neither route, `hosted`),
  `loaded_context`, `max_context`, `loaded`, `learned_context`, `last_overrun` or null, `recovered_since`, `warning`,
  `recommended_context` (the model's maximum or 16,384, whichever is smaller), `alternatives` (LM Studio's `llm`
  models other than the bound one with a maximum of at least 16,384, largest first, at most 8: `id`, `max_context`,
  `loaded`, and `enabled` on the summary provider), `context` and `context_source` (what `limit()` would size from and
  where it came from: `loaded` for a live read, `refused` for one learned this run, else the saved source; both null
  when unknown; for a hosted provider too) and `ceiling` (characters, or null). `warning` is `overrun` (an overrun and no success since), else
  `at_max` or `small` (loaded at a context whose piece is under 16,000 characters, or too small for any piece, with
  `at_max` when that is the model's own maximum), else empty; always empty for a hosted provider. No key, address or
  path is in the answer.
- **What the owner sees** (`src/gui/summary-context.js`, `SummaryContextDialog.jsx`; wired in `app.jsx` and
  `ModelSettings.jsx` `JobModels`).
  - *In the chat:* under the reply of the flagged exchange, `NOTICE` ("Earlier turns could not be summarised: the
    summary model's context is too small.") and a "What to change…" link that opens the dialog (`summaryContextOpen`
    in `app.jsx`).
  - *On the Summary model card* (Settings > Models > Jobs): a line from `cardLine` when `warning` is set ("Summary
    model: loaded at 4,096 tokens, the most this model supports. Long tasks are summarised in many small pieces."), with
    a "Details…" link. `JobModels` reads the route (cached) when it comes online and when the roles change, so a
    warning shows before anything fails and goes when the next compaction works and the read no longer finds the
    context small.
  - *The dialog* ("Summary model context"): reads the route fresh when it opens and shows `advice`: the facts (Context,
    with where it came from: "1,000,000 tokens (from the listing)", "4,096 tokens (tested)" for `loaded` or `refused`,
    "at least 65,536 tokens (tested)"; Pieces limited to, "66,000 characters after a timeout", when a ceiling is set;
    then for a local model Context loaded (left out when it equals the Context row, or on a server that is not LM
    Studio when the Context row is shown), Most it supports, Last refused as "a 5,726-token request, 28 Nov 03:11, in a task", Learned limit when only a refusal
    taught it), then one of: a model at its own maximum (its known maximum no more than the context it was loaded, learned or last refused at; the recommended size stands in for the maximum only while the maximum is unknown; "This model cannot take more than N tokens, so no LM
    Studio setting will help." and "Pick a summary model that supports more."); a model that supports more ("In LM
    Studio, open the model's load settings, set Context Length to N, and load it again.", not when the model is loaded at or above the recommended size, which gets no change advice, and never a Context Length lower than it is loaded with); or, for a server that is not
    LM Studio, the refused size and context and "give the model a larger context on that server, or pick another summary
    model". A hosted model gets the Context and ceiling rows only, or, with no context known, `HOSTED_LINE` ("This
    summary model runs on a hosted provider, and its context is not known.") and the ceiling row when set; its card
    line is always empty. The models that would fit are listed with
    their maximum and whether each is enabled (else "enable it on the Providers tab first") or not loaded, with "A
    larger context uses more memory." Everything from the harness is plain text. The words name the setting first and
    LM Studio's menus only loosely: the harness cannot check them and they change between versions.
- **Known limits.**
  - The state is in memory: after a restart the card shows no overrun until the next live read or failure.
  - A read that failed (LM Studio down, a server that is not LM Studio) is cached for the whole 300 s like a good one.
  - `learned_context` is kept and reported after a later read supplies the loaded context (`limit()` uses the loaded
    one; the route still shows the learned one).
  - `SummaryContext.record_overrun` takes a conversation id and ignores it.
  - A host with one label (a bare machine name) counts as local, so a hosted provider reached through such an alias is
    read.
  - Only compaction and conversation folds are fitted: the other summary jobs can still be refused for length, and
    their refusals are not learned from or retried.
  - A retry from an unknown limit whose refusal has `n_ctx` but no `n_prompt_tokens` may send
    pieces as large as the first try's and end in `ContextOverrun`; one for a model that will not shrink has an
    overrun with no numbers, and a retry too small for any piece loses `n_prompt_tokens`.
  - At shutdown the context's client
    may be closed while a read is in flight: `read_models` does not catch the `RuntimeError` of a closed client, so the
    compaction then fails as an ordinary failure (the full history is kept).
  - The dialog names no server address; a failed read shows a sentence
    with no retry button (closing and reopening reads again).
  - No test starts the harness without an injected context, closes it, or loads a conversation saved before the new
    fields (they default to false).
  - A saved `loaded`, `refused` or `at_least` context belongs to the load the test saw. A live read wins when the server
    reports one, but a model reloaded smaller on a server that reports nothing (LM Studio before the first request, a
    server none of the three readers understands) is sized from the old number until a refusal teaches the new one
    (the retry then recovers the step).
  - `at_least` is a lower bound: a model that takes more is still sized for about 65,000 to 75,000 tokens.
  - A hosted model's listing is trusted, never tested; a listing that overstates the context is corrected only by a
    refusal that names `n_ctx`, and is not kept past that step.
  - The ceiling is in memory: a restart starts again from the model's whole context, and the first slow request after
    it fails one compaction again.
  - The context step and a measurement send one request of about 75,000 tokens to a local model, which may keep the
    server busy for minutes after the 180 s timeout; a miss is not measured again until the next start.
  - A hosted provider's length refusal is not parsed, so a too-large request is handled by halving (a 4xx after a text
    over 16,000 characters, see *After a timeout*), not by the exact retry, one failed compaction and its wait per
    halving. Any such 4xx halves, whatever its cause. The 3 characters a token estimate can be far off on dense text
    (JSON, code, base64, non-Latin scripts), so a listed context can still be overrun.
  - A slow local model with a large context can time out on its first large pieces; it converges by halving, one
    failed compaction and its wait per halving.
  - llama.cpp's `/props` is not tied to a model id: a multi-model front such as llama-swap reports whichever model it
    routes that request to.
  - The small-context warning (`small`, `at_max`) reads only LM Studio: a context known from llama.cpp, Ollama, a
    refusal or a measurement does not warn before something fails.
- **Unverified.** Nothing has run against a real LM Studio: the only contact is the API shapes recorded by hand on
  2026-11-28 (one machine, one LM Studio version: `GET /api/v1/models` and `/api/v0/models`, and the refusal text for
  `slim-summary-tool` at 4,096), which the tests' `httpx.MockTransport` stand-ins copy. Whether a just-in-time load uses
  the model's default context or another is unknown. llama.cpp's own refusal was not seen: its shape is assumed equal
  to LM Studio's, which passed it through. Whether LM Studio's `parallel` splits the context between slots is
  unknown (the refusal said `n_ctx: 4096` with `parallel: 4`, so it seems not; nothing here mentions `parallel`). The
  3 characters a token and the quarter reserve are estimates, never compared with a real tokeniser. The chat notice,
  the card line and the dialog (the Context and ceiling rows included) have not been seen on screen, in Electron or in
  the dark theme: only `npm test` and the build have run them, and the components have no unit tests. llama.cpp's
  `/props` and Ollama's `/api/ps` shapes are from their documentation, not from a server run here. The capability
  test's `context` step and the measurement when chosen have never run against a real server, local or not. The
  filler's real token density (about 2.5 characters a token is a guess from its short words) was not measured. Whether
  one large request (about 90,000 tokens) to `scaledown/summarize` answers within the summary client's 120 s is not
  measured: requests of 3,000 to 8,000 prompt tokens took 3 to 78 s.

Rules for contributors: `tests/conftest.py` `_lmstudio_inert` makes the client a harness builds answer 404 to everything, so no test reaches a real LM Studio, llama.cpp or Ollama (no reader builds a client of its own); tests that need one pass their own client. `_summary_measure_inert` makes `Harness.measure_summary_context` do nothing, so no test sends the long request; a test marked `real_summary_measure` runs it against its own stand-ins (`h.probes.transport`, `lmstudio.new_client`). LM Studio's own API is reached only through `src/providers/lmstudio.py`, llama.cpp's `/props` only through `src/providers/llamacpp.py` and Ollama's `/api/ps` only through `src/providers/ollama.py`: GET only, with
`trust_env=False`, no redirect followed and a short timeout, and only on a provider `local()` accepts; a failure there
makes the context unknown and never fails a compaction. The harness never loads, unloads or configures a model. Size
every request of `compact_and_fold` (pieces, fold, re-summarised parts) with `piece_chars` and the ceiling; never send
a piece over 16,000 characters when the context is unknown, and never lower the ceiling below 16,000. Keep
`chunk_chars` (16,000) for the jobs that are not fitted. The context step's long request is fixed filler, never the
owner's text; an accepted one counts only at `ACCEPT_SHARE` of the tokens sent. A context in `context_length` always
has a source in `context_source`, except an old `openrouter` listing. On any failure keep the full history. No message,
summary or model answer text in a ledger entry or a log line: numbers and ids only. A hosted provider is never read
over HTTP, never tested, never warned about and never flagged. The route has no POST. Keep the dialog's and the card's
text plain and equal to what the harness reports. Tests never touch the network: LM Studio's two answers,
llama.cpp's and Ollama's, and the refusal text are `httpx.MockTransport` stand-ins shaped like the recorded or
documented ones. Tests: `tests/test_context_fit.py` (not `tests/test_fit.py`, the decider's), `tests/test_lmstudio.py`,
`tests/test_local_context.py` (the llama.cpp and Ollama reads and the order of the three),
`tests/test_summary_context.py`, `tests/test_summary_context_routes.py` (the measurement when chosen and at start),
the `context` step in `tests/test_model_probe.py`, `context_source` in `tests/test_model_providers.py`, the compaction
and fold cases (the uncapped pieces and the timeout ceiling included) in `tests/test_compaction.py` and
`tests/test_conversations.py`; GUI `tests/gui/summary-context.test.mjs`.

### Guarded servers (magick)

A server that can reach files on its own, outside the `files` server, must not get around these rules.
`magick` (magick-mcp) runs any `magick` command line, so its `mcp.json` entry carries `"guard": "magick"`,
and every call goes through `src/harness/magick_guard.py` first (`McpRegistry.call`; guards are set in
`api.py` `lifespan`). A server that names a guard the harness lacks gets every call refused (fail closed).
Layer 1, the gate, is fixed rules and only refuses:

- Paths: inputs inside the vault, `ZEN_FS_ROOT` or an allowed folder (either access); outputs inside a
  Full Access one, not a Read-Only one; never the settings, ledger, music, calendar or models folders. The same folders the
  `files` server gets, read on every call (`guard_folders` in `api.py`); unlike the shell check this does
  not add the shell workspace, so a `ZEN_SHELL_CWD` outside those folders is out of magick's reach.
  Symlinks are resolved; `..`, `~`, quotes and shell characters are refused. Relative paths need a
  `workspace`, an absolute folder the bot may read. Wildcards only in input names.
- The command is split on whitespace exactly as magick-mcp splits it (no quoting, no shell); a word that starts
  or ends with a quote is refused with a sentence saying so, since a bot writing `-format "%w x %h"` or a quoted
  path meant shell quoting, which does not happen here. The leading
  tool may be `identify`, `mogrify`, `montage`, `composite` or `compare` (not `convert`, `import`, `script`
  and the like). Options are an allow-list with argument counts (`OPTIONS`); `-draw`, `-script` and
  anything unlisted are refused.
- Inputs must be raster images by their first bytes (SVG, MVG, MSL, PDF and text can make ImageMagick read
  other files). `coder:` prefixes other than generators (`xc:`, `label:`...) and raster formats, `@file`
  and `|pipe` are refused. Outputs must be raster formats, `pdf`, `txt` or `info` (others can run
  delegates); `-`, `null:` and `info:` send the output back to the bot.
- `func_save`/`func_execute` names are slugs (magick-mcp builds a file path from the name, unchecked).
  `func_save` checks every rule but paths before it goes through. The gate runs `func_execute` itself,
  reading the saved function from magick-mcp's data folder, one checked command at a time.
- The gate runs `magick` itself (`MagickRunner`), never magick-mcp: the server clears its child's
  environment (all but `PATH`), so no `MAGICK_CONFIGURE_PATH` set in `mcp.json` could reach it. The runner
  passes the checked argument list (no shell), the workspace as working folder, a bare environment (`PATH`,
  temp and Windows system folders; no keys) and `MAGICK_CONFIGURE_PATH` = `vault-settings/magick/`, where
  it rewrites `policy.xml` (`policy_xml()`) before every run. The policy is ImageMagick's own second wall:
  deny-all coders then the gate's lists, no delegates, no filters, no `@file` paths, the MSL, MVG, PS,
  SVG, URL, XPS, EPHEMERAL, TEXT and HTML modules off, and memory, size and time limits. It leaves paths
  to the gate. Check what ImageMagick loaded with `MAGICK_CONFIGURE_PATH=<that folder> magick
  -list policy`: the harness file should be listed first. magick-mcp still lists the tools and keeps
  saved functions (`func_save` and `func_list` go through; the gate answers `check` with `magick -version`,
  run in `vault-settings/magick/` when there is no workspace).
- Which `magick` runs: the full path in Settings > Programs > ImageMagick (`vault-settings/tools.json`
  `{"imagemagick": {"path": ...}}`, `src/harness/tool_paths.py`), which `scripts/install-deps` fills in.
  With none saved, the one on PATH; a saved path that is gone fails rather than falling back. The magick
  server's `requires` probe tries the saved path first, so ImageMagick need not be on PATH at all.

To widen what bots may do with magick, add to the allow-lists in `magick_guard.py` with a test in
`tests/test_magick_guard.py`; never drop the guard from `mcp.json`. Layer 2 (the decider judging whether an
allowed command fits the task, pausing for approval when it does not) is tabled, not built.

### Guarded servers (paddleocr)

`paddleocr` (`paddleocr-mcp`, pinned at 0.8.5 with the `local-cpu` extra and `paddlepaddle==3.2.2`, run by `uvx` on
Python 3.12) reads the text
in an image or a PDF on this computer: PaddleOCR on CPU (`PADDLEOCR_MCP_PPOCR_SOURCE=local`), so nothing is uploaded
and no key is needed. The first start downloads PaddlePaddle and PaddleOCR (about a minute), and the first call its
models (into `~/.paddlex`), hence `"timeout": 300`. PaddlePaddle is held at 3.2.2 because the newer one the extra picks failed every call on
Windows CPU (oneDNN: "ConvertPirAttribute2RuntimeAttribute not support"); checked by hand on 2026-11-27 on Windows
11: start 35 s once installed, a two-line PNG read word for word in 2.5 s, then under 1 s, and the gate refusing a
settings-folder path and a relative one. Linux, a PDF and the other models were not tried. `PADDLEOCR_MCP_MODEL` picks the one tool it lists: `PP-OCRv6`
gives `ocr` (plain text, or each line with its confidence and box with `output_mode: "detailed"`); `PP-StructureV3`
gives `pp_structurev3` and the PaddleOCR-VL models `paddleocr_vl` (Markdown with tables, heavier). Its other sources
(`aistudio`, `qianfan`, `self_hosted`) send the file to a service; switching to one needs its key mapped in `env` as
`${PADDLEOCR_MCP_AISTUDIO_ACCESS_TOKEN}` or `${PADDLEOCR_MCP_QIANFAN_API_KEY}` (both suffixes are scrubbed).

The server reads any absolute path it is given, so its entry carries `"guard": "paddleocr"` and every call goes
through `src/harness/ocr_guard.py` (`OcrGuard`) first. The server never gets a path from a bot: the gate reads a path
itself (absolute, resolved inside a folder bots may read and outside `private_folders`, a regular file with one hard
link, at most 20,000,000 bytes, an image or a PDF by its first bytes) and hands it the bytes as a `data:` URL. It
opens the file once without following a link at the name and makes every check after the folder check on the file it
opened, which must be the one the resolved path named (device and inode) at a path that still resolves the same way,
so a bot that swaps the file between the check and the read is refused; a parent folder swapped for a link and back
inside that window is not caught (a known limit, as Windows is for `chat_files`). The read runs in a worker thread
(`asyncio.to_thread`), and any input longer than `MAX_INPUT` (20,000,000 bytes as Base64, plus a `data:` prefix) is
refused before it is decoded; an
http(s) URL, a `data:` URL and valid Base64 go through unchanged, since the server tries those before a path (a JPEG's
Base64 starts `/9j/`, an absolute POSIX path, and stays Base64). Unknown tools and arguments are refused, and
`return_images` is always off (`_text_of` keeps only text). A URL is fetched by the server itself, as `hound` and
`browser` fetch any URL. PaddleOCR's repository also ships two agent skills (`skills/paddleocr-text-recognition`,
`skills/paddleocr-doc-parsing`); they are not vendored: they drive the `paddleocr api` command line against Baidu's
hosted API with `PADDLEOCR_ACCESS_TOKEN`, which the shell's scrubbed environment drops, and their frontmatter is not
this harness's skill contract. Don't drop the guard from `mcp.json`. Tests: `tests/test_ocr_guard.py`.

### Delegating to coding agents

The `delegate(agent, task, folder?)` tool (`src/harness/delegation.py`) hands a job to the Claude Code command-line
program on the user's own subscription; `skills/delegation/` tells bots when to use it. The tool exists only while an
agent is switched on (`Delegator.register`; its description names which), and a call in a routine is refused before any approval opens, a skill rule's included (the tool is still listed; it answers that `delegate` works only in a conversation or a room turn). In a room, a turn's time budget (600 s of running time, `ZEN_TURN_DEADLINE_S`, `src/rooms/room.py`) is shorter than a run's limit, so a long run there is cut off; long jobs belong in a one-to-one conversation. Settings > Programs (`AgentSettings.jsx`; `GET /agents`, `PUT /settings/agents/{key}`) shows what `agent_clis.py` found: where the
program is (`tool_paths.CLAUDE_CODE` and `CODEX`, keys `claude-code` and `codex`, with `use_found` so a copy in an
install folder is used when nothing is saved and it is not on PATH), its version, and whether it is signed in
(`read_auth`, from `auth status`; the harness never reads a CLI's credential files). The switches live in
`vault-settings/agents.json`, never the vault: `enabled` (default off), `ask` (default on) and `model`. A model name
comes only from there and must fully match `[A-Za-z0-9._-]{1,64}`. Saving or clearing the program path of
`claude-code` or `codex` (`PUT`/`DELETE /settings/tools/programs/{key}`) probes that agent again and re-registers the
tool. Harness shutdown stops every run in flight (`Runner.stop_all`, from the `lifespan`).

- **The argument list is fixed** (`delegation.claude_argv`): `-p --restricted --strict-mcp-config --tools
  Read,Write,Edit,Glob,Grep --permission-mode acceptEdits --output-format stream-json --verbose
  --no-session-persistence`, plus `--model <m>` from Settings. The job goes in on stdin: nothing a bot wrote is ever a
  command-line argument, and no shell runs. The child's environment is `run_env()` (the scrubbed one, minus every
  `ANTHROPIC_*`, `OPENAI_*`, `CLAUDE_CODE_*` and `CODEX_*` variable, keeping `CLAUDE_CONFIG_DIR` and `CODEX_HOME`),
  plus `NoDefaultCurrentDirectoryInExePath=1` on Windows, so a bare program name is never looked up in the job folder.
- **No shim runs through `cmd.exe`** (`delegation.direct`): an npm install is `claude.cmd`, whose last line runs a bare
  `node`, which `cmd.exe` would look for in the job folder (where the bot may have put a `node.bat`) before PATH. The
  runner reads the shim instead and launches `[node.exe, <its node_modules\...\*.js>, *args]`: `node.exe` beside the
  shim, else the first absolute PATH folder holding `node.exe`; both must be files outside the job folder. A `.cmd` or
  `.bat` that cannot be resolved that way is refused, telling the user to install the native Claude Code or set its
  path. The probes (`agent_clis._run`, `host_deps._run_version`) still run the shim as it is, in the harness's own
  working folder, which may itself be a folder bots can write (a harness started from a repo that is also an Allowed
  Folder). So on Windows they set `NoDefaultCurrentDirectoryInExePath=1` (`host_deps.no_cwd_search`), which stops
  `cmd.exe` looking in the current folder before PATH; the runner sets it too. The before and after file listings
  (`delegation.snapshot`) never walk through a link, a junction or any other redirect.
- **The first-event check** (`check_init`): the run is stopped at once unless the start event lists only the five
  tools, no MCP servers, the job folder as its working folder (the folder is resolved again at this point, so one
  swapped for a link since it was checked fails), `permissionMode` `acceptEdits` when the event has that field, only
  built-in plugins (`"path": "builtin"`, source `<name>@builtin`) and, when Settings showed a subscription sign-in,
  `apiKeySource` of `none`. It fails closed: lines that are not JSON objects are skipped, and the first object event must be the start event with the expected fields or the run is refused. A CLI update that widens a run is
  caught here rather than going unnoticed.
- **The job folder** (`resolve_folder`): with no `folder`, a new `<vault>/delegated/<date>-<id>/` the harness makes;
  otherwise a folder that exists (absolute, or relative to the vault). It must resolve (links followed) inside
  `allowed_folders.reachable(...).full`, not inside a Read-Only folder, and neither inside nor holding a private or
  Read-Only one. Too many entries to compare before and after is reported, not hidden. A folder the bot named is
  scanned again just before the launch (`leads_out`, after the before-snapshot, same 50,000-entry bound): the run is
  refused, naming the first offending entry, if it holds a link or junction that resolves outside it, a regular file
  with more than one hard link, or more entries than the bound. A folder the harness made starts empty and is not
  scanned.
- **During the run**: any tool event that names a `file_path` or `path` resolving outside the folder (any tool, not
  only Write and Edit; `~`, or a path starting `~/` or `~\`, counts as outside) ends the run at once, kills the tree, and fails it
  with that path; the path is logged with `outside: true`.
- **When the user is asked** (`Delegator.needs_approval`, via `TaskLoop._run_call` and `delegate_check`): a run in a
  folder the bot named always asks; a run in a new folder the harness made asks unless "Ask me before each run" is off;
  Codex would always ask. The approval shows the agent, folder, model and the whole task. A skill approval rule that
  already asks gets the same detail. Stop ends the run (`Harness.stop`; `Runner` kills the whole process tree, with a
  Windows Job Object; a run that cannot be put in one is refused, since nothing else there reaches children a CLI
  leaves behind). Limits: task 20,000 characters, one run per conversation or room and two in the harness,
  `ZEN_DELEGATE_TIMEOUT` seconds (default 900), at most 200 changed files listed, 2,000 characters of error (the
  output tail, or the agent's own error text).
- **The reply** starts with `Folder: <path>`, then the files added, changed or removed, then the agent's answer (last,
  so a long answer cannot push the folder and the changes past the 20,000-character tool output cap). A failed,
  timed-out, stopped or refused run raises its error followed by the same `Folder:` line and changes list, so the bot
  still knows where the work is. The ledger gets kind `delegate` entries: `start`, `file` (each Write or Edit, and any
  path outside the folder; a path is cut to 500 characters) and `end`. The bot treats the answer as data to check.
- **What the harness enforces itself**: the argument list and environment, no shim through `cmd.exe`, the folder rules
  above, the pre-launch scan of a bot-named folder, the first-event check, and ending a run whose tool events name a
  path outside the folder. That last one acts on the stream as it arrives, so a single read or write that Claude Code
  carries out may already have happened when the run is ended; it is a tripwire, not a wall.
- **What is left to Claude Code's restricted mode** (`--restricted`): refusing each file tool call outside the working
  folder, links and junctions included; and Claude Code itself (with the fixed arguments) not acting on a project's own
  settings, hooks, MCP servers, `CLAUDE.md` imports or `.env`. Checked
  by hand on 2026-11-16 with Claude Code 2.1.325 on Windows (`docs/superpowers/specs/2026-11-16-agent-delegation-design.md`,
  "What was checked on this machine"): only the job folder (reads and writes), the five file tools, no commands, no
  web, none of the user's MCP servers, hooks or plugins; a hook and an MCP server planted in the job folder did not
  run; reads, listings and writes through a junction and through a file symlink were refused; a `CLAUDE.md` `@import` of
  an outside file, `.claude/settings.json` `additionalDirectories` and a `.env` setting `ANTHROPIC_BASE_URL` had no
  effect. A hard link was the one way out it did not catch: it read an outside file through one (its Edit replaced
  the job folder's name rather than writing through), which is why the pre-launch scan refuses hard links. This is
  what the bot could already do through `files`; the new things are spending and that the folder's contents go to
  Anthropic under the user's account. Prompt injection in a file the bot copies in can still steer the agent within
  that folder. A new Claude Code version can change any of this: re-run the checks when it does.
- **Codex is detected only.** Tested on Windows (`docs/superpowers/specs/2026-11-16-codex-confinement-notes.md`): its
  sandbox refused writes outside the job folder and its plugins could be switched off, but network access stayed open
  (plain HTTP and raw TCP connections worked from inside the sandbox) and it can read any file the user's account can.
  So `agent_clis.RUNNABLE["codex"]` holds a reason, Codex shows in Settings, and it cannot be switched on or run.
  Making it runnable needs a proof that the network is closed, and the per-run approval the code already demands.

Rules for contributors: never run either CLI with its checks off (`bypassPermissions`,
`--dangerously-bypass-approvals-and-sandbox`, `danger-full-access`). Do not widen `CLAUDE_TOOLS` or drop `--restricted`
or `--strict-mcp-config` without re-running the confinement checks and recording them. Keep `check_init` failing
closed. Keep the job folder inside what bots may write and never inside or holding a private or Read-Only folder.
Never launch a `.cmd` or `.bat` through `cmd.exe` with the job folder as its working folder. Tests
never run the real programs: they use `tests/fixtures/fake_agent_cli.py`, and `tests/conftest.py` makes probing inert
unless a module sets `pytestmark = pytest.mark.real_agent_probe`. Tests: `tests/test_agent_clis.py`,
`tests/test_agent_probe_guard.py`, `tests/test_delegation.py`, additions in `tests/test_tool_paths.py` and
`tests/test_task_loop.py`; GUI `tests/gui/agents.test.mjs` and `program-paths.test.mjs`.

## Installed app

OpenZenBot also ships as a `.deb` (`OpenZenBot_<version>_amd64.deb`, package and command `openzenbot`, installed under
`/opt/OpenZenBot/`) and a per-user Windows installer (`OpenZenBot-Setup-<version>.exe`), both from electron-builder
(`electron-builder.yml`; `npm run dist:linux`, `npm run dist:win`). The installer is small (about 124 MB for the .deb).
Python, the harness's packages and Node.js are downloaded on the first launch. Not done: the installers are unsigned
(SmartScreen warns on Windows), macOS is not packaged, ImageMagick is not installed by the app, and an update is a
download of the new installer, not an install in place. The Windows installer was first built by the release workflow
for v0.1.0, then installed and run by hand on Windows.

- **Managed mode.** `src/electron/main.cjs` is managed when `app.isPackaged` or `ZEN_MANAGED=1` (from the repo, with
  `ZEN_RESOURCES` naming a folder with `bin/` and `harness/`). Managed runs a single window, the setup page
  (`setup.html`, state read by `src/gui/setup-view.js`), first-launch setup, its own harness and the update check, in
  the order of `managed.cjs` (wired in `managed-app.cjs`; real side effects in `managed-host.cjs`). Developer mode
  (`app.isPackaged` false and `ZEN_MANAGED` unset) is unchanged: no setup screen, no harness spawn, no update check;
  `uv run pytest` and `npm test` work as before, and `scripts/dev.sh` is updated for the sign-in (unverified: it has
  never run, see Unverified under `### Signing in to the harness API`), but a bare `npm start` now shows only a page
  asking for the dev scripts, since the app needs the harness's sign-in token (see `### Signing in to the harness API`).
- **Where things are.** `<resources>` holds `bin/` (uv, uvx from `scripts/fetch-uv.mjs`) and `harness/` (the Python
  packages from `src/`, `bot-prompts/`, `skills/`, `design-systems/`, `design-fonts/`, `mcp.json`, and `packaging/harness/`'s
  `pyproject.toml` and `uv.lock`). `<userData>/runtime` (`runtime-paths.cjs`; `~/.config/OpenZenBot` on Linux,
  `%APPDATA%\OpenZenBot` on Windows) holds Python, the venv, uv's cache and tools, Node.js, `downloads/` and the stamp
  `setup.json`; `<userData>/.env` is the installed app's `.env` (`ZEN_ENV_FILE`, read by `src/harness/main.py`
  `env_file` and by `env-file.cjs`); `<userData>/logs` has the logs. The harness runs on port 8765. The app makes one sign-in token per run and hands it to its harness on stdin; it adopts only
  its own live child. A leftover answering on the port is waited out for up to 60 s, then stopped and replaced only
  when `<userData>/harness.json` records a pid still alive with its recorded start time, for this app's port (the app
  does not tie that pid to what answers on the port); any other harness there is never stopped, and
  the setup page says another OpenZenBot is running (see `### Signing in to the harness API`). `curl` against the
  installed app's harness gets 401: nothing prints its token.
- **Setup** (`setup.cjs`): checks free space, `uv python install --no-bin --no-registry` 3.12 (nothing in
  `~/.local/bin` or the Windows registry), `uv sync --frozen --no-dev` against the packaged
  lock, then Node.js only when no node 24 or newer is there (the one an earlier setup installed, else one on PATH), then writes the stamp. It refuses to start with less than about 5 GB free
  (`NEEDED_BYTES`), or 1 GB (`UPDATE_NEEDED_BYTES`) when a runtime is already there (a stamp or the venv's Python),
  since that re-sync is incremental; the install itself was measured at about 2 GB on disk
  for the Python environment on Linux (CPU-only PyTorch); Windows was not measured. A change of app version or of the
  lock file sets it up again, and so does a venv Python that is gone while the stamp survives. The harness child gets
  the venv's bin folder first on PATH, as under `uv run`, but neither `UV_PROJECT_ENVIRONMENT` nor `VIRTUAL_ENV`
  (`harness-process.cjs` `childEnv`): bots' shell commands and stdio servers inherit that environment, and a bot's
  own `uv sync`, `uv run` or `--active` must never write into the harness's venv.
- **`pins.json`** holds the uv and Node.js downloads (URL and SHA-256 per platform). Setup and `fetch-uv.mjs` download
  only through `download.cjs`, which renames a file into place after its whole content matched the pinned SHA-256. To
  bump a pin: take the new version's URL and checksum from the official release (uv's GitHub release, Node's
  `SHASUMS256.txt`), never from memory, edit `pins.json` for both platforms, and run `npm test`.
- **User content.** Skills made in the app always go to `<vault>-skills/` (`HarnessConfig.skills_write_dir`,
  `vault_settings.user_skills_dir`), which always loads before the shipped `skills/`, so the user's wins on the same
  slug; the shipped folder is never written at run time. Skills SkillTuner finds live in `<vault>-skills/discovered/`
  (see `### SkillTuner`). Bots are loaded and saved only in `<vault>-bots/` (`user_bots_dir`), kept up to date from the
  shipped `bot-prompts/` at every start (see `### Bot prompts beside the vault`), in the installed app and in dev
  alike. Both folders are private folders (`allowed_folders.private_folders`): bots cannot reach them. The first start asks for an OpenRouter key (`POST /settings/openrouter-key`): the
  harness checks it, saves it in `providers.json` and registers it with the exclusion filter.
- **The tray and a hidden start.** Closing the window hides it in the system tray and ZenBot keeps running (the
  harness, reminders, briefings and dreaming's idle reports need it); only Quit ZenBot in the tray's menu, or the
  operating system ending the session, ends it (`tray.cjs`; without a tray, closing the window quits). A start with
  `--hidden` (start at sign-in, set from the briefing form) shows no window, only the tray; in managed mode it treats
  the update notice as "later" and goes on, and any other wait for the user (setup, a failure) shows the window
  (`managed.cjs` `hidden`, `reveal`). See `### Spoken briefings`, *Keeping ZenBot ready*.
- **Updates** (`update-check.cjs`): reads GitHub's latest release of this repo about once a day (and when asked),
  sends only a User-Agent with the app version, and installs nothing. "Get the new version" opens only a link under
  this repo's release pages; the notes are shown as plain text, cut to 2,000 characters.
- **Releasing.** Set the same new `version` in `package.json`, `pyproject.toml` and `packaging/harness/pyproject.toml`,
  run `uv lock --project packaging/harness` (and keep its `dependencies` equal to the root's: `tests/test_packaged_deps.py`),
  commit, tag `v<version>` and push the tag. `.github/workflows/release.yml` runs on `v*` tags and by hand
  (`workflow_dispatch`): a manual run tests and builds the installers as artifacts of the run without making a release
  (the `release` job and the tag check are gated on a `refs/tags/v` ref). Job `check` fails
  unless the tag (on a tag run) equals the three versions, the packaged lock is current (`uv lock --check`) and both test suites pass;
  `build` makes the .deb on `ubuntu-22.04` and the installer on `windows-latest` from a clean checkout (the package
  copies harness files from the working tree); `release` creates a **draft** with both attached. Publishing it is a
  maintainer's manual step. Actions are pinned by 40-character commit SHA with the version in a comment: look the SHA
  up (`gh api repos/<owner>/<repo>/git/ref/tags/<tag>`, dereferencing an annotated tag), never guess one. Never put
  `${{ github.ref_name }}` in a `run:` script; pass it through `env:`. Only the `release` job has `contents: write`.
  A model OpenRouter dropped goes in `retired-models.json` with its successor and the successor's `kinds` (see
  `### Retiring discontinued models`).

Rules for contributors:

- Never `sudo`, never an admin prompt, never `--no-sandbox` or `executableArgs` in the packaging
  (`tests/gui/packaging.test.mjs` checks the last). The installers are per-user; the .deb's AppArmor profile only
  allows user namespaces for the installed binary.
- Every child process starts from an argument array with no shell; paths may hold spaces and non-ASCII characters.
- Setup never runs a download whose SHA-256 was not checked against `pins.json`.
- The update notice opens only this repo's release pages and shows notes as plain text.
- Installer scripts (`build/installer.nsh`) make no network calls. The Windows uninstaller removes only
  `%APPDATA%\OpenZenBot\runtime` (kept on an update) and the seven `OpenZenBot briefing wake <n>` Task Scheduler
  tasks (deleted on an update too; the keeper makes them again at the next start), never the vault or settings.
- A key never reaches a log, local storage or the Electron main process: the workspace's welcome screen
  (`src/gui/WelcomeKey.jsx`) sends it to the harness (`POST /settings/openrouter-key`) and nothing else.
- Keep `vault-bots/` and `vault-skills/` out of anything a bot can read or write.
- Tests never run a real download, `uv`, harness or installer; the Electron modules take their side effects as
  arguments. Tests: `tests/gui/` `download`, `setup`, `managed`, `managed-host`, `harness-process`, `update-check`,
  `updates`, `setup-view`, `env-file` and `packaging` (`.test.mjs`); `tests/test_packaged_deps.py`,
  `tests/test_env_file.py` and `tests/test_main_env.py`.

## Adding an MCP server that needs a host binary

A server that shells out to something installed on the machine (a CLI, a
runtime) declares it in its `mcp.json` entry as `requires`, a list of objects.

| Field | Meaning |
| --- | --- |
| `bin` | Executable to find on `PATH` (required) |
| `version_args` | Arguments that print its version; default `["--version"]`, `null` skips the version check (with `min_version` also set, `null` reports `probe_failed`) |
| `min_version` | Oldest acceptable version, e.g. `"7"`; older is reported as too old |
| `old_bins` | Names of an older tool that may be found instead (e.g. `convert` for `magick`); a hit is reported `too_old` with no manager fix, so the installer leaves it and the user follows `manual` |
| `install` | Map of package manager to package name (`cargo`, `brew`, `winget`, `scoop`, `apt`, `dnf`, `pacman`, `apk`, `choco`). Order is preference: the first manager that fits the OS and is present is the fix, even when it is privileged |
| `manual` | Map of OS (`linux`, `darwin`, `windows`) to a URL or instruction. The CLI prints it for every unmet requirement; the MCP servers page shows it only as a link, when it holds a URL |
| `setting` | A Programs path setting (a key of `tool_paths.PROGRAMS`, today `imagemagick`; its `bin` must match) for a binary the harness runs itself by full path. The probe tries the saved path first, then PATH, then the program's usual install folders; `install` saves the full path it finds there |

```json
"requires": [{"bin": "magick", "min_version": "7", "old_bins": ["convert"],
              "install": {"brew": "imagemagick", "apt": "imagemagick"},
              "manual": {"windows": "https://imagemagick.org/script/download.php"}}]
```

- The installer runs only unprivileged managers (`cargo`, `brew`, `winget`,
  `scoop`). Privileged ones (`apt`, `dnf`, `pacman`, `apk`, `choco`) are printed,
  with `sudo` where it applies, for the user to run. Never make the harness
  run `sudo`.
- A probe times out after 10 s. A server with an unmet requirement is not
  spawned: its state is `needs_install` (not `failed`), it has no tools, and
  `GET /mcps` reports `deps` (problems `missing`, `too_old`, `not_on_path`,
  `probe_failed`). The harness prints `mcp <name>: needs install — <bin>:
  <problem> — <fix>` at start. The probe uses the PATH the server's `env`
  gives it, if any. The MCP servers page shows each unmet requirement with its fix and
  a Copy button, a link for `manual`, and a Recheck button
  (`POST /mcps/{name}/recheck` re-probes and reconnects that server).
- Install from the repo root: `scripts/install-deps.sh` (or
  `scripts/install-deps.ps1` on Windows; both need `uv`), with `--server NAME`
  for one server and `--dry-run` to show commands without running them. They
  run `install` only (`--config PATH` also works); the check is
  `uv run python -m src.harness.host_deps check`.
  `check` exits 1 when anything is unmet; both exit 2 for a broken manifest or
  an unknown `--server`, and `install` otherwise exits 0. Both read the saved paths of the vault the harness uses
  (`ZEN_VAULT` from the shell or `.env`, default `~/.zen-agents/vault`; `--vault PATH`
  for another), and `install` writes the paths it finds there.
- A host program the harness runs itself goes in `tool_paths.PROGRAMS` (its `bin`,
  version banner, minimum version and usual install folders). It gets a section on
  Settings > Programs (`ProgramPathSection`) and
  `GET/PUT/DELETE /settings/tools/programs/{key}`: a save runs the file once to check
  the banner and version, and reconnects the servers that require it. Tailscale is not one:
  `src/tailscale/cli.py` finds it itself and no path can be saved for it (see
  `### Reaching ZenBot from a phone`).
- A `not_on_path` requirement (installed, but its directory is not on PATH) needs
  a harness restart on Linux and macOS once PATH is fixed; on Windows Recheck is enough.
- macOS and Windows install paths are untested on a real host.
- Tests: `tests/test_host_deps.py`, `tests/test_mcp_client_requires.py`,
  `tests/test_tool_paths.py`.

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
