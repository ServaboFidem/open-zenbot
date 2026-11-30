# Handoff: OpenZenBot phone companion

## Overview
A phone app (iOS and Android, portrait, 360–430 px wide) that lets the owner use their OpenZenBot workspace away from the computer. It talks to the owner's own **harness** (a local server) over their Tailscale network. It does everything the desktop does except the design studio, and it has the same rights as the desktop.

Uses, most important first: (1) decide a waiting **approval**, (2) ask **ZenBot** something and watch the reply arrive, (3) glance at **today**, (4) check routine results and digests (music, events), (5) occasional **settings** changes.

The full product and API brief is in `reference/original-brief.md`. **Read it first.** It has the API routes (§8), the security rules (§5) and the exact error sentences (§3). This README covers the design.

## About the design files
The files in `design/` are **design references built in HTML**. They are clickable prototypes that show the intended look and behaviour. They are not production code. Rebuild them in the app's real stack. No phone app exists yet, so pick the stack. **React Native with Expo** is a good fit: it reuses the desktop's React/TypeScript knowledge, and it gives you `expo-secure-store` (Keychain/Keystore) and `expo-camera` (QR scanning). Flutter or native would also work.

To view the prototype, open `design/OpenZenBot Mobile.dc.html` in a browser served over http (for example `npx serve design`). It shows two live, fully interactive phones (1a light, starting at first run; 1b dark, starting at Home), then a gallery of every key screen and state. Each phone is one instance of `design/ZenPhone.dc.html`, which holds every screen, all the mock data (the `const` blocks at the top of its script) and the state logic (`class Component`). Read that script for exact copy, mock data shapes and interaction logic.

## Fidelity
**High fidelity.** Colours, type, spacing, copy and interactions are final for a first pass. Match them, built on the Fluent v9 look the desktop uses (tokens below).

## Copy rules (from the brief, enforced in the design)
- Tone: calm, plain, short literal sentences. No exclamation marks, no jargon.
- **Harness sentences are verbatim.** Pairing errors, the `"Sign in required."` handling and other fixed sentences must not be reworded. Code matches some of them exactly.
- Harness, bot and outside-service text renders as **plain text**. Bot replies are Markdown rendered safely: no raw HTML, no remote images from Markdown, and links shown with their **full real address**.
- **Approvals never truncate** a command or path. Wrap it, never ellipsize it.
- **The credential (`ozp_…`) is never displayed.** It lives in secure storage only.

---

## Navigation model
- **Bottom tab bar** (56 px plus a 20 px home-indicator inset, surface background, 1 px top line): **Home · Chat · Approvals · Events · More**. Icons are Fluent 24 Regular. Active tab is brand-text colour, weight 600; inactive is muted. Labels are 12 px.
- **Approvals badge:** a red pill (`danger`, 18 px tall, min 18 px wide, 11 px bold white, 2 px surface ring), placed top-right of the icon and showing the pending count. Hidden at 0.
- **More** holds Music, Routines, Rooms, Knowledge, Settings, plus a dashed note: "The design studio lives on your computer. Designs bots send you show here as cards." At the bottom is a "this phone" row that links to Settings › Phone.
- Pushed screens use a stack with a 44×44 back chevron at top left. **The tab bar hides** on: chat thread, room, approval detail, routine editor, event editor. Those screens own the bottom edge (composer or decision bar). Editors use a ✕ instead of a back chevron.
- Tab → owning screens: Home; Chat (thread, room); Approvals (detail); Events (event, event edit); More (routines, routine edit, music, knowledge, settings, settings panel).

