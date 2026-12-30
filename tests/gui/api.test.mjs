// The thin client: one function per harness route, JSON in and out,
// errors carry the harness detail, the key is sent once and never kept.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createApi, harnessUrl, harnessToken, forgetToken, HarnessError } from '../../src/gui/api.js';
import { END_MISSING } from '../../src/gui/speech.js';

function fakeFetch(responses = {}) {
  const calls = [];
  const fetch = async (url, init = {}) => {
    calls.push({ url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : undefined, headers: init.headers || {} });
    const key = `${init.method || 'GET'} ${new URL(url).pathname}`;
    const r = responses[key] || { status: 200, body: {} };
    return { ok: r.status < 400, status: r.status, json: async () => r.body, text: async () => JSON.stringify(r.body) };
  };
  return { fetch, calls };
}

test('allowed folder routes list, add by body and remove by query', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.allowedFolders(); await api.addAllowedFolder('D:\\Projects\\site'); await api.removeAllowedFolder('D:\\Projects\\site');
  await api.addAllowedFolder('D:\\Ref', 'read_only'); await api.setFolderAccess('D:\\Ref', 'full');
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['GET /settings/folders', 'POST /settings/folders', 'DELETE /settings/folders', 'POST /settings/folders', 'PATCH /settings/folders']);
  assert.deepEqual(calls[1].body, { path: 'D:\\Projects\\site', access: 'full' });
  assert.equal(new URL(calls[2].url).searchParams.get('path'), 'D:\\Projects\\site');
  assert.deepEqual(calls[3].body, { path: 'D:\\Ref', access: 'read_only' });
  assert.deepEqual(calls[4].body, { path: 'D:\\Ref', access: 'full' });
});

test('MCP key routes put the keys on the server and clear one by name', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.setMcpKeys('pexels', { keys: { PEXELS_API_KEY: 'pk' } }); await api.clearMcpKey('pexels', 'PEXELS_API_KEY');
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['PUT /mcps/pexels/keys', 'DELETE /mcps/pexels/keys/PEXELS_API_KEY']);
  assert.deepEqual(calls[0].body, { keys: { PEXELS_API_KEY: 'pk' } });
});

test('recheckMcp posts to the server\'s recheck route', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.recheckMcp('a b');
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['POST /mcps/a%20b/recheck']);
});

test('harnessUrl prefers the preload bridge, then the default loopback port', () => {
  assert.equal(harnessUrl({}), 'http://127.0.0.1:8765');
  assert.equal(harnessUrl({ openzenbot: { harnessUrl: 'http://127.0.0.1:9999/' } }), 'http://127.0.0.1:9999');
});

