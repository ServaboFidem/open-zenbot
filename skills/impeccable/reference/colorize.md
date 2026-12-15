<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/colorize.md (Apache-2.0). Changed for the studio: the audit reads styles.css and the design system, contrast is worked out from the tokens, and the live-mode parameter becomes a tweak. See ../VENDORED.md. -->
# Colorize

Introduce colour as hierarchy, meaning and atmosphere. Preserve confirmed brand and semantic conventions; do not
replace a visual world under the guise of colorizing it.

The target is the elements the comment block names, by `data-zen-id`, or the page's palette when the comment is
about the whole of it. Know the brand's colours first: from the brief, the design system, or the tokens already in
`styles.css`. Every page shares `styles.css`, so a change to its `:root` tokens or a tweak recolours the whole
site: make one only when the request covers the whole site. For one page or a few elements, add rules scoped to them
(by their `data-zen-id`, or a class on that page's `<body>`) and leave the shared tokens as they are.

---

## Visitor mode

- **Persuade + Experience:** colour may carry the voice and own large regions when the selected world calls for it.
- **Operate + Read:** colour primarily encodes action, selection, status, wayfinding and reading hierarchy. Rarity
  gives an accent force.

## Audit before choosing

Read the design system (if one is picked), the tokens on `:root` in `styles.css`, the pictures, and the states the
pages show. Identify:

- which colours are confirmed brand commitments;
- the current surface, text, action and semantic roles;
- places where grayscale obscures hierarchy or state;
- contrast failures and colour-only communication;
- light and dark, or data-visualisation, requirements;
- whether the comment asks for more colour or a new identity.

If a new identity is required, use [new-design.md](new-design.md). Ask, once with the question form, only when a
binding brand decision cannot be inferred.

## Choose a strategy

Name the intended emotional temperature, dominant relationship, contrast range and colour dosage before editing.
The strategy may be restrained or immersive (the four strategies are in [new-design.md](new-design.md)); it must
follow the brief and the selected world rather than a fixed percentage rule.

Build roles, not a bag of swatches:

- canvas and elevated surfaces;
- primary and secondary text;
- action, focus and selection;
- borders and separators;
- success, warning, error and information;
- data categories or scales when needed.

For a new palette prefer OKLCH, because lightness and chroma can be adjusted predictably. Choose hue from the
product's meaning and the visual direction, never from a default category association. A colour that is a tweak
stays a `#rrggbb` value in the tweak block; derive the other roles from it with `color-mix()` or OKLCH elsewhere in
the sheet.

## Apply at system scale

- Let the strongest colour own a deliberate region or role instead of scattering tiny accents.
- Keep the primary action easy to find; do not spend its colour on decoration.
- Tint neutrals only when the brand hue genuinely creates cohesion. Neutral gray is valid when it serves the world.
- On coloured surfaces, derive secondary text from the foreground or surface hue rather than using washed-out
  generic gray.
- Keep semantic meanings consistent, but respect domain conventions instead of assuming fixed hues.
- For data, use distinct lightness, chroma, shape, label or pattern so colour is not the only code.
- In dark mode, design surface elevation and contrast explicitly; do not invert the light theme mechanically.
- Define primitive values and semantic tokens on `:root`, and use the tokens everywhere. A site-wide theme change
  should remap semantic roles, not chase hex values through the sheet; a change for one page stays scoped to it.

Decoration without a relationship to hierarchy, state, content or the visual world is not a colour strategy.

## Contrast and perception

Work out every foreground and background pair from the values in `styles.css`:

| Content | WCAG AA minimum |
|---|---|
| body text | 4.5:1 |
| large text | 3:1 |
| controls, icons, focus indicators | 3:1 |

Do not judge by eye; compute the ratio. Check interactive states, overlays, text on pictures, disabled content and
both themes. Consider the common colour-vision deficiencies: a red and green pair that differs only in hue fails.
Information conveyed by colour also needs text, shape, an icon or position.

When deriving OKLCH ramps, vary lightness and reduce chroma near white and black. Do not keep high chroma at extreme
lightness merely to make the maths uniform. Prefer explicit colours over chains of translucent overlays, since
alpha makes contrast depend on whatever sits behind.

## Verify

- Every colour has a stable role or a world-specific atmospheric purpose.
- Attention lands on the intended action, content or state.
- The palette works across quiet, dense, interactive, error and empty states.
- Light and dark themes are each composed, not mechanically inverted.
- Contrast and non-colour cues pass in all relevant states.
- The result is recognisably this product, not a generic "colourful" treatment.

When the palette earns its place, stop; a final pass is [polish.md](polish.md), when the user asks for one.

## A tweak for the amount

When the new strategy has a dial worth moving (how much of the surface the colour owns, its temperature), offer it
as a tweak, in the form the design-studio skill gives, and author the rules against that variable so the user can
move between neutral and the full strategy in the app.