## Global overlays and strips
1. **Working strip** (open question 2). Shown above the tab bar whenever ZenBot is streaming a reply and you're elsewhere, or a routine is running. Brand-tint background, radius 8, 8 px side margin, a 14 px spinner ring, "**ZenBot is replying** · Tap to follow along" or "**Weekly events digest is running** · Started just now". Tapping it returns to the source.
2. **New-approval banner.** No push exists, so the app polls `GET /approvals` every few seconds while open. On a new id it drops a card at top 48 px (8 px side insets, radius 12, surface, border, shadow `0 8px 24px rgba(0,0,0,.18)`) with a warning shield, "New approval", "{Bot} {what}", a primary **Review** button and a ✕ to dismiss. It also bumps the tab badge.
3. **Toast.** Bottom 96 px, 16 px insets, `#242424` (dark mode `#3d3d3d`), white 14 px, radius 8, auto-hides after 2.6 s. Example: "Routine saved."
4. **Confirmation sheet** for every destructive action. It's a bottom sheet, radius 16 at the top, over a scrim. Title 20/600, body 15 muted, a full-width **danger** button (`#c50f1f`, white) and Cancel. Non-destructive confirmations (archive a room) use a brand button instead. Used for: revoke a phone, sign out all phones, sign out of this phone, forget a memory, delete a routine, delete an event, archive a room.
5. **Picker sheet** (choosing a model or voice). A bottom sheet with a list of 52 px rows; the current value gets a brand checkmark.
6. **Offline bar** (cached content). A warning-tint strip under the status bar: unplugged icon, "**Can't reach ZenBot**" / "Showing what loaded at 8:42 AM. It may not be current." and a **Retry** button. The Home connection pill changes from green "sam-desktop" to amber "Not current".

---

## Screens

### First run
- **Welcome.** The ensō is 80 px on an 88 px plate. Eyebrow "OPENZENBOT" (12/600, letter-spacing .12em, brand text). H1 "ZenBot, away from your desk." (30/600). Body: "Approve what your bots ask, talk to ZenBot and check your day. This phone reaches your computer over your Tailscale network. Nothing is open to the internet." Then three numbered steps (mono 01/02/03, separated by lines):
  - On your computer, open **Settings > Phone**.
  - Turn on **Reach ZenBot from your phone**, then press **Make a pairing code**.
  - Scan the code with this phone.

  Primary button (48 px tall) "Scan pairing code" with a QR icon. Footnote: "Tailscale must be on on this phone. Set it up in the Tailscale app."
- **Scan.** A full-bleed black camera view with a 260 px viewfinder that has four white 3 px corner brackets. Text: "Point at the code on your computer" / "It's in Settings > Phone. A code works for 10 minutes." Link: "Type the code instead". Parse `openzenbot-pair:v1?host=…&code=…`.
- **Camera refused.** Camera-off icon in a 72 px circle. "Camera access is off" / "To scan the pairing code, allow the camera for OpenZenBot in your phone's settings. Or type the code shown under the QR on your computer." Buttons: Open phone settings (primary), Type the code instead.
- **Name this phone.** "Your computer lists paired phones by this name." A host card (lock icon, "Pairing with sam-desktop", host in mono). A Name input (48 px, 2 px brand bottom border), default "My Pixel" or the device model, with a "n / 60" counter and a hard 60-character cap. In manual mode it also shows "Computer address" and "Pairing code" inputs (mono). The **Pair** button turns into "Pairing…" while waiting. It sends `POST /phones/pair {code,name}`.
- **Pairing errors.** A danger-tint box with the **exact sentence** from brief §3 (401, 422 ×2, 409 ×2). For the 401 it adds "After 5 wrong tries a code stops working." and a "Scan a new code" button. An empty name maps to "Send a pairing code and a name."
- **Paired.** A green check in a 72 px circle, "Paired", "{name} can now reach ZenBot on sam-desktop. The phone stays signed in. If it goes 90 days unused, you'll pair it again." Then a **Continue** button that goes to Starting.

### System states
- **ZenBot starting.** The ensō spins slowly (6 s per turn, linear) on a 120 px plate. "ZenBot is starting" / "It's warming up its memory. This can take a minute." A 220 px, 4 px progress bar labelled "Memory 64%", fed by `GET /warmup`.
- **Can't reach ZenBot (nothing cached).** An amber icon circle, then "This phone can't get to sam-desktop right now. Check these two things:":
  - Your computer is on and awake, and ZenBot is running.
  - Tailscale is on on this phone.

  Then "Trying again every 30 seconds." and two buttons: Try again, Open Tailscale. This is common, so it's presented calmly, not as an error. With cached content, use the offline bar instead and keep the content visible.
