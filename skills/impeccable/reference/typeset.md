<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/typeset.md (Apache-2.0). Changed for the studio: one assessment read from styles.css in place of the detector and sub-agents, faces from the shipped font library, no native platforms, and the live-mode parameter becomes a tweak. See ../VENDORED.md. -->
# Typeset

Typography carries information, hierarchy and voice. Improve it inside the established visual world; do not replace
the identity unless the user asked to.

The target is the elements the comment block names, by `data-zen-id`, or the type system in `styles.css` when the
comment is about the whole site. Type roles are shared: a change to the `h2` rule changes every page's `h2`. When
only the named elements should change, give them their own rule.

---

## Visitor mode

- **Persuade + Experience:** display type may carry the voice. Use decisive contrast and responsive scale when the
  composition benefits.
- **Operate + Read:** stability, scanability and measure come first. A single well-tuned family and a fixed role
  scale are often right.

If replacing the faces would create a new identity, route through [new-design.md](new-design.md). Otherwise
preserve the confirmed families and improve their use.

## The assessment

Read `styles.css` and the target's markup, and answer every question below with a selector and a value from the
files:

- **Authority and fit:** Which faces, weights and roles are established? Do they fit the product and the selected
  world, or are they unexamined defaults? Is every family necessary? Is any of them on the overused list in
  [new-design.md](new-design.md) without a reason the brief gives?
- **Hierarchy:** Can heading, body, label, metadata and data roles be told apart at a glance? Are adjacent sizes or
  weights too close to carry different jobs?
- **Scale and consistency:** Is there a deliberate role scale, or a collection of arbitrary values? Do repeated roles
  stay identical across pages and states?
- **Reading:** Does body copy stay within a comfortable 45–75 character measure? Are line height, paragraph rhythm,
  contrast and tracking tuned to the actual face, width, language and surface?
- **Stress:** What happens with long headings, longer translations, zoom, narrow containers, missing weights and the
  fallback face?
- **Delivery:** Does each `@font-face` name a file the library has, at the weights the page uses? Are there more
  than 3 families or 6 font files in `styles.css`, which every page shares (the library's limit)? Does each
  `@font-face` give the weight and style `fonts.md` lists for its file? Does every `font-family` end in a fallback stack?

## Set the system

Before editing, decide:

- the roles the interface needs;
- the intended contrast between those roles;
- the reading measure and density;
- which existing faces and weights are authoritative;
- any localisation or accessibility constraints.

Use the fewest roles and families that make the hierarchy unmistakable. Combine size, weight, space and tone
deliberately instead of asking size alone to do all the work. Custom property names describe purpose
(`--text-display`, `--text-label`) rather than values.

To change a face, pick it from the font library (`fonts.md` in this skill's folder) by its character, and reference
its file in `styles.css` by its `zen-font:` address, as `fonts.md` shows.

## Apply

- Keep body copy comfortably readable and zoomable. Use 1rem / 16px as the ordinary body floor unless a dense role
  or a user setting justifies otherwise.
- Keep prose in the 45–75ch range. Tune line height inversely with measure: wider lines generally need more
  leading.
- Compensate light text on dark surfaces on all three perceptual axes: slightly more line height, a touch more
  tracking, and one step more weight when the face needs it.
- Tune line height to the face, width, language and contrast, not a universal ratio.
- Keep repeated roles consistent across pages and states.
- Use numeric, tabular, code and label features when their content benefits (`font-variant-numeric`,
  `font-feature-settings`).
- Use only the font files and weights the page uses, and give every face a fallback stack.
- Let display type on Persuade pages respond to available space with `clamp()` when useful; keep dense product and
  reading pages spatially predictable.
- Preserve browser zoom and user font settings: sizes in `rem`, never a fixed `px` on `html`.
- Use paragraph spacing or first-line indentation as the primary paragraph rhythm; combining both usually
  double-marks the boundary.

Do not make type decorative at the expense of comprehension, or introduce a second family without a clear role it
alone can perform.

## Line breaks

After Matthew Butterick's *Practical Typography*, paraphrased; where his numbers differ from these, these stand.

- Set `text-wrap: balance` on headings and short centred blocks, and `text-wrap: pretty` on body copy. Both are
  progressive: a browser that ignores them keeps its default wrap.
- `pretty` pulls a word down beside a lone last word. It does not fill the last line, and a two-word tail is fine.
- In a column too narrow for either to help, edit the copy or widen the column.
- Break a heading by hand (a `<br>`) only between phrases, and only when you have checked the break at every width
  the heading renders at. A hard break that lands mid-line on a phone is worse than the default wrap.
- An uneven break can carry meaning: a headline that lands on one word for weight, a poster line, a pull quote.
  Make it deliberate with a hard break or a wrap set on that element, and keep it rare.

## Optical alignment

- Put `text-box: trim-both cap alphabetic` on the label element, not the flex container. On an `inline-flex`
  button the text is an anonymous flex item, and trim on the button never reaches it. Wrap the label in a
  `<span>` with `display: block` and trim that.
- For a trimmed label's fallback face, set `size-adjust` in the fallback `@font-face` to the web font's cap height
  over the fallback's, both per em. `ascent-override`, `descent-override` and `line-gap-override` change only what
  trim removes.
- Centred caps are not a centred word. Most of a mixed-case label sits in the x-height, whose centre is below the
  cap centre, so a trimmed label can still look low; nudge it with padding rather than trusting the maths.

## Verify

- Primary, secondary, body and metadata roles are recognisable without reading the copy.
- Long text stays comfortable across the widths the media queries give.
- The typography belongs to the product and its established world.
- Every face comes from the library, within its limits, with a fallback stack.
- Zoom, text scaling, focus, contrast and narrow widths stay usable.

Answer each item with a selector and value from the files. Do not substitute a bare "yes" for verification.

When the hierarchy holds, stop; a final pass is [polish.md](polish.md), when the user asks for one.

## A tweak for the scale

A type ramp authored against one scale variable (`calc(1.25rem * var(--scale))`) can be offered as a text-size
tweak, in the form the design-studio skill gives, so the user can move the whole ramp in the app.
