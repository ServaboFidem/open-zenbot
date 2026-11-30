// The design pane's pure half. The framed design is made by a bot and is untrusted: acceptPick is the
// trust boundary, and a pick it lets through only ever becomes a chip the user sees and notes. Pure:
// no React, no DOM, so it loads under node --test.

const TAG = /^[a-z][a-z0-9-]{0,39}$/;
const PICK_KEYS = ['elementId', 'rect', 'selector', 'tag', 'text', 'zen'];
// A page link the bridge may send: a plain relative name (no slash, backslash, colon or query), .html or .htm in any
// case, at most 255 characters; the shown version's own page list decides whether it is a page. Its fragment: short
// and plain, without the '#'.
export const PAGE_LINK = /^[^/\\:?#]{1,250}\.html?$/i;
export const HASH = /^[A-Za-z0-9_.:-]{1,200}$/;
const RECT_KEYS = ['h', 'w', 'x', 'y'];

const isObj = v => !!v && typeof v === 'object' && !Array.isArray(v);
const sameKeys = (o, keys) => { const k = Object.keys(o).sort(); return k.length === keys.length && k.every((x, i) => x === keys[i]); };
const str = (v, min, max) => typeof v === 'string' && v.length >= min && v.length <= max;

// The site versions of the conversation record (`designs`), oldest first within each design, designs in the harness's
// order: what the pane's version dropdown lists and frames. `key` (design and number) names a version even when it has no
// attachment of its own in this conversation; `attId` is what a comment names.
export function siteVersions(record) {
  const out = [];
  for (const d of record?.designs || [])
    for (const v of d.versions || [])
      out.push({ key: `${d.design}:${v.version}`, attId: v.att_id, title: d.title, design: d.design, version: v.version, pages: v.pages || [], entry: v.entry, page: v.page, line: v.line, by: v.by || '' });
  return out;
}

// The header's plain sentence: which page of which version the frame shows, and whether that is the newest.
export function showingLine(shown, page, newest) {
  const head = `Showing ${page} in Version ${shown.version}`;
  if (shown.design === newest?.design && shown.version === newest.version) return `${head}, the newest version.`;
  return shown.design === newest?.design ? `${head}. The newest is Version ${newest.version}.` : `${head}.`;
}

// The page the pane shows in each conversation ({ [convId]: { page, newest, by } }), in the page's memory. It holds only
// for the newest version it was picked on: a newer version opens on its own page (the one the bot attached), so null;
// with `pages` (the newest version's), only while that version has it; and an entry kept for a catch-up (`by`) only
// when that version was made by one (`newestBy`), not by a bot that ended its task as the slots were read.
export function shownPageFor(map, convId, newest, pages, newestBy) {
  const entry = convId && Object.hasOwn(map, convId) ? map[convId] : null;
  if (!entry || entry.newest !== newest || (entry.by && entry.by !== newestBy)) return null;
  return !pages || pages.includes(entry.page) ? entry.page : null;
}
export const withShownPage = (map, convId, newest, page) => (convId ? { ...map, [convId]: { page, newest } } : map);
// The pane's own save, restore or catch-up made Version `version` of `design`: the page on screen is kept for it (when
// that version has the page; else it opens on its own page). `by` ('catch_up') holds it only for a version made so.
// No version (nothing changed) keeps the map as it was.
export const keepShownPage = (map, convId, design, version, page, by = '') =>
  (typeof version === 'number' && design && convId ? { ...map, [convId]: { page, newest: `${design}:${version}`, ...(by ? { by } : {}) } } : map);

// Whether the user can comment on the frame now, and the title saying why or why not. The newest version needs an
// attachment of its own (`attId`): a comment names it, and the harness refuses one with none.
export function commentState({ onNewest, ready, loaded, disabled, comparing, full, attId, newestName }) {
  const why = disabled ? 'Wait for the task to finish before commenting.'
    : comparing ? 'Close Compare to comment.'
    : !onNewest ? `Comments go on the newest version. Switch to ${newestName} to comment.`
    : !attId ? 'Ask the Designer to show the design again.'
    : !ready ? (loaded ? 'Picking is off for this page: it is too large to comment on.' : 'The design is still loading.')
    : full ? `${MAX_PICKS} comments is the most one message can carry. Send these first.`
    : 'Click elements in the design to comment on them';
  return { can: !!(onNewest && ready && !disabled && !comparing && attId), why };
}

// "Version 4 · added biography.html", with the design's title in front when the conversation has several designs.
export function versionLabel(r, many) {
  const base = `Version ${r.version}${r.line ? ` · ${r.line}` : ''}`;
  return many ? `${r.title} · ${base}` : base;
}

// The page to show after switching to `version`: the one on screen when that version has it, else its entry.
export const pageFor = (version, page) => ((version?.pages || []).includes(page) ? page : version?.entry);

export const studioFrameUrl = src => `${src}${src.includes('?') ? '&' : '?'}studio=1`;

// A pick from the pane's own frame, in exactly the shape the bridge sends, or null.
export function acceptPick(event, frameWindow) {
  if (!event || !frameWindow || event.source !== frameWindow) return null;
  const d = event.data;
  if (!isObj(d) || !sameKeys(d, PICK_KEYS) || d.zen !== 'pick') return null;
  if (!str(d.elementId, 0, 120) || !str(d.selector, 1, 300) || !str(d.text, 0, 160) || typeof d.tag !== 'string' || !TAG.test(d.tag)) return null;
  const r = d.rect;
  if (!isObj(r) || !sameKeys(r, RECT_KEYS) || !RECT_KEYS.every(k => typeof r[k] === 'number' && Number.isFinite(r[k]))) return null;
  return { elementId: d.elementId, selector: d.selector, tag: d.tag, text: d.text, rect: { x: r.x, y: r.y, w: r.w, h: r.h } };
}

// A click on a link to another page of the site, again only from the pane's own frame, in its exact shape, naming a
// page the shown version lists by that exact name. Returns { page, hash } (hash '' for none) or null.
export function acceptGo(event, frameWindow, pages) {
  if (!event || !frameWindow || event.source !== frameWindow) return null;
  const d = event.data;
  if (!isObj(d) || !sameKeys(d, ['hash', 'page', 'zen']) || d.zen !== 'go') return null;
  if (typeof d.page !== 'string' || !PAGE_LINK.test(d.page) || !Array.isArray(pages) || !pages.includes(d.page)) return null;
  if (typeof d.hash !== 'string' || (d.hash !== '' && !HASH.test(d.hash))) return null;
  return { page: d.page, hash: d.hash };
}

// The preview frame's address, signed when the frame is made (never kept from an earlier render, so it cannot lapse
// while the pane stays open), with `studio=1` after the signature.
export const signedFrameUrl = (unsigned, sign) => studioFrameUrl(sign(unsigned));

// A fragment goes on after the signature (the signature never covers it), and only in its rule.
export const withFragment = (src, hash) => (typeof hash === 'string' && HASH.test(hash) ? `${src}#${hash}` : src);

// The fragment asked for with a page link holds only while the frame shows that page's address.
export const fragmentFor = (held, unsigned) => (held && held.url === unsigned ? held.hash : '');

// A page link the pane took: the address it opens, its fragment, and a count, so every link (the same one again, or
// one to the page already shown) makes a new frame: signed afresh, the fragment applied again.
export const goTo = (held, go, address) => ({ url: address, hash: go.hash, n: (held?.n || 0) + 1 });

// What is kept of the last link once the frame's address is `unsigned`: nothing when it shows another address (a page
// opened from the picker), so coming back later has no fragment.
export const keepHeld = (held, unsigned) => (held && held.url === unsigned ? held : null);

// The frame's key: its address, and the count of the link that opened it there.
export const frameKey = (held, unsigned) => (held && held.url === unsigned ? `${unsigned}#${held.n}` : unsigned);

// The frame's "my script runs" signal, again only from the pane's own frame and in its exact shape.
export const acceptReady = (event, frameWindow) =>
  !!event && !!frameWindow && event.source === frameWindow && isObj(event.data) && sameKeys(event.data, ['zen']) && event.data.zen === 'ready';

// One message carries at most this many comments (the harness refuses more); later picks are ignored.
export const MAX_PICKS = 20;
export const addPick = (picks, pick, page = '') => picks.length >= MAX_PICKS ? picks : [...picks, { ...pick, page, note: '' }];

// The pins of the shown page. Every pick is numbered (the chips count them all); only this page's are drawn.
export const pinsFor = (picks, page) => (picks || [])
  .map((p, i) => ({ n: i + 1, elementId: p.elementId, selector: p.selector, page: p.page || '' }))
  .filter(p => p.page === (page || ''))
  .map(({ n, elementId, selector }) => ({ n, elementId, selector }));

// The picks of each conversation, with the newest revision they were made on ({ [convId]: { picks, newest } }), kept in
// the page's memory: leaving for another page or conversation and coming back shows them again, and a new revision
// there ends them (design-edits.js `dropStale` clears its entry).
const NO_PICKS = Object.freeze([]);
export function picksFor(map, convId, newest) {
  const entry = convId && Object.hasOwn(map, convId) ? map[convId] : null;
  return entry && entry.newest === newest ? entry.picks : NO_PICKS;
}
export function withPicks(map, convId, newest, next) {
  if (!convId) return map;
  const picks = typeof next === 'function' ? next(picksFor(map, convId, newest)) : next;
  if (picks.length) return { ...map, [convId]: { picks, newest } };
  if (!Object.hasOwn(map, convId)) return map;
  const { [convId]: _gone, ...rest } = map;
  return rest;
}

// The picks as the task's design_comments on that revision. A pick with no note takes `fallback` (when the
// user wrote a message, the note points at it) or, with no fallback, is left out.
export function commentsFor(attId, picks, { fallback } = {}) {
  const spare = typeof fallback === 'string' ? fallback.trim() : '';
  return (picks || [])
    .map(p => ({ attachment_id: attId, element_id: p.elementId, selector: p.selector, tag: p.tag, text: p.text, page: p.page || '', note: String(p.note || '').trim() || spare }))
    .filter(c => c.note);
}

// The exchange a helper answered that the user may send back to the owner: the newest one, a helper's, ended, not
// set aside, and it attached a design revision. Else null.
export function redoTarget(exchanges) {
  const ex = (exchanges || []).at(-1);
  if (!ex || !ex.bot || !ex.outcome || ex.outcome === 'pending' || ex.set_aside) return null;
  return (ex.attachments || []).some(a => typeof a.version === 'number') ? ex : null;
}

// The attachment id of the version a helper's change started from: of the design the exchange's attachment names, the
// version with the highest number below its own that has an attachment (`revisions` from siteVersions), as the harness
// picks it; else null.
export function startedFrom(revisions, exchange) {
  const mine = (exchange?.attachments || []).find(a => typeof a.version === 'number');
  if (!mine) return null;
  let best = null;
  for (const r of revisions || [])
    if (r.attId && r.design === mine.design && r.version < mine.version && (!best || r.version > best.version)) best = r;
  return best?.attId ?? null;
}

// Whether starting a task clears the composer and the pending picks: only a message the user wrote there. A routine
// joins no conversation, a redo re-sends an earlier message, and a form's answers come from the form, so all three
// leave what the user is writing alone.
export const clearsComposer = ({ conversation = true, redoOf, answersTo } = {}) => conversation && !redoOf && !answersTo;

// The pending picks a message sends: none with a form's answers, which carry only the answers.
export const picksSent = (picks, { answersTo } = {}) => (answersTo ? [] : picks);
