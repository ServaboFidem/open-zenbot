# AgentMail, Telnyx & Spoken Briefings

![AgentMail, Telnyx & Spoken Briefings diagram](diagrams/notifications-and-mail.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/notifications-and-mail.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## AgentMail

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

## Telnyx text reminders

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

## Spoken briefings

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