test('routes map to the harness paths and bodies', async () => {
  const { fetch, calls } = fakeFetch({ 'POST /bots/b1/tasks': { status: 202, body: { session_id: 's1', state: 'running' } } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  assert.deepEqual(await api.startTask('b1', 'do it'), { session_id: 's1', state: 'running' });
  await api.bots(); await api.createBot({ name: 'n', role: 'r', instructions: 'i', skills: [] });
  await api.session('s1'); await api.stopSession('s1'); await api.resumeSession('s1'); await api.retrySession('s1');
  await api.approvals('pending'); await api.decide('a1', true);
  await api.skills(); await api.mcps();
  await api.onboardingStart(); await api.onboardingReply('i1', 'hi'); await api.onboarding('i1');
  await api.scanDir('F:/notes'); await api.importDir('t1'); await api.importStatus('j1'); await api.stopImport('j1');
  await api.suggestFit('brief'); await api.fits(); await api.confirmFit('f1', 'b1'); await api.denyFit('f1');
  await api.rooms(); await api.createRoom('r', ['b1', 'b2']); await api.postToRoom('r1', 'hi'); await api.roomTurn('r1');
  await api.orchestrate('hi', { newTopic: true }); await api.archiveRoom('r1', true); await api.deleteRoom('r1');
  await api.recorderStatus(); await api.startRecording('login'); await api.stopRecording(); await api.draftSkill('login', 'log in');
  await api.memory(); await api.recall('b1', 'q'); await api.remember({ text: 't' }); await api.forget('m1'); await api.promote('m1');
  await api.cacheFacts('s1'); await api.addCacheFact('s1', 'fact');
  await api.scopeCheck('s1', 'new goal'); await api.scopeConfirm('s1', { task: 'x' }); await api.scopeReject('s1');
  await api.ledger({ n: 20, kind: 'session' }); await api.health(); await api.settings();
  await api.profile(); await api.knowledgeUi(); await api.setOwner('Ada', ['Ad']); await api.onboardingStart('new');
  await api.rebuildPreview(); await api.rebuild();
  const seen = calls.map(c => `${c.method} ${new URL(c.url).pathname}${new URL(c.url).search}`);
  assert.deepEqual(seen, [
    'POST /bots/b1/tasks', 'GET /bots', 'POST /bots',
    'GET /sessions/s1', 'POST /sessions/s1/stop', 'POST /sessions/s1/resume', 'POST /sessions/s1/retry',
    'GET /approvals?state=pending', 'POST /approvals/a1/decide',
    'GET /skills', 'GET /mcps',
    'POST /onboarding/start', 'POST /onboarding/i1/reply', 'GET /onboarding/i1',
    'POST /vault/scan', 'POST /vault/import', 'GET /vault/import/j1', 'POST /vault/import/j1/stop',
    'POST /skills/brief/fit', 'GET /fits', 'POST /fits/f1/confirm', 'POST /fits/f1/deny',
    'GET /rooms', 'POST /rooms', 'POST /rooms/r1/posts', 'GET /rooms/r1/turn',
    'POST /orchestrate', 'PUT /rooms/r1/archived', 'DELETE /rooms/r1',
    'GET /recorder/status', 'POST /recorder/start', 'POST /recorder/stop', 'POST /recorder/draft',
    'GET /memory', 'GET /memory/recall?bot=b1&q=q', 'POST /memory', 'DELETE /memory/m1', 'POST /memory/m1/promote',
    'GET /memory/cache?session_id=s1', 'POST /memory/cache?session_id=s1',
    'POST /sessions/s1/scope', 'POST /sessions/s1/scope/confirm', 'POST /sessions/s1/scope/reject',
    'GET /ledger?n=20&kind=session', 'GET /health', 'GET /settings',
    'GET /profile', 'GET /knowledge/ui', 'PUT /profile/owner', 'POST /onboarding/start',
    'GET /memory/rebuild', 'POST /memory/rebuild',
  ]);
  assert.deepEqual(calls[0].body, { task: 'do it', conversation: true });
  assert.deepEqual(calls.find(c => c.url.endsWith('/orchestrate')).body, { text: 'hi', new_topic: true });
  // a message's files go with it, so a room can be given the photo; none sent when there are none
  await api.orchestrate('headshots from this', { uploads: ['a'.repeat(32)] });
  assert.deepEqual(calls.findLast(c => c.url.endsWith('/orchestrate')).body,
    { text: 'headshots from this', new_topic: false, uploads: ['a'.repeat(32)] });
  assert.equal(api.attachmentUrl('r 1', 'a1'), 'http://127.0.0.1:8765/rooms/r%201/attachments/a1');
  assert.deepEqual(calls[8].body, { approved: true });
  assert.deepEqual(calls[12].body, { text: 'hi' });
  assert.deepEqual(calls[14].body, { dir: 'F:/notes' });
  assert.deepEqual(calls[15].body, { token: 't1' });
  assert.deepEqual(calls[20].body, { bot_id: 'b1' });
  assert.deepEqual(calls[23].body, { name: 'r', members: ['b1', 'b2'] });
  assert.deepEqual(calls[24].body, { text: 'hi', reply_to: null, author: 'user' });
  assert.deepEqual(calls[32].body, { name: 'login', use: 'log in' });
});

test('startTask sends the conversation fields', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.startTask('b', 'go on', { conversationId: 'c1' });
  await api.startTask('b', 'daily digest', { conversation: false });
  const block = { task: 'Research uv', constraints: ['no tools', 'refine: shorter'] };
  await api.startTask('b', 'shorter', { conversationId: 'c1', protected: block });
  assert.deepEqual(calls[0].body, { task: 'go on', conversation_id: 'c1', conversation: true });
  assert.deepEqual(calls[1].body, { task: 'daily digest', conversation: false });
  assert.deepEqual(calls[2].body, { task: 'shorter', conversation_id: 'c1', conversation: true, protected: block });
  assert.ok(calls.every(c => new URL(c.url).pathname === '/bots/b/tasks' && c.method === 'POST'));
});

test('startTask sends design comments only when there are some', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  const comments = [{ attachment_id: 'a2', element_id: 'hero', selector: 'body > h1', tag: 'h1', text: 'Hi', note: 'bigger' }];
  await api.startTask('b', 'See my comments on the design.', { conversationId: 'c1', designComments: comments });
  await api.startTask('b', 'go on', { conversationId: 'c1', designComments: [] });
  await api.startTask('b', 'go on', { conversationId: 'c1' });
  assert.deepEqual(calls[0].body, { task: 'See my comments on the design.', conversation_id: 'c1', conversation: true, design_comments: comments });
  assert.equal('design_comments' in calls[1].body, false);
  assert.equal('design_comments' in calls[2].body, false);
});

