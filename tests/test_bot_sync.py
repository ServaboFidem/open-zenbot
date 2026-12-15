"""Bringing <vault>-bots/ up to date from the shipped bot-prompts/ at start."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.harness import bot_sync
from src.harness.bot_prompts import parse
from src.harness.bot_sync import sync


def _write(folder: Path, bot_id: str, name: str = "Bot", skills: list[str] | None = None, body: str = "Do it.",
           role: str = "Helps.", extra: str = "") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"{bot_id}.md"
    f.write_text(f"---\nname: {name}\nrole: {role}\nskills: [{', '.join(skills or [])}]\n{extra}---\n{body}\n",
                 encoding="utf-8")
    return f


def _read(f: Path):
    return parse(f.read_text(encoding="utf-8"), f.stem)


def _snapshot(folder: Path) -> dict[str, tuple[int, bytes]]:
    return {str(p.relative_to(folder)): (p.stat().st_mtime_ns, p.read_bytes()) for p in folder.rglob("*") if p.is_file()}


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / "shipped", tmp_path / "vault-bots"


def test_a_fresh_vault_gets_every_shipped_bot_and_a_base(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    _write(shipped, "b")
    report = sync(shipped, installed)
    assert report.copied == ["a", "b"]
    assert (installed / "a.md").is_file() and (installed / "b.md").is_file()
    assert (installed / ".shipped" / "a.md").is_file() and (installed / ".shipped" / "b.md").is_file()
    assert (installed / ".shipped" / ".synced").is_file()


def test_an_unchanged_release_writes_nothing(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    sync(shipped, installed)
    before = _snapshot(installed)
    report = sync(shipped, installed)
    assert not report.changed()
    assert _snapshot(installed) == before


def test_release_merges_and_keeps_a_skilltuner_skill(dirs):
    shipped, installed = dirs
    _write(shipped, "a", skills=["s"], body="Do it.")
    sync(shipped, installed)
    _write(installed, "a", skills=["s", "tuned"], body="Do it.")
    _write(shipped, "a", skills=["s", "new"], body="Do it.\nThen check.")
    report = sync(shipped, installed)
    mine = _read(installed / "a.md")
    assert mine.instructions == "Do it.\nThen check." and mine.skills == ["s", "new", "tuned"]
    assert (installed / ".shipped" / "a.md").read_text(encoding="utf-8") == (shipped / "a.md").read_text(encoding="utf-8")
    assert report.merged == ["a"] and report.clashed == []


def test_a_clash_keeps_the_owners_text_and_advances_the_base(dirs):
    shipped, installed = dirs
    _write(shipped, "a", body="Do it.")
    sync(shipped, installed)
    _write(installed, "a", body="Do it my way.")
    _write(shipped, "a", body="Do it their way.")
    report = sync(shipped, installed)
    assert report.clashed == ["a"]
    assert _read(installed / "a.md").instructions == "Do it my way."
    assert _read(installed / ".shipped" / "a.md").instructions == "Do it their way."
    assert not sync(shipped, installed).changed()


def test_first_run_takes_an_existing_copy_as_the_owners_edit(dirs):
    shipped, installed = dirs
    _write(shipped, "a", skills=["s"], role="Helps.")
    _write(installed, "a", skills=["s", "tuned"], role="Helps me.")
    report = sync(shipped, installed)
    mine = _read(installed / "a.md")
    assert mine.role == "Helps me." and mine.skills == ["s", "tuned"]
    assert "a" not in report.skipped
    assert (installed / ".shipped" / "a.md").is_file() and (installed / ".shipped" / ".synced").is_file()


def test_a_new_shipped_id_the_owner_already_uses_is_skipped(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    sync(shipped, installed)
    mine = _write(installed, "x", name="My own X")
    before = mine.read_bytes()
    _write(shipped, "x", name="Shipped X")
    report = sync(shipped, installed)
    assert report.skipped == ["x"]
    assert mine.read_bytes() == before
    assert not (installed / ".shipped" / "x.md").exists()


def test_a_first_run_cut_short_is_a_first_run_again(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    _write(shipped, "b", role="Helps.")
    _write(installed / ".shipped", "a")
    _write(installed, "a")
    _write(installed, "b", role="Helps me.")
    report = sync(shipped, installed)
    assert "b" not in report.skipped
    assert _read(installed / "b.md").role == "Helps me."
    assert (installed / ".shipped" / "b.md").is_file() and (installed / ".shipped" / ".synced").is_file()


def test_a_bot_the_release_drops(dirs):
    shipped, installed = dirs
    _write(shipped, "keep")
    _write(shipped, "plain")
    _write(shipped, "edited")
    sync(shipped, installed)
    _write(installed, "edited", role="Mine now.")
    (shipped / "plain.md").unlink()
    (shipped / "edited.md").unlink()
    report = sync(shipped, installed)
    assert report.removed == ["plain"] and report.kept == ["edited"]
    assert not (installed / "plain.md").exists() and (installed / "edited.md").is_file()
    assert not (installed / ".shipped" / "plain.md").exists() and not (installed / ".shipped" / "edited.md").exists()


def test_a_copy_the_owner_deleted_is_not_put_back(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    sync(shipped, installed)
    (installed / "a.md").unlink()
    _write(shipped, "a", role="Helps more.")
    report = sync(shipped, installed)
    assert not (installed / "a.md").exists()
    assert report.copied == [] and report.merged == []


def test_a_merge_that_does_not_parse_changes_nothing(dirs):
    shipped, installed = dirs
    _write(shipped, "n", skills=[])
    sync(shipped, installed)
    mine = _write(installed, "n", skills=["x"])
    base = installed / ".shipped" / "n.md"
    before = (mine.read_bytes(), base.read_bytes())
    _write(shipped, "n", skills=[], extra="narrates: true\n")
    report = sync(shipped, installed)
    assert report.invalid == ["n"]
    assert (mine.read_bytes(), base.read_bytes()) == before
    # the release changed what the bot may do: its rules hold this run, not the older copy's
    assert [p.id for p in report.fallback] == ["n"] and report.fallback[0].narrates


def test_an_invalid_merge_that_changes_no_flag_keeps_the_copy(dirs, monkeypatch):
    shipped, installed = dirs
    _write(shipped, "n")
    sync(shipped, installed)
    _write(installed, "n", body="Mine.")
    _write(shipped, "n", role="Helps more.")
    real = bot_sync.parse
    monkeypatch.setattr(bot_sync, "parse", lambda text, i: (_ for _ in ()).throw(ValueError("no"))
                        if "Helps more." in text and "Mine." in text else real(text, i))
    report = sync(shipped, installed)
    assert report.invalid == ["n"] and report.fallback == []


def test_a_missing_or_empty_shipped_folder_changes_nothing(dirs, tmp_path: Path):
    shipped, installed = dirs
    _write(installed, "a")
    before = _snapshot(installed)
    assert sync(tmp_path / "nowhere", installed).source_missing
    shipped.mkdir()
    assert sync(shipped, installed).source_missing
    assert _snapshot(installed) == before


def test_a_copy_that_cannot_be_written_falls_back_to_shipped(dirs, monkeypatch):
    shipped, installed = dirs
    _write(shipped, "a")
    _write(shipped, "b", name="Shipped B")
    real = bot_sync._write

    def refuse_b(path: Path, text: str) -> None:
        if path.name == "b.md":
            raise OSError("disk full")
        real(path, text)

    monkeypatch.setattr(bot_sync, "_write", refuse_b)
    report = sync(shipped, installed)
    assert report.failed == ["b"] and [p.id for p in report.fallback] == ["b"]
    assert report.copied == ["a"]
    assert not (installed / ".shipped" / ".synced").exists()


def test_an_unreadable_owner_copy_is_reported_and_left_alone(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    sync(shipped, installed)
    bad = installed / "a.md"
    bad.write_text("not a bot file", encoding="utf-8")
    _write(shipped, "a", role="Helps more.")
    report = sync(shipped, installed)
    assert report.failed == ["a"]
    assert bad.read_text(encoding="utf-8") == "not a bot file"


def test_counts_name_ids_and_numbers_only(dirs):
    shipped, installed = dirs
    _write(shipped, "a", body="A secret plan.")
    counts = sync(shipped, installed).counts()
    assert counts["copied"] == ["a"] and counts["n_copied"] == 1
    assert "secret" not in repr(counts)


def test_an_invalid_merge_on_the_first_run_is_tried_again_not_skipped(dirs):
    shipped, installed = dirs
    _write(shipped, "n", skills=[], extra="narrates: true\n")
    _write(installed, "n", skills=["x"])
    assert sync(shipped, installed).invalid == ["n"]
    assert not (installed / ".shipped" / ".synced").exists()
    report = sync(shipped, installed)
    assert report.invalid == ["n"] and report.skipped == []


def test_a_new_bot_whose_base_write_failed_is_adopted_next_start(dirs, monkeypatch):
    shipped, installed = dirs
    _write(shipped, "a")
    sync(shipped, installed)
    _write(shipped, "new", body="Do it.")
    real = bot_sync._write

    def refuse_base(path: Path, text: str) -> None:
        if path.parent.name == ".shipped" and path.name == "new.md":
            raise OSError("disk full")
        real(path, text)

    monkeypatch.setattr(bot_sync, "_write", refuse_base)
    assert sync(shipped, installed).failed == ["new"]
    monkeypatch.setattr(bot_sync, "_write", real)
    report = sync(shipped, installed)
    assert report.skipped == [] and (installed / ".shipped" / "new.md").is_file()
    _write(shipped, "new", body="Do it.\nThen check.")
    assert sync(shipped, installed).merged == ["new"]
    assert _read(installed / "new.md").instructions == "Do it.\nThen check."


def test_an_unreadable_base_is_replaced_by_the_release_and_the_copy_kept(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    sync(shipped, installed)
    mine = _write(installed, "a", body="My way.")
    base = installed / ".shipped" / "a.md"
    base.write_text("---\n: : broken\n", encoding="utf-8")
    _write(shipped, "a", role="Helps more.")
    report = sync(shipped, installed)
    assert report.skipped == [] and report.failed == []
    assert _read(mine).instructions == "My way."  # taken as the owner's edit of this release, as on a first run
    assert base.read_text(encoding="utf-8") == (shipped / "a.md").read_text(encoding="utf-8")
    _write(shipped, "a", role="Helps more.", skills=["s"])
    report = sync(shipped, installed)  # the next release merges against a good base again
    assert report.merged == ["a"]
    assert (_read(mine).skills, _read(mine).instructions) == (["s"], "My way.")


def test_an_unreadable_base_does_not_bring_back_a_deleted_copy(dirs):
    shipped, installed = dirs
    _write(shipped, "a")
    sync(shipped, installed)
    (installed / "a.md").unlink()
    (installed / ".shipped" / "a.md").write_text("---\n: : broken\n", encoding="utf-8")
    report = sync(shipped, installed)
    assert report.copied == [] and not (installed / "a.md").exists()
    assert _read(installed / ".shipped" / "a.md").name == "Bot"


def test_an_unreadable_base_still_brings_the_releases_flags_to_the_copy(dirs):
    shipped, installed = dirs
    _write(shipped, "a", skills=[])
    sync(shipped, installed)
    mine = _write(installed, "a", skills=[], body="My way.")
    (installed / ".shipped" / "a.md").write_text("---\n: : broken\n", encoding="utf-8")
    _write(shipped, "a", skills=[], extra="narrates: true\n")
    report = sync(shipped, installed)
    assert report.failed == [] and report.invalid == []
    assert _read(mine).narrates and _read(mine).instructions == "My way."


def test_a_restriction_that_cannot_be_written_to_the_copy_is_loaded_from_shipped(dirs, monkeypatch):
    shipped, installed = dirs
    _write(shipped, "a", skills=[])
    sync(shipped, installed)
    _write(installed, "a", skills=[], body="My way.")
    _write(shipped, "a", skills=[], extra="narrates: true\n")
    real = bot_sync._write

    def refuse_copy(path, text):
        if path.parent == installed:
            raise OSError("read-only")
        real(path, text)

    monkeypatch.setattr(bot_sync, "_write", refuse_copy)
    report = sync(shipped, installed)
    assert report.failed == ["a"]
    assert [p.id for p in report.fallback] == ["a"] and report.fallback[0].narrates


def test_a_base_that_cannot_be_written_keeps_the_merged_copy(dirs, monkeypatch):
    shipped, installed = dirs
    _write(shipped, "a", skills=[])
    sync(shipped, installed)
    mine = _write(installed, "a", skills=[], body="My way.")
    _write(shipped, "a", skills=[], extra="narrates: true\n")
    real = bot_sync._write

    def refuse_base(path, text):
        if path.parent.name == ".shipped":
            raise OSError("read-only")
        real(path, text)

    monkeypatch.setattr(bot_sync, "_write", refuse_base)
    report = sync(shipped, installed)
    assert report.failed == ["a"] and report.fallback == []
    assert _read(mine).narrates  # the copy took the release, so it is what loads
