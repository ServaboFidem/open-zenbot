# Typography: source and attribution

This skill is vendored, unmodified apart from one frontmatter, the corrections and the
trimming listed below, from
**[jpoindexter/typography-skills](https://github.com/jpoindexter/typography-skills)** by
**Jason Poindexter**.

- Upstream commit: [`615006a142464d1a5abfa16304fbafa5e2ffef20`](https://github.com/jpoindexter/typography-skills/commit/615006a142464d1a5abfa16304fbafa5e2ffef20) (2026-07-29)
- License: MIT, Copyright (c) 2026 Jason Poindexter. The full text is in [LICENSE](LICENSE).
- The skills summarise principles from ten typography books, with short attributed
  quotations; upstream's [NOTICE.md](NOTICE.md) lists the books and their publishers,
  who keep their rights.

## What is upstream's, unchanged

- [LICENSE](LICENSE), [NOTICE.md](NOTICE.md) and [README.md](README.md). The README's
  install steps are for other agents; in this harness the pack loads from
  `skills/typography/` like any other skill.
- Everything under [skills/](skills/): the 21 `SKILL.md` files (the `type` router and
  the 20 focused skills) and `skills/type/references/`, at upstream's paths, so their
  relative links (`../type/references/...`) still resolve, except for the corrections and
  the trimming below.
- The body of [SKILL.md](SKILL.md) below the provenance comment, which is
  `skills/type/SKILL.md`'s body.

## What this harness changed

- [SKILL.md](SKILL.md) is new: this harness's frontmatter (`name`, `slug`, `use`,
  `inputs`, `access`, `steps`, `validation`, `return`, `band_width`), which the loader
  in `src/skills/loader.py` requires, over the router's body. Its steps say where the
  focused skills and the router's references are within this skill's folder, which the
  harness gives the bot as a full path (`Folder:`), since the bot reads them with the
  shell. The loader reads only this top-level `SKILL.md`; the files under `skills/`
  are references and are never loaded as skills of their own.
- Left out: upstream's `AGENTS.md`, `install.sh` and `.gitignore`, which install the
  pack into other agents.

- **Trimmed for the Designer (2026-12-08).** Made so the Designer follows the impeccable skill: faces come only from the font library
(`skills/impeccable/fonts.md`, referenced as `zen-font:`), nothing loads from the network,
and the overused faces listed there are never recommended. The minimum was changed; the
authors' voice is kept. A re-vendor must apply these again.

  - `SKILL.md`: the `use:` line no longer promises "webfont loading"; the router body no
    longer routes to `font-loading-and-performance` (its table row, the co-load rule and the
    marketing-site example) and the provenance comment says so; a step says faces come from
    the font library and webfont loading advice is skipped in a studio design, and that
    `zen-font:` addresses are never used outside the studio, where they do not load. The folder
    `skills/font-loading-and-performance/` stays on disk, unrouted.
  - `type/SKILL.md` (upstream's router, and the same body in `SKILL.md`): the same trim in
    both, so the skill is unreachable from either. The `typeface-selection`,
    `responsive-typography`, `type/references/opentype-features.md` and
    `type/references/universal-principles-index.md` pointers to it are dropped, keeping the
    check each carried (the fallback-metrics check, the payload budget, the feature's file
    size); the README's table row for it is dropped.
  - `typeface-selection`: the worked example no longer recommends Inter; it points at the font
    library, whose Latin-1 files lack the Polish letters, so it sets EN and DE in Onest and gives
    the Polish pages a system stack.
  - `variable-fonts`: the Inter example is now Hanken Grotesk; the fallbacks paragraph no longer
    points at `font-loading-and-performance` or loading, and the web.dev font-loading link is
    gone.

## Corrections to upstream's text

Made in this harness after review of the vendored text (2026-12-02), each a factual error
that would lead the Designer to a wrong result. They are not upstream; a re-vendor must
apply them again, or drop each one upstream has fixed.

- `color-and-icon-fonts`: Safari does not render COLRv1, but it shows a font's COLRv0
  layers in colour when the font has them, so the fallback is not always one colour; the
  table, the evaluation procedure, the worked example and the sources note say so.
- `design-token-generation`: the W3C typography token example uses `lineHeight: 1.5` (a
  number) and `letterSpacing: {"value": 0, "unit": "px"}` (a dimension), not strings.
- `font-loading-and-performance`: `font-display: optional` may cache and reuse the font
  on later visits but is not guaranteed to (the table entry and the docs-site example);
  tofu from an over-aggressive subset needs the glyphs back in the file, not only a wider
  `unicode-range`.
- `international-typography`: the French `quotes` rule carries non-breaking spaces
  inside the guillemets; the English and German examples use typographic closing marks.
- `microtypography`: the punctuation table gives typographic single and double quotes,
  not typewriter marks.
- `motion-typography`: the evaluation also checks auto-updating content (WCAG 2.2.2).
- `type/references/opentype-features.md`: values within one high-level property do not
  combine across the cascade; `swash()`, `styleset()` and `stylistic()` need an
  `@font-feature-values` name (with an example).
- `type/references/universal-principles-index.md`: principles 89 and 90 route to
  `color-and-icon-fonts`.
- `typeface-anatomy`, `typeface-selection`: hinting is not Windows-only; FreeType may use
  hints depending on its configuration.
- `typeface-pairing`: x-height compensation is found at a common reference size and
  applied to the role sizes, so the heading keeps its larger size.
- `typography-accessibility`: WCAG 1.4.8 requires a mechanism to remove justification;
  justified text by default is not itself a failure.
- `typography-audit`: relative units are advisory; `px` text can pass 1.4.4.
- `responsive-typography`: a rem term makes fluid type grow with zoom but does not by
  itself prove 200%; measure it.
- `typography-layout-systems`: the evaluation checks DOM and focus order, not only the
  visual order.
- `ui-component-typography`: mixed-precision numbers are decimal-aligned.
- `variable-fonts`: the transition example animates `font-weight` for `wght` and keeps
  `font-variation-settings` for a custom axis.

## Updating

Re-vendor from a newer upstream commit: copy the files above verbatim, rebuild the
body of `SKILL.md` from `skills/type/SKILL.md`, keep this harness's frontmatter, apply
the corrections above that upstream has not made, and update the commit and date here
and in the provenance comment.
