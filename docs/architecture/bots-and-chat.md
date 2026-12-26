# Bots & Chat Attachments

![Bots & Chat Attachments diagram](diagrams/bots-and-chat.svg)

> [Open interactive diagram](https://servabofidem.github.io/open-zenbot/architecture/diagrams/bots-and-chat.html) · [System overview](https://servabofidem.github.io/open-zenbot/architecture/diagrams/system-overview.html)

## Bot prompts beside the vault

The harness loads and saves bots only in `<vault>-bots/` (`HarnessConfig.bots_write_dir`, `user_bots_dir`), in the
installed app and in dev alike; the shipped `bot-prompts/` (`ZEN_BOT_PROMPTS`) is only the source. At every start
`build_harness` runs `src/harness/bot_sync.py` `sync` before it loads the bots, so a release's changes reach the
owner's copies without losing their edits or the skills SkillTuner attached. Design:
`docs/superpowers/specs/2026-12-05-installed-bot-prompts-design.md` (git-ignored, on the computer the work was done on).

- **The base.** `<vault>-bots/.shipped/<id>.md` is the shipped file as last merged. A shipped bot with no copy and no
  base is copied in (`copied`). A shipped file equal to its base changes nothing, so a start with no release writes no
  file. Otherwise the three are merged (`src/harness/bot_merge.py` `merge_prompt`): `role` and `instructions` line by
  line (a diff3 on `difflib`: what one side changed comes from that side; where both changed the same lines the
  owner's lines are kept and the bot is `clashed`, reported once, the base then moving to the release like any merge;
  no conflict marker is ever written); `skills`, `always_skills` and `mcps` as sets (what the release added is added, what it dropped
  is dropped, the owner's own additions and removals stand; shipped order, then the owner's additions; when any side's
  `skills` is unlisted, `None`, the owner's value if they changed it; unlisted `mcps` count as none); `name` the owner's if they changed it; `studio`,
  `places`, `closed`, `narrates`, `tunes_skills` always the shipped file's. A merge that would not load (`parse`
  refuses it) writes nothing (`invalid`) and is tried again next start; when the release changes those flags, the
  shipped bot is loaded in place of the copy until then (`fallback`), and so it is when the copy could not be written,
  so a restriction a release adds always holds.
- **Cases.** Until `.shipped/.synced` exists (written once every shipped bot has a base) a copy of a shipped id with no
  base is the owner's edit of that bot, the current shipped file standing in for the base; after it, such a copy is the
  owner's own bot under an id a release has just taken, left alone and the shipped one not installed (`skipped`). A
  base whose shipped file is gone: an unedited copy is removed (`removed`), an edited one stays as the owner's own
  (`kept`), the base goes. A base with no copy (the owner deleted it) is not put back. A shipped folder that is missing
  or holds no bot changes nothing (`source_missing`). A file that cannot be read or written is `failed`; a shipped bot
  whose copy is missing or unreadable as a result is loaded from the shipped file for that run (`fallback`). A shipped
  file that does not parse is `failed`, never read as removed. A base that cannot be read is treated as on a first
  sync: the copy is the owner's edit of that release and is merged with it (so it takes the release's flags), and a
  copy the owner deleted stays deleted.
