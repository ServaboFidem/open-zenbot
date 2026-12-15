# Design fonts

The font library the design studio embeds into a design's served pages (`src/harness/design_fonts.py`). Every face is
from the [google/fonts](https://github.com/google/fonts) repository, under `ofl/` (SIL Open Font License 1.1), at
commit `1179807583d55291a13604e30b6affd988d08bb4` (pinned in `scripts/build-design-fonts.py` as `COMMIT`). Each family
folder holds its woff2 files and its `OFL.txt`; `catalog.json` lists them.

Each file is subset to Latin and Latin-1 Supplement (plus common punctuation, the euro and a few symbols), keeping the
variable axes and every OpenType layout feature, and saved as woff2. Each file is at most 600,000 bytes and the whole
library under 4,000,000 (about 1.64 MB as built: 25 families, 39 files).

## Rebuilding

    uv run --with fonttools --with brotli python scripts/build-design-fonts.py

It needs the network (raw.githubusercontent.com) and nothing else; downloads go to a temporary folder. It checks each
family's `METADATA.pb` says `license: "OFL"` and names the family, and that `OFL.txt` is the SIL Open Font License,
then replaces this folder (keeping this README). To add a face, add a line to `FAMILIES` in the script, rebuild,
regenerate the Designer's list from the catalogue:

    uv run python -c "from pathlib import Path; from src.harness import design_fonts; Path('skills/impeccable/fonts.md').write_text(design_fonts.catalog_markdown(Path('design-fonts')), encoding='utf-8', newline='\n')"

and run `uv run pytest tests/test_design_font_library.py tests/test_design_fonts.py tests/test_impeccable_skill.py`.
Before adding a face, read the first lines of its `OFL.txt`: a family with a Reserved Font Name that its own name
contains cannot ship here, since the subset is a Modified Version under the OFL and may not keep that name.
To move to a newer google/fonts commit,
look it up (`git ls-remote https://github.com/google/fonts HEAD`), never guess one.

## Never remove a face, only add

Designs reference faces by family slug and file name (`zen-font:<family>/<file>.woff2`) in their style sheets and
version copies. Removing or renaming a family or a file breaks every old design that uses it: the face stops loading
and the page falls back to the next face in its stack. Add families and files; never remove or rename one.

## Considered and dropped

- The overused faces (Fraunces, Playfair Display, Cormorant, Lora, Crimson, Newsreader, Syne, Space Grotesk, Space
  Mono, IBM Plex, Inter, DM Sans, DM Serif, Outfit, Plus Jakarta Sans, Instrument Sans): never shipped, by rule.
- Roboto Slab: too generic.
- Big Shoulders Display: google/fonts now also carries Big Shoulders, the same design with an optical-size axis that
  covers the Display and Text cuts; that one ships instead.
- Barlow Condensed, Spectral and Zilla Slab have no variable file in google/fonts, so only a few static weights ship
  (Barlow Condensed 400, 700, 900; Spectral 300, 400, 400 italic, 600; Zilla Slab 400, 400 italic, 700).
- Italics were left out of the display faces and of Schibsted Grotesk, Familjen Grotesk, Onest, Manrope, Bitter, Aleo,
  Martian Mono, Red Hat Mono and Fira Code, to keep the library small; they can be added later.
- Josefin Slab: its `OFL.txt` reserves the name "Josefin", and the Latin subset is a Modified Version, which may not
  keep a reserved name. Dropped before the library first shipped. (Bitter's reserved name is "Bitter Pro", which the
  shipped "Bitter" does not use.)
