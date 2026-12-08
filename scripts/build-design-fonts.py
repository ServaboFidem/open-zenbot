"""Build design-fonts/: the shipped font library the design studio embeds offline.

A developer tool, run by hand when the library changes; the harness never imports it.

    uv run --with fonttools --with brotli python scripts/build-design-fonts.py

It downloads each family below from the google/fonts repository at one pinned commit (only `ofl/`, SIL OFL 1.1,
checked against the family's METADATA.pb and OFL.txt), subsets each file to Latin and Latin-1 Supplement keeping
the variable axes and every layout feature, writes it as woff2 beside the family's OFL.txt, and writes
design-fonts/catalog.json. Downloads go to a temporary folder. Never remove a family from the list: old designs
name faces by their family slug. Add only.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

COMMIT = "1179807583d55291a13604e30b6affd988d08bb4"  # google/fonts main, 2026-12-08
RAW = f"https://raw.githubusercontent.com/google/fonts/{COMMIT}/ofl/"
UNICODES = (
    "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+2074,U+20AC,"
    "U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"
)
FILE_MAX = 600_000
LIBRARY_MAX = 4_000_000
OUT = Path(__file__).resolve().parent.parent / "design-fonts"

N, I = "normal", "italic"
# (family slug, name as METADATA.pb gives it, category, character, google/fonts dir, [(source file, out file, style)])
FAMILIES = [
    # sans
    ("bricolage-grotesque", "Bricolage Grotesque", "sans",
     "quirky ink-trapped grotesk that widens and tightens; warm and a little wonky, for headlines with a voice",
     "bricolagegrotesque", [("BricolageGrotesque[opsz,wdth,wght].ttf", "bricolage-grotesque.woff2", N)]),
    ("schibsted-grotesk", "Schibsted Grotesk", "sans",
     "newsroom grotesk, sturdy and plain-spoken, built for dense editorial text and tight headlines",
     "schibstedgrotesk", [("SchibstedGrotesk[wght].ttf", "schibsted-grotesk.woff2", N)]),
    ("hanken-grotesk", "Hanken Grotesk", "sans",
     "clean geometric-leaning grotesk with open shapes; neutral without being Helvetica, good for long text",
     "hankengrotesk", [("HankenGrotesk[wght].ttf", "hanken-grotesk.woff2", N),
                       ("HankenGrotesk-Italic[wght].ttf", "hanken-grotesk-italic.woff2", I)]),
    ("familjen-grotesk", "Familjen Grotesk", "sans",
     "Scandinavian grotesk with sharp cut terminals and a tall x-height; brisk, a touch mechanical",
     "familjengrotesk", [("FamiljenGrotesk[wght].ttf", "familjen-grotesk.woff2", N)]),
    ("figtree", "Figtree", "sans",
     "friendly geometric UI sans, round and light on its feet; for apps, dashboards and forms",
     "figtree", [("Figtree[wght].ttf", "figtree.woff2", N), ("Figtree-Italic[wght].ttf", "figtree-italic.woff2", I)]),
    ("onest", "Onest", "sans",
     "compact, even-handed UI sans with a slight softness; reads well small, for interfaces and tables",
     "onest", [("Onest[wght].ttf", "onest.woff2", N)]),
    ("manrope", "Manrope", "sans",
     "semi-condensed modern grotesk with geometric bones; technical and tidy, for product pages",
     "manrope", [("Manrope[wght].ttf", "manrope.woff2", N)]),
    ("red-hat-text", "Red Hat Text", "sans",
     "workhorse text sans with generous spacing and a corporate calm; for documentation and operating pages",
     "redhattext", [("RedHatText[wght].ttf", "red-hat-text.woff2", N),
                    ("RedHatText-Italic[wght].ttf", "red-hat-text-italic.woff2", I)]),
    # display
    ("big-shoulders", "Big Shoulders", "display",
     "condensed industrial grotesk, tall and tight, for loud display: posters, signage, big numbers",
     "bigshoulders", [("BigShoulders[opsz,wght].ttf", "big-shoulders.woff2", N)]),
    ("anybody", "Anybody", "display",
     "variable-width grotesk that runs from very condensed to very wide; playful, sporty, for headlines only",
     "anybody", [("Anybody[wdth,wght].ttf", "anybody.woff2", N)]),
    ("barlow-condensed", "Barlow Condensed", "display",
     "condensed rounded grotesk from highway signage; firm and utilitarian, for headings and labels",
     "barlowcondensed", [("BarlowCondensed-Regular.ttf", "barlow-condensed-regular.woff2", N),
                         ("BarlowCondensed-Bold.ttf", "barlow-condensed-bold.woff2", N),
                         ("BarlowCondensed-Black.ttf", "barlow-condensed-black.woff2", N)]),
    ("unbounded", "Unbounded", "display",
     "wide, rounded, blocky display sans; futuristic and heavy, for short headlines on bold pages",
     "unbounded", [("Unbounded[wght].ttf", "unbounded.woff2", N)]),
    ("gloock", "Gloock", "display",
     "high-contrast serif with heavy wedges and tight curves; dramatic, for big headlines, never body text",
     "gloock", [("Gloock-Regular.ttf", "gloock-regular.woff2", N)]),
    # serif
    ("young-serif", "Young Serif", "serif",
     "heavy, soft old-style serif with chunky brackets; warm and hearty, for headings, one weight only",
     "youngserif", [("YoungSerif-Regular.ttf", "young-serif-regular.woff2", N)]),
    ("bodoni-moda", "Bodoni Moda", "serif",
     "Didone with razor hairlines and optical sizes; fashion-magazine contrast, cold and elegant",
     "bodonimoda", [("BodoniModa[opsz,wght].ttf", "bodoni-moda.woff2", N),
                    ("BodoniModa-Italic[opsz,wght].ttf", "bodoni-moda-italic.woff2", I)]),
    ("libre-caslon-text", "Libre Caslon Text", "serif",
     "classic Caslon tuned for screens; bookish and trustworthy, for long reading",
     "librecaslontext", [("LibreCaslonText[wght].ttf", "libre-caslon-text.woff2", N),
                         ("LibreCaslonText-Italic[wght].ttf", "libre-caslon-text-italic.woff2", I)]),
    ("spectral", "Spectral", "serif",
     "slim, sharp-serifed screen text face; quiet, literary and a bit cool, for essays and reports",
     "spectral", [("Spectral-Light.ttf", "spectral-light.woff2", N),
                  ("Spectral-Regular.ttf", "spectral-regular.woff2", N),
                  ("Spectral-Italic.ttf", "spectral-italic.woff2", I),
                  ("Spectral-SemiBold.ttf", "spectral-semibold.woff2", N)]),
    ("alegreya", "Alegreya", "serif",
     "calligraphic humanist serif with lively rhythm; literary, for stories and long-form text",
     "alegreya", [("Alegreya[wght].ttf", "alegreya.woff2", N), ("Alegreya-Italic[wght].ttf", "alegreya-italic.woff2", I)]),
    # slab
    ("zilla-slab", "Zilla Slab", "slab",
     "contemporary slab with a lot of personality in its bold; journalistic, for headings and short text",
     "zillaslab", [("ZillaSlab-Regular.ttf", "zilla-slab-regular.woff2", N),
                   ("ZillaSlab-Italic.ttf", "zilla-slab-italic.woff2", I),
                   ("ZillaSlab-Bold.ttf", "zilla-slab-bold.woff2", N)]),
    ("bitter", "Bitter", "slab",
     "sturdy screen slab with low contrast; dependable body text with a typewriter-ish firmness",
     "bitter", [("Bitter[wght].ttf", "bitter.woff2", N)]),
    ("aleo", "Aleo", "slab",
     "soft, rounded slab with a gentle slope; approachable and warm without going cute",
     "aleo", [("Aleo[wght].ttf", "aleo.woff2", N)]),
    ("josefin-slab", "Josefin Slab", "slab",
     "thin geometric slab with vintage 1930s proportions; light and airy, for headings and captions",
     "josefinslab", [("JosefinSlab[wght].ttf", "josefin-slab.woff2", N)]),
    # mono
    ("jetbrains-mono", "JetBrains Mono", "mono",
     "code mono with a tall x-height and clear 0/O, 1/l; for code blocks and terminals",
     "jetbrainsmono", [("JetBrainsMono[wght].ttf", "jetbrains-mono.woff2", N),
                       ("JetBrainsMono-Italic[wght].ttf", "jetbrains-mono-italic.woff2", I)]),
    ("martian-mono", "Martian Mono", "mono",
     "wide, squarish mono with a width axis; techy and bold, for data, labels and display numbers",
     "martianmono", [("MartianMono[wdth,wght].ttf", "martian-mono.woff2", N)]),
    ("red-hat-mono", "Red Hat Mono", "mono",
     "plain, even mono that sits beside Red Hat Text; quiet code and tabular figures",
     "redhatmono", [("RedHatMono[wght].ttf", "red-hat-mono.woff2", N)]),
    ("fira-code", "Fira Code", "mono",
     "humanist mono with programming ligatures; friendly code, for snippets and developer pages",
     "firacode", [("FiraCode[wght].ttf", "fira-code.woff2", N)]),
]


def fetch(url: str, dest: Path) -> Path:
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 (fixed raw.githubusercontent.com address)
        dest.write_bytes(r.read())
    return dest


def check_licence(meta: str, ofl: str, name: str, dir_: str) -> None:
    if not re.search(r'^license:\s*"OFL"', meta, re.M):
        sys.exit(f"{dir_}: METADATA.pb does not say OFL")
    if not re.search(r'^name:\s*"' + re.escape(name) + '"', meta, re.M):
        sys.exit(f"{dir_}: METADATA.pb does not name {name}")
    if "SIL OPEN FONT LICENSE" not in ofl.upper():
        sys.exit(f"{dir_}: OFL.txt is not the SIL Open Font License")


def weight_of(font: TTFont) -> str:
    if "fvar" in font:
        for a in font["fvar"].axes:
            if a.axisTag == "wght":
                lo, hi = int(a.minValue), int(a.maxValue)
                return str(lo) if lo == hi else f"{lo} {hi}"
    return str(font["OS/2"].usWeightClass)


def make_woff2(src: Path, dest: Path) -> str:
    font = TTFont(src)
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.flavor = "woff2"
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.glyph_names = False
    sub = subset.Subsetter(options=opts)
    sub.populate(unicodes=subset.parse_unicodes(UNICODES))
    sub.subset(font)
    weight = weight_of(font)
    font.flavor = "woff2"
    font.save(dest)
    size = dest.stat().st_size
    if size > FILE_MAX:
        sys.exit(f"{dest.name}: {size} bytes, over {FILE_MAX}")
    return weight


def main() -> None:
    families, total = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp) / "design-fonts"
        build.mkdir()
        for slug, name, category, character, dir_, files in FAMILIES:
            base = RAW + dir_ + "/"
            dl = Path(tmp) / "dl" / dir_
            dl.mkdir(parents=True)
            meta = fetch(base + "METADATA.pb", dl / "METADATA.pb").read_text(encoding="utf-8")
            ofl = fetch(base + "OFL.txt", dl / "OFL.txt").read_text(encoding="utf-8")
            check_licence(meta, ofl, name, dir_)
            out = build / slug
            out.mkdir()
            shutil.copyfile(dl / "OFL.txt", out / "OFL.txt")
            listed = []
            for src_name, out_name, style in files:
                src = fetch(base + urllib.request.quote(src_name), dl / src_name)
                weight = make_woff2(src, out / out_name)
                size = (out / out_name).stat().st_size
                total += size
                print(f"{slug}/{out_name}: {size:,} bytes, weight {weight}, {style}")
                listed.append({"file": out_name, "weight": weight, "style": style})
            families.append({"family": slug, "name": name, "category": category, "character": character,
                             "licence": "OFL-1.1", "source": f"google/fonts@{COMMIT[:12]}:ofl/{dir_}", "files": listed})
        if total >= LIBRARY_MAX:
            sys.exit(f"library is {total:,} bytes, over {LIBRARY_MAX:,}")
        (build / "catalog.json").write_text(json.dumps({"families": families}, indent=2) + "\n", encoding="utf-8")
        readme = OUT / "README.md"
        kept = readme.read_bytes() if readme.exists() else None
        if OUT.exists():
            shutil.rmtree(OUT)
        shutil.copytree(build, OUT)
        if kept is not None:
            (OUT / "README.md").write_bytes(kept)
    print(f"{len(families)} families, {total:,} bytes in all")


if __name__ == "__main__":
    main()
