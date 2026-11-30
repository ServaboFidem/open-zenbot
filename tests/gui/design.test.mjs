// The design pane's pure half: which revisions to frame, which messages from the frame to trust, and
// which picks become comments on the task.
import test from 'node:test';
import assert from 'node:assert/strict';
import { acceptGo, acceptPick, acceptReady, addPick, clearsComposer, commentState, commentsFor, keepShownPage, MAX_PICKS, pageFor, shownPageFor, showingLine, withShownPage, picksFor, picksSent, pinsFor, siteVersions, versionLabel, withPicks, redoTarget, startedFrom, studioFrameUrl, signedFrameUrl, withFragment, fragmentFor, goTo, keepHeld, frameKey } from '../../src/gui/design.js';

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
const go = (page, hash = '') => ({ zen: 'go', page, hash });
test('go is accepted only from the own frame, in its exact shape, for a listed page', () => {
  assert.deepEqual(acceptGo({ source: win, data: go('biography.html') }, win, pages), { page: 'biography.html', hash: '' });
  for (const bad of [go('work.html'), { ...go('biography.html'), x: 1 }, { zen: 'go', page: 'biography.html' }, go('../index.html'), { zen: 'go', hash: '' }, { ...go('index.html'), zen: 'pick' }, go(3), null])
    assert.equal(acceptGo({ source: win, data: bad }, win, pages), null);
  assert.equal(acceptGo({ source: {}, data: go('index.html') }, win, pages), null);
  assert.equal(acceptGo({ source: null, data: go('index.html') }, null, pages), null);
  assert.equal(acceptGo({ source: win, data: go('index.html') }, win, undefined), null);
});
test('go takes any page name the shown version lists exactly, and only a plain relative one', () => {
  const old = ['About.HTM', 'index.html', '../x.html', 'a/b.html', 'javascript:x.html', 'a\\b.html', 'a?b.html'];
  assert.deepEqual(acceptGo({ source: win, data: go('About.HTM') }, win, old), { page: 'About.HTM', hash: '' });
  assert.equal(acceptGo({ source: win, data: go('about.htm') }, win, old), null);  // the exact name only
  assert.equal(acceptGo({ source: win, data: go('About.HTM') }, win, pages), null);  // a version without it
  for (const name of ['../x.html', 'a/b.html', 'javascript:x.html', 'a\\b.html', 'a?b.html'])
    assert.equal(acceptGo({ source: win, data: go(name) }, win, old), null, name);
});
test('go carries a fragment only in its rule', () => {
  assert.deepEqual(acceptGo({ source: win, data: go('index.html', 'team') }, win, pages), { page: 'index.html', hash: 'team' });
  assert.deepEqual(acceptGo({ source: win, data: go('index.html', 'a'.repeat(200)) }, win, pages).hash, 'a'.repeat(200));
  for (const hash of ['bad hash', '#team', 'a'.repeat(201), '<x>', 7, null])
    assert.equal(acceptGo({ source: win, data: go('index.html', hash) }, win, pages), null, String(hash));
});
test('the frame is signed when it is made and the fragment goes after the signature', () => {
  const signed = [];
  const sign = url => { signed.push(url); return `${url}?exp=1&sig=s`; };
  const src = signedFrameUrl('http://h/conversations/c/design/site/v/2/index.html', sign);
  assert.equal(src, 'http://h/conversations/c/design/site/v/2/index.html?exp=1&sig=s&studio=1');
  assert.deepEqual(signed, ['http://h/conversations/c/design/site/v/2/index.html']);  // the fragment is never signed
  assert.equal(withFragment(src, 'team'), `${src}#team`);
  assert.equal(withFragment(src, ''), src);
  assert.equal(withFragment(src, 'bad hash'), src);
});
test('a fragment holds only for the page address it was asked for', () => {
  const held = { url: 'http://h/a.html', hash: 'team' };
  assert.equal(fragmentFor(held, 'http://h/a.html'), 'team');
  assert.equal(fragmentFor(held, 'http://h/b.html'), '');
  assert.equal(fragmentFor(null, 'http://h/a.html'), '');
});

