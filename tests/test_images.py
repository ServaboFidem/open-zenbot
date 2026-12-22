"""image.generate: config from the environment, the OpenRouter images call, the saved file, routing."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import httpx
import pytest

from src.generation.images import (
    DEFAULT_MODEL,
    GROUP,
    MAX_REFERENCE_BYTES,
    MAX_REFERENCES,
    TOOL,
    ImageConfig,
    ImageGenerator,
)
from src.harness.loop import allowed_tool_groups
from src.harness.tools import ToolRunner, current_call
from src.memory.ledger import Ledger
from src.providers.interface import ProviderAuthError, ToolCall
from src.skills.catalog import Catalog
from src.vault_settings import settings_dir

KEY = "sk-or-v1-imagetestkey0123456789abcdef"
PNG = b"\x89PNG\r\n\x1a\n" + b"fake-image-bytes"


def _gen(tmp_path: Path, handler, monkeypatch, attach=None, ledger=None, env=None) -> ImageGenerator:
    monkeypatch.setenv("ZEN_TEST_IMAGE_KEY", KEY)
    return ImageGenerator(ImageConfig.from_env(env or {}), tmp_path, key_ref=lambda: "env:ZEN_TEST_IMAGE_KEY",
                          attach=attach, ledger=ledger, transport=httpx.MockTransport(handler))


def _ok(media_type: str = "image/png") -> httpx.Response:
    return httpx.Response(200, json={"created": 1, "data": [{"b64_json": base64.b64encode(PNG).decode(), "media_type": media_type}],
                                     "usage": {"cost": 0.04}})


def test_config_defaults_and_env():
    assert ImageConfig.from_env({}) == ImageConfig("openrouter", DEFAULT_MODEL)
    assert DEFAULT_MODEL == "tencent/hy-image-v3.5-preview"
    cfg = ImageConfig.from_env({"ZEN_IMAGE_PROVIDER": " OpenRouter ", "ZEN_IMAGE_MODEL": "black-forest-labs/flux-2"})
    assert cfg == ImageConfig("openrouter", "black-forest-labs/flux-2")


async def test_generate_posts_to_the_images_endpoint_and_saves_the_file(tmp_path: Path, monkeypatch, vault: Path):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return _ok()

    attached = []
    ledger = Ledger(vault)
    gen = _gen(tmp_path, handler, monkeypatch, attach=lambda path, title: attached.append((path, title)) or "Attached.",
               ledger=ledger, env={"ZEN_IMAGE_MODEL": "some/model"})
    token = current_call.set(("bot1", "s1"))
    try:
        out = await gen.generate("A red panda astronaut, studio lighting", aspect_ratio="16:9", resolution="2K", title="Panda")
    finally:
        current_call.reset(token)
    assert seen["url"] == "https://openrouter.ai/api/v1/images"
    assert seen["auth"] == f"Bearer {KEY}"
    assert seen["body"] == {"model": "some/model", "prompt": "A red panda astronaut, studio lighting",
                            "aspect_ratio": "16:9", "resolution": "2K"}
    files = list((tmp_path / "generated-images").iterdir())
    assert len(files) == 1 and files[0].suffix == ".png" and files[0].read_bytes() == PNG
    assert "red-panda-astronaut" in files[0].name
    assert attached == [(f"generated-images/{files[0].name}", "Panda")]
    assert "Attached." in out and "some/model" in out
    entry = [e for e in ledger.iter() if e.kind == "image"][-1]
    assert entry.bot_id == "bot1" and entry.session_id == "s1" and entry.data["cost"] == 0.04


async def test_media_type_sets_the_extension_and_no_attach_says_how_to_show(tmp_path: Path, monkeypatch):
    gen = _gen(tmp_path, lambda r: _ok("image/jpeg"), monkeypatch)
    out = await gen.generate("a lighthouse")
    assert "attach_file" in out
    assert [f.suffix for f in (tmp_path / "generated-images").iterdir()] == [".jpg"]


async def test_bad_arguments_and_no_key_are_refused_without_a_call(tmp_path: Path, monkeypatch):
    calls = []
    gen = _gen(tmp_path, lambda r: calls.append(r) or _ok(), monkeypatch)
    assert "empty" in await gen.generate("  ")
    assert "aspect_ratio" in await gen.generate("x", aspect_ratio="7:3")
    assert "resolution" in await gen.generate("x", resolution="8K")
    gen.bound = lambda: False
    assert "Settings" in await gen.generate("x")
    gen.bound, gen.key_ref = (lambda: True), (lambda: "env:ZEN_TEST_NO_SUCH_KEY")
    monkeypatch.delenv("ZEN_TEST_NO_SUCH_KEY", raising=False)
    assert "Settings" in await gen.generate("x")
    assert calls == []


async def test_provider_errors_come_back_as_a_failed_tool_call(tmp_path: Path, monkeypatch):
    gen = _gen(tmp_path, lambda r: httpx.Response(401, json={}), monkeypatch)
    with pytest.raises(ProviderAuthError):
        await gen.generate("x")
    tools = ToolRunner(tmp_path)
    gen.register(tools, Catalog())
    result = await tools.run(ToolCall("c1", TOOL, {"prompt": "x"}))
    assert not result.ok and "rejected the key" in (result.error or "")
    empty = _gen(tmp_path, lambda r: httpx.Response(200, json={"data": []}), monkeypatch)
    with pytest.raises(Exception, match="no image"):
        await empty.generate("x")


def test_register_adds_a_routed_group_and_a_catalog_entry_once(tmp_path: Path, monkeypatch):
    tools, catalog = ToolRunner(tmp_path), Catalog()
    gen = _gen(tmp_path, lambda r: _ok(), monkeypatch)
    assert gen.register(tools, catalog) and gen.register(tools, catalog)
    assert [e.ref for e in catalog.mcps()] == [GROUP]
    route_without = {"mcps": ["exa"], "bands": {"mcp": {"winners": ["exa"], "outcome": "act"}}}
    route_with = {"mcps": ["exa", GROUP], "bands": {"mcp": {"winners": ["exa", GROUP], "outcome": "act"}}}
    assert TOOL not in [s.name for s in tools.specs(allowed_tool_groups(route_without))]
    assert TOOL in [s.name for s in tools.specs(allowed_tool_groups(route_with))]


async def test_only_a_bot_that_names_the_group_is_offered_the_tool_or_may_call_it(tmp_path: Path, monkeypatch):
    calls = []
    tools, catalog = ToolRunner(tmp_path), Catalog()
    gen = _gen(tmp_path, lambda r: calls.append(r) or _ok(), monkeypatch)
    gen.allowed = lambda bot_id: bot_id == "picasso-bot"
    gen.register(tools, catalog)
    assert catalog.mcps()[0].own_only  # never routed to another bot
    assert TOOL in [s.name for s in tools.specs(None, caller=("picasso-bot", "s1"))]
    assert TOOL not in [s.name for s in tools.specs(None, caller=("personal-assistant", "s2"))]
    assert TOOL not in [s.name for s in tools.specs(None)]  # no caller, no tool
    token = current_call.set(("personal-assistant", "s2"))  # a model may name a tool it was never shown
    try:
        assert "PicassoBot" in await gen.generate("a fox")
    finally:
        current_call.reset(token)
    assert calls == []
    token = current_call.set(("picasso-bot", "s1"))
    try:
        assert "Generated" in await gen.generate("a fox")
    finally:
        current_call.reset(token)


async def test_pictures_given_go_to_the_model_as_references(tmp_path: Path, monkeypatch):
    seen, asked = {}, []

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return _ok()

    webp = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 20
    files = {"uploads/chat/a/me.webp": webp, "workspace/b.png": PNG, "notes.txt": b"just text", "big.png": PNG + b"\x00" * 50}

    def read(path: str, limit: int) -> bytes | str:
        asked.append((path, limit))
        return files[path][:limit] if path in files else "Refused: that file is outside the folders you may use."

    gen = _gen(tmp_path, handler, monkeypatch)
    gen.read_reference = read
    out = await gen.generate("a professional headshot of the person in the photo", images=["uploads/chat/a/me.webp", "workspace/b.png"])
    assert "Generated" in out
    refs = seen["body"]["input_references"]
    assert [r["type"] for r in refs] == ["image_url", "image_url"]
    assert refs[0]["image_url"]["url"] == "data:image/webp;base64," + base64.b64encode(webp).decode()
    assert refs[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert asked[0] == ("uploads/chat/a/me.webp", MAX_REFERENCE_BYTES + 1)

    seen.clear()
    assert "outside the folders" in await gen.generate("x", images=["/etc/passwd"])
    assert "not a PNG, JPEG, WebP or GIF" in await gen.generate("x", images=["notes.txt"])
    assert f"at most {MAX_REFERENCES}" in await gen.generate("x", images=["workspace/b.png"] * (MAX_REFERENCES + 1))
    assert "list of paths" in await gen.generate("x", images="workspace/b.png")
    monkeypatch.setattr("src.generation.images.MAX_REFERENCE_BYTES", len(PNG) + 10)
    assert "too large" in await gen.generate("x", images=["big.png"])
    assert seen == {}  # nothing refused reached the provider
    gen.read_reference = None
    assert "cannot read pictures" in await gen.generate("x", images=["workspace/b.png"])


def test_the_tool_takes_pictures_by_path():
    from src.generation.images import SPEC

    images = SPEC["properties"]["images"]
    assert images["type"] == "array" and images["items"] == {"type": "string"} and images["maxItems"] == MAX_REFERENCES


def test_unknown_provider_registers_nothing(tmp_path: Path, monkeypatch):
    tools, catalog = ToolRunner(tmp_path), Catalog()
    gen = _gen(tmp_path, lambda r: _ok(), monkeypatch, env={"ZEN_IMAGE_PROVIDER": "nowhere"})
    assert not gen.register(tools, catalog)
    assert TOOL not in tools.names() and catalog.mcps() == []


def test_the_harness_offers_the_tool_with_attach_file(tmp_path: Path, vault: Path):
    from src.harness.api import Harness
    from src.harness.config import HarnessConfig

    from .conftest import ScriptedProvider

    h = Harness(config=HarnessConfig(vault_root=vault, shell_cwd=tmp_path), provider=ScriptedProvider(), ledger=Ledger(vault),
                catalog=Catalog())
    assert TOOL in h.tools.names()
    assert h.images is not None and h.images.attach is h.tools.fn("attach_file")
    assert any(e.ref == GROUP for e in h.catalog.mcps())


def test_the_harness_gives_the_tool_only_to_bots_that_name_it_and_reads_pictures_safely(tmp_path: Path, vault: Path):
    from src.harness.api import Harness
    from src.harness.bot import Bot
    from src.harness.config import HarnessConfig

    from .conftest import ScriptedProvider

    work = vault / "workspace"
    work.mkdir(parents=True, exist_ok=True)
    h = Harness(config=HarnessConfig(vault_root=vault, shell_cwd=work), provider=ScriptedProvider(), ledger=Ledger(vault),
                catalog=Catalog())
    h.add_bot(Bot(name="ZenBot", role="assistant", id="personal-assistant"))
    h.add_bot(Bot(name="PicassoBot", role="pictures", id="picasso-bot", mcps=[GROUP]))
    assert h.images is not None and h.images.allowed is not None
    assert h.images.allowed("picasso-bot") and not h.images.allowed("personal-assistant") and not h.images.allowed("gone")
    (vault / "uploads" / "chat" / "a").mkdir(parents=True)
    (vault / "uploads" / "chat" / "a" / "me.png").write_bytes(PNG)
    (work / "mine.png").write_bytes(PNG)
    read = h.images.read_reference
    assert read is not None
    assert read("uploads/chat/a/me.png", 100) == PNG  # an Attached: line's vault path
    assert read("mine.png", 100) == PNG  # the working folder first
    assert read(str(vault / "uploads" / "chat" / "a" / "me.png"), 5) == PNG[:5]  # never more than asked
    assert "harness's own folders" in read(str(vault.parent / f"{vault.name}-settings" / "x.png"), 100)
    assert "There is no file" in read("uploads/chat/a/gone.png", 100)


@pytest.mark.skipif(not os.environ.get("OPENROUTER_API_KEY"), reason="live: needs OPENROUTER_API_KEY")
async def test_live_generates_an_image(tmp_path: Path):
    gen = ImageGenerator(ImageConfig.from_env(), tmp_path, key_ref=lambda: "env:OPENROUTER_API_KEY")
    out = await gen.generate("a small watercolor of a zen garden with raked sand", resolution="1K")
    files = list((tmp_path / "generated-images").iterdir())
    assert files and files[0].stat().st_size > 1000, out


def test_saved_settings_win_over_the_environment(vault: Path):
    env = {"ZEN_IMAGE_MODEL": "env/model", "ZEN_IMAGE_ENABLED": "0"}
    assert ImageConfig.load(vault, env) == ImageConfig("openrouter", "env/model", enabled=False)
    ImageConfig("openrouter", "saved/model", enabled=True).save(vault)
    assert ImageConfig.load(vault, env) == ImageConfig("openrouter", "saved/model", enabled=True)
    (settings_dir(vault) / "tools.json").write_text("not json")
    assert ImageConfig.load(vault, env).model == "env/model"


def test_disable_takes_the_tool_and_its_catalog_entry_away(tmp_path: Path, monkeypatch):
    tools, catalog = ToolRunner(tmp_path), Catalog()
    gen = _gen(tmp_path, lambda r: _ok(), monkeypatch)
    gen.register(tools, catalog)
    gen.reconfigure(ImageConfig(enabled=False))
    assert not gen.register(tools, catalog)
    assert TOOL not in tools.names() and catalog.mcps() == []
    gen.reconfigure(ImageConfig(enabled=True))
    assert gen.register(tools, catalog) and TOOL in tools.names()


async def test_settings_api_reads_and_changes_the_image_tool(tmp_path: Path, vault: Path):
    from src.harness.api import Harness, create_app
    from src.harness.config import HarnessConfig

    from .conftest import ScriptedProvider

    h = Harness(config=HarnessConfig(vault_root=vault, shell_cwd=tmp_path), provider=ScriptedProvider(), ledger=Ledger(vault),
                catalog=Catalog())
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        tools = (await c.get("/settings/tools")).json()["tools"]
        assert [t["id"] for t in tools] == ["image", "speech"]  # reading aloud is listed beside it
        [tool] = [t for t in tools if t["id"] == "image"]
        assert tool["id"] == "image" and tool["enabled"] and tool["active"] and tool["providers"] == ["openrouter"]
        assert tool["default_model"] == DEFAULT_MODEL
        assert (await c.put("/settings/tools/image", json={"model": "other/model"})).status_code == 422  # not enabled yet
        from src.providers.models import ModelInfo

        h.provider_store.set_models("openrouter", h.provider_store.get("openrouter").models + [ModelInfo("other/model", "Other", ["image"])])
        r = await c.put("/settings/tools/image", json={"enabled": False, "model": "other/model"})
        assert r.status_code == 200 and r.json()["enabled"] is False and r.json()["model"] == "other/model"
        assert TOOL not in h.tools.names() and not any(e.ref == GROUP for e in h.catalog.mcps())
        assert ImageConfig.load(vault, {}).model == "other/model"
        r = await c.put("/settings/tools/image", json={"enabled": True, "model": ""})
        assert r.json()["model"] == DEFAULT_MODEL and TOOL in h.tools.names()
        assert (await c.put("/settings/tools/image", json={"provider": "nowhere"})).status_code == 422
        assert (await c.put("/settings/tools/image", json={"model": "deepseek/deepseek-v4.1-flash-1214"})).status_code == 422  # a text model
        assert (await c.put("/settings/tools/image", json={"model": "two words"})).status_code == 422
        assert [e.data["tool"] for e in h.ledger.iter() if e.kind == "settings"] == ["image", "image"]
