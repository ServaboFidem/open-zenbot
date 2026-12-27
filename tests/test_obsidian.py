"""Offline tests for Obsidian detection, CLI search, Librarian/skills gating, recall integration, and routes."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx

from src.harness.api import Harness, create_app
from src.harness.bot import Bot
from src.harness.config import HarnessConfig
from src.harness.tools import ToolRunner, current_call
from src.memory.graph import SHARED, Fact, Tier
from src.memory.ledger import Ledger
from src.memory.recall import MemoryRecall, RecallConfig
from src.memory.search_tool import TOOL_NAME, register_memory_search
from src.obsidian import ObsidianClient, ObsidianStatus, ObsidianVault, detect_obsidian
from src.obsidian.service import LIBRARIAN_ID
from src.providers.interface import ToolCall
from src.skills.catalog import Catalog

from .conftest import ScriptedProvider


def test_detect_obsidian_reads_config_and_cli_flag(tmp_path: Path):
    cfg = tmp_path / "obsidian.json"
    cfg.write_text(json.dumps({
        "vaults": {
            "v1": {"path": str(tmp_path / "Notes"), "open": True},
            "v2": {"path": str(tmp_path / "Work"), "open": False},
        },
        "cli": True,
    }), encoding="utf-8")
    st = detect_obsidian(config_path=cfg, which=lambda n: "/usr/bin/obsidian", exists=lambda p: p == cfg)
    assert st.installed is True
    assert st.cli_enabled is True
    assert st.available is True
    assert [v.name for v in st.vaults] == ["Notes", "Work"]
    assert st.vaults[0].open is True


def test_detect_obsidian_off_when_cli_disabled(tmp_path: Path):
    cfg = tmp_path / "obsidian.json"
    cfg.write_text(json.dumps({"vaults": {}, "cli": False}), encoding="utf-8")
    st = detect_obsidian(config_path=cfg, which=lambda n: "/usr/bin/obsidian", exists=lambda p: p == cfg)
    assert st.installed is True
    assert st.cli_enabled is False
    assert st.available is False


def test_obsidian_client_parses_json_and_handles_cli_error_prefix():
    calls: list[list[str]] = []

    def ok_runner(cmd, **kw):
        calls.append(cmd)
        payload = [{"file": "Projects/Elysium Silver.md", "matches": [{"text": "Pour window 985-1025C"}]}]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")

    c = ObsidianClient("/usr/bin/obsidian", runner=ok_runner)
    hits = c.search_context("Elysium Silver", vault="Notes", limit=4)
    assert calls[0][:3] == ["/usr/bin/obsidian", "vault=Notes", "search:context"]
    assert len(hits) == 1
    assert hits[0].format() == "[Obsidian: Projects/Elysium Silver.md] Pour window 985-1025C"

    err_c = ObsidianClient(
        "/usr/bin/obsidian",
        runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="Error: Obsidian is not running.", stderr=""),
    )
    assert err_c.search_context("Elysium") == []


def test_harness_gates_librarian_and_obsidian_skills_on_detection(vault: Path, tmp_path: Path):
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    # Default inert fixture: Obsidian is absent -> no Librarian, no obsidian-* skills
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    assert h.obsidian is not None and h.obsidian.active is False
    assert LIBRARIAN_ID not in h.bots
    assert h.catalog.skill("obsidian-cli") is None

    # Now simulate Obsidian + obsidian-cli detected
    present = ObsidianStatus(
        installed=True,
        cli_enabled=True,
        cli_path="/usr/bin/obsidian",
        vaults=[ObsidianVault(id="v1", name="Notes", path=str(tmp_path / "Notes"), open=True)],
    )
    h.obsidian._detector = lambda: present
    h.obsidian.refresh()
    assert h.obsidian.active is True
    assert LIBRARIAN_ID in h.bots
    assert h.catalog.skill("obsidian-cli") is not None
    assert h.catalog.skill("obsidian-moc-builder") is not None
    assert "obsidian-cli" in h.bots[LIBRARIAN_ID].always_skills

    # Switching off disables Librarian and Obsidian skills cleanly
    h.obsidian.update(enabled=False)
    assert h.obsidian.active is False
    assert LIBRARIAN_ID not in h.bots
    assert h.catalog.skill("obsidian-cli") is None


def test_multi_vault_search_and_obsidian_cli_shared_with_zenbot_and_research_partner(vault: Path, tmp_path: Path):
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    h.add_bot(Bot(name="ZenBot", role="Assistant", instructions="", id="personal-assistant"))
    h.add_bot(Bot(name="Research Assistant", role="Research", instructions="", id="research-partner"))

    queried_vaults: list[str] = []

    class _FakeClient:
        def search_context(self, query: str, *, vault: str = "", limit: int = 5):
            queried_vaults.append(vault)
            if vault == "dxl-notes":
                from src.obsidian.client import ObsidianHit
                return [ObsidianHit(file="elysium/alloy.md", snippet="94% Ag age-hardened")]
            return []

    present = ObsidianStatus(
        installed=True,
        cli_enabled=True,
        cli_path="/usr/bin/obsidian",
        vaults=[
            ObsidianVault(id="v1", name="github", path="/tmp/github", open=True),
            ObsidianVault(id="v2", name="dxl-notes", path="/tmp/dxl-notes", open=False),
        ],
    )
    h.obsidian._detector = lambda: present
    h.obsidian._client_factory = lambda _p: _FakeClient()
    h.obsidian.refresh()

    # Both ZenBot and Research Assistant receive obsidian-cli when Obsidian is active
    assert any(s.slug == "obsidian-cli" for s in h.bots["personal-assistant"].skills)
    assert any(s.slug == "obsidian-cli" for s in h.bots["research-partner"].skills)

    # Default vault="" searches ALL detected vaults and tags results with vault name
    snippets = h.obsidian.search_snippets("Elysium", limit=5)
    assert queried_vaults == ["github", "dxl-notes"]
    assert snippets == ["[Obsidian (dxl-notes): elysium/alloy.md] 94% Ag age-hardened"]

    # Turning Obsidian off detaches obsidian-cli from them too
    h.obsidian.update(enabled=False)
    assert not any(s.slug == "obsidian-cli" for s in h.bots["personal-assistant"].skills)
    assert not any(s.slug == "obsidian-cli" for s in h.bots["research-partner"].skills)

    # Reactivating restores previously detached Obsidian skills on other bots too
    h.obsidian.update(enabled=True)
    assert any(s.slug == "obsidian-cli" for s in h.bots["personal-assistant"].skills)
    assert any(s.slug == "obsidian-cli" for s in h.bots["research-partner"].skills)


def test_user_owned_obsidian_skill_and_saved_librarian_prompt_are_preserved(vault: Path, tmp_path: Path):
    from src.skills.loader import Skill
    from src.vault_settings import user_bots_dir

    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    catalog = Catalog()
    user_skill = Skill(name="My Obsidian Markdown", slug="obsidian-markdown", use="Custom user rules.")
    catalog.add_skill(user_skill)

    # User-edited saved Librarian prompt in <vault>-bots/
    ub = user_bots_dir(vault)
    ub.mkdir(parents=True, exist_ok=True)
    (ub / "librarian.md").write_text("---\nname: Custom Librarian\nrole: My custom role\nskills: [obsidian-cli]\n---\nCustom instructions.\n",
                                     encoding="utf-8")

    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=catalog)
    # Inactive sync must NOT remove user-owned obsidian-markdown
    assert h.catalog.skill("obsidian-markdown") is user_skill

    present = ObsidianStatus(installed=True, cli_enabled=True, cli_path="/usr/bin/obsidian")
    h.obsidian._detector = lambda: present
    h.obsidian.refresh()
    assert h.bots[LIBRARIAN_ID].name == "Custom Librarian"
    assert h.bots[LIBRARIAN_ID].instructions == "Custom instructions."

    # Turning off keeps user-owned skill and saved file on disk
    h.obsidian.update(enabled=False)
    assert h.catalog.skill("obsidian-markdown") is user_skill
    assert (ub / "librarian.md").is_file()


def test_multi_vault_round_robin_fairness_and_failed_save_preserves_live_state(vault: Path, tmp_path: Path, monkeypatch):
    from src.obsidian.client import ObsidianHit
    from src.obsidian.settings import ObsidianSettings

    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())

    class _FullClient:
        timeout = 2.0

        def search_context(self, query: str, *, vault: str = "", limit: int = 5):
            return [ObsidianHit(file=f"{vault}-1.md", snippet="a"), ObsidianHit(file=f"{vault}-2.md", snippet="b")]

    present = ObsidianStatus(
        installed=True,
        cli_enabled=True,
        cli_path="/usr/bin/obsidian",
        vaults=[
            ObsidianVault(id="v1", name="alpha", path="/tmp/alpha", open=True),
            ObsidianVault(id="v2", name="beta", path="/tmp/beta", open=False),
        ],
    )
    h.obsidian._detector = lambda: present
    h.obsidian._client_factory = lambda _p: _FullClient()
    h.obsidian.refresh()

    # With limit=2, round-robin returns 1 from alpha and 1 from beta (alpha doesn't starve beta)
    snippets = h.obsidian.search_snippets("alloy", limit=2)
    assert len(snippets) == 2
    assert snippets[0].startswith("[Obsidian (alpha):")
    assert snippets[1].startswith("[Obsidian (beta):")

    # A failed save must leave live state untouched so a retry still triggers on_change
    def boom(self, vault_root):
        raise OSError("disk full")

    monkeypatch.setattr(ObsidianSettings, "save", boom)
    try:
        h.obsidian.update(enabled=False)
    except OSError:
        pass
    assert h.obsidian.active is True
    assert LIBRARIAN_ID in h.bots


async def test_recall_and_memory_search_query_obsidian_when_active(tmp_path: Path):
    class _StubGraph:
        def search(self, query, namespaces, limit=10):
            return SimpleNamespace(
                facts=[Fact(text="Deus Ex Labs makes Elysium Silver.", namespace=SHARED, tier=Tier.project,
                            bot_id="personal-assistant", id="f1")],
                route="semantic",
            )

        def graph_context(self, query, namespaces, limit=12, timeout=None):
            return []

    class _EmptyCache:
        def facts(self, session_id):
            return []

    ledger = Ledger(tmp_path / "vault")
    recall = MemoryRecall(
        _StubGraph(),
        _EmptyCache(),
        scorer=None,
        ledger=ledger,
        config=RecallConfig(),
        obsidian_search=lambda q, limit: ["[Obsidian: Elysium.md] Full alloy datasheet notes."],
    )
    bot = Bot(name="ZenBot", role="Assistant", instructions="", id="personal-assistant")
    res = await recall.recall_detail(bot, "Elysium Silver", "sess-1")
    assert any("Elysium.md" in f for f in res.facts)
    assert res.sources.get("obsidian") == 1

    tools = ToolRunner(cwd=tmp_path)
    register_memory_search(
        tools,
        _StubGraph(),
        ledger,
        obsidian_search=lambda q, limit: ["[Obsidian: Elysium.md] Full alloy datasheet notes."],
    )
    tok = current_call.set(("personal-assistant", "sess-1"))
    try:
        out = await tools.run(ToolCall(id="1", name=TOOL_NAME, arguments={"query": "Elysium Silver"}))
    finally:
        current_call.reset(tok)
    assert out.ok
    assert "Obsidian vault notes:" in out.output
    assert "Full alloy datasheet notes." in out.output


async def test_obsidian_routes_status_settings_and_refresh(vault: Path, tmp_path: Path):
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none",
                        shell_cwd=tmp_path)
    cfg.validate()
    h = Harness(config=cfg, provider=ScriptedProvider(), ledger=Ledger(vault), catalog=Catalog())
    app = create_app(h)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        r = await c.get("/obsidian/status")
        assert r.status_code == 200 and r.json()["available"] is False and r.json()["active"] is False

        # Cannot enable while Obsidian + CLI are not detected
        r = await c.put("/obsidian/settings", json={"enabled": True})
        assert r.status_code == 409

        # Once detected, refresh activates it and settings can select a vault or toggle it
        present = ObsidianStatus(
            installed=True,
            cli_enabled=True,
            cli_path="/usr/bin/obsidian",
            vaults=[ObsidianVault(id="v1", name="Notes", path=str(tmp_path / "Notes"), open=True)],
        )
        h.obsidian._detector = lambda: present
        r = await c.post("/obsidian/refresh", json={})
        assert r.status_code == 200 and r.json()["active"] is True and r.json()["librarian_enabled"] is True

        r = await c.put("/obsidian/settings", json={"vault": "Notes", "enabled": False})
        assert r.status_code == 200 and r.json()["active"] is False and r.json()["vault"] == "Notes"
