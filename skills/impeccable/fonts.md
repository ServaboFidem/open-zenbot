# Font library

Declare each file you use in `styles.css` as `@font-face { font-family: "<Name>"; src: url("zen-font:<family>/<file>") format("woff2"); font-weight: <weight>; font-style: <style>; }`, with the weight and style the table gives for that file.

The limits count the whole `styles.css`, which every page shares: at most 3 families and 6 font files in it, whatever each page uses. A face past them is not embedded.

## Sans

| Name | Family | Files | Character |
| --- | --- | --- | --- |
| Bricolage Grotesque | bricolage-grotesque | bricolage-grotesque.woff2 (200 800, normal) | quirky ink-trapped grotesk that widens and tightens; warm and a little wonky, for headlines with a voice |
| Schibsted Grotesk | schibsted-grotesk | schibsted-grotesk.woff2 (400 900, normal) | newsroom grotesk, sturdy and plain-spoken, built for dense editorial text and tight headlines |
| Hanken Grotesk | hanken-grotesk | hanken-grotesk.woff2 (100 900, normal), hanken-grotesk-italic.woff2 (100 900, italic) | clean geometric-leaning grotesk with open shapes; neutral without being Helvetica, good for long text |
| Familjen Grotesk | familjen-grotesk | familjen-grotesk.woff2 (400 700, normal) | Scandinavian grotesk with sharp cut terminals and a tall x-height; brisk, a touch mechanical |
| Figtree | figtree | figtree.woff2 (300 900, normal), figtree-italic.woff2 (300 900, italic) | friendly geometric UI sans, round and light on its feet; for apps, dashboards and forms |
| Onest | onest | onest.woff2 (100 900, normal) | compact, even-handed UI sans with a slight softness; reads well small, for interfaces and tables |
| Manrope | manrope | manrope.woff2 (200 800, normal) | semi-condensed modern grotesk with geometric bones; technical and tidy, for product pages |
| Red Hat Text | red-hat-text | red-hat-text.woff2 (300 700, normal), red-hat-text-italic.woff2 (300 700, italic) | workhorse text sans with generous spacing and a corporate calm; for documentation and operating pages |

## Serif

| Name | Family | Files | Character |
| --- | --- | --- | --- |
| Young Serif | young-serif | young-serif-regular.woff2 (400, normal) | heavy, soft old-style serif with chunky brackets; warm and hearty, for headings, one weight only |
| Bodoni Moda | bodoni-moda | bodoni-moda.woff2 (400 900, normal), bodoni-moda-italic.woff2 (400 900, italic) | Didone with razor hairlines and optical sizes; fashion-magazine contrast, cold and elegant |
| Libre Caslon Text | libre-caslon-text | libre-caslon-text.woff2 (400 700, normal), libre-caslon-text-italic.woff2 (400 700, italic) | classic Caslon tuned for screens; bookish and trustworthy, for long reading |
| Spectral | spectral | spectral-light.woff2 (300, normal), spectral-regular.woff2 (400, normal), spectral-italic.woff2 (400, italic), spectral-semibold.woff2 (600, normal) | slim, sharp-serifed screen text face; quiet, literary and a bit cool, for essays and reports |
| Alegreya | alegreya | alegreya.woff2 (400 900, normal), alegreya-italic.woff2 (400 900, italic) | calligraphic humanist serif with lively rhythm; literary, for stories and long-form text |

## Slab

| Name | Family | Files | Character |
| --- | --- | --- | --- |
| Zilla Slab | zilla-slab | zilla-slab-regular.woff2 (400, normal), zilla-slab-italic.woff2 (400, italic), zilla-slab-bold.woff2 (700, normal) | contemporary slab with a lot of personality in its bold; journalistic, for headings and short text |
| Bitter | bitter | bitter.woff2 (100 900, normal) | sturdy screen slab with low contrast; dependable body text with a typewriter-ish firmness |
| Aleo | aleo | aleo.woff2 (100 900, normal) | soft, rounded slab with a gentle slope; approachable and warm without going cute |

## Display

| Name | Family | Files | Character |
| --- | --- | --- | --- |
| Big Shoulders | big-shoulders | big-shoulders.woff2 (100 900, normal) | condensed industrial grotesk, tall and tight, for loud display: posters, signage, big numbers |
| Anybody | anybody | anybody.woff2 (100 900, normal) | variable-width grotesk that runs from very condensed to very wide; playful, sporty, for headlines only |
| Barlow Condensed | barlow-condensed | barlow-condensed-regular.woff2 (400, normal), barlow-condensed-bold.woff2 (700, normal), barlow-condensed-black.woff2 (900, normal) | condensed rounded grotesk from highway signage; firm and utilitarian, for headings and labels |
| Unbounded | unbounded | unbounded.woff2 (200 900, normal) | wide, rounded, blocky display sans; futuristic and heavy, for short headlines on bold pages |
| Gloock | gloock | gloock-regular.woff2 (400, normal) | high-contrast serif with heavy wedges and tight curves; dramatic, for big headlines, never body text |

## Mono

| Name | Family | Files | Character |
| --- | --- | --- | --- |
| JetBrains Mono | jetbrains-mono | jetbrains-mono.woff2 (100 800, normal), jetbrains-mono-italic.woff2 (100 800, italic) | code mono with a tall x-height and clear 0/O, 1/l; for code blocks and terminals |
| Martian Mono | martian-mono | martian-mono.woff2 (100 800, normal) | wide, squarish mono with a width axis; techy and bold, for data, labels and display numbers |
| Red Hat Mono | red-hat-mono | red-hat-mono.woff2 (300 700, normal) | plain, even mono that sits beside Red Hat Text; quiet code and tabular figures |
| Fira Code | fira-code | fira-code.woff2 (300 700, normal) | humanist mono with programming ligatures; friendly code, for snippets and developer pages |
