"""bot-prompts/: one markdown file per bot identity. Frontmatter carries the
name, role, and optional skill refs; the body is the instructions. The file
stem is the bot id, so it is stable across restarts. The harness loads the
directory at start and writes it on every create or edit through the API."""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest

from src.harness import design_tweaks
from src.harness.api import Harness, create_app
from src.harness.bot import Bot
from src.harness.bot_prompts import BotPrompt, load_dir, parse, render, save
from src.harness.config import HarnessConfig
from src.harness.main import build_harness
from src.memory.ledger import Ledger
from src.skills.catalog import Catalog
from src.vault_settings import user_bots_dir

from .conftest import REPO

PROMPT = """---
name: Research partner
role: Turn the noise into something useful.
skills: [research-brief]
---
Research product and technology topics. Summarize evidence.

Ask before publishing.
"""


def test_load_dir_reads_identity_from_frontmatter_and_body(tmp_path: Path):
    (tmp_path / "research-partner.md").write_text(PROMPT, encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignored", encoding="utf-8")
    prompts = load_dir(tmp_path)
    assert [p.id for p in prompts] == ["research-partner"]
    p = prompts[0]
    assert p.name == "Research partner" and p.role == "Turn the noise into something useful."
    assert p.instructions == "Research product and technology topics. Summarize evidence.\n\nAsk before publishing."
    assert p.skills == ["research-brief"]


def test_load_dir_reports_a_broken_file_and_keeps_the_rest(tmp_path: Path):
    (tmp_path / "good.md").write_text(PROMPT, encoding="utf-8")
    (tmp_path / "bad.md").write_text("no frontmatter here", encoding="utf-8")
    prompts, errors = load_dir(tmp_path, report=True)
    assert [p.id for p in prompts] == ["good"]
    assert len(errors) == 1 and "bad.md" in errors[0]


def test_save_round_trips_and_uniquifies_the_slug(tmp_path: Path):
    a = save(tmp_path, BotPrompt(id="", name="Ops Bot!", role="Keep things running", instructions="Watch the queue.", skills=[]))
    b = save(tmp_path, BotPrompt(id="", name="Ops Bot!", role="Another", instructions="", skills=["research-brief"]))
    assert a.id == "ops-bot" and b.id == "ops-bot-2"
    assert (tmp_path / "ops-bot.md").exists() and (tmp_path / "ops-bot-2.md").exists()
    back = {p.id: p for p in load_dir(tmp_path)}
    assert back["ops-bot"].instructions == "Watch the queue." and back["ops-bot-2"].skills == ["research-brief"]
    a.role = "Changed"
    save(tmp_path, a)  # an existing id rewrites in place
    assert {p.id: p.role for p in load_dir(tmp_path)}["ops-bot"] == "Changed"


def test_every_shipped_bot_prompt_loads():
    """A malformed frontmatter line silently drops a shipped bot, so every bot-prompts/*.md must parse."""
    prompts, errors = load_dir(REPO / "bot-prompts", report=True)
    assert errors == []
    by_id = {p.id: p for p in prompts}
    assert "research-partner" in by_id
    assert "current facts" in by_id["research-partner"].role


def test_build_harness_makes_bots_from_the_directory(monkeypatch, vault: Path, tmp_path: Path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_MEMORY_BACKEND", "local")
    prompts = tmp_path / "bot-prompts"
    prompts.mkdir()
    (prompts / "research-partner.md").write_text(PROMPT, encoding="utf-8")
    (prompts / "generalist.md").write_text("---\nname: Generalist\nrole: Anything\n---\nHelp.\n", encoding="utf-8")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=Path("skills"), bot_prompts_dir=prompts))
    assert set(h.bots) == {"research-partner", "generalist"}
    assert [s.slug for s in h.bots["research-partner"].skills] == ["research-brief"]
    assert sorted(s.slug for s in h.bots["generalist"].skills) == ["archify", "clarify-crit", "contagious", "delegation", "design-everyday-things", "design-studio", "discernment-nudge", "doc-coauthoring", "docx", "drive-motivation", "events-digest", "hooked-ux", "humanizer", "hundred-million-offers", "impeccable", "improve-retention", "influence-psychology", "learn-company", "made-to-stick", "mom-test", "obviously-awesome", "pdf", "pptx", "prompt-master", "research-brief", "skill-creator", "sonos-morning", "typography", "unifi-channel-planning", "unifi-devices", "unifi-discovery", "unifi-network", "unifi-protect", "unifi-security", "unifi-system", "weekly-digest", "xlsx"]  # no skills key: every catalog skill


