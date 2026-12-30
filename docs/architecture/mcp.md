# MCP Servers (Keys & Host Binaries)

![MCP Servers (Keys & Host Binaries) diagram](diagrams/mcp.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/mcp.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

Servers a bot keeps using once routed in, or that its owner's work called for but it lacked, can be suggested for its `mcps` by PromptTuner, approval-gated (see [Server suggestions](memory-and-skills.md#prompttuner)).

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

## User-added remote MCP servers

In addition to `mcp.json`, the owner can add remote HTTP(S) MCP servers directly from **Settings > MCP servers**
without editing `mcp.json` or restarting the harness (`src/harness/user_mcps.py`, `src/harness/ops_routes.py`,
`src/gui/RemoteMcpDialog.jsx`). Local stdio commands are never accepted through this flow.

- **Where things live.** Non-secret server metadata (`url`, `transport`: `"streamable_http"` or `"sse"`,
  `auth_required`, and routing hint `use`) lives in `vault-settings/user_mcps.json` (`UserMcps`, tmp-then-replace).
  Bearer tokens live in owner-only `vault-settings/mcp_keys.json` under the server's name and key `AUTH_TOKEN`
  (`TOKEN_VAR`), registered with the exclusion filter, never written to `user_mcps.json`, and never returned to the GUI.
  Write routes (`POST`/`PATCH`/`DELETE /mcps/remote`) load with `strict=True` (returning 409 on corrupt JSON rather
  than overwriting) and roll back `user_mcps.json` if `McpKeys.save()` fails.
- **Probing & LAN/Tailscale HTTP.** `POST /mcps/remote/probe` validates `http://` or `https://` URLs (rejecting
  credentials in URLs, control chars, and malformed bracketed hosts), streams Streamable HTTP `initialize` responses
  with a 64 KiB cap (`MAX_PROBE_BYTES`) requiring `"result" in parsed and "error" not in parsed`, falls back to GET
  HTTP+SSE (verifying an `event:`/`data:` line arrives before timeout, and checking GET SSE when POST returns 401/403
  in `auto` mode), and optionally runs a live `initialize` + `list_tools` check (`verify_tools=True`). Plain `http://`
  and private/Tailscale addresses are intentionally allowed so self-hosted MCP servers on LAN or Tailscale work out of
  the box.
- **Live lifecycle & routing hints.**
  - `POST /mcps/remote` rejects shipped names (422) and duplicate custom names (409, preventing token reuse across
    URLs), saves metadata + token, and connects live via `reconnect_mcp` (which falls back to user servers even if
    `mcp.json` fails to parse).
  - `PATCH /mcps/remote/{name}` updates `use` on disk and calls `McpRegistry.set_use()`, which removes and re-adds the
    server's catalog entry so the decider immediately routes with the new hint without reconnecting.
  - `DELETE /mcps/remote/{name}` removes config, clears `AUTH_TOKEN` from `mcp_keys.json`, and calls
    `McpRegistry.remove()` to close the session and unregister tools and catalog entries.
- **GUI.** `RemoteMcpDialog.jsx` guides URL probe -> transport/auth detection -> bearer token + live connection test ->
  save, clearing `token` on URL change and guarding async requests with a monotonic `reqSeq` ref. `RemoteMcpUseEditor`
  edits `use` inline and merges only the updated server entry into `mcps` state.
- **Tests:** `tests/test_user_remote_mcps.py`, `tests/test_provider_registry.py` (`harness/user_mcps.py` allowlisted
  as a non-LLM `httpx` caller), and `tests/gui/remote-mcp.test.mjs`.
