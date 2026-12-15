# Impeccable: source and attribution

This skill is an adapted copy of Impeccable's skill, by Paul Bakaus and contributors.

- Upstream: [pbakaus/impeccable](https://github.com/pbakaus/impeccable), folder `plugin/skills/impeccable/`
- Commit: [`9196bd73e0dd7c6b949ace432922ed1fbc1236e8`](https://github.com/pbakaus/impeccable/commit/9196bd73e0dd7c6b949ace432922ed1fbc1236e8) (v4.13.1)
- Licence: Apache License 2.0, the full text in [LICENSE](LICENSE), copied unchanged from the repository's root.
  Upstream's [NOTICE.md](NOTICE.md) is copied unchanged, with a section about this copy added at its end.
- Taken on 2026-12-08, read as data: nothing from upstream was run.

Upstream is a skill for coding agents that drive a project with a command-line tool, screenshots, hooks,
sub-agents and generated images. This harness's Designer has none of those: it writes `styles.css`,
`tweaks.json` and pages with the files tools, attaches a page, and the user sees it in a sandboxed preview that
loads nothing from the network; the user comments on picked elements by `data-zen-id`, answers a question form
the bot puts in its reply, and moves tweak knobs. So every file was edited, not only copied. The rule was editing,
not summarising: keep upstream's substance and voice, cut only what cannot apply, translate the rest to the
studio. Every adapted file says so in an HTML comment on its first line, naming its upstream file.

## The files and what changed

Throughout: "verify by looking at the render" became checks the Designer makes on its own files (it cannot see
the render); "ask with the structured question tool" became one question form, then stop; "the named target"
became the elements the comment block names, by `data-zen-id`; DESIGN.md and PRODUCT.md became the brief, the
picked design system and `styles.css`; "hand off to the polish command" became a pointer to `polish.md`; native
platforms (iOS, Android) were left out; American spellings in prose became British where this harness writes
British, code and CSS untouched.

| File here | Upstream file | What changed |
| --- | --- | --- |
| `SKILL.md` | `SKILL.md` | New frontmatter in this harness's format (`name`, `slug`, `use`, `inputs`, `access: [files]`, `steps`, `validation`, `return`, `band_width`). Kept: the opening, the core principles, "How to design" (the brief wins, refinement preserves, loaded symbols, visual authority). The Setup section, the command table, pin, hooks, doctor and foundations became a router table from how users phrase a comment to the playbook. A design system in the conversation counts as a pinned brief. |
| `reference/craft-floor.md` | `reference/craft-floor.md` | Verify: each check names what to read in `styles.css` and how (the token pairs whose contrast to work out, the `ch` measure, the size steps, `::selection`, `caret-color`, `scrollbar-color`, `text-underline-offset`, `tabular-nums`, `:focus-visible`, a reduced-motion path), run in one pass after writing. Refuse: every line kept. The display-face line points at the shipped font library (`fonts.md`, `zen-font:` addresses) for Persuade and Experience, with system or workhorse faces allowed on Operate and Read, in place of fetching a web font. Icons are inline SVG; a matte from a picture became using a cut-out picture or leaving the edge. The note about the design hook was cut. |
| `reference/new-design.md` | `SKILL.md` (Modes), `reference/new-work.md` §§1–4, 6, 7, `reference/new-work-world.md` steps 1–3, `reference/mode-persuade.md` (Directions, the template rule, the world carrying the page's parts) | Kept: the four modes, what is already true, the product questions per mode (asked once in a question form), the amount of invention, the seven-candidate derivation of a world (done in the Designer's head and written down as a few lines), the four colour strategies, light or dark from the use scene, choosing faces by mode, the overused-face list, the four clustered looks, "your first palette is already spent", building with full commitment. Faces come from `fonts.md`. Cut: the seeded world, the roll and its dice, the decision page, cards, challengers, comps and the build path, recording the decision in project files, the capture and review loop and its reviewers, the documenter. A site's pages may differ in mode. Demonstration data is labelled as sample content. |
| `reference/self-check.md` | `reference/critique-rubric.md` | Shortened from a reviewer's rubric (about 20 KB) to a self-check run before attaching a first version: a look check against the clustered looks and the refuse list, the eight cognitive-load checks and the working memory rule, the ten heuristics as questions (the 0–4 score tables left out), and the five personas with their red flags and the table of whom to walk a page as. Project-specific personas come from the brief, not a project file. |
| `reference/bolder.md` | `reference/bolder.md` | The direction-round note was cut. With no picked elements the target is the page the user is looking at, its most prominent fitting region, or the whole page when the user asks for it, with a question only when two regions fit equally, naming the page and answered on that page (in place of always asking; the same rule is in `SKILL.md`, `layout.md` and `clarify.md`). A rule shared with other elements is not the target's to change. |
| `reference/quieter.md` | `reference/quieter.md` | A tweak's accent is changed in the tweak block for a site-wide request, and in a rule scoped to the target otherwise; a contrast check on softened colours was added to Verify. |
| `reference/distill.md` | `reference/distill.md` | "Code simplification" became simplifying `styles.css` and the markup, checking a shared rule is unused before deleting it. "Document removed complexity" became saying in the reply what went. The performance line was cut. |
| `reference/colorize.md` | `reference/colorize.md` | The audit reads the design system and the `:root` tokens; contrast is computed from the sheet's values, not judged by eye; a tweak colour stays `#rrggbb` with other roles derived from it; shared tokens change only for a site-wide request. The live-mode parameter became an optional tweak, pointing at the design-studio skill for the format. |
| `reference/typeset.md` | `reference/typeset.md` | The two isolated assessments (sub-agent and detector) became one assessment read from the files, with a check against the overused list and the library's limits (3 families, 6 files). New faces come from `fonts.md`. Native platform rules and the detector notes were cut. The live-mode parameter became an optional text-size tweak. |
| `reference/layout.md` | `reference/layout.md` | As typeset: one assessment from the files, no native platform, no detector; ids are kept when elements move; optical corrections are named in the reply. The live-mode parameter became an optional spacing tweak. |
| `reference/delight.md` | `reference/delight.md` | Sound is never played (the preview has none to consent to); haptics were cut. |
| `reference/clarify.md` | `reference/clarify.md` | Text elements are rewritten in place under their ids; the translator-variable and glossary lines were folded into the remaining lines. |
| `reference/harden.md` | `reference/harden.md` | JSX examples became HTML with `data-zen-id`; the plural example uses `Intl.PluralRules` in place of an i18n library; server-side validation, API status handling, polyfills, service workers and automated and manual testing became states the design draws and checks on the files, with the server's own checks noted for the builder. |
| `reference/adapt.md` | `reference/adapt.md` | Web only (`adapt.native.md` not taken). "Test on real devices" became reading the media queries at each width. Responsive pictures: the studio's preview shows one quoted `src` per picture, so `srcset` and `<picture>` sources became crops with `aspect-ratio` and `object-fit`. Context menus were cut. |
| `reference/onboard.md` | `reference/onboard.md` | Tooltip and tour libraries became `<dialog>`, the Popover API and inline code; the localStorage pattern became a note that storage throws in the sandboxed preview and the real product should remember dismissals per account and version; analytics and user testing became reading the flow as two of the self-check's personas. |
| `reference/animate.md` | `reference/animate.md` | No native platforms; no motion library (nothing loads from the network); motion capture, the motion reviewer and its dispositions became checks on the CSS and scripts, with the reply saying the motion was not watched. A cross-page `@view-transition` is marked as seen only in the exported site, never in the preview (each page opens in a new frame), so it is not a first choice. A duration may be a tweak. |
| `reference/polish.md` | `reference/polish.md` | The system is the design system and `styles.css`; evidence is read from the files; the critique snapshot commands and the detector were cut; links between pages are checked. |
| `fonts.md` | none | Generated from the harness's font library (`design-fonts/catalog.json`) by `src.harness.design_fonts.catalog_markdown`; `tests/test_impeccable_skill.py` checks it matches. Regenerate it when the catalogue changes. |

## Left out, and why

- `scripts/` (the command-line tool and its launcher): the Designer runs no programs for design work, and the
  harness has its own font library in place of fetching fonts.
- `reference/craft.md`, `shape.md`, `init.md`, `document.md`, `extract.md`, `routing.md`, `doctor.md`,
  `foundations.md`, `hooks.md`: project setup, project files (PRODUCT.md, DESIGN.md), the hook and command
  routing, none of which exist in the studio.
- `reference/critique.md`, `audit.md`, `audit.native.md`, `component-review.md`: reviews written for a reviewer
  agent with screenshots and scripts; the self-check keeps the rubric's substance.
- `reference/live.md`, `live-setup.md`, `generate.md`, `region-map.md`, `new-work-comp.md`, `visualize.md`,
  `overdrive.md`, `optimize.md`: live browser variants, generated comps and images, and effects and performance
  work that need a browser, a GPU budget or image generation the studio does not have. `overdrive` also pushes
  past conventions the studio's preview cannot run (canvas and WebGL from libraries).
- `reference/mode-operate.md`, `mode-read.md`, `operate.md`: written for the roll's direction cards; the modes'
  substance is in `new-design.md`, and the design-studio skill's references cover Operate and Read craft.
- `reference/ios.md`, `android.md`, `adapt.native.md`, `audit.native.md`: native platforms; the studio designs web
  pages.
- `reference/degraded/`: fallbacks for a missing sub-agent tool.
- Upstream's `.claude-plugin`, agents, browser extension and everything outside `plugin/skills/impeccable/`.
