import json

import pytest

from src.harness.design_parts import PartRefused
from src.harness.design_tweaks import Knob, apply, fmt, knobs, knobs_of, view

PAGE = '''<html><head><style data-zen-tweaks>
:root {
  --accent: #2f6feb;
  --radius: 8px;
}
</style>
<script type="application/json" data-zen-tweaks>
{"tweaks": [{"var": "--accent", "label": "Accent", "type": "color"},
 {"var": "--radius", "label": "Corner radius", "type": "range", "min": 0, "max": 24, "step": 1, "unit": "px"}]}
</script></head><body><p data-zen-id="a">Hi</p></body></html>'''

ACCENT = {"var": "--accent", "label": "Accent", "type": "color"}
RADIUS = {"var": "--radius", "label": "Radius", "type": "range", "min": 0, "max": 24,
          "step": 1, "unit": "px"}
CSS = ":root {\n  --accent: #2f6feb;\n  --radius: 8px;\n}"


def page(tweaks, css=CSS, raw=None, extra=""):
    manifest = raw if raw is not None else json.dumps({"tweaks": tweaks})
    return (f'<html><head><style data-zen-tweaks>\n{css}\n</style>{extra}'
            f'<script type="application/json" data-zen-tweaks>{manifest}</script>'
            '</head><body></body></html>')


def test_knobs_are_read_with_their_current_values():
    a, r = knobs(PAGE)
    assert (a.var, a.type, a.value) == ("--accent", "color", "#2f6feb")
    assert (r.var, r.min, r.max, r.unit, r.value) == ("--radius", 0, 24, "px", "8")
    assert PAGE[a.span[0]:a.span[1]] == "#2f6feb"


def test_apply_changes_only_the_value_spans():
    out = apply(PAGE, knobs(PAGE), {"--accent": "#C2410C", "--radius": 12})
    assert out == PAGE.replace("#2f6feb", "#c2410c").replace("8px", "12px")


def test_apply_refuses_a_name_that_is_no_knob():
    with pytest.raises(PartRefused):
        apply(PAGE, knobs(PAGE), {"--nope": 1})


def test_view_gives_numbers_for_ranges():
    v = view(knobs(PAGE))
    assert v[0]["value"] == "#2f6feb" and v[1]["value"] == 8 and v[1]["unit"] == "px"


@pytest.mark.parametrize("value", [
    "12px; color: red", "red", "#fff", float("nan"), float("inf"), 10**400, -(10**400), 25, -1, True, None, "12"])
def test_a_bad_range_value_is_refused(value):
    with pytest.raises(PartRefused):
        fmt(knobs(PAGE)[1], value)


@pytest.mark.parametrize("value", ["red", "#fff", None, 12, "12px; color: red", "#c2410c; x", True])
def test_a_bad_colour_value_is_refused(value):
    with pytest.raises(PartRefused):
        fmt(knobs(PAGE)[0], value)


def test_good_values_are_formatted():
    accent, radius = knobs(PAGE)
    assert fmt(accent, "#C2410C") == "#c2410c"
    assert fmt(radius, 12) == "12px" and fmt(radius, 12.0) == "12px"
    assert fmt(radius, 1.5) == "1.5px"


def small_knob():
    tiny = {"var": "--tiny", "label": "Tiny", "type": "range", "min": 0.0000001,
            "max": 0.000002, "step": 0.0000001, "unit": ""}
    (k,) = knobs(page([tiny], css=":root {\n  --tiny: 0.000001;\n}"))
    return k


def test_a_small_value_is_written_as_the_number_it_is():
    k = small_knob()
    assert k.value == "0.000001"
    assert fmt(k, 0.0000004) == "0.0000004"
    assert "e" not in fmt(k, 0.0000001)


def test_float_noise_is_rounded_to_twelve_places_and_whole_floats_stay_whole():
    _, radius = knobs(PAGE)
    assert fmt(radius, 0.1 + 0.2) == "0.3px"
    assert fmt(radius, 7.0) == "7px" and fmt(radius, 0) == "0px"


