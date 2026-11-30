import test from 'node:test';
import assert from 'node:assert/strict';
import { DESIGN_CHANGED, EMPTY, HOLD, NOT_IN_VERSION, RESTORE_CONFIRM, WAIT_FOR_TASK, dropMissing, onPage, body, canChange, compareDefaults, count, cssValue, dropPending, dropStale, exportItems, frameMessages, holdsSend, pendingFor, pictureProblem, restorable, saveLabel, saveWhy, setImage, setText, setTweak, slotFor, slotsBehind, unsavedLabel, whyNot, withPending } from '../../src/gui/design-edits.js';

const slots = { version: 5, texts: [{ id: 'hero', text: 'Hello' }], images: [{ id: 'logo', name: 'logo.png', alt: 'Logo' }],
  tweaks: [{ var: '--accent', label: 'Accent', type: 'color', value: '#2f6feb' }, { var: '--gap', label: 'Gap', type: 'range', min: 0, max: 40, step: 1, unit: 'px', value: 8 }] };

test('slotFor finds a text or picture slot by element id, else null', () => {
  assert.deepEqual(slotFor(slots, { elementId: 'hero' }), { kind: 'text', id: 'hero', text: 'Hello' });
  assert.deepEqual(slotFor(slots, { elementId: 'logo' }), { kind: 'image', id: 'logo', name: 'logo.png', alt: 'Logo' });
  assert.equal(slotFor(slots, { elementId: 'nope' }), null);
  assert.equal(slotFor(slots, { elementId: '' }), null);
});
test('a value equal to the saved one removes the entry', () => {
  const p = setText(EMPTY, 'a.html', 'hero', 'Hi', slots);
  assert.equal(count(p), 1);
  const back = setText(p, 'a.html', 'hero', 'Hello', slots);
  assert.equal(count(back), 0);
  assert.deepEqual(back.pages, {});  // a page left empty drops out
  const t = setTweak(EMPTY, '--gap', 12, slots);
  assert.equal(count(t), 1);
  assert.equal(count(setTweak(t, '--gap', 8, slots)), 0);
  assert.equal(count(EMPTY), 0);
  assert.deepEqual(EMPTY, { pages: {}, tweaks: {} });
});
test('saveLabel names the next version', () => assert.equal(saveLabel(EMPTY, 4), 'Save as Version 5'));
test('cssValue', () => {
  assert.equal(cssValue(slots.tweaks[0], '#c2410c'), '#c2410c');
  assert.equal(cssValue({ type: 'range', unit: 'px' }, 12), '12px');
});
test('frameMessages starts with reset and sends every tweak in one vars message', () => {
  let p = setText(EMPTY, 'a.html', 'hero', 'Hi', slots);
  p = setImage(p, 'a.html', 'logo', { name: 'a.png', dataUrl: 'data:image/png;base64,QUJD', alt: 'A' });
  p = setTweak(setTweak(p, '--accent', '#c2410c', slots), '--gap', 12, slots);
  assert.deepEqual(frameMessages(p, 'a.html', slots), [{ zen: 'reset' }, { zen: 'text', id: 'hero', elementId: 'hero', text: 'Hi' },
    { zen: 'image', id: 'logo', elementId: 'logo', src: 'data:image/png;base64,QUJD', alt: 'A' }, { zen: 'vars', vars: { '--accent': '#c2410c', '--gap': '12px' } }]);
  assert.deepEqual(frameMessages(EMPTY, 'a.html', slots), [{ zen: 'reset' }]);
});
test('body splits a picture to bare base64 and never carries a dataUrl', () => {
  const p = setTweak(setImage(setText(EMPTY, 'a.html', 'hero', 'Hi', slots), 'a.html', 'logo', { name: 'a.png', dataUrl: 'data:image/png;base64,QUJD' }), '--gap', 12, slots);
  const b = body(p, 4, 'a.html');
  assert.deepEqual(b, { version: 4, pages: { 'a.html': { texts: { hero: 'Hi' }, images: { logo: { name: 'a.png', data: 'QUJD', alt: null } } } }, tweaks: { '--gap': 12 } });
  assert.equal(JSON.stringify(b).includes('dataUrl'), false);
});
test('canChange, whyNot and the send hold', () => {
  const ok = { onNewest: true, ready: true, disabled: false, comparing: false };
  assert.equal(canChange(ok), true);
  for (const k of ['onNewest', 'ready']) assert.equal(canChange({ ...ok, [k]: false }), false);
  assert.equal(canChange({ ...ok, disabled: true }), false);
  assert.equal(canChange({ ...ok, comparing: true }), false);
  assert.equal(whyNot({ ...ok, comparing: true }), 'Close Compare to change the design.');
  assert.equal(whyNot({ ...ok, disabled: true }), 'Wait for the task to finish before changing the design.');
  assert.equal(whyNot({ ...ok, ready: false }), 'The design is still loading.');
  assert.equal(whyNot({ ...ok, ready: false, loaded: false }), 'The design is still loading.');
  // loaded with no bridge: a file over 5 MB is served without it, so changing never becomes possible
  assert.equal(whyNot({ ...ok, ready: false, loaded: true }), 'Changing is off for this file: it is too large.');
  assert.equal(whyNot({ ...ok, loaded: true }), '');
  assert.equal(whyNot({ ...ok, onNewest: false, newestLabel: 'Version 3' }), 'Changes go on the newest version. Switch to Version 3 to change it.');
  assert.equal(whyNot(ok), '');
  assert.equal(holdsSend(EMPTY), false);
  assert.equal(holdsSend(setText(EMPTY, 'a.html', 'hero', 'Hi', slots)), true);
  assert.equal(HOLD, 'Save or discard your changes first.');
});
test('pictureProblem', () => {
  assert.equal(pictureProblem({ type: 'image/png', size: 1500000 }), '');
  assert.equal(pictureProblem({ type: 'image/gif', size: 10 }), '');
  assert.equal(pictureProblem({ type: 'image/png', size: 1500001 }), 'That picture is over 1,500,000 bytes.');
  assert.equal(pictureProblem({ type: 'image/svg+xml', size: 10 }), 'Use a PNG, JPEG, WebP or GIF picture.');
});
test('compareDefaults is previous and newest of the newest design', () => {
  const r = [{ key: 'other:1', design: 'other' }, { key: 'land:1', design: 'land' }, { key: 'land:2', design: 'land' }, { key: 'land:3', design: 'land' }];
  assert.deepEqual(compareDefaults(r), ['land:2', 'land:3']);
  assert.deepEqual(compareDefaults(r.slice(0, 1)), ['other:1', 'other:1']);
  assert.deepEqual(compareDefaults([]), []);
});
test('a colour picked back to the saved one, in any case, removes the entry', () => {
  const upper = { ...slots, tweaks: [{ var: '--accent', label: 'Accent', type: 'color', value: '#2F6FEB' }] };
  const t = setTweak(EMPTY, '--accent', '#c2410c', upper);
  assert.equal(count(t), 1);
  assert.equal(count(setTweak(t, '--accent', '#2f6feb', upper)), 0);
  assert.equal(count(setTweak(t, '--accent', '#2F6FEB', slots)), 0);
});
test('restorable: an older version of the same design, outside Compare', () => {
  assert.equal(restorable({ design: 's', version: 2 }, { design: 's', version: 4 }, false), true);
  assert.equal(restorable({ design: 's', version: 4 }, { design: 's', version: 4 }, false), false);
  assert.equal(restorable({ design: 't', version: 1 }, { design: 's', version: 4 }, false), false);
  assert.equal(restorable({ design: 's', version: 2 }, { design: 's', version: 4 }, true), false);
});
test('restore confirm and the missing-page sentence', () => {
  assert.equal(RESTORE_CONFIRM(2), 'Make Version 2 the newest version? Every page goes back to how it was then.');
  assert.equal(NOT_IN_VERSION(3), 'This page is not in Version 3.');
});
test('slotsBehind: the slots name another version than the newest the pane holds', () => {
  const newest = { attId: 'c', version: 3 };
  assert.equal(slotsBehind({ version: 4 }, newest), true);
  assert.equal(slotsBehind({ version: 3 }, newest), false);
  assert.equal(slotsBehind(null, newest), false);
});

