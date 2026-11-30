# OpenZenBot mobile companion: design handoff

Written 2026-11-30 for Claude Design. It covers what to design, what the phone can reach, the rules the design must keep, and the desktop look to carry over. Reference images are in `reference/` next to this file.

## 1. What OpenZenBot is

OpenZenBot is a personal AI workspace that runs on the owner's own computer (Windows or Linux). A local server, the **harness**, runs everything:

- **Bots:** named assistants, each with its own role, model, skills and tools. **ZenBot** is the main assistant; it answers directly or hands a message to the right bot, or to a **room** where several bots work together.
- **Conversations:** one-to-one chats with a bot, with pictures, documents, question forms and replies read aloud.
- **Routines:** scheduled tasks (weekly, daily, every N minutes).
- **Approvals:** when a bot wants to do something risky (run a command that writes outside its folders, delegate to a coding agent, and so on) it stops and asks. The task waits until the owner approves or rejects it.
- **Music:** album suggestions from the owner's Discogs collection, and Sonos speaker control.
- **Events:** a built-in calendar (optionally synced with Google), and recommended local events.
- **Knowledge:** what the bots remember about the owner.
- **Settings:** models and keys, tools, skills, folders, notifications, speakers, connected apps, the phone.

The desktop app is an Electron window. Its screenshots are in `reference/`.

## 2. What the phone app is for

The owner wants to use ZenBot away from the computer. The owner decided:

- **The phone does everything the desktop does except the design studio**, which needs a big screen.
- **The phone has the same rights as the desktop**, Settings that control the computer included. A paired phone can approve a bot's risky actions, change models, revoke other phones, and so on.
- The phone reaches the computer over the owner's **Tailscale** network (a private network between the owner's devices). Nothing is exposed to the internet.

What already exists is the computer's side only: the switch that makes the harness reachable, pairing, the paired-phones list, and the harness accepting a phone's credential. **The phone app itself is not built, and this design is its first step.**

The most likely moments of use, most important first:

1. **An approval is waiting.** A task is stopped until the owner decides. The owner reads what the bot wants to do and approves or rejects it.
2. **Asking ZenBot something**, or following up on a conversation, and watching the reply arrive.
3. Glancing at today: calendar, digests, what is running.
4. Checking a routine's result, a music digest or recommended events.
5. Settings changes, now and then.

## 3. How the phone connects (the design must cover this flow)

### Pairing (first run)

1. On the computer, the owner opens **Settings > Phone**, turns on **Reach ZenBot from your phone**, and presses **Make a pairing code**. A QR code appears, valid 10 minutes.
2. The phone scans it. The QR holds the text `openzenbot-pair:v1?host=<machine>.<tailnet>.ts.net&code=<code>`.
3. The phone asks for a name for itself (1 to 60 characters, for example "My Pixel") and sends `POST https://<host>/phones/pair` with `{"code": "...", "name": "..."}`.
4. The answer is `{"id", "name", "credential"}`. The credential is long-lived and starts with `ozp_`. The app keeps it in the phone's secure storage (Keychain or Keystore) and sends it on every request as `Authorization: Bearer <credential>`. It is never shown to the owner.

Pairing can fail with these exact sentences, which the design should show as given:

| When | Status | Sentence |
| --- | --- | --- |
| Wrong, expired or used code | 401 | "That pairing code is not valid. Make a new one in Settings." |
| The switch on the computer is off | 401 | "That pairing code is not valid. Make a new one in Settings." (not told apart, on purpose) |
| Missing code or name | 422 | "Send a pairing code and a name." |
| Bad name | 422 | "A phone's name must be 1 to 60 characters." |
| Already 10 phones | 409 | "At most 10 phones. Revoke one first." |
| The phone list on the computer is damaged | 409 | "The list of paired phones could not be read. No phone can sign in until it is fixed." |

After 5 wrong tries the code is void and the owner must make a new one on the computer.

### Staying connected

- **Unreachable:** if the computer is off or asleep, ZenBot isn't running, or the phone's Tailscale app is off, requests fail at the network level. Show a calm "Can't reach ZenBot" state with what to check (the computer is on and ZenBot running; Tailscale is on on this phone) and a retry. It is common, not an error. Keep the last loaded content visible and marked as not current.
- **Signed out:** any `401` with exactly `{"detail": "Sign in required."}` means this phone's credential no longer works: it was revoked, or it went **90 days unused** and expired. The app clears the credential and shows a signed-out screen that leads back to pairing. Other 401s (an outside service refusing a saved key, for example) are ordinary errors.
- **Sign out of this phone:** `GET /phones` marks this phone with `"you": true`. Signing out is `DELETE /phones/{its id}`. That request itself answers 401, which counts as success.
- The computer can revoke this phone at any moment; anything it has open stops at once.

### What the computer shows (for reference)

Settings > Phone on the desktop shows the switch and its state sentence, a fix when something is wrong, the QR, and the paired phones, each with Revoke, plus "Sign out all phones". The phone app could show the same paired-phones list under its own Settings.

## 4. What to design

Design for phones first (about 360 to 430 px wide, portrait). Tablet is a stretch goal.

