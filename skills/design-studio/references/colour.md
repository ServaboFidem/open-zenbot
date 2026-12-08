# Colour rules

The design system supplies the palette; these rules cover the mechanics.

Colour strategy (how much colour, which accent, how it is spent) comes from the
impeccable skill's craft floor and `new-design.md`.

## Contrast gates

| Pair | Minimum |
| --- | --- |
| Text on its background | 4.5:1 |
| Large text only: 24 px or more, or bold at 18.5 px or more | 3:1 |
| UI components against neighbouring surfaces | 3:1 |

If the brand colour fails as text, use a darker 600-level shade for text and keep
the bright one for fills.

## Dark themes

Avoid pure black and pure white; both vibrate.

| Token | Dark | Light |
| --- | --- | --- |
| Background | `#0f0f0f` | `#fafafa` |
| Foreground | `#f0f0f0` | `#111111` |

On dark surfaces use a semi-transparent white border, `rgba(255,255,255,0.08)`,
over a solid dark one.

## Naming

Name tokens by purpose, never by hue: `--accent`, `--success`, not `--blue-500`.
A hue name blocks theming.
