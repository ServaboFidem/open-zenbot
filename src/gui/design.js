// The design pane's pure half. The framed design is made by a bot and is untrusted: acceptPick is the
// trust boundary, and a pick it lets through only ever becomes a chip the user sees and notes. Pure:
// no React, no DOM, so it loads under node --test.

const TAG = /^[a-z][a-z0-9-]{0,39}$/;
const PICK_KEYS = ['elementId', 'rect', 'selector', 'tag', 'text', 'zen'];
export const PAGE = /^[a-z0-9][a-z0-9._-]{0,63}\.html$/;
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
      out.push({ key: `${d.design}:${v.version}`, attId: v.att_id, title: d.title, design: d.design, version: v.version, pages: v.pages || [], entry: v.entry, page: v.page, line: v.line });
  return out;
}

// The header's plain sentence: which page of which version the frame shows, and whether that is the newest.
export function showingLine(shown, page, newest) {
  const head = `Showing ${page} in Version ${shown.version}`;
  if (shown.design === newest?.design && shown.version === newest.version) return `${head}, the newest version.`;
  return shown.design === newest?.design ? `${head}. The newest is Version ${newest.version}.` : `${head}.`;
}

// The page the pane shows in each conversation ({ [convId]: { page, newest } }), in the page's memory. It holds only for
// the newest version it was picked on: a newer version opens on its own page (the one the bot attached), so null.
export function shownPageFor(map, convId, newest) {
  const entry = convId && Object.hasOwn(map, convId) ? map[convId] : null;
  return entry && entry.newest === newest ? entry.page : null;
}
export const withShownPage = (map, convId, newest, page) => (convId ? { ...map, [convId]: { page, newest } } : map);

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
// page the shown version has. Returns the page name or null.
export function acceptGo(event, frameWindow, pages) {
  if (!event || !frameWindow || event.source !== frameWindow) return null;
  const d = event.data;
  if (!isObj(d) || !sameKeys(d, ['page', 'zen']) || d.zen !== 'go') return null;
  if (typeof d.page !== 'string' || !PAGE.test(d.page) || !Array.isArray(pages) || !pages.includes(d.page)) return null;
  return d.page;
}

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
// version with the highest number below its own (`revisions` from siteVersions); else null.
export function startedFrom(revisions, exchange) {
  const mine = (exchange?.attachments || []).find(a => typeof a.version === 'number');
  if (!mine) return null;
  let best = null;
  for (const r of revisions || [])
    if (r.design === mine.design && r.version < mine.version && (!best || r.version > best.version)) best = r;
  return best?.attId ?? null;
}

// Whether starting a task clears the composer and the pending picks: only a message the user wrote there. A routine
// joins no conversation, a redo re-sends an earlier message, and a form's answers come from the form, so all three
// leave what the user is writing alone.
export const clearsComposer = ({ conversation = true, redoOf, answersTo } = {}) => conversation && !redoOf && !answersTo;

// The pending picks a message sends: none with a form's answers, which carry only the answers.
export const picksSent = (picks, { answersTo } = {}) => (answersTo ? [] : picks);