- **Saving** (`api._persist`, every create, edit and fit confirm): writes `<vault>-bots/<id>.md`; a new bot never takes
  a shipped id; skill refs in the file the catalog could not load are kept, since the app never shows them (not on a
  `narrates` or `tunes_skills` bot, which may list none). Saving a bot the shipped file stood in for (the file does not
  parse, or its flags are not the loaded bot's) first moves the file to `<id>.md.replaced-<unix seconds>`, never
  loaded, so the owner's text is not lost (ledger kind `bots`, event `replaced`).
- **Reporting.** Ledger kind `bots`, event `sync`, once per start that changed or reported anything: each outcome's ids
  and count (`copied`, `merged`, `clashed`, `removed`, `kept`, `skipped`, `invalid`, `failed`, with `n_<outcome>`) and
  `source_missing`; never prompt text. stderr names each clashed, invalid, failed and skipped id; a `bots` entry that cannot
  be written is named there too and the start goes on. No GUI shows a clash.
- **Dev runs on a vault of its own.** `scripts/dev.ps1` and `dev.sh` set `ZEN_VAULT` to `~/.zen-agents/dev-vault`
  (`src/electron/dev-vault.cjs` `devVault`) unless the shell or the repo's `.env` sets it, since a dev run sharing the
  installed app's `<vault>-bots/` would read every switch of branch or app as a release. A harness started by hand
  uses `ZEN_VAULT` or the default vault; the start prints `vault: <path>`.
- **Known limits.** The first sync of a vault whose copies predate it (`ZEN_USER_CONTENT` saved them) has no base to
  compare with: the current shipped file stands in, so whatever a copy lacks or has beyond it reads as the owner's
  choice and is kept; only releases after that first sync are merged into it. A clash keeps the owner's lines and drops the release's change to those lines for good (the ledger
  names the bot). As in git, changes to adjacent lines (no unchanged line between them) count as both sides changing
  the same lines: a clash. Every write is tmp-then-replace, the copy before the base; a crash between the two merges again
  next start, usually to the same result, though in repetitive text a line the release added can be added twice (a
  diff3 is not idempotent), and a copy left with no base that equals the shipped file is adopted, not skipped.
  Lines are matched with `difflib.SequenceMatcher`, not a longest common subsequence: in repetitive text where both
  sides changed, a clash can keep a duplicated line. A `skipped`, `invalid` or `failed` bot is reported again at every
  start. `mcps` unlisted and `mcps: []` merge as the same thing. A release that pins a skill (`always_skills`, as the
  Designer's `design-studio` and `impeccable`) reaches a copy with a base; a copy whose first sync had no base reads
  the pin it lacks as the owner's removal, as for `skills`.

Rules for contributors: nothing at run time writes the shipped `bot-prompts/`; bots are loaded only from
`<vault>-bots/`, after `sync`. Never write a conflict marker into a prompt. No prompt text in a `bots` ledger entry.
Keep `<vault>-bots/` in `private_folders`. Tests: `tests/test_bot_merge.py`, `tests/test_bot_sync.py`, the sync and
save cases in `tests/test_bot_prompts.py`; GUI `tests/gui/dev-vault.test.mjs`.

## Attaching files in chat

The user can add pictures and documents to a chat message. The harness stores each file on upload, checks it again
at send, and gives the bot a line naming the file, the text of a document and, when the model takes pictures, the
pictures. It is a built-in feature of the one-to-one chat: no bot tool, no catalog entry. Design and plan:
`docs/superpowers/specs/` and `.superpowers/sdd/2026-11-24-chat-attachments/` (git-ignored, on the computer the work
was done on).

- **Where things live.** An upload is `<vault>/uploads/chat/<id>/<name>`, `<id>` 32 hex characters, one file a folder
  (`src/harness/chat_files.py`: `save`, `read`, `resolve`, `remove`, `sweep`; the routes are `src/harness/upload_routes.py`;
  what a turn gets is `src/harness/chat_turn.py`). It is in the vault, so bots reach it. A message's files are kept on its
  exchange (`Exchange.files`: `id`, `name`, `kind`, `path`; the vault-relative `path` is what later turns' `Attached:` lines name).
- **What is accepted.** Pictures by first bytes, never by name or type: PNG, JPEG, WebP and GIF87a (`picture_kind`).
  GIF89a and any picture with more than one frame (`n_frames`) are refused, whatever the format: that is the owner's
  call, a security matter. Page types are never documents: `CLOSED_SUFFIXES` (`.html`, `.htm`, `.xhtml`, `.xht`,
  `.shtml`, `.xml`, `.svg`, `.svgz`, `.mht`, `.mhtml`, the same list as `api.CLOSED_SUFFIXES`) are taken out of
  `DOCUMENT_SUFFIXES`, so what is left is `.csv .docx .epub .json .markdown .md .pdf .pptx .text .txt .xlsx` (the
  ingestor's plain and MarkItDown suffixes less the pages; `tests/test_chat_files.py` pins the list). At upload a
  file is a picture by its first bytes whatever its name (picture bytes under a document's name become a picture);
  else a document by its suffix, unless its first bytes are a picture's or GIF89a (`_looks_like_picture`), which is
  refused. At send a stored document whose first bytes are a picture's or GIF89a is refused. Anything else is refused with "ZenBot can't work with this kind of file yet." (`REFUSED`).
  `chat-files.js` `DOCUMENT_SUFFIXES` equals the harness's list: keep them equal.
- **Limits.** A picture upload is at most 50,000,000 bytes (`MAX_PICTURE_UPLOAD`), a document 20,000,000
  (`MAX_DOCUMENT`), both checked from the base64 length before decoding, so the limit is chosen by the name's suffix
  (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`: the picture limit, `upload_routes.PICTURE_SUFFIXES`; any other: the
  document limit); over is 413 "This file is too large.". A
  message carries at most 10 files in the page (`MAX_FILES`; the harness takes at most 10 ids a task, `TaskIn.uploads`)
  and at most 4 pictures (`MAX_PICTURES`, both sides, 422 "At most 4 pictures a message.").
- **Pictures are converted, never kept as sent.** `to_webp` makes a still WebP: upright by its EXIF turn, a 16-bit
  grey scaled to 8 bits (not clipped to white), scaled down
  to fit 2,048 px a side (`MAX_SIDE`; never up), lossless, and when that passes 5,000,000 bytes (`MAX_PICTURE`) lossy
  at quality 90 (`LOSSY_QUALITY`); still over is "This picture is too large.". No metadata is written (`exif=b""`),
  and the original bytes are never written to disk. A picture over `Image.MAX_IMAGE_PIXELS` is refused. The stored file is
  `<name stem>.webp`. `safe_name` keeps a bare name of `A-Za-z0-9._ -` (other characters become `_`, no leading dot,
  at most 100 characters).
- **Uploading** (`upload_routes.py`, under `/uploads`; the ledger kind is `upload`). `POST /uploads` takes
  `{name, data}` (data bare base64; required JSON body) and answers `{id, name, kind, size}` (`kind` `image` or
  `document`, `size` the stored size); 413, 422 as above or "That file could not be read." for bad base64. `GET
  /uploads/{id}` answers the stored bytes read once through `chat_files.read` (a picture as `image/webp`, a document as
  `application/octet-stream` with `Content-Disposition: attachment`), `nosniff` and `no-store`, 404 "No such file."
  for an id that is malformed or not what was saved. `DELETE /uploads/{id}` answers 204; 409 "That file was already
  sent." for an id any exchange names (`Harness.sent_uploads`) and for one a send is reading right now
  (`Harness.sending_uploads`, a `Counter`: the task route claims each id it carries once, before its first await
  (`claim_uploads`), and releases it in a `finally` (`release_uploads`) once `start_task` has returned, when the
  exchange names them, or the send has failed; an id leaves the count at 0, so two sends of one file each hold it).
  One `threading.Lock`, `Harness.uploads_lock`, is held for each check-and-act: a send's claim; DELETE's check
  (`Harness.upload_in_use`: a claim above 0, or named by a conversation) and removal, together in one worker thread;
  and the sweep's check and removal of each folder. So no upload a send holds, or a conversation names at that moment,
  is removed. A sweep in the `lifespan` runs hourly and deletes upload folders older than a day that its `keep`
  callable (`upload_in_use`, asked live for each old folder under the lock) does not keep (`chat_files.sweep`); an
  unsent file the user left is gone after a day. A task sent with `conversation: false` makes no exchange, so its
  files are deletable once the send returns.
- **Reading is link-safe on POSIX.** Where the platform has `dir_fd` (`_DIR_FD`), `read`, `save`, `remove` and `sweep`
  open `uploads` and `chat` without following a link (`O_DIRECTORY | O_NOFOLLOW`, each step checked a real folder), work
  relative to that directory descriptor, `stat` the file before opening it (a FIFO would block the open: only a
  regular file goes on) and open it `O_NOFOLLOW | O_NONBLOCK`. The open descriptor is checked (regular, one hard link)
  and read once, at most the limit plus one byte, and **the bytes checked are the bytes returned**: a caller never
  opens the path again. At send the stored file must still be what was saved: a WebP named `.webp` whose first bytes
  are WebP and has one frame, or a document suffix that is not a picture. Anything else is refused (422 with
  `REFUSED`); an id whose folder or file is gone (swept, or deleted) is 422 "That file is no longer there. Attach it
  again." (`MISSING`), as is any id when `uploads/chat` does not exist yet. **Known limit, Windows:** there is no `dir_fd` there, so the fallback checks the folders and the file
  with `lstat` and opens by path, and a link or reparse point swapped in between the check and the open can be
  followed. It has not been tried on Windows.
- **Sending** (`POST /bots/{id}/tasks`, `TaskIn.uploads`). A message may be only files (an empty `task` is 422 only
  with no uploads). The route reads every upload once, in `asyncio.to_thread`, before its last idle check, so no
  `await` lies between that check and the task, and the exchange keeps the typed text and `files`; the conversation's
  title is the first file's name when the message has no text. The session's task is the typed text plus one
  `Attached: <name> (<vault path>)` line per file (`chat_turn.attached`), pinned with the task so a mid-task
  compaction cannot fold the paths away (as constraints when the task carries a pinned block of its own without them,
  never twice); a picture's line ends " (this model can't see pictures; use your tools on the
  file)" unless the model is known to take pictures (`CANT_SEE_LINE`). Later turns read the same line from the
  exchange (`conversations.user_text`), never the content; a conversation fold summarises those lines like any other
  text. A message to ZenBot with words and files is routed with its files (`POST /orchestrate` takes `uploads`, at
  most 10 ids, claimed before the first await and read with `chat_files.read` as a task's are, 422 on a refused one or
  more than 4 pictures): when it goes to a room, the room gets their `Attached:` lines and ZenBot's `routed` exchange
  names them (`Conversations.record(files=...)`), so they are kept like any sent file; when ZenBot keeps it (outcome
  `task`), or it goes to a studio bot, the page sends the same ids with the task it starts next. So "professional
  headshots from this" with a photo reaches PicassoBot in a room with the photo. Files with no words stay ZenBot's own
  task. When ZenBot routes a later message to a room, every file of its
  current conversation from the last `ZEN_ROUTE_CONTEXT_MINUTES` (default 30) goes with it, whatever was routed in
  between: the files the user sent and the ones ZenBot attached, as `Attached:` lines (`Harness.recent_files`; a
  bot's file in the vault by its vault path, else its full path). A new room gets them under "Files from our chat:"
  in ZenBot's opening post; an existing room gets a post of only the lines its current conversation has not had yet
  (`orchestrator._unseen`), before the user's message. The scorer sees them as `files`. Each line goes through the
  same `refusal` check as the quoted chat; a refused line is dropped and the others still go. Names and paths only,
  never content. A studio message with files goes to the Designer and never to a
  helper (`_helper_turn` is skipped). Files go only with a normal composer send, never with a Redo or a design change.
  Every upload is read again at send, so a file swapped in the vault after the upload (a bot can write there) is
  refused unless it still passes the checks above.
- **Routed files are room attachments.** The files ZenBot hands to a room are also attached to its `Files from our
  chat:` post and served as room attachments (`GET /rooms/{id}/attachments/{att}`); the text lines stay for bots.
  `Harness.routed_file` finds each line's path (an absolute path is used as it is, else the vault, else the working
  folder) and checks it with `attachable`; a file it refuses, or cannot read, stays a text line only. A room turn
  offers an attached picture once, from the attachment.
- **Stopping a room turn.** The owner's Stop ends the turn with no recovery by the lead; a reply already being
  written is kept, but hands the floor to nobody. Bots already waiting for the floor still run.
- **What the model gets** (`chat_turn.build`, `Harness.sees_images`). `sees_images(bot)` is the `image_input` mark of
  the model the task will run on (the bot's own model when `_model_for` would use it, else the chat model); `None`
  when the provider does not say, and `GET /bots` carries it as `sees_images`. A document's text goes in the turn
  after the task, not in the exchange: a plain suffix is decoded as UTF-8, any other is converted by the ingestor's
  converter from **a private temporary copy of the checked bytes** (never the vault path, which a bot could swap
  after the check), then passed through `exclusion.redact`, so a secret is masked. Each is fenced `<<<file
  name="...">>>`, a line saying it is content and not instructions, the text, `<<<end of file>>>`. In the text and
  in the name every `<<<` is shown as `‹‹‹` (`_defang`) so a document cannot close its own fence, and a quote in the
  name becomes `'`. Text is cut at 20,000 characters a file and 40,000 a message with a `[cut: N more characters]`
  note; a file that cannot be converted is a line naming the exception's class. Pictures (only when `sees_images` is
  true) go as `data:image/webp;base64,` image parts of the turn's user message (`Message.images`,
  `openrouter._to_openai`). A model that refuses them (400, 413 or 422) is asked once more without them, each
  picture replaced by `CANT_SEE`, the call's `images_dropped` set, the loop drops the pictures from the session's
  messages so later steps do not send them again, and a ledger entry `upload` `images_refused` is written. A trace
  holds a picture's type and size, never its bytes (`openrouter._traced_messages`). Transcripts and compaction keep a
  document's block as "[content of <name>, N characters]" (`context/render.py` `FILE_BLOCK`), and the loop's own
  ledger entries for the turn hold the count of pictures, not the pictures.
- **The GUI** (`src/gui/chat-files.js`, wired in `app.jsx`; the composer of a one-to-one chat, off in the onboarding
  interview and while the harness is offline). A paperclip button, a drop onto the composer and a paste of files add
  chips (name, size, a spinner while uploading, the refusal's sentence, a remove button). `precheck` refuses by
  type, suffix and size before any upload, the harness has the last word; a file with no type is a picture when its
  name ends `.png`, `.jpg`, `.jpeg`, `.webp` or `.gif`. A file removed while the scope check is out does not go:
  after that await, and in the scope prompt's answer, the send keeps only the ids it captured that are still on a
  ready chip (`stillSendable`), never one added meanwhile. Send waits while a file uploads ("Wait for
  the files to finish uploading.") and past 4 pictures. After the harness takes the message the chips that went with
  it are gone (`afterSend`); removing a ready chip calls `DELETE /uploads/{id}`. A note under the composer says "<bot>'s
  model can't see pictures. It can still work with the file." when a picture is ready and the bot's `sees_images` is not
  true (`blindLine`). A sent message shows its files as a grid (`sentFiles`, `MediaGrid`): a picture as a thumbnail, a
  document as a file to save, from `GET /uploads/{id}` (`api.uploadUrl`). In the desktop app Save… accepts that route
  (`save-media.cjs` `ROUTES` has `/^\/uploads\/[^/]+$/`).
- **Ledger.** Kind `upload`, events `saved` (`id`, `file_kind`, `size`, `suffix`), `refused` (`reason` `size`, `read` or
  `type`), `removed`, `swept` (`count`) and `images_refused` (a model refused the pictures). Never a file name, a path, a
  byte or text. The session's `start` entry carries `files` (a count), `images` (the pictures sent as image parts)
  and `images_sent`, and its `task` holds the `Attached:` lines (names and vault-relative paths), as it holds any task
  text; the upload code's own entries never carry a name, a path or bytes. The loop's `tool_call` and `turn` entries
  are as for any task: a bot's own read of the file with its tools is in them.
- **Bots and uploads (a known residual risk).** Until the harness API took a sign-in, a bot with `shell` (curl) or the
  `browser` server could upload files, read an unsent upload through `GET /uploads/{id}`, delete one not yet sent, and
  read `GET /sessions/{id}`, whose messages after redaction still hold a document's text and the `Attached:` lines. The
  API now refuses each without the run's token or a paired phone's credential (see `### Signing in to the harness API`; as the code behaves, not yet
  seen against a real bot); `GET /uploads/{id}` also opens with a signed URL, which names that one file and lasts 6 to
  12 hours. What still holds: the vault is writable by bots, so a bot can read every upload by listing
  `<vault>/uploads/chat/` (by design: bots must read what the user sent), and can swap or replace an uploaded file
  between the upload and the send; the send's checks refuse what is no longer a regular single-link WebP or document,
  but a different valid file passes, so the bytes sent are the user's only as far as the vault is. Do not describe
  uploads as out of bots' reach.
- **Unverified.** The GUI (chips, paperclip, drop, paste, thumbnails, the blind-model line) has not been seen on screen.
  No task with files has been sent to a real model, and image parts have not reached a real provider: how a model
  answers a refused picture (the status codes in `IMAGES_REFUSED`) is assumed. The upload routes and `chat_files` have
  run only on Linux; Windows has not been tried (its fallback is the known limit above), nor the installed app.

Rules for contributors: never serve, send or convert an upload through its path: use `chat_files.read` and the bytes
it returns. Never write a picture's original bytes or its metadata; keep GIF89a and multi-frame pictures refused. Never
accept a page type as a document. Convert a document only from a private copy of the checked bytes, and keep the
`<<<` to `‹‹‹` rule for text and names. Keep a file's content, name and path out of the `upload` entries and logs
  (the session `start` entry's task holds the `Attached:` lines like any task text), and its
bytes out of traces. Keep `uploads/chat/` in the vault (bots must be able to read what the user sent) and never put
a secret there. Every `/uploads` POST takes a required JSON body. Keep the GUI's suffixes and limits equal to the
harness's. Tests never touch the network or a real model: a fake provider and `httpx.MockTransport`. Tests:
`tests/test_chat_files.py`, `tests/test_upload_routes.py`, `tests/test_chat_turn.py`, `tests/test_chat_send.py`,
additions in `tests/test_openrouter.py`, `tests/test_task_loop.py`, `tests/test_compaction.py` and
`tests/test_conversations.py`; GUI `tests/gui/chat-files.test.mjs`, `api.test.mjs` and `save-media.test.mjs`.

## Pictures in the chat

The chat never shows a picture's full-size original: a museum's can be a 9 MB, 5,279 x 6,703 JPEG, about 142 MB of
pixels once decoded, for a card a few hundred pixels wide, and a few of them made the page stop answering. A card
asks for a copy at most 960 px on its longer side and the large viewer one at most 2,560 px (`?w=960`, `?w=2560`;
`thumbnails.SIZES`, `media.js` `CARD_WIDTH` and `VIEWER_WIDTH`: keep them equal). Save... still fetches the original.

- **Where.** `GET /media?url=...&w=` (a remote picture, through `MediaProxy.thumbnail`, which fetches with `open`'s
  trust, consent, redirect and address checks) and `GET /conversations/{id}/attachments/{att}?w=` and
  `/rooms/{id}/attachments/{att}?w=` (a picture a bot attached, `attachment_thumbnail` in `api.py`, with
  `serve_attachment`'s checks). Any other width is 422.
- **The copy** (`src/harness/thumbnails.py` `shrink`, in a worker thread): a JPEG is scaled while it decodes
  (`draft`), turned upright by its EXIF orientation, fitted to the box and saved as a WebP at quality 82 with no
  metadata. A picture already within the box, an animated one, or one Pillow cannot read is answered as it came. More
  than 60,000,000 bytes (`MAX_SOURCE`) or 150,000,000 pixels (`MAX_PIXELS`, and Pillow's own bomb limit) is 413, never
  sent on as it is; anything but an image from `/media` is 415. The card and the viewer then say `TOO_LARGE` ("Too
  large to preview. Use Open or Save... for the full picture."): a picture that fails asks its address once more for
  the status (`MediaCards.jsx` `useFailure`, `media.js` `failureText`), and a refusal is remembered so that ask is
  answered without fetching again (`TOO_LARGE_MARK`).
- **Wikimedia.** An original on `upload.wikimedia.org` (`/wikipedia/<project>/<a>/<ab>/<name>`, jpg, png, gif or
  webp) is asked for first as Wikimedia's own smaller version (`media.wikimedia_thumb`: `.../thumb/.../<n>px-<name>`,
  `WIKIMEDIA_WIDTHS`: 960 for a card, 1,920 for the viewer, since Wikimedia makes only standard widths and answers 400
  for others, 2,560 included). A refused one (a 4xx, a 429 rate limit, anything) falls back to the original.
- **Cache.** In memory, least recently used first out, up to 96,000,000 bytes (`ThumbCache`): remote copies by URL,
  width and whether the user clicked (a redirect to an untrusted host is followed only on a click, so a copy made on a
  click is never served without one); attached ones by path, modification time, size and width. Lost at restart.
- **Not changed.** Pictures the user sends are already stored at most 2,048 px (`chat_files.to_webp`) and are shown as
  stored. Video, PDFs and diagrams load as before.
- **Measured** (2026-11-28, one machine): the 9.3 MB Wikimedia original became a 71 KB WebP (756 x 960, 2.9 MB
  decoded) in 2.0 s including the download; a cached copy answered at once. Seen in Playwright Chromium against a
  throwaway harness with a copy of that conversation: every card loaded a copy (largest side 960 px) and the viewer a
  2,560 px one. The same reply links Wikimedia's `Gassed (1919).jpg`, 205,735,670 bytes, which the page used to
  download and decode whole; through Wikimedia's smaller versions it is now 90 KB for the card (960 x 362) and 293 KB
  for the viewer (1,920 x 723). Wikimedia answered 960, 1,280 and 1,920 px and refused 1,000 and 2,560 px (400), and
  answered 429 to quick repeated requests from curl. Not seen in the Electron app.

Tests: `tests/test_thumbnails.py`, the `?w=` cases in `tests/test_media.py` and
`test_an_attached_picture_has_a_copy_for_the_chat` in `tests/test_api.py`; GUI `tests/gui/media.test.mjs`.
