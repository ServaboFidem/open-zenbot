"""SummaryContext: what the summary model's window is, read, learned and reported."""
from __future__ import annotations

import httpx
import pytest

from src.context.fit import MAX_PIECE, Overrun
from src.harness.summary_context import SummaryContext
from src.providers.models import ModelInfo
from src.providers.store import ProviderEntry

LOCAL = "http://127.0.0.1:1234/v1"


def entry(kind="openai-compatible", url=LOCAL, id="lm"):
    return ProviderEntry(id=id, name="LM Studio", kind=kind, base_url=url)


def v1(*models):
    out = []
    for key, typ, mx, loaded in models:
        out.append({"key": key, "type": typ, "max_context_length": mx,
                    "loaded_instances": [{"config": {"context_length": loaded}}] if loaded else []})
    return {"models": out}


class Server:
    def __init__(self, body=None):
        self.body = body
        self.calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.body is None:
            return httpx.Response(404)
        return httpx.Response(200, json=self.body)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def make(server, model="m", e=None, clock=None, saved=None):
    client = httpx.AsyncClient(transport=httpx.MockTransport(server))
    kw = {"saved": saved} if saved is not None else {}
    return SummaryContext(entry=e if e is not None else entry(), model=model, key=lambda: None,
                          client=client, clock=clock or Clock(), **kw)


@pytest.mark.parametrize("e", [entry("openrouter", "https://openrouter.ai/api/v1"),
                               entry("openai-compatible", "https://api.groq.com/openai/v1")])
async def test_hosted_is_never_read_over_http(e):
    server = Server(v1(("m", "llm", 4096, 4096)))
    ctx = make(server, e=e)
    ctx.record_overrun("task", Overrun(4096, 5000))
    ctx.learn(Overrun(4096, 5000))
    st = await ctx.status(fresh=True, enabled=set())
    assert st["server"] == "hosted" and st["warning"] == ""
    assert st["learned_context"] is None and st["last_overrun"] is None
    assert await ctx.limit() is None  # nothing saved: unknown
    assert server.calls == 0


OPENROUTER = entry("openrouter", "https://openrouter.ai/api/v1", id="or")


@pytest.mark.parametrize("source", ["listing", None])
async def test_an_openrouter_listing_is_the_limit(source):
    server = Server(v1(("m", "llm", 4096, 4096)))
    saved = ModelInfo(id="m", name="m", kinds=["text"], context_length=1_000_000, context_source=source,
                      max_output_tokens=65_536)
    ctx = make(server, e=OPENROUTER, saved=lambda: saved)
    assert await ctx.limit() == 1_000_000
    assert ctx.max_output() == 65_536
    st = await ctx.status(fresh=True, enabled=set())
    assert st["context"] == 1_000_000 and st["context_source"] == "listing"
    assert st["warning"] == "" and server.calls == 0


async def test_a_hosted_compatible_provider_without_a_source_is_unknown():
    saved = ModelInfo(id="m", name="m", kinds=["text"], context_length=128_000)
    ctx = make(Server(None), e=entry("openai-compatible", "https://api.groq.com/openai/v1"), saved=lambda: saved)
    assert await ctx.limit() is None
    st = await ctx.status(fresh=False, enabled=set())
    assert st["context"] is None and st["context_source"] is None


async def test_a_hosted_compatible_provider_with_a_tested_context():
    saved = ModelInfo(id="m", name="m", kinds=["text"], context_length=65_000, context_source="at_least")
    ctx = make(Server(None), e=entry("openai-compatible", "https://api.groq.com/openai/v1"), saved=lambda: saved)
    assert await ctx.limit() == 65_000


async def test_the_saved_model_is_read_fresh_each_call():
    box = {"m": None}
    ctx = make(Server(None), e=OPENROUTER, saved=lambda: box["m"])
    assert await ctx.limit() is None and ctx.max_output() is None
    box["m"] = ModelInfo(id="m", name="m", kinds=["text"], context_length=200_000, context_source="listing",
                         max_output_tokens=8192)
    assert await ctx.limit() == 200_000 and ctx.max_output() == 8192


async def test_local_live_then_learned_then_saved():
    saved = ModelInfo(id="m", name="m", kinds=["text"], context_length=8192, context_source="loaded")
    ctx = make(Server(v1(("m", "llm", 40960, 4096))), saved=lambda: saved)
    assert await ctx.limit() == 4096  # the live read beats the saved number
    st = await ctx.status(fresh=False, enabled=set())
    assert st["context"] == 4096 and st["context_source"] == "loaded"

    saved = ModelInfo(id="m", name="m", kinds=["text"], context_length=65_000, context_source="at_least")
    ctx = make(Server(None), saved=lambda: saved)
    ctx.learn(Overrun(16_384, 20_000))
    assert await ctx.limit() == 16_384  # nothing live: the learned one
    st = await ctx.status(fresh=False, enabled=set())
    assert st["context_source"] == "refused"

    ctx = make(Server(None), saved=lambda: saved)
    assert await ctx.limit() == 65_000  # nothing live or learned: the saved one
    st = await ctx.status(fresh=False, enabled=set())
    assert st["context"] == 65_000 and st["context_source"] == "at_least"


