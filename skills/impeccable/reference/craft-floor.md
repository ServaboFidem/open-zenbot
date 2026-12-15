<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/craft-floor.md (Apache-2.0). Changed for the studio: the checks run on the Designer's own files, and type comes from the shipped font library. See ../VENDORED.md. -->
# Craft floor

Read this after the direction is settled, before writing or editing `styles.css` or a page, including small
refinements, and build without announcing the checklist. A pinned brief, a design system in the conversation or
the committed visual world overrides anything here except a line marked as a ban; your own habit does not.

## Verify

You cannot see the render, so each of these is a check on the files you wrote, not an intention. After writing,
read `styles.css` and the page back once and run them all in that one pass; fix what the pass finds, then read
the changed lines again. Name in your reply any check you could only make on the files and not on the render.

- **Contrast:** list every text colour against the surface it sits on (the `--fg`, `--muted` and accent tokens
  against `--bg` and `--surface`, button text against its fill, text on a picture or a coloured section) and work
  out the ratio: body and placeholder text ≥4.5:1, large text ≥3:1, controls, icons and focus rings ≥3:1. On
  coloured surfaces tint secondary text from that hue or the foreground; never gray.
- **Depth:** every `box-shadow` carries an offset and a soft blur. A zero-offset coloured halo is decoration.
- **Spacing:** tight groups, generous separation, more space above a heading than below it. Read the margin and
  gap values in the sheet, not your memory of them.
- **Type:** body measure 65–75ch (a `max-width` in `ch` on text blocks), display max 6rem, tracking floor
  -0.04em, `text-wrap: balance` on headings, and obvious scale and weight steps: read the sizes off the sheet and
  check that adjacent roles differ by a step you would notice. Read the real copy against the narrowest width
  in the sheet's media queries and fix what would overflow (long words, long headings, buttons).
- **Motion:** one authored moment, not scattered effects and not one identical entrance on every section.
  Exponential ease-out from an already-visible default. Reach past transform and opacity: blur,
  backdrop-filter, clip-path, mask and shadow belong to the palette when they stay smooth. Every animation has a
  `prefers-reduced-motion` path.
- **States:** hover, disabled, loading, error, empty. Plus real content, working controls, responsive
  composition, keyboard focus (`:focus-visible` styled on every control).
- **Browser surfaces:** the parts you did not draw still carry the design. Text selection (`::selection`), the
  caret (`caret-color`), custom scrollbars (`scrollbar-color`, `scrollbar-width`), focus rings, underline offset
  (`text-underline-offset`), and the numerals in tabular data (`font-variant-numeric: tabular-nums`) all ship
  with browser defaults that belong to no design system. Theme them from the palette, and check the sheet sets
  each one. This is the cheapest signal that a page was built rather than assembled, and the one models skip
  most reliably.
- **Copy:** the product's own language. Controls name their action; errors name the problem and the recovery.
- **Coverage:** every brief requirement present and findable within seconds.

## Refuse

These are the category's defaults, not bans: the brief's own words can earn any of them. Reaching for one when the
axis is free means you were not deciding; recognizing that means rewriting the element, not softening it.

Page scaffolds:

- Same-size cards of icon plus heading plus text as the page structure. Cards are the lazy container; nested
  cards are always wrong.
- The hero-metric template: big number, small label, supporting stats, accent.
- A kicker or eyebrow above a heading. This one is a ban, not a default: no brief earns it back. The heading
  carries its own weight; delete the label and let the heading speak.
- Section numbers (01 / 02 / 03) unless the sequence itself carries information the reader needs.
- A modal for a task that needs neither interruption nor protected focus.

Surface habits:

- Gradient text. Emphasis comes from weight or size.
- Glass and blur as decoration rather than as a specific effect.
- A bar down one side of a rounded box (a one-sided border, inset shadow or pseudo-element), any colour or
  state. Use a full border, a tint, or a leading icon or label.
- Hard offset shadows (`box-shadow: 4px 4px 0`) outside a world that is actually neobrutalist. The zero-blur
  block shadow is a costume, not a depth system; a world that did not choose it never earns it as a default.
- Sparklines, progress rings, and soft-shadowed rounded rectangles standing in for content.
- Monospace as a costume for "technical" rather than for code, data, or measurement.
- A system display face (Impact, Arial Black, the platform sans) as the display voice of an own-world page. A
  Persuade or Experience page sets its display voice in a face from the font library (`fonts.md` in this skill's
  folder), whose character matches the world, referenced in `styles.css` by its `zen-font:` address; the closest
  installed font is a failure, not a fallback. Operate and Read pages may use system stacks or a workhorse face
  from the library.
- Unicode glyphs or emoji standing in for an icon system. Icons are drawn as inline SVG, in one consistent stroke
  and weight.
- Geometric masks standing in for organic contours. A circle, polygon, or radial-gradient cutout approximating a
  photographic subject's edge is the cheap version of the effect and reads worse than omitting it. Use a picture
  that is already a cut-out, or leave the edge as it is.
- Light or dark picked by category. Pick it from the use scene: who, where, under what ambient light.

The floor holds the mechanics; it never picks the direction. With every check green, spend the page on the
committed world, and when torn between refined and committed, commit.