def test_a_value_that_cannot_be_written_in_range_is_refused():
    k = Knob("--tiny", "Tiny", "range", 4e-13, 6e-13, 1e-13, "", "5e-13", (0, 0))
    with pytest.raises(PartRefused):  # 12 places round 5e-13 to 0, out of range
        fmt(k, 5e-13)
    css = ":root {\n  --tiny: 0.0000000000005;\n}"
    tiny = {"var": "--tiny", "label": "Tiny", "type": "range", "min": 4e-13, "max": 6e-13}
    assert knobs(page([tiny], css=css)) == []  # its value could not be written back
    wide = {**RADIUS, "min": 0, "max": 10**15, "unit": ""}
    (big,) = knobs(page([wide], css=":root {\n  --radius: 8;\n}"))
    with pytest.raises(PartRefused):
        fmt(big, 10**13)


def bad(**kw):
    return {**RADIUS, **kw}


@pytest.mark.parametrize("broken", [
    page(None, raw="not json"),
    page(None, raw='{"tweaks": "x"}'),
    page([bad(var="--Radius")]),
    page([bad(var="radius")]),
    page([bad(type="slider")]),
    page([bad(unit="vh")]),
    page([bad(min=5, max=5)]),
    page([bad(min=9, max=2)]),
    page([bad(min=True)]),
    page([bad()], css=":root {\n --radius: 8px;\n --radius: 9px;\n}"),
    page([bad()], css=":root {\n --other: 1px;\n}\n.a { --radius: 8px; }"),
    page([bad()], css=":root {\n --radius: calc(1px);\n}"),
    page([bad()], css=":root {\n --radius: 30px;\n}"),
    page([bad()], css=":root {\n --radius: 8em;\n}"),
    page([bad()], css=".a { --radius: 8px; }"),
    page([bad()], css=":root {\n --a: 1px;\n}\n:root {\n --radius: 8px;\n}"),
    page([bad(label="")]),
    page([ACCENT], css=":root {\n --accent: red;\n}"),
    page(["x", 3]),
])
def test_a_knob_that_does_not_hold_is_dropped(broken):
    assert knobs(broken) == []


def test_the_repeated_var_and_the_ninth_knob_are_dropped():
    assert [k.var for k in knobs(page([ACCENT, ACCENT, RADIUS]))] == ["--accent", "--radius"]
    names = [f"--k{i}" for i in range(9)]
    css = ":root {\n" + "".join(f" {n}: #000000;\n" for n in names) + "}"
    tweaks = [{"var": n, "label": n, "type": "color"} for n in names]
    assert [k.var for k in knobs(page(tweaks, css=css))] == names[:8]


def test_a_good_knob_survives_a_bad_neighbour():
    assert [k.var for k in knobs(page([bad(unit="vh"), ACCENT]))] == ["--accent"]


def test_a_label_is_cut_and_cleaned():
    (k,) = knobs(page([{**ACCENT, "label": "A b\x00" + "c" * 60}]))
    assert len(k.label) == 40 and k.label.startswith("Abc")


def test_two_style_elements_or_two_manifests_give_nothing():
    extra_style = "<style data-zen-tweaks>:root{--x:#000000;}</style>"
    assert knobs(page([ACCENT], extra=extra_style)) == []
    extra_script = '<script data-zen-tweaks>{"tweaks": []}</script>'
    assert knobs(page([ACCENT], extra=extra_script)) == []


def test_no_manifest_or_garbage_never_raises():
    assert knobs("") == []
    assert knobs("<style data-zen-tweaks>") == []
    assert knobs("<<<>>>") == []


def test_a_huge_whole_number_never_raises_anything_but_part_refused():
    with pytest.raises(PartRefused):
        fmt(knobs(PAGE)[1], 10**400)


def test_a_commented_out_declaration_is_neither_counted_nor_the_knob():
    css = ":root {\n  /* --radius: 4px; */\n  --radius: 8px;\n  --accent: #2f6feb;\n}"
    html = page([RADIUS, ACCENT], css=css)
    radius, accent = knobs(html)
    assert radius.value == "8" and html[radius.span[0]:radius.span[1]] == "8px"
    out = apply(html, [radius, accent], {"--radius": 12})
    assert "/* --radius: 4px; */" in out and "--radius: 12px;" in out


