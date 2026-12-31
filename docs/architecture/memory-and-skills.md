# Dreaming & SkillTuner

![Dreaming & SkillTuner diagram](diagrams/memory-and-skills.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/memory-and-skills.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## Dreaming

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
- **Production status.** Dreaming has been running in production with real models and desktop idle reporting in daily
  use. The automated test suite remains offline and uses a fake provider.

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

## SkillTuner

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
- **Production status.** SkillTuner has been running in production with real models, the decider, and live external
  sources (CaseMark and GitHub repositories). The automated test suite remains offline (`FakeCaseMark`, `FakeGitHub`,
  fake provider/scorer), and the React components themselves do not have component unit tests.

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

## PromptTuner

While ZenBot dreams (or on demand via **Check now**), PromptTuner reviews quiet one-to-one bot conversations and
proposes concise, approval-gated additions to a bot's instructions (`src/prompttuner/`, bot prompt
`bot-prompts/prompt-tuner.md`). No bot prompt is ever modified until the owner explicitly reviews and approves a
suggestion in Settings > Memory > Prompt refinements.

- **The bot flag.** `tunes_prompts: true` is set only in `bot-prompts/prompt-tuner.md` (`BotPrompt.tunes_prompts`,
  `Bot.tunes_prompts`). `bot_prompts.parse` refuses combining it with `studio`, `places`, `closed`, `narrates`,
  `tunes_skills`, `skills`, `mcps`, or `always_skills`. `Bot.asked_directly` (`narrates or tunes_skills or
  tunes_prompts`) prevents it from taking tasks (409), joining rooms, running routines, or being offered skills
  (including in SkillTuner's `offeredBots` UI filter). It appears on the Bots page so the owner can assign it a model
  of its own; otherwise it uses the dreaming model without `response_format` (never the chat model).
- **Where things live.**
  - Switch: `vault-settings/prompttuner.json` (`PromptTunerSettings`: `enabled`, default `false`).
  - State: `<vault>-ledger/prompttuner.json` (`PromptTunerState`, tmp-then-replace; damaged files move to `.bad`):
    per-conversation read marks and failed-try counts (`attempts`), daily batch/suggestion counts, daily pause date,
    last pass timestamp/error, and
    `known` fingerprints (`sha256(bot_id + normalized addition)`) marked `suggested`, `approved`, or `rejected` so
    rejected or already-applied tweaks are never re-proposed.
  - Suggestions: `<vault>-prompttuner/<id>.json` (`PromptSuggestionStore`, `vault_settings.prompt_tuner_dir`, listed
    in `allowed_folders.private_folders` so no bot can read or forge suggestions). At most 20 pending (`PENDING_MAX`).
- **When and how it runs.** Runs as a third job in `Dreamer.dream()` (after fact extraction and SkillTuner on
  automatic passes when not interrupted and not systemic), or on demand via `POST /prompttuner/run` (`Dreamer.start_prompt_tuner()`).
  Requires both `Dreamer.ready()` and `PromptTuner.ready()`. Reads quiet (`QUIET_S`) one-to-one bot conversations
  (`conv.kind == "bot"`, skipping `asked_directly` bots), using only `Exchange.user` (filtered through `_tuner_clean`)
  plus the target bot's current instructions (also checked through `_tuner_clean` and omitted if refused) and high-level
  failure/cut-short counts. Caps: `BATCHES_PER_PASS = 3`, `BATCHES_PER_DAY = 3`, `SUGGESTIONS_PER_DAY = 3`,
  `MAX_PER_BATCH = 2`. Rechecks `may_go()` immediately after the guarded model call before queuing proposals, checks
  existing pending fingerprints on restart, and only advances the conversation mark on malformed JSON (`ValueError`),
  leaving transient model timeouts/errors unadvanced for retry.
- **Deterministic approval.** Suggestions store `title` (<=100 chars), `reason` (<=300 chars), and `addition` (<=1000
  chars). Approving (`POST /prompttuner/suggestions/{id}/approve`, with optional owner edit to `addition`) appends the
  addition deterministically (`append_addition`, idempotent so retries never duplicate it) without deleting existing
  instructions, persists the bot to `<vault>-bots/<bot_id>.md` (rolling back `bot.instructions` if persistence fails),
  deletes the pending suggestion, and records the fingerprint as `approved`. Shipped `bot-prompts/` stays read-only.
- **Routes & GUI.** `src/prompttuner/routes.py` under `/prompttuner` (`GET /status`, `PUT /settings`, `POST /run`,
  `GET /suggestions`, `POST /suggestions/{id}/approve`, `POST /suggestions/{id}/reject`; every POST takes a required
  JSON body). `PromptTunerSection.jsx` + `prompttuner.js` render under Settings > Memory > Prompt refinements with
  `createLatest()` polling guards, editable proposed additions, Current vs. After approval previews, and Approve/Reject
  controls. Ledger entries use `Kind.prompttuner` with IDs/counts only (never message or prompt text).
- **Server suggestions.** A second card kind proposes adding an MCP server to a bot's `mcps`, with a drafted,
  owner-editable instruction for using it. Approving adds the server and appends the instruction in one save.
  - *`routed_mcps` on the session `start` entry* (`loop.py` `routed_mcps(bot, route)`): the servers the router added
    beyond the bot's own `mcps`, in route order. It is `null` (distinct from `[]`) when the route made no decision about
    servers (`allowed_tool_groups` returns `None`: no scorer or no `mcp` band) and `[]` for a closed bot. Evidence
    ignores `null` sessions; a start entry without the field (older sessions) is not read at all.
  - *Eligibility* (`PromptTuner.eligible_servers`): the bot is not `asked_directly` and not `closed`; the server is in
    the catalog (`servers()`), not `own_only`, and not already in the bot's `mcps`.
  - *Evidence pass* (`src/prompttuner/evidence.py`, pure counting; `tuner.py` `_evidence_pass`): runs at the start of
    every `tune()` pass, before the conversation loop and outside the prompt-card gates (no unread conversations, spent
    `BATCHES_PER_DAY`/`SUGGESTIONS_PER_DAY` or a full prompt queue do not stop it). It reads the ledger from the last
    `EVIDENCE_DAYS = 30` days (`read_window`, off the event loop via `asyncio.to_thread`). Per bot and server,
    `offered` is the sessions whose `routed_mcps` include it and `used` those with at least one `ok` `tool_call` whose
    recorded `group` is that server
    (entries from before `group` was recorded fall back to `group_of(tool)`). A candidate needs `used >= EVIDENCE_MIN_USED` (5) and `used / offered >=
    EVIDENCE_MIN_SHARE` (0.5), most-used first. The reason is deterministic (`evidence_reason`: "Routed into N of
    {bot}'s tasks in the last 30 days; used in M."). One model call per candidate drafts `{"addition": ...}` from only
    the bot's name, role and current instructions (through `_tuner_clean`) and the server's name, `use` line and tool
    names (`_build_server_prompt`), never conversation text. An unparseable or filtered draft still queues the card with
    an empty instruction.
  - *Judgement* (inside the conversation batches): `_build_user_prompt` appends `SERVERS_HEADING` and the eligible
    servers the bot lacked in the slice (`_lacked`): servers in no `routed_mcps` of the slice's exchanges
    (`Exchange.session_id`), dropped when any session's route was `null` (it was offered everything), kept when a
    session has no start entry (unknown), and left out when already pending or known. The bot prompt may then return
    `{"title", "reason", "addition", "mcp"}`; `clean_suggestions(..., servers=)` keeps an `mcp` only when it was
    listed (empty `addition` allowed), so an unknown name is dropped. The judgement card's reason and instruction are
    checked through `_tuner_clean` (a filtered instruction becomes empty; a filtered reason skips the card).
  - *Cards and caps.* `PromptSuggestion.mcp` (empty for a prompt card) and `source` (`evidence` | `judgement`); old
    pending files without them load as prompt cards. `server_fingerprint(bot_id, server)` hashes
    `bot_id\0server\0casefold(server)`, independent of the instruction text, so a rejection sticks. Server cards have
    their own caps: `SERVER_SUGGESTIONS_PER_DAY = 2` (`PromptTunerState.server_suggestions_by_day`) and
    `SERVER_PENDING_MAX = 5` (`PromptSuggestionStore.count("server")`), separate from the prompt caps
    (`SUGGESTIONS_PER_DAY`, `PENDING_MAX`). Evidence drafting does not use `BATCHES_PER_DAY`. Judgement lists no servers (and accepts none) while the server caps are full, and each listed `use` is cut to 200 characters.
  - *Errors.* A drafting timeout or request error ends the evidence pass with error `model` and counts against the
    day's server cards (so an undraftable candidate is not retried every idle tick); `unreachable`/provider errors
    pause the day like a batch error, and so does a store write failure, which ends the pass with `store`
    (`PAUSING_ERRORS` is `unreachable`, `model_provider`, `store`). After an
    evidence error or interruption the conversation loop is skipped for that pass.
  - *Waiting.* `waiting()` is the prompt count plus `evidence_waiting()`: candidates not yet known or pending while
    `_server_room` allows, 0 on a paused day and 0 while PromptTuner is disabled (no ledger scan). The ledger window is cached for `EVIDENCE_REFRESH_S = 900`
    (refreshed by every `tune()`), because the dream tick asks often.
  - *Approve.* Same route. For a server card it returns 409 when the bot is gone, `asked_directly` or now `closed`
    ("is no longer available to update") or when the server is no longer in the catalog or became `own_only` ("is no
    longer connected"). The edited `addition` may be empty or whitespace for a server card (adds the server only, prompt
    unchanged); the 422 stays for prompt cards. A server already in `mcps` is not added twice (only the instruction is
    appended). `mcps` and instructions persist together via `persist_bot`, both rolled back if it fails. The `approved`
    ledger event carries `server`. Reject is unchanged. Ledger events `server_suggested` carry `server` and `source`.
  - *Routes & GUI.* `GET /prompttuner/status` adds `pending_servers` and `waiting_servers` (= `evidence_waiting()`; `waiting` stays the total, the GUI shows
    `waiting - waiting_servers` quiet conversations and `waiting_servers` server suggestions ready) and is computed with `asyncio.to_thread`
    (`waiting()` can scan the ledger); `GET /suggestions` adds `mcp` and `source`, and `bot_exists` is false for a
    server card of a closed bot. The card shows `serverCardLine` ("Adds server: ...") and `serverSourceLine`, the same
    editable instruction box and preview, and an **Add server only** button (sends an empty `addition`);
    `PROMPT_TUNER_PRIVACY` also says usage counts from the activity log are read. `bot-prompts/prompt-tuner.md` documents
    the `mcp` field and the server-instruction drafting mode.
- **Packaging & tests.** `src/prompttuner` is shipped in `electron-builder.yml` `extraResources`. Tests:
  `tests/test_prompttuner.py`, `tests/test_prompttuner_evidence.py`, `tests/test_allowed_folders.py`, GUI `tests/gui/prompttuner.test.mjs` and
  `tests/gui/packaging.test.mjs`.