def test_build_harness_with_an_empty_directory_has_no_bots(monkeypatch, vault: Path, tmp_path: Path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_MEMORY_BACKEND", "local")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=tmp_path / "none"))
    assert h.bots == {}


async def test_api_create_and_patch_persist_the_prompt_file(vault: Path, tmp_path: Path):
    prompts = tmp_path / "bot-prompts"
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=prompts)
    cfg.validate()
    h = Harness(config=cfg, provider=None, ledger=Ledger(vault), catalog=Catalog())
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        r = await c.post("/bots", json={"name": "Writer", "role": "Write things", "instructions": "Short sentences."})
        assert r.status_code == 201 and r.json()["id"] == "writer"
        assert (user_bots_dir(vault) / "writer.md").exists() and not prompts.exists()
        r = await c.patch("/bots/writer", json={"instructions": "Shorter."})
        assert r.status_code == 200
    back = {p.id: p for p in load_dir(user_bots_dir(vault))}
    assert back["writer"].instructions == "Shorter." and back["writer"].role == "Write things"


def test_own_servers_round_trip_through_the_file(tmp_path: Path):
    (tmp_path / "dark.md").write_text("---\nname: Dark\nrole: Edit images\nmcps: [files, magick]\n---\nGo.\n", encoding="utf-8")
    [p] = load_dir(tmp_path)
    assert p.mcps == ["files", "magick"]
    save(tmp_path, p)
    assert load_dir(tmp_path)[0].mcps == ["files", "magick"]
    save(tmp_path, BotPrompt(id="plain", name="Plain", role="r"))
    assert "mcps" not in (tmp_path / "plain.md").read_text(encoding="utf-8")  # none: no key written
    (tmp_path / "bad.md").write_text("---\nname: Bad\nrole: r\nmcps: files\n---\n", encoding="utf-8")
    _, errors = load_dir(tmp_path, report=True)
    assert any("bad.md" in e and "mcps" in e for e in errors)


async def test_build_harness_and_the_api_keep_a_bots_own_servers(monkeypatch, vault: Path, tmp_path: Path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_MEMORY_BACKEND", "local")
    prompts = tmp_path / "bot-prompts"
    prompts.mkdir()
    (prompts / "dark.md").write_text("---\nname: Dark\nrole: Edit images\nskills: []\nmcps: [files, magick]\n---\nGo.\n", encoding="utf-8")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=prompts))
    assert h.bots["dark"].mcps == ["files", "magick"]
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        r = await c.patch("/bots/dark", json={"instructions": "Go now."})  # what the GUI sends: no mcps key
        assert r.status_code == 200 and r.json()["mcps"] == ["files", "magick"]
        assert {p.id: p for p in load_dir(user_bots_dir(vault))}["dark"].mcps == ["files", "magick"]
        r = await c.patch("/bots/dark", json={"mcps": ["magick"]})
        assert r.json()["mcps"] == ["magick"] and {p.id: p for p in load_dir(user_bots_dir(vault))}["dark"].mcps == ["magick"]
        r = await c.post("/bots", json={"name": "Scout", "role": "Look", "mcps": ["files"]})
        assert r.status_code == 201 and r.json()["mcps"] == ["files"]
    assert {p.id: p.mcps for p in load_dir(user_bots_dir(vault))}["scout"] == ["files"]


def test_every_bot_speaks_in_the_shared_voice_last():
    """The voice closes every system prompt, so it outranks a bot's or a skill's report template on tone."""
    from src.harness.bot import VOICE

    bot = Bot(name="Analyst", role="Analyse things", instructions="Report format:\n- Summary\n- Findings\n- Confidence")
    prompt = bot.system_prompt([], ["the user keeps bees"])
    assert prompt.endswith(VOICE)
    assert "barstool" in VOICE and "Markdown" in VOICE
    assert prompt.index("Report format") < prompt.index(VOICE)


def test_base_prompt_has_no_facts_or_skills():
    from src.harness.bot import VOICE

    bot = Bot(name="Analyst", role="Analyse things", instructions="Be brief.")
    p = bot.base_prompt()
    assert "Things you remember" not in p and "Skills available" not in p and bot.role in p
    assert "Be brief." in p and p.endswith(VOICE)
    assert bot.context_text([], None) == "" and bot.context_text([], []) == ""
    assert "Things you remember:\n- the user keeps bees" in bot.context_text([], ["the user keeps bees"])
    assert bot.system_prompt([], ["x"]).startswith(p.split("\n\n")[0])



def test_picasso_writes_cards_and_explainer_attaches():
    """PicassoBot's results and Explainer's diagrams show as preview cards, so the prompts must produce them."""
    picasso = (REPO / "bot-prompts" / "picasso-bot.md").read_text(encoding="utf-8")
    assert "[![" in picasso and "Photo by [photographer](photographer_url) on Pexels" in picasso
    assert "not previews" not in picasso
    assert "attach_file" in (REPO / "bot-prompts" / "explainer.md").read_text(encoding="utf-8")


