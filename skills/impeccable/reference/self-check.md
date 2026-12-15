<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/critique-rubric.md (Apache-2.0). Shortened to a self-check the Designer runs on its own files before attaching a first version; the scoring tables and the reviewer's report are left out. See ../VENDORED.md. -->
# Self-check before attaching

Run this once against the pages and `styles.css` you just wrote, after the craft floor's Verify pass. Walk the
primary action of each page as the visitor would, reading the markup in order. Report nothing to the user unless
it changes what they should know; fix what fails, then attach.

## 1. The look

- Could someone guess the aesthetic from the category alone? Did it land in one of the clustered looks in
  [new-design.md](new-design.md) without the brief asking for it? If so, rework it before anything else.
- Does anything from the craft floor's refuse list appear that the brief's own words did not earn?
- If someone left after the first viewport, would they describe a thing, or only a mood?

## 2. Cognitive load

Cognitive load is the total mental effort required to use an interface. Three kinds: **intrinsic** (the task
itself: structure it with steps, defaults and progressive disclosure), **extraneous** (bad design: confusing
navigation, unclear labels, clutter, inconsistent patterns, needless steps; eliminate it ruthlessly) and
**germane** (learning effort that leads to mastery; support it with consistent patterns and feedback).

Check each:

- **Single focus:** the primary task can be done without distraction from competing elements.
- **Chunking:** information comes in digestible groups (≤4 items a group).
- **Grouping:** related items are visibly grouped (proximity, borders, shared background).
- **Visual hierarchy:** it is immediately clear what matters most.
- **One thing at a time:** one decision before the next.
- **Minimal choices:** ≤4 visible options at any decision point.
- **Working memory:** nothing from a previous page must be remembered to act on this one.
- **Progressive disclosure:** complexity appears only when it is needed.

Two or more failures: fix them before attaching.

The working memory rule: people hold about four items at once. One primary action, one or two secondary, the rest
grouped; at most five top-level navigation items; one reading path in an article, with related links gathered at
the end; one decision a screen on a gallery index.

The common violations: the wall of options (10+ choices with no hierarchy), the memory bridge (step 3 needs what
was on step 1), hidden navigation (no current location shown), the jargon barrier, the visual noise floor (every
element the same weight), the inconsistent pattern, the multi-task demand, and the context switch (jumping between
pages to gather what one decision needs).

## 3. The ten heuristics

Read each as a question about the pages, and fix every one you would honestly score below good:

1. **Visibility of system status:** loading, confirmation, progress and current location are shown.
2. **Match with the real world:** the visitor's words and order, not the system's.
3. **User control and freedom:** a way back, out, or undo at every step.
4. **Consistency and standards:** the same action looks and works the same everywhere, and follows convention.
5. **Error prevention:** constraints, defaults and confirmations stop mistakes before they happen.
6. **Recognition rather than recall:** options, labels and context are visible, not remembered.
7. **Flexibility and efficiency:** shortcuts and fast paths for people who come back often.
8. **Aesthetic and minimalist design:** only what each step needs; every element earns its place.
9. **Recognise, diagnose, recover from errors:** plain language, the exact problem, a fix, the user's work kept.
10. **Help and documentation:** help where the question arises, task-focused and short.

## 4. Walk it as two or three people

Pick the people this page serves, walk its primary action as each, and fix their red flags:

| Page | Walk it as |
| --- | --- |
| Landing page, marketing | Jordan, Riley, Casey |
| Dashboard, admin | Alex, Sam |
| Shop, checkout | Casey, Riley, Jordan |
| Onboarding | Jordan, Casey |
| Data-heavy | Alex, Sam |
| Forms, wizards | Jordan, Sam, Casey |

- **Alex, the impatient expert.** Skips instructions, wants shortcuts and bulk actions, leaves if anything is slow
  or patronising. Red flags: forced tutorials, no keyboard path for primary actions, slow animations that cannot be
  skipped, one-at-a-time work where batch is natural, needless confirmations.
- **Jordan, the confused first-timer.** Reads everything, takes labels literally, will leave rather than guess. Red
  flags: icon-only navigation, unexplained jargon, no visible help, an unclear next step, no confirmation that an
  action worked.
- **Sam, who depends on accessibility.** Screen reader, keyboard only, maybe low vision or 200% zoom. Red flags:
  click-only interactions, missing or invisible focus, meaning carried by colour alone, unlabelled fields or
  buttons, time limits without extension, custom components that break the reading order.
- **Riley, the stress tester.** Empty states, very long strings, emoji, going back mid-flow. Red flags: features that
  look like they work but do not, errors that leave the page broken, empty states with no guidance, inconsistent
  behaviour between similar parts.
- **Casey, distracted on a phone.** One thumb, interrupted, slow connection. Red flags: key actions out of thumb
  reach, progress lost on interruption, typing where a choice would do, heavy pictures everywhere, tap targets
  under 44 by 44 px or too close together.

When the brief describes its real audience, walk it once more as that person too; never invent audience details
the brief does not give.
