"""Testing an OpenAI-compatible model to learn what it can do, at the moment it is enabled.

Such a provider lists model ids only, so a model's capabilities are found by asking it: a chat reply
(and whether it reasons), an embedding, a forced tool call, a JSON-schema reply, an image and a decision
(three questions with a known answer, in the letter format of `letters.py`: a model passes when the server
returns the first token's probabilities, most of them sit on the option letters and every answer is right;
that shows it can be asked, not how well it judges), then the context a local model has (`measure_context`: the
loaded context its server reports, else one long request of filler whose refusal or answer tells it; a hosted
provider's model skips the step, and a failure there only fails the step). The last step, `typed`, asks the
same three questions on the server's own decision route (`POST /systemone`: typed questions in, typed answers
out), whether or not the model chats: LM Studio serves a model it lists as a decision model there and refuses it on chat, and does the
reverse for every other model, so the two decision steps find different models. A server without the route
refuses at once and the step fails. LM Studio, asked to chat with a decision model while a chat model is
loaded, answers with that other model (the reply's `model` names it; seen 2026-11-19): so when the typed step
passes and the chat reply named a different model, everything learned through chat is dropped (`_other_model`).
Its kind
comes from what it answers, never from its name: "embed" in an id says nothing reliable. A server often ignores
`tools` or `response_format` silently, so each test checks what came back, not just that the request
was accepted. A rate limit, a timeout, a server error or no connection ends the probe as `Unavailable`
with a plain reason: the model is not enabled, since a gap in what is known would mislead the decider."""

from __future__ import annotations

import asyncio
import contextlib
import json
import secrets
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from src.context.fit import CHARS_PER_TOKEN, parse_overrun

from . import letters
from .interface import ProviderError, ProviderUnavailable
from .models import ModelInfo
from .openrouter import OpenRouterHttp

