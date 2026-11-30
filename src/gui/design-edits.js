// The design pane's unsaved changes ("pending"): text, pictures and tweaks the user has set directly. Pure
// decisions only; the pane holds the state, the frame shows it, and nothing is saved until the user saves.

// Changes are kept per page (`pages`: page name -> { texts, images }); tweaks belong to the whole site.
export const EMPTY = { pages: {}, tweaks: {} };
export const HOLD = 'Save or discard your changes first.';
export const MAX_PICTURE_BYTES = 1500000;
const PICTURE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];

// What the pick points at, as the harness's slots answer lists it, or null when it is no slot.
export function slotFor(slots, pick) {
  const id = pick?.elementId;
  if (!id || !slots) return null;
  const text = (slots.texts || []).find(t => t.id === id);
  if (text) return { kind: 'text', id, text: text.text };
  const image = (slots.images || []).find(i => i.id === id);
  if (image) return { kind: 'image', id, name: image.name, alt: image.alt };
  return null;
}

const without = (map, key) => { const { [key]: _, ...rest } = map; return rest; };

const NONE = { texts: {}, images: {} };
export const onPage = (pending, page) => pending?.pages?.[page] ?? NONE;

// A page left with neither texts nor pictures drops out of `pages`.
function withPage(pending, page, next) {
  const pages = { ...pending.pages };
  if (Object.keys(next.texts).length || Object.keys(next.images).length) pages[page] = next; else delete pages[page];
  return { ...pending, pages };
}

// `slots` is the page's slots answer: a value equal to the saved one drops the entry.
export function setText(pending, page, id, text, slots) {
  const saved = (slots?.texts || []).find(t => t.id === id)?.text;
  const cur = onPage(pending, page);
  return withPage(pending, page, { ...cur, texts: text === saved ? without(cur.texts, id) : { ...cur.texts, [id]: text } });
}

export function setImage(pending, page, id, { name, dataUrl, alt }) {
  const cur = onPage(pending, page);
  return withPage(pending, page, { ...cur, images: { ...cur.images, [id]: { name, dataUrl, alt: alt ?? null } } });
}

// setTweak(pending, name, value, slots?). The older order (pending, slots, name, value) is still read.
// A colour equal to the saved one in any case (the colour input answers lower-case) is no change.
export function setTweak(pending, a, b, c, d) {
  const [name, value, slots] = typeof a === 'string' ? [a, b, c] : [b, c, a];
  void d;
  const knob = (slots?.tweaks || []).find(k => k.var === name);
  const colour = knob?.type === 'color' && typeof value === 'string' && typeof knob.value === 'string';
  const same = knob !== undefined && (colour ? value.toLowerCase() === knob.value.toLowerCase() : value === knob.value);
  return { ...pending, tweaks: same ? without(pending.tweaks, name) : { ...pending.tweaks, [name]: value } };
}

export const count = pending =>
  Object.values(pending.pages).reduce((n, p) => n + Object.keys(p.texts).length + Object.keys(p.images).length, 0)
  + Object.keys(pending.tweaks).length;

// A renamed or removed page is no longer in the newest version: its changes are dropped.
export function dropMissing(pending, pages) {
  const keep = {};
  for (const [page, v] of Object.entries(pending.pages)) if (pages.includes(page)) keep[page] = v;
  return { ...pending, pages: keep };
}

// `version` is the newest saved version; a save makes the next one.
export const saveLabel = (pending, version) => `Save as Version ${version + 1}`;

export const cssValue = (knob, value) => knob.type === 'range' ? `${value}${knob.unit || ''}` : String(value);

// The bridge messages that show the shown page's pending changes (and every tweak), after a reset to the saved design.
export function frameMessages(pending, page, slots) {
  const out = [{ zen: 'reset' }];
  const on = onPage(pending, page);
  for (const [id, text] of Object.entries(on.texts)) out.push({ zen: 'text', id, elementId: id, text });
  for (const [id, p] of Object.entries(on.images)) out.push({ zen: 'image', id, elementId: id, src: p.dataUrl, alt: p.alt ?? '' });
  const vars = {};
  for (const [name, value] of Object.entries(pending.tweaks)) {
    const knob = (slots?.tweaks || []).find(k => k.var === name);
    if (knob) vars[name] = cssValue(knob, value);
  }
  if (Object.keys(vars).length) out.push({ zen: 'vars', vars });
  return out;
}

// The POST /changes body: every page with changes (the shown one first), a picture as bare base64, never a data: URL.
export function body(pending, version, shownPage) {
  const names = Object.keys(pending.pages).sort((x, y) => (y === shownPage) - (x === shownPage));
  const pages = {};
  for (const page of names) {
    const { texts, images } = pending.pages[page];
    const out = {};
    for (const [id, p] of Object.entries(images)) out[id] = { name: p.name, data: p.dataUrl.slice(p.dataUrl.indexOf(',') + 1), alt: p.alt ?? null };
    if (Object.keys(texts).length || Object.keys(out).length) pages[page] = { texts: { ...texts }, images: out };
  }
  return { version, pages, tweaks: { ...pending.tweaks } };
}

