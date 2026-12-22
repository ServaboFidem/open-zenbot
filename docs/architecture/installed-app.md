# Installed App & Releases

![Installed App & Releases diagram](diagrams/installed-app.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/installed-app.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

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
