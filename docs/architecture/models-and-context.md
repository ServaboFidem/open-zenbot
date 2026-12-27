# Models, Context & Stop Diagnosis

![Models, Context & Stop Diagnosis diagram](diagrams/models-and-context.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/models-and-context.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## Local decision models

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

## The summary model's context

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

## Retiring discontinued models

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

## When a task is stopped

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

## Token streaming, parallel tools & token-calibrated compaction

- **Provider SSE streaming.** `OpenRouterProvider.complete_stream()` streams assistant text deltas over SSE while
  accumulating tool calls and usage. `TaskLoop` publishes ephemeral token events on the session's live event stream so
  the GUI renders replies live as they arrive without writing partial tokens to the durable ledger. Providers without
  `complete_stream` fall back transparently to `complete()`. A stream that breaks is a provider failure, never an
  answer: an `error` chunk (mapped by its `code` as an HTTP status would be), a `finish_reason` of `error`, or a
  stream that closes with neither a `finish_reason` nor `[DONE]` raises, so the loop pauses and retries the step as it
  does for a failed non-streaming request. The GUI drops the partial text when the pause arrives.
- **Bounded parallel tool execution.** A turn's tool calls run in the model's order. A run of neighbouring
  approval-free calls goes concurrently under a bounded semaphore (results keep the order of the model's tool-call
  IDs). A call that may need approval or a guard (a skill's approval rule, `shell` when a shell write check is
  configured, `delegate` when a delegate check is configured) is a barrier: it runs alone where the model put it, after
  every call before it has finished and before any call after it starts, so a guarded `shell` write followed by a read
  never has the read run first. Calls inside one approval-free run are still concurrent with each other, in no promised
  order.
- **Provider-calibrated token compaction.** `src/context/compaction.py` tracks token budgets calibrated from the
  provider's reported `usage.prompt_tokens` (falling back to character-based estimates before the first usage report)
  so long tasks compact reliably before hitting the model's context ceiling. Tests: `tests/test_streaming_and_parallel.py`,
  `tests/test_compaction_budget.py`.

## Tool output compaction and recall

`src/harness/tool_output.py` replaces blind head-only slicing at `OUTPUT_CAP` with policy-based noise cleanup,
format-aware compaction, smart truncation, redacted spill-to-disk, and targeted recall (`read_tool_output`),
with zero external binaries.

- **Verbatim vs compactable tools.** Exact or pre-budgeted tools (`VERBATIM_GROUPS`: `files`, `music`, `discover`,
  `sonos`, `image`; `VERBATIM_TOOLS`: `delegate`, `attach_file`, `invite_to_room`, `learn_page`, `design_add_image`,
  `design_set_text`, `design_set_image`, `read_tool_output`) are returned byte-for-byte untouched when within
  `ZEN_TOOL_OUTPUT_CAP` (default `20000` chars) and get plain head+tail truncation when over. All other tools
  (`shell`, `hound`, `exa`, `browser`, `toolsmonk`, `museum`, `pexels`, `paddleocr`, and user-added remote MCPs)
  are compactable.
- **Noise cleanup and format compaction.** Compactable outputs get lossless cleanup (`clean_noise`: CRLF
  normalization, ANSI CSI/OSC/ESC stripping, progress-bar `\r` overwrite collapsing, trailing whitespace trimming,
  blank-line collapsing, and folding 4+ consecutive identical lines). Oversized compactable outputs — and `shell`
  outputs above 4,000 chars — also run format-aware compaction (`compact_format`): eliding lockfile hunks in unified
  diffs, stripping `<script>`/`<style>`/`<svg>`/comments from raw HTML, omitting large base64 data URIs, and
  recursively compacting large JSON objects/arrays/strings.
- **Smart truncation.** When output still exceeds `ZEN_TOOL_OUTPUT_CAP`, compactable tools keep head, middle
  error/traceback highlights with line numbers, and tail (preserving `[exit N]` and final errors). Verbatim tools
  keep head and tail with an omission marker.
- **Redacted spill storage and sweeping.** Full outputs that are truncated or lossily compacted are redacted through
  the ledger's `ExclusionFilter` before being written atomically (`<16-hex>.txt`, capped at 10 MB each) into
  `<vault>-ledger/tool-output/` — inside `vault-ledger/`, which is already in `allowed_folders.private_folders`.
  The lifespan's hourly sweep loop removes stale `.tmp` files, files older than 24 hours, and oldest entries past
  200 files or 100 MB total (skipping symlinks and non-regular files).
- **Recall (`read_tool_output`).** Registered by `ToolOutputStore.register()` in `Harness.__post_init__` (not in
  standalone `ToolRunner.__init__`, keeping bare runners minimal) with no `offered` predicate so prompt-cache tool
  lists stay stable and closed bots (`builtins=False`) never see it. Supports line ranges (`start_line`/`end_line`),
  `tail`, case-insensitive regex/literal `query`, `errors=true`, `json_path`, and clamped `max_chars` (500–20,000).
  `read_tool_output` validates 16-hex IDs, refuses symlinks/hard links, and never spills its own output.
- **Optional Tokrim (`tkr`) integration.** Registered as `tool_paths.TOKRIM` (Settings > Programs, `use_found=True`,
  key `tokrim`) and controlled by `ZEN_TOKRIM` (default `1`). When present and enabled, compactable outputs run
  through `run_tokrim_pipe()` (`[tkr_path, "pipe"]`, retrying once with `--log` for oversized `shell` output when
  auto mode does not shrink it) inside an isolated temporary working directory with a minimal secret-free env
  (`HOME`, `USERPROFILE`, `LOCALAPPDATA`, `APPDATA`, `XDG_*`, `TEMP`, `TMP`, and `TOKRIM_SPILL_DIR` all set to that
  temp dir, `NoDefaultCurrentDirectoryInExePath=1` on Windows). Any trailing `[tkr: ... | raw: ...]` footer is
  stripped so unreachable temp paths never leak to the bot; `ToolOutputStore` + `read_tool_output` remain the sole
  recall mechanism. Any failure, timeout, or non-reduction fails open to the built-in Python compactor. Non-closed
  bots also carry a `read_tool_output` hint in `Bot._tail()`. Offline tests keep `resolve_tokrim` inert via
  `tests/conftest.py` `_tokrim_inert` unless marked `@pytest.mark.real_tokrim`.
- **Tests:** `tests/test_tool_output.py`, `tests/test_tool_paths.py`.