test('startTask sends uploads only when there are some', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.startTask('b', '', { conversationId: 'c1', uploads: ['u1', 'u2'] });
  await api.startTask('b', 'go on', { conversationId: 'c1', uploads: [] });
  await api.startTask('b', 'go on', { conversationId: 'c1' });
  assert.deepEqual(calls[0].body, { task: '', conversation_id: 'c1', conversation: true, uploads: ['u1', 'u2'] });
  assert.equal('uploads' in calls[1].body, false);
  assert.equal('uploads' in calls[2].body, false);
});

test('chat upload routes post {name, data}, delete by quoted id and give the file\'s URL', async () => {
  const { fetch, calls } = fakeFetch({ 'POST /uploads': { status: 201, body: { id: 'u1', name: 'a.webp', kind: 'image', size: 3 } }, 'DELETE /uploads/u%2F1': { status: 204, body: null } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  assert.deepEqual(await api.upload('a.png', 'iVBORw=='), { id: 'u1', name: 'a.webp', kind: 'image', size: 3 });
  assert.equal(await api.removeUpload('u/1'), null);
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['POST /uploads', 'DELETE /uploads/u%2F1']);
  assert.deepEqual(calls[0].body, { name: 'a.png', data: 'iVBORw==' });
  assert.equal(api.uploadUrl('u/1'), 'http://127.0.0.1:8765/uploads/u%2F1');
});

test('the vault upload keeps its own name and route', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.vaultUpload('n.md', 'text');
  assert.equal(new URL(calls[0].url).pathname, '/vault/upload');
  assert.deepEqual(calls[0].body, { name: 'n.md', text: 'text' });
});

test('design change routes quote the conversation id and send the exact bodies', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.designSlots('c/1'); await api.saveDesignChanges('c/1', { version: 4, pages: {}, tweaks: {} }); await api.restoreDesign('c/1', 2, 5);
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['GET /conversations/c%2F1/design/slots', 'POST /conversations/c%2F1/design/changes', 'POST /conversations/c%2F1/design/restore']);
  assert.deepEqual(calls[1].body, { version: 4, pages: {}, tweaks: {} });
  assert.deepEqual(calls[2].body, { version: 2, newest: 5 });
  assert.equal(api.designZipUrl('c/1'), 'http://127.0.0.1:8765/conversations/c%2F1/design/export.zip');
});

test('design system routes list the systems and put the pick on the conversation', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.designSystems(); await api.setDesignSystem('c1', 'default'); await api.setDesignSystem('c1', null);
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['GET /design-systems', 'PUT /conversations/c1/design-system', 'PUT /conversations/c1/design-system']);
  assert.deepEqual(calls[1].body, { slug: 'default' });
  assert.deepEqual(calls[2].body, { slug: null });
});

test('conversation endpoints hit the right paths', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.conversations('b'); await api.newConversation('b'); await api.selectConversation('b', 'c');
  await api.conversation('c'); await api.newRoomConversation('r'); await api.selectRoomConversation('r', 'c');
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), [
    'GET /bots/b/conversations', 'POST /bots/b/conversations', 'POST /bots/b/conversations/c/current',
    'GET /conversations/c', 'POST /rooms/r/conversations', 'POST /rooms/r/conversations/c/current',
  ]);
});

