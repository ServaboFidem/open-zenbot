"""A three-way merge of one bot prompt: the new shipped file, the shipped file last merged (the base) and the owner's
copy in <vault>-bots/. What only one side changed comes from that side; where both changed the same lines the owner's
lines are kept and the merge reports a clash. As in git, changes to adjacent lines (no unchanged line between them)
count as one change by both sides. No conflict markers are ever written: they would reach the model."""

from __future__ import annotations

from dataclasses import replace
from difflib import SequenceMatcher

from .bot_prompts import BotPrompt


def _matches(base: list[str], side: list[str]) -> dict[int, int]:
    """Each base line kept on that side, by index: base index to side index."""
    out: dict[int, int] = {}
    for blk in SequenceMatcher(None, base, side, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            out[blk.a + k] = blk.b + k
    return out


def merge_lines(base: str, owner: str, shipped: str) -> tuple[str, bool]:
    """A diff3 over lines: the merged text, and whether any lines clashed (the owner's were kept there)."""
    b, o, s = base.splitlines(), owner.splitlines(), shipped.splitlines()
    mo, ms = _matches(b, o), _matches(b, s)
    out: list[str] = []
    clashed = False
    bi = oi = si = 0
    while True:
        j = bi  # the next base line both sides kept: the end of this unstable chunk
        while j < len(b) and not (j in mo and j in ms):
            j += 1
        end = j >= len(b)
        cb, co, cs = b[bi:j], o[oi:len(o) if end else mo[j]], s[si:len(s) if end else ms[j]]
        if co == cb:
            out += cs
        elif cs == cb or co == cs:
            out += co
        else:
            out += co
            clashed = True
        if end:
            break
        out.append(b[j])
        bi, oi, si = j + 1, mo[j] + 1, ms[j] + 1
    return "\n".join(out), clashed


def merge_list(base: list[str] | None, owner: list[str] | None, shipped: list[str] | None) -> list[str] | None:
    """As sets: what the release added is added, what it dropped is dropped, the owner's own changes stand. Shipped
    order first, then the owner's additions. With None on any side (not listed), the owner's value if they changed it."""
    if base is None or owner is None or shipped is None:
        return owner if owner != base else shipped
    out: list[str] = []
    for x in [x for x in shipped if not (x in base and x not in owner)] + [x for x in owner if x not in base]:
        if x not in out:
            out.append(x)
    return out


def merge_prompt(shipped: BotPrompt, base: BotPrompt, owner: BotPrompt) -> tuple[BotPrompt, bool]:
    """The merged prompt (the owner's id) and whether the role or instructions clashed. The flags set only in the file
    (studio, places, closed, narrates, tunes_skills, tunes_prompts) always come from shipped."""
    role, role_clash = merge_lines(base.role, owner.role, shipped.role)
    text, text_clash = merge_lines(base.instructions, owner.instructions, shipped.instructions)
    merged = replace(shipped, id=owner.id, name=owner.name if owner.name != base.name else shipped.name,
                     role=role, instructions=text, places=list(shipped.places),
                     skills=merge_list(base.skills, owner.skills, shipped.skills),
                     always_skills=merge_list(base.always_skills, owner.always_skills, shipped.always_skills) or [],
                     # no tool groups is written with no `mcps` line: unlisted and empty are one thing here
                     mcps=merge_list(base.mcps or [], owner.mcps or [], shipped.mcps or []) or None)
    return merged, role_clash or text_clash