export const canChange = ({ onNewest, ready, disabled, comparing }) => Boolean(onNewest && ready && !disabled && !comparing);

// `loaded` with no `ready`: the frame loaded but its bridge never answered, as for a file over 5 MB (served without it).
export function whyNot({ onNewest, ready, loaded, disabled, comparing, newestLabel = 'the newest version' }) {
  if (disabled) return 'Wait for the task to finish before changing the design.';
  if (comparing) return 'Close Compare to change the design.';
  if (!onNewest) return `Changes go on the newest version. Switch to ${newestLabel} to change it.`;
  if (!ready) return loaded ? 'Changing is off for this file: it is too large.' : 'The design is still loading.';
  return '';
}

export const holdsSend = pending => count(pending) > 0;

// The hidden pane's button that opens it again while changes wait; empty when none do.
export const unsavedLabel = n => n > 0 ? `${n} change${n === 1 ? '' : 's'} not saved` : '';

// Why Save is off, or '' when it may go. A slots answer for a newer version than the pane holds means the harness made a
// version (a catch-up) after these changes were made: saving them on it would overwrite that version unseen.
export const DESIGN_CHANGED = 'The design has changed. Reload and try again.';
export function saveWhy({ disabled, slots, newest }) {
  if (disabled) return 'Wait for the task to finish before changing the design.';
  if (slotsBehind(slots, newest)) return DESIGN_CHANGED;
  return '';
}

// Pending changes are kept per conversation (`map`: conversation id -> { pending, newest }), each with the attachment id
// of the newest revision they were made on. Leaving the conversation and coming back keeps them; a new revision there (a
// save, a restore, the Designer's) or a discard ends them.
const has = (map, convId) => !!convId && Object.prototype.hasOwnProperty.call(map, convId);
export function pendingFor(map, convId, newest) {
  const entry = has(map, convId) ? map[convId] : null;
  return entry && entry.newest === newest ? entry.pending : EMPTY;
}
export const dropPending = (map, convId) => has(map, convId) ? without(map, convId) : map;
export function withPending(map, convId, newest, pending) {
  if (!convId) return map;
  if (count(pending)) return { ...map, [convId]: { pending, newest } };
  // an empty update (a Save's or a restore's answer, a Discard) clears only the changes made on its own revision: a
  // late answer must not clear changes made since on a newer one
  return has(map, convId) && map[convId].newest !== newest ? map : dropPending(map, convId);
}
// The conversation's entry once its newest revision is no longer the one the changes were made on; else the same map.
export const dropStale = (map, convId, newest) => has(map, convId) && map[convId].newest !== newest ? dropPending(map, convId) : map;

export function pictureProblem(file) {
  if (!file || !PICTURE_TYPES.includes(file.type)) return 'Use a PNG, JPEG, WebP or GIF picture.';
  if (file.size > MAX_PICTURE_BYTES) return 'That picture is over 1,500,000 bytes.';
  return '';
}

// Restore puts the whole site back to an older version of the same design, outside Compare.
export const restorable = (shown, newest, comparing) =>
  !comparing && !!shown && !!newest && shown.design === newest.design && shown.version < newest.version;
export const RESTORE_CONFIRM = n => `Make Version ${n} the newest version? Every page goes back to how it was then.`;
export const NOT_IN_VERSION = n => `This page is not in Version ${n}.`;

// The slots answer names another version than the newest the pane holds: the harness made one the pane has not seen.
export const slotsBehind = (slots, newest) => !!slots && !!newest && slots.version !== newest.version;

// Previous and newest revision of the newest design (the same one twice when there is only one).
export function compareDefaults(revisions) {
  const newest = revisions[revisions.length - 1];
  if (!newest) return [];
  const same = revisions.filter(r => r.design === newest.design);
  const previous = same[same.length - 2] || newest;
  return [previous.attId, newest.attId];
}

// The Export menu on the version shown: HTML always (the page shown); ZIP (every page and its pictures) only on the newest
// version, and not while a task runs (the harness answers 409 then); PDF and PNG only in the desktop app. `name` is the
// suggested file name (for PDF and PNG the main process adds the extension to the title); a title that is a file name
// loses its `.html` or `.htm` first, so no name ends in two extensions.
export const WAIT_FOR_TASK = 'Wait for the task to finish.';
export function exportItems({ isNewest, hasBridge, disabled, title, page, pages }) {
  const base = String(title || '').trim().replace(/\.html?$/i, '').trim() || 'design';
  const stem = String(page || '').replace(/\.html?$/i, '');
  const named = (pages?.length || 0) > 1 && stem ? `${base}-${stem}` : base;
  return [
    { kind: 'html', label: 'HTML', name: `${named}.html` },
    ...(isNewest ? [{ kind: 'zip', label: 'ZIP (every page and picture)', name: `${base}.zip`, ...(disabled ? { why: WAIT_FOR_TASK } : {}) }] : []),
    ...(hasBridge ? [{ kind: 'pdf', label: 'PDF', name: named }, { kind: 'png', label: 'PNG', name: named }] : []),
  ];
}
