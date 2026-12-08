---
name: Design studio
slug: design-studio
use: When asked to design a web site, page, screen, layout or UI as pages of HTML with one shared style sheet, shown in the studio preview.
inputs:
  - brief: what to design and who it is for
  - design_system: colours, type and spacing to follow (optional)
access:
  - files
steps:
  - Read the brief. If the audience, tone or content is open and no answers have come back yet, ask once with a question form, then stop.
  - Take direction, colour strategy and type from the impeccable skill, then fix a type scale, a palette and a layout before writing any markup.
  - Write the shared styles.css and tweaks.json (even for one page), then each page (index.html first, one write per page) linking it, with a stable data-zen-id on every element that holds text and every other meaningful element.
  - Check the file against the references below and the impeccable skill's self-check before attaching it.
validation:
  - No external requests of any kind; styles are in the shared `styles.css`, scripts are inline in each page, fonts are the library's, referenced as `zen-font:`, and pictures are files in the design's `images/` folder (added with `design_add_image`, or saved there with the files tools when that tool is not offered).
  - Every element that holds text, and every other meaningful element, has a data-zen-id, and ids survive revisions.
  - Contrast, focus, labels and the five states hold up (see the references).
return: The attached design page, with a short note on what was made or changed.
band_width: 0.1
---
# Design studio

Craft rules for sites of HTML pages with one shared `styles.css`. Read the reference that matches the
decision you are making; do not load all four for a small tweak. Direction, colour strategy, type choice and
the refusals come from the impeccable skill; these references cover the studio's mechanics.

| Reference | Read it when |
| --- | --- |
| `references/typography.md` | Choosing sizes, leading, tracking and fonts |
| `references/colour.md` | Choosing a palette, an accent, dark or light themes |
| `references/accessibility.md` | Before attaching: contrast, focus, labels, keyboard, structure |
| `references/states.md` | Any list, form, table or panel that fetches or takes input |

Working rules:

- The preview blocks all network access. Keep styles in `styles.css`, scripts
  inline in each page. Fonts come from the library, referenced as `zen-font:` (see the impeccable skill's `fonts.md`); nothing loads from the network. Link the sheet from every page as
  `<link rel="stylesheet" href="styles.css">` and link pages to each other with
  relative links such as `about.html`.
  Keep pictures as files: add a photo with `design_add_image` and reference it
  as `<img src="images/<name>">` (with the quotes). When `design_add_image` is
  not among your tools (in a room), save the picture into the design's
  `images/` folder with the files tools, under a lowercase name of letters,
  digits, `.`, `_` and `-` that starts with a letter or digit, and reference it
  the same way. Never write a picture as `data:` text, and read `attach_file`'s
  note on any picture not embedded.
  Draw icons and illustrations as inline SVG with `currentColor`.
- Put tokens on `:root` (`--bg`, `--surface`, `--fg`, `--muted`, `--border`,
  `--accent`) and use them everywhere. A design system in context overrides the
  defaults in the references.
- Tweaks: offer 3 to 8 of those choices (accent colour, corner radius, spacing,
  text size) as knobs the user moves in the app: one `:root` block in
  `styles.css`, one declaration a line, and a `tweaks.json` listing each knob as
  your prompt shows. Keep the tweak variables in the first top-level `:root`
  rule of `styles.css` (other `:root` rules, e.g. in a media query, may follow).
  Use each on every page, and keep the block and its values across revisions. A design with tweaks
  inline in a page moves them to these two files the next time you change the
  styling. The user may change texts, pictures or tweak values in the app
  between your turns: read the files again and keep theirs.
- Give every element that holds text (paragraphs, list items, labels, captions,
  headings, buttons) and each section, card, image and nav item a unique
  kebab-case `data-zen-id` (lowercase letters, digits, hyphens; at most 64
  characters), and keep it when you revise.
- Keep a text element plain: its words and `<br>` only, no tags inside. Put
  formatted words, links and icons in their own element with their own id.
  Other bots may change a design's text or pictures between your turns, so read
  the file again before each revision.