test('exportItems: HTML always, ZIP on the newest version only, PDF and PNG only with the desktop bridge', () => {
  const kinds = o => exportItems({ title: 'Bakery', ...o }).map(i => i.kind);
  assert.deepEqual(kinds({ isNewest: true, hasBridge: true }), ['html', 'zip', 'pdf', 'png']);
  assert.deepEqual(kinds({ isNewest: false, hasBridge: true }), ['html', 'pdf', 'png']);
  assert.deepEqual(kinds({ isNewest: true, hasBridge: false }), ['html', 'zip']);
  assert.deepEqual(kinds({ isNewest: false, hasBridge: false }), ['html']);
  assert.deepEqual(exportItems({ isNewest: true, hasBridge: true, title: 'Bakery' }).map(i => [i.label, i.name]),
    [['HTML', 'Bakery.html'], ['ZIP (every page and picture)', 'Bakery.zip'], ['PDF', 'Bakery'], ['PNG', 'Bakery']]);
});

test('exportItems: ZIP waits while a task runs, and an empty title names the files "design"', () => {
  const zip = disabled => exportItems({ isNewest: true, hasBridge: false, disabled, title: '' }).find(i => i.kind === 'zip');
  assert.deepEqual(zip(true), { kind: 'zip', label: 'ZIP (every page and picture)', name: 'design.zip', why: WAIT_FOR_TASK });
  assert.equal(WAIT_FOR_TASK, 'Wait for the task to finish.');
  assert.equal(zip(false).why, undefined);
  assert.equal(exportItems({ title: '  ' })[0].name, 'design.html');
});

