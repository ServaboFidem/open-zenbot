<!-- Adapted from pbakaus/impeccable v4.13.1 (Apache-2.0): the principles, "How to design" and Modes of plugin/skills/impeccable/SKILL.md, sections 1 to 4, 6 and 7 of reference/new-work.md, steps 1 to 3 of reference/new-work-world.md and the opening rules of reference/mode-persuade.md. Changed for the studio: no roll, cards or comps; the direction is decided in your head and written into styles.css. See ../VENDORED.md. -->
# A new design

Use this for a first version, a new look, or a redesign that replaces the visual world. The brief (and any
design system in the conversation) owns the product's truth and any pinned look; `styles.css` owns the visual
decisions once written. Read [craft-floor.md](craft-floor.md) after this, before writing any file.

## Modes

The mode names what the visitor's success looks like on this page.

- **Persuade:** the visitor decides and acts; design is the product. Landing pages, marketing, campaigns, pricing.
  Earn attention and action. Use real pictures when the brief needs them; follow the committed world, not
  category habit.
- **Operate:** the visitor completes a task. App UI, dashboards, editors, admin, settings, tools. Scanability,
  consistency, native expectations and the real usage scene outrank expression. Brand lives in precise details.
- **Read:** the visitor understands something. Docs, articles, guides, help, changelogs. Structure for
  comprehension, then make the reading experience worth staying in.
- **Experience:** the visitor is inside the work itself. Portfolios, galleries, showcases. Let the artifact lead
  from the first viewport; the interface recedes.

Choose the mode from the requested page, not the product. A tool's landing page is still Persuade; a fashion
house's documentation is still Read; a docs index is Read, not Persuade. A site's pages may differ in mode: its
home page Persuade, its guide Read, under one visual world.

On a Persuade page the opening must make the offer intelligible and desirable, expose a clear action, and
demonstrate something only this product can prove. The action is the one the category's visitors came to take,
in its working form: an airline's route-and-dates search, a clinic's open appointment slots, a shop's add to
basket. A decorative link pointing at it elsewhere does not count. On an Experience page the work itself leads
from the first viewport.

## 1. Decide what is already true

Read the design's folder if it has files, and the design system if the conversation picked one.

- **Redesign:** preserve the product's truth, content, function, constraints and explicit brand commitments;
  replace the old visual world rather than polishing it. The old look is evidence of what the subject is, not
  authority over what it becomes.
- **Established world:** a picked design system, or pages already in the folder, is a world. Inherit it.
- **Incomplete brand:** preserve the colours, marks and faces the brief confirms, then expand the system for
  this design.
- **No visual authority:** create a new world.

A section, page or state added to an established design inherits that design. Never turn a local addition into a
new identity exercise.

## 2. Ask what will change the work

When the brief leaves the audience, tone or content open, ask once with the studio's question form, as your
prompt says, and stop until the answers arrive. Two or three questions that change the work; a precise request
needs none. Skip what the brief already settles.

- **Persuade:** who must act, what they should believe, which real proof, content or pictures earn that belief.
- **Operate:** the task, the information, the important states, how often it is used, the constraints.
- **Read:** the reader's question, the source material, the structure, the wayfinding.
- **Experience:** what leads, how exploration unfolds, which interaction or transition matters.

Across modes, ask what success looks like, what must stay untouched, and what would make a polished result feel
wrong. Never ask for CSS values or canned aesthetic lanes. On a new world these are product questions only:
propose no look of your own in a question, because a direction named in a question is the one the answer
confirms.

## 3. Choose the right amount of invention

### Extend an existing design

Inherit its world and composition. Resolve only the new purpose, content, hierarchy, states, interaction, and how
the addition joins the pages around it. Change the shared `styles.css` only where the addition needs it.

### A new page inside an established world

Keep the visual system fixed. Derive several materially different structures for the page from its content, task
and visitor behaviour, and build the one that serves them best, not the first one that came to mind.

### Create or replace the visual world

Do this in your head before writing `styles.css`; it takes a few sentences, not a document.

1. Name the product's unique mechanism in one sentence, the audience's real scene, its cultural home, and what
   this first page must prove. Note the page this category always ships and its predictable opposite: both are
   the rut. A brief that paints its own picture (a product name, a governing metaphor) adds its literal reading to
   the rut: spend at most one candidate on it.
2. From that cultural world, list seven concrete visual systems, artifacts, places or rituals the audience knows by
   heart, each with why it resonates and how it looks (its ground and main colours, its type voices, the one
   signature that makes it recognisable). The audience's world includes its graphic and screen traditions:
   the notation, publications, identity programmes, data graphics and interfaces it reads daily. On an Operate or
   Read page, never take the candidates from the tools the audience operates: a terminal or a control panel handed
   to a working screen comes back as a costume of that tool. Ask what this thing would look like as a physical
   object and what its world looked like before the web. When more than three of the seven share one material
   family, dig until the list spans at least three.
3. Pick the one that best joins a reusable visual world to a concrete first page, and commit to it. Familiar and
   effective is a legitimate destination; the category standard played straight is a choice the user can ask for,
   never your hedge.

Write the direction down for yourself in a few lines: world, first viewport, the visitor's path, one signature
interaction, honest risk. Then build that, not a safer interpretation of it.

## 4. Commit the world

Pick a colour strategy before picking colours:

- **Restrained:** neutrals tinted from the world plus one accent; common on pages people operate or read, where the
  mode's rules still ask colour to do real jobs.
- **Committed:** one saturated colour carries 30–60% of the surface.
- **Full palette:** 3–4 named roles.
- **Drenched:** the surface is the colour.

