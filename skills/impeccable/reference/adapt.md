<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/adapt.md (Apache-2.0). Changed for the studio: web only (the native variant is left out), device testing becomes checks on the media queries, and pictures keep one src. See ../VENDORED.md. -->
# Adapt

Adapt an existing design to a different context: another screen size, device, input or use. The trap is treating
adaptation as scaling. The job is rethinking the experience for the new context.

The target is the elements the comment block names, by `data-zen-id`, or the page when the comment is about how
the whole of it works on a phone, a tablet, a large screen or paper. Most of the change lands in media and
container queries in `styles.css`; the markup keeps its ids.

---

## Assess the adaptation

Understand what needs adapting and why:

1. **The source context**:
   - What was it designed for originally? (Desktop? Phone?)
   - What assumptions were made? (A large screen? A mouse? A fast connection?)
   - What works well in the current context?

2. **The target context**:
   - **Device**: phone, tablet, desktop, TV, print?
   - **Input method**: touch, mouse, keyboard?
   - **Screen constraints**: size, resolution, orientation?
   - **Connection**: fast wifi, slow mobile, offline?
   - **Usage context**: on the go vs at a desk, a quick glance vs focused reading?
   - **Expectations**: what do visitors expect on this kind of device?

3. **The challenges**:
   - What won't fit? (Content, navigation, features)
   - What won't work? (Hover states on touch, tiny touch targets)
   - What's inappropriate? (Desktop patterns on a phone, phone patterns on a desktop)

Adaptation is rethinking the experience for the new context, not scaling pixels.

## Plan the strategy

### Phone (desktop → phone)

**Layout**:
- One column instead of several
- Stacking instead of side by side
- Full-width components instead of fixed widths
- Bottom navigation instead of top or side navigation, where the site is used like an app

**Interaction**:
- Touch targets 44 by 44 px minimum, nothing that depends on hover
- Swipe where it is expected (lists, carousels), never as the only way
- Bottom sheets instead of dropdowns
- Thumbs first: controls within thumb reach
- Larger tap areas with more space between them

