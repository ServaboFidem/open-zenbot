"""The impeccable skill: an adapted copy of pbakaus/impeccable, the Designer's craft layer."""

import re
from pathlib import Path

from src.harness import design_fonts
from src.skills.loader import load_skill

from .conftest import REPO

SKILL = REPO / "skills" / "impeccable"

# Upstream's CLI, its tools and its project files: none of them exist in this harness.
FORBIDDEN = (
    'impeccable"',
    "scripts/",
    "npx ",
    "AskUserQuestion",
    "PRODUCT.md",
    "font-fetch",
    "concept-seed",
    "skill-base-dir",
    "CLAUDE_SKILL_DIR",
    "DESIGN.md",
    "detect --",
)
SHELL = re.compile(r"\bshell\b", re.IGNORECASE)


def _router_files() -> set[str]:
    body = load_skill(SKILL).skill.body
    return set(re.findall(r"`((?:reference/)?[a-z-]+\.md)`", body))


def test_every_file_the_router_names_exists():
    names = _router_files()
    assert {"reference/new-design.md", "reference/craft-floor.md", "reference/self-check.md", "fonts.md"} <= names
    for playbook in ("bolder", "quieter", "distill", "colorize", "typeset", "layout", "delight", "clarify",
                     "harden", "adapt", "onboard", "animate", "polish"):
        assert f"reference/{playbook}.md" in names, playbook
    for name in names:
        assert (SKILL / name).is_file(), name


def test_the_steps_name_the_files_to_read():
    s = load_skill(SKILL).skill
    assert s.slug == "impeccable" and s.access == ["files"] and s.band_width == 0.1
    steps = " ".join(s.steps)
    for name in ("reference/new-design.md", "reference/craft-floor.md", "reference/self-check.md", "fonts.md"):
        assert name in steps, name


def test_no_vendored_file_tells_a_bot_to_run_anything():
    files = [p for p in SKILL.rglob("*") if p.is_file() and p.name != "VENDORED.md"]
    assert len(files) > 15
    for p in files:
        text = p.read_text(encoding="utf-8")
        for word in FORBIDDEN:
            assert word not in text, (p.relative_to(SKILL), word)
        assert not SHELL.search(text), (p.relative_to(SKILL), "shell")


def test_every_adapted_file_names_its_upstream_file():
    for p in (SKILL / "reference").glob("*.md"):
        first = p.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("<!--") and "pbakaus/impeccable" in first, p.name


def test_fonts_md_matches_the_catalogue():
    assert (SKILL / "fonts.md").read_text(encoding="utf-8") == design_fonts.catalog_markdown(REPO / "design-fonts")


def test_the_floor_points_at_the_library_not_the_network():
    floor = (SKILL / "reference" / "craft-floor.md").read_text(encoding="utf-8")
    assert "fonts.md" in floor and "zen-font:" in floor
    assert "Google" not in floor


TYPOGRAPHY = REPO / "skills" / "typography"


def test_design_studio_no_longer_ships_anti_slop():
    assert not (REPO / "skills" / "design-studio" / "references" / "anti-slop.md").exists()
    assert "anti-slop" not in (REPO / "skills" / "design-studio" / "SKILL.md").read_text(encoding="utf-8")


def test_typography_no_longer_routes_to_webfont_loading():
    assert "font-loading-and-performance" not in (TYPOGRAPHY / "SKILL.md").read_text(encoding="utf-8")


def test_typography_recommends_no_overused_or_network_font():
    kept = TYPOGRAPHY / "skills" / "font-loading-and-performance"
    for p in (TYPOGRAPHY / "skills").rglob("*.md"):
        if kept in p.parents:
            continue
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"\bInter\b", text), p
        assert "fonts.googleapis" not in text and "Google Fonts" not in text, p


OVERUSED = ("Fraunces", "Playfair Display", "Cormorant", "Lora", "Crimson", "Newsreader", "Syne",
            "Space Grotesk", "Space Mono", "IBM Plex", "Inter", "DM Sans", "DM Serif", "Outfit",
            "Plus Jakarta Sans", "Instrument Sans")


def test_font_loading_skill_is_unreachable_from_the_rest_of_typography():
    kept = TYPOGRAPHY / "skills" / "font-loading-and-performance"
    for p in TYPOGRAPHY.rglob("*"):
        if not p.is_file() or kept in p.parents or p.name == "VENDORED.md":
            continue
        assert "font-loading-and-performance" not in p.read_text(encoding="utf-8"), p


def test_typography_names_no_overused_face():
    kept = TYPOGRAPHY / "skills" / "font-loading-and-performance"
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in OVERUSED) + r")\b")
    for p in (TYPOGRAPHY / "skills").rglob("*.md"):
        if kept in p.parents:
            continue
        assert not pattern.search(p.read_text(encoding="utf-8")), p