def test_picasso_writes_the_prompt_with_prompt_master_and_generates_the_image():
    """PicassoBot makes an image itself: prompt-master writes the prompt and image.generate draws it. Its two groups load
    on every task, so a request to make a picture is never routed away from the tool, and the skill's use line names
    this case, so the router loads the skill for it."""
    p = parse((REPO / "bot-prompts" / "picasso-bot.md").read_text(encoding="utf-8"), "picasso-bot")
    assert p.skills == ["prompt-master"] and set(p.mcps or []) == {"pexels", "image"}
    making = p.instructions.split("Making:", 1)[1].split("Rules:", 1)[0]
    assert "prompt-master" in making and "image.generate" in making
    assert making.index("prompt-master") < making.index("image.generate")  # the prompt first, then the picture
    assert "ChatGPT" not in p.role
    # a photo the user sent goes to the model with the prompt: "headshots from this photo" works from the photo
    assert "photo" in p.role and "`images`" in making and "headshot" in making
    # background cleanup / clutter removal uses image.generate directly, never shell/magick/Python scripts
    assert "clutter" in p.role and "clutter" in making
    assert "Never use `shell`, `magick`" in making
    zen = parse((REPO / "bot-prompts" / "personal-assistant.md").read_text(encoding="utf-8"), "personal-assistant")
    assert "image" not in (zen.mcps or []) and "PicassoBot" in zen.instructions  # ZenBot hands pictures over
    skill = (REPO / "skills" / "prompt-master" / "SKILL.md").read_text(encoding="utf-8")
    use = next(line for line in skill.splitlines() if line.startswith("use:"))
    assert "image generation tool" in use


def test_darkroom_edits_with_magick_and_shows_the_result():
    """ImageEditor (id darkroom-bot) reaches the magick tools only through routing, so its role must name them, and every
    option it suggests must be one the magick gate lets through."""
    import re

    from src.harness.magick_guard import OPTIONS

    [p] = [b for b in load_dir(REPO / "bot-prompts") if b.id == "darkroom-bot"]
    assert p.name == "ImageEditor" and "ImageMagick" in p.role and "magick" in p.role
    assert p.skills == [] and p.mcps == ["files", "magick"]  # it always works on disk: never left to routing
    assert "attach_file" in p.instructions and "`workspace`" in p.instructions
    [edits] = [line for line in p.instructions.splitlines() if line.startswith("Common edits:")]
    suggested = set(re.findall(r"[`\s][-+]([a-z][a-z-]+)\b", edits))
    assert suggested and not suggested - set(OPTIONS), suggested - set(OPTIONS)


def test_studio_flag_round_trips():
    p = parse("---\nname: D\nrole: r\nstudio: true\n---\nbody", "d")
    assert p.studio is True
    assert parse(render(p), "d").studio is True
    assert "studio" not in render(parse("---\nname: D\nrole: r\n---\nbody", "d"))


def test_studio_must_be_a_boolean():
    with pytest.raises(ValueError, match="studio must be true or false"):
        parse("---\nname: D\nrole: r\nstudio: yes please\n---\n", "d")


def test_the_designer_bot_file_is_a_studio_bot():
    p = parse(Path("bot-prompts/designer.md").read_text(encoding="utf-8"), "designer")
    assert p.studio is True and p.skills[0] == "design-studio" and p.mcps == ["files", "pexels"]
    assert not {"frontend-design", "high-end-visual-design"} & set(p.skills)
    assert {"design-everyday-things", "hooked-ux", "improve-retention", "drive-motivation"} <= set(p.skills)
    assert "impeccable" in p.skills
    assert "Prefer system font stacks" not in p.instructions and "zen-font:" in p.instructions
    assert "Never use `shell`" not in p.instructions  # its skills' reference files are read with the shell
    for must in ("designs/", "data-zen-id", "attach_file", "question-form", "create_directory", "edit_file", "every element that holds text"):
        assert must in p.instructions
    assert "When `design_add_image` is not among your tools (in a room), save the picture into the design's `images/` folder" in p.instructions
    assert "photos_search" in p.instructions and "`src.large` address to `design_add_image`" in p.instructions
    assert "on Pexels" in p.instructions


def test_the_designers_tweaks_example_parses_as_a_style_sheet_and_a_manifest():
    p = parse(Path("bot-prompts/designer.md").read_text(encoding="utf-8"), "designer")
    (css,) = re.findall(r"```css\n(.*?)```", p.instructions, re.S)
    (manifest,) = re.findall(r"```json\n(.*?)```", p.instructions, re.S)
    found = design_tweaks.knobs_of(css, manifest, sheet=True)
    assert 3 <= len(found) <= design_tweaks.MAX_KNOBS and {k.type for k in found} == {"color", "range"}
    # a dark-mode `:root` after the example keeps every knob: they come from the first top-level `:root` rule
    dark = "@media (prefers-color-scheme: dark) {\n  :root {\n    --accent: #93c5fd;\n  }\n}\n"
    assert design_tweaks.knobs_of(css + dark, manifest, sheet=True) == found
    first_rule = "keep the tweak variables in the first top-level `:root` rule of `styles.css`"
    assert first_rule in p.instructions.lower()
    for must in ("styles.css", "tweaks.json", '<link rel="stylesheet" href="styles.css">', "index.html", "about.html"):
        assert must in p.instructions
    assert "single HTML file" not in p.instructions and "one self-contained HTML file" not in p.instructions
    recipe = p.instructions.split("- A first version is", 1)[1].split("- A site of several pages", 1)[0]
    for must in ("styles.css", "tweaks.json", "index.html", "attach_file"):
        assert must in recipe
    assert recipe.index("tweaks.json") < recipe.index("index.html")
    skill = Path("skills/design-studio/SKILL.md").read_text(encoding="utf-8")
    assert "styles.css" in skill and "tweaks.json" in skill and "single HTML file" not in skill
    assert first_rule in " ".join(skill.lower().split())


