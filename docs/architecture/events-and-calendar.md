# Calendar & Event Discovery

![Calendar & Event Discovery diagram](diagrams/events-and-calendar.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/events-and-calendar.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## The calendar and Google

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
- **Bots and the calendar (read-only tools; writes remain off-limits).** Read-only calendar tools
  (`src/events/calendar_tools.py`, group `calendar`: `calendar_list` and `calendar_events`) are registered with the
  tool runner and the decider catalog, and ZenBot (`personal-assistant`) always carries `calendar` in its `mcps`.
  They read only from `CalendarStore` (never write, never trigger `Sync.push`, never expose secrets or sync tokens)
  and prefix every output with a content notice so shared-calendar text is treated as data, not instructions.
  `vault-calendar/` remains a private folder: the `files` server and `magick` cannot reach it, and a `shell` command
  that names it opens an approval. Until the harness API took a sign-in, a bot with `shell` (curl) or the `browser`
  server (a real Chrome) could call the `/calendar` routes on `127.0.0.1`: read events (`GET /calendar/events`), or
  create one (`POST /calendar/events`), which push then sends to Google with no review. The API now refuses every
  `/calendar` route without the run's token or a paired phone's credential, except the Google callback, which stays
  exempt and guarded by its `state` (see `### Signing in to the harness API`; as the code behaves, not yet seen
  against a real bot). "Only the user makes events here" now holds as far as the token does: a script in the GUI page,
  a program that reads the token (that section's Known limits) or a paired phone can still make one. Don't add a
  calendar write tool for bots on the strength of the sign-in.
- **Not built.** Anything beyond this and event discovery (finding local events, under `### Event discovery`, which
  makes a calendar event only through its two add routes). Don't count other pieces of the design as there.

Don't add a calendar write tool for bots without revisiting automatic push: it sends whatever is in the calendar to
Google with no review. Don't write an event write to Google outside `Sync.push` (every insert, patch and delete of
an event goes through it; the only other request that changes anything at Google is the token revoke in
`connect.py`), add a POST route without a required JSON body, serve the callback without the closed headers or
reflect its query, log a traceback from `src/events/`, put a secret, a code, a token or a `state` value in a
response, a log line or a ledger entry, or put a title, description or location in a ledger entry. Keep the
calendar folder in `private_folders`. Tests: `tests/events/` (`test_settings.py`, `test_store.py`,
`test_convert.py`, `test_google.py`, `test_connect.py`, `test_pull.py`, `test_push.py`, `test_routes.py`);
GUI `tests/gui/calendar-api.test.mjs`, `events-dates.test.mjs`, `events-page-state.test.mjs`,
`calendar-settings.test.mjs` and `settings-index.test.mjs`.

## Event discovery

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
