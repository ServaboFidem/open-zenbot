<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/layout.md (Apache-2.0). Changed for the studio: one assessment read from the files in place of the detector and sub-agents, no native platforms, and the live-mode parameter becomes a tweak. See ../VENDORED.md. -->
# Layout

Layout turns product priority into reading order, grouping, rhythm and usable space. Diagnose the structural
problem before moving boxes.

The target is the elements the comment block names, by `data-zen-id`. With no picked elements, the target is the page the user is looking at (the context names it), and the move applies to its most prominent region that the request fits, or to the whole page when the user asks for the whole page; ask only when two regions fit equally and the choice changes the result. Name the page in that question, and apply the answer to that page, even if the context now names another. Move or regroup elements in the markup
freely, but keep each one's `data-zen-id`; a wrapper you add gets an id of its own.

---

## Visitor mode

- **Persuade + Experience:** composition may be asymmetric, fluid or intentionally disruptive when the selected world
  earns it.
- **Operate + Read:** predictable structure, stable density and navigable linearity are affordances.

Preserve the established visual world. A layout change works on structure inside it; replacing the identity belongs
to [new-design.md](new-design.md).

## The assessment

Read the target's markup and the rules in `styles.css` that lay it out, and answer every question below with a
selector and value from the files:

- **Reading order:** Apply the squint test. With detail blurred, could you still identify the primary element, the
  secondary element and the major groups in order?
- **Grouping:** Are related items close and distinct groups separated, or are containers compensating for weak
  proximity?
- **Rhythm:** Do tight and generous intervals create a deliberate cadence, or is one spacing value repeated until
  everything has equal weight?
- **Structure:** Does the topology match the content and task? Are repeated cards, columns or sections genuinely
  equivalent, or merely a template default?
- **Density:** Does the amount of information per region fit how often it is used, how hard its decisions are, and
  the visitor mode?
- **Adaptation:** At narrow, intermediate, wide, zoomed and translated states, what reorders, collapses, wraps,
  scrolls or stays fixed? Does the markup order (and so focus order) still agree with the visual order?
- **Extremes:** Do long content, empty states, overlays, sticky elements and small touch targets expose structural
  failures?

## Set the spatial thesis

Before editing, name:

- the primary reading or task path;
- what belongs together and what must separate;
- which element leads and which supports;
- the intended density and spacing rhythm;
- how the structure changes across containers, widths, input modes and content extremes.

Choose the simplest structural model that expresses those relationships. Use layout primitives (grid, flex,
`gap`, flow) for the relationships they control, and name reusable spacing and container values as tokens by their
role.

## Apply

- Group by meaning. Use proximity before adding containers or decoration.
- Create rhythm through deliberate contrast between tight and generous intervals.
- Use a spacing scale on `:root` rather than one-off values. A 4-unit base usually provides the useful middle steps
  that an 8-only scale misses.
- Let hierarchy follow product priority, not template defaults.
- Keep distinct content visually distinct without turning every group into an isolated box.
- Make responsive behaviour structural: reorder, collapse, reflow or reveal based on what remains important.
- Prefer container queries when the same component appears in different contexts.
- Use `gap` for sibling rhythm when it expresses the relationship more directly than child margins.
- Keep touch targets usable (44 by 44 px) even when their visible marks are small.
- Use depth only when it clarifies state or hierarchy.
- Make optical corrections (a heading's side bearing, an icon's visual centre) deliberately, and say which ones
  you made, since you cannot see them.

Variation is not a goal by itself. Repetition should support recognition; break it only when content or priority
changes.

## Verify

- The squint test still reveals the primary, secondary and major groups in order.
- The reading and task path stays clear at every width the media queries give.
- Related content groups naturally; unrelated content does not blur together.
- Tight and generous spacing create intentional rhythm instead of monotonous repetition.
- Density matches how often the page is used and how complex its content is.
- Long text, empty states, translation and zoom do not break the structure.
- Keyboard, touch and assistive-technology order agree with the visual order.
- Every `data-zen-id` the target had is still there.

Answer each item with a selector and value from the files. Do not substitute a bare "yes" for verification.

When the structure holds, stop; a final pass is [polish.md](polish.md), when the user asks for one.

## A tweak for density

Spacing authored against one density variable (`calc(var(--space) * 2)`) can be offered as a spacing tweak, in the
form the design-studio skill gives, so the user can move the whole rhythm in the app.