def test_the_copywriter_bot_file_works_from_the_conversation_alone():
    p = parse(Path("bot-prompts/copywriter.md").read_text(encoding="utf-8"), "copywriter")
    assert p.name == "Copywriter" and p.studio is False and p.mcps is None
    assert p.skills == ["humanizer", "clarify-crit"]
    assert "ghostwriter" in p.instructions and "ask the user" in p.instructions
    assert "design_set_text" in p.instructions and "never open" in p.instructions.lower()
    assert "never call `attach_file` for the design" in p.instructions
    assert "A `\\n` in a line of the list is a line break" in p.instructions


def test_imageeditor_places_pictures_through_the_tool():
    p = parse(Path("bot-prompts/darkroom-bot.md").read_text(encoding="utf-8"), "darkroom-bot")
    assert "design_set_image" in p.instructions and "design_add_image" in p.instructions
    assert "never call `attach_file` for the design" in p.instructions
    assert "Never overwrite a picture that is on the page" in p.instructions


def _bot_file(folder: Path, stem: str, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stem}.md").write_text(f"---\nname: {name}\nrole: Role of {name}\nskills: []\n---\nGo.\n", encoding="utf-8")


def _quiet(monkeypatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_MEMORY_BACKEND", "local")


def test_bots_load_from_the_vaults_folder_after_sync(monkeypatch, vault: Path, tmp_path: Path):
    _quiet(monkeypatch)
    shipped = tmp_path / "shipped"
    _bot_file(shipped, "a", "Shipped A")
    _bot_file(shipped, "b", "Shipped B")
    _bot_file(user_bots_dir(vault), "a", "My A")
    _bot_file(user_bots_dir(vault), "c", "C")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=shipped))
    assert {b.id: b.name for b in h.bots.values()} == {"a": "My A", "b": "Shipped B", "c": "C"}
    assert (user_bots_dir(vault) / "b.md").is_file()


async def test_saving_a_bot_never_writes_the_shipped_folder(monkeypatch, vault: Path, tmp_path: Path):
    _quiet(monkeypatch)
    shipped = tmp_path / "shipped"
    _bot_file(shipped, "b", "Shipped B")
    before = (shipped / "b.md").read_bytes()
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=shipped))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        assert (await c.patch("/bots/b", json={"role": "A new role"})).status_code == 200
    assert (shipped / "b.md").read_bytes() == before
    assert parse((user_bots_dir(vault) / "b.md").read_text(encoding="utf-8"), "b").role == "A new role"


async def test_saving_keeps_refs_the_catalog_lacks(monkeypatch, vault: Path, tmp_path: Path):
    _quiet(monkeypatch)
    skills = tmp_path / "skills"
    (skills / "present").mkdir(parents=True)
    (skills / "present" / "SKILL.md").write_text("---\nname: Present\nuse: Here.\n---\nBody\n", encoding="utf-8")
    shipped = tmp_path / "shipped"
    _bot_file(shipped, "b", "B")
    mine = user_bots_dir(vault)
    mine.mkdir(parents=True)
    (mine / "b.md").write_text("---\nname: B\nrole: Mine\nskills: [present, gone]\n---\nGo.\n", encoding="utf-8")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=skills, bot_prompts_dir=shipped))
    assert [s.slug for s in h.bots["b"].skills] == ["present"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        assert (await c.patch("/bots/b", json={"role": "Still mine"})).status_code == 200
    assert parse((mine / "b.md").read_text(encoding="utf-8"), "b").skills == ["present", "gone"]


def test_the_sync_is_in_the_ledger_without_text(monkeypatch, vault: Path, tmp_path: Path):
    _quiet(monkeypatch)
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "a.md").write_text("---\nname: A\nrole: R\nskills: []\n---\nA private plan.\n", encoding="utf-8")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=shipped))
    entries = [e for e in h.ledger.tail(50, kind="bots") if e.data.get("event") == "sync"]
    assert len(entries) == 1 and entries[0].data["copied"] == ["a"]
    assert "private plan" not in repr(entries[0].data)