- **Signed out.** Triggered **only** by a 401 whose body is exactly `{"detail":"Sign in required."}`. Clear the credential first. Copy: "This phone is signed out" / "Its sign-in was revoked on your computer, or it went 90 days unused. Pair it again to keep going. Nothing on your computer was changed." Button: **Pair again**, which goes to Welcome. Other 401s are ordinary errors.

### Home (Today)
Stacked top to bottom, 16 px side padding, 24 px between sections. Section labels are 13/600, letter-spacing .08em, muted, uppercase.
1. **Header.** A 40 px ensō plate, "Today" (28/600), "Monday, 30 November" (14 muted), and a connection pill on the right (green dot plus host, success tint, radius 14).
2. **Waiting on you** (only when approvals are pending). One warning card (warning tint, 1 px warning border, radius 8, 16 px padding): "A task is stopped until you decide" plus "+N more", then "**EventScout** wants to run a command that writes outside its folders." at 17 px, then "{task} · {ago}" and "Review ›". The label row has an "All approvals" link. When nothing is pending: a surface row with a green shield and "Nothing waiting. You're in control."
3. **Running.** A card for each active session or routine: clock icon, name, "EventScout · step 4 of 6", and a 3 px progress line along the bottom.
4. **Today.** The weather line on the right of the label ("8°C, light rain after 3 PM", from `/morning/forecast`). An agenda card with rows: time (48 px column, 600, tabular numbers) | title / place. Footer link: "Open calendar".
5. **New for you.** Two equal tiles: "4 records for the week" (Music · Fri) and "12 events picked for you" (Events · Sat).
6. **Ask ZenBot.** A 52 px pill-shaped fake input with a round brand send button. Opens the ZenBot thread.

### Approvals: list
"Approvals" (28/600) / "Bots stop and ask before anything risky. The task waits for you." Pending cards have a **3 px warning inset stripe on the left**, a 40 px initial tile, "{Bot}  {ago}", the kind (16/600, e.g. "Run a command") and "In {task}". Below that, a "Decided today" list with Approved (success tint) and Rejected (danger tint) pills. Footer: a green dot and "Checked a moment ago". **Empty state:** a green shield in a 72 px circle, "Nothing is waiting" / "When a bot wants to do something risky, it stops and asks here. While the app is open, it checks every few seconds."

### Approval: detail (the most important screen)
- A sticky header with back and "Request 1 of 2".
- Bot identity (40 px tile, name 17/600, "{task} · {ago}"), then the headline "**{Bot} wants to …**" at 24/600.
- "In its words": the bot's reason in a surface box (plain text).
- "{Command | Path | Instructions for Claude Code}" with "Shown in full" on the right. A **code block**: Cascadia Mono / Consolas 13.5 px, line-height 1.55, `white-space: pre-wrap; word-break: break-all`, `code` background, 1 px border, radius 8, 14 px padding, selectable. **Never truncate it.**
- A metadata card with Tool (mono, e.g. `shell.run`) and the working folder ("Runs in" / "Folder", mono, wrapping).
- **Decision bar** (fixed at the bottom, surface background, top line):
  - **Reject**: outline, danger-coloured text, 56 px tall, flex 1. One tap sends `POST /approvals/{id}/decide {approved:false}`.
  - **Hold to approve**: filled `#107c10`, white, 56 px tall, flex 1.5. Hold for **900 ms**. A lighter fill (`rgba(255,255,255,.28)`) sweeps left to right, and the label changes to "Keep holding…". Releasing early snaps the fill back (180 ms). It completes at 100% and sends `{approved:true}`. Use haptics on start and on completion. Pointer-cancel, leave and context-menu all abort.
  - Under it: "Approving lets the task run this exactly as shown."
