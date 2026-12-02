import httpx
import pytest

from src.providers import llamacpp, local_context, ollama

BASE = "http://127.0.0.1:1234/v1"


def client(routes):
    def handler(request):
        hit = routes.get(request.url.path)
        if hit is None:
            return httpx.Response(404)
        return hit(request) if callable(hit) else httpx.Response(200, json=hit)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)


PROPS = {"default_generation_settings": {"n_ctx": 8192}, "total_slots": 4}
PS = {"models": [{"name": "a:latest", "model": "a:latest", "context_length": 2048},
                 {"name": "org/b:7b", "model": "org/b:7b", "context_length": 32768}]}
LM = {"models": [{"key": "m", "type": "llm", "max_context_length": 9, "loaded_instances": [{"config": {"context_length": 4096}}]}]}


def test_server_root_drops_v1():
    assert local_context.server_root("http://h:1/v1/") == "http://h:1"
    assert local_context.server_root("http://h:1") == "http://h:1"


async def test_llamacpp_reads_n_ctx_and_sends_key():
    seen = {}
    def props(r):
        seen["auth"] = r.headers.get("authorization")
        return httpx.Response(200, json=PROPS)
    assert await llamacpp.read_n_ctx(BASE, "k", client({"/props": props})) == 8192
    assert seen["auth"] == "Bearer k"


@pytest.mark.parametrize("body", [{}, {"default_generation_settings": {"n_ctx": 0}},
                                  {"default_generation_settings": {"n_ctx": True}},
                                  {"default_generation_settings": {"n_ctx": "8"}}, [1]])
async def test_llamacpp_bad_shapes_are_none(body):
    assert await llamacpp.read_n_ctx(BASE, None, client({"/props": body})) is None


async def test_ollama_picks_the_matching_model():
    c = client({"/api/ps": PS})
    assert await ollama.read_context(BASE, None, "org/b:7b", c) == 32768
    assert await ollama.read_context(BASE, None, "a:latest", c) == 2048
    assert await ollama.read_context(BASE, None, "x/a:latest", c) == 2048
    assert await ollama.read_context(BASE, None, "other", c) is None


async def test_lmstudio_wins_over_the_others():
    c = client({"/api/v1/models": LM, "/props": PROPS, "/api/ps": PS})
    assert await local_context.loaded_context(BASE, None, "m", c) == 4096


async def test_falls_through_to_llamacpp_then_ollama():
    assert await local_context.loaded_context(BASE, None, "m", client({"/props": PROPS, "/api/ps": PS})) == 8192
    assert await local_context.loaded_context(BASE, None, "a:latest", client({"/api/ps": PS})) == 2048


async def test_nothing_answers_is_none():
    assert await local_context.loaded_context(BASE, None, "m", client({})) is None


async def test_non_json_is_none():
    c = client({p: (lambda r: httpx.Response(200, text="<html>")) for p in ("/props", "/api/ps", "/api/v1/models", "/api/v0/models")})
    assert await local_context.loaded_context(BASE, None, "m", c) is None


async def test_a_redirect_is_not_followed():
    hit = []
    def to(r):
        return httpx.Response(302, headers={"location": "http://127.0.0.1:1234/elsewhere"})
    def elsewhere(r):
        hit.append(1)
        return httpx.Response(200, json=PROPS)
    c = client({"/props": to, "/elsewhere": elsewhere})
    assert await llamacpp.read_n_ctx(BASE, None, c) is None
    assert await local_context.loaded_context(BASE, None, "m", c) is None
    assert hit == []


async def test_a_raising_transport_is_none():
    def boom(r):
        raise httpx.ConnectError("down")
    c = httpx.AsyncClient(transport=httpx.MockTransport(boom))
    assert await local_context.loaded_context(BASE, None, "m", c) is None


TAGS = {"models": [{"name": "mistral:latest", "model": "mistral:latest", "context_length": 4096},
                   {"name": "llama", "model": "llama", "context_length": 8192},
                   {"name": "qwen:7b", "model": "qwen:7b", "context_length": 16384}]}


async def test_ollama_reads_no_tag_as_latest_on_both_sides():
    c = client({"/api/ps": TAGS})
    assert await ollama.read_context(BASE, None, "mistral", c) == 4096
    assert await ollama.read_context(BASE, None, "library/mistral", c) == 4096
    assert await ollama.read_context(BASE, None, "llama:latest", c) == 8192
    assert await ollama.read_context(BASE, None, "qwen", c) is None  # qwen:latest is not qwen:7b
    assert await ollama.read_context(BASE, None, "mistral:7b", c) is None