async def test_a_llama_cpp_server_is_read_live():
    def server(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/props":
            return httpx.Response(200, json={"default_generation_settings": {"n_ctx": 12_288}})
        return httpx.Response(404)

    ctx = make(server)
    assert await ctx.limit() == 12_288
    st = await ctx.status(fresh=False, enabled=set())
    assert st["context_source"] == "loaded" and st["server"] == "other"


async def test_timed_out_halves_the_ceiling_down_to_max_piece():
    ctx = make(Server(None), e=OPENROUTER)
    assert ctx.ceiling() is None
    ctx.timed_out(264_000)
    assert ctx.ceiling() == 132_000
    ctx.timed_out(132_000)
    assert ctx.ceiling() == 66_000
    ctx.timed_out(200_000)  # a larger piece halves the current ceiling, not the piece
    assert ctx.ceiling() == 33_000
    for _ in range(5):
        ctx.timed_out(ctx.ceiling())
    assert ctx.ceiling() == MAX_PIECE
    st = await ctx.status(fresh=False, enabled=set())
    assert st["ceiling"] == MAX_PIECE


async def test_rebind_clears_the_ceiling_and_the_same_model_keeps_it():
    ctx = make(Server(None))
    ctx.timed_out(100_000)
    ctx.learn(Overrun(4096, 5000))
    ctx.rebind(entry(), "m")
    assert ctx.ceiling() == 50_000 and await ctx.limit() == 4096
    ctx.rebind(entry(), "other")
    assert ctx.ceiling() is None and await ctx.limit() is None
    ctx.timed_out(100_000)
    ctx.rebind(entry(id="lm2"), "other")
    assert ctx.ceiling() is None


async def test_lm_studio_loaded_context_is_the_limit_and_cached():
    server = Server(v1(("m", "llm", 40960, 4096)))
    clock = Clock()
    ctx = make(server, clock=clock)
    assert await ctx.limit() == 4096
    n = server.calls
    clock.t = 299
    assert await ctx.limit() == 4096
    assert server.calls == n
    clock.t = 301
    assert await ctx.limit() == 4096
    assert server.calls > n


async def test_not_loaded_is_unknown():
    ctx = make(Server(v1(("m", "llm", 40960, None))))
    assert await ctx.limit() is None
    st = await ctx.status(fresh=False, enabled=set())
    assert st["warning"] == "" and st["loaded"] is False and st["server"] == "lmstudio"


async def test_learned_limit_when_not_lm_studio():
    ctx = make(Server(None))
    assert await ctx.limit() is None
    ctx.learn(Overrun(4096, 5726))
    assert await ctx.limit() == 4096
    st = await ctx.status(fresh=False, enabled=set())
    assert st["server"] == "other" and st["learned_context"] == 4096


@pytest.mark.parametrize("mx,loaded,want", [(4096, 4096, "at_max"), (40960, 4096, "small"), (40960, 16384, "")])
async def test_warnings(mx, loaded, want):
    ctx = make(Server(v1(("m", "llm", mx, loaded))))
    assert (await ctx.status(fresh=True, enabled=set()))["warning"] == want


async def test_overrun_warning_and_recovery():
    ctx = make(Server(v1(("m", "llm", 40960, 16384))))
    ctx.record_overrun("fold", Overrun(4096, 5000), "c1")
    st = await ctx.status(fresh=False, enabled=set())
    assert st["warning"] == "overrun"
    assert st["last_overrun"]["where"] == "fold" and st["last_overrun"]["n_ctx"] == 4096
    assert st["last_overrun"]["at"] and st["recovered_since"] is None
    ctx.record_success()
    st = await ctx.status(fresh=False, enabled=set())
    assert st["warning"] == "" and st["recovered_since"]


async def test_alternatives():
    models = v1(("slim-summary-tool", "llm", 4096, 4096),
                ("summary-llm-qwen-2.5-7b", "llm", 40960, None),
                ("llama-chat-summary", "llm", 131072, None),
                ("tiny", "llm", 2048, None),
                ("embed", "embedding", 131072, None))
    ctx = make(Server(models), model="slim-summary-tool")
    st = await ctx.status(fresh=True, enabled={"summary-llm-qwen-2.5-7b"})
    assert st["alternatives"] == [
        {"id": "llama-chat-summary", "max_context": 131072, "loaded": False, "enabled": False},
        {"id": "summary-llm-qwen-2.5-7b", "max_context": 40960, "loaded": False, "enabled": True},
    ]
    assert st["recommended_context"] == 4096
    assert st["provider"] == {"id": "lm", "name": "LM Studio"} and st["model"] == "slim-summary-tool"


async def test_rebind_clears():
    ctx = make(Server(None))
    ctx.learn(Overrun(4096, 5000))
    ctx.record_overrun("task", Overrun(4096, 5000))
    ctx.rebind(entry(), "other")
    st = await ctx.status(fresh=False, enabled=set())
    assert st["last_overrun"] is None and st["learned_context"] is None and st["model"] == "other"


async def test_learned_limit_when_listed_but_not_loaded():
    ctx = make(Server(v1(("m", "llm", 40960, None))))
    assert await ctx.limit() is None
    ctx.learn(Overrun(4096, 5726))
    assert await ctx.limit() == 4096


async def test_rebind_to_the_same_model_keeps_the_state():
    ctx = make(Server(None))
    ctx.learn(Overrun(4096, 5000))
    ctx.record_overrun("task", Overrun(4096, 5000))
    ctx.rebind(entry(), "m")
    st = await ctx.status(fresh=False, enabled=set())
    assert st["last_overrun"] is not None and st["learned_context"] == 4096


async def test_a_learned_limit_makes_the_next_limit_read_the_server_again():
    body = {"v": v1(("m", "llm", 40960, 8192))}

    def server(request):
        server.calls += 1
        return httpx.Response(200, json=body["v"])

    server.calls = 0
    ctx = make(server)
    assert await ctx.limit() == 8192
    n = server.calls
    body["v"] = v1(("m", "llm", 40960, 2048))  # reloaded smaller; the clock has not moved
    ctx.learn(Overrun(2048, 5000))
    assert await ctx.limit() == 2048
    assert server.calls > n


async def test_a_rebind_during_a_read_sends_nothing_to_the_new_provider_and_keeps_its_cache_clean():
    import asyncio

    a, b = entry(url="http://127.0.0.1:1234/v1", id="a"), entry(url="http://127.0.0.1:5678/v1", id="b")
    keys = {"now": "key-a"}
    seen: list[tuple[int, str, str | None]] = []
    started, release = asyncio.Event(), asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.port, request.url.path, request.headers.get("authorization")))
        if len(seen) == 1:
            started.set()
            await release.wait()
        if request.url.port == 5678 and request.url.path == "/api/v1/models":
            return httpx.Response(200, json=v1(("mb", "llm", 32768, 8192)))
        return httpx.Response(404)  # A answers none of LM Studio's routes: the old code went on to llama.cpp's

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    ctx = SummaryContext(entry=a, model="ma", key=lambda: keys["now"], client=client, clock=Clock())
    pending = asyncio.ensure_future(ctx.limit())
    await started.wait()
    ctx.rebind(b, "mb")
    keys["now"] = "key-b"
    release.set()
    await pending
    assert not [s for s in seen if s[0] == 5678]  # the stale read stopped: nothing to B at all
    assert not [s for s in seen if s[2] == "Bearer key-a" and s[0] != 1234]
    st = await ctx.status(fresh=False, enabled=set())  # B's cache was left empty, so this reads B itself
    assert st["loaded_context"] == 8192 and st["context"] == 8192
    assert ("/api/v1/models" in [p for port, p, auth in seen if port == 5678 and auth == "Bearer key-b"])
    await client.aclose()


async def test_a_timeout_from_before_a_rebind_leaves_the_new_models_ceiling_alone():
    ctx = make(Server(None))
    before = ctx.binding()
    ctx.rebind(entry(), "other")
    ctx.timed_out(100_000, binding=before)
    assert ctx.ceiling() is None
    ctx.timed_out(100_000, binding=ctx.binding())
    assert ctx.ceiling() == 50_000
    ctx.rebind(entry(), "other")  # the same binding: a timeout from before still counts
    assert ctx.binding() == before + 1


async def test_a_provider_moved_to_another_address_counts_as_a_new_binding():
    # the same provider id edited to another server: what was read or learned from the old address is dropped
    ctx = make(Server(None))
    before = ctx.binding()
    ctx.timed_out(100_000, binding=before)
    ctx.rebind(entry(url="http://127.0.0.1:9999/v1"), "m")
    assert ctx.binding() == before + 1 and ctx.ceiling() is None