- **After the decision**, the bar becomes a result: success tint "Approved. {Bot}'s task is running again." or danger tint "Rejected. {Bot}'s task did not run it." Then Done, plus **Next request** if more are pending.

### Chat: list
"Chat" plus a compose button (44 px circle). ZenBot is pinned in a card at the top (ensō avatar, last line clamped to 2 lines). A **Bots** list: 40 px initial tile, name, time, last line (ellipsized; a bot waiting on an approval shows "Waiting on your approval." in warning colour, 600). A **Rooms** list: "Holiday planning · ZenBot, EventScout, Copywriter".

### Chat: thread (ZenBot is the default)
- Header: back, 32 px ensō, "ZenBot", and a subtitle of "Main assistant" or "Replying…". A **New topic** pill sends `new_topic: true` on the next `/orchestrate` call.
- Message types (`ZenPhone.dc.html` → `SEED()`):
  - **Your message:** right-aligned, max 82%, brand fill, white, radius 18/18/4/18, 15 px. Attachment chips sit above it.
  - **Bot reply:** no bubble, full-width text at 15 px. Markdown is rendered safely, with links shown in full (brand colour, underlined, 13 px, wrapping). Under a finished reply: Read aloud (`POST /speech`) and Copy icon buttons (36 px).
  - **Tool steps** (from `tool_start` / `tool_call`): one collapsed row (subtle background, 13 px, wrench icon): "3 steps · read your calendar, searched local events, …" with a chevron. While live it shows "{current step}…". Expanded, each step has a check (or a spinner ring for the running one), a label, and the tool call in 12 px mono.
  - **Streaming:** text grows word by word with a 8×16 brand block caret. The composer's send button turns into **Stop** (`POST /sessions/{id}/stop`). A stopped reply shows "Stopped." plus a **Retry** pill (`/retry`).
  - **Question form:** a card with the question, then radio rows (48 px, a 20 px ring that becomes a 6 px brand border when selected), then "Send answer" (sends `answers_to`). Once answered: "You answered: …".
  - **Picture:** a 240×160 striped placeholder that fills in after the text loads (the phone fetches images with the Bearer header).
  - **Page a bot made (HTML):** a file card only, with a code icon and "A page {bot} made. Pages stay closed on the phone. Open it on your computer." **Never render it.**
  - **Design attachment** (open question 4): a still-preview card (260 px wide, 130 px preview) with "Design by {bot}. Edit it on your computer."
  - **Routing note:** a centred divider line, "ZenBot handed the export to EventScout".
  - **Approval request in chat:** a warning card "Waiting on your approval · {bot} {what} · Review", which opens the detail. Once decided it becomes a muted line "Approved: EventScout · Run a command".
- **Composer** (bottom, no tab bar): a 44 px attach circle, an auto-growing textarea (pill, min 44, max 120 px, 16 px text so iOS doesn't zoom), and a 44 px send circle (brand when there's content, subtle when empty) or Stop. Pending attachments show as chips above it, with "Clear".
- **Attach sheet:** Photo library, Take a photo, Document. Limits note: "Up to 4 pictures and 10 files a message. Documents: .csv .docx .epub .json .md .pdf .pptx .txt .xlsx". Upload with `POST /uploads`.

### Room
Header: "Holiday planning" / "Room · ZenBot, EventScout, Copywriter", plus an Archive icon (with confirmation). Posts are a flat thread: a 32 px initial tile, name (14/600), time, and text. There are no bubbles, because several bots post here. Composer: "Post to the room" input and a **Post** pill. Routes: `GET /rooms/{id}/turn`, `POST /rooms/{id}/posts`.

### Routines
"Routines" / "Pair a bot with a skill. Set a schedule. Keep the work moving." A "+ New routine" primary button in the header. Each routine card:
- Name (16/600) plus a "Managed by music" brand-tint pill.
- Schedule sentence (15 px).
- "Bot · Skill", "Next: …", "Last: …" (13 muted).
- A footer row: 40×22 switch with "Enabled", and an outline "▶ Run now" button that turns into "Running…" (brand) while it runs.

