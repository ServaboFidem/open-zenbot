# Typography: source and attribution

This skill is vendored, unmodified apart from one frontmatter, from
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
  relative links (`../type/references/...`) still resolve.
- The body of [SKILL.md](SKILL.md) below the provenance comment, which is
  `skills/type/SKILL.md`'s body.

## What this harness changed

- [SKILL.md](SKILL.md) is new: this harness's frontmatter (`name`, `slug`, `use`,
  `inputs`, `access`, `steps`, `validation`, `return`, `band_width`), which the loader
  in `src/skills/loader.py` requires, over the router's body. Its steps say where the
  focused skills and the router's references are, since the bot reads them with the
  shell. The loader reads only this top-level `SKILL.md`; the files under `skills/`
  are references and are never loaded as skills of their own.
- Left out: upstream's `AGENTS.md`, `install.sh` and `.gitignore`, which install the
  pack into other agents.

## Updating

Re-vendor from a newer upstream commit: copy the files above verbatim, rebuild the
body of `SKILL.md` from `skills/type/SKILL.md`, keep this harness's frontmatter, and
update the commit and date here and in the provenance comment.
