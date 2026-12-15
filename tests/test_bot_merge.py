"""The three-way merge of one bot prompt: shipped (the new release), base (the shipped file last merged), owner (the
copy in <vault>-bots/)."""

from __future__ import annotations

from src.harness.bot_merge import merge_lines, merge_list, merge_prompt
from src.harness.bot_prompts import BotPrompt


def test_release_only_change_is_applied():
    assert merge_lines("a\nb\nc", "a\nb\nc", "a\nB\nc") == ("a\nB\nc", False)


def test_owner_only_change_is_kept():
    assert merge_lines("a\nb\nc", "a\nX\nc", "a\nb\nc") == ("a\nX\nc", False)


def test_changes_on_different_lines_both_land():
    assert merge_lines("a\nb\nc\nd\ne", "A\nb\nc\nd\ne", "a\nb\nc\nd\nE") == ("A\nb\nc\nd\nE", False)


def test_lines_added_on_each_side_at_different_places_both_land():
    assert merge_lines("a\nb\nc\nd", "a\nnew\nb\nc\nd", "a\nb\nc\nd\nend") == ("a\nnew\nb\nc\nd\nend", False)


def test_a_clash_keeps_the_owners_lines():
    assert merge_lines("a\nb\nc", "a\nX\nc", "a\nY\nc") == ("a\nX\nc", True)
    assert merge_lines("a\nb\nc\nd\ne", "a\nX\nc\nd\ne", "a\nY\nc\nd\nE") == ("a\nX\nc\nd\nE", True)


def test_the_same_change_on_both_sides_is_no_clash():
    assert merge_lines("a\nb\nc", "a\nZ\nc", "a\nZ\nc") == ("a\nZ\nc", False)


def test_lists_add_what_the_release_adds_and_drop_what_it_drops():
    assert merge_list(["a", "b"], ["a", "b", "tuned"], ["a", "c"]) == ["a", "c", "tuned"]


def test_lists_keep_the_owners_removals():
    assert merge_list(["a", "b"], ["a"], ["a", "b", "c"]) == ["a", "c"]


def test_lists_hold_no_repeats_when_both_sides_add_one_item():
    assert merge_list(["a"], ["a", "x"], ["a", "x"]) == ["a", "x"]


def test_lists_with_none_follow_the_owner_if_changed():
    assert merge_list(None, ["x"], ["y"]) == ["x"]
    assert merge_list(None, None, ["y"]) == ["y"]
    assert merge_list(["y"], None, ["z"]) is None


def _p(**kw) -> BotPrompt:
    base = {"id": "b", "name": "Bot", "role": "Helps.", "instructions": "Do it.", "skills": ["s"], "mcps": None}
    base.update(kw)
    return BotPrompt(**base)


def test_name_follows_the_owner_only_if_changed():
    merged, _ = merge_prompt(_p(name="New"), _p(), _p())
    assert merged.name == "New"
    merged, _ = merge_prompt(_p(name="New"), _p(), _p(name="Mine"))
    assert merged.name == "Mine"


def test_flags_always_come_from_shipped():
    merged, _ = merge_prompt(_p(closed=True, mcps=["events"]), _p(), _p())
    assert merged.closed is True and merged.mcps == ["events"]
    merged, _ = merge_prompt(_p(), _p(studio=True), _p(studio=True))
    assert merged.studio is False


def test_merge_prompt_merges_every_field_and_keeps_the_owners_id():
    shipped = _p(role="Helps more.", instructions="Do it.\nThen check.", skills=["s", "new"])
    owner = _p(id="b", skills=["s", "tuned"])
    merged, clashed = merge_prompt(shipped, _p(), owner)
    assert (merged.id, merged.role, merged.instructions, merged.skills, clashed) == (
        "b", "Helps more.", "Do it.\nThen check.", ["s", "new", "tuned"], False)


def test_merge_prompt_reports_a_clash_in_role_or_instructions():
    _, clashed = merge_prompt(_p(role="Theirs."), _p(), _p(role="Mine."))
    assert clashed
    merged, clashed = merge_prompt(_p(instructions="Theirs."), _p(), _p(instructions="Mine."))
    assert clashed and merged.instructions == "Mine."


def test_tool_groups_unlisted_mean_none_so_a_release_still_adds_them():
    merged, _ = merge_prompt(_p(mcps=["hound"]), _p(mcps=None), _p(mcps=["files"]))
    assert merged.mcps == ["hound", "files"]
    merged, _ = merge_prompt(_p(mcps=["hound"]), _p(mcps=["files"]), _p(mcps=None))
    assert merged.mcps == ["hound"]


def test_always_skills_merge_as_a_set():
    """A release that pins a skill reaches the owner's copy; the owner's own pins and unpins stand."""
    merged, _ = merge_prompt(_p(always_skills=["design-studio", "impeccable"]), _p(), _p())
    assert merged.always_skills == ["design-studio", "impeccable"]
    merged, _ = merge_prompt(_p(always_skills=["a", "b"]), _p(always_skills=["a"]), _p(always_skills=["c"]))
    assert merged.always_skills == ["b", "c"]  # the owner unpinned a and pinned c; the release added b
    merged, _ = merge_prompt(_p(), _p(always_skills=["a"]), _p(always_skills=["a", "c"]))
    assert merged.always_skills == ["c"]  # the release dropped a