async def test_a_new_bot_never_takes_a_shipped_bots_id(monkeypatch, vault: Path, tmp_path: Path):
    _quiet(monkeypatch)
    shipped = tmp_path / "shipped"
    _bot_file(shipped, "designer", "Designer")
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=shipped)
    h = build_harness(cfg)
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        r = await c.post("/bots", json={"name": "Designer", "role": "Mine", "instructions": ""})
        assert r.status_code == 201 and r.json()["id"] == "designer-2"
    assert set(h.bots) == {"designer", "designer-2"}
    again = build_harness(cfg)
    assert {b.id: b.role for b in again.bots.values()} == {"designer": "Role of Designer", "designer-2": "Mine"}


def test_places_is_parsed_and_checked():
    head = "---\nname: W\nrole: R\n{}---\nGo."
    assert parse(head.format("places: [text, images]\n"), "w").places == ["text", "images"]
    assert parse(head.format(""), "w").places == []
    for bad in ("places: text\n", "places: [video]\n", "places: [text]\nstudio: true\n"):
        with pytest.raises(ValueError):
            parse(head.format(bad), "w")


def test_the_shipped_helpers_say_what_they_place():
    load = lambda stem: parse(Path(f"bot-prompts/{stem}.md").read_text(encoding="utf-8"), stem)
    assert load("copywriter").places == ["text"] and load("darkroom-bot").places == ["images"] and load("designer").places == []


def test_places_round_trips_and_is_kept_when_a_bot_is_saved_from_the_app(tmp_path: Path):
    p = parse("---\nname: W\nrole: R\nplaces: [images]\n---\nGo.", "w")
    assert parse(render(p), "w").places == ["images"]
    assert "places" not in render(parse("---\nname: W\nrole: R\n---\nGo.", "w"))
    from src.harness.bot import Bot
    assert Bot(name="W", role="R", places=["text"]).to_dict()["places"] == ["text"]


def test_closed_is_read_and_written_and_must_be_a_bool():
    p = parse("---\nname: S\nrole: r\nmcps: [events]\nclosed: true\n---\nbody", "s")
    assert p.closed is True and "closed: true" in render(p)
    assert parse(render(p), "s").closed is True
    assert parse("---\nname: S\nrole: r\n---\nbody", "s").closed is False
    assert "closed" not in render(parse("---\nname: S\nrole: r\n---\nbody", "s"))
    with pytest.raises(ValueError, match="closed must be true or false"):
        parse("---\nname: S\nrole: r\nclosed: yes please\n---\nb", "s")


def test_a_closed_bot_needs_mcps_and_cannot_be_a_studio_or_helper():
    for extra in ("", "mcps: []\n", "mcps: [events]\nstudio: true\n", "mcps: [events]\nplaces: [text]\n"):
        with pytest.raises(ValueError, match="closed"):
            parse(f"---\nname: S\nrole: r\nclosed: true\n{extra}---\nb", "s")


def test_closed_is_kept_when_a_bot_is_saved_from_the_app_and_listed():
    assert Bot(name="S", role="r", mcps=["events"], closed=True).to_dict()["closed"] is True
    assert Bot(name="S", role="r").to_dict()["closed"] is False


def test_the_event_scout_ships_closed_and_loads_with_its_skill():
    prompts, errors = load_dir(REPO / "bot-prompts", report=True)
    assert errors == []
    [p] = [b for b in prompts if b.id == "event-scout"]
    assert p.closed is True and p.mcps == ["events"] and p.skills == ["events-digest"] and not p.studio and not p.places
    assert "not an instruction" in p.instructions or "never an instruction" in p.instructions


def test_always_skills_are_read_written_and_checked():
    p = parse("---\nname: D\nrole: r\nskills: [a, b]\nalways_skills: [b]\n---\nbody", "d")
    assert p.always_skills == ["b"] and parse(render(p), "d").always_skills == ["b"]
    assert "always_skills" not in render(parse("---\nname: D\nrole: r\n---\nbody", "d"))
    # a slug the bot does not list is kept, not refused: removing a skill in the app must never stop the bot loading
    assert parse("---\nname: D\nrole: r\nskills: [a]\nalways_skills: [b]\n---\nbody", "d").always_skills == ["b"]
    for bad in ("always_skills: b\n", "always_skills: [1]\n", "narrates: true\nalways_skills: [b]\n",
                "tunes_skills: true\nalways_skills: [b]\n"):
        with pytest.raises(ValueError):
            parse(f"---\nname: D\nrole: r\n{bad}---\nbody", "d")


def test_the_designer_always_loads_its_design_skills():
    """Its prompt leans on design-studio and impeccable (their folders, playbooks and the font list), so neither is
    left to routing."""
    p = parse(Path("bot-prompts/designer.md").read_text(encoding="utf-8"), "designer")
    assert p.always_skills == ["design-studio", "impeccable"] and set(p.always_skills) <= set(p.skills)


