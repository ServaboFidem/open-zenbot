<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/quieter.md (Apache-2.0). Changed for the studio: the target is the elements the comment block names, and a question goes in the question form. See ../VENDORED.md. -->
# Quieter

Quiet design is harder than bold design. Subtlety needs precision. Reduce visual intensity in designs that are too
loud, aggressive, or overstimulating without losing personality or making the result generic.

The target is the elements the comment block names, by `data-zen-id`. When the comment is about the whole page
("it's all too much"), the target is the page. Every page shares `styles.css`, so a change to its shared rules,
tokens or tweaks lands on every page: make one only when the request covers the whole site. For one page or a few
elements, add rules scoped to them (by their `data-zen-id`, or a class on that page's `<body>`).

---

## Visitor mode

Persuade + Experience: "quieter" means more restrained palette, more whitespace, more typographic air. Drama is
reduced, not eliminated; the point of view stays intact.

Operate + Read: "quieter" means reducing visual noise. Fewer background accents, flatter cards, less colour, less
motion. The tool should disappear more completely into the task.

---

## Assess the current state

Analyse what makes the design feel too intense:

1. **Identify intensity sources**:
   - **Colour saturation**: overly bright or saturated colours
   - **Contrast extremes**: too much high-contrast juxtaposition
   - **Visual weight**: too many bold, heavy elements competing
   - **Animation excess**: too much motion or overly dramatic effects
   - **Complexity**: too many visual elements, patterns, or decorations
   - **Scale**: everything is large and loud with no hierarchy

2. **Understand the context**:
   - What's the purpose? (Marketing vs tool vs reading experience)
   - Who's the audience? (Some contexts need energy)
   - What's working? (Don't throw away good ideas)
   - What's the core message? (Preserve what matters)

If any of these are unclear from the brief and the files, do not guess. Ask once with the question form and stop
until the answer arrives.

"Quieter" means refined and easier on the eyes, not generic. Generic quiet looks like gray text on white, one sans
at a uniform weight, and a grid of identical cards; restraint still needs a point of view.

## Plan the refinement

Decide how to reduce intensity while keeping impact:

- **Colour approach**: desaturate, or shift to more restrained tones?
- **Hierarchy approach**: which elements should stay bold (very few), which should recede?
- **Simplification approach**: what can be removed entirely?
- **Sophistication approach**: how can quality show through restraint?

Subtlety requires precision. Quiet without intent collapses to generic.

## Refine the design

Reduce intensity across these dimensions, in `styles.css` and the target's markup:

### Colour refinement
- **Reduce saturation**: shift from fully saturated to 70–85% saturation
- **Soften the palette**: replace bright colours with muted tones
- **Reduce colour variety**: use fewer colours more thoughtfully
- **Neutral dominance**: let neutrals do more work, use colour as accent (10% rule)
- **Gentler contrasts**: high contrast only where it matters most
- **Tinted grays**: use warm or cool tinted grays instead of pure gray. Adds depth without loudness
- **Never gray on colour**: if you have gray text on a coloured background, use a darker shade of that colour
  instead; transparency ties contrast to whatever sits behind the text

When the accent is a tweak and the request covers the whole site, change its value in the tweak block rather than
adding a second accent. For one page or a few elements, leave the tweak alone and quiet the accent in a rule scoped
to them.

### Visual weight reduction
- **Typography**: reduce font weights (900 → 600, 700 → 500), decrease sizes where appropriate
- **Hierarchy through subtlety**: use weight, size, and space instead of colour and boldness
- **White space**: increase breathing room, reduce density
- **Borders and lines**: reduce thickness, decrease opacity, or remove entirely

### Simplification
- **Remove decorative elements**: gradients, shadows, patterns, textures that don't serve a purpose
- **Simplify shapes**: reduce border radius extremes, simplify custom shapes
- **Reduce layering**: flatten visual hierarchy where possible
- **Clean up effects**: reduce or remove blur effects, glows, multiple shadows

### Motion reduction
- **Reduce animation intensity**: shorter distances (10–20px instead of 40px), gentler easing
- **Remove decorative animations**: keep functional motion, remove flourishes
- **Subtle micro-interactions**: replace dramatic effects with gentle feedback
- **Refined easing**: use ease-out-quart for smooth, understated motion. Never bounce or elastic
- **Remove animations entirely** if they're not serving a clear purpose

### Composition refinement
- **Reduce scale jumps**: smaller contrast between sizes creates a calmer feeling
- **Align to the grid**: bring rogue elements back into systematic alignment
- **Even out spacing**: replace extreme spacing variations with a consistent rhythm

**Avoid**:
- Making everything the same size or weight (hierarchy still matters)
- Removing all colour (quiet ≠ grayscale)
- Eliminating all personality (keep character through refinement)
- Sacrificing usability for aesthetics (functional elements still need clear affordances)
- Making everything small and light (some anchors are needed)

## Verify quality

Read the changed rules back and check:

- **Still functional**: can visitors still accomplish their tasks easily?
- **Still distinctive**: does it have character, or is it generic now?
- **Better reading**: is text easier to read for extended periods?
- **Restrained, not absent**: does the point of view survive the cuts?
- **Still legible**: softened colours still pass the craft floor's contrast ratios.

When the result feels right, stop; a final pass is [polish.md](polish.md), when the user asks for one.
