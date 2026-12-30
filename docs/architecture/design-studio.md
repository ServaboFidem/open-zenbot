# Design Studio

![Design Studio diagram](diagrams/design-studio.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/design-studio.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## Design studio

A bot whose prompt sets `studio: true` (`bot-prompts/designer.md`) designs a site: one to 20 HTML pages in one
design folder with one shared style sheet (a single screen is a site of one page). The site is shown live in the
docked pane beside the chat (`src/gui/DesignPane.jsx`), one page at a time, and one version covers the whole site.
The harness side is `src/harness/design_studio.py` (the numbered copies of single files), `src/harness/design_sites.py`
(the site, its versions and its history) and `src/harness/design_systems.py`. Design:
`docs/superpowers/specs/2026-11-30-design-studio-sites-design.md` and the plan
`docs/superpowers/plans/2026-11-30-design-studio-sites.md` (both git-ignored, on the computer the work was done on).

- **Where things live.** A design is a folder `<vault>/designs/<slug>/` holding pages, written by the bot through
  the `files` server (so inside the vault, where bots may write). The harness keeps its own numbered copies
  beside them: `<vault>/designs/<slug>/.versions/<n>.<name>` (`design_studio.snapshot`; `<n>` counts the copies of
  that one file) and the site version records `.versions/site-<n>.json` (see *A site and its versions*). A copy is
  fixed, so copy 1 of a page stays copy 1 after the bot revises the page. Only a file exactly two levels under
  `designs/` counts (compared resolved, so `..` and links cannot pass a file from elsewhere off as a design), and
  a `.versions` that is a symlink is refused. A studio bot's relative `designs/...` path in `attach_file`
  resolves against the vault root, then goes through the usual `attachable` check. No new write path outside
  `allowed_folders.reachable`: the harness writes only under `<vault>/designs/`.
- **A site and its versions** (`design_sites.py`). Written by the harness, read by the pane and the routes.
  - *The site.* Its pages are the regular files directly in the design folder named `PAGE`
    (`[a-z0-9][a-z0-9._-]{0,63}\.html`, lower case), at most `MAX_PAGES` (20); anything else in the folder (other
    files, subfolders) is not a page, and `images/` is as under *Pictures*. More than 20 pages, or a page-named entry
    that is a link, not a regular file or has a second hard link, is `SiteRefused`. The entry page is `index.html`
    when there is one, else the first page by name. Two shared files may sit beside the pages: `styles.css`, the
    style sheet (at most `STYLES_MAX` 200,000 characters, UTF-8, never containing `</style`; a page links it as
    `<link rel="stylesheet" href="styles.css">`, and the tweak block, below, is its one `:root` block), and
    `tweaks.json`, the manifest (at most 20,000 characters). A design made before this, whose page carries its own
    tweak block and no `styles.css`, is a valid site as it is. A folder with no page the rule accepts cannot be
    attached: `attach_file` answers "Not attached: pages are named like index.html (lower case, ending .html). Save
    the page as designs/<slug>/index.html and attach that."
  - *The record* `.versions/site-<n>.json` (`SiteVersion`, `read_records`): `version` (equal to the file's number),
    `pages` (page name to the numbered copy that holds it), `styles` and `tweaks` (a copy name, or null), `changed`,
    `added` and `removed` (file names; after Version 1 they include `styles.css` and `tweaks.json` when those came,
    changed or went; Version 1, whether a first snapshot (`snapshot_site`) or an old design's first derived version
    (`_derive`), lists every page it holds in `added`, has no `changed` or `removed`, and never has `styles.css` or
    `tweaks.json` in `added`), `entry`, `by`
    (`designer`, a helper bot's id, `you`, `catch_up` or `restore`), `restored` (only on a restore: the version it put
    back) and `atts` (only on a version the backfill made: the ids of the old attachments it stands for). Copies are
    as before, the page as written with its pictures embedded (`design_images.embed`); **`styles.css` is never
    inlined into a copy**: it is its own copy and the page route inlines it when a page is served, so a tweak changes
    one copy. A record is created new (`open(..., "xb")`), never rewritten and never written through a link; one that
    is a link, has a second hard link, is over 1,000,000 bytes or fails the shape check is left out when read
    (`read_plain`, `_shape_ok`). A page name in a record follows the page rule or is a legacy name an old per-file copy
    could have (`Landing.HTML`, `index.htm`: a real file name, no control character, none of `: * ? " < > | / \`, no
    Windows device name); `MAX_PAGES` is not applied to a version the backfill derives.
  - *Taking a version* (`snapshot_site`). Reads every page and both shared files, reuses the newest copy whose bytes
    match, copies what changed and writes the record; when pages and shared files equal the newest record's it makes
    none. A version is taken when a Designer task that attached any page ends (**one version per task**, however many
    pages it attached: the attachment is one, `{id, title, path, version, design, page, site: true}`, opening on the
    last page attached; a page changed but not attached is in the version, since every page is read), when a
    helper's change is applied (at the task's end, through the same take), when the owner saves or restores, and when
    a catch-up finds the folder ahead of the newest version. A room has no task end to wait for: its `attach_file`
    takes the version at once (`Harness.attach_target`, `site_now`), **one per attach**, and builds no old history
    (no conversation is passed). A site refused at a task's end, or any other failure taking the version, leaves the
    attachments as they were and writes an `error` entry (`where: site_version`; the refusal's sentence, or the
    exception's class name only); the exchange is always finished (`take_site_version` never raises).
  - *Numbers belong to the design folder*, not the conversation (`next_version`: one above the highest `site-<n>.json`
    present, valid or not), and never go back or repeat. A number above 999,999 (`MAX_VERSION`) is refused ("This
    design has too many versions"), and a record named over it (`site-999999999.json`) is not counted by
    `read_records` or `next_version`, so a planted name cannot stop the numbers. A record's name is canonical
    (`_RECORD`: `site-<n>.json` with `n` from 1, no leading zero), so `site-01.json` or `site-0.json` is no record
    and is not counted. A studio conversation has one folder, so the two are the
    same there; a conversation from before that holds two designs shows each design's versions under its title
    (only the first of two designs in one old conversation is versioned from its history).
  - *Old designs* (`history`, `derive`, `_build_records`). A folder with per-file copies and no `site-*.json` has
    its records built once, on the first version taken, from the conversation's attachments in order: each attached
    copy becomes the next site version, the other pages as they were at the version before. index.html copies 1, 2
    and 3, then biography.html copy 1, become Versions 1 to 4 ("added biography.html"), and the next change is
    Version 5. No history is invented: a version holds only pages that had a copy by then, and a page first attached
    later appears, as added, in the next version taken after it. Every derived version is written, legacy names too;
    a new version lists only pages under the page rule, so a legacy-named page shows as removed from then on. **Reads
    never write**: until the first version is taken, `history` derives the same list in memory with the same numbers.
    A plain attachment made after records exist and named in no record's `atts` shows with no site version (nothing
    guesses a number). Old exchanges are not rewritten and keep their attachment route.
  - *The change line* (`change_line`): "new site" (Version 1), "changed index.html", "added biography.html", "changed
    3 pages", "restored Version 2"; several parts are joined by commas.
- **The Designer builds sites** (`bot-prompts/designer.md`, `skills/design-studio/`). A first version is four calls:
  `designs/<folder>/styles.css` (the whole sheet, its one `:root` tweak block first), `tweaks.json`, `index.html`, then
  `attach_file` of that page (a one-page design gets the shared sheet and the manifest too); a site of several pages
  writes one page per `write_file` after `tweaks.json`, `index.html` first, then attaches the page to show. Any attach
  takes one version of every page, so it attaches once the pages are written, and a page it changed after each later
  change. Pages are named by the page rule, linked with relative links (`<a href="about.html">`, a `#section` may
  follow), at most 20; the sheet is linked from every page's `<head>` as `<link rel="stylesheet" href="styles.css">`
  and no other style goes in a page; scripts stay inline; nothing loads from the network; pictures are files in
  `images/`. An old design with inline tweaks is moved to `styles.css` and `tweaks.json` the next time the Designer
  changes the styling. The prompt's tweaks example is a ```css and a ```json pair (`tests/test_bot_prompts.py` parses
  both).
- **The folder is the harness's pick.** In a studio bot's own conversation the harness chooses the design folder,
  not the bot (`Harness._design_folder`, `design_studio.fresh_folder`): at the conversation's first task it makes a
  new, empty `<vault>/designs/<slug>/` from the brief's words, taking `<slug>-2`, `<slug>-3`... when the name is
  already there, so a new design never writes over an old one. The slug is kept on the conversation
  (`design_folder`), and every task there is told it in the context (`design_studio.folder_block`). A conversation
  from before this keeps the folder of its newest design. `attach_file` there refuses a file in another design's
  folder. This is told and checked at attach, not walled: the `files` server would still let the bot write into
  another design's folder. In a room there is no such folder and the bot picks its own slug.
- **The preview.** The frame gets exactly `PREVIEW_CSP` (`api.py`; sandboxed, `default-src 'none'`, inline
  script and style, `data:` and `blob:` images, `data:` fonts, nothing loads from anywhere) plus one script,
  the pick bridge (`design_bridge.js`, added by `design_studio.with_bridge`). A page whose served form is over
  `design_studio.BRIDGE_MAX_BYTES` (5 MB) goes without the bridge (Edit and Comment are off for it). The pane
  shows a new version when the task that attached it ends, not while it runs.
  - *The page route* `GET /conversations/{c}/design/{slug}/v/{n}/{page}` (`api.py` `conversation_design_page`, `site_page`;
    a signed route, see `### Signing in to the harness API`) serves page `page` of site version `n` of design
    `slug`: the page's copy with each `<link rel="stylesheet" href="styles.css">` start tag (the `href`
    exactly that) replaced by `<style data-zen-site>` and the version's styles copy (`design_sites.page_html`; a
    styles copy holding `</style` is refused), its pictures as the copy embeds them, the bridge added with `studio=1`
    and only within `BRIDGE_MAX_BYTES`, under `PREVIEW_CSP` with `nosniff`. 404 for a version that does not exist, a
    name that is not a page name (`page_name_ok`), a design the conversation has not attached, or "This page is not in
    Version N." for a page the version lacks; 409 "This page cannot be shown." when a copy cannot be read. `n` is
    ASCII digits, at most 9. `slug` must be a design the conversation has attached (`design_sites.designs_of`), else
    404 "no such design"; it is part of the signed path, so a signature for one design's page opens no other design's.
    No query names the design; `?studio=1` (which only adds the bridge) is the one unsigned value it reads.
    An attachment a site version made (`site: true`) is served through the same code by the attachment route, with
    the `?open=` token handled as for any bot-made page.