**Screens and states (minimum):**

1. **First run:** welcome, scan the QR (camera permission asked and refused), name the phone, pairing errors, success.
2. **Home / Today:** the desktop Overview's content for a small screen: what's waiting (approvals first), what's running, today's calendar, new digests.
3. **Approvals:** a list and a detail. The detail shows which bot, which tool, and what it wants to do (often a shell command or a file path, shown monospaced and complete), with Approve and Reject. This is the most important screen: make it unmistakable, hard to tap by accident, and fast.
4. **Conversations:** a list of bots and their conversations; a chat with streaming replies, tool steps shown compactly, attachments (pictures, documents), question forms, Stop / Retry, and the composer with attach. ZenBot is the default chat.
5. **Rooms:** a read-and-post view of a room (several bots in one thread).
6. **Routines:** a list, each routine's next run and last result, run now, pause; creating and editing a routine (schedule picker).
7. **Music:** digests (album cards with "want" and reactions), and the Sonos panel (rooms, play a favourite, play/pause, volume).
8. **Events:** a calendar (day and agenda views are enough on a phone), event detail and add/edit, Your Recommendations, All Events.
9. **Knowledge:** what ZenBot remembers, with Forget.
10. **Settings:** a home with search (the desktop has one; see `reference/settings.png`) and the panels: Models, MCP servers, Skills, Programs, Allowed Folders, Calendar, Tracing, Ledger, Memory, Notifications, Connected apps, Speakers, Phone, About. Many panels are dense. A list-then-detail pattern is fine, and some deep editing can stay basic.
11. **System states:** can't reach ZenBot, signed out, ZenBot starting up (the harness warms its memory, which can take a minute), offline-with-cached-content, empty states, long waits.

**Navigation (a starting point, change it if you have a better idea):** the desktop's left bar is Overview; Bots (Conversations, Design, Routines, Approvals, and AgentMail when set up); Music (Sonos when on); Events; Knowledge; and Settings at the bottom. On the phone, a bottom tab bar of Home, Chat, Approvals (with a waiting count), Events and More (Music, Routines, Knowledge, Rooms, Settings) fits the uses above. **Design is left out** (see section 6).

**Deliverables wanted:** the navigation model, the key screens above in light and dark, the components (cards, list rows, the approval sheet, the chat bubble and tool step, the composer, badges, empty and error states), and a short note on the decisions.

## 5. Rules the design must keep

These come from how the harness is built. Some are security rules.

- **Text from the harness, from bots and from outside services is plain text.** Show it as text. Bot replies are Markdown, which the app renders safely: no raw HTML, no remote images loaded by the Markdown itself, links shown with their real address.
- **A page a bot made (an HTML attachment) is closed by default.** The desktop opens it in a sandboxed viewer only when the owner asks. On the phone, show such attachments as a file card ("Open on your computer", or a sandboxed view with nothing loaded from the network).
- **Approvals show the whole request.** Never truncate a command or path so that part of it is hidden; it can wrap or scroll. The owner must see what will actually run.
- **Fixed sentences stay as written.** The harness's own sentences (errors, states) are written plainly and are often matched exactly by code. Show them verbatim; don't rephrase them in the design.
- **The credential is never displayed** and never leaves secure storage except in the Authorization header.
- **Same rights, so same care.** Destructive actions (revoke a phone, sign out all phones, forget a memory, delete a routine) get a confirmation.
- **No push notifications exist today.** The harness has no push channel. The app learns about new approvals only while it's open (polling `GET /approvals` every few seconds, as the desktop does). Design the approvals badge and an in-app banner. A push design is welcome as a future idea, but mark it as not buildable yet.

## 6. Out of scope

- **The design studio** (the Design page, the docked design pane, Edit / Tweaks / Compare / Export). If a design appears as an attachment in a chat, show it as a card that can't be edited on the phone, perhaps with a still preview.
- **Setting up Tailscale itself.** The phone app can point the owner to the Tailscale app, but doesn't manage it.
- **Anything that needs the computer's file system directly.** Choosing a folder for Allowed Folders, or a program's path, can show the current value and say "Change this on your computer" if a picker is awkward.

## 7. The desktop look to carry over

The desktop uses Microsoft's **Fluent UI v9** (React), **Fluent System Icons** (24 px Regular), and Segoe UI. The tokens in `src/gui/styles.css`:

| Token | Value |
| --- | --- |
| canvas (page background) | `#f5f5f5` |
| surface (cards) | `#ffffff` |
| sidebar | `#ebebeb` |
| ink (text) | `#242424` |
| muted (secondary text) | `#525252` |
| brand | `#0f6cbd` (hover `#115ea3`) |
| border | `#d1d1d1` |
| line (dividers) | `#e5e5e5` |
| success | `#0e6027` |
| warning | `#835b00` |
| spacing | 4, 8, 12, 16, 24, 32, 48, 64 px |
| radius | 8 px (small 4 px) |
| motion | 180 ms |
| type | body 16, small 14, tiny 12, h1 32, h2 20, h3 16 (Segoe UI, system-ui) |

