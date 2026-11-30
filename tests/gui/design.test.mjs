// The design pane's pure half: which revisions to frame, which messages from the frame to trust, and
// which picks become comments on the task.
import test from 'node:test';
import assert from 'node:assert/strict';
import { acceptGo, acceptPick, acceptReady, addPick, clearsComposer, commentsFor, designRevisions, MAX_PICKS, pageFor, picksFor, picksSent, pinsFor, siteVersions, versionLabel, withPicks, redoTarget, startedFrom, studioFrameUrl } from '../../src/gui/design.js';

const win = {};
const ok = { zen: 'pick', elementId: 'hero', selector: 'body > h1', tag: 'h1', text: 'Hi', rect: { x: 1, y: 2, w: 3, h: 4 } };
test('a pick is accepted only from the pane\'s own frame and in the exact shape', () => {
  assert.deepEqual(acceptPick({ source: win, data: ok }, win), { elementId: 'hero', selector: 'body > h1', tag: 'h1', text: 'Hi', rect: ok.rect });
  assert.equal(acceptPick({ source: {}, data: ok }, win), null);
  for (const bad of [{ ...ok, extra: 1 }, { ...ok, selector: 'x'.repeat(301) }, { ...ok, text: 'x'.repeat(161) },
    { ...ok, tag: '<img onerror=1>' }, { ...ok, selector: '' }, { ...ok, rect: { x: 1, y: 2, w: 3, h: NaN } },
    { ...ok, elementId: 7 }, null, 'pick'])
    assert.equal(acceptPick({ source: win, data: bad }, win), null);
});
test('a pick is refused when the frame is gone or the shape is near but not exact', () => {
  assert.equal(acceptPick({ source: null, data: ok }, null), null);
  const { text, ...noText } = ok;
  for (const bad of [noText, { ...ok, zen: 'ready' }, { ...ok, elementId: 'x'.repeat(121) }, { ...ok, tag: 'H1' },
    { ...ok, rect: { x: 1, y: 2, w: 3 } }, { ...ok, rect: { x: 1, y: 2, w: 3, h: 4, z: 5 } }, { ...ok, rect: { x: 1, y: 2, w: '3', h: 4 } },
    { ...ok, rect: { x: 1, y: 2, w: 3, h: Infinity } }, { ...ok, rect: null }, [ok]])
    assert.equal(acceptPick({ source: win, data: bad }, win), null);
  assert.deepEqual(acceptPick({ source: win, data: { ...ok, elementId: '', text: '' } }, win).elementId, '');
});
test('ready counts only from the pane\'s own frame and in its exact shape', () => {
  assert.equal(acceptReady({ source: win, data: { zen: 'ready' } }, win), true);
  assert.equal(acceptReady({ source: {}, data: { zen: 'ready' } }, win), false);
  assert.equal(acceptReady({ source: null, data: { zen: 'ready' } }, null), false);
  for (const bad of [{ zen: 'ready', x: 1 }, { zen: 'pick' }, 'ready', null, [{ zen: 'ready' }]])
    assert.equal(acceptReady({ source: win, data: bad }, win), false);
});
test('revisions come oldest first and skip plain attachments', () => {
  const ex = [{ attachments: [{ id: 'a', title: 'L', name: 'index.html', design: 'landing', version: 1 }, { id: 'p', title: 'doc' }] },
              { attachments: [{ id: 'b', title: 'L', name: 'index.html', design: 'landing', version: 2 }] }];
  assert.deepEqual(designRevisions(ex).map(r => r.attId), ['a', 'b']);
  assert.deepEqual(designRevisions(ex)[1], { attId: 'b', title: 'L', design: 'landing', name: 'index.html', version: 2 });
  assert.deepEqual(designRevisions([{ text: 'no attachments' }]), []);
});
test('an unchanged file attached again is one revision, under its latest attachment', () => {
  const ex = [{ attachments: [{ id: 'a', title: 'L', design: 'landing', version: 1 }] },
              { attachments: [{ id: 'b', title: 'L', design: 'landing', version: 2 }] },
              { attachments: [{ id: 'c', title: 'L', design: 'landing', version: 2 }, { id: 'p', title: 'P', design: 'pricing', version: 2 }] }];
  assert.deepEqual(designRevisions(ex).map(r => [r.design, r.version, r.attId]), [['landing', 1, 'a'], ['landing', 2, 'c'], ['pricing', 2, 'p']]);
});
test('two files in one design with the same version number are separate revisions', () => {
  const ex = [{ attachments: [{ id: 'a', title: 'Home', name: 'index.html', design: 'site', version: 1 }, { id: 'b', title: 'Details', name: 'details.html', design: 'site', version: 1 }] },
              { attachments: [{ id: 'c', title: 'Home', name: 'index.html', design: 'site', version: 1 }] }];
  assert.deepEqual(designRevisions(ex).map(r => r.attId), ['b', 'c']);
});
test('a version the user saved (an edit exchange, no user text) is the newest revision', () => {
  const ex = [{ user: 'Make a landing page', outcome: 'done', attachments: [{ id: 'a', title: 'L', name: 'index.html', design: 'landing', version: 1 }] },
              { user: '', outcome: 'edit', reply: 'You changed 1 text.', attachments: [{ id: 'e', title: 'L', name: 'index.html', design: 'landing', version: 2 }] }];
  assert.deepEqual(designRevisions(ex).map(r => r.attId), ['a', 'e']);
  assert.deepEqual(designRevisions(ex).at(-1), { attId: 'e', title: 'L', design: 'landing', name: 'index.html', version: 2 });
});
test('the studio frame url adds studio=1', () => {
  assert.equal(studioFrameUrl('http://h/conversations/c/attachments/a'), 'http://h/conversations/c/attachments/a?studio=1');
  assert.equal(studioFrameUrl('http://h/x?k=1'), 'http://h/x?k=1&studio=1');
});
test('a pick joins with an empty note, and none past the twentieth', () => {
  const p = { elementId: 'hero', selector: 's', tag: 'h1', text: 'Hi', rect: ok.rect };
  assert.deepEqual(addPick([], p), [{ ...p, page: '', note: '' }]);
  const full = Array.from({ length: MAX_PICKS }, () => ({ ...p, note: '' }));
  assert.equal(MAX_PICKS, 20);
  assert.equal(addPick(full, p), full);
});
test('without a fallback, only picks with a note are sent', () => {
  const picks = [{ elementId: 'hero', selector: 's', tag: 'h1', text: 'Hi', note: ' bigger ' }, { elementId: '', selector: 't', tag: 'p', text: '', note: ' ' }];
  const want = [{ attachment_id: 'b', element_id: 'hero', selector: 's', tag: 'h1', text: 'Hi', page: '', note: 'bigger' }];
  assert.deepEqual(commentsFor('b', picks), want);
  assert.deepEqual(commentsFor('b', picks, {}), want);
  assert.deepEqual(commentsFor('b', picks, { fallback: '  ' }), want);
  assert.deepEqual(commentsFor('b', picks, { fallback: 3 }), want);
});
test('with a fallback, a pick without a note is sent with the fallback note', () => {
  const picks = [{ elementId: 'hero', selector: 's', tag: 'h1', text: 'Hi', note: ' bigger ' }, { elementId: '', selector: 't', tag: 'p', text: '', note: ' ' }, { elementId: 'cta', selector: 'u', tag: 'a', text: 'Go' }];
  assert.deepEqual(commentsFor('b', picks, { fallback: 'See my message.' }).map(c => c.note), ['bigger', 'See my message.', 'See my message.']);
  assert.deepEqual(commentsFor('b', [], { fallback: 'See my message.' }), []);
});