- **Bot-made pages are closed by default.** Every attachment a browser will run as a page (`api.CLOSED_SUFFIXES`:
  `.html`, `.htm`, `.xhtml`, `.xht`, `.shtml`, `.xml`, `.svg`, `.svgz`, `.mht`, `.mhtml`, any case), on the
  conversation and room routes alike, is served under `PREVIEW_CSP` with `nosniff`, whatever the query, so a page that
  navigates its own frame to the bare URL is still closed. Only the viewer (`MediaViewer`), when the user
  opens a page, asks for a token (`POST .../attachments/{id}/open`) and frames `...?open=<token>`, served
  `sandbox allow-scripts`. A token is in memory, bound to one attachment, valid 60 seconds and spent by the
  first GET that shows it (`api.OpenTokens`). A closed page cannot ask for one: its fetch is blocked by
  `default-src 'none'` and its forms by the sandbox. Thumbnails and the design pane never ask. Don't add a
  route that serves a bot-made page open without a token.
- **The GUI never trusts the frame.** A message from the framed page can only offer a pick (which element,
  its selector and a short text, each capped), say it is ready, or ask to show another page (`go`, below); the GUI
  only ever adds a chip the user sees, loads a page the shown version lists, or opens the editor on a slot the
  harness listed (see Direct changes). Nothing
  a framed page posts is sent to a bot, run or saved on its own. At most 20 comments go with a task; the
  note is 1000 characters, the text 160, the selector 300. A comment carries its `page` (a file name, at most 69
  characters; empty means the entry page) and its `attachment_id`, which may be any attachment id of the newest site
  version. The comment block (`design_studio.comment_block`) names the design folder relative to the vault (never a
  disk path), the site version and, on each line, the page ("on biography.html [id] <h1>: note"). Its lines are also pinned as the task's
  constraints (the protected block), so a mid-task compaction cannot summarise them away; the pinned task
  stays the user's words. A bot reply can carry a question form (at most 5 questions); the answers go back
  as an ordinary message, without the scope-change check.
- **Electron.** `src/electron/main.cjs` cancels a subframe navigation (`will-frame-navigate`; a framed design
  can navigate its own frame, which `will-navigate` never sees) unless `frame-nav.cjs` allows it: the
  harness's own origin (`ZEN_HARNESS_URL`, default `http://127.0.0.1:8765`) or http(s) on `127.0.0.1`,
  `localhost` or `[::1]` (the memory dashboard). This guards the desktop app only; the harness's closed
  default above is what keeps a page off the network.
- **Pictures.** A design keeps its pictures as files in `<vault>/designs/<slug>/images/` (PNG, JPEG, WebP or
  GIF by first bytes, at most 1,500,000 bytes each, names `[a-z0-9][a-z0-9._-]{0,63}`), referenced as
  `<img src="images/<name>">`. The live file is never rewritten: `design_studio.snapshot` embeds them as `data:`
  URIs, through `design_images.embed`, only into the numbered copy, so the preview (which loads nothing) still
  shows them. Only an `<img>` whose `src` is written in quotes and starts `images/` is embedded; a CSS
  `url()`, a `srcset`, an unquoted `src`, a missing, oversized, non-picture or linked file stays as written, and
  so does a picture whose `data:` URI would take the copy past `BRIDGE_MAX_BYTES` (`embed`'s byte budget; each
  file is read once per page, the reason is "the design would be too large"), and `attach_file` names each such picture (`design_studio.embed_notes`) plus a copy over
  `BRIDGE_MAX_BYTES`. `images/` must be a real folder, a picture a regular file with one hard link, and a copy
  is never written through a link. `design_add_image(path, name?)` (`Harness.design_add_image`) copies a
  picture the bot may read (`attachable`) into the conversation's design folder and answers `images/<name>`,
  never a disk path; a taken name gets `-2`, `-3`.... Given an `http(s)` address instead of a path
  (`Harness.design_add_image_url`), it downloads the picture through `MediaProxy.picture`: only from a trusted
  media host (`media.trusted_hosts`: Pexels, the museum hosts, `ZEN_MEDIA_TRUSTED_HOSTS`), never on a click, with
  the proxy's public-address and redirect checks, at most 1,500,000 bytes, and an image type; it is written with
  `design_images.write_out`, so the same picture twice is the same file. This is how Designer (`mcps: [files,
  pexels]`) puts a Pexels photo into a page; the page never links the remote address. It is listed only to a studio bot's one-to-one task in a
  conversation it owns that has a design folder (`ToolRunner.register(offered=...)`, `specs(caller=...)`;
  `Harness._studio_session`) and to an `images` helper turn (below; its answer there says to place the picture
  with `design_set_image`), and its handler refuses any other caller. A picture is written to a temporary name in
  `images/` and linked into place (where the drive has no hard links, written to its name directly and removed if
  the write fails), so a failed write leaves no part of a file; `design_images.load` opens without
  following a link and checks the open file. `design_studio.is_current` says whether
  a numbered copy still equals what `snapshot` would write now, pictures included; `design_sites.is_current` says
  the same of a whole site version (the same page set, each page equal to its copy, each shared file equal to its
  copy or absent on both sides); a shared file of another size than its copy is not read, and a page is read no
  further than its copy's size or `BRIDGE_MAX_BYTES`, whichever is larger. The pictures of every page share the one `images/` folder.