TIMEOUT = 60.0
CONTEXT_TIMEOUT = 180.0  # the long request alone: a 65,536-token prefill on a modest local GPU can take minutes
TEST_TOKENS = 65_536  # the context step's long request, in tokens at CHARS_PER_TOKEN characters a token
ACCEPT_SHARE = 0.9  # an accepted long request counts only when the server read at least this share of it
# Short words, so most tokenisers read the filler at or under CHARS_PER_TOKEN characters a token: the request is at
# least TEST_TOKENS long, and a server that cuts it short is caught by ACCEPT_SHARE. Fixed text, never the owner's.
FILLER_SENTENCE = "It is a day. We go to it. "
FILLER = (FILLER_SENTENCE * (TEST_TOKENS * CHARS_PER_TOKEN // len(FILLER_SENTENCE) + 1))[:TEST_TOKENS * CHARS_PER_TOKEN]
REASONING_BUDGET = 2048  # max_tokens for the later tests once a model is seen to reason: thinking comes before the answer
CHAT_PATH = "/chat/completions"
EMBED_PATH = "/embeddings"
# A 1x1 red PNG.
RED_PIXEL = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/"
             "iZk9HQAAAABJRU5ErkJggg==")
WEATHER_TOOL = {"type": "function", "function": {
    "name": "get_weather", "description": "Get the current weather for a city.",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}
COLOR_SCHEMA = {"type": "json_schema", "json_schema": {"name": "color", "strict": True, "schema": {
    "type": "object", "properties": {"color": {"type": "string"}}, "required": ["color"], "additionalProperties": False}}}

Emit = Callable[[dict[str, Any]], None]
ReadLoaded = Callable[[str], Awaitable["int | None"]]


class Unavailable(Exception):
    """The provider could not answer right now; `reason` says why, in words for the user."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ProbeFailed(Exception):
    """The model refused the most basic request (a wrong id, a model that does not chat). `unusable`: the
    provider lists it but won't run it for this key (HTTP 404)."""

    def __init__(self, message: str, unusable: bool = False) -> None:
        super().__init__(message)
        self.unusable = unusable


# every model, whatever its name: what passes decides its kind
# `context` comes last: a server may go on reading its long request after the client gave up, and a step after it
# would then time out and end the whole test
STEPS = ["chat", "embeddings", "tools", "structured", "image", "decision", "typed", "context"]
CHAT_ONLY = {"tools", "structured", "image", "context", "decision"}  # skipped when the model doesn't chat
# (state, question, options, the index of the right one)
DECISIONS = [
    ("The sky was clear and the sun shone all day.", "Did it rain that day?", ["yes", "no"], 1),
    ("Maria paid the invoice on Monday.", "Has the invoice been paid?", ["yes", "no"], 0),
    ("The home team won the match three goals to nil.", "What is this text about?", ["cooking", "sport", "weather"], 1),
]


def reason_for(e: ProviderUnavailable) -> str:
    cause = getattr(e, "cause", "network")
    if cause == "rate_limit":
        return "the provider is rate limiting requests"
    if cause == "server":
        return f"the provider had a server error ({getattr(e, 'status', None) or 'unknown'})"
    if cause == "timeout":
        return f"the model took longer than {TIMEOUT:.0f} seconds to answer"
    return "the provider could not be reached"


def _message(data: dict[str, Any]) -> dict[str, Any]:
    try:
        m = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return {}
    return m if isinstance(m, dict) else {}


def _content(m: dict[str, Any]) -> str:
    c = m.get("content")
    return c if isinstance(c, str) else ""


def _chat(model_id: str, content: Any, max_tokens: int = 64, **extra: Any) -> dict[str, Any]:
    return {"model": model_id, "messages": [{"role": "user", "content": content}], "max_tokens": max_tokens, **extra}


class _Refused:
    """The provider turned a request down (a 4xx). NIM answers a plain `404 page not found` when the model
    doesn't serve that kind of request (a no for this test) and a problem+json 404 "Not found for account"
    when the key can't run the model at all; OpenAI and vLLM say "does not exist" for the latter."""

    def __init__(self, e: ProviderError) -> None:
        self.status = getattr(e, "status", None)
        self.message = str(e).removeprefix("model probe ")

    @property
    def unusable(self) -> bool:
        text = self.message.lower()
        return self.status == 404 and ("not found for account" in text or "does not exist" in text)

    def why(self, model_id: str) -> str:
        return f"{model_id} is listed by the provider but isn't available to this key ({self.message})"


async def _post(http: OpenRouterHttp, path: str, payload: dict[str, Any]) -> dict[str, Any] | _Refused:
    """The reply, or `_Refused` when the provider turned the request down; Unavailable when it could not answer.
    A model the key can't run ends the probe at once."""
    try:
        return await http.post_json(path, payload, what="model probe")
    except ProviderUnavailable as e:
        raise Unavailable(reason_for(e)) from None
    except ProviderError as e:
        refused = _Refused(e)
        if refused.unusable:
            raise ProbeFailed(refused.why(str(payload.get("model"))), unusable=True) from None
        return refused


def _reply(data: dict[str, Any] | _Refused) -> dict[str, Any]:
    return {} if isinstance(data, _Refused) else data


async def _embeds(http: OpenRouterHttp, model_id: str) -> tuple[bool, list[str], _Refused | None]:
    """Whether the model returns an embedding, the parameters that took, and the refusal if it didn't.
    NIM's asymmetric models refuse a request without `input_type`, so it is retried with one."""
    data = await _post(http, EMBED_PATH, {"model": model_id, "input": ["ok"]})
    params: list[str] = []
    if isinstance(data, _Refused) and "input_type" in data.message:
        data = await _post(http, EMBED_PATH, {"model": model_id, "input": ["ok"], "input_type": "query"})
        params = ["input_type"]
    if isinstance(data, _Refused):
        return False, [], data
    rows = data.get("data")
    ok = isinstance(rows, list) and bool(rows) and isinstance(rows[0], dict) and bool(rows[0].get("embedding"))
    return ok, params if ok else [], None


async def measure_context(http: OpenRouterHttp, model_id: str,
                          read_loaded: ReadLoaded | None) -> tuple[int | None, str | None, str]:
    """The model's context in tokens, where it came from (`CONTEXT_SOURCES`) and the step's detail. The loaded
    context the server reports when `read_loaded` gives one; else one request of `TEST_TOKENS` tokens of filler
    and one token of answer: a length refusal names the server's context, an answer that read at least
    `ACCEPT_SHARE` of it shows at least that much, unless another model answered it. Never raises (but a cancel): a timeout, an error or an answer
    that says nothing only gives `(None, None, "unknown")`. `http` sends the long request; give it a long timeout."""
    if read_loaded is not None:
        try:
            n = await read_loaded(model_id)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a reader that fails knows nothing
            n = None
        if isinstance(n, int) and not isinstance(n, bool) and n > 0:
            return n, "loaded", f"loaded at {n:,} tokens"
    try:
        data = await http.post_json(CHAT_PATH, _chat(model_id, FILLER, 1), what="model probe")
    except ProviderError as e:  # ProviderUnavailable too: a slow or failing server fails this step only
        o = parse_overrun(str(e))
        if o is not None and o.n_ctx and o.n_ctx > 0:
            return o.n_ctx, "refused", f"refused at {o.n_ctx:,} tokens"
        return None, None, "unknown"
    if _other_model(model_id, data.get("model")):
        return None, None, "unknown"  # another model answered (LM Studio's chat model for a model it will not chat with)
    usage = data.get("usage")
    read = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    if isinstance(read, int) and not isinstance(read, bool) and read >= ACCEPT_SHARE * TEST_TOKENS:
        return read, "at_least", f"at least {read:,} tokens"
    return None, None, "unknown"


async def run_probe(http: OpenRouterHttp, model: ModelInfo, emit: Emit, *, read_loaded: ReadLoaded | None = None,
                    context_http: OpenRouterHttp | None = None) -> ModelInfo:
    """Run every test in `STEPS` order, emitting each step's progress; the model with what was found.
    Its kind comes from what passed (chat: text; embeddings: embedding), never from its name.
    `http` should be built with `timeout=TIMEOUT` against the provider's base URL. `read_loaded` reads the
    context a local server has the model loaded with; None (a hosted provider) skips the context step.
    `context_http` sends the context step's long request (default `http`): build it with `CONTEXT_TIMEOUT`."""
    found = replace(model, guessed=False, probed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    params: list[str] = []
    inputs = ["text"]
    budget = {"tools": 128, "structured": 128, "image": 64}  # raised for a reasoning model, after the chat test
    chats = embeds = decides = typed = False
    answered_by: Any = None  # the `model` the chat reply named
    refusal: _Refused | None = None

    def step(name: str, status: str, detail: str | None = None) -> None:
        emit({"kind": "step", "step": name, "status": status, **({"detail": detail} if detail else {})})

    for name in STEPS:
        if name in CHAT_ONLY and not chats:
            if embeds:
                step(name, "skip")
            continue  # neither chat nor embeddings: only the typed decision route is left to try
        if name == "context" and read_loaded is None:
            step(name, "skip")  # a hosted provider's model: its context is the listing's
            continue
        step(name, "running")
        if name == "chat":
            data = await _post(http, CHAT_PATH, _chat(model.id, "Reply with the word ok."))
            m = _message(_reply(data))
            chats = bool(m)
            answered_by = _reply(data).get("model")
            refusal = data if isinstance(data, _Refused) else None
            if chats:
                reasoning = bool(m.get("reasoning_content") or m.get("reasoning")) or "<think>" in _content(m)
                if reasoning:
                    params.append("reasoning")
                    budget = dict.fromkeys(budget, REASONING_BUDGET)
                found = replace(found, reasoning=reasoning)
                step(name, "pass", "reasons" if reasoning else "no reasoning")
            else:
                step(name, "fail")
        elif name == "embeddings":
            embeds, extra, refused = await _embeds(http, model.id)
            params += extra
            refusal = refusal or refused
            step(name, "pass" if embeds else "fail")
        elif name == "tools":
            ok = await _calls_tools(http, model.id, budget["tools"])
            if ok:
                params.append("tools")
            step(name, "pass" if ok else "fail")
        elif name == "structured":
            data = await _post(http, CHAT_PATH, _chat(model.id, "Name a colour.", budget["structured"], response_format=COLOR_SCHEMA))
            ok = _is_color_json(_content(_message(_reply(data))))
            if ok:
                params += ["structured_outputs", "response_format"]
            step(name, "pass" if ok else "fail")
        elif name == "image":
            data = await _post(http, CHAT_PATH, _chat(model.id, [
                {"type": "text", "text": "What colour is this image? One word."},
                {"type": "image_url", "image_url": {"url": RED_PIXEL}}], budget["image"]))
            ok = bool(_content(_message(_reply(data))).strip())
            if ok:
                inputs.append("image")
            step(name, "pass" if ok else "fail")
        elif name == "context":
            ctx, source, detail = await measure_context(context_http or http, model.id, read_loaded)
            if ctx is not None:
                found = replace(found, context_length=ctx, context_source=source)
            step(name, "pass" if ctx is not None else "fail", detail)
        elif name == "decision":
            decides, why = await _decides(http, model.id)
            if decides:
                params.append("letter_decisions")
            step(name, "pass" if decides else "fail", why)
        elif name == "typed":
            typed, why = await _decides_typed(http, model.id, alone=not (chats or embeds))
            if typed:
                params.append("typed_decisions")
            step(name, "pass" if typed else "fail", why)
    if typed and chats and _other_model(model.id, answered_by):
        # the chat answers came from another model the server had loaded: nothing they showed is this model's
        step("chat", "fail", f"another model answered: {str(answered_by)[:80]}")
        for name in ("tools", "structured", "image", "context", "decision"):
            step(name, "skip")
        found = replace(found, context_length=model.context_length, context_source=model.context_source)
        chats = decides = False
        params = [p for p in params if p in ("input_type", "typed_decisions")]
        inputs = ["text"]
    if not (chats or embeds or typed):
        why = f" ({refusal.message})" if refusal else ""
        raise ProbeFailed(f"{model.id} answered neither a chat, an embeddings nor a decision request{why}")
    decides = decides or typed
    kinds = (["text"] if chats else []) + (["embedding"] if embeds else []) + (["decision"] if decides else [])
    outputs = (["text"] if chats else []) + (["embeddings"] if embeds else []) + (["decisions"] if decides else [])
    return replace(found, kinds=kinds, output_modalities=outputs, input_modalities=inputs, supported_parameters=params,
                   reasoning=found.reasoning if chats else None)


async def _decides(http: OpenRouterHttp, model_id: str) -> tuple[bool, str | None]:
    """Whether the model answers a decision with one option letter whose probabilities the server returns, and
    gets three easy ones right; with why not."""
    for state, question, options, right in DECISIONS:
        got = letters.read(_reply(await _post(http, CHAT_PATH, letters.payload(model_id, letters.prompt(state, question, options)))), len(options))
        if got is None:
            return False, "no token probabilities"
        probs, mass = got
        if mass < letters.MIN_MASS:
            return False, "does not answer with an option letter"
        if max(range(len(probs)), key=probs.__getitem__) != right:
            return False, "a wrong answer"
    return True, None


def _other_model(asked: str, answered: Any) -> bool:
    """Whether a reply's `model` names a different model than the one asked for. A longer or shorter form of the
    same id (a publisher in front, a tag or a dated version behind) is the same model; an id that merely holds
    the other's characters (`model-1` in `model-10`, `gpt-4` in `gpt-4.1`) is not."""
    if not isinstance(answered, str) or not answered.strip():
        return False
    short, long = sorted((asked.casefold().strip(), answered.casefold().strip()), key=len)
    at = long.find(short)
    while at >= 0:
        before, after = long[:at][-1:], long[at + len(short):][:1]
        if not (before.isalnum() or before == ".") and not (after.isalnum() or after == "."):
            return False
        at = long.find(short, at + 1)
    return True


async def _decides_typed(http: OpenRouterHttp, model_id: str, *, alone: bool) -> tuple[bool, str | None]:
    """Whether the server answers typed decisions for this model on `/systemone` and gets the three right; with
    why not. One question a request, one after another (see `systemone.py`). A server that cannot answer just
    now fails the step rather than the whole test, unless this route is all the model has (`alone`)."""
    from src.decider.adapters import systemone  # here, not at the top: the decider imports this package
    from src.decider.interface import ChoiceQuestion, DecisionRefused, NoulQuestion

    for state, question, options, right in DECISIONS:
        yes_no = options == ["yes", "no"]
        q = NoulQuestion(question) if yes_no else ChoiceQuestion(question, {o: o for o in options})
        try:
            answer = systemone.read(await http.post_json(systemone.PATH, systemone.payload(model_id, state, "q", q), what="model probe"), "q", q)
            picked = (0 if answer.noul >= 0.5 else 1) if yes_no else options.index(answer.choice)
        except ProviderUnavailable as e:
            if alone:
                raise Unavailable(reason_for(e)) from None
            return False, "the server could not answer"
        except ProviderError as e:
            status = getattr(e, "status", None)
            return False, None if status else "an answer that could not be read"  # a status: the route is not served
        except (AttributeError, ValueError, DecisionRefused):
            return False, "an answer that could not be read"
        if picked != right:
            return False, "a wrong answer"
    return True, None


async def _calls_tools(http: OpenRouterHttp, model_id: str, max_tokens: int) -> bool:
    """Whether the model calls the weather tool when made to. The named form of `tool_choice` comes first; a
    server that refuses it (LM Studio and llama.cpp accept only none, auto or required) is asked again with
    `required`, since the refusal is about the request's shape, not the model."""
    ask = "What is the weather in Paris? Use the tool."
    data = await _post(http, CHAT_PATH, _chat(model_id, ask, max_tokens, tools=[WEATHER_TOOL],
                                              tool_choice={"type": "function", "function": {"name": "get_weather"}}))
    if isinstance(data, _Refused):
        data = await _post(http, CHAT_PATH, _chat(model_id, ask, max_tokens, tools=[WEATHER_TOOL], tool_choice="required"))
    return _called_weather(_message(_reply(data)))


def _called_weather(m: dict[str, Any]) -> bool:
    for call in m.get("tool_calls") or []:
        fn = (call or {}).get("function") or {}
        if fn.get("name") == "get_weather":
            try:
                return isinstance(json.loads(fn.get("arguments") or ""), dict)
            except (TypeError, ValueError):
                return False
    return False


def _is_color_json(text: str) -> bool:
    try:
        v = json.loads(text.strip())
    except ValueError:
        return False
    return isinstance(v, dict) and isinstance(v.get("color"), str)


# -- jobs: one probe at a time, followed over SSE ------------------------------


class ProbeJob:
    def __init__(self, id: str, provider_id: str, model: ModelInfo) -> None:
        self.id = id
        self.provider_id = provider_id
        self.model = model
        self.steps = list(STEPS)
        self.state = "running"  # then done | failed | unavailable | stopped
        self.events: list[dict[str, Any]] = []


class ProbeJobs:
    """Runs one probe at a time on the event loop. `on_done(model)` enables the probed model and returns
    the provider's updated view, which the `end` event carries. Shaped like the folder importer."""

    def __init__(self, transport: Any = None) -> None:
        self.transport = transport  # tests pass an httpx.MockTransport
        self.jobs: dict[str, ProbeJob] = {}
        self._tasks: dict[str, Any] = {}
        self._subscribers: dict[str, list[Any]] = {}

    def running(self) -> ProbeJob | None:
        return next((j for j in self.jobs.values() if j.state == "running"), None)

    def get(self, job_id: str) -> ProbeJob | None:
        return self.jobs.get(job_id)

    def start(self, provider_id: str, base_url: str, key: Any, model: ModelInfo,
              on_done: Callable[[ModelInfo], dict[str, Any]],
              on_unusable: Callable[[str], dict[str, Any]] | None = None, read_loaded: ReadLoaded | None = None,
              on_end: Callable[[], Awaitable[Any]] | None = None) -> ProbeJob:
        """`read_loaded` (a local provider's) runs the context step; `on_end` is awaited when the job ends, to
        close what the reader holds. Raises RuntimeError while another model is being tested."""
        if self.running() is not None:
            raise RuntimeError("a model is already being tested")
        job = ProbeJob(secrets.token_urlsafe(6), provider_id, model)
        self.jobs[job.id] = job
        http = OpenRouterHttp(key, base_url=base_url, timeout=TIMEOUT, transport=self.transport)
        long = (OpenRouterHttp(key, base_url=base_url, timeout=CONTEXT_TIMEOUT, transport=self.transport)
                if read_loaded is not None else None)
        self._tasks[job.id] = asyncio.get_running_loop().create_task(
            self._run(job, http, on_done, on_unusable, read_loaded=read_loaded, context_http=long, on_end=on_end))
        return job

    def stop(self, job_id: str) -> ProbeJob:
        job = self.jobs[job_id]
        task = self._tasks.get(job_id)
        if job.state == "running" and task is not None:
            task.cancel()
        return job

    def subscribe(self, job_id: str) -> Any:
        job = self.jobs[job_id]
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        for e in job.events:
            q.put_nowait(e)
        if job.state == "running":
            self._subscribers.setdefault(job_id, []).append(q)
        return q

    def unsubscribe(self, job_id: str, q: Any) -> None:
        subs = self._subscribers.get(job_id, [])
        if q in subs:
            subs.remove(q)

    def _emit(self, job: ProbeJob, event: dict[str, Any]) -> None:
        job.events.append(event)
        for q in list(self._subscribers.get(job.id, [])):
            q.put_nowait(event)

    async def _run(self, job: ProbeJob, http: OpenRouterHttp, on_done: Callable[[ModelInfo], dict[str, Any]],
                   on_unusable: Callable[[str], dict[str, Any]] | None, *, read_loaded: ReadLoaded | None = None,
                   context_http: OpenRouterHttp | None = None, on_end: Callable[[], Awaitable[Any]] | None = None) -> None:
        end: dict[str, Any] = {"kind": "end"}
        try:
            probed = await run_probe(http, job.model, lambda e: self._emit(job, e), read_loaded=read_loaded,
                                     context_http=context_http)
            end.update(status="done", provider=on_done(probed))
        except asyncio.CancelledError:
            end["status"] = "stopped"
        except Unavailable as e:
            end.update(status="unavailable", reason=e.reason)
        except ProbeFailed as e:
            end.update(status="failed", error=str(e))
            if e.unusable and on_unusable is not None:
                end.update(unusable=True, provider=on_unusable(job.model.id))
        except Exception as e:  # noqa: BLE001 - whatever happens, the job ends and the next probe can start
            end.update(status="failed", error=f"{type(e).__name__}: {e}"[:300])
        finally:
            await http.aclose()
            if context_http is not None:
                await context_http.aclose()
            if on_end is not None:
                with contextlib.suppress(Exception):
                    await on_end()
            job.state = end.get("status") or "failed"
            self._emit(job, end)
            self._subscribers.pop(job.id, None)
            self._tasks.pop(job.id, None)