test('setProvider sends the key once and the client keeps nothing', async () => {
  const { fetch, calls } = fakeFetch({ 'POST /settings/provider': { status: 200, body: { provider: 'openrouter', key_set: true } } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  const out = await api.setProvider({ kind: 'openrouter', key: 'sk-or-secret', model: 'm' });
  assert.equal(out.key_set, true);
  assert.deepEqual(calls[0].body, { kind: 'openrouter', key: 'sk-or-secret', model: 'm', scorer: null, decision_model: null });
  assert.equal(JSON.stringify(api).includes('sk-or-secret'), false);
  assert.equal(Object.values(api).some(v => typeof v === 'string' && v.includes('secret')), false);
});

test('saveOpenRouterKey posts the key to /settings/openrouter-key', async () => {
  const { fetch, calls } = fakeFetch({ 'POST /settings/openrouter-key': { status: 200, body: { openrouter_key: true, key_set: true } } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  const out = await api.saveOpenRouterKey('k');
  assert.equal(out.openrouter_key, true);
  assert.equal(calls[0].method, 'POST');
  assert.equal(new URL(calls[0].url).pathname, '/settings/openrouter-key');
  assert.deepEqual(calls[0].body, { key: 'k' });
});

test('errors carry the harness detail and status', async () => {
  const { fetch } = fakeFetch({ 'POST /bots/b1/tasks': { status: 503, body: { detail: 'no provider bound; enter a provider and key in Settings' } } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await assert.rejects(api.startTask('b1', 'x'), e => e.status === 503 && /Settings/.test(e.message));
});

const enc = new TextEncoder();
function sse(chunks) {
  let i = 0;
  return new ReadableStream({ pull(c) { if (i < chunks.length) c.enqueue(enc.encode(chunks[i++])); else c.close(); } });
}
function streamFetch(...answers) {
  const calls = [];
  const fetch = async (url, init = {}) => {
    calls.push({ url, init });
    const a = answers.shift();
    if (a instanceof Error) throw a;
    return { ok: a.status < 400, status: a.status, body: a.body, json: async () => a.json ?? {}, text: async () => '' };
  };
  return { fetch, calls };
}
const ev = o => `data: ${JSON.stringify(o)}\n\n`;
const waitFor = async (cond, ms = 1000) => { const t = Date.now(); while (!cond()) { if (Date.now() - t > ms) throw new Error('timeout'); await new Promise(r => setTimeout(r, 2)); } };

test('every route call carries the bearer token, and none without a token', async () => {
  const withTok = fakeFetch();
  const a = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'tok', fetch: withTok.fetch });
  await a.bots(); await a.startTask('b1', 'x'); await a.removeAllowedFolder('D:\\x'); await a.calendar.status();
  for (const c of withTok.calls) assert.equal(c.headers.Authorization, 'Bearer tok', c.url);
  const noTok = fakeFetch();
  await createApi({ baseUrl: 'http://127.0.0.1:8765', fetch: noTok.fetch }).bots();
  assert.equal('Authorization' in noTok.calls[0].headers, false);
});

test('speak carries the token too', async () => {
  const calls = [];
  const fetch = async (url, init) => { calls.push(init); return { ok: true, status: 200, body: { getReader: () => ({ read: async () => ({ done: true }), cancel: async () => {} }) } }; };
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'tok', fetch });
  await assert.rejects(async () => { for await (const _ of api.speak('hi')) { /* none */ } }, /./);
  assert.equal(calls[0].headers.Authorization, 'Bearer tok');
});

test('a 401 is the signed-out signal: onSignedOut fires once and later calls do not reach the harness', async () => {
  const { fetch, calls } = fakeFetch({ 'GET /bots': { status: 401, body: { detail: 'Sign in required.' } } });
  let signedOut = 0;
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'old', fetch, onSignedOut: () => { signedOut++; } });
  await assert.rejects(api.bots(), e => e instanceof HarnessError && e.status === 401);
  await assert.rejects(api.profile(), e => e instanceof HarnessError && e.status === 401);
  assert.equal(signedOut, 1);
  assert.equal(calls.length, 1);
});

test('events reads parsed events through fetch with the header and closes after end', async () => {
  const { fetch, calls } = streamFetch({ status: 200, body: sse([ev({ kind: 'turn' }).slice(0, 7), ev({ kind: 'turn' }).slice(7) + ev({ kind: 'end', state: 'done' }) + ev({ kind: 'after' })]) });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'tok', fetch });
  const got = [];
  api.events('s1', e => got.push(e));
  await waitFor(() => got.some(e => e.kind === 'end'));
  await new Promise(r => setTimeout(r, 20));
  assert.deepEqual(got.map(e => e.kind), ['turn', 'end']);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'http://127.0.0.1:8765/sessions/s1/events');
  assert.equal(calls[0].init.headers.Authorization, 'Bearer tok');
  assert.equal(calls[0].init.headers.Accept, 'text/event-stream');
});

test('events says lost on a 404', async () => {
  const { fetch } = streamFetch({ status: 404 });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  const got = [];
  api.events('s1', e => got.push(e));
  await waitFor(() => got.length);
  assert.deepEqual(got, [{ kind: 'end', state: 'lost' }]);
});

test('events says lost when the body ends without an end event', async () => {
  const { fetch } = streamFetch({ status: 200, body: sse([ev({ kind: 'turn' })]) });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  const got = [];
  api.events('s1', e => got.push(e));
  await waitFor(() => got.length >= 2);
  assert.deepEqual(got, [{ kind: 'turn' }, { kind: 'end', state: 'lost' }]);
});

test('events retries once after 2 s on a network error, then gives up as lost', async () => {
  const { fetch, calls } = streamFetch(new TypeError('x'), new TypeError('y'));
  const waits = [];
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch, setTimer: (fn, ms) => { waits.push(ms); return setTimeout(fn, 0); }, clearTimer: clearTimeout });
  const got = [];
  api.events('s1', e => got.push(e));
  await waitFor(() => got.length >= 2);
  assert.deepEqual(got, [{ kind: 'stream_error' }, { kind: 'end', state: 'lost' }]);
  assert.deepEqual(waits, [2000]);
  assert.equal(calls.length, 2);
});