- **Fonts.** A design may use faces from the font library, `design-fonts/` (`HarnessConfig.design_fonts_dir`, env
  `ZEN_DESIGN_FONTS`, default `design-fonts`): 25 SIL OFL families from google/fonts, each a folder of Latin-subset
  woff2 files and its `OFL.txt`, listed in `catalog.json` (`design_fonts.load_catalog`). A style sheet names a face as
  `url("zen-font:<family>/<file>.woff2")` in an `@font-face` (`design_fonts.REF`). The live files and the numbered
  copies keep that short reference. Embedding happens only where a page is served: `design_sites.page_html(..., fonts=)`
  turns each reference into a `data:` URI, in the shared sheet or, for an old page, in its own `<style>` texts, within
  `BRIDGE_MAX_BYTES` less the page with its sheet inlined (`design_fonts.embed_all`; `design_sites.inline_sheet`). It
  does not happen in `snapshot`, in a version record or in a working file. A page takes at most 3 families
  (`MAX_FAMILIES`) and 6 files (`MAX_FILES`), counted over the shared `styles.css` whole (every page shares it), a file at most 600,000 bytes (`FONT_MAX_BYTES`). A reference that is not
  in the library, passes a cap or would take the page past the budget stays as written, and `attach_file` names it as
  `zen-font:<ref>: <reason>` (`design_studio.embed_notes(..., fonts=)`). `read_font` and `read_licence` open the file without
  following a link (only the file itself: a family folder that is itself a link is followed, since the library is
  shipped and bots cannot reach it). The ZIP export (`studio_edits.zip_bytes(..., fonts=)`) carries each included face as
  `fonts/<family>/<file>` with the family's `fonts/<family>/OFL.txt`, and rewrites the included references to those
  paths (`design_fonts.rewrite_for_export`); an excluded one stays as written. The impeccable skill's `fonts.md` is
  generated from the catalogue (`design_fonts.catalog_markdown`). `scripts/build-design-fonts.py` rebuilds the library
  from a pinned google/fonts commit. Never remove or rename a family or a file: old designs name faces by them. Add
  only. Tests: `tests/test_design_fonts.py`, `tests/test_design_font_library.py`, `tests/test_impeccable_skill.py`.
  Checked once by hand (2026-12-08): three briefs (a coastal guesthouse, a command-line tool, a neighbourhood bakery)
  given to the Designer on `meta/muse-spark-1.3-contributor`, in throwaway vaults, used library faces only (Zilla Slab,
  Hanken Grotesk, Martian Mono, Bricolage Grotesque, JetBrains Mono); every page of the three designs, served through
  `page_html`, embedded 2 to 5 font files with no `zen-font:` reference left and the bridge kept (285 to 360 KB), and
  the entry pages rendered with their faces in headless Chromium. Not seen: the Electron app, Edit and Comment on such
  a page, the HTML, ZIP, PDF and PNG exports, and an older version rendered with its face.
- **Design systems.** A folder with `DESIGN.md` and optionally `tokens.css`: the shipped ones in
  `design-systems/` (`ZEN_DESIGN_SYSTEMS`), the user's in `<vault>/design-systems/`, which bots can write, so
  the files are untrusted text for a prompt. They grant nothing, so they may live in the vault. A conversation
  picks one (`PUT /conversations/{id}/design-system`, `{"slug": ...}` or `null`; `GET /design-systems` lists
  them with `source` `shipped` or `yours`), and the harness adds it to the context of every task there.
  Every file must resolve inside its own folder: a system is refused when a file resolves outside its own
  folder, is hard-linked, is over the size bound (40,000 characters for `DESIGN.md` and `tokens.css`
  together), or when `<vault>/design-systems` itself is a link. A pick that fails answers 422 with the
  reason. The pick also keeps the system's `source` (`design_system_source`): a folder of yours written later
  with the same slug replaces a shipped one, so a system whose source has changed since the pick is not
  used until it is picked again. A picked system that stops loading or has changed source is recorded in the
  ledger (an `error` entry, `where: design_system`) while the task still runs without it. The context block
  says the system governs looks only and ends with `End of design system: <name>.`.
- **From ZenBot.** When the orchestrator's best fit is a studio bot (`src/rooms/orchestrator.py`), no room opens:
  `POST /orchestrate` answers `{"outcome": "studio", "bot_id", "conversation_id"}` (a new conversation, or the bot's
  current one when it is empty) and the GUI opens that bot and starts the task there, where the pane, the forms and
  the comments are. A room that already matches the message still takes it, and a studio bot that is not the top
  fit joins a room as before. In a room a studio bot's `attach_file` follows the same rules as one to one
  (`Harness.attach_target`: `designs/...` against the vault, attached as a numbered copy and, in a room, a site
  version taken at once), but a room has no
  pane, live forms or comments, and no `design_add_image`: there the Designer saves a picture into the design's
  `images/` folder with the files tools (same naming rule) and references it as `images/<name>`.
- **The Design page.** `GET /designs` lists every design made in a studio bot's own conversation, one entry per
  conversation and design with its newest site version (`design`, `title`, `entry`, `name` (the entry page),
  `version`, `versions` (how many), `pages` (a count), `attachment_id`; names and ids, never a path), newest
  conversation first. A card's thumbnail is the entry page of that version, framed from the signed page route (no
  bridge), and its line says the version, how many versions, the page count (when more than one) and the age
  (`actions.js` `designMeta`). A file attached in a room before
  designs there became numbered copies is not listed.