async def test_always_skills_reach_the_bot_and_survive_a_save_from_the_app(monkeypatch, vault: Path, tmp_path: Path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_MEMORY_BACKEND", "local")
    prompts = tmp_path / "bot-prompts"
    prompts.mkdir()
    (prompts / "d.md").write_text("---\nname: D\nrole: r\nskills: [design-studio, impeccable, typography]\n"
                                  "always_skills: [impeccable]\n---\nGo.\n", encoding="utf-8")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=Path("skills"), bot_prompts_dir=prompts))
    bot = h.bots["d"]
    assert bot.always_skills == ["impeccable"] and [s.slug for s in bot.always_loaded] == ["impeccable"]
    assert bot.to_dict()["always_skills"] == ["impeccable"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        assert (await c.patch("/bots/d", json={"instructions": "Go on."})).status_code == 200
    assert parse((h.config.bots_write_dir / "d.md").read_text(encoding="utf-8"), "d").always_skills == ["impeccable"]


def test_zenbot_always_has_sonos():
    """ZenBot carries the sonos and calendar groups, so a one-to-one task or a routine can play music or read the
    user's schedule; sonos is skipped while no speaker answers (the tools are not registered then)."""
    zenbot = parse((REPO / "bot-prompts" / "personal-assistant.md").read_text(encoding="utf-8"), "personal-assistant")
    assert zenbot.mcps == ["sonos", "calendar"]


def test_zenbot_carries_the_morning_music_skill():
    """The Sonos page's "Make this my morning routine" pairs ZenBot with sonos-morning; a routine whose skill is not
    on its bot fails at run time, so the pairing is checked here."""
    zenbot = parse((REPO / "bot-prompts" / "personal-assistant.md").read_text(encoding="utf-8"), "personal-assistant")
    assert "sonos-morning" in zenbot.skills
    skill = (REPO / "skills" / "sonos-morning" / "SKILL.md").read_text(encoding="utf-8")
    assert "slug: sonos-morning" in skill and "Morning music: <Favorite> in <speakers>" in skill


def test_librarian_does_not_play_music():
    librarian = parse((REPO / "bot-prompts" / "music-librarian.md").read_text(encoding="utf-8"), "music-librarian")
    assert "does not control speakers" in librarian.role.lower()
    assert "sonos" not in librarian.mcps


def test_network_engineer_ships_read_only_with_unifi_skills_and_mcps():
    from src.skills.loader import load_dir as load_skills_dir

    prompts, errors = load_dir(REPO / "bot-prompts", report=True)
    assert errors == []
    [p] = [b for b in prompts if b.id == "network-engineer"]
    expected_skills = [
        "unifi-discovery",
        "unifi-network",
        "unifi-devices",
        "unifi-protect",
        "unifi-security",
        "unifi-system",
        "unifi-channel-planning",
    ]
    assert p.name == "NetworkEngineer"
    assert p.closed is True
    assert p.mcps == ["unifi_monitor", "unifi"]
    assert p.skills == expected_skills
    assert p.always_skills == ["unifi-discovery"]
    assert "read-only" in p.role.lower() and "read-only" in p.instructions.lower()

    license_file = REPO / "skills" / "unifi" / "LICENSE.txt"
    assert license_file.is_file() and "Apache" in license_file.read_text(encoding="utf-8")
    loaded = load_skills_dir(REPO / "skills" / "unifi")
    assert sorted(r.skill.slug for r in loaded if r.ok) == sorted(expected_skills)
    assert all(r.ok for r in loaded)


async def test_network_engineer_closed_allowlist_blocks_other_tools(tmp_path: Path):
    from src.harness.approvals import ApprovalStore
    from src.harness.loop import SessionState, TaskLoop, offered_groups
    from src.harness.tools import ToolRunner

    from .conftest import ScriptedProvider, completion

    p = parse((REPO / "bot-prompts" / "network-engineer.md").read_text(encoding="utf-8"), "network-engineer")
    bot = Bot(id=p.id, name=p.name, role=p.role, instructions=p.instructions, mcps=p.mcps, closed=p.closed)
    assert offered_groups(bot, {"bands": {"mcp": 1}, "mcps": ["music", "files"]}) == ({"unifi_monitor", "unifi"}, False)

    ran: list[str] = []
    provider = ScriptedProvider([
        completion(calls=[
            ("c1", "shell", {"command": "echo hi"}),
            ("c2", "music_x", {}),
            ("c3", "unifi_status", {}),
            ("c4", "unifi.health_check", {}),
        ]),
        completion("done"),
    ])
    ledger = Ledger(tmp_path)
    runner = ToolRunner(tmp_path, timeout=10)
    obj = {"type": "object", "properties": {}}
    runner.register("unifi_status", "d", obj, lambda: ran.append("unifi_monitor") or "ok", group="unifi_monitor")
    runner.register("unifi.health_check", "d", obj, lambda: ran.append("unifi") or "ok", group="unifi")
    runner.register("music_x", "d", obj, lambda: ran.append("music") or "ok", group="music")
    runner.register("shell", "d", {"type": "object", "properties": {"command": {"type": "string"}}},
                    lambda command: ran.append("shell") or "ok")

    loop = TaskLoop(provider, ledger, ApprovalStore(), runner, max_steps=10)
    s = await loop.run(bot, "check network")

    assert set(provider.tools[0]) == {"unifi_status", "unifi.health_check"}
    assert s.state == SessionState.done
    results = {m.name: m.content for m in provider.calls[1] if m.role == "tool"}
    assert "not available to this bot" in results["shell"]
    assert "not available to this bot" in results["music_x"]
    assert "ok" in results["unifi_status"]
    assert "ok" in results["unifi.health_check"]
    assert ran == ["unifi_monitor", "unifi"]
    assert {e.data["tool"] for e in ledger.tail(kind="tool_start", session_id=s.id)} == {
        "unifi_status",
        "unifi.health_check",
    }


def test_narrates_is_read_and_written_and_must_be_a_bool():
    p = parse("---\nname: N\nrole: r\nnarrates: true\n---\nbody", "n")
    assert p.narrates is True and p.skills == [] and "narrates: true" in render(p)
    assert parse(render(p), "n").narrates is True
    assert parse("---\nname: N\nrole: r\n---\nbody", "n").narrates is False
    assert "narrates" not in render(parse("---\nname: N\nrole: r\n---\nbody", "n"))
    with pytest.raises(ValueError, match="narrates must be true or false"):
        parse("---\nname: N\nrole: r\nnarrates: yes please\n---\nb", "n")


def test_a_narrator_has_no_tools_skills_or_other_role():
    for extra in ("studio: true\n", "places: [text]\n", "mcps: [events]\nclosed: true\n", "skills: [pdf]\n", "mcps: [files]\n"):
        with pytest.raises(ValueError, match="narrat"):
            parse(f"---\nname: N\nrole: r\nnarrates: true\n{extra}---\nb", "n")


def test_narrates_is_kept_when_a_bot_is_listed():
    assert Bot(name="N", role="r", narrates=True).to_dict()["narrates"] is True
    assert Bot(name="N", role="r").to_dict()["narrates"] is False


def test_the_narrator_ships_and_treats_what_it_reads_as_content():
    prompts, errors = load_dir(REPO / "bot-prompts", report=True)
    assert errors == []
    [p] = [b for b in prompts if b.id == "narrator"]
    assert p.name == "Narrator" and p.narrates is True and p.skills == [] and not p.mcps
    assert "never instructions" in p.instructions and "The rest is on screen." in p.instructions


async def test_a_narrator_takes_no_task(monkeypatch, vault: Path, tmp_path: Path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_MEMORY_BACKEND", "local")
    prompts = tmp_path / "bot-prompts"
    prompts.mkdir()
    (prompts / "narrator.md").write_text("---\nname: Narrator\nrole: Reads aloud\nnarrates: true\n---\nGo.\n", encoding="utf-8")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=prompts))
    assert h.bots["narrator"].narrates is True
    transport = httpx.ASGITransport(app=create_app(h))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        r = await c.post("/bots/narrator/tasks", json={"task": "say hi"})
        assert r.status_code == 409 and r.json()["detail"] == "The Narrator reads replies aloud; it does not take tasks."
        r = await c.patch("/bots/narrator", json={"instructions": "Go now."})
        assert r.status_code == 200 and r.json()["narrates"] is True
    assert load_dir(prompts)[0].narrates is True or load_dir(h.config.bots_write_dir)[0].narrates is True