Persuade and Experience pages have permission for the bolder strategies; take them when the brief allows. Colour
commits at page scale: fields that own whole regions, not accents scattered over a neutral ground.

Dark or light is never a default: write one sentence of physical scene (who uses this, where, under what light) and
let it force the answer.

Choose faces like objects from the subject's world, in the mode's register, from the font library (`fonts.md` in
this skill's folder). Operate and Read pages are well served by system stacks and the library's workhorse UI
faces; Persuade and Experience pages want faces with a point of view. These training-data defaults mean you
stopped looking: Fraunces, Playfair Display, Cormorant, Lora, Crimson, Newsreader, Syne, Space Grotesk, Space
Mono, IBM Plex, Inter-as-display, DM Sans, DM Serif, Outfit, Plus Jakarta Sans, Instrument Sans. Naming one of these
faces anyway requires a reason no other face could satisfy, and a subject association is never that reason: books
wanting a serif, bookshops wanting hand-lettering, and tech wanting a mono are the associations the list exists to
break.

**Calibration.** AI-generated interfaces cluster around a few looks regardless of subject:

- a warm cream ground, a high-contrast serif display, and a terracotta or signal-red accent;
- near-black with one neon accent and glowing edges;
- broadsheet-editorial hairlines, an italic display serif, and small tracked mono labels;
- flat saturated ink with black boxes, hard offset shadows, and heavy condensed display type.

All are legitimate when the brief calls for them. Where the brief leaves the aesthetic free, landing in one means
the self-check failed: if someone could guess your aesthetic from the category alone, or from
category-plus-avoidance, rework until neither answer is obvious. Energy is not the enemy of trust: a brief's
negative constraints (no gamification, no hype) rule out those devices, not exuberance, and adjectives describing
the product's behaviour (quiet support, calm coaching) do not dictate the page's energy. A bookish, warm or
child-facing subject does not soften the calibration: book cloth, thread, jackets, endpapers and shelf ephemera
span the whole saturated spectrum, and cream paper is the smallest corner of that world; landing on cream plus
serif for a book subject is the default wearing the subject's clothes. A brief-pinned world pins the world, not its
softest rendition: its full material range stays in play.

**Your first palette is already spent.** Warm, bookish, family and child-facing subjects come out as cream grounds,
serif display with italic accents, and lamplight, even when the direction never asked for them. Before writing
`styles.css`, reread your direction: when it says cream, paper, parchment, ivory or lamplight for a Persuade page
the brief did not pin, the rendition failed, and you rework it from the world's saturated materials first. Nothing
about the subject requires your default.

## 5. Build with full commitment

Build the chosen direction, not a safer interpretation of it. The form supplies structure, reading order, component
conventions and native motion; the product supplies every fact. Commit every atom: nav, buttons, inputs and links
are rebuilt in the world's vocabulary, and a stock component inside a committed world is a lapse. Land the first
version fully committed; the revisions that follow exist to make the committed thing clear and effective, never to
dilute it.

- **The first viewport is a thesis, not a header.** Demonstrate the mechanism at once, at the scale the form has in
  life; do not trap the concept inside a standard hero or card frame. The memory test: if someone left after one
  viewport, what would they describe an hour later? If the honest answer is a mood, the concept has not committed
  yet. A split hero (copy on one side, the product on the other, a badge row under it) or a centred headline over a
  row of cards is the template, whatever world paints it.
- **Prove, don't claim.** Show the subject doing its job: the interface at work, the mechanism dramatised,
  specifics a competitor could not copy and paste. Demonstration data is design material: write it at full
  fidelity and label it as sample content where a visitor could mistake it for the real thing. Claims (prices,
  customers, figures, capabilities the product does not have) stay uninventable.
- **Author the content; never substitute chrome.** Great pages live on carefully made content: names, entries,
  copy, covers, thumbnails, textures. Every blank the brief left open is yours to write at production fidelity, and
  you hand the user the list of what to replace with real material. Gradients, glass, generic icon tiles and
  many-vertex `clip-path` polygons where a made thing belongs are the gap wearing chrome.
- **Draw a print material in its own technique.** A world whose illustration is engraved, etched or pen-and-ink is
  drawn in inline SVG as line: strokes carry the form, hatching (SVG patterns clipped to each shape) carries the
  tone, and colour sits inside the lines as a translucent wash. Flat fills under a thin outline read as clip-art.
  One drawn subject per plate; never write a drawing engine.
- **Pace the scroll like a studio.** Vary density, scale, picture, motion and quiet inside one grammar; a dense
  passage earns a quiet one, and the page ends anchored by a real close. One spacing rhythm throughout, with more
  space above a heading than below it.
- **The world carries the page's parts and never absorbs them.** Navigation set into a facade still reads as
  links, copy on a shutter as set text, an action on a door plaque as plainly clickable; text reads against
  whatever sits behind it, and the primary action is unmistakable. A world reduced to an accent on a neutral
  template is the category default with a sticker on it.
- **Author motion as material.** Give the page the form's native motion once, orchestrated, rather than scattered
  hover effects. Bound expensive effects and keep content visible by default.

Preserve semantics, accessibility, responsiveness and working behaviour.

## 6. Inspect and finish

Run [craft-floor.md](craft-floor.md)'s Verify checks and [self-check.md](self-check.md) against your files before
you attach the page. Read the page as its narrowest and widest widths would lay it out from the media queries you
wrote, and every interactive part in each state it can reach (open, closed, hover, focus, error, empty, overlong
content). On a Persuade page, check the mode did its job: a first-time visitor should know what this is, why it
matters and what to do within seconds, in the world's own vocabulary. Fix what you find in one batch, then attach.

Your reply opens with the result: what you made, the direction in a sentence, and the sample content the user
should replace with real material.
