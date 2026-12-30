# Folders, Workspace & Tool Guards

![Folders, Workspace & Tool Guards diagram](diagrams/security-and-guards.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/security-and-guards.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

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

## What bots can and cannot reach

The `files` server is rooted at the vault, so a bot can read **and write** anything inside it. Keep
nothing there a bot must not see or change. The harness's own folders sit beside the vault instead. The
vault is `ZEN_VAULT` (default `~/.zen-agents/vault`), and the others take its name: `ZEN_VAULT=~/x/notes`
gives `notes-ledger/`, `notes-music/`, `notes-calendar/`, `notes-models/` and `notes-settings/`.

| Folder (default under `~/.zen-agents/`) | Holds | Owned by |
| --- | --- | --- |
| `vault/` | Work docs (`docs/`), `delegated/` (job folders for `delegate`), `uploads/chat/<id>/` (files the user attaches in chat, kept until the message is sent and swept after a day if not; see `### Attaching files in chat`), uploads, browser output (`browser/`), anything bots save; `designs/` (studio designs; each folder also holds `images/` and `.versions/`, whose `before-<n>.<name>` files are the working file as it was before a helper's change) and `design-systems/` (the user's own); `workspace/` (the bots' working folder, unless `ZEN_SHELL_CWD` moves it); `memory/`, `sync.json`, learn logs (`learn_log.json`, `learn_holds.json`) | the vault; bots reach it |
| `vault-ledger/` | Ledger (`ledger.jsonl`), rooms, conversations, `tool-output/` (redacted 24h spilled tool outputs, read only via `read_tool_output`), `dreams.json` (dreaming progress), `skilltuner.json` (SkillTuner's read marks, needs, day counts, pauses and the source slugs suggested, approved or rejected), `skilltuner-repos/<id>.json` (the skills each GitHub repository lists), `prompttuner.json` (PromptTuner's read marks, daily counts, pause date and known fingerprints) | `src/memory/ledger.py` `ledger_path_for` |
| `vault-models/` | `kokoro/`: the Kokoro model (`kokoro-v1.0.onnx`) and voices (`voices-v1.0.bin`), fetched by `POST /speech/local/download`; a `.part` file only while a download runs | `src/vault_settings.py` `models_dir`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches it |
| `vault-skills/` | Skills the owner records in the app; `discovered/<slug>/` holds skills SkillTuner found and the owner approved (written only by `POST /skilltuner/suggestions/{id}/approve`, loaded live by the watcher) | `src/vault_settings.py` `user_skills_dir`, `discovered_skills_dir`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches it. Always loaded at start |
| `vault-bots/` | Every bot the harness loads and saves: the shipped ones copied in and kept up to date at start, and the owner's own; `.shipped/<id>.md` holds each shipped bot as last merged, `.shipped/.synced` marks the first sync done | `src/vault_settings.py` `user_bots_dir`, `src/harness/bot_sync.py`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches it |
| `vault-skilltuner/` | SkillTuner's suggestions waiting for the owner: one folder per suggestion, the converted skill's files and `record.json` | `src/vault_settings.py` `tuner_dir`, `src/skilltuner/suggestions.py`; a private folder (`allowed_folders.private_folders`) |
| `vault-prompttuner/` | PromptTuner's proposed bot prompt refinements waiting for the owner's approval: one `<id>.json` per pending suggestion | `src/vault_settings.py` `prompt_tuner_dir`, `src/prompttuner/store.py`; a private folder (`allowed_folders.private_folders`) |
| `vault-music/` | Music database (`music.db`), the Soundlore atlas, cover images | `src/music/settings.py` `music_dir`; bots never reach it (`allowed_folders.private_folders`) |
| `vault-calendar/` | Calendar database (`calendar.db`: events, calendars, sync state) | `src/events/settings.py` `calendar_dir`; a private folder (`allowed_folders.private_folders`), so no bot tool reaches the file. The `/calendar` routes are another matter: see "Bots and the calendar" under `### The calendar and Google`; also holds `discover.db` (the discovered events, digests, cards and the events added from the pool) and `discover-images/` (card pictures, and pool pictures in `discover-images/pool/`), private like `calendar.db` |
| `vault-settings/` | `providers.json` (providers and their keys), `mcp_keys.json`, `tracing.json`, `harness.json` (model roles), `bot-models.json`, `tools.json` (program paths, image generation and Read aloud), `agents.json` (coding agent switches), `allowed_folders.json`, `routines.json`, `music.json`, `music_keys.json`, `music_state.json`, `calendar.json`, `calendar_keys.json`, `events.json` (event discovery: place, ticked categories, interests, on or off, the FindLocal city and its time zone), `events_keys.json` (the FindLocal key, owner-only), `agentmail.json` (ZenBot's chosen AgentMail inbox: its id and address; no secret), `agentmail_keys.json` (the AgentMail API key, owner-only), `telnyx.json` (the Telnyx sending number; no secret), `telnyx_keys.json` (the Telnyx API key, owner-only), `telnyx_texts.json` (the owner's phone and when to text, written only by the desktop app), `telnyx_texts.sqlite3` (what was texted), `phones.json` (the paired phones: id, name, when paired and last seen, and the SHA-256 of each phone's credential, never the credential; owner-only; a damaged copy goes to `phones.json.bad-<time>`), `tailscale.json` (the HTTPS port ZenBot is served on over Tailscale, `{"https_port": n}`, 8443 when absent; no secret), `sonos.json` (Sonos: on or off, the volume ceiling, the speaker addresses last found; no secret), `wifi_speakers.json` (Wi-Fi speakers: the three switches, the default speaker's key, the speakers each type last found with their addresses; no secret), `dream.json` (dreaming: on or off and the idle minutes), `skilltuner.json` (SkillTuner: on or off, and the GitHub repositories it may read; no secret), `prompttuner.json` (PromptTuner: on or off; no secret), `user_mcps.json` (user-added remote HTTP/SSE MCP server metadata; bearer tokens live in `mcp_keys.json`), `briefings.json` (the spoken briefings: days, times, speakers, volume; no secret), `briefing_state.json` (the slot last claimed, the last run and skip, the last settings save), `briefing_jokes.json` (the jokes already told), `retired_models.json` (the shipped retirements applied, the sightings of models missing from OpenRouter's list, the moves made for the notice; no secret), `magick/policy.xml` | `src/vault_settings.py` `settings_dir` |

A new setting goes in `settings_dir(vault_root) / "<name>.json"`, never under the vault. Secrets and
`allowed_folders.json` (which decides what `files` may reach) must stay out of the vault: a bot that could
write that file could grant itself any folder. The harness moves an older `<vault>/settings/` to
`vault-settings/` at start (`vault_settings.migrate`; a copy already in `vault-settings/` wins, and a
different old copy is left in place and reported). The desktop app reads `tracing.json` from
`vault-settings/` first, then the old place.

## The shell and the workspace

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

These are judgments, not a sandbox: an approved or misjudged command still runs as the user's account unless the
optional OS shell sandbox (`src/harness/sandbox.py`, enabled via `ZEN_SHELL_SANDBOX=1` / `"bwrap"` / `"seatbelt"`) is
configured, which wraps shell commands in Linux `bwrap` or macOS `sandbox-exec` (falling back with a warning where
unavailable, e.g. Windows).

A scorer whose `checks_commands` is False (the local `letter-logprobs` and `systemone` scorers) is never asked about a command:
every `shell` call opens the approval, as with no decider.

## Guarded servers (magick)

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

## Guarded servers (paddleocr)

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

## Delegating to coding agents

The `delegate(agent, task, folder?)` tool (`src/harness/delegation.py`) hands a job to the Claude Code command-line
program on the user's own subscription; `skills/delegation/` tells bots when to use it. The tool exists only while an
agent is switched on (`Delegator.register`; its description names which), and a call in a routine is refused before any approval opens, a skill rule's included (the tool is still listed; it answers that `delegate` works only in a conversation or a room turn). In a room, a turn's time budget (600 s of running time, `ZEN_TURN_DEADLINE_S`, `src/rooms/room.py`) is shorter than a run's limit, so a long run there is cut off; long jobs belong in a one-to-one conversation. Settings > Programs (`AgentSettings.jsx`; `GET /agents`, `PUT /settings/agents/{key}`) shows what `agent_clis.py` found: where the
program is (`tool_paths.CLAUDE_CODE`, `CODEX`, `ANTIGRAVITY`, and `OPENCODE`, keys `claude-code`, `codex`,
`antigravity`, and `opencode` — requiring OpenCode v2+, `min_version=(2,)` — with `use_found` so a copy in an
install folder is used when nothing is saved and it is not on PATH), its version, and its probe status. `agent_clis.probe`
checks sign-in (`read_auth`, from `auth status` / `login status` / `login --status` / `auth list --standalone`; the
harness never reads a CLI's credential files), while `agentStatus` in Settings returns the non-runnable reason before
checking `auth`, so detected-only cards (Codex, Antigravity, OpenCode) display their detected-only reason rather than
sign-in status. The switches live in `vault-settings/agents.json`, never the vault: `enabled`
(default off), `ask` (default on) and `model`. A model name comes only from there and must fully match
`[A-Za-z0-9._-]{1,64}`. Saving or clearing the program path of `claude-code`, `codex`, `antigravity`, or `opencode`
(`PUT`/`DELETE /settings/tools/programs/{key}`) probes that agent again and re-registers the tool. Harness shutdown
stops every run in flight (`Runner.stop_all`, from the `lifespan`).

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
- **Codex, Antigravity, and OpenCode v2 are detected only.** Tested on Windows (`docs/superpowers/specs/2026-11-16-codex-confinement-notes.md`):
  Codex's sandbox refused writes outside the job folder and its plugins could be switched off, but network access
  stayed open (plain HTTP and raw TCP connections worked from inside the sandbox) and it can read any file the user's
  account can. Antigravity (`agy`) and OpenCode v2 (`opencode`, `min_version=(2,)`, rejecting v1) have not yet
  undergone confinement verification. So `agent_clis.RUNNABLE["codex"]`, `RUNNABLE["antigravity"]`, and
  `RUNNABLE["opencode"]` hold reasons; they show in Settings and cannot be switched on or run until confinement is
  verified.

Rules for contributors: never run either CLI with its checks off (`bypassPermissions`,
`--dangerously-bypass-approvals-and-sandbox`, `danger-full-access`). Do not widen `CLAUDE_TOOLS` or drop `--restricted`
or `--strict-mcp-config` without re-running the confinement checks and recording them. Keep `check_init` failing
closed. Keep the job folder inside what bots may write and never inside or holding a private or Read-Only folder.
Never launch a `.cmd` or `.bat` through `cmd.exe` with the job folder as its working folder. Tests
never run the real programs: they use `tests/fixtures/fake_agent_cli.py`, and `tests/conftest.py` makes probing inert
unless a module sets `pytestmark = pytest.mark.real_agent_probe`. Tests: `tests/test_agent_clis.py`,
`tests/test_agent_probe_guard.py`, `tests/test_delegation.py`, additions in `tests/test_tool_paths.py` and
`tests/test_task_loop.py`; GUI `tests/gui/agents.test.mjs` and `program-paths.test.mjs`.