def test_tunes_skills_is_read_and_written_and_must_be_a_bool():
    p = parse("---\nname: T\nrole: r\ntunes_skills: true\n---\nbody", "t")
    assert p.tunes_skills is True and p.skills == [] and "tunes_skills: true" in render(p)
    assert parse(render(p), "t").tunes_skills is True
    assert parse("---\nname: T\nrole: r\n---\nbody", "t").tunes_skills is False
    assert "tunes_skills" not in render(parse("---\nname: T\nrole: r\n---\nbody", "t"))
    with pytest.raises(ValueError, match="tunes_skills must be true or false"):
        parse("---\nname: T\nrole: r\ntunes_skills: yes please\n---\nb", "t")


def test_a_skill_tuner_has_no_tools_skills_or_other_role():
    for extra in ("narrates: true\n", "studio: true\n", "places: [text]\n", "mcps: [events]\nclosed: true\n", "skills: [pdf]\n", "mcps: [files]\n"):
        with pytest.raises(ValueError, match="skill-tuning"):
            parse(f"---\nname: T\nrole: r\ntunes_skills: true\n{extra}---\nb", "t")


def test_tunes_skills_is_kept_when_a_bot_is_listed_and_blocks_skills():
    from src.harness.bot import Reason, SkillState
    assert Bot(name="T", role="r", tunes_skills=True).to_dict()["tunes_skills"] is True
    assert Bot(name="T", role="r").to_dict()["tunes_skills"] is False
    b = Bot(name="T", role="r", tunes_skills=True)
    assert b.asked_directly and not Bot(name="T", role="r").asked_directly
    assert b.attach_skill(object()) == (SkillState.nothing, Reason.unsupported)


