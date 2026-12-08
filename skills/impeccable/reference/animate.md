<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/animate.md (Apache-2.0). Changed for the studio: no native platforms, no motion capture or reviewer (the motion is checked in the CSS), no libraries. See ../VENDORED.md. -->
# Animate

Use motion to explain state, relationship and hierarchy, or to create one authored moment the page has earned.
Decoration without purpose is animation debt.

The target is the elements the comment block names, by `data-zen-id`, or the page's motion language when the
comment is about the whole. Motion lives in `styles.css` (transitions, keyframes) and, where it needs sequencing,
in a page's inline script.

---

## Visitor mode

- **Persuade + Experience:** motion may carry the voice. Prefer one rehearsed focal sequence to repeated section
  reveals.
- **Operate + Read:** motion serves feedback, state and continuity. Keep routine transitions fast and do not make
  visitors wait through page-load choreography.

## Find the job

Read the existing motion in `styles.css`, the interaction states, and the target. Find only the places where motion
would:

- acknowledge an action;
- make a state change or spatial relationship legible;
- preserve continuity through navigation or a layout change;
- direct attention at a meaningful moment;
- embody the selected visual world.

Do not animate a static area merely because it exists.

## Set the motion thesis

Decide before writing:

- **Focal moment:** the one sequence or interaction that deserves authorship, if any.
- **Continuity:** the state, layout or navigation changes that need explaining.
- **Feedback:** the controls and outcomes that need acknowledging.
- **Budget:** which effects may be expensive and how often they run.

The focal moment must come from this product and this page's concept. A generic fade-and-rise, hover lift, parallax
layer or scroll reveal is not a thesis.

## Choose material by meaning

Transform and opacity are reliable foundations, not the entire palette. Choose properties for what the transition
communicates:

- **Continuity and relationship:** FLIP-style transforms, view transitions within one page
  (`document.startViewTransition`), or deliberate spatial movement. A cross-page `@view-transition` cannot be seen
  in the studio preview (each page opens in a new frame) and only works in the exported site, so it is not a first
  choice: the user would never see it while judging the design.
- **Focus and depth:** bounded blur, filter, backdrop, light or shadow changes.
- **Reveal and composition:** masks, clip paths, cropping or controlled occlusion.
- **Material and energy:** colour, gradient position, texture or distortion when the world supports them.
- **State and feedback:** the smallest change that makes cause and result unmistakable.

Do not stack techniques for spectacle. One strong material idea, carried through the focal sequence and quiet
supporting states, is usually enough.

Sibling stagger is right when a list appears as a list. Cap the total delay, and never reinterpret every scrolled
section as a staggered list.

## Timing and easing

Timing expresses distance and consequence:

| Duration | Typical use |
|---|---|
| 100–150 ms | immediate feedback |
| 150–300 ms | routine state change |
| 300–500 ms | layout, overlay or view transition |
| 500–800 ms | a deliberately authored focal entrance |

Exit faster than entrance. Use natural deceleration such as `cubic-bezier(0.16, 1, 0.3, 1)` for confident arrivals;
do not use bounce or elastic curves by reflex. Long feedback feels like latency. A duration worth nudging can be a
tweak (`ms`), in the form the design-studio skill gives.

## Hover

Hover motion never moves a neighbour or takes its pointer target. Keep the hovered element still and let a child
carry the motion (`.card:hover .card-surface { transform: translateY(-2px) }`). An element that moves itself slides
out from under a pointer near its edge and flickers. Optional previews wait for the pointer to settle: set
`transition-delay` on the hover state only, so leaving is not delayed.

## Implement

- CSS transitions and keyframes for declarative state and bounded sequences.
- The Web Animations API in an inline script for interruption, sequencing and dynamic values.
- View transitions when continuity across states within a page is the point; a cross-page `@view-transition` only
  as an extra for the exported site, never the motion the design depends on, since the preview cannot show it.
- Scroll-driven animation (`animation-timeline`) only when the scroll relationship itself carries meaning, with a
  static fallback under `@supports`.
- No library: the preview loads nothing from the network, and CSS and the Web Animations API cover the need.

Keep content visible in the default state, so a failed script never hides the page: animate from the visible state,
or add the hidden starting state only from script. Avoid animating layout-driving properties such as `width`,
`height`, `top`, `left` and margins; use FLIP, transforms or grid techniques. Bound blur, filter, shadow and canvas
work to isolated regions. Apply `will-change` only during a known animation.

## Accessibility and control

Nothing plays sound. Any nonessential loop stops when offscreen or hidden (an `IntersectionObserver`,
`visibilitychange`).

Every animation needs a `prefers-reduced-motion` path with an intentional alternative. Remove or reduce spatial
movement while keeping the opacity, colour and state transitions that carry meaning. Reduced motion means fewer and
gentler animations, not disabling all motion; feedback that confirms an action stays legible.

## Verify

You cannot watch the motion, so read every transition, keyframe and script you wrote and check:

- The focal motion is specific to the selected world and page.
- Every supporting animation explains feedback, state or relationship.
- Durations and easings match the table; exits are faster than entrances.
- Every element is visible in its default state, before any script runs.
- Interruption works: a transition reversed mid-way, a second click during a sequence.
- Each `@keyframes` and transition has its `prefers-reduced-motion` alternative.
- Expensive effects are bounded to a region and run only while visible.
- Removing an animation would lose meaning or authored character, not merely decoration.

Say in your reply that the motion was checked in the code and not watched.

When motion earns its place, stop; a final pass is [polish.md](polish.md), when the user asks for one.