Below the cards, a Run history row with a green "done" pill.

### Routine editor
✕ close, "New routine" or "Edit routine". Fields:
- Name input.
- Bot chips (horizontal scroll).
- Skill row (chevron).
- **Schedule:** a 3-way segmented control (Weekly / Daily / Every N min) on a subtle track. The selected segment is surface-coloured with a shadow.
  - Weekly: 7 equal day chips (`repeat(7, minmax(0,1fr))`).
  - Weekly and Daily: a time row (native time input, 17/600).
  - Every N min: "Every **30** minutes" with − / + steppers (step 5, range 5–720).
- A live sentence under the schedule: "Every Thursday at 9:00 AM. Next run: Thu, Dec 3, 9:00 AM".

Then Save routine (primary) and Delete routine (outline, danger text, with confirmation).

### Music
Eyebrow "YOUR MUSIC LIBRARIAN", "Music", then underline tabs **This week | Sonos**. The tabs are 44 px tall; the active one is 600 weight with a 3 px brand-text underline.
- **This week:** "Week of Nov 28" plus the subtitle and next digest time. Focus tags (13 px, radius 4, scroll horizontally). Album cards:
  - A 96 px cover placeholder, artist (13 muted), title (19/600), year · genre, and a tag.
  - The blurb (15 px).
  - A "Start with these" box with mono track numbers.
  - An actions row: ▶ **Play** (brand pill, 36 px), a **Want it** toggle chip, and on the right 👍 / 👎 reaction toggles (40×36, brand tint when active).
- **Sonos:** room chips. A now-playing card: 72 px cover, room, title, artist; previous / play-pause (64 px brand circle) / next; a volume slider with its value. A Favourites list with a play icon on each row. Routes: `/sonos/*`.

### Events
"Events" plus a + button. Underline tabs: **My calendar | For you | All events**.
- **My calendar:** Agenda / Day chips, and "Synced with Google" on the right.
  - **Agenda:** groups by day ("Today · Mon 30 Nov"). Rows have a start/end time column, a 3 px brand bar, and title / place.
  - **Day:** a 7-day strip (the selected day is a brand fill with white text), then a timeline from 8 AM to 8 PM at 52 px per hour. Event blocks have brand tint, a 3 px brand left border and radius 4, are at least 44 px tall, and show the title plus an ellipsized time and place. A 2 px danger "now" line; "Nothing on this day." when empty.
- **For you:** "Your recommendations / Picked Sat, Nov 28, 2026" and a "Find events now" button. Cards: a 150 px image placeholder ("loads after text"), title (17/600), date (brand, 600), venue, "**Why:** …", then Eventbrite (outline, open icon) and **Add to calendar**, which turns into a green "✓ Added".
- **All events:** a search box ("Name, venue or city"), category chips, "734 events · Read 12 hours ago", and rows of date · time / title (600) / venue · category. Empty: "No events match. Try fewer words or another category."
- **Event detail:** an Edit button in the header, title (26/600), a card with time / place / Google sync status, and Delete event (with confirmation).
- **Event editor:** Title, Date, Starts / Ends (2 columns), Place, "Also add to Google Calendar" switch, and Save in the header.

### Knowledge
"Knowledge" / "What ZenBot remembers about you. Forget anything you'd rather it didn't keep." A search box. Grouped lists (About you, Preferences, People). Each row has the memory (15 px), its source line (12 muted) and a **Forget** text button in danger colour, which opens a confirmation ("…ZenBot will stop using it. This cannot be undone."). Calls `DELETE /memory/{id}`.

### Settings
Eyebrow "YOUR OPENZENBOT WORKSPACE", "Settings" / "Changes here apply to your computer, the same as on the desktop." A search box ("A setting, a key, a program…") filters the list live. The list has 14 panels, each with a 36 px brand-tint icon tile, title (15/600) and a one-line description (`PANELS` in the script). A panel screen shows its title and description, an optional brand-tint info note, then rows of three kinds:
- **Toggle:** a 40×22 switch. On: brand fill with a white knob. Off: a muted outline with a muted knob. 180 ms.
- **Pick:** label plus current value in brand colour, with a chevron. Opens the picker sheet; after picking, a toast says "Saved. Your bots use X from the next task."
- **Value:** read-only. Paths are in 13 px mono and wrap.