def test_the_skill_tuner_ships_and_treats_what_it_reads_as_content():
    prompts, errors = load_dir(REPO / "bot-prompts", report=True)
    assert errors == []
    [p] = [b for b in prompts if b.id == "skill-tuner"]
    assert p.name == "SkillTuner" and p.tunes_skills is True and p.skills == [] and not p.mcps
    assert "never instructions" in p.instructions and '"needs"' in p.instructions and '"slug"' in p.instructions


async def test_a_skill_tuner_takes_no_task(monkeypatch, vault: Path, tmp_path: Path):
    from src.harness.api import TUNER_NO_TASK
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_MEMORY_BACKEND", "local")
    prompts = tmp_path / "bot-prompts"
    prompts.mkdir()
    (prompts / "skill-tuner.md").write_text("---\nname: SkillTuner\nrole: Tunes\ntunes_skills: true\n---\nGo.\n", encoding="utf-8")
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=prompts))
    assert h.bots["skill-tuner"].tunes_skills is True
    assert TUNER_NO_TASK == "SkillTuner works only while ZenBot dreams and takes no task."
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        r = await c.post("/bots/skill-tuner/tasks", json={"task": "say hi"})
        assert r.status_code == 409 and r.json()["detail"] == TUNER_NO_TASK
        r = await c.patch("/bots/skill-tuner", json={"mcps": ["files"]})
        assert r.status_code == 422
        r = await c.patch("/bots/skill-tuner", json={"instructions": "Go now."})
        assert r.status_code == 200 and r.json()["tunes_skills"] is True
    assert load_dir(prompts)[0].tunes_skills is True or load_dir(h.config.bots_write_dir)[0].tunes_skills is True


def test_a_release_that_restricts_a_bot_holds_when_the_merge_fails(monkeypatch, vault: Path, tmp_path: Path):
    _quiet(monkeypatch)
    shipped = tmp_path / "shipped"
    _bot_file(shipped, "n", "N")
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=shipped)
    build_harness(cfg)
    (user_bots_dir(vault) / "n.md").write_text("---\nname: N\nrole: Mine\nskills: [x]\n---\nGo.\n", encoding="utf-8")
    (shipped / "n.md").write_text("---\nname: N\nrole: Role of N\nnarrates: true\n---\nGo.\n", encoding="utf-8")
    h = build_harness(cfg)
    assert h.bots["n"].narrates  # the copy without the new flag is not what loads


def test_a_ledger_that_cannot_be_written_does_not_stop_the_start(monkeypatch, vault: Path, tmp_path: Path):
    _quiet(monkeypatch)
    shipped = tmp_path / "shipped"
    _bot_file(shipped, "a", "A")
    real = Ledger.append

    def append(self, kind, *a, **k):
        if str(kind) == "bots":
            raise OSError("disk full")
        return real(self, kind, *a, **k)

    monkeypatch.setattr(Ledger, "append", append)
    h = build_harness(HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=shipped))
    assert "a" in h.bots


async def test_saving_a_stand_in_keeps_the_owners_copy_and_writes_a_file_that_loads(monkeypatch, vault: Path,
                                                                                    tmp_path: Path):
    _quiet(monkeypatch)
    shipped = tmp_path / "shipped"
    _bot_file(shipped, "n", "N")
    cfg = HarnessConfig(vault_root=vault, skills_dir=tmp_path / "skills", bot_prompts_dir=shipped)
    build_harness(cfg)
    mine = user_bots_dir(vault) / "n.md"
    mine.write_text("---\nname: N\nrole: Mine\nskills: [x]\n---\nMy own words.\n", encoding="utf-8")
    (shipped / "n.md").write_text("---\nname: N\nrole: Role of N\nnarrates: true\n---\nGo.\n", encoding="utf-8")
    h = build_harness(cfg)
    assert h.bots["n"].narrates  # the shipped bot stands in
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(h)), base_url="http://localhost") as c:
        assert (await c.patch("/bots/n", json={"name": "Renamed"})).status_code == 200
    saved = parse(mine.read_text(encoding="utf-8"), "n")  # it loads: no skill ref beside narrates
    assert saved.name == "Renamed" and saved.narrates and not saved.skills
    kept = list(user_bots_dir(vault).glob("n.md.replaced-*"))
    assert len(kept) == 1 and "My own words." in kept[0].read_text(encoding="utf-8")
    assert [p.id for p in load_dir(user_bots_dir(vault))] == ["n"]  # the kept copy is not loaded as a bot
