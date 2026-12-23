"""OpenRouter provider adapter.

Two things live here. `OpenRouterHttp` is the one authenticated HTTP
client for openrouter.ai, with error mapping; the chat provider below
and the decisions scorer in `src/decider/adapters/` both use it, so no
module outside `src/providers/` touches an HTTP library.

`OpenRouterProvider` is the chat-completions provider, OpenAI-compatible,
at /api/v1/chat/completions. The only provider on day one. Registers as
kind "openrouter".

The key comes from a secret ref (default ``env:OPENROUTER_API_KEY``) and
is held as a `Secret`. The resolved value is registered with the shared
exclusion filter so the ledger redacts it if it ever appears in text.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import ssl
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import replace
from typing import Any

import httpx

from src.memory.exclusion import exclusion

from . import registry
from . import tracing
from .interface import (
    CANT_SEE,
    IMAGES_REFUSED,
    Completion,
    Message,
    Provider,
    ProviderAuthError,
    ProviderError,
    ProviderUnavailable,
    ToolCall,
    ToolSpec,
    Usage,
)
from .secrets import Secret, resolve_secret

KIND = "openrouter"
BASE_URL = "https://openrouter.ai/api"
CHAT_PATH = "/v1/chat/completions"
AUTH_PATH = "/v1/auth/key"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"
DEFAULT_KEY_REF = "env:OPENROUTER_API_KEY"
APP_HEADERS = {"HTTP-Referer": "https://github.com/zen-agents", "X-Title": "zen-agents"}


class OpenRouterHttp:
    """Authenticated client for openrouter.ai. Maps HTTP failures onto the
    provider error hierarchy so every caller pauses the same way."""

    def __init__(
        self,
        key: Secret | None,
        *,
        base_url: str = BASE_URL,
        timeout: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key = key  # None: no Authorization header, for public endpoints such as a model list
        self.base_url = base_url.rstrip("/")
        auth = {"Authorization": f"Bearer {key.reveal()}"} if key is not None else {}
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout,
            headers={**auth, **APP_HEADERS},
            transport=transport,
        )
        if key is not None:
            exclusion.register_secret_value(key.reveal())

    @classmethod
    def from_env(cls, *, key_ref: str = DEFAULT_KEY_REF, **kwargs: Any) -> "OpenRouterHttp":
        return cls(resolve_secret(key_ref), **kwargs)

    def __repr__(self) -> str:
        return f"OpenRouterHttp(base_url={self.base_url!r}, key=Secret(***))"

    async def post_json(self, path: str, payload: dict[str, Any], *, what: str = "openrouter") -> dict[str, Any]:
        return await self._send("POST", path, what, json=payload)

    async def get_json(self, path: str, params: dict[str, str] | None = None, *, what: str = "openrouter") -> dict[str, Any]:
        return await self._send("GET", path, what, params=params)

    async def post_bytes(self, path: str, payload: dict[str, Any], *, what: str = "openrouter") -> bytes:
        """A POST whose answer is raw bytes (audio), with the same failure mapping as the JSON calls."""
        r = await self._request("POST", path, what, json=payload)
        if r.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "application/json":
            raise ProviderError(f"{what} returned no audio: a JSON body")  # an error answered with 200
        return r.content

    async def post_sse(self, path: str, payload: dict[str, Any], *, what: str = "openrouter") -> AsyncIterator[dict[str, Any]]:
        """Stream an SSE JSON response (`data: {...}` lines ending in `data: [DONE]`), with the same failure
        mapping as `_request`. If a server ignores `stream: true` and replies with `application/json`, yield
        a single synthetic SSE-compatible payload marked with `\"_non_stream\": True`. The closing `[DONE]` is
        yielded as `{\"_done\": True}`, so a reader can tell a finished stream from one that was cut off."""
        try:
            async with self._client.stream("POST", path, json=payload) as r:
                if r.status_code >= 400:
                    await r.aread()
                    self._raise_for_status(r, what)
                ctype = r.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if ctype == "application/json":
                    await r.aread()
                    try:
                        data = r.json()
                    except ValueError:
                        raise ProviderError(f"{what} returned non-JSON") from None
                    if not isinstance(data, dict):
                        raise ProviderError(f"{what} returned a non-object body")
                    yield {"_non_stream": True, **data}
                    return
                async for line in r.aiter_lines():
                    line = line.strip()
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    body = line[5:].strip()
                    if body == "[DONE]":
                        yield {"_done": True}  # the stream reached its end: a reader can tell it from a cut-off one
                        return
                    try:
                        chunk = json.loads(body)
                    except ValueError:
                        continue
                    if isinstance(chunk, dict):
                        yield chunk
        except httpx.TimeoutException as e:
            raise ProviderUnavailable(f"{what} unreachable: {type(e).__name__}", cause="timeout") from None
        except (httpx.ConnectError, httpx.NetworkError, ssl.SSLError) as e:
            raise ProviderUnavailable(f"{what} unreachable: {type(e).__name__}", cause="network") from None
        except httpx.HTTPError as e:
            raise ProviderError(f"{what} request failed: {type(e).__name__}") from None

    @staticmethod
    def _raise_for_status(r: httpx.Response, what: str) -> None:
        if r.status_code in (401, 403):
            raise ProviderAuthError(f"{what} rejected the key (HTTP {r.status_code})")
        if r.status_code == 402:
            raise ProviderAuthError(f"{what} reports insufficient credits (HTTP 402)")
        if r.status_code == 429 or r.status_code >= 500:
            raise ProviderUnavailable(f"{what} HTTP {r.status_code}", cause="rate_limit" if r.status_code == 429 else "server",
                                      status=r.status_code)
        if r.status_code >= 400:
            raise ProviderError(f"{what} HTTP {r.status_code}: {_safe_error(r)}", status=r.status_code)

    async def _send(self, method: str, path: str, what: str, **kwargs: Any) -> dict[str, Any]:
        r = await self._request(method, path, what, **kwargs)
        try:
            data = r.json()
        except ValueError:
            raise ProviderError(f"{what} returned non-JSON") from None
        if not isinstance(data, dict):
            raise ProviderError(f"{what} returned a non-object body")
        return data

    async def _request(self, method: str, path: str, what: str, **kwargs: Any) -> httpx.Response:
        try:
            r = await self._client.request(method, path, **kwargs)
        except httpx.TimeoutException as e:
            raise ProviderUnavailable(f"{what} unreachable: {type(e).__name__}", cause="timeout") from None
        except (httpx.ConnectError, httpx.NetworkError, ssl.SSLError) as e:
            # a TLS failure mid-read (SSLV3_ALERT_BAD_RECORD_MAC, say) reaches here as a raw ssl.SSLError: anyio
            # re-raises it as it is and httpcore and httpx pass it on unmapped. The connection broke: a network loss
            raise ProviderUnavailable(f"{what} unreachable: {type(e).__name__}", cause="network") from None
        except httpx.HTTPError as e:
            raise ProviderError(f"{what} request failed: {type(e).__name__}") from None
        if r.status_code in (401, 403):
            raise ProviderAuthError(f"{what} rejected the key (HTTP {r.status_code})")
        if r.status_code == 402:
            raise ProviderAuthError(f"{what} reports insufficient credits (HTTP 402)")
        if r.status_code == 429 or r.status_code >= 500:
            raise ProviderUnavailable(f"{what} HTTP {r.status_code}", cause="rate_limit" if r.status_code == 429 else "server",
                                      status=r.status_code)
        if r.status_code >= 400:
            raise ProviderError(f"{what} HTTP {r.status_code}: {_safe_error(r)}", status=r.status_code)
        return r

    async def probe(self, path: str = AUTH_PATH) -> bool:
        try:
            r = await self._client.get(path, timeout=10.0)
        except (httpx.HTTPError, ssl.SSLError):  # a raw TLS failure too (see _request)
            return False
        return r.status_code == 200

    async def check_key(self, path: str = AUTH_PATH) -> None:
        """Ask OpenRouter whether it accepts this key. Unlike `probe`, it tells a refusal from a failure: 200
        returns; 401 or 403 raises ProviderAuthError; a network error, a timeout or any other status raises
        ProviderUnavailable. No error text carries the key."""
        try:
            r = await self._client.get(path, timeout=10.0)
        except httpx.TimeoutException as e:
            raise ProviderUnavailable(f"openrouter key check unreachable: {type(e).__name__}", cause="timeout") from None
        except (httpx.HTTPError, ssl.SSLError) as e:  # a raw TLS failure too (see _request)
            raise ProviderUnavailable(f"openrouter key check unreachable: {type(e).__name__}", cause="network") from None
        if r.status_code in (401, 403):
            raise ProviderAuthError(f"openrouter key check rejected the key (HTTP {r.status_code})")
        if r.status_code != 200:
            raise ProviderUnavailable(f"openrouter key check HTTP {r.status_code}", cause="server", status=r.status_code)

    async def aclose(self) -> None:
        await self._client.aclose()


def _safe_error(r: httpx.Response) -> str:
    """Error text from the body, bounded, never echoing request headers."""
    try:
        body = r.json()
        if not isinstance(body, dict):
            return ""
        err = body.get("error")
        msg = err.get("message") if isinstance(err, dict) else err
        # NVIDIA NIM's gateway puts the reason in `detail` (problem+json); its model servers, like vLLM's,
        # in a top-level `message`
        return str(msg or body.get("detail") or body.get("message") or body.get("title") or "")[:300]
    except ValueError:
        return r.text[:300]


# How a server says it will not take a request field: 400 or 422, and OpenRouter's 404 "No endpoints found that
# support the requested parameters".
EXTRAS_REFUSED = (400, 404, 422)


def _stream_error(err: Any, what: str) -> ProviderError:
    """The failure an `error` chunk in a stream stands for, mapped by its `code` as an HTTP status would be.
    A code that is no status (a string, or none) is taken as the provider failing part-way."""
    code = err.get("code") if isinstance(err, dict) else None
    status = code if isinstance(code, int) and not isinstance(code, bool) else None
    msg = str((err.get("message") if isinstance(err, dict) else err) or "")[:300]
    text = f"{what} stream error{f' {status}' if status else ''}: {msg}".rstrip(": ")
    if status in (401, 402, 403):
        return ProviderAuthError(text, status)
    if status is not None and status != 429 and 400 <= status < 500:
        return ProviderError(text, status)
    return ProviderUnavailable(text, cause="rate_limit" if status == 429 else "server", status=status)


class OpenRouterProvider(Provider):
    kind = KIND
    chat_path = CHAT_PATH  # relative to the http client's base url
    openrouter_fields = True  # `usage` and `session_id` in the request: OpenRouter's own, refused by plain OpenAI-style APIs

    def __init__(
        self,
        key: Secret | None = None,
        *,
        model: str | None = None,
        http: OpenRouterHttp | None = None,
        base_url: str = BASE_URL,
        timeout: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
        extras: dict[str, Any] | None = None,
    ) -> None:
        if http is None:
            if key is None:
                raise ValueError("OpenRouterProvider needs a key or an http client")
            http = OpenRouterHttp(key, base_url=base_url, timeout=timeout, transport=transport)
        self.http = http
        self.model = model or DEFAULT_MODEL
        # Optional request fields sent with every call (`response_format`, a thinking switch). Servers differ
        # on which they take, so a request refused with them is sent once more without them (`_post`).
        self.extras = dict(extras or {})

    @classmethod
    def from_env(cls, *, key_ref: str = DEFAULT_KEY_REF, **kwargs: Any) -> "OpenRouterProvider":
        return cls(resolve_secret(key_ref), **kwargs)

    def __repr__(self) -> str:
        return f"OpenRouterProvider(model={self.model!r}, key=Secret(***))"

    # -- Provider ---------------------------------------------------------

    def _build_payload(
        self,
        messages: list[Message],
        names: ToolNames,
        *,
        tools: list[ToolSpec] | None,
        model: str | None,
        session_id: str | None,
        stream: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": [_to_openai(m, names) for m in messages],
        }
        if self.openrouter_fields:
            payload["usage"] = {"include": True}
            if session_id:
                payload["session_id"] = session_id[:256]
        if tools:
            payload["tools"] = [
                {"type": "function", "function": {"name": names.wire(t.name), "description": t.description, "parameters": t.parameters}}
                for t in tools
            ]
        if stream:
            payload["stream"] = True
            if not self.openrouter_fields:
                payload["stream_options"] = {"include_usage": True}
        return payload

    async def complete(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        model: str | None = None,
        session_id: str | None = None,
    ) -> Completion:
        names = ToolNames(t.name for t in tools or [])
        payload = self._build_payload(messages, names, tools=tools, model=model, session_id=session_id)
        meta = {"provider": self.kind, "tools": [t.name for t in tools or []]}
        with tracing.observe(tracing.step_name("generate-response"), as_type="generation", model=payload["model"],
                             input=_traced_messages(payload["messages"]), metadata=meta) as gen:
            dropped = False
            try:
                data = await self._post(payload)
            except ProviderError as e:
                if e.status not in IMAGES_REFUSED or not any(m.images for m in messages):
                    raise
                dropped = True
                payload = {**payload, "messages": [_to_openai(_without_images(m), names) for m in messages]}
                data = await self._post(payload)
            try:
                choice = data["choices"][0]
                raw = choice["message"]
            except (KeyError, IndexError, TypeError) as e:
                raise ProviderError(f"malformed completion: {type(e).__name__}") from None
            usage = data.get("usage") or {}
            completion = Completion(
                message=_from_openai(raw, names),
                finish_reason=str(choice.get("finish_reason") or ""),
                model=str(data.get("model") or payload["model"]),
                usage=Usage(
                    prompt_tokens=int(usage.get("prompt_tokens") or 0),
                    completion_tokens=int(usage.get("completion_tokens") or 0),
                    cost=usage.get("cost"),
                    cached_tokens=int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
                ),
                kind=self.kind,
                reasoning=_reasoning(raw),
                images_dropped=dropped,
            )
            u = completion.usage
            gen.update(model=completion.model, output=_traced_output(raw, completion.reasoning, names),
                       usage_details=tracing.usage_details(u.prompt_tokens, u.completion_tokens, u.cached_tokens),
                       cost_details={"total": float(u.cost)} if isinstance(u.cost, (int, float)) else None,
                       metadata={**meta, "finish_reason": completion.finish_reason})
        return completion

    async def complete_stream(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        model: str | None = None,
        session_id: str | None = None,
        on_delta: Callable[[str], None] | None = None,
    ) -> Completion:
        """Stream a chat completion over SSE, calling `on_delta(text)` for each assistant text chunk and
        returning the assembled `Completion`."""
        names = ToolNames(t.name for t in tools or [])
        payload = self._build_payload(messages, names, tools=tools, model=model, session_id=session_id, stream=True)
        meta = {"provider": self.kind, "tools": [t.name for t in tools or []], "stream": True}
        with tracing.observe(tracing.step_name("generate-response"), as_type="generation", model=payload["model"],
                             input=_traced_messages(payload["messages"]), metadata=meta) as gen:
            dropped = False
            emitted = False

            def _track_delta(text: str) -> None:
                nonlocal emitted
                emitted = True
                if on_delta is not None:
                    on_delta(text)

            try:
                raw, finish_reason, resp_model, usage = await self._consume_stream(payload, _track_delta)
            except ProviderError as e:
                if emitted or e.status not in IMAGES_REFUSED or not any(m.images for m in messages):
                    raise
                dropped = True
                payload = {**payload, "messages": [_to_openai(_without_images(m), names) for m in messages]}
                raw, finish_reason, resp_model, usage = await self._consume_stream(payload, on_delta)
            completion = Completion(
                message=_from_openai(raw, names),
                finish_reason=finish_reason,
                model=resp_model or payload["model"],
                usage=Usage(
                    prompt_tokens=int(usage.get("prompt_tokens") or 0),
                    completion_tokens=int(usage.get("completion_tokens") or 0),
                    cost=usage.get("cost"),
                    cached_tokens=int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
                ),
                kind=self.kind,
                reasoning=_reasoning(raw),
                images_dropped=dropped,
            )
            u = completion.usage
            gen.update(model=completion.model, output=_traced_output(raw, completion.reasoning, names),
                       usage_details=tracing.usage_details(u.prompt_tokens, u.completion_tokens, u.cached_tokens),
                       cost_details={"total": float(u.cost)} if isinstance(u.cost, (int, float)) else None,
                       metadata={**meta, "finish_reason": completion.finish_reason})
        return completion

    async def _consume_stream(
        self,
        payload: dict[str, Any],
        on_delta: Callable[[str], None] | None,
    ) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
        """Read SSE chunks into an OpenAI-shaped message dict, retrying without `extras`/`stream_options`
        if the server refuses them before sending any chunks."""
        attempts: list[dict[str, Any]] = []
        if self.extras:
            attempts.append({**payload, **self.extras})
        attempts.append(payload)
        if "stream_options" in payload:
            attempts.append({k: v for k, v in payload.items() if k != "stream_options"})

        last_err: ProviderError | None = None
        for idx, body in enumerate(attempts):
            content_parts: list[str] = []
            reasoning_parts: list[str] = []
            calls_by_idx: dict[int, dict[str, Any]] = {}
            finish_reason = ""
            resp_model = ""
            usage: dict[str, Any] = {}
            got_chunk = False
            ended = False  # the server's `[DONE]` arrived
            try:
                async for chunk in self.http.post_sse(self.chat_path, body, what=self.kind):
                    if chunk.get("_done"):
                        ended = True
                        continue
                    if chunk.get("error"):  # before `got_chunk`: an error as the first chunk may be about the extras
                        raise _stream_error(chunk["error"], self.kind)
                    got_chunk = True
                    if chunk.get("_non_stream"):
                        try:
                            choice = chunk["choices"][0]
                            raw_msg = choice["message"]
                        except (KeyError, IndexError, TypeError) as e:
                            raise ProviderError(f"malformed completion: {type(e).__name__}") from None
                        fr = str(choice.get("finish_reason") or "")
                        if fr == "error":
                            raise ProviderUnavailable(f"{self.kind} stream ended with an error", cause="server")
                        text = raw_msg.get("content")
                        if isinstance(text, str) and text and on_delta is not None:
                            on_delta(text)
                        return (
                            raw_msg,
                            fr,
                            str(chunk.get("model") or ""),
                            chunk.get("usage") or {},
                        )
                    if chunk.get("model"):
                        resp_model = str(chunk["model"])
                    if isinstance(chunk.get("usage"), dict):
                        usage = chunk["usage"]
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    c0 = choices[0]
                    if c0.get("finish_reason"):
                        finish_reason = str(c0["finish_reason"])
                    delta = c0.get("delta") or {}
                    text = delta.get("content")
                    if isinstance(text, str) and text:
                        content_parts.append(text)
                        if on_delta is not None:
                            on_delta(text)
                    for rk in ("reasoning", "reasoning_content"):
                        rval = delta.get(rk)
                        if isinstance(rval, str) and rval:
                            reasoning_parts.append(rval)
                            break
                    for tc in delta.get("tool_calls") or []:
                        tc_idx = int(tc.get("index", len(calls_by_idx)))
                        acc = calls_by_idx.setdefault(tc_idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                        if tc.get("id"):
                            acc["id"] = str(tc["id"])
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            acc["function"]["name"] += str(fn["name"])
                        if fn.get("arguments"):
                            acc["function"]["arguments"] += str(fn["arguments"])
            except ProviderError as e:
                if not got_chunk and e.status in EXTRAS_REFUSED and idx + 1 < len(attempts):
                    last_err = e
                    continue
                raise
            # A stream that failed or stopped part-way is a lost connection, never an answer: the task loop pauses
            # and retries the step, as it does when the non-streaming request fails.
            if finish_reason == "error":
                raise ProviderUnavailable(f"{self.kind} stream ended with an error", cause="server")
            if not finish_reason and not ended:
                raise ProviderUnavailable(f"{self.kind} stream was cut off before the reply ended", cause="network")
            raw: dict[str, Any] = {"role": "assistant", "content": "".join(content_parts)}
            if reasoning_parts:
                raw["reasoning"] = "".join(reasoning_parts)
            if calls_by_idx:
                raw["tool_calls"] = [calls_by_idx[i] for i in sorted(calls_by_idx)]
            return raw, finish_reason, resp_model, usage
        assert last_err is not None
        raise last_err

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        """The chat request, with the extras. A refusal of the request itself (`EXTRAS_REFUSED`) is taken as
        being about the extras and the request is sent once more without them; any other failure is raised."""
        if not self.extras:
            return await self.http.post_json(self.chat_path, payload, what=self.kind)
        try:
            return await self.http.post_json(self.chat_path, {**payload, **self.extras}, what=self.kind)
        except ProviderError as e:
            if e.status not in EXTRAS_REFUSED:
                raise
        return await self.http.post_json(self.chat_path, payload, what=self.kind)

    async def probe(self) -> bool:
        return await self.http.probe()

    async def aclose(self) -> None:
        await self.http.aclose()


_UNSAFE = re.compile(r"[^A-Za-z0-9_-]")
WIRE_MAX = 64


def wire_name(name: str) -> str:
    """A tool name strict OpenAI-style APIs accept (`^[A-Za-z0-9_-]{1,64}$`; NVIDIA NIM refuses anything else):
    a dot, the `<server>.<tool>` separator, becomes `__`, any other character outside that set becomes `_`."""
    return _UNSAFE.sub("_", name.replace(".", "__"))[:WIRE_MAX] or "_"


class ToolNames:
    """One request's tool names, ours to the wire and back. Names already valid keep themselves; a rewritten name
    that would clash with another gets a numeric suffix. A name the request does not list passes through."""

    def __init__(self, names: Iterable[str]) -> None:
        self._wire: dict[str, str] = {}
        self._local: dict[str, str] = {}
        unique = list(dict.fromkeys(names))
        for n in [n for n in unique if wire_name(n) == n] + [n for n in unique if wire_name(n) != n]:
            w = base = wire_name(n)
            i = 2
            while w in self._local:
                suffix = f"_{i}"
                w, i = base[:WIRE_MAX - len(suffix)] + suffix, i + 1
            self._wire[n], self._local[w] = w, n

    def wire(self, name: str) -> str:
        return self._wire.get(name) or wire_name(name)

    def local(self, name: str) -> str:
        return self._local.get(name, name)


def _to_openai(m: Message, names: ToolNames | None = None) -> dict[str, Any]:
    names = names or ToolNames([])
    d: dict[str, Any] = {"role": m.role, "content": m.content}
    if m.images:
        d["content"] = [{"type": "text", "text": m.content}] + [
            {"type": "image_url", "image_url": {"url": u}} for u in m.images
        ]
    if m.role == "assistant" and m.tool_calls:
        d["tool_calls"] = [
            {"id": c.id, "type": "function", "function": {"name": names.wire(c.name), "arguments": json.dumps(c.arguments)}}
            for c in m.tool_calls
        ]
    if m.role == "tool":
        d["tool_call_id"] = m.tool_call_id
        if m.name:
            d["name"] = names.wire(m.name)
    return d


def _without_images(m: Message) -> Message:
    """A copy of the message with no pictures and `CANT_SEE` after its text; the caller's message is untouched."""
    if not m.images:
        return m
    return replace(m, images=[], content=f"{m.content}\n{CANT_SEE}" if m.content else CANT_SEE)


