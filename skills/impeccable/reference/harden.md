<!-- Adapted from pbakaus/impeccable v4.13.1, plugin/skills/impeccable/reference/harden.md (Apache-2.0). Changed for the studio: the target is the elements the comment block names; server, library and device testing become states the design shows and checks on the files. See ../VENDORED.md. -->
# Harden

Designs that only work with perfect data aren't production-ready. Harden the design against the inputs, errors,
languages and network conditions that real visitors will meet, so that whoever builds it from these pages has every
state drawn.

The target is the elements the comment block names, by `data-zen-id`, or every list, form, table and panel on the
page when the comment is about the whole. The design-studio skill's states reference lists the states each needs;
this playbook is how to make them hold.

## Assess hardening needs

Identify weaknesses and edge cases:

1. **Extreme inputs**:
   - Very long text (names, descriptions, titles)
   - Very short text (empty, a single character)
   - Special characters (emoji, RTL text, accents)
   - Large numbers (millions, billions)
   - Many items (1,000+ list items, 50+ options)
   - No data (empty states)

2. **Error scenarios**:
   - Network failures (offline, slow, timeout)
   - Server errors: not found, not allowed, signed out, too many requests, failed
   - Validation errors
   - Permission errors
   - Concurrent operations

3. **Internationalisation**:
   - Long translations (German is often 30% longer than English)
   - RTL languages (Arabic, Hebrew)
   - Character sets (Chinese, Japanese, Korean, emoji)
   - Date and time formats
   - Number formats (1,000 vs 1.000)
   - Currency symbols

## Hardening dimensions

### Text overflow and wrapping

**Long text handling**:
```css
/* Single line with ellipsis */
.truncate {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Multi-line with clamp */
.line-clamp {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* Allow wrapping */
.wrap {
  overflow-wrap: break-word;
  hyphens: auto;
}
```

**Flex and grid overflow**:
```css
/* Let flex items shrink below their content size */
.flex-item {
  min-width: 0;
  overflow: hidden;
}

/* The same for grid items */
.grid-item {
  min-width: 0;
  min-height: 0;
}
```

**Responsive text sizing**:
- Use `clamp()` for fluid type
- Set minimum readable sizes (16px body on mobile, the same floor [typeset.md](typeset.md) sets; 14px only for
  genuinely secondary text. iOS Safari zooms into focused inputs under 16px, which breaks form layouts)
- Make sure containers grow with text at 200% zoom: no fixed heights on text boxes

### Internationalisation

**Text expansion**:
- Leave 30–40% room for translations
- Use flex and grid that adapt to content
- Avoid fixed widths on text containers

```html
<!-- Bad: assumes short English text -->
<button class="button-fixed">Submit</button>  <!-- width: 96px -->

<!-- Good: adapts to content -->
<button class="button">Submit</button>  <!-- padding, no width -->
```

**RTL support**:
```css
/* Use logical properties */
margin-inline-start: 1rem; /* not margin-left */
padding-inline: 1rem;      /* not padding-left and padding-right */
border-inline-end: 1px solid; /* not border-right */

/* Or flip by direction */
[dir="rtl"] .arrow { transform: scaleX(-1); }
```

**Arabic-script specifics** (Arabic, Persian, Urdu, Pashto, Kurdish):
- Preserve the Zero-Width Non-Joiner (U+200C). Persian and Kurdish use it between compound-word parts to break
  cursive joining while keeping the word together. Removing it changes meaning.
- Handle Yeh and Kaf variants. Persian uses ی (U+06CC) and ک (U+06A9), Arabic ي (U+064A) and ك (U+0643). Keep
  the original form; when a page's script searches or validates, treat the corresponding letters as equivalent.
- Support locale-aware digits. Persian (`fa-IR`) and Arabic locales use Eastern Arabic-Indic numerals (۰-۹ and
  ٠-٩). Format with `Intl.NumberFormat` and the right locale rather than hard-coding Western digits.

```javascript
// Locale-aware digit formatting
new Intl.NumberFormat('fa-IR').format(1234); // ۱٬۲۳۴
new Intl.NumberFormat('ar-SA').format(1234); // ١٬٢٣٤
```

- Respect calendar systems. Persian readers expect the Solar Hijri (Jalali) calendar; many Arabic-speaking readers
  the Hijri (Islamic) calendar.

```javascript
new Intl.DateTimeFormat('fa-IR').format(new Date());
new Intl.DateTimeFormat('ar-SA-u-ca-islamic').format(new Date());
```

