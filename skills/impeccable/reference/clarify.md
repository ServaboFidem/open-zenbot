<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/clarify.md (Apache-2.0). Changed for the studio: the target is the elements the comment block names, and the studio's plain-text elements. See ../VENDORED.md. -->
# Clarify

Rewrite unclear interface text so visitors understand what happened, what matters, and what to do next. Preserve
factual meaning, product terminology and brand voice.

The target is the text elements the comment block names, by `data-zen-id`. With no picked elements, the target is the page the user is looking at (the context names it), and the move applies to its most prominent region that the request fits, or to the whole page when the user asks for the whole page; ask only when two regions fit equally and the choice changes the result. Name the page in that question, and apply the answer to that page, even if the context now names another. Rewrite their words in place and keep
each id. Know the audience's knowledge and emotional state first, from the brief and the page around the target.

## Audit the language

Read the whole interaction path, not isolated strings. Identify:

- ambiguous nouns, verbs and actions;
- internal jargon or assumed knowledge;
- vague labels, outcomes and system states;
- missing consequences, recovery or timing;
- inconsistent terminology and capitalisation;
- redundant headings, intros, helper text and confirmations;
- text that would break at narrow widths or in translation;
- tone that ignores stress, risk, success or urgency.

Infer the audience and task from the brief and the surrounding page. Ask before changing factual claims, legal
meaning, or a term that may be domain-specific.

## Set the message hierarchy

For each state, decide:

1. the one fact the visitor needs now;
2. the action available next;
3. supporting context that changes the decision;
4. the appropriate tone for this moment.

Say each idea once. If the heading already explains the state, the introduction should add new information or
disappear.

## Rewrite by function

### Actions and navigation

Use a specific verb and object when the outcome is not already obvious. Labels describe what will happen, not the
gesture used to trigger it. Keep the same noun and verb for the same concept across every page.

For destructive actions, name the object and consequence. Prefer undo over confirmation when recovery is safe. When
confirmation is necessary, name the action on both the message and the button instead of using `Yes`, `No`, `OK` or
`Submit`.

### Forms

Use persistent labels; placeholders are examples, not labels. Put format and eligibility requirements before
submission. Explain why information is requested only when it is not obvious. Required and optional treatment is
consistent.

Validation says what needs attention and how to correct it without blaming the visitor. Keep related instructions
near the field and tie errors to it (`aria-describedby`) so they are announced.

### Errors and permissions

An actionable error answers:

1. what failed;
2. why, when known and useful;
3. how to recover or what alternative remains.

Do not expose internal codes as the primary message. Do not promise a cause or resolution the system cannot know.
Treat privacy, payment, deletion, access loss and blocked work seriously; warmth is welcome, jokes are not.

### Loading, empty and success states

Loading text names the real operation and sets an honest expectation when the wait is meaningful. Show determinate
progress when available; never invent progress.

An empty state distinguishes first use, no results, filters, permissions and failure. Explain the state and offer the
next useful action.

Success confirms the completed outcome and mentions the next consequence only when it changes what the visitor
should do. Routine success is brief.

### Help and instructional text

Helper text answers an implicit question instead of restating the control. Use progressive disclosure for uncommon
detail. Link text makes sense out of context; icon-only controls need accessible names (`aria-label`).

## Voice, accessibility and translation

Voice stays consistent; tone adapts to the moment. Use plain language without flattening terminology the audience
genuinely knows.

- Write complete messages rather than fragments stitched together.
- Allow for text growing in translation instead of abbreviating early.
- Make alt text convey the picture's information; use empty alt for decoration.
- Keep screen-reader names aligned with visible labels and outcomes.
- Do not rely on punctuation, colour or an icon to carry the message alone.

Do not vary words for literary effect in an interface.

## Verify

Read the flow in context and check:

- comprehension without hidden product knowledge;
- actionability at errors, empty states and decision points;
- factual accuracy and consistent terminology across pages;
- scanability at narrow widths and 200% zoom;
- long names, longer translations, plurals and changing values;
- accessible names and announced state changes;
- tone that fits the consequence and emotional context.

The final copy is as short as it can be without removing meaning or recovery.

When the language reads cleanly, stop; a final pass is [polish.md](polish.md), when the user asks for one.