test('exportItems: a title that is a file name loses its .html or .htm, in any case', () => {
  const names = title => exportItems({ isNewest: true, hasBridge: true, title }).map(i => i.name);
  assert.deepEqual(names('landing.html'), ['landing.html', 'landing.zip', 'landing', 'landing']);
  assert.deepEqual(names('Landing.HTM'), ['Landing.html', 'Landing.zip', 'Landing', 'Landing']);
  assert.deepEqual(names('Landing page'), ['Landing page.html', 'Landing page.zip', 'Landing page', 'Landing page']);
  assert.equal(exportItems({ title: '.html' })[0].name, 'design.html');
  assert.equal(exportItems({ title: 'notes.html.txt' })[0].name, 'notes.html.txt.html');
});

test('pending changes are kept per conversation, on the revision they were made on', () => {
  const a = setText(EMPTY, 'a.html', 'hero', 'Hi', slots), b = setTweak(EMPTY, '--gap', 12, slots);
  let map = withPending({}, 'c1', 'att1', a);
  map = withPending(map, 'c2', 'att9', b);
  // switching away and back shows the same changes; another conversation has its own
  assert.equal(pendingFor(map, 'c1', 'att1'), a);
  assert.equal(pendingFor(map, 'c2', 'att9'), b);
  assert.equal(pendingFor(map, 'c3', 'att1'), EMPTY);
  assert.equal(pendingFor(map, '', 'att1'), EMPTY);
  assert.equal(holdsSend(pendingFor(map, 'c1', 'att1')), true);
  assert.equal(holdsSend(pendingFor(map, 'c3', 'att1')), false);
  // a new revision in that conversation ends them
  assert.equal(pendingFor(map, 'c1', 'att2'), EMPTY);
  const pruned = dropStale(map, 'c1', 'att2');
  assert.deepEqual(Object.keys(pruned), ['c2']);
  assert.equal(dropStale(map, 'c1', 'att1'), map);  // nothing stale: the same map
  assert.equal(dropStale(map, 'c3', 'att1'), map);
  // a discard or a save (no changes left) drops the entry; an unknown or empty id changes nothing
  assert.deepEqual(Object.keys(withPending(map, 'c1', 'att1', EMPTY)), ['c2']);
  assert.deepEqual(Object.keys(dropPending(map, 'c2')), ['c1']);
  assert.equal(dropPending(map, 'nope'), map);
  assert.equal(withPending(map, '', 'att1', a), map);
  assert.equal(pendingFor({}, 'toString', undefined), EMPTY);  // only the map's own entries
});

test('an empty update clears the changes made on its own revision, never those made since on a newer one', () => {
  const newer = setText(EMPTY, 'a.html', 'hero', 'Made on the new version', slots);
  const map = withPending({}, 'c1', 'att2', newer);
  // a save or restore answer that was sent from att1 lands after edits on att2: they stay
  assert.equal(withPending(map, 'c1', 'att1', EMPTY), map);
  assert.equal(pendingFor(withPending(map, 'c1', 'att1', EMPTY), 'c1', 'att2'), newer);
  // Save or Discard on the same revision still clears them
  assert.deepEqual(withPending(map, 'c1', 'att2', EMPTY), {});
  assert.deepEqual(withPending({}, 'c1', 'att1', EMPTY), {});
});

test('unsavedLabel names the count of waiting changes for the hidden pane', () => {
  assert.equal(unsavedLabel(1), '1 change not saved');
  assert.equal(unsavedLabel(3), '3 changes not saved');
  assert.equal(unsavedLabel(0), '');
});