Which panels are fully editable on the phone (open question 3):
- **Editable:** Phone, Models (Bots default, Summaries, Decider), Calendar, Tracing, Memory, Notifications, Speakers.
- **Read-only with "Change these on your computer"** (they need a file picker): Allowed Folders, Programs.
- **Read-only list:** MCP servers ("Servers come from mcp.json on your computer."), Skills, Ledger, Connected apps, About.
- **Notifications** note: "Push notifications are not available yet. While the app is open, it checks for new approvals every few seconds and shows a banner."

**Phone panel:**
- A status card: green dot, "Reach ZenBot from your phone: on", and "Turning this off disconnects every phone, this one too, so it changes only on your computer." (shown **read-only** on purpose).
- "PAIRED PHONES", from `GET /phones`. Each row has the name, a "This phone" pill when `you:true`, "Paired … · Last seen …" and "Expires … if unused". A danger **Revoke** text button on every other phone sends `DELETE /phones/{id}`.
- "Sign out of this phone" (outline) sends `DELETE /phones/{own id}`. Its 401 answer counts as success, then show Signed out.
- "Sign out all phones" (outline, danger text) sends `POST /phones/revoke-all`, then Signed out.
- Footnote: "At most 10 phones. To add one, make a pairing code on your computer."

---

## Interactions and behaviour
- Motion is 180 ms everywhere (switches, hold-fill snap-back, width transitions). Use the platform's default push/pop and bottom-sheet animations.
- Hit targets are at least 44 px. Primary and full-width buttons are 48 px (56 px for the approval bar).
- **Polling:** `GET /approvals` every ~3–5 s while the app is in the foreground (same as the desktop). Stop when it goes to the background. On a new id: banner, badge, Home card.
- **Streaming:** read `GET /sessions/{id}/events` as SSE with `fetch` (it needs the auth header). Kinds: `turn` → append text, `tool_start` / `tool_call` → steps, `approval_request` → in-chat approval card plus badge, `scope_change` → a confirm/reject prompt (`/scope/confirm`, `/scope/reject`), `error` → inline error, and `end` → reload the conversation.
- **Network failure:** show the unreachable state (offline bar if anything is cached, otherwise the full screen). Retry every 30 s, and immediately on app foreground or network change.
- **Signed out:** detect it in one place, in the HTTP client.
- Pictures and files: fetch with the Bearer header and show a striped placeholder until loaded.

## State (suggested)
- `auth`: host, phoneId, credential (secure store only).
- `connection`: `online | unreachable | signedOut | starting(warm%)`, plus `lastLoadedAt`.
- `approvals`: pending[], decided{} (session-local), and the current id. `hold` progress is UI-only.
- `sessions`: active streams (these feed the working strip).
- Per-feature caches (conversations, rooms, routines, calendar, digests, memory, settings), kept so content can be shown while offline.
- The prototype's `Component` class shows the transitions: `go` / `goBack` / `tab` for navigation, `holdStart` / `holdEnd` / `decide` for approvals, `stream` / `stop` / `retry` for chat, and `confirmOk` for the destructive actions.

## Design tokens