test('events recovers when the one retry works', async () => {
  const { fetch } = streamFetch(new TypeError('x'), { status: 200, body: sse([ev({ kind: 'end', state: 'done' })]) });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch, setTimer: fn => setTimeout(fn, 0), clearTimer: clearTimeout });
  const got = [];
  api.events('s1', e => got.push(e));
  await waitFor(() => got.length >= 2);
  assert.deepEqual(got.map(e => e.kind), ['stream_error', 'end']);
  assert.equal(got[1].state, 'done');
});

test('a 401 with another detail is an ordinary error and signs nobody out', async () => {
  const { fetch, calls } = fakeFetch({ 'GET /agentmail/messages': { status: 401, body: { detail: 'The saved key was refused.' } } });
  let signedOut = 0;
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch, onSignedOut: () => { signedOut++; } });
  await assert.rejects(api.call('GET', '/agentmail/messages'), e => e.status === 401 && /refused/.test(e.message));
  await api.bots();
  assert.equal(signedOut, 0);
  assert.equal(calls.length, 2);
});

test('a stream 401 with another detail ends as lost without signing out', async () => {
  const { fetch } = streamFetch({ status: 401, json: { detail: 'other' } });
  let signedOut = 0;
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch, onSignedOut: () => { signedOut++; } });
  const got = [];
  api.events('s1', e => got.push(e));
  await waitFor(() => got.length);
  assert.equal(signedOut, 0);
});

test('harnessToken remembers the token when storage is blocked, and a token-less createApi keeps the signing key', async () => {
  const { signUrl } = await import('../../src/gui/url-sign.js');
  const { win } = fakeWin({ hash: '#token=keepme', throwing: true });
  const tok = harnessToken(win);
  assert.equal(tok, 'keepme');
  assert.equal(harnessToken(fakeWin({ throwing: true }).win), 'keepme');
  createApi({ baseUrl: 'http://127.0.0.1:8765', token: tok, fetch: async () => {} });
  createApi({ baseUrl: 'http://127.0.0.1:8765', fetch: async () => {} });
  assert.match(signUrl('http://127.0.0.1:8765/uploads/abc', 1_000_000_000_000), /[?&]sig=/);
});

test('a malformed #token= is removed from the address too', () => {
  const { win, replaced } = fakeWin({ hash: '#token=bad token!' });
  harnessToken(win);
  assert.equal(replaced.length, 1);
  assert.equal(replaced[0][2], '/app/?x=1');
});

test('events on a 401 raises the signed-out signal and does not retry', async () => {
  const { fetch, calls } = streamFetch({ status: 401, json: { detail: 'Sign in required.' } });
  let signedOut = 0;
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'old', fetch, onSignedOut: () => { signedOut++; } });
  const got = [];
  api.events('s1', e => got.push(e));
  await waitFor(() => got.length);
  assert.equal(signedOut, 1);
  assert.deepEqual(got, [{ kind: 'end', state: 'lost' }]);
  assert.equal(calls.length, 1);
});

test('the function events returns aborts the request and a pending retry', async () => {
  let signal;
  const fetch = async (url, init) => { signal = init.signal; throw new TypeError('x'); };
  let cleared = 0;
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch, setTimer: () => 7, clearTimer: id => { if (id === 7) cleared++; } });
  const got = [];
  const stop = api.events('s1', e => got.push(e));
  await waitFor(() => got.length);
  stop();
  assert.equal(cleared, 1);
  assert.equal(signal.aborted, true);
  assert.deepEqual(got, [{ kind: 'stream_error' }]);
});

test('importEvents and probeEvents use the same fetch stream', async () => {
  const { fetch, calls } = streamFetch({ status: 200, body: sse([ev({ kind: 'end' })]) }, { status: 200, body: sse([ev({ kind: 'end' })]) });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch });
  const got = [];
  api.importEvents('j1', e => got.push(e));
  api.probeEvents('p', 'q', e => got.push(e));
  await waitFor(() => got.length >= 2);
  assert.deepEqual(calls.map(c => c.url), ['http://127.0.0.1:8765/vault/import/j1/events', 'http://127.0.0.1:8765/settings/providers/p/models/probe/q/events']);
});

test('unifiEvents ends with auth on 401 sign-in failure and marks signed out without retrying', async () => {
  const { fetch, calls } = streamFetch({ status: 401, json: { detail: 'Sign in required.' } });
  let signedOut = 0;
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'old', fetch, onSignedOut: () => { signedOut++; } });
  assert.equal(api.isSignedOut(), false);
  const got = [];
  api.unifiEvents(e => got.push(e));
  await waitFor(() => got.length);
  assert.equal(signedOut, 1);
  assert.equal(api.isSignedOut(), true);
  assert.deepEqual(got, [{ kind: 'end', state: 'auth' }]);
  assert.equal(calls.length, 1);
});

