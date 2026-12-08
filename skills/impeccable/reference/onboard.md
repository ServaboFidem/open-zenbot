<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/onboard.md (Apache-2.0). Changed for the studio: the target is the elements the comment block names, the library suggestions become inline code, and analytics and user testing become states the design shows. See ../VENDORED.md. -->
# Onboard

Get visitors to first value as fast as possible. Onboarding's job is not to teach the product. Its job is to get
people to the moment that proves the product is worth their time.

The target is the elements the comment block names, by `data-zen-id`: an empty state, a welcome, a first-run flow,
or the page that a new visitor meets. Know two things first, from the brief or by asking once with the question
form: the "aha moment" the visitor should reach, and their experience level.

## Assess onboarding needs

Understand what visitors need to learn and why:

1. **The challenge**:
   - What are visitors trying to accomplish?
   - What's confusing or unclear about the current experience?
   - Where would they get stuck or drop off?
   - What's the "aha moment" they should reach?

2. **The visitors**:
   - What's their experience level? (Beginners, power users, mixed?)
   - What's their motivation? (Excited and exploring? Required by work?)
   - What's their time commitment? (5 minutes? 30 minutes?)
   - What alternatives do they know? (Coming from a competitor? New to the category?)

3. **Success**:
   - What's the minimum they need to learn to succeed?
   - What's the key action they should take? (A first project? A first invite?)
   - What on the page shows that onboarding worked?

Onboarding should get visitors to value as quickly as possible, not teach everything possible.

## Principles

### Show, don't tell
- Demonstrate with working examples, not just descriptions
- Real functionality in onboarding, not a separate tutorial mode
- Progressive disclosure: one thing at a time

### Make it optional (when possible)
- Let experienced visitors skip it
- Don't block access to the product
- A visible "Skip" or "I'll explore on my own"

### Time to value
- Reach the "aha moment" as soon as possible
- Front-load the most important concepts
- Teach the 20% that delivers 80% of the value
- Save advanced features for discovery in context

### Context over ceremony
- Teach features when visitors need them, not up front
- Empty states are onboarding opportunities
- Hints at the point of use

### Respect the visitor's intelligence
- Don't patronise or over-explain
- Be concise and clear
- Assume visitors can figure out standard patterns

## Design onboarding experiences

### First-run onboarding

**Welcome screen**:
- A clear value proposition (what is this?)
- What the visitor will learn or accomplish
- An honest time estimate
- A way to skip

**Account setup**:
- Minimal required information (collect more later)
- Why each piece is asked for
- Smart defaults
- Sign-in with an existing account where it fits

**Core concepts**:
- 1–3 core concepts (not everything)
- Simple language and examples
- Interactive when possible (do, don't just read)
- Progress shown (step 1 of 3)

**First success**:
- Guide the visitor to accomplish something real
- Pre-filled examples or templates
- Celebrate completion (but don't overdo it)
- Clear next steps

### Feature discovery and adoption

**Empty states**: instead of blank space, show:
- What will appear here (a description and an illustration)
- Why it's valuable
- A clear button to create the first item
- An example or template option

Example:
```
No projects yet
Projects help you organise your work and collaborate with your team.
[Create your first project] or [Start from a template]
```

**Hints in context**:
- Appear at the relevant moment (the first time the visitor meets a feature)
- Point directly at the relevant element
- A brief explanation and its benefit
- Dismissable, with "Don't show again"
- An optional "Learn more" link

**Feature announcements**:
- What's new and why it matters
- A way to try it at once
- Dismissable

**Progressive onboarding**:
- Teach features as visitors encounter them
- Marks on new or unused features
- Complexity unlocked gradually (not every option at once)

### Guided tours

**When to use**:
- Complex interfaces with many features
- Significant changes to an existing product
- Domain tools that need domain knowledge

**How to design**:
- Spotlight one element at a time (dim the rest)
- Short tours (3–7 steps)
- Free movement between steps
- A "Skip tour" option
- Replayable from a help menu

**Best practice**:
- Interactive over passive (let the visitor click real buttons)
- Workflow, not features ("Create a project", not "This is the project button")
- Sample data so actions work

### Interactive tutorials

**When to use**:
- Visitors need hands-on practice
- Concepts are complex or unfamiliar
- High stakes (better to practise somewhere safe)

**How to design**:
- A sandbox with sample data
- Clear objectives ("Create a chart showing sales by region")
- Step-by-step guidance
- Confirmation that they did it right
- A graduation moment

### Help in the product

- Help links in context throughout the interface
- A keyboard shortcut reference
- A searchable help page
- `?` near complex features, "Learn more" in hints, shortcut hints on controls (`⌘K` on the search box)

## Empty state design

A first-use empty state carries all five parts below. The other kinds listed after them need fewer: a user-cleared
state stays light, and a no-results state mostly needs a way out.

### What will be here
"Your recent projects will appear here"

### Why it matters
"Projects help you organise your work and collaborate with your team"

### How to get started
[Create project] or [Start from a template]

### Visual interest
An illustration or icon, drawn as inline SVG in the world's style (not just text on a blank page)

### Help in context
"Need help getting started? [Read the 2-minute guide]"

**Empty state kinds**:
- **First use**: never used this feature (emphasise value, offer a template)
- **User cleared**: deliberately deleted everything (light touch, easy to recreate)
- **No results**: search or filter returned nothing (suggest a different query, clear the filters)
- **No permission**: can't access (why, and how to get access)
- **Error**: failed to load (what happened, a retry)

## Implementation

Hints, tours and dialogs are built in the page itself, with an inline script and no library: the preview loads
nothing from the network. A dialog uses `<dialog>` (focus kept inside, Escape closes it); a hint uses the Popover API
or a positioned element tied to its target with `aria-describedby`.

The preview runs the page sandboxed, where storage is not available (`localStorage` throws): keep a "seen" or
"dismissed" state in a variable, and wrap any storage call in `try`, so the page still works. Draw both states (before and after dismissal) so the builder sees each, and note in your reply that
the real product should remember a dismissal per account and per onboarding version, so a shared browser does not
hide one account's onboarding behind another's.

Show onboarding once: track completion and respect dismissals.

**Avoid**:
- Forcing visitors through long onboarding before they can use the product
- Patronising them with obvious explanations
- Showing the same hint again after it was dismissed
- Blocking the whole page during a tour
- A separate tutorial mode disconnected from the real product
- Overwhelming with information up front
- Hiding "Skip" or making it hard to find
- Showing first-run onboarding to returning visitors

## Verify onboarding quality

You cannot watch a visitor, so read the flow as Jordan, the confused first-timer, and Alex, the impatient expert
([self-check.md](self-check.md)):

- **Time to value**: how many steps until the first real success? Could one go?
- **Comprehension**: does each step say what it is for in a line?
- **Action**: is the next step obvious at every point?
- **Skip**: can Alex leave the flow from its first screen?
- **Every empty state**: does each kind above have its state where the page can reach it?

When visitors would reach the aha moment fast, stop; a final pass is [polish.md](polish.md), when the user asks for
one.