test('saveWhy: Save waits for a task, and is refused while the slots name a newer version than the pane holds', () => {
  const newest = { attId: 'c', version: 3 };
  assert.equal(saveWhy({ disabled: false, slots: { version: 3 }, newest }), '');
  assert.equal(saveWhy({ disabled: true, slots: { version: 3 }, newest }), 'Wait for the task to finish before changing the design.');
  // a catch-up made version 4 after these changes were made on version 3: saving them on 4 would overwrite it unseen
  assert.equal(saveWhy({ disabled: false, slots: { version: 4 }, newest }), DESIGN_CHANGED);
  assert.equal(DESIGN_CHANGED, 'The design has changed. Reload and try again.');
  assert.equal(saveWhy({ disabled: false, slots: null, newest }), '');
});

const slotsBio = { version: 4, page: 'bio.html', texts: [{ id: 'bio-title', text: 'Bio' }], images: [], tweaks: [{ var: '--accent', label: 'Accent', type: 'color', value: '#2f6feb' }] };
const slotsIndex = { version: 4, page: 'index.html', texts: [], images: [{ id: 'hero', name: 'h.png', alt: '' }], tweaks: [] };
const pic = { name: 'a.png', dataUrl: 'data:image/png;base64,QUJD' };
// each test builds its own: one text on bio.html, one picture on index.html, one tweak
const threeChanges = () => setTweak(setImage(setText(EMPTY, 'bio.html', 'bio-title', 'Hi', slotsBio), 'index.html', 'hero', pic, slotsIndex), '--accent', '#c2410c');
test('changes are kept per page and counted across pages', () => {
  const p = threeChanges();
  assert.deepEqual(Object.keys(p.pages).sort(), ['bio.html', 'index.html']);
  assert.equal(count(p), 3);
  assert.deepEqual(onPage(p, 'bio.html').texts, { 'bio-title': 'Hi' });
  assert.deepEqual(onPage(p, 'work.html'), { texts: {}, images: {} });
});
test("the frame gets only the shown page's changes, and every tweak", () => {
  const p = threeChanges();
  const msgs = frameMessages(p, 'bio.html', slotsBio);
  assert.ok(msgs.some(m => m.zen === 'text' && m.id === 'bio-title'));
  assert.equal(msgs.some(m => m.zen === 'image'), false);
  assert.ok(msgs.some(m => m.zen === 'vars'));
});
test('switching page keeps every change; a newer version or Discard ends them all', () => {
  const p = threeChanges();
  const m = withPending({}, 'c1', 'a4', p);
  assert.equal(count(pendingFor(m, 'c1', 'a4')), 3);
  assert.deepEqual(pendingFor(dropStale(m, 'c1', 'a5'), 'c1', 'a5'), EMPTY);
  assert.deepEqual(pendingFor(dropPending(m, 'c1'), 'c1', 'a4'), EMPTY);
});
test('a page gone from the newest version drops its changes', () => {
  const p = threeChanges();
  assert.deepEqual(Object.keys(dropMissing(p, ['index.html']).pages), ['index.html']);
  assert.deepEqual(dropMissing(p, ['index.html']).tweaks, p.tweaks);
});
test('body sends every page, the shown one first, and the tweaks', () => {
  const p = threeChanges();
  const b = body(p, 4, 'index.html');
  assert.equal(b.version, 4);
  assert.deepEqual(Object.keys(b.pages), ['index.html', 'bio.html']);
  assert.deepEqual(b.pages['bio.html'], { texts: { 'bio-title': 'Hi' }, images: {} });
  assert.deepEqual(b.tweaks, { '--accent': '#c2410c' });
  assert.equal('page' in b, false);
});
test('exportItems names the page on a site of several pages', () => {
  const items = exportItems({ isNewest: true, hasBridge: true, disabled: false, title: 'Karina Mott', page: 'biography.html', pages: ['index.html', 'biography.html'] });
  assert.deepEqual(items.map(i => i.label), ['HTML', 'ZIP (every page and picture)', 'PDF', 'PNG']);
  assert.equal(items.find(i => i.kind === 'html').name, 'Karina Mott-biography.html');
  assert.equal(items.find(i => i.kind === 'pdf').name, 'Karina Mott-biography');
  assert.equal(items.find(i => i.kind === 'zip').name, 'Karina Mott.zip');
});