test('unifiEvents ends with auth on 401 non-sign-in detail without signing out', async () => {
  const { fetch, calls } = streamFetch({ status: 401, json: { detail: 'other' } });
  let signedOut = 0;
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch, onSignedOut: () => { signedOut++; } });
  const got = [];
  api.unifiEvents(e => got.push(e));
  await waitFor(() => got.length);
  assert.equal(signedOut, 0);
  assert.equal(api.isSignedOut(), false);
  assert.deepEqual(got, [{ kind: 'end', state: 'auth' }]);
  assert.equal(calls.length, 1);
});

test('unifiEvents ends with lost on non-OK response or stream EOF', async () => {
  const first = streamFetch({ status: 502 });
  const gotFirst = [];
  createApi({ baseUrl: 'http://127.0.0.1:8765', fetch: first.fetch }).unifiEvents(e => gotFirst.push(e));
  await waitFor(() => gotFirst.length);
  assert.deepEqual(gotFirst, [{ kind: 'end', state: 'lost' }]);

  const second = streamFetch({ status: 200, body: sse([ev({ kind: 'doorbell_ring' })]) });
  const gotSecond = [];
  createApi({ baseUrl: 'http://127.0.0.1:8765', fetch: second.fetch }).unifiEvents(e => gotSecond.push(e));
  await waitFor(() => gotSecond.length >= 2);
  assert.deepEqual(gotSecond, [{ kind: 'doorbell_ring' }, { kind: 'end', state: 'lost' }]);
});

function fakeWin({ bridge, hash = '', stored = null, throwing = false } = {}) {
  const store = new Map(stored === null ? [] : [['openzenbot.token', stored]]);
  const replaced = [];
  const win = {
    location: { hash, pathname: '/app/', search: '?x=1' },
    history: { replaceState: (...a) => replaced.push(a) },
    sessionStorage: throwing ? { getItem() { throw new Error('no'); }, setItem() { throw new Error('no'); } } : { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) },
  };
  if (bridge) win.openzenbot = bridge;
  return { win, store, replaced };
}

test('harnessToken prefers the Electron bridge', () => {
  const { win } = fakeWin({ bridge: { harnessToken: () => 'from-bridge' }, hash: '#token=hash', stored: 'stored' });
  assert.equal(harnessToken(win), 'from-bridge');
});

test('harnessToken falls through when the bridge lacks it or throws', () => {
  assert.equal(harnessToken(fakeWin({ bridge: {}, stored: 's' }).win), 's');
  assert.equal(harnessToken(fakeWin({ bridge: { harnessToken() { throw new Error('x'); } }, stored: 's' }).win), 's');
});

test('harnessToken reads #token=, stores it and removes it from the address', () => {
  const { win, store, replaced } = fakeWin({ hash: '#token=abc_-123' });
  assert.equal(harnessToken(win), 'abc_-123');
  assert.equal(store.get('openzenbot.token'), 'abc_-123');
  assert.equal(replaced.length, 1);
  assert.equal(replaced[0][2], '/app/?x=1');
});

test('harnessToken reads sessionStorage, and gives empty when nothing is there or storage throws', () => {
  forgetToken();
  assert.equal(harnessToken(fakeWin({ stored: 'kept' }).win), 'kept');
  assert.equal(harnessToken(fakeWin().win), '');
  assert.equal(harnessToken(fakeWin({ throwing: true }).win), '');
  assert.equal(harnessToken(fakeWin({ hash: '#token=zz', throwing: true }).win), 'zz');
});

test('createApi gives the token to the URL signer', async () => {
  const { signUrl } = await import('../../src/gui/url-sign.js');
  createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'tok', fetch: async () => {} });
  assert.match(signUrl('http://127.0.0.1:8765/uploads/abc', 1_000_000_000_000), /[?&]sig=/);
});

test('conversation attachment urls are built like room ones', () => {
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765/', fetch: async () => {} });
  assert.equal(api.conversationAttachmentUrl('c 1', 'a/1'), 'http://127.0.0.1:8765/conversations/c%201/attachments/a%2F1');
});