def test_a_variable_only_in_a_comment_is_no_knob():
    css = ":root {\n  /*\n  --radius: 8px;\n  */\n  --accent: #2f6feb;\n}"
    assert [k.var for k in knobs(page([RADIUS, ACCENT], css=css))] == ["--accent"]
    unterminated = ":root {\n  --accent: #2f6feb;\n  /* --radius: 8px;\n}"
    assert knobs(page([RADIUS, ACCENT], css=unterminated)) == []


def test_an_unfinished_declaration_on_a_long_line_returns_at_once():
    import time
    css = ":root {\n  --accent: #2f6feb;\n  --radius:" + " " * 200_000 + "\n}"
    started = time.perf_counter()
    found = knobs(page([RADIUS, ACCENT], css=css))
    assert time.perf_counter() - started < 0.5
    assert [k.var for k in found] == ["--accent"]


def test_the_value_span_leaves_the_spaces_around_it():
    a, r = knobs(PAGE)
    assert PAGE[r.span[0]:r.span[1]] == "8px"
    css = ":root {\n  --accent:\t #2f6feb \t;\n  --radius :  8px  ;\n}"
    html = page([ACCENT, RADIUS], css=css)
    accent, radius = knobs(html)
    assert html[accent.span[0]:accent.span[1]] == "#2f6feb"
    assert html[radius.span[0]:radius.span[1]] == "8px"
    assert knobs(page([RADIUS], css=":root {\n  --radius:   ;\n}")) == []


def test_a_huge_manifest_bound_drops_only_that_knob():
    huge = page([bad(max=10**400), ACCENT])
    assert [k.var for k in knobs(huge)] == ["--accent"]


def test_knobs_of_reads_a_style_sheet_and_a_manifest():
    css = ":root {\n  --accent: #2f6feb;\n  --radius: 8px;\n}\n"
    manifest = json.dumps({"tweaks": [ACCENT, RADIUS]})
    found = knobs_of(css, manifest)
    assert [k.var for k in found] == ["--accent", "--radius"]
    assert css[slice(*found[0].span)] == "#2f6feb" and css[slice(*found[1].span)] == "8px"
    assert knobs_of(css, "not json") == [] and knobs_of("p{}", manifest) == []


SHEET = ":root {\n  --accent: #2f6feb;\n  --radius: 8px;\n}\nbody { color: var(--accent); }\n"
DARK = "@media (prefers-color-scheme: dark) {\n  :root {\n    --accent: #93c5fd;\n  }\n}\n"


def test_a_style_sheet_takes_its_knobs_from_the_first_top_level_root_rule():
    manifest = json.dumps({"tweaks": [ACCENT, RADIUS]})
    assert [k.var for k in knobs_of(SHEET, manifest, sheet=True)] == ["--accent", "--radius"]
    css = SHEET + DARK
    found = knobs_of(css, manifest, sheet=True)
    assert [k.var for k in found] == ["--accent", "--radius"]
    assert css[slice(*found[0].span)] == "#2f6feb" and found[0].span[1] < css.index("@media")
    # a :root nested in an at-rule first, then the top-level one: the top-level one holds the knobs
    first = DARK + SHEET
    found = knobs_of(first, manifest, sheet=True)
    assert [k.var for k in found] == ["--accent", "--radius"] and found[0].span[0] > first.index(":root {\n  --accent")
    # a sheet with no top-level :root has none
    assert knobs_of(DARK, manifest, sheet=True) == []


def test_an_inline_tweaks_block_still_needs_exactly_one_root():
    manifest = json.dumps({"tweaks": [ACCENT, RADIUS]})
    assert knobs_of(SHEET + DARK, manifest) == []


def test_a_saved_sheet_value_is_written_only_into_the_first_root_rule():
    manifest = json.dumps({"tweaks": [ACCENT, RADIUS]})
    css = SHEET + DARK
    out = apply(css, knobs_of(css, manifest, sheet=True), {"--accent": "#c2410c"})
    assert out == SHEET.replace("#2f6feb", "#c2410c") + DARK