- **Studio helpers.** In a studio bot's own conversation that already has a design, one revision of one page can go
  to a helper bot that places text or pictures while the harness rewrites the page. Told and checked, not walled:
  the `files` server would still let a helper write the design file. A helper turn works on one page: the page the
  comments are on, else the page the pane shows (`TaskIn.design_page`, checked before anything starts against the
  pages of the newest site version: 422 "This page is not in Version N." or "this conversation has no design"; absent
  means the entry page); comments on two or more pages go to the Designer (`_turn_page`). When the task goes to the
  Designer itself (not a helper, not a Redo) with a valid `design_page`, its context gains one line, "The user is
  looking at <page> of Version <n>.", the page and number read again from the newest site version after the routing
  await (`api.py` `_looking`, passed as `start_task(looking=...)`); the page passes the page rule, so the line carries
  no free text. Without `design_page` there is no such line.
  - *Who is a helper.* A bot whose prompt frontmatter has `places: [text]` and/or `[images]` (`bot_prompts.parse`
    refuses `places` on a `studio: true` bot; set only in the file; `GET /bots` returns it). Shipped:
    `bot-prompts/copywriter.md` (`text`) and `bot-prompts/darkroom-bot.md` (`images`).
  - *Routing* (`studio_help.pick`, called from `POST /bots/{id}/tasks`). Only for a studio bot's task in a
    conversation with a site version, at least one helper loaded, a scorer, and `route` not `"owner"`. One scorer
    request (`purpose="studio_help"`) asks per helper whether it is clearly a better fit than the Designer. A helper
    takes the revision only as the single winner at or above `ZEN_STUDIO_HELP_MIN` (0.7) inside `ZEN_STUDIO_HELP_BAND`
    (0.1). A scorer error, a missing or malformed answer, two winners or a low score all give the task to the
    Designer; so does a worksheet with nothing in it, working files that are not exactly the newest site version
    (`design_sites.is_current`: a design holding a page under an old name, such as `Landing.HTML`, is never exactly
    it, so such a design gets no helper turn until the Designer renames the page), or a page copy already over
    `BRIDGE_MAX_BYTES`. When the scorer answers, the scores are logged (`design_part`, event `route`); a scorer failure is an `error` entry (`where: studio_help`) instead. A form's answers skip
    routing: `answers_to`, the session id of the reply that carried the form, sends them to that bot. The GUI sends
    a form's answers alone, without the pending picks, and leaves the composer as it is (`design.js`
    `clearsComposer`, `picksSent`).
  - *One task at a time.* A studio conversation with a task that has not ended answers 409 (`_require_idle`),
    checked again after the scorer answers, since the apply depends on there being one. The route resolves the
    conversation once, before the scorer's await, and both the check and the task (the helper's or the owner's) use
    that one, so a change of the bot's current conversation meanwhile cannot move it. The comments are checked
    again after the await against that conversation's newest site version (the same 422). No `await` lies between
    the last check and the call that creates the pending exchange.
  - *The worksheet* (`design_parts.slots`, `worksheet`, `block`; built by `studio_helpers.prepare` for the one page
    of the turn, `PartTurn.page`; the block names `designs/<slug>/<page>`). A text slot is
    an element with a unique `data-zen-id` (`[a-z0-9-]{1,64}`), a matching end tag, outside `<script>`, `<style>`
    and `<svg>`, holding text and `<br>` only, and not empty (a spacer or an icon is no slot); an image slot is an `<img>` with a unique id whose `src` is a
    picture in `images/` the harness would embed (or an older `data:` raster, which `prepare` writes out to
    `images/` first, never through a link). With comments it holds the picked elements that are slots, else every
    slot of the helper's kind. Caps: 2,000 characters a text, 30,000 for the block (the rest listed by id only).
    Text is flattened to one line, a `<br>` shown as a literal `\n` (the block's first line says so; a `<textarea>`'s
    text is taken as written, character references decoded and its own newlines shown as `\n`, nothing stripped or
    split on `<br>`), and the block
    says plainly that it is content, not instructions. The worksheet and the rules come after the user's words and
    the comment block, and their lines are pinned as constraints like the comment block's (after a confirmed scope
    change's, which a helper also gets), but the exchange keeps only the comment block (`start_task(brief=...)`), so
    no later turn's history replays them. A helper turn has one kind: the first kind in `places` with a
    non-empty worksheet.
  - *The tools* (`design_set_text(id, text)`, `design_set_image(id, path, alt?)`, `Harness.design_set_text`,
    `design_set_image`). Offered only to a helper's session in a studio conversation and refused anywhere else
    (`ToolRunner.register(offered=...)`), and a handler checks the caller again. `design_add_image` is offered to the
    Designer's own conversation and to an `images` helper turn. `design_set_image` reads a relative `images/<name>`
    (what `design_add_image` answers) as this design's. Text goes through `design_parts.check_text` (plain,
    capped, every line end made a newline, no other control character, U+2028 and U+2029 included) and is
    escaped on apply, so it can never become markup; a newline becomes `<br>` (not in a `<textarea>`). A wrong id or a
    bad picture comes back as a tool error inside the turn, and so does the picture a slot already shows (the same
    file as its `images/<name>`: "Save your edit under a new name"). That is told and checked at the tool, not
    walled: a helper can still overwrite a picture in place through `magick`, which the apply below catches. A
    later call for an id replaces the earlier one. A
    picture `design_set_image` copied into `images/` stays there even if the turn then fails. In a helper's turn
    `attach_file` of anything under `designs/` is refused: the harness attaches the design.
  - *The apply* (`studio_helpers.apply`, `design_parts.apply`). When the task ends `done` with an accepted change,
    the harness checks that the working page is the one the worksheet was read from, splices each change into its
    source (offsets from `design_html.scan`, nothing re-serialised, every other byte kept), writes the working
    page, takes a numbered copy and then one site version (`take_site_version`, at the task's end, `by` the
    helper's bot id) whose attachment opens on that page and goes to the helper's exchange. The other pages are
    read and recorded as they are. It refuses, tells the user in the
    exchange and logs it (`refused: "changed"`) when the file changed during the turn, or when any other page or
    `styles.css` or `tweaks.json` is no longer what the site version the worksheet was read from holds
    (`PartTurn.site`, `design_sites.is_current(..., skip=page)`), and when the copy would pass `BRIDGE_MAX_BYTES`. A
    change that leaves the page identical attaches nothing and is logged `refused: "no change"`; "identical" is
    judged on the rendered page: when the source is unchanged but a picture file changed in place during the turn
    (the working file no longer `is_current` against the copy the worksheet was read from), the page as it is now
    becomes a numbered copy and is attached, with no `before-<n>` file, so a Redo of it answers 422. A failed or
    stopped task, or one with no accepted change, writes nothing. Ledger entries of kind `design_part` (`route`,
    `set_text`, `set_image`, `apply`, `redo`) carry ids, sizes and names, never the text or a disk path. `apply` carries `page` and `site_version` (0 when no
    site version could be taken) and, when applied, `version` as the page's copy number; `set_text` and `set_image`
    carry `version`, which is the site version the worksheet was read from, and no page.
  - *Redo with the Designer.* Before each apply the harness keeps the working file as
    `<vault>/designs/<slug>/.versions/before-<n>.<name>` (one left with no copy `<n>`, from a crash, is replaced, by
    a rename, never through a link). A task with `redo_of` (the helper's session id, which must be the
    conversation's newest exchange) restores the working file from it (`studio_helpers.restore`) only while the
    working file still equals the helper's copy and the kept source with today's pictures still renders as the
    version the helper started from (a picture overwritten in place cannot be put back), else 422 and nothing changes,
    marks that exchange set aside (`Conversations.set_aside`) and goes to the Designer with the same message and
    comments, accepted against the site version the helper started from (`startedFrom` in the GUI names it). Redo
    puts back that one page only; the Designer's task end then takes a new site version. The helper's exchange and its version stay in
    the list. `Exchange.bot` names the bot that answered, empty for the owner; `_conversation_view` returns it.
  - Don't let a helper's text, or the user's (Direct changes, below), reach the file except through
    `design_parts.check_text` and `design_parts.apply`. Don't offer `design_set_text`, `design_set_image` or `design_add_image` outside the turns named above, don't
    attach a design for a helper, and don't write a numbered copy or a `before-<n>` file through a link. Tests:
    `tests/test_design_html.py`, `test_design_images.py`, `test_design_parts.py`, `test_studio_helpers.py`,
    `test_studio_help.py`, `test_bot_prompts.py`; GUI `tests/gui/design.test.mjs`, `actions.test.mjs`, `api.test.mjs`.
- **Direct changes.** In the pane the user changes the words, pictures and tweak values of a site, restores an older
  site version, compares two, and exports one, with no bot turn. The frame only says what was clicked; the words,
  pictures and values are typed in the GUI's own controls and saved by the harness (`src/harness/studio_edits.py`,
  `design_tweaks.py`). Told and checked at the routes, not walled, as with the helpers. Design:
  `docs/superpowers/specs/2026-11-21-studio-direct-changes-design.md` (git-ignored, on the computer the work was done
  on), and for sites `docs/superpowers/specs/2026-11-30-design-studio-sites-design.md` (same note). Handing a design to Claude Code
  ("Build as code") is not built; it is the next piece.
  - *Who may call.* Four routes in `api.py`, each for a studio bot's own one-to-one conversation (`kind == "bot"`)
    that has a design (`design_sites.designs_of`), else 404 "no such design", and with no pending exchange,
    else 409 "Wait for the task to finish." (`_studio_design`; the GET routes too). Each acts on the newest site
    version of the design the conversation attached last (`design_sites.newest`), and version numbers are site
    versions. A page under an old name (`Landing.HTML`, `index.htm`) is no page of a site (`pages_of` skips it): a design
    whose pages all have old names opens and shows in the pane, but the catch-up cannot take a version of it, so
    slots, changes and `export.zip` answer 409 "Ask the Designer to show the design again." and restore answers 409
    "This version cannot be restored." (so the pane's Edit and Tweaks are unavailable, the slots read being refused)
    until the Designer saves its pages under the page rule; in a design that also has pages under the rule, the first catch-up takes a version without
    the old-named page, which then shows as removed, and a restore never writes or removes an old-named file. No route holds an `await` between its first check and its
    last write to the design or the conversation: three have no `await` at all, and the ZIP route's only one comes
    after its checks and its catch-up, building the archive (which reads files only) off the event loop
    (`asyncio.to_thread`) before its ledger entry. None answers a disk path.
  - *Catch-up* (`studio_edits.catch_up`, before every route below). When the working files are not exactly the newest
    site version (`design_sites.is_current`: the Designer changed or added a page, or a shared file or a picture
    changed in place, and was stopped before attaching), the harness first takes a site version of them as they are
    (`by` `catch_up`) and records it ("Changes the Designer had not shown are now Version N."). A page or shared file
    that is gone, a link, not a regular file or has a second hard link, a site with no page under the page rule, or a
    version that cannot be taken, answers 409 "Ask the Designer to show the design again." (a restore's catch-up
    answers "This version cannot be restored." instead). So the two GET routes (`slots` and `export.zip`) can write:
    numbered copies, a record and an exchange. That departs from the rule that a change of state needs a POST with a
    JSON body; since the API's sign-in, a page on another site can start a catch-up only with a signed `export.zip` URL
    (a link or an `<img>` on it cannot send the bearer, and it does not hold the token), and its only effect is a
    version of what is already in the working files. The pane learns of a catch-up made by the slots read at once
    (`slotsBehind`), but of one made by the ZIP only when it next reads the conversation.
  - *The routes.* `GET /conversations/{id}/design/slots?page=` answers `{version, page, texts: [{id, text}], images:
    [{id, name, alt}], tweaks: [{var, label, type, min, max, step, unit, value}]}` for that page of the newest site
    version (no `page`: the entry page; a page the version lacks is 422 "This page is not in Version N."): texts as the
    helpers' worksheet shows them, a newline for each `<br>`; a picture's `name` under `images/`, empty while it is
    still embedded; the tweaks are the site's (every page), the same on each page; the answer goes through
    `exclusion.redact_obj`. `POST .../design/changes` takes `{version, pages: {<page>: {texts: {id: text}, images:
    {id: {name, data, alt}}}}, tweaks: {var: value}}` (`version` the newest site version; `data` is bare base64; `alt`
    null keeps the picture's alt; a range knob's value is a number; an unknown field, the old one-page shape included,
    is 422). Both POSTs answer `{version, conversation}`, `version` null when nothing changed (no new version).
    `POST .../design/restore` takes `{version, newest}`, for the whole site. `GET .../design/export.zip` answers the ZIP
    of the whole site (`nosniff`, `no-store`). At most 50 texts (`MAX_TEXTS`) and 10 pictures (`MAX_IMAGES`, also checked
    before any picture is decoded) counted across all pages, and 8 tweaks; a picture's size is checked from its base64
    length before it is decoded.
  - *A save* (`studio_edits.save`). 409 "The design has changed. Reload and try again." unless `version` is the newest
    site version and the working files still are it. Then every check, on every page, before any write: a page must be
    in the version, a text must name a text slot of its page and pass `design_parts.check_text`, a picture must name an
    image slot and be a PNG, JPEG, WebP or GIF by its first bytes (at most 1,500,000 bytes), its alt is checked by a dry
    run of `design_parts.apply`, and a tweak must be a knob of the site with a value `design_tweaks.fmt` accepts; any
    failure is 422 with a sentence. A text or tweak equal to what the file holds is no change. Once every page it
    touches has been read, and before its own pictures go into `images/` (one may fill a picture another page shows:
    that is the save, not drift), the whole site is checked again (`design_sites.is_current`; a page that changed while
    the save read is 409 "The design has changed. Reload and try again."). Pictures are then
    written into `images/` (`design_images.write_out`: the user's file name as the stem, else the slot id; a file of
    that name with the same bytes is reused, one with other bytes is never overwritten and the name gets `-2`...),
    texts and pictures go in through `design_parts.apply`, and every changed file (each page, `styles.css`) is
    written whole and **one** site version taken (`_write_site`, `by` `you`): files are checked unchanged before any
    is touched, and any failure (a write or removal, a version that cannot be taken, a bug) puts every file already
    written back, a page the write made taken out again; a refusal answers 409 "The design could not be saved." (or,
    when putting a file back failed too, `NOT_PUT_BACK`: "The design could not be saved, and some pages may still hold
    part of the change. Look at them before saving again."), and
    any other exception is raised again once the files are back. A page over `BRIDGE_MAX_BYTES` once embedded, or a `styles.css` over `STYLES_MAX`, is 422
    "The design would be too large." No `before-<n>` file is kept: undoing a save is Restore of the version before it.
  - *Tweaks of a site* (`design_sites.live_knobs`). When `styles.css` and `tweaks.json` are both there and give at
    least one knob (`design_tweaks.knobs_of(..., sheet=True)`), those are the site's knobs, and a saved value is spliced
    into `styles.css` only, which changes every page. In `styles.css` the knobs come from the **first top-level `:root`
    rule** (one not nested in an at-rule): other `:root` rules (a dark-mode one inside `@media (prefers-color-scheme:
    dark)`, a later one) are allowed, may declare a tweak variable again and are left alone, and a saved value is
    written only into that first rule (so a dark-mode rule can shadow a value the owner set). The prompt and the
    design-studio skill say to keep the tweak variables in that rule. Otherwise the knobs are those of the entry page's own inline block
    (the old one-page format), and a saved value is written, through that page's own knob and `fmt`, into every page
    whose inline block declares the variable (one site version for them all). Once `styles.css` holds a tweak block,
    inline blocks are no longer read; the Designer's prompt says to move an old design's tweaks to `styles.css` the
    next time it changes the styling.
  - *The tweak format* (`design_tweaks.knobs`, `knobs_of`). In a page's own block (the old format): exactly one
    `<style data-zen-tweaks>` holding exactly one `:root` block, and exactly one `<script data-zen-tweaks>` (written
    `type="application/json"` so the page does not run it) holding `{"tweaks": [...]}`; in a site, the block is the
    first top-level `:root` rule of `styles.css` (above) and the same JSON is `tweaks.json`. The manifest is at most 20,000 characters
    (`MANIFEST_MAX`); only the first 8 entries are read
    (`MAX_KNOBS`). A knob is `var` (`--[a-z][a-z0-9-]{0,40}`), `label` (control, format and other Unicode category C
    characters and U+2028 and U+2029 removed, trimmed, cut to 40 characters, not empty) and `type` `color` or
    `range` (finite `min` < `max`, `step` > 0, default 1, `unit` one of `px`, `rem`, `em`, `%`, `ms`, `deg` or
    empty). Its variable must be declared once in that style text (in a site's `styles.css`, once in its block), on a line
    of its own inside the `:root` block, with a current value that passes its own check (`#rrggbb` in any case; a
    number from `min` to `max` followed by exactly its unit) and that `fmt` can write back. CSS comments are
    blanked (to the end of the style when unterminated, offsets kept) before anything is counted or matched, so a
    declaration inside `/* ... */` neither counts nor becomes the knob; the declaration is matched in linear time,
    so a long unfinished line cannot stall the harness. A malformed, repeated or undeclared knob is dropped,
    and a broken manifest means no tweaks, never an error. The manifest is bot-written: labels are shown as plain
    text. On save the harness formats each value itself (`fmt`: lower-case hex; the number as a plain decimal read
    from its shortest form, no exponent and no trailing zeros, at most 12 digits before the point and rounded to at
    most 12 after it, plus the unit; `min` and `max` are checked on the value and again on the number written, and a
    value that cannot be written within them is refused; the step is not checked) and replaces only the value's span.
  - *Restore* (`studio_edits.restore`). `newest` must be the newest site version (else 409 "The design has changed.
    Reload and try again."), `version` an earlier one with a valid record (else 422 "That is not an earlier version of
    this design."). It makes the folder match that version: **every page of it written back, each live page and shared
    file it lacks removed** (their copies stay in history), and its `styles.css` and `tweaks.json` written back. The
    catch-up has run first, so every live page is already in the newest version and nothing is lost. Each page copy's
    embedded `data:` pictures in `<img>` are written back out to `images/` (a file there with the same bytes is
    reused, `design_images.same_bytes`) and their `src` pointed at them, and only when that page, embedded again,
    equals its copy byte for byte is it written; once every page's pictures are out, every page is embedded again
    against the final `images/` and compared once more (a picture one page wrote out can change another page); a
    shared file is compared by bytes. Anything that cannot be put back
    exactly (a version holding a page under an old name, which is never written to the folder; a page that does not come
    back byte for byte; a live file to remove that is a link, not a regular file or has a second hard link, removed by a
    link-safe removal only when it is directly in the folder) answers 409 "This version cannot be restored." with
    nothing changed, and a failed write puts the files back as for a save. The result is a new newest version, `by`
    `restore`, `restored: n`, opening on the page the newest version's attachment opened on (else the entry page). History only moves forward: no
    numbered copy or record is rewritten or removed. The pane's confirm says "Make Version N the newest version? Every
    page goes back to how it was then."
  - *The `edit` exchange* (`Conversations.record_edit`). Each new site version (a save, a restore, a catch-up) is
    attached, as one site attachment, to a new finished exchange: `user` empty, outcome `edit`, session id
    `edit-<id>`, and a reply the harness writes, naming the pages ("You changed 1 text on biography.html.", "You changed
    2 tweaks (every page)." when the tweaks went to `styles.css`, "You changed 1 tweak (on about.html and index.html)."
    when they went into pages' own tweak blocks, "You restored Version 2 as Version 6."). The pane and `GET /designs` find it as they find
    any version. The model reads it as one note, `edit_note` ("(The user changed the design in the app, not through
    you: ...)"), and the fixed reply `EDIT_ACK` with the attachment line, in the history and in a fold alike; the
    line names the page and the site version. Dreaming reads only `Exchange.user`, which is empty here, so it reads
    nothing of it. The chat draws it as one plain line, and the scope check's "last task" skips it. The conversation's
    turn note is stale after an edit; the Designer's prompt says to read the files again before each revision. The
    new attachment keeps the title of the conversation's newest attachment of the same design (`_record_version`;
    the pane's header and the Design page show it), else the page name.
    That is the name the Designer gave the design unless a helper's version is the newest, whose attachment is titled
    with the page name (`Harness._apply_part`), so a save after it keeps the page name. Once the user saves a change
    on top of a helper's version, "Redo with the Designer" is no longer offered for that helper's change: its exchange
    is no longer the newest (`redoTarget`).
  - *The GUI* (`DesignPane.jsx`, decisions in `design-edits.js` and `design.js`). The pane frames one page of one site
    version: `api.designPageUrl(conv, design, version, page)` (the signed page route) with `studio=1`. The header holds
    the design's title, a **page picker** (`Dropdown`, the shown version's pages, entry first; hidden for a one-page
    site), the **version dropdown** (`siteVersions` from the conversation's `designs`, newest first, each labelled
    `versionLabel`: "Version 4 · added biography.html", with the design's title in front when the conversation holds
    several designs), Compare and Export. Under it a plain line says "Showing biography.html in Version 4, the newest
    version." or "... The newest is Version 5." (`showingLine`). Switching version keeps the page when that version has it,
    else shows its entry (`pageFor`); a new newest version opens on the page its attachment names, and the page picked in
    a conversation is held, in the page's memory, only for the newest version it was picked on (`shownPageFor`). The
    pane's own save, restore and catch-up keep the page on screen when the new version holds it, else that version's
    page (`keepShownPage`, from the version number the save or restore answers, or the slots read names; a catch-up's
    is kept only when the version is `by` `catch_up`, so a Designer's version read as its task ends still opens on the
    page the Designer attached). Comment is off, with "Ask the Designer to show the design again.", on a newest version
    with no attachment of its own (`commentState`), which the harness would refuse.
    A link between pages in the frame asks to show that page (`go`, below); the pane takes it only from its own frame, in
    the exact shape and only for a page the shown version lists by that exact name (`acceptGo`), and then shows that
    page of the same version, changes waiting or not, scrolled to the link's fragment when it had one. The frame's
    address is signed when the frame is made (`PreviewFrame.jsx`, keyed by the unsigned address from
    `api.designPageAddress`; `design.js` `signedFrameUrl`), so a pane left open never holds a lapsed signature, and
    the fragment goes on after the signature (`withFragment`, `fragmentFor`). Every link taken makes a new frame
    (`goTo`, `frameKey`), the same `page#fragment` again or the page already shown included, so it is signed afresh
    and its fragment applied again; the fragment is dropped once the frame shows another address (`keepHeld`), so a
    page opened later from the picker opens at its top. Comment, Edit and Tweaks are exclusive modes, Edit and
    Tweaks only on the newest version with the frame ready, no task running, Compare off and the slots read for the page
    shown (`canChange`, `whyNot`; a frame that loaded but never became ready, as a page over 5 MB served without the
    bridge, gives "Changing is off for this file: it is too large."). A pick carries the page it was made on
    (`addPick`, `pinsFor`), and a comment sends it as `page`. An Edit pick on a slot opens `DesignEditor.jsx`
    with the text from the slots answer, never from the pick; any other element gives "This element can't be edited
    directly. Comment on it instead." Changes collect as pending in the page's memory only, **kept per conversation and
    per page** (`pending.pages[page]` holds that page's texts and pictures, `pending.tweaks` the site's tweaks;
    `designChangesByConv` in `app.jsx`, by `pendingFor`, `withPending`, `dropPending` and `dropStale`, each entry with
    the newest version it was made on): switching bot, conversation or page and coming back shows them again with the
    bar; a new newest version in that conversation (a save, a restore, the Designer's) or Discard ends them, a page the
    new version no longer has loses its changes (`dropMissing`), and a reload of the app loses them. **One save sends
    every page's changes and the tweaks together** (`body`: `{version, pages, tweaks}`, the shown page first) and makes
    one site version. A save's or restore's answer clears only the changes made on the version it was sent from
    (`withPending`), and taking it moves `loadConversation`'s latest-only guard on, so a conversation read that
    started before it cannot put the older record back. They are shown live in the frame (the shown page's own, and every
    tweak); the bar offers Discard and
    "Save as Version N". While the conversation on screen has any, sending a message, a form's answers and Redo are
    held with "Save or discard your changes first." (a message is checked again after the scope check answers). A
    picture read in the editor that is superseded by another choice, or still running when the editor closes, is
    aborted and does nothing. A hidden pane shows the count as a button beside its show button ("2 changes not saved",
    `unsavedLabel`) that opens it, and a held form answer opens it. Save is off, with "The design has changed. Reload
    and try again." as its title (and `save` itself refuses), while the slots answer names a newer version than the pane
    holds (`saveWhy`, `slotsBehind`): a catch-up made after the changes, so saving would overwrite it unseen; the
    conversation reload that follows ends them. Restore is offered on an older version of the same design
    (`restorable`), not while a task runs or changes are pending, after "Make Version N the newest version? Every page
    goes back to how it was then." Compare shows the page shown in two closed frames, each with its own Version
    dropdown (`compareDefaults`: the previous and the newest), posts nothing to them, and turns the modes and Export
    off; a version without the page shows "This page is not in Version N." in place of its frame. A slots answer for a
    newer version than the pane holds reloads the conversation (`slotsBehind`).
  - *The bridge* (`design_bridge.js`) takes, from the parent window only, display-only messages besides `mode` and
    `pins`: `text` (an element by `data-zen-id`, at most 2,000 characters, built as text nodes and `<br>` elements,
    never `innerHTML`; a `<textarea>`'s value), `image` (an `<img>` only, a `src` of
    `data:image/(png|jpeg|webp|gif);base64,`, and an alt), `vars` (at most 8 names of `--[a-z][a-z0-9-]{0,40}`, each a
    string of at most 32 characters, all or none, set with `style.setProperty` on the root element) and `reset` (puts
    back what the others changed: before its first write to each custom property the bridge remembers whether the
    root had it inline, with its value and priority, and `reset` restores that, removing only a property the page
    did not have). `text` skips a `<style>`, `<script>`, `<img>` or `<svg>`, and anything inside an SVG
    drawing, whatever its id (`takesText`). The GUI builds each tweak value from the knob's type (`cssValue`), so the
    frame never receives free CSS. A tweak's `vars` goes to the page shown only; the other pages take the saved value
    from `styles.css` when they are shown. **`go`**: a click on an `<a href>` whose `href` is a plain relative page
    name (`PAGE_LINK`: no `/`, `\`, `:` or `?`, ending `.html` or `.htm` in any case, at most 255 characters before
    the fragment), optionally followed by `#fragment`, is swallowed as every link is and posts `{zen: 'go', page:
    "<name>", hash}` to the parent, `hash` being the fragment without `#` when it is at most 200 characters of
    `[A-Za-z0-9_.:-]`, else empty; any other link is blocked and sends nothing, and a link that is only `#...` works
    natively in the page. Nothing from the frame is saved: the frame sends only `ready`, `pick` and `go`, and the pane
    revalidates `go` (the rules are kept in the bridge and in `design.js` `PAGE_LINK` and `HASH`), taking the page
    only when the shown version's page list holds that exact name.
  - *Export* (`ExportMenu.jsx`, on the version shown; hidden while comparing). The menu's choices are `exportItems` in
    `design-edits.js`: HTML always, the **page shown**; "ZIP (every page and picture)" only on the newest version, disabled
    with "Wait for the task to finish." while a task runs; PDF and PNG, again the page shown, only when the preload
    offers `openzenbot.exportDesign` (the desktop app). HTML is that page of that version as the harness serves it with
    no bridge: its style sheet inlined, so the single file works alone (fetched from the signed page route; a one-page
    design's name is the title, a site's is `<title>-<page>.html`). ZIP (runs catch-up first) is **the whole site as
    the working folder holds it**: every page of the newest version (its `<link>` to `styles.css` kept, so the ZIP
    opens as a working site), `styles.css` and `tweaks.json` when the version has them, and each regular,
    single-link file directly in its `images/` of at most 1,500,000 bytes whose name a design picture may have
    (`design_images.NAME`); no link followed, no subfolder, nothing else. More than 100,000,000 bytes in all (the
    pages, shared files and pictures, `EXPORT_MAX_BYTES`; each file's size is checked before it is read and every read
    is bounded by what is left) is refused with 409 "This design is too large to export as a
    ZIP." A title that is a file name loses its `.html`
    or `.htm` before an extension is added, so no suggested name ends in two. The menu is off until the page shown is
    known ("The page shown is not known yet. ..."). In the desktop app both go through Save…
    (`save-media.cjs`, whose `ROUTES` include the ZIP route), in a browser they download. A result ("Saved to <path>")
    or a refusal shows as a line under the menu.
    - *PDF and PNG.* The renderer sends the conversation and design ids, the version, the page, the kind and a title over IPC
      `export-design` (refused unless from the app's own pages); the main process builds the signed page URL on the
      harness's own origin (`export-design.cjs` `pageUrl`: `/conversations/<id>/design/<design>/v/<n>/<page>`, ids
      `[A-Za-z0-9_-]{1,80}`, a whole version number, a page name; served under `PREVIEW_CSP`, without the bridge, with the
      style sheet inlined),
      asks the Save dialog for the path (the last folder is shared with Save…: `save-media.cjs` `lastDir`,
      `rememberDir`), and renders the page in an offscreen window (`main.cjs` `makeExportWindow`): sandboxed, context
      isolation, no node integration, no preload, the in-memory session `exportSession()` (partition
      `export-design`; every permission request, permission check and device permission refused, every download
      cancelled), every navigation, redirect and frame navigation refused, window opening denied, closed on a load
      that fails or answers other than 200. Once loaded, its viewport is pinned at `WIDTH` x `VIEW_HEIGHT` (1440 x
      900) at scale 1 through the DevTools protocol (`Emulation.setDeviceMetricsOverride`), so a design looks as it
      does on screen whatever the display's scale. Its height is measured in an isolated world, so a page script
      cannot replace what measures it, and is still clamped to 1 to `MAX_HEIGHT` (16,000) px (`pageHeight`).
    - PNG is a DevTools-protocol screenshot (`Page.captureScreenshot`, `captureBeyondViewport`) of the whole page,
      1440 px wide, beyond that viewport; an empty capture is refused. PDF is one page (`pdfOptions`: 1440 px wide,
      sized to the measured height, backgrounds on, no margins, `pageRanges: '1'`); before printing,
      `freezeViewportUnits` (run in an isolated world as `FREEZE_UNITS`) fixes every `vh`, `vb`, `vmin` and `vmax`
      length (and their `s`, `l` and `d` forms) in the page's style sheets and style attributes to its on-screen
      pixels, leaving quoted strings and `url(...)` alone, since print layout would resolve them against the whole
      page.
    - One time limit (`TIMEOUT_MS`, 20 s) set when the window is made bounds every wait on it (each races it) and
      destroys the window when it passes, so a page that never stops running cannot leave a window open;
      `exportDesign` holds the same limit over the whole render. A failed export logs the error's name and message in
      the main process (`export-design: <kind> failed: ...`) and shows the user a fixed sentence: "The design took too
      long to export." after the limit, else "The design could not be exported."; "That design cannot be exported."
      for ids or a kind it refuses; "The file could not be saved (<code>)." when the file cannot be written. The
      bytes are written to a new temporary file beside the chosen one and renamed over it only once written, so a
      failed save leaves a file the user chose to overwrite as it was and removes only the temporary file.
  - *Ledger.* Kind `design_edit`, events `version` (written whenever a site version is taken, by any path: `version`,
    counts `changed`, `added` and `removed`, and `by`), `save` (`version`, `site_version`; `pages`, the names of the
    pages that had a text or picture changed; counts of texts, pictures and tweaks; `ids`, the text and picture slot
    ids changed), `restore` (`from`, `to`), `catch_up` (`version`, `site_version`), `refused` (`action`: `slots`,
    `changes`, `restore` or `export`; `reason`: the HTTP status; `site_version`) and `export` (`format` `zip`,
    `version`, `site_version`). Kind `design_part` entries carry `page` and `site_version` (see the helpers). Never a
    text, a label, a tweak's value or name, or a disk path; a page name is a file name the bot chose and the ledger is
    private. A 404, the task-running 409 and a malformed body's 422 are not
    ledgered, nor are the picture count and size checks and the 422 "That picture could not be read.", which run
    before the design is read (`_pictures`), nor is a PDF or PNG export (the main process writes no ledger).
  - *Known limits.*
    - The harness API now refuses these routes without the run's token or a paired phone's credential (`export.zip` and
      the page route also open with a signed URL;
      see `### Signing in to the harness API`; as the code behaves, not yet seen against a real bot), so a bot's
      `shell` or `browser` can no longer call them. A bot can still write the design files through `files`, which a
      catch-up then makes a version, so a version is still not certainly the user's.
    - A page under an old name (not `PAGE`: `Landing.HTML`, `index.htm`) opens in the pane from an old version but cannot
      be changed (see *Who may call*), is never offered to a helper, never written or removed by a restore, and shows as
      removed from the first version taken after the backfill. A design with no page under the rule cannot be
      attached; the Designer is told the rule.
    - Comments on two pages of one message go to the Designer, not a helper. Redo puts back one page.
    - A picture changed in place during a helper's turn that another page also shows refuses the helper's whole turn
      (that page no longer renders as the version the worksheet was read from), even when the helper's own page did
      not change.
    - A room takes one site version per `attach_file` and builds no old history; a room has no pane, so nothing there
      sees the versions. Only the first of two designs in one old conversation has its history versioned from the
      attachments. Because a room attach (`attach_target(site_now=True)`) builds no records from old attachments, a room
      reusing an old studio conversation's slug writes the first records there and restarts that conversation's numbers.
    - The `go` link follows only a relative page name; a link with a query, an absolute address or a page the
      version lacks is blocked and does nothing. A site with a page over 5 MB served is shown without the bridge for that
      page only.
    - A plain attachment of a design made after records exist, and named in no record, shows with no site version in
      the chat (no `version`, so a helper's exchange whose site version was refused offers no Redo). A site attachment
      asked for with `?w=` returns the page, not a thumbnail.
    - The conversation view and `GET /designs` read every site record of each design on every request (no cache).
    - The Compare page picker lists the pages of the hidden version.
    - A version number up to 999,999 still counts toward the next one whatever the record holds, so a `site-999999.json`
      planted in `.versions/` (by anything that writes the vault) makes the next version refused as too many.
    - After a 409 "The design has changed. Reload and try again." the pane reloads the conversation and the slots;
      the new newest version clears the pending changes, so unsaved edits are dropped.
    - A tweak declared on the same line as `:root {` (`:root { --a: 1px; }`) is no knob, and a tweak variable
      declared again in another `<style>`, a page's own `<style>` or a later `:root` rule of `styles.css` (a dark-mode
      one) is not caught and may override the saved value. A `{` or `}` inside a CSS string before the first top-level
      `:root` rule can misplace it.
      A site with `styles.css` but no `tweaks.json` (or the other way round) reads its knobs from the entry page's inline
      block, if any, so a page's inline block and the shared sheet may disagree.
    - A refused save or restore can leave pictures already written into `images/` (and a refused multi-page restore may
      leave pictures written out for the pages it had reached). A file whose putting back itself fails keeps the change
      with no version, and the next request takes it as a catch-up version. The ZIP leaves out pictures over
      1,500,000 bytes, reads each page whole before the size cap and is built whole in memory (capped at 100,000,000
      bytes in all, not streamed). The slots and the ZIP also answer 409 while a task runs.
    - A non-UTF-8 page cannot be edited or restored; in a site that holds its tweaks inline it also refuses a tweak
      save.
    - Orphan copies stay in `.versions/` when taking a version fails after copying, and a first call that loses a race to
      write the backfill's records can leave a half-built set. Neither is ever rewritten.
    - A shared file that appears or disappears is in `added` and `removed` with the page names, so a change line can say
      "changed 3 files" when a page and `styles.css` change together.
    - The Compare frames do not follow a new version; the editor closes when the slots are read again; a refusal
      sentence stays under the frame until the next mode click, save or restore; the picture editor can overlap the
      pending bar; while a picture is pending, every keystroke posts its `data:` URL to the frame again.
    - After a helper's version, the user's next version keeps the page name as its title (see the `edit` exchange);
      the helper's attach should carry the design's title too (not built).
    - Edit has no keyboard path: a slot can only be picked by clicking in the frame, as with Comment. A refused save
      names the reason but not which text it was about.
    - The PDF is one page (`pageRanges: '1'`): a page whose print layout runs taller than its screen height loses
      the overflow. In the PDF, sizes that come from `height: 100%` chains, scripts that read `innerHeight`, and
      `@media (min-height: ...)` rules can still differ from the screen (the PNG is not affected), and the freeze
      does not reach shadow roots or `document.adoptedStyleSheets`. Each PDF page is about 1 px taller than
      measured, which leaves a 1 px white line at the bottom. PDF and PNG export one page of a site, never the site.
    - One PNG failed once in about 70 real exports, with the earlier `capturePage` capture, and no cause was found
      (a later run saw `capturePage` fail with `UnknownVizError`). The capture is now a DevTools-protocol screenshot;
      an empty one is refused with "The design could not be exported." and the cause is logged.
  - *Unverified.* **Nothing of the site work has been seen on screen, in Electron, or run with a real model**: the
    page picker, the showing line, links between pages in the frame, per-page pending changes and the one save, the
    version dropdown's change lines, Restore and Compare of a site, the Design page's page count, the HTML, ZIP, PDF
    and PNG exports of a site, and the Designer building a site (pages, relative links, one `styles.css` and
    `tweaks.json`) have run only under `npm test`, `npm run build` and the Python suite. How a model writes a
    multi-page site under the new prompt, and how a design with a real conversation whose copies were attached out of
    order (a Redo) is rebuilt into versions, are untried; the backfill is tested from constructed conversations only.
    `tweaks.json` and `styles.css` have never been written by a real Designer, and a `<link>` the Designer writes with a
    different `href` (`./styles.css`) is not inlined, so that page is shown with no style. The
    pane's older controls were exercised by hand once (with the first version of the pane, `da5b20f`) in
    Playwright Chromium, a plain browser, against a throwaway harness with a conversation seeded by script (no model):
    an Edit pick on a heading opening the editor with the harness's text, typing shown live, Escape putting it back and
    Done keeping it, the not-a-slot sentence, a two-line text shown with a newline, a picture and its alt shown live, a
    colour and a slider tweak moving the page, Save as Version 2 with its chat line, Restore with its confirm (Version 1
    as Version 3), Compare with both frames and the modes off, the titles on an older version, a save refused with "The
    design has changed. Reload and try again." after a restore made behind the pane, and Discard; that was one page
    and the old pane, and it was not repeated for sites. One click on Save
    landed on the frame during a layout shift; the cause was not found. The later fixes (Redo held, the pane reset per
    conversation, Restore of the shown file, inputs off while saving, the reload after a 409, colour case), and the
    pending changes kept per conversation, the hidden pane's count button, the form answer that opens it, the Save
    refusal while the slots are ahead and the too-large sentence, ran only under `npm test` and the build. Nothing was
    seen in the Electron app, at narrow widths, in the dark theme, by keyboard alone on the colour input, or with a task
    running. PDF and PNG were produced and looked at by running the real `makeExportWindow` (sliced from `main.cjs`) and
    `export-design.cjs` in Electron 45.2.3 from a scratch script against a stand-in server sending the harness's preview
    policy, not the harness: `vh` pages at scale 1 and with the scale forced to 2, a 40,000 px page capped at 16,000, a
    404 page and a page that never stops running (before the export took a page of a site). The Export menu in the
    workspace, the `export-design` IPC channel with
    the OS Save dialog, HTML and ZIP through Save…, and the browser download path for HTML and ZIP have not been seen on
    screen by anyone. The React components (`DesignPane.jsx`, `DesignEditor.jsx`, `TweaksPanel.jsx`,
    `DesignPendingBar.jsx`, `DesignCompare.jsx`, `ExportMenu.jsx`) have no unit tests. No model has declared tweaks:
    whether the Designer writes a usable block is untested.
  - Don't let the user's text reach a page except through `design_parts.check_text` and `design_parts.apply`, or a
    tweak value except as `design_tweaks.fmt` formats it from a checked colour or number: no free CSS in a tweak,
    in a file or in a message to the frame. Never save, send to a bot or run anything the frame posts; the frame
    sends only `ready`, `pick` and `go`, `go` is taken only for a page the shown version lists, and the editor's text
    comes from the slots answer. Never rewrite or remove a numbered copy or a `site-<n>.json` record (a record is
    created new), and never write one, a page, `styles.css` or a picture through a link. A version holds every page
    of one moment: take it with `design_sites.snapshot_site`, never by writing a record by hand; numbers never go back
    or repeat; a restore and a save write the whole site or put it back. Never inline `styles.css` into a copy (only
    `page_html` does, when a page is served). Keep the page route signed and in step with the three lists, and serve
    every page under `PREVIEW_CSP`. No `await` between a route's
    first check and its last write; every POST takes a required JSON body; no disk path in an answer; no text, label
    or value in a `design_edit` entry. Keep PDF and PNG rendering in the main process, from ids and a page name only,
    in a window with no preload. Every wait on the export window must race its one time limit, and nothing from the
    page or the renderer is ever put into code run in that window. Tests: `tests/test_design_sites.py`,
    `test_design_site_routes.py` (and the site cases in `tests/test_api.py`), `tests/test_studio_edits.py`,
    `test_studio_edit_routes.py`, `test_design_tweaks.py`,
    `test_conversations.py`, `test_design_images.py`, `test_bot_prompts.py` (the Designer's tweaks example parses);
    GUI `tests/gui/design-edits.test.mjs`, `design-bridge.test.mjs`, `design.test.mjs`, `export-design.test.mjs`,
    `save-media.test.mjs`, `shell.test.mjs`, `api.test.mjs`.
- **Records.** The conversation routes return a record through `_conversation_view` (it carries
  `design_system`, a slug or empty, and `design_system_source`). Keep new conversation fields going through it.