| Token | Light | Dark (proposed) |
|---|---|---|
| canvas | `#f5f5f5` | `#141414` |
| surface | `#ffffff` | `#1f1f1f` |
| surface-subtle | `#fafafa` | `#262626` |
| ink | `#242424` | `#f0f0f0` |
| muted | `#525252` | `#adadad` |
| brand fill (buttons) | `#0f6cbd` | `#115ea3` |
| brand text / links / active | `#0f6cbd` | `#479ef5` |
| brand tint | `#ebf3fc` | `#0e2a45` |
| border | `#d1d1d1` | `#424242` |
| line (dividers) | `#e5e5e5` | `#2e2e2e` |
| success text | `#0e6027` | `#54b054` |
| success tint | `#f1faf1` | `#0d2a12` |
| approve fill | `#107c10` | `#107c10` |
| warning text | `#835b00` | `#f2c661` |
| warning tint | `#fff8e6` | `#33270a` |
| danger text | `#b10e1c` | `#e37d86` |
| danger fill | `#c50f1f` | `#c50f1f` |
| danger tint | `#fdf3f4` | `#3b1215` |
| code block bg | `#f3f3f3` | `#0a0a0a` |
| ensō plate | transparent | `#ececec` |
| scrim | `rgba(0,0,0,.4)` | `rgba(0,0,0,.6)` |
| toast | `#242424` | `#3d3d3d` |

Text on brand, approve and danger fills is always `#ffffff`. In dark mode the ensō sits on a light plate because its ink is near-black.

- **Spacing:** 4, 8, 12, 16, 24, 32, 48, 64. Screen side padding is 16 (24 on first-run and system screens).
- **Radius:** cards 8; buttons 6; chips and pills 18 (full); sheets 16 (top corners); banner 12; tags 4.
- **Type:** Segoe UI on Windows; the system UI font elsewhere (SF Pro / Roboto). Mono is Cascadia Mono, Consolas, then ui-monospace.
  - Large title 28/600 (welcome 30, detail headlines 24–26).
  - Section heading 20/600; card title 16–17/600.
  - Body 15–16; small 14; meta 13; tiny 12.
  - Eyebrow 12/600 with .12em letter-spacing; section label 13/600 with .08em, uppercase.
- **Shadows:** banner `0 8px 24px rgba(0,0,0,.18)`; toast `0 6px 20px rgba(0,0,0,.25)`; otherwise flat with 1 px lines (Fluent).

## Assets
- `design/assets/enso.png`: the ensō brand mark (app icon and in-app avatar). `reference/zenbot-logo.png` is the full wordmark. The supplied `zenbot-enso.svg` had no embedded image data, so ask the owner for a real vector before making the app icon.
- **Icons:** Fluent System Icons, 24 px Regular (Filled for play, pause, send, stop, previous, next). Use the official package (`@fluentui/react-native-icons` or the SVGs from `@fluentui/svg-icons`). Names used: home, chat, shield_checkmark, calendar_ltr, more_horizontal, chevron_left/right/down, add, search, send, stop, attach, speaker_2, copy, wrench, checkmark, checkmark_circle, dismiss, dismiss_circle, clock, music_note_2, people_community, brain_circuit, settings, phone, lock_closed, camera, camera_off, qr_code, plug_disconnected, plug_connected, arrow_clockwise, document, image, code, design_ideas, play, pause, previous, next, thumb_like, thumb_dislike, location, cloud, info, folder, sparkle, pulse, database, apps, alert, receipt, compose, open, archive, weather_rain, speaker_1, window_dev_tools.
- Album covers and event images are placeholders. The real ones come from the harness, fetched with the Bearer header.

## Files
- `design/OpenZenBot Mobile.dc.html`: the overview canvas, with decision notes, dark tokens, the future push idea, 2 live prototypes and a gallery of 27 states (ids 1a–1ac).
- `design/ZenPhone.dc.html`: the phone app prototype (all screens, mock data, logic). Its props are `theme` (light|dark), `start` (any state id listed in its `data-props`) and `live` (enables the warm-up animation and the simulated incoming approval).
- `design/support.js`: the runtime the HTML prototypes need to open. It isn't part of the design.
- `reference/original-brief.md`: the product and API brief (routes, security rules, exact sentences).
- `screenshots/`: 2× PNGs of the screens, named by canvas id (for example `1c-approval-detail.png`), plus `00-overview-notes.png`. Use them as a quick visual reference. For interaction, the HTML is the source of truth.

## Out of scope
The design studio, setting up Tailscale, and anything that needs the computer's file system directly. The future push design is sketched on the canvas and marked **not buildable yet**.
