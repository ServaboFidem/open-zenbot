# Authentication & Remote Phone Access

![Authentication & Remote Phone Access diagram](diagrams/auth-and-remote.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/auth-and-remote.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## Signing in to the harness API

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

## Reaching ZenBot from a phone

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