test('an open token is asked for by POST to the attachment url itself, and only on the harness', async () => {
  const { fetch, calls } = fakeFetch({ 'POST /conversations/c1/attachments/a1/open': { status: 200, body: { token: 't0k' } } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  assert.equal(await api.openToken(api.conversationAttachmentUrl('c1', 'a1')), 't0k');
  assert.deepEqual(calls.map(c => `${c.method} ${c.url}`), ['POST http://127.0.0.1:8765/conversations/c1/attachments/a1/open']);
  await assert.rejects(api.openToken('https://evil.test/conversations/c1/attachments/a1'));
  await assert.rejects(api.openToken('http://127.0.0.1:8765.evil.test/x'));
  assert.equal(calls.length, 1);
});

test('media consent asks for a token per url', async () => {
  const { fetch, calls } = fakeFetch({ 'POST /media/consent': { status: 200, body: { tokens: { 'https://a/b.png': 'sig' } } } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  assert.deepEqual(await api.mediaConsent(['https://a/b.png']), { 'https://a/b.png': 'sig' });
  assert.deepEqual(calls[0].body, { urls: ['https://a/b.png'] });
});

test('tool settings read and change one harness tool', async () => {
  const { fetch, calls } = fakeFetch({ 'GET /settings/tools': { status: 200, body: { tools: [{ id: 'image', enabled: true }] } } });
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  assert.deepEqual(await api.toolSettings(), { tools: [{ id: 'image', enabled: true }] });
  await api.setTool('image', { enabled: false });
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['GET /settings/tools', 'PUT /settings/tools/image']);
  assert.deepEqual(calls[1].body, { enabled: false });
});

test('host program path routes read, save by body and clear one program', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.programPath('imagemagick');
  await api.setProgramPath('imagemagick', 'C:\\Program Files\\ImageMagick-7.1.2-Q16-HDRI\\magick.exe');
  await api.clearProgramPath('imagemagick');
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['GET /settings/tools/programs/imagemagick',
    'PUT /settings/tools/programs/imagemagick', 'DELETE /settings/tools/programs/imagemagick']);
  assert.deepEqual(calls[1].body, { path: 'C:\\Program Files\\ImageMagick-7.1.2-Q16-HDRI\\magick.exe' });
});

test('coding agent routes read the list and save one agent', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.agents();
  await api.setAgent('claude-code', { enabled: true, model: 'sonnet' });
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}`), ['GET /agents', 'PUT /settings/agents/claude-code']);
  assert.deepEqual(calls[1].body, { enabled: true, model: 'sonnet' });
});

test('model provider routes map to the harness paths', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.providers(); await api.addProvider({ name: 'Groq', kind: 'openai-compatible', base_url: 'https://x/v1', key: 'k' });
  await api.updateProvider('groq', { key_ref: 'env:G' }); await api.deleteProvider('groq');
  await api.providerModels('openrouter'); await api.providerModels('openrouter', true); await api.setProviderModels('openrouter', ['a/b']);
  await api.modelRoles(); await api.setModelRoles({ chat: { provider: 'openrouter', model: 'a/b' } });
  assert.deepEqual(calls.map(c => `${c.method} ${new URL(c.url).pathname}${new URL(c.url).search}`), [
    'GET /settings/providers', 'POST /settings/providers', 'PATCH /settings/providers/groq', 'DELETE /settings/providers/groq',
    'GET /settings/providers/openrouter/models', 'GET /settings/providers/openrouter/models?refresh=true', 'PUT /settings/providers/openrouter/models',
    'GET /settings/models', 'PUT /settings/models']);
  assert.deepEqual(calls[1].body, { name: 'Groq', kind: 'openai-compatible', base_url: 'https://x/v1', key: 'k', key_ref: null, no_key: false });
  assert.deepEqual(calls[6].body, { enabled: ['a/b'] });
  calls.length = 0;  // a local server: the add form's "needs no API key" reaches the harness
  await api.addProvider({ name: 'LM Studio', kind: 'openai-compatible', base_url: 'http://localhost:1234/v1', no_key: true });
  assert.equal(calls[0].body.no_key, true);
});

test('startTask sends route, answers_to and redo_of only when given', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.startTask('b', 'go on', { conversationId: 'c1' });
  await api.startTask('b', 'yes', { conversationId: 'c1', route: 'owner', answersTo: 's9', redoOf: 's8' });
  for (const k of ['route', 'answers_to', 'redo_of']) assert.equal(k in calls[0].body, false);
  assert.equal(calls[1].body.route, 'owner');
  assert.equal(calls[1].body.answers_to, 's9');
  assert.equal(calls[1].body.redo_of, 's8');
});

const frame = bytes => { const n = bytes.length; return Uint8Array.from([n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255, ...bytes]); };
const END = Uint8Array.from([0, 0, 0, 0]);
const cat = (...parts) => Uint8Array.from(parts.flatMap(p => [...p]));
const body = chunks => new ReadableStream({ start(c) { for (const k of chunks) c.enqueue(k); c.close(); } });
const apiWith = fetch => createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
const collect = async gen => { const out = []; for await (const b of gen) out.push(b); return out; };

test('api.speak yields a blob per frame and passes the signal to fetch', async () => {
  const calls = [];
  const fetch = async (url, init) => { calls.push({ url, init }); return new Response(body([cat(frame([1, 2]), frame([3])), END]), { status: 200 }); };
  const ac = new AbortController();
  const blobs = await collect(apiWith(fetch).speak('Hello', ac.signal));
  assert.equal(blobs.length, 2); assert.equal(blobs[0].type, 'audio/wav'); assert.equal(blobs[0].size, 2);
  assert.equal(calls[0].url, 'http://127.0.0.1:8765/speech'); assert.equal(calls[0].init.method, 'POST');
  assert.equal(calls[0].init.signal, ac.signal); assert.deepEqual(JSON.parse(calls[0].init.body), { text: 'Hello' });
});

test('api.speak throws END_MISSING without the end mark, after the pieces it had', async () => {
  const fetch = async () => new Response(body([frame([1])]), { status: 200 });
  const got = [];
  await assert.rejects(async () => { for await (const b of apiWith(fetch).speak('Hello')) got.push(b); }, e => e.message === END_MISSING);
  assert.equal(got.length, 1);
});

test('api.speak carries the harness sentence on a refusal, before any piece', async () => {
  const fetch = async () => new Response(JSON.stringify({ detail: 'Reading aloud is off.' }), { status: 409 });
  await assert.rejects(collect(apiWith(fetch).speak('Hello')), e => e instanceof HarnessError && e.status === 409 && e.message === 'Reading aloud is off.');
});

test('an aborted fetch is rethrown as it is', async () => {
  const abort = Object.assign(new Error('aborted'), { name: 'AbortError' });
  await assert.rejects(collect(apiWith(async () => { throw abort; }).speak('Hello')), e => e === abort);
});

test('the local voice calls hit their routes', async () => {
  const calls = [];
  const fetch = async (url, init) => { calls.push({ url, init }); return init.headers.Accept === 'audio/wav' ? new Response(new Blob(['W']), { status: 200 }) : new Response(JSON.stringify({ ok: 1 }), { status: 200 }); };
  const api = apiWith(fetch);
  assert.deepEqual(await api.speechDownload(), { ok: 1 });
  assert.deepEqual(await api.speechRemoveModel(), { ok: 1 });
  assert.equal(await (await api.speechSample('af_heart')).text(), 'W');
  assert.deepEqual(calls.map(c => [c.init.method, c.url.replace('http://127.0.0.1:8765', '')]), [['POST', '/speech/local/download'], ['DELETE', '/speech/local/model'], ['POST', '/speech/local/sample']]);
  assert.deepEqual(JSON.parse(calls[0].init.body), {}); assert.equal(calls[1].init.body, undefined);
  assert.deepEqual(JSON.parse(calls[2].init.body), { voice: 'af_heart' });
});

test('api.speak cancels the response body when the consumer stops early', async () => {
  let cancelled = false;
  const stream = new ReadableStream({
    start(c) { c.enqueue(frame([1])); c.enqueue(frame([2])); },
    cancel() { cancelled = true; },
  });
  const fetch = async () => new Response(stream, { status: 200 });
  for await (const b of apiWith(fetch).speak('Hello')) { assert.equal(b.size, 1); break; }
  assert.equal(cancelled, true);
});

test('designPageUrl is the signed page route with the design in its path', () => {
  const { fetch } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'tok', fetch });
  const u = new URL(api.designPageUrl('c 1', 'my site', 4, 'bio.html'));
  assert.equal(u.pathname, '/conversations/c%201/design/my%20site/v/4/bio.html');
  assert.equal(u.searchParams.get('design'), null);  // nothing unsigned names the design
  assert.ok(u.searchParams.get('exp') && u.searchParams.get('sig'));
});
test('designPageAddress is the page route unsigned, for a frame to sign when it is made', () => {
  const { fetch } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', token: 'tok', fetch });
  const a = api.designPageAddress('c 1', 'my site', 4, 'bio.html');
  assert.equal(a, 'http://127.0.0.1:8765/conversations/c%201/design/my%20site/v/4/bio.html');
  assert.equal(api.designPageUrl('c 1', 'my site', 4, 'bio.html').split('?')[0], a);
});
test('designSlots asks for one page and startTask sends design_page only when given', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.designSlots('c1', 'bio.html');
  assert.match(calls[0].url, /\/conversations\/c1\/design\/slots\?page=bio\.html$/);
  await api.designSlots('c1');
  assert.match(calls[1].url, /\/design\/slots$/);
  await api.startTask('des', 'hi', { designPage: 'bio.html' }); await api.startTask('des', 'hi');
  assert.equal(calls[2].body.design_page, 'bio.html'); assert.equal('design_page' in calls[3].body, false);
});

test('a halted task is asked for its best answer with a JSON body', async () => {
  const { fetch, calls } = fakeFetch();
  const api = createApi({ baseUrl: 'http://127.0.0.1:8765', fetch });
  await api.wrapUpSession('s1');
  assert.equal(`${calls[0].method} ${new URL(calls[0].url).pathname}`, 'POST /sessions/s1/wrap-up');
  assert.deepEqual(calls[0].body, {});
});