**Content**:
- Progressive disclosure (don't show everything at once)
- The primary content first (secondary content in `<details>` or further down)
- Shorter text
- Body text 16px minimum

**Navigation**:
- A menu button and drawer, or bottom navigation
- Less navigation complexity
- A sticky header for context
- A way back in every flow

### Tablet (the hybrid)

**Layout**:
- Two columns (not one, not three)
- Side panels for secondary content
- Master and detail views (a list and its detail)
- Adaptive by orientation (portrait vs landscape)

**Interaction**:
- Both touch and pointer
- 44 by 44 px targets, but denser layouts than a phone allows
- A side navigation drawer
- Multi-column forms where they help

### Desktop (phone → desktop)

**Layout**:
- Several columns (use the horizontal space)
- Side navigation always visible
- Several information panels at once
- A `max-width` on content (don't stretch to 4K)

**Interaction**:
- Hover states for extra information (never the only way to it)
- Keyboard shortcuts
- Drag and drop where it helps
- Multi-select with Shift and Cmd or Ctrl

**Content**:
- More information up front (less progressive disclosure)
- Tables with many columns
- Richer visualisations
- More detailed descriptions

### Print (screen → paper)

**Layout** (`@media print`):
- Page breaks at logical points (`break-before`, `break-inside: avoid`)
- Navigation, footer and interactive elements hidden
- Black and white, or limited colour
- Proper margins (`@page`)

**Content**:
- Shortened content expanded (full link addresses after links, hidden sections shown)
- A title on each page
- The print date and page title where they help

### Email (web → email)

**Layout**:
- Narrow (600px max)
- One column only
- Inline styles (no shared sheet), table-based layout for email clients

**Interaction**:
- Large, obvious buttons, not text links
- No hover states
- Links into the site for anything complex

## Implement

### Breakpoints

Choose breakpoints:
- Phone: 320–767px
- Tablet: 768–1023px
- Desktop: 1024px+
- Or content-driven breakpoints (where the design breaks)

### Layout techniques

- **Grid and flex**: reflow layouts on their own
- **Container queries**: adapt to the container, not the viewport
- **`clamp()`**: fluid sizing between a minimum and a maximum
- **Media queries**: different styles for different contexts
- **`display`**: show or hide elements per context

### Touch

- Bigger touch targets (44 by 44 px minimum)
- More space between interactive elements
- Nothing that only works on hover
- Touch feedback (`:active` states)
- Thumb zones (the bottom is easier to reach than the top)

### Content

- `display: none` sparingly: hidden content still loads
- Core content first, enhancements for larger screens
- `loading="lazy"` on pictures below the first viewport

### Navigation

- Complex navigation becomes a menu button and drawer on phones
- A bottom bar on phones, where the site is used like an app
- Persistent side navigation on desktop
- Breadcrumbs on smaller screens for context

**Avoid**:
- Hiding core functionality on phones (if it matters, make it work)
- Assuming desktop means a powerful device
- Different information architecture across contexts
- Breaking what visitors expect on their device
- Forgetting landscape on phones and tablets
- Generic breakpoints used blindly (use content-driven ones)
- Ignoring touch on desktop (many laptops have touch)

## Verify the adaptation

You cannot resize the preview, so read each media and container query in `styles.css` and lay the page out in your
head at each width:

- **Widths**: 320px, a tablet in both orientations, a wide desktop; nothing overflows horizontally at 320px
- **Inputs**: every hover state has a touch and keyboard equivalent; `@media (hover: hover)` guards hover-only
  flourishes
- **Targets**: interactive elements at 44 by 44 px on coarse pointers
- **Order**: the markup order still reads right when columns stack
- **Print**, when in scope: the `@media print` rules hide what paper cannot use

**Custom controls** (sliders, drag surfaces, scrollable control strips in an inline script): a before-and-after
slider can pass every width check and still refuse to drag on a phone. Check the script handles pointer events (not
only mouse events), sets `touch-action` so a swipe along the page's scroll axis scrolls the page, and a drag that
starts on the control along its axis moves the control. Say in your reply that gestures were checked in the code,
not on a device.

When the adaptation feels native to each context, stop; a final pass is [polish.md](polish.md), when the user asks
for one.

---

## Reference

### Mobile first

Start with base styles for the phone, and use `min-width` queries to layer on complexity. Desktop-first
(`max-width`) means phones load the desktop's rules first.

### Content-driven breakpoints

Don't chase device sizes; let content tell you where to break. Start narrow, stretch until the design breaks, add a
breakpoint there. Three breakpoints usually suffice (640, 768, 1024px). Use `clamp()` for fluid values without
breakpoints.

### Detect the input method, not just the screen size

**Screen size doesn't tell you the input method.** A laptop with a touchscreen, a tablet with a keyboard. Use
pointer and hover queries:

```css
/* Fine pointer (mouse, trackpad) */
@media (pointer: fine) {
  .button { padding: 8px 16px; }
}

/* Coarse pointer (touch, stylus) */
@media (pointer: coarse) {
  .button { padding: 12px 20px; }  /* larger touch target */
}

/* Device supports hover */
@media (hover: hover) {
  .card:hover .card-surface { transform: translateY(-2px); }  /* lift a child; the card stays the hit area */
}

/* Device doesn't support hover (touch) */
@media (hover: none) {
  .card { /* no hover state: use :active instead */ }
}
```

**Critical**: don't rely on hover for functionality. Touch users can't hover.

### Safe areas

Modern phones have notches, rounded corners and home indicators. Use `env()`:

```css
body {
  padding-top: env(safe-area-inset-top);
  padding-bottom: env(safe-area-inset-bottom);
  padding-left: env(safe-area-inset-left);
  padding-right: env(safe-area-inset-right);
}

/* With a fallback */
.footer {
  padding-bottom: max(1rem, env(safe-area-inset-bottom));
}
```

And set `viewport-fit` in each page's viewport tag:
```html
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
```

### Pictures

In the studio a picture is one file in `images/`, referenced by one quoted `src`; the preview shows only that, so
do not use `srcset` or `<picture>` sources. Adapt a picture's crop to each width with `aspect-ratio`, `object-fit`
and `object-position` in a media query, and size its slot with `width` and `height` so the page does not jump.

### Layout patterns

**Navigation**: three stages: a menu button and drawer on phones, compact and horizontal on tablets, full with
labels on desktop. **Tables**: turn into stacked cards on phones with `display: block` and labels from a
`data-label` attribute. **Progressive disclosure**: `<details>` and `<summary>` for content that can collapse on
phones.

---

**Avoid**: desktop-first design. Device detection instead of feature detection. Separate phone and desktop pages
for the same content. Ignoring tablets and landscape. Assuming every phone is powerful.