test('every link to a page makes a new frame, so it is signed afresh and its fragment applied again', () => {
  const a = 'http://h/a.html', b = 'http://h/b.html';
  const g1 = goTo(null, { page: 'a.html', hash: 'team' }, a);
  assert.deepEqual([fragmentFor(g1, a), frameKey(g1, a) !== frameKey(null, a)], ['team', true]);
  const g2 = goTo(g1, { page: 'a.html', hash: 'team' }, a);  // the same link again: a new frame, the fragment again
  assert.notEqual(frameKey(g2, a), frameKey(g1, a));
  assert.equal(fragmentFor(g2, a), 'team');
  const g3 = goTo(g2, { page: 'a.html', hash: '' }, a);  // the same page with no fragment: a new frame, never the old signature
  assert.notEqual(frameKey(g3, a), frameKey(g2, a));
  assert.equal(fragmentFor(g3, a), '');
  assert.equal(frameKey(null, b), b);
});
test('a fragment is not kept once the frame shows another address', () => {
  const a = 'http://h/a.html', b = 'http://h/b.html';
  const g = goTo(null, { page: 'a.html', hash: 'team' }, a);
  assert.equal(keepHeld(g, a), g);  // the page the link asked for
  assert.equal(keepHeld(g, b), null);  // the picker opened another page: gone, so coming back to a.html has no fragment
  assert.equal(fragmentFor(keepHeld(keepHeld(g, b), a), a), '');
  assert.equal(keepHeld(null, a), null);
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

test('a site version is keyed by its design and number, even with no attachment of its own', () => {
  const rec = { designs: [{ design: 'site', title: 'S', versions: [{ version: 2, att_id: '', pages: ['index.html'], entry: 'index.html' }] },
                          { design: 'other', title: 'O', versions: [{ version: 2, att_id: 'o2', pages: ['index.html'], entry: 'index.html' }] }] };
  assert.deepEqual(siteVersions(rec).map(r => r.key), ['site:2', 'other:2']);
});

test('the shown page is kept per conversation until a newer version opens on its own page', () => {
  let m = withShownPage({}, 'c1', 'site:4', 'biography.html');
  assert.equal(shownPageFor(m, 'c1', 'site:4'), 'biography.html');
  assert.equal(shownPageFor(m, 'c1', 'site:5'), null);   // a newer version: the pane opens on that version's page
  assert.equal(shownPageFor(m, 'c2', 'site:4'), null);
  assert.equal(shownPageFor(m, '', 'site:4'), null);
  m = withShownPage(m, 'c2', 'site:1', 'index.html');
  assert.equal(shownPageFor(m, 'c1', 'site:4'), 'biography.html');
  assert.equal(withShownPage(m, '', 'site:1', 'index.html'), m);
});

test('the pane says which page and version it shows', () => {
  const v4 = { design: 'site', version: 4 }, v2 = { design: 'site', version: 2 }, o1 = { design: 'other', version: 1 };
  assert.equal(showingLine(v4, 'biography.html', v4), 'Showing biography.html in Version 4, the newest version.');
  assert.equal(showingLine(v2, 'index.html', v4), 'Showing index.html in Version 2. The newest is Version 4.');
  assert.equal(showingLine(o1, 'index.html', v4), 'Showing index.html in Version 1.');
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

test('the pane keeps its shown page across its own save, restore and catch-up when the new version has it', () => {
  // on Version 4 showing biography.html, the pane saved (or restored, or caught up) and the harness made Version 5
  let m = withShownPage({}, 'c1', 'site:4', 'biography.html');
  m = keepShownPage(m, 'c1', 'site', 5, 'biography.html');
  assert.equal(shownPageFor(m, 'c1', 'site:5', ['index.html', 'biography.html']), 'biography.html');
  // a version without that page opens on its own page (null here: the app falls back to the version's page)
  assert.equal(shownPageFor(m, 'c1', 'site:5', ['index.html']), null);
  // a later version made by a bot still opens on the page the bot attached
  assert.equal(shownPageFor(m, 'c1', 'site:6', ['index.html', 'biography.html']), null);
  // nothing changed (no version) or no conversation: the map stays as it was
  assert.equal(keepShownPage(m, 'c1', 'site', null, 'index.html'), m);
  assert.equal(keepShownPage(m, '', 'site', 7, 'index.html'), m);
  // a page picked on a version is still kept without a page list
  assert.equal(shownPageFor(withShownPage({}, 'c1', 'site:4', 'about.html'), 'c1', 'site:4'), 'about.html');
  // a catch-up seen through the slots keeps the page only when the version was made by a catch-up: a Designer's
  // version read as the task ended opens on the page the Designer attached
  const caught = keepShownPage({}, 'c1', 'site', 5, 'biography.html', 'catch_up');
  assert.equal(shownPageFor(caught, 'c1', 'site:5', ['index.html', 'biography.html'], 'catch_up'), 'biography.html');
  assert.equal(shownPageFor(caught, 'c1', 'site:5', ['index.html', 'biography.html'], 'designer'), null);
  assert.equal(shownPageFor(m, 'c1', 'site:5', ['index.html', 'biography.html'], 'you'), 'biography.html');
  assert.equal(siteVersions({ designs: [{ design: 'site', versions: [{ version: 5, att_id: 'a5', by: 'catch_up' }] }] })[0].by, 'catch_up');
});

test('startedFrom skips a version with no attachment, as the harness does', () => {
  const revs = [{ attId: 'a1', design: 'd', version: 1 }, { attId: '', design: 'd', version: 2 }, { attId: 'a3', design: 'd', version: 3 }];
  assert.equal(startedFrom(revs, { attachments: [{ id: 'a3', design: 'd', version: 3 }] }), 'a1');
  assert.equal(startedFrom([{ attId: '', design: 'd', version: 1 }], { attachments: [{ id: 'x', design: 'd', version: 2 }] }), null);
});

test('redoTarget offers no Redo for a helper change shown with no site version', () => {
  // the harness's view of a design copy no site version holds: a design and a page, no version
  const ex = { session_id: 's2', bot: 'copywriter', outcome: 'done', attachments: [{ id: 'h9', title: 'Home', name: 'index.html', design: 'site', page: 'index.html' }] };
  assert.equal(redoTarget([ex]), null);
});

test('comments need the newest version to have an attachment', () => {
  const base = { onNewest: true, ready: true, loaded: true, disabled: false, comparing: false, full: false, attId: 'a4', newestName: 'Version 4' };
  assert.deepEqual(commentState(base), { can: true, why: 'Click elements in the design to comment on them' });
  assert.deepEqual(commentState({ ...base, attId: '' }), { can: false, why: 'Ask the Designer to show the design again.' });
  assert.deepEqual(commentState({ ...base, attId: undefined }), { can: false, why: 'Ask the Designer to show the design again.' });
  assert.equal(commentState({ ...base, attId: '', disabled: true }).why, 'Wait for the task to finish before commenting.');
  assert.equal(commentState({ ...base, attId: '', onNewest: false }).why, 'Comments go on the newest version. Switch to Version 4 to comment.');
  assert.equal(commentState({ ...base, comparing: true }).why, 'Close Compare to comment.');
  assert.deepEqual(commentState({ ...base, ready: false, loaded: true }), { can: false, why: 'Picking is off for this page: it is too large to comment on.' });
  assert.equal(commentState({ ...base, ready: false, loaded: false }).why, 'The design is still loading.');
  assert.deepEqual(commentState({ ...base, full: true }), { can: true, why: `${MAX_PICKS} comments is the most one message can carry. Send these first.` });
});
