# Music, Speakers & Speech

![Music, Speakers & Speech diagram](diagrams/audio-and-speakers.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/audio-and-speakers.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## Music tools and the gate

The `music-librarian` bot finds albums with the `music_*` tools (`src/music/tools.py`). The gate
(`src/music/check.py`) is the single authority on what reaches a digest: the bot proposes, the harness
verifies, and a card that fails is refused. A suggested album must exist on Discogs, not be owned, not have
been suggested before, not be on the wantlist, and be obscure enough (by its Discogs `have` count; the
obscurity setting picks the cutoff). `music_save_digest` runs the gate again on every card and also
refuses duplicates in the batch and cards without exactly two standout tracks from the verified
tracklist; a digest saves whole or not at all (`src/music/digest.py`). The `music_*` tools exist only
when music is on and the Discogs token is set. Don't add a path that saves a card without the gate. The Discogs token lives in `vault-settings/music_keys.json`; `vault-music/` is as private
as the settings and ledger folders, so keep it out of anything a bot can read or write.

## Sonos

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

## Wi-Fi speakers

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

## Reading replies aloud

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

## Speech on the phone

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