const att = (id, version) => ({ id, name: 'a.html', title: 'A', design: 'd', version });
const helperEx = (over = {}) => ({ session_id: 's2', bot: 'copywriter', outcome: 'done', set_aside: false, attachments: [att('a2', 2)], ...over });

test('redoTarget is the newest exchange when a helper ended it with a revision', () => {
  const first = { session_id: 's1', bot: '', outcome: 'done', attachments: [att('a1', 1)] };
  const ex = helperEx();
  assert.equal(redoTarget([first, ex]), ex);
  assert.equal(redoTarget([]), null);
  assert.equal(redoTarget(undefined), null);
  assert.equal(redoTarget([ex, first]), null);
  assert.equal(redoTarget([first, helperEx({ bot: '' })]), null);
  assert.equal(redoTarget([first, helperEx({ outcome: 'pending' })]), null);
  assert.equal(redoTarget([first, helperEx({ set_aside: true })]), null);
  assert.equal(redoTarget([first, helperEx({ attachments: [] })]), null);
});

test('startedFrom is the version below the helper\'s in the same design', () => {
  const revs = [1, 2, 3].map(n => ({ attId: `a${n}`, design: 'site', version: n }));
  assert.equal(startedFrom(revs, { attachments: [{ id: 'a3', design: 'site', version: 3 }] }), 'a2');
  assert.equal(startedFrom(revs, { attachments: [{ id: 'a1', design: 'site', version: 1 }] }), null);
  assert.equal(startedFrom(revs, { attachments: [{ id: 'z', design: 'other', version: 3 }] }), null);
  assert.equal(startedFrom(revs, { attachments: [] }), null);
});