def _traced_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The payload's messages for a trace, each picture's data URI replaced by its type and size."""
    out = []
    for m in messages:
        if isinstance(m.get("content"), list):
            parts = []
            for p in m["content"]:
                if isinstance(p, dict) and p.get("type") == "image_url":
                    parts.append({"type": "image_url", "image_url": {"url": _describe(str((p.get("image_url") or {}).get("url", "")))}})
                else:
                    parts.append(p)
            m = {**m, "content": parts}
        out.append(m)
    return out


def _describe(uri: str) -> str:
    head, _, data = uri.partition(",")
    mime = head[5:].split(";")[0] if head.startswith("data:") else "unknown"
    try:
        size = len(base64.b64decode(data, validate=False))
    except (binascii.Error, ValueError):
        size = 0
    return f"[image: {mime}, {size} bytes]"


def _reasoning(raw: dict[str, Any]) -> str:
    """The model's thinking: OpenRouter's `reasoning` (or its `reasoning_details`), vLLM/NIM's `reasoning_content`."""
    for key in ("reasoning", "reasoning_content"):
        if isinstance(raw.get(key), str) and raw[key].strip():
            return raw[key]
    parts = [d.get("text") or d.get("summary") or "" for d in raw.get("reasoning_details") or [] if isinstance(d, dict)]
    return "\n".join(p for p in parts if isinstance(p, str) and p)