The desktop has **no dark theme yet**. The phone should have one; propose its tokens. The brand mark is the ensō (a brush-drawn circle): `reference/zenbot-enso.svg`, `zenbot-enso-icon.png`, `zenbot-logo.png`. The tone is calm and plain: short, literal sentences, no exclamation marks, no jargon.

Reference screenshots: `overview.png`, `routines.png`, `settings.png`, `events-recommendations.png`, `events-all.png`, `music-suggestions.png`, `music-taste-map.png`.

## 8. What the phone can call (for the screens' data)

Every route below needs the phone's Bearer credential. The base address is `https://<machine>.<tailnet>.ts.net/`. JSON in, JSON out; every POST takes a JSON body (`{}` where it needs nothing).

**Home and status**
- `GET /health`: with the credential, the harness's state (bots, sessions, warm-up).
- `GET /warmup`: memory warm-up progress (the "starting" state).
- `GET /morning/agenda`, `GET /morning/forecast`: today's commitments and the weather.

**Bots, conversations, chat**
- `GET /bots`; `GET /bots/{id}/conversations`; `POST /bots/{id}/conversations` (new); `GET /conversations/{id}`.
- Send to ZenBot: `POST /orchestrate {text, new_topic}`. The answer says whether ZenBot answered, routed to a room, or opened a bot.
- Send to a bot: `POST /bots/{id}/tasks {task, conversation_id?, uploads?, answers_to?}`. The answer has a session id.
- Follow a reply: `GET /sessions/{id}/events`, a server-sent stream (read with fetch, since it needs the header). Each event is `{id, ts, kind, bot_id, session_id, data}`. The kinds that matter for the chat are `turn` (the model's text), `tool_start` and `tool_call` (tool steps), `approval_request` (the task is waiting on an approval), `scope_change`, `error`, and a final `{"kind": "end", "state"}` after which the conversation is read again.
- `POST /sessions/{id}/stop`, `/retry`, `/resume`; `/scope/confirm`, `/scope/reject` (the "this looks like a different task" check).
- Attach: `POST /uploads {name, data (base64)}` → `{id, name, kind, size}`. Pictures (PNG, JPEG, WebP, GIF87a, at most 4 a message) and documents (`.csv .docx .epub .json .md .pdf .pptx .txt .xlsx`), at most 10 files a message.
- Read aloud: `POST /speech {text}` answers framed audio pieces (one WAV after another).

**Rooms**: `GET /rooms`, `GET /rooms/{id}/turn`, `POST /rooms/{id}/posts {text}`, `PUT /rooms/{id}/archived`.

**Approvals**: `GET /approvals`; `POST /approvals/{id}/decide {approved: true|false}`.

**Routines**: `GET /routines`, `POST /routines`, `PUT /routines/{id}`, `DELETE /routines/{id}`, `POST /routines/{id}/run`.

**Music**: `GET /music/status`, `/music/digests`, `/music/digests/{id}`, card want and reaction routes; Sonos `GET /sonos/rooms`, `/sonos/favorites`, `POST /sonos/play`, `/sonos/control`, `/sonos/volume`.

**Events**: `GET /calendar/events?start&end` (day keys), `POST /calendar/events`, `PUT` and `DELETE /calendar/events/{id}`; `GET /discover/digests`, `GET /discover/events`, `GET /discover/events/{id}`, `POST /discover/cards/{id}/add`, `/discover/events/{id}/add`.

**Knowledge**: `GET /memory`, `DELETE /memory/{id}`, `GET /profile`.

**Phones**: `GET /phones` (`phones: [{id, name, paired_at, last_seen_at, expires_at, you}]`), `DELETE /phones/{id}`, `POST /phones/revoke-all {}`.

**Settings**: `GET /settings`, `GET` and `PUT /settings/models`, `/settings/providers`, `/settings/tools`, `/skills`, `/mcps`, `/settings/folders`, and each feature's own `/<feature>/status` and `/<feature>/settings`.

**Pictures and files:** on the desktop, pictures load by signed address. The phone can't sign addresses (the signing key comes from the desktop's own token), so the app fetches pictures and files with the Bearer header and shows them from memory. Design for pictures that load a moment after the text, with a placeholder.

## 9. Open questions for the design

1. Is a bottom tab bar right, or a home with big entry points?
2. How should a long-running task show while the owner moves around the app (a persistent "working" strip?)
3. Which Settings panels deserve a full mobile design, and which can be simple read-only lists with "Change this on your computer"?
4. What does the phone show for a design attachment: a still preview, or just a card?
5. A future push design: what would an approval notification say, and could it allow approving from the lock screen? (Approving from the lock screen gives the same rights as the desktop, so it probably needs the phone's own unlock.)

## 10. Where the facts come from

`AGENTS.md` (the sections "Reaching ZenBot from a phone", "Signing in to the harness API" and each feature's own section) is the full description of the harness. The desktop GUI is `src/gui/` (start at `app.jsx`), its tokens in `src/gui/styles.css`, and the phone's pairing code in `src/gui/phone.js` and `src/harness/phones.py`.