**Character sets**:
- `<meta charset="utf-8">` on every page
- Sample content in CJK and with emoji where the product will meet them
- A font stack whose fallbacks cover the scripts the page shows (the library's faces are Latin; the fallback
  carries the rest)

**Dates, times and money** in inline scripts:
```javascript
new Intl.DateTimeFormat('en-US').format(date); // 1/15/2024
new Intl.DateTimeFormat('de-DE').format(date); // 15.1.2024
new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(1234.56); // $1,234.56
```

**Plurals**:
```javascript
// Bad: assumes English plurals
`${count} item${count !== 1 ? 's' : ''}`

// Good: pick the form by the language's own rules
const form = new Intl.PluralRules('en').select(count); // "one" or "other"
```

### Error handling

**Network errors**: a clear message, a retry button, what happened, and what still works.

```html
<div class="error" role="alert" data-zen-id="orders-error">
  <p data-zen-id="orders-error-text">Your orders could not be loaded. Check your connection and try again.</p>
  <button data-zen-id="orders-retry">Try again</button>
</div>
```

**Form validation errors**:
- Inline errors next to their fields
- Clear, specific messages that suggest the correction
- The visitor's input kept on error
- Submission not blocked without need

**Server errors**, each drawn as its own state:
- Validation refused: the field errors
- Signed out: a way back in
- Not allowed: the permission state, and why
- Not found: a not-found state with a way on
- Too many requests: when to try again
- Failed: a plain message and a way to get help

**Graceful degradation**:
- The page's content is in the markup, not written by script, so it shows if a script fails
- Pictures have alt text
- Unsupported CSS has a fallback (`@supports`)

### Edge cases and boundary conditions

**Empty states**: no items, no search results, no notifications, no data; each with a clear next action.

**Loading states**: initial load, loading more, refresh; say what is loading ("Loading your projects…"), and a
time estimate for long operations.

**Large datasets**: pagination or a "show more", search and filters; never a design that only works with ten rows.

**Concurrent operations**:
- A button that submits is disabled while it works, so a second click does nothing
- Optimistic updates show how they roll back on failure

**Interrupted gestures** (custom sliders, drag surfaces, scrollable control strips in an inline script):
- A second finger or pointer landing mid-drag: the first drag keeps its pointer or ends cleanly, never jumps
- The browser cancelling the gesture to scroll (`pointercancel`), lost capture (`lostpointercapture`), release
  outside the control, or the window losing focus (`blur`) mid-drag: clear the dragging state and release capture
- After each of these, the next tap or drag works

**Permission states**: no permission to view, no permission to edit, read-only; each with a clear reason.

### Input constraints

Set clear constraints in the markup and say them beside the field:

```html
<input type="text" maxlength="100" pattern="[A-Za-z0-9]+" required
       aria-describedby="username-hint" data-zen-id="username-input">
<small id="username-hint" data-zen-id="username-hint">Letters and numbers only, up to 100 characters</small>
```

Note in your reply that the real product must check every input on the server too; the design only shows it.

### Accessibility resilience

**Keyboard**: every function reachable by keyboard, a logical tab order, focus kept in an open dialog, a skip link
on long pages.

**Screen readers**: labelled controls, live regions (`aria-live`) for changes, descriptive alt text, semantic HTML.

**Forced colours**: meaning never carried by colour alone; borders and focus rings that survive
`@media (forced-colors: active)`.

### Performance resilience

- Pictures sized to their slot, with `width` and `height` set so the page does not jump
- Skeletons in place of spinners for content-shaped waits
- Inline scripts that clean up their listeners and timers, and debounce input handlers:

```javascript
let timer;
search.addEventListener('input', () => {
  clearTimeout(timer);
  timer = setTimeout(runSearch, 300);
});
```

**Avoid**:
- Assuming perfect input
- Ignoring internationalisation
- Generic error messages ("An error occurred")
- Forgetting the offline case
- Fixed widths for text
- Assuming English-length text
- Blocking the whole page when one part fails

## Verify hardening

You cannot type into the page, so check the files against these cases:

- **Long text**: put a 100-character name into the sample content of one item and read the rules that hold it
- **Emoji, RTL, CJK**: logical properties in the sheet, a font stack that covers them
- **Network**: a drawn offline or failed state for each part that loads
- **Large data**: a design for 1,000 items, not ten
- **Concurrent actions**: busy and disabled states on every submitting control
- **Interrupted gestures**: the inline script's handlers for each case above
- **Errors and empty**: every state from the list above present in the markup, or named as left out

Say in your reply which states you drew and which you left for the builder.

When edge cases are covered, stop; a final pass is [polish.md](polish.md), when the user asks for one.