def _traced_output(raw: dict[str, Any], reasoning: str, names: ToolNames | None = None) -> dict[str, Any]:
    """The reply as Langfuse renders it: an assistant message, tool calls with JSON-string arguments, thinking."""
    names = names or ToolNames([])
    out: dict[str, Any] = {"role": "assistant", "content": raw.get("content") or ""}
    calls = []
    for c in raw.get("tool_calls") or []:
        fn = c.get("function") or {}
        args = fn.get("arguments")
        calls.append({"id": str(c.get("id") or ""), "type": "function",
                      "function": {"name": names.local(str(fn.get("name") or "")),
                                   "arguments": args if isinstance(args, str) else json.dumps(args or {})}})
    if calls:
        out["tool_calls"] = calls
    if reasoning:
        out["thinking"] = [{"type": "thinking", "content": reasoning}]
    return out


def _from_openai(raw: dict[str, Any], names: ToolNames | None = None) -> Message:
    names = names or ToolNames([])
    calls: list[ToolCall] = []
    for c in raw.get("tool_calls") or []:
        fn = c.get("function") or {}
        args_raw = fn.get("arguments") or "{}"
        try:
            args = json.loads(args_raw) if isinstance(args_raw, str) else dict(args_raw)
        except ValueError:
            args = {"_raw": args_raw}
        calls.append(ToolCall(id=str(c.get("id") or ""), name=names.local(str(fn.get("name") or "")), arguments=args))
    return Message(role="assistant", content=str(raw.get("content") or ""), tool_calls=calls)


registry.register(KIND, OpenRouterProvider.from_env)