test('startedFrom skips versions of other designs and takes the highest below', () => {
  const revs = [{ attId: 'a1', design: 'd', version: 1 }, { attId: 'o2', design: 'o', version: 2 }, { attId: 'a3', design: 'd', version: 3 }, { attId: 'a5', design: 'd', version: 5 }];
  assert.equal(startedFrom(revs, { attachments: [{ id: 'x', design: 'd', version: 5 }] }), 'a3');
  assert.equal(startedFrom(revs, { attachments: [{ id: 'x', design: 'd', version: 2 }] }), 'a1');
});

test('redoTarget counts an attachment with a numeric version as a revision', () => {
  const site = { site: true, id: 's', design: 'site', version: 4, page: 'index.html' };
  const ex = { session_id: 's2', bot: 'copywriter', outcome: 'done', attachments: [site] };
  assert.equal(redoTarget([ex]), ex);
  assert.equal(redoTarget([{ ...ex, attachments: [{ id: 'p' }] }]), null);
});

const pages = ['index.html', 'biography.html'];
test('go is accepted only from the own frame, in its exact shape, for a listed page', () => {
  assert.equal(acceptGo({ source: win, data: { zen: 'go', page: 'biography.html' } }, win, pages), 'biography.html');
  for (const bad of [{ zen: 'go', page: 'work.html' }, { zen: 'go', page: 'biography.html', x: 1 }, { zen: 'go', page: '../index.html' }, { zen: 'go' }, { zen: 'pick', page: 'index.html' }, { zen: 'go', page: 3 }, null])
    assert.equal(acceptGo({ source: win, data: bad }, win, pages), null);
  assert.equal(acceptGo({ source: {}, data: { zen: 'go', page: 'index.html' } }, win, pages), null);
  assert.equal(acceptGo({ source: null, data: { zen: 'go', page: 'index.html' } }, null, pages), null);
  assert.equal(acceptGo({ source: win, data: { zen: 'go', page: 'index.html' } }, win, undefined), null);
});

