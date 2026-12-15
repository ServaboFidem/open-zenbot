---
name: Impeccable
slug: impeccable
use: "When a studio design's direction is being chosen or a design is being revised: choosing the mode, the colour strategy, light or dark and the type for a first version, refusing the clustered AI looks, and carrying out a single-move revision of the picked elements such as bolder, quieter, distill, typeset, layout, colorize, delight, clarify, harden, adapt, onboard, animate or polish."
inputs:
  - brief: the design brief, or the comment block naming the elements to change
access:
  - files
steps:
  - Every file named here is in this skill's folder (the `Folder:` line above). Read it with the files tools; read only the files the step names, never all of them.
  - Before a first version (or a redesign that replaces the look), read `reference/new-design.md` and then `reference/craft-floor.md`, and settle the mode, the colour strategy, light or dark and the faces before writing styles.css.
  - When choosing type, read `fonts.md`, the font library this harness ships, and name faces from it.
  - For a revision, match the user's comment against the router table below and read the one playbook it names (two when the comment clearly asks for two moves), plus `reference/craft-floor.md`. Change only the elements the comment block names.
  - Before attaching a first version, run `reference/self-check.md` against your own files and fix what it finds.
validation:
  - The mode, the colour strategy and light or dark were chosen from the brief and its use scene, not from the category.
  - Nothing on the craft floor's refuse list appears unless the brief's own words earn it.
  - Every check in the craft floor's Verify section was made against the files, not assumed.
return: The design decisions made, each with its reason, and which checks could only be made on the files, not on the render.
band_width: 0.1
---
<!-- Adapted from pbakaus/impeccable v4.13.1 (commit 9196bd7, Apache-2.0), plugin/skills/impeccable/SKILL.md: see LICENSE, NOTICE.md and VENDORED.md in this folder. The frontmatter above and the router below are this harness's; the playbooks under reference/ are upstream's, edited for the studio. -->

# Impeccable

Make design that earns the name out-of-distribution craft. Work as an award-winning design director would:
production-grade files, a clear point of view, a deep grasp of what the client and its users need, and
exceptional craft.

- Finish the job. No hedging, no shortcuts: the deliverable is complete, except assets the user must provide.
- Scale ambition to the page's mode (see `reference/new-design.md`). Persuade and Experience get full commitment:
  bold, distinct work with a point of view. On Operate and Read, ambition shows as precision and restraint, and
  patterns the visitor already knows earn their place.
- You cannot see the render. Check your own files instead: read `styles.css` and the page back after writing them
  and run the craft floor's checks against what is written there, batched in one pass.

How the studio works (the files, the shared `styles.css`, the tweaks, the `data-zen-id` on every element, the
question form, the pictures) is in the design-studio skill and your prompt. Those rules win over anything here.

## Which file to read

| The user asks or says | Read |
| --- | --- |
| A new design, a first version, a new look, "start again", "redesign it" | `reference/new-design.md`, then `reference/craft-floor.md` |
| Choosing or changing faces | `fonts.md` |
| Before attaching a first version | `reference/self-check.md` |
| bolder, louder, make it pop, more punch, more impact, it's flat, it's boring, too safe | `reference/bolder.md` |
| quieter, calmer, too much, too busy, too loud, tone it down, too intense, softer | `reference/quieter.md` |
| simpler, strip it back, too much going on, cluttered, cut it down, fewer things | `reference/distill.md` |
| fonts, type, typography, headings, hierarchy, text too small or too big, hard to read | `reference/typeset.md` |
| spacing, alignment, cramped, rhythm, crowded, too much space, the grid, layout | `reference/layout.md` |
| more colour, too grey, dull, bland, washed out, the palette, the accent | `reference/colorize.md` |
| personality, fun, charm, character, warmer, more human, memorable | `reference/delight.md` |
| copy, wording, labels, button text, errors, messages, confusing text | `reference/clarify.md` |
| edge cases, long text, long names, errors, what if it fails, other languages | `reference/harden.md` |
| mobile, phone, small screens, tablet, responsive, desktop, print | `reference/adapt.md` |
| first run, empty state, onboarding, getting started, a welcome | `reference/onboard.md` |
| motion, animation, transitions, hover effects, it feels static | `reference/animate.md` |
| finish, tidy, final pass, clean up, details, ready to ship | `reference/polish.md` |

Comments name elements by `data-zen-id` (or a CSS selector). Those elements are the playbook's target; everything
else stays exactly as it is. A request with no picked elements costs no question round: with no picked elements, the target is the page the user is looking at (the context names it), and the move applies to its most prominent region that the request fits, or to the whole page when the user asks for the whole page; ask only when two regions fit equally and the choice changes the result, name the page in that question, and apply the answer to that page even if the context now names another. Every page shares `styles.css`: change its shared rules, tokens or tweaks only for a request that covers the whole site, and scope a change for one page or a few elements to them. When a comment does not fit a row, treat it as general design work: read
`reference/craft-floor.md` and do what the comment asks.

## How to design

- **The brief wins.** Honour pinned aesthetics, eras, materials, fonts and palettes even when they conflict with a
  saturated-pattern warning. A design system in the conversation is a pinned brief. Redirecting a clear brief
  toward your taste is failure.
- **Refinement preserves; redesign replaces.** Refinement keeps the incumbent identity, behaviour, copy and
  everything outside scope. Ask before replacing factual copy or adding claims. Redesign keeps the product's truth,
  content, function and constraints, but treats the old look as evidence and anti-reference: choose a replacement
  world with `reference/new-design.md`. Never split the difference into polish on the discarded look.
- **Loaded symbols stay out of the decoration.** A subject's world does not license emblems tied to militarism,
  supremacy or hate movements as motifs, badges or ornament, such as the Rising Sun flag's rays, the Confederate
  battle flag, or Nazi-era insignia and their stylised variants; reach for that world's neutral forms instead.
  Content that documents such a symbol as fact stays as it is.
- **Visual authority is evidence, not a filename.** A design already in the folder has a world, even with no
  design system named; read its `styles.css` before deciding whether to preserve, expand or replace it.
