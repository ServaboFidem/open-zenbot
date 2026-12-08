<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/distill.md (Apache-2.0). Changed for the studio: the target is the elements the comment block names, a question goes in the question form, and the code section is about styles.css and the pages. See ../VENDORED.md. -->
# Distill

Strip a design to its essence. Remove anything that doesn't earn its place: redundant elements, repeated
information, decorative noise, cosmetic complexity.

The target is the elements the comment block names, by `data-zen-id`, or the page when the comment is about the
whole of it. When you remove an element, its `data-zen-id` goes with it; keep every other id as it is.

---

## Assess the current state

Analyse what makes the design feel complex or cluttered:

1. **Identify complexity sources**:
   - **Too many elements**: competing buttons, redundant information, visual clutter
   - **Excessive variation**: too many colours, fonts, sizes, styles without purpose
   - **Information overload**: everything visible at once, no progressive disclosure
   - **Visual noise**: unnecessary borders, shadows, backgrounds, decorations
   - **Confusing hierarchy**: unclear what matters most
   - **Feature creep**: too many options, actions, or paths forward

2. **Find the essence**:
   - What's the visitor's primary goal? (There should be ONE)
   - What's actually necessary vs nice-to-have?
   - What can be removed, hidden, or combined?
   - What's the 20% that delivers 80% of the value?

If any of these are unclear from the brief and the files, do not guess. Ask once with the question form and stop
until the answer arrives.

Simplicity is not about removing features. It's about removing obstacles between visitors and their goals. Every
element should justify its existence.

## Plan the simplification

Make a ruthless editing plan:

- **Core purpose**: what's the ONE thing this should accomplish?
- **Essential elements**: what's truly necessary to achieve that purpose?
- **Progressive disclosure**: what can be hidden until needed?
- **Consolidation opportunities**: what can be combined or integrated?

Expect to say no to good ideas to make room for great execution.

## Simplify the design

Remove complexity across these dimensions:

### Information architecture
- **Reduce scope**: remove secondary actions, redundant information
- **Progressive disclosure**: hide complexity behind clear entry points (`<details>`, step-through flows)
- **Combine related actions**: merge similar buttons, consolidate forms, group related content
- **Clear hierarchy**: ONE primary action, few secondary actions, everything else tertiary or hidden
- **Remove redundancy**: if it's said elsewhere, don't repeat it here

### Visual simplification
- **Reduce the palette**: keep 1–2 decorative or brand colours plus neutrals, not 5–7; keep semantic colours
  (success, warning, error) and pair each with a non-colour cue
- **Limit typography**: one font family, 3–4 sizes maximum, 2–3 weights
- **Remove decorations**: eliminate borders, shadows, backgrounds that don't serve hierarchy or function
- **Flatten structure**: reduce nesting, remove unnecessary containers; never nest cards inside cards
- **Remove unnecessary cards**: cards aren't needed for basic layout; use spacing and alignment instead
- **Consistent spacing**: use one spacing scale, remove arbitrary gaps

### Layout simplification
- **Linear flow**: replace complex grids with simple vertical flow where possible
- **Remove sidebars**: move secondary content inline or hide it
- **Full width**: use available space generously instead of complex multi-column layouts
- **Consistent alignment**: pick left or centre, stick with it
- **Generous white space**: let content breathe, don't pack everything tight

### Interaction simplification
- **Reduce choices**: fewer buttons, fewer options, a clearer path forward (the paradox of choice is real)
- **Smart defaults**: make common choices automatic, only ask when necessary
- **Inline actions**: replace modal flows with inline editing where possible
- **Remove steps**: can the flow lose a step?
- **Clear next action**: ONE obvious next action, not five competing ones

### Content simplification
- **Shorter copy**: cut filler, not meaning
- **Active voice**: "Save changes" not "Changes will be saved"
- **Remove jargon**: plain language always wins
- **Scannable structure**: short paragraphs, lists, clear headings
- **Essential information only**: remove marketing fluff, hedging
- **Remove redundant copy**: no headers restating intros, no repeated explanations, say it once

### File simplification
- **Remove unused rules**: dead selectors in `styles.css` that no page uses any more
- **Flatten the markup**: reduce wrapper depth
- **Consolidate styles**: merge near-identical rules, reuse the tokens instead of one-off values
- **Reduce variants**: does that button need 12 variations, or can 3 cover 90% of cases?

Before deleting a rule from `styles.css`, check no other page uses it: the sheet is shared by every page.

**Avoid**:
- Removing necessary functionality (simplicity ≠ feature-less)
- Sacrificing accessibility for simplicity (clear labels and ARIA still required)
- Making things so simple they're unclear (mystery ≠ minimalism)
- Removing information visitors need to make decisions
- Eliminating hierarchy completely (some things should stand out)
- Oversimplifying complex domains (match complexity to actual task complexity)

## Verify the simplification

Read the result back and check that simplification improved usability:

- **Faster task completion**: can visitors accomplish their goals more quickly?
- **Reduced cognitive load**: is it easier to understand what to do?
- **Still complete**: are all necessary features still reachable?
- **Clearer hierarchy**: is it obvious what matters most?

## Say what was removed

If you removed features, sections or options, say in your reply what went and why, so the user can ask for any of
it back.

When the cuts feel right, stop; a final pass is [polish.md](polish.md), when the user asks for one. As Antoine de
Saint-Exupéry put it: "Perfection is achieved not when there is nothing more to add, but when there is nothing
left to take away."
