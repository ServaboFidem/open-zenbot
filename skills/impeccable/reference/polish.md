<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/polish.md (Apache-2.0). Changed for the studio: the system is styles.css and the design system, evidence is read from the files, and the critique snapshots and detector are left out. See ../VENDORED.md. -->
# Polish

Polish is refinement, never concealed redesign. Preserve the incumbent visual world, content, behaviour and
everything outside scope. If the concept itself is wrong, say so and recommend a redesign ([new-design.md](new-design.md))
or [bolder.md](bolder.md) instead of smuggling in a replacement.

The target is the elements the comment block names, by `data-zen-id`, or the whole site when the comment asks for a
final pass. Keep every id.

## 1. Establish the system

Read the design system (if one is picked), the tokens on `:root` in `styles.css`, the shared rules, and the pages
around the target. The system is what they already do consistently.

Classify each drift before fixing it:

- **missing token:** the system needs a reusable value on `:root`;
- **one-off implementation:** an existing shared rule or pattern should replace it;
- **conceptual mismatch:** the flow, information architecture or hierarchy differs from comparable pages of the
  site;
- **local defect:** the implementation is simply incomplete or inconsistent.

Fix the cause at the narrowest correct level. Ask, once with the question form, when a binding system principle
cannot be inferred.

## 2. Gather the evidence

You cannot use the page, so read it: each page's markup in order, and `styles.css` at every width its media queries
give. Determine:

- whether each path is complete;
- the quality bar the brief sets;
- what was deliberately left unfinished;
- the states, content lengths and input methods visitors will actually meet.

## 3. Triage

Separate functional defects from cosmetic ones and fix in this order:

1. broken or blocked tasks, misleading state and inaccessible paths;
2. missing loading, empty, error, success, disabled and permission states;
3. flow, hierarchy, responsive and system drift;
4. visual and motion inconsistencies;
5. file cleanup.

Do not perfect one corner while leaving the rest below the same bar.

## 4. Polish the whole path

### Flow and hierarchy

- Match the site's other pages in mental model, terminology, disclosure and save behaviour.
- Make the primary task and current state obvious without flattening every element to equal weight.
- Make sure arrival, transition, empty and recovery paths connect instead of behaving as isolated pages; every
  relative link between pages points at a page that exists.

### Layout and type

- Align to the spacing scale; fix optical as well as mathematical alignment.
- Group related content tightly and separate distinct groups generously.
- Keep same-role typography consistent; check measure, wrapping, longer translations and zoom.
- Check every width the media queries give, not only the widest.

### Colour, pictures and icons

- Use the tokens, and keep colour meanings stable across themes.
- Work out text, control and focus contrast in every state.
- Keep icons one family: one stroke, weight and size, optically aligned.
- Give every picture `width` and `height` (or an `aspect-ratio`) so the page does not jump, and useful alt text.

### Interaction and state

- Every control has default, hover, focus, active, disabled, loading, error and success behaviour where it can
  reach them.
- Keep visible keyboard focus, a logical tab order, labels and 44 by 44 px touch targets.
- Keep motion coherent, interruptible and light. Do not add animation merely to make polish visible.
- Draw long, missing, translated, offline, slow and permission-limited content where the product can meet it.

### Content and files

- Keep terminology, capitalisation, punctuation and factual copy consistent. Ask before changing claims.
- Remove dead rules, unused selectors and duplicated declarations from `styles.css`, checking first that no page
  uses them.
- Replace one-off styles with the shared rule where the system owns the pattern.
- Promote genuinely reusable values to tokens; do not make a token for one local exception.

## 5. Verify and finish

Walk the whole path again, as mouse, keyboard and touch would. Check:

- phone, intermediate and wide layouts;
- loading, empty, error, success, disabled, long-content and missing-content states;
- zoom, contrast, focus, semantics and screen-reader names;
- [craft-floor.md](craft-floor.md)'s Verify list, the browser surfaces above all;
- agreement with the design system, the site's other pages, and the comment's scope.

Finish by reading your own changes once more: remove accidental churn, orphaned rules and redundant values. Stop
when the path is complete and consistently finished.