test('site versions come from the conversation record, oldest first, each with its change line', () => {
  const rec = { designs: [{ design: 'site', title: 'Karina Mott', versions: [
    { version: 1, att_id: 'a1', page: 'index.html', pages: ['index.html'], entry: 'index.html', line: 'new site' },
    { version: 4, att_id: 'a4', page: 'biography.html', pages: ['index.html', 'biography.html'], entry: 'index.html', line: 'added biography.html' }] }] };
  const v = siteVersions(rec);
  assert.deepEqual(v.map(r => [r.attId, r.version, r.page]), [['a1', 1, 'index.html'], ['a4', 4, 'biography.html']]);
  assert.equal(v[1].design, 'site'); assert.equal(v[1].title, 'Karina Mott'); assert.deepEqual(v[1].pages, pages);
  assert.equal(versionLabel(v[1], false), 'Version 4 · added biography.html');
  assert.equal(versionLabel(v[0], true), 'Karina Mott · Version 1 · new site');
  assert.deepEqual(siteVersions({}), []);
  assert.deepEqual(siteVersions(null), []);
});

test('switching version keeps the page when the other version has it, else its entry', () => {
  assert.equal(pageFor({ pages: ['index.html', 'bio.html'], entry: 'index.html' }, 'bio.html'), 'bio.html');
  assert.equal(pageFor({ pages: ['index.html'], entry: 'index.html' }, 'bio.html'), 'index.html');
});

test('a pick keeps its page; comments carry it; pins show only the shown page', () => {
  const picks = addPick(addPick([], ok, 'index.html'), { ...ok, elementId: 'b' }, 'bio.html');
  assert.equal(picks[0].page, 'index.html');
  assert.equal(commentsFor('a4', picks, { fallback: 'x' })[1].page, 'bio.html');
  assert.deepEqual(pinsFor(picks, 'bio.html').map(p => p.n), [2]);
  assert.deepEqual(pinsFor(picks, 'index.html').map(p => [p.n, p.elementId]), [[1, 'hero']]);
});

test('a redo or a form answer leaves the composer and the pending picks alone; a message from the composer clears them', () => {
  assert.equal(clearsComposer({}), true);
  assert.equal(clearsComposer({ conversation: true }), true);
  assert.equal(clearsComposer({ conversation: false }), false);
  assert.equal(clearsComposer({ redoOf: 's2' }), false);
  assert.equal(clearsComposer({ answersTo: 's3' }), false);
});

test('a form answer sends none of the pending picks; a message sends them all', () => {
  const picks = [{ elementId: 'a' }, { elementId: 'b' }];
  assert.deepEqual(picksSent(picks, { answersTo: 's3' }), []);
  assert.equal(picksSent(picks, {}), picks);
  assert.equal(picksSent(picks), picks);
});

test('picks are kept per conversation and revision, so leaving a page and coming back keeps them', () => {
  const a = [{ selector: 'h1', note: 'bigger' }];
  let m = withPicks({}, 'c1', 'v1', a);
  assert.equal(picksFor(m, 'c1', 'v1'), a);
  assert.deepEqual(picksFor(m, '', undefined), []);  // no conversation loaded (Settings open): none shown, none lost
  assert.deepEqual(picksFor(m, 'c2', 'v9'), []);
  m = withPicks(m, 'c2', 'v9', [{ selector: 'p', note: '' }]);
  assert.equal(picksFor(m, 'c1', 'v1'), a);  // another conversation's picks do not touch these
  assert.deepEqual(picksFor(m, 'c1', 'v2'), []);  // a new revision there: they were made on the old one
});

test('withPicks takes an updater, drops an emptied entry and ignores no conversation', () => {
  const a = { selector: 'h1', note: '' }, b = { selector: 'p', note: '' };
  let m = withPicks({}, 'c1', 'v1', [a, b]);
  m = withPicks(m, 'c1', 'v1', now => now.filter(p => p !== a));
  assert.deepEqual(picksFor(m, 'c1', 'v1'), [b]);
  assert.deepEqual(withPicks(m, 'c1', 'v1', []), {});
  assert.equal(withPicks(m, '', 'v1', [a]), m);
  // an updater for a revision the entry was not made on starts from none
  assert.deepEqual(picksFor(withPicks(m, 'c1', 'v2', now => [...now, a]), 'c1', 'v2'), [a]);
});
