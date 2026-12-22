"""Bring <vault>-bots/ up to date from the shipped bot-prompts/ at every start.

The harness loads and saves bots only in <vault>-bots/. Each shipped bot is copied in once; after that a release's
change is merged three ways (`bot_merge.merge_prompt`) against the shipped file last merged, kept as
`<vault>-bots/.shipped/<id>.md`, so the owner's edits and the skills SkillTuner attached survive an update. The marker
`.shipped/.synced` is written once every shipped bot has a base: before it, an owner copy of a shipped id is the
owner's edit of that bot; after it, a shipped id with an owner copy and no base is the owner's own bot and is left
alone. Nothing here writes the shipped folder, and nothing here raises for one bot: it is reported and the rest go on.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .bot_merge import merge_prompt
from .bot_prompts import SUFFIX, BotPrompt, parse, render

BASES = ".shipped"
MARKER = ".synced"
LISTS = ("copied", "merged", "clashed", "removed", "kept", "skipped", "invalid", "failed")


@dataclass
class SyncReport:
    copied: list[str] = field(default_factory=list)  # a shipped bot new to this vault
    merged: list[str] = field(default_factory=list)  # a release merged into the owner's copy
    clashed: list[str] = field(default_factory=list)  # merged, but the owner's lines were kept where both changed them
    removed: list[str] = field(default_factory=list)  # dropped by a release, the copy unedited: removed
    kept: list[str] = field(default_factory=list)  # dropped by a release, the copy edited: kept as the owner's own bot
    skipped: list[str] = field(default_factory=list)  # a new shipped id the owner already uses: not installed
    invalid: list[str] = field(default_factory=list)  # the merge would not load: nothing written, tried again next start
    failed: list[str] = field(default_factory=list)  # a file could not be read or written
    fallback: list[BotPrompt] = field(default_factory=list)  # shipped bots to load this run: their copy is missing or unreadable
    source_missing: bool = False  # the shipped folder is missing or holds no bot: nothing done

    def changed(self) -> bool:
        return self.source_missing or any(getattr(self, name) for name in LISTS)

    def counts(self) -> dict:
        """For the ledger: ids and numbers, never prompt text."""
        out: dict = {"source_missing": self.source_missing}
        for name in LISTS:
            ids = list(getattr(self, name))
            out[name], out[f"n_{name}"] = ids, len(ids)
        return out


def _write(path: Path, text: str) -> None:
    """A temporary file in the same folder, renamed into place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path) -> tuple[str, BotPrompt] | None:
    """The file's text and prompt, None when it does not exist; raises when it cannot be read or parsed."""
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    return text, parse(text, path.stem)


def sync(shipped_dir: Path, installed_dir: Path) -> SyncReport:
    report = SyncReport()
    shipped_dir, installed_dir = Path(shipped_dir), Path(installed_dir)
    files = sorted(shipped_dir.glob(f"*{SUFFIX}")) if shipped_dir.is_dir() else []
    shipped: dict[str, tuple[str, BotPrompt]] = {}
    for f in files:
        try:
            read = _read(f)
        except (OSError, ValueError, yaml.YAMLError):
            report.failed.append(f.stem)  # a broken shipped file: its bot is left as it is, never taken as removed
            continue
        if read is not None:
            shipped[f.stem] = read
    if not shipped:
        report.source_missing = True
        return report
    bases = installed_dir / BASES
    first_run = not (bases / MARKER).exists()
    for bot_id, (s_text, s) in shipped.items():
        _one(bot_id, s_text, s, installed_dir / f"{bot_id}{SUFFIX}", bases / f"{bot_id}{SUFFIX}", first_run, report)
    stems = {f.stem for f in files}
    for base_file in sorted(bases.glob(f"*{SUFFIX}")) if bases.is_dir() else []:
        if base_file.stem not in stems:
            _dropped(base_file, installed_dir / base_file.name, report)
    # written only once every shipped bot has a base: an invalid or failed one keeps this a first run
    if first_run and not report.failed and all((bases / f"{i}{SUFFIX}").is_file() for i in shipped):
        try:
            _write(bases / MARKER, "")
        except OSError:
            report.failed.append(MARKER)
    return report


def _one(bot_id: str, s_text: str, s: BotPrompt, owner_file: Path, base_file: Path, first_run: bool,
         report: SyncReport) -> None:
    try:
        owner = _read(owner_file)
    except (OSError, ValueError, yaml.YAMLError):
        report.failed.append(bot_id)
        report.fallback.append(s)  # the harness cannot load the copy: the shipped bot stands in for this run
        return
    lost = False  # a base that cannot be read: never "absent", which would skip the bot or put a deleted copy back
    try:
        base = _read(base_file)
    except (OSError, ValueError, yaml.YAMLError):
        base, lost = None, True
    pending = False  # the release changes what the bot may do, and the owner's copy does not say so yet
    try:
        if owner is None:
            if lost:
                _write(base_file, s_text)  # a copy the owner deleted stays deleted
            elif base is None:
                _write(owner_file, s_text)
                _write(base_file, s_text)
                report.copied.append(bot_id)
            return  # a base and no copy: the owner removed it, and it is not put back
        if base is None:
            if not lost and not first_run and render(owner[1]) == render(s):
                _write(base_file, s_text)  # a copy whose base was never written (a failed write, a crash): adopted
                return
            if not lost and not first_run:
                report.skipped.append(bot_id)  # the owner's own bot under an id a release has just taken
                return
            # the first run, or a lost base: the owner's copy is their edit of this release, merged so it gets the
            # release's flags
            base = (s_text, s)
        elif base[0] == s_text:
            return  # nothing new in the release
        merged, clashed = merge_prompt(s, base[1], owner[1])
        out = render(merged)
        try:
            parse(out, bot_id)
        except ValueError:
            report.invalid.append(bot_id)
            if flags(owner[1]) != flags(s):
                report.fallback.append(s)  # the release changed what the bot may do: its rules hold, not the old copy's
            return
        edited = out != render(owner[1])
        pending = flags(owner[1]) != flags(s)
        if edited:
            _write(owner_file, out)
        pending = False
        _write(base_file, s_text)
        if clashed:
            report.clashed.append(bot_id)
        elif edited:
            report.merged.append(bot_id)
    except OSError:
        report.failed.append(bot_id)
        if pending or not owner_file.is_file():
            report.fallback.append(s)  # no copy, or one without the release's new rules: the shipped bot stands in


def flags(p) -> tuple:
    """What a bot may do, set only in the file: of a BotPrompt or a Bot."""
    return p.studio, tuple(p.places), p.closed, p.narrates, p.tunes_skills, p.tunes_prompts


def _dropped(base_file: Path, owner_file: Path, report: SyncReport) -> None:
    """A release no longer ships this bot: an unedited copy goes, an edited one stays as the owner's own bot."""
    bot_id = base_file.stem
    try:
        base = _read(base_file)
        owner = _read(owner_file)
        if owner is not None:
            if base is not None and render(owner[1]) == render(base[1]):
                owner_file.unlink()
                report.removed.append(bot_id)
            else:
                report.kept.append(bot_id)
        base_file.unlink()
    except (OSError, ValueError, yaml.YAMLError):
        report.failed.append(bot_id)
