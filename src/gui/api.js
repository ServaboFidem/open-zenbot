// Thin client for the zen-agents harness. One function per route, JSON in
// and out. No state beyond the base URL: the provider key passes through
// setProvider once and is never kept here or in localStorage.
import { createMusicApi } from './music-api.js';
import { createCalendarApi } from './calendar-api.js';
import { createDiscoverApi } from './discover-api.js';
import { createMailApi } from './mail-api.js';
import { createPhoneApi } from './phone-api.js';
import { createTelnyxApi } from './telnyx-api.js';
import { createUnifiApi } from './unifi-api.js';
import { createWebcamApi } from './webcam-api.js';
import { createSonosApi } from './sonos-api.js';
import { createBriefingsApi } from './briefings-api.js';
import { createSpeakersApi } from './speakers-api.js';
import { createFrameParser, END_MISSING } from './speech.js';
import { dreamApi } from './dream.js';
import { promptTunerApi } from './prompttuner.js';
import { tunerApi } from './skilltuner.js';
import { readEvents } from './event-stream.js';
import { setSigningKey, signUrl } from './url-sign.js';

export const DEFAULT_HARNESS = 'http://127.0.0.1:8765';

export function harnessUrl(win = typeof window === 'undefined' ? {} : window) {
  const fromBridge = win?.openzenbot?.harnessUrl;
  return String(fromBridge || DEFAULT_HARNESS).replace(/\/+$/, '');
}

export class HarnessError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export const TOKEN_KEY = 'openzenbot.token';

// The page's sign-in token. In the desktop app the main process hands it over (win.openzenbot.harnessToken,
// when the bridge has one); in a plain browser it arrives once as #token=... in the address, is kept for the
// tab in sessionStorage and is taken out of the address at once. Anything unreadable falls through to the next
// source; no token at all is the empty string.
// The token this page load found, so a later call still has it once the address is clean and storage is blocked.
let remembered = '';
export function forgetToken() { remembered = ''; }  // for tests

export function harnessToken(win = typeof window === 'undefined' ? {} : window) {
  try {
    const t = win?.openzenbot?.harnessToken?.();
    if (typeof t === 'string' && t) return t;
  } catch { /* fall through to the next source */ }
  let fromHash = '';
  let hashed = false;
  try {
    const h = win?.location?.hash || '';
    hashed = h.startsWith('#token=');
    const m = /^#token=([A-Za-z0-9_-]+)$/.exec(h);
    if (m) fromHash = m[1];
  } catch { /* none */ }
  // any #token= leaves the address, accepted or not
  if (hashed) { try { win.history.replaceState(null, '', (win.location.pathname || '/') + (win.location.search || '')); } catch { /* none */ } }
  if (fromHash) {
    remembered = fromHash;
    try { win.sessionStorage.setItem(TOKEN_KEY, fromHash); } catch { /* storage may be blocked: remembered still serves this load */ }
    return fromHash;
  }
  try { const t = win?.sessionStorage?.getItem(TOKEN_KEY); if (t) return t; } catch { /* none */ }
  return remembered;
}

// The middleware's fixed 401 body. Any other 401 (a lapsed AgentMail or Telnyx key) is an ordinary error.
export const SIGN_IN_REQUIRED = 'Sign in required.';

export const STREAM_RETRY_MS = 2000;

export function createApi({ baseUrl = harnessUrl(), token = '', fetch: fetchImpl, onSignedOut, setTimer = setTimeout, clearTimer = clearTimeout } = {}) {
  const doFetch = fetchImpl || ((...a) => globalThis.fetch(...a));
  const base = baseUrl.replace(/\/+$/, '');
  if (token) setSigningKey(token);
  // A 401 means the page's token is not the harness's (it was restarted): say so once, then send nothing more,
  // so the app's polling loops go quiet until the page is reloaded with the right token.
  let signedOut = false;
  const markSignedOut = () => { if (!signedOut) { signedOut = true; try { onSignedOut?.(); } catch { /* the listener must not break a call */ } } };
  const refused = () => new HarnessError(401, 'Sign in required.');
  const qs = params => {
    const clean = Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== '');
    return clean.length ? '?' + new URLSearchParams(clean.map(([k, v]) => [k, String(v)])).toString() : '';
  };
  async function send(method, path, body, params, accept = 'application/json', signal) {
    if (signedOut) throw refused();
    const init = { method, headers: { Accept: accept } };
    if (token) init.headers.Authorization = `Bearer ${token}`;
    if (signal) init.signal = signal;
    if (body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
    let res;
    try { res = await doFetch(base + path + qs(params), init); }
    catch (e) { if (e?.name === 'AbortError') throw e; throw new HarnessError(0, `The harness at ${base} did not answer. Start it with "uv run python -m src.harness.main".`); }
    if (!res.ok) {
      let detail = '';
      try { const j = await res.json(); detail = typeof j?.detail === 'string' ? j.detail : JSON.stringify(j?.detail ?? j); } catch { detail = await res.text().catch(() => ''); }
      if (res.status === 401 && detail === SIGN_IN_REQUIRED) markSignedOut();
      throw new HarnessError(res.status, detail || `HTTP ${res.status}`);
    }
    return res;
  }
  // A fetch of a full harness URL the page already holds (a signed attachment, an export): the same bearer as `send`,
  // sent only to the harness's own origin, and the same signed-out handling. The caller reads the answer.
  async function fetchUrl(url, init = {}) {
    if (signedOut) throw refused();
    const own = typeof url === 'string' && url.startsWith(base + '/');
    const headers = { ...(init.headers || {}), ...(own && token ? { Authorization: `Bearer ${token}` } : {}) };
    const res = await doFetch(url, { ...init, headers });
    if (own && res.status === 401) {
      let detail = '';
      try { detail = (await res.clone().json())?.detail; } catch { /* not JSON */ }
      if (detail === SIGN_IN_REQUIRED) markSignedOut();
    }
    return res;
  }
  async function call(method, path, body, params) {
    const res = await send(method, path, body, params);
    if (res.status === 204) return null;
    return res.json();
  }
  const get = (path, params) => call('GET', path, undefined, params);
  const post = (path, body, params) => call('POST', path, body ?? {}, params);
  const put = (path, body) => call('PUT', path, body);
  const patch = (path, body) => call('PATCH', path, body);
  const del = path => call('DELETE', path);
  const enc = encodeURIComponent;

  // A server-sent stream read through fetch (EventSource cannot send the Authorization header). `end` closes it.
  // A 404 or a body that ends without `end` is {kind:'end', state:'lost'} (a harness restart). A network error is
  // {kind:'stream_error'}, then one more try after STREAM_RETRY_MS (what the browser's reconnect did); a second
  // network error is lost. A 401 is the signed-out signal. The returned function stops it, a pending retry too.
  function stream(path, onEvent, { authEnd = false } = {}) {
    const ac = new AbortController();
    let timer = null; let closed = false;
    const finish = state => { if (closed) return; closed = true; onEvent({ kind: 'end', state }); };
    const deliver = text => {
      if (closed) return;
      let e; try { e = JSON.parse(text); } catch { return; }
      onEvent(e);
      if (e.kind === 'end') { closed = true; ac.abort(); }
    };
    async function open(retried) {
      if (closed) return;
      if (signedOut) { finish(authEnd ? 'auth' : 'lost'); return; }
      let res;
      try {
        res = await doFetch(base + path, { method: 'GET', headers: { Accept: 'text/event-stream', ...(token ? { Authorization: `Bearer ${token}` } : {}) }, signal: ac.signal });
      } catch (e) {
        if (closed || ac.signal.aborted) return;
        if (retried) { finish('lost'); return; }
        onEvent({ kind: 'stream_error' });
        timer = setTimer(() => { timer = null; open(true); }, STREAM_RETRY_MS);
        return;
      }
      if (res.status === 401) {
        let detail = ''; try { detail = (await res.json())?.detail; } catch { /* no body */ }
        if (detail === SIGN_IN_REQUIRED) markSignedOut();
        finish(authEnd ? 'auth' : 'lost'); return;
      }
      if (!res.ok || !res.body) { finish('lost'); return; }
      try { await readEvents(res, deliver, ac.signal); }
      catch { if (closed || ac.signal.aborted) return; if (retried) { finish('lost'); return; } onEvent({ kind: 'stream_error' }); timer = setTimer(() => { timer = null; open(true); }, STREAM_RETRY_MS); return; }
      finish('lost');
    }
    open(false);
    return () => { closed = true; if (timer !== null) { clearTimer(timer); timer = null; } ac.abort(); };
  }

  return {
    baseUrl: base,
    isSignedOut: () => signedOut,
    call,
    fetchUrl,
    music: createMusicApi(call),
    calendar: createCalendarApi(call),
    discover: createDiscoverApi(call),
    mail: createMailApi(call),
    telnyx: createTelnyxApi(call),
    unifi: createUnifiApi(call, {
      fetchBlob: async (path, params, accept, signal) => (await send('GET', path, undefined, params, accept, signal)).blob(),
    }),
    unifiEvents: onEvent => stream('/unifi/events/stream', onEvent, { authEnd: true }),
    webcam: createWebcamApi(call, {
      fetchBlob: async (path, params, accept, signal) => (await send('GET', path, undefined, params, accept, signal)).blob(),
    }),
    webcamEvents: onEvent => stream('/webcam/events/stream', onEvent, { authEnd: true }),
    phones: createPhoneApi(call),
    sonos: createSonosApi(call),
    briefings: createBriefingsApi(call),
    speakers: createSpeakersApi(call),
    dream: dreamApi(call),
    tuner: tunerApi(call),
    promptTuner: promptTunerApi(call),
    morning: {
      agenda: () => get('/morning/agenda'),
      forecast: () => get('/morning/forecast'),
      settings: () => get('/morning/settings'),
      locations: q => get('/morning/locations', { q }),
      saveWeather: ({ location, unit }) => put('/morning/settings', { location, unit }),
    },
    // routines (the Music digest schedule is one; a managed routine keeps managed_by on every save)
    routines: () => get('/routines'),
    saveRoutine: ({ id, name, bot, skill, enabled, schedule, managed_by = '' }) => {
      const body = { name, bot, skill, enabled, schedule, managed_by };
      return id ? put(`/routines/${enc(id)}`, body) : post('/routines', body);
    },
    deleteRoutine: id => del(`/routines/${enc(id)}`),
    runRoutine: id => post(`/routines/${enc(id)}/run`),
    importRoutines: routines => post('/routines/import', { routines }),
    routineStore: () => get('/routines/store'),
    health: () => get('/health'),
    warmup: () => get('/warmup'),
    settings: () => get('/settings'),
    setProvider: ({ kind, key, model = null, scorer = null, decision_model = null }) => post('/settings/provider', { kind, key, model, scorer, decision_model }),
    saveOpenRouterKey: key => post('/settings/openrouter-key', { key }),
    toolSettings: () => get('/settings/tools'),
    providers: () => get('/settings/providers'),
    addProvider: ({ name, kind, base_url = null, key = null, key_ref = null, no_key = false }) => post('/settings/providers', { name, kind, base_url, key, key_ref, no_key: !!no_key }),
    updateProvider: (id, changes) => patch(`/settings/providers/${enc(id)}`, changes),
    deleteProvider: id => del(`/settings/providers/${enc(id)}`),
    providerModels: (id, refresh = false) => get(`/settings/providers/${enc(id)}/models`, { refresh: refresh ? 'true' : undefined }),
    setProviderModels: (id, enabled) => put(`/settings/providers/${enc(id)}/models`, { enabled }),
    startProbe: (id, model) => post(`/settings/providers/${enc(id)}/models/probe`, { model }),
    probeEvents: (id, probeId, onEvent) => stream(`/settings/providers/${enc(id)}/models/probe/${enc(probeId)}/events`, onEvent),
    stopProbe: (id, probeId) => post(`/settings/providers/${enc(id)}/models/probe/${enc(probeId)}/stop`),
    modelRoles: () => get('/settings/models'),
    summaryContext: fresh => get('/settings/models/summary/context' + (fresh ? '?fresh=1' : '')),
    retiredModels: () => get('/settings/models/retired'),
    ackRetiredModels: () => post('/settings/models/retired/ack', {}),
    setModelRoles: roles => put('/settings/models', roles),
    setTool: (id, patch) => put(`/settings/tools/${enc(id)}`, patch),
    // a reply read aloud: the harness answers frames of WAV pieces (speech.js); yields a Blob for each, as it arrives
    speak: async function* (text, signal) {
      const res = await send('POST', '/speech', { text }, undefined, 'application/x-zenbot-speech', signal);
      const parser = createFrameParser(); const reader = res.body.getReader();
      try {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          for (const wav of parser.push(value)) yield new Blob([wav], { type: 'audio/wav' });
          if (parser.ended) return;
        }
        throw new Error(END_MISSING);
      } finally { try { await reader.cancel(); } catch { /* already closed */ } }
    },
    speechDownload: () => post('/speech/local/download', {}),
    speechRemoveModel: () => del('/speech/local/model'),
    speechSample: async voice => (await send('POST', '/speech/local/sample', { voice }, undefined, 'audio/wav')).blob(),
    programPath: key => get(`/settings/tools/programs/${enc(key)}`),
    setProgramPath: (key, path) => put(`/settings/tools/programs/${enc(key)}`, { path }),
    clearProgramPath: key => del(`/settings/tools/programs/${enc(key)}`),
    agents: () => get('/agents'),
    setAgent: (key, body) => put(`/settings/agents/${enc(key)}`, body),
    allowedFolders: () => get('/settings/folders'),
    addAllowedFolder: (path, access = 'full') => post('/settings/folders', { path, access }),
    setFolderAccess: (path, access) => patch('/settings/folders', { path, access }),
    removeAllowedFolder: path => call('DELETE', '/settings/folders', undefined, { path }),
    tracingSettings: () => get('/settings/tracing'),
    setSentrySettings: dsn => put('/settings/tracing/sentry', { dsn }),
    clearSentrySettings: () => del('/settings/tracing/sentry'),
    setLangfuseSettings: body => put('/settings/tracing/langfuse', body),
    clearLangfuseSettings: () => del('/settings/tracing/langfuse'),
    profile: () => get('/profile'),
    setOwner: (name, aliases = []) => put('/profile/owner', { name, aliases }),
    // bots and tasks
    bots: () => get('/bots'),
    bot: id => get(`/bots/${enc(id)}`),
    createBot: body => post('/bots', body),
    patchBot: (id, body) => call('PATCH', `/bots/${enc(id)}`, body),
    // A task joins the bot's current conversation (or the one named); a routine passes conversation: false.
    // designComments: notes on elements of the newest design revision, sent only when there are some.
    // uploads: ids of files sent with the message (POST /uploads), sent only when there are some.
    startTask: (botId, task, { conversationId, conversation = true, protected: block, designComments, route, answersTo, redoOf, uploads, designPage } = {}) =>
      post(`/bots/${enc(botId)}/tasks`, { task, ...(conversationId ? { conversation_id: conversationId } : {}), conversation, ...(block ? { protected: block } : {}), ...(designComments?.length ? { design_comments: designComments } : {}), ...(route ? { route } : {}), ...(answersTo ? { answers_to: answersTo } : {}), ...(redoOf ? { redo_of: redoOf } : {}), ...(uploads?.length ? { uploads } : {}), ...(designPage ? { design_page: designPage } : {}) }),
    // files added to a chat message before it is sent: one request per file, the bytes as base64
    upload: (name, data) => post('/uploads', { name, data }),
    removeUpload: id => del(`/uploads/${enc(id)}`),
    uploadUrl: id => signUrl(`${base}/uploads/${enc(id)}`),
    // conversations
    conversations: botId => get(`/bots/${enc(botId)}/conversations`),
    designs: () => get('/designs'),  // every design made in a studio bot's conversation, newest first
    recentConversations: (limit = 5) => get(`/conversations?limit=${enc(limit)}`),  // newest one-to-one, across bots
    conversation: id => get(`/conversations/${enc(id)}`),
    newConversation: botId => post(`/bots/${enc(botId)}/conversations`),
    designSystems: async () => (await get('/design-systems'))?.design_systems ?? [],  // [{slug, name, source: 'shipped' | 'yours', summary}]
    setDesignSystem: (convId, slug) => put(`/conversations/${enc(convId)}/design-system`, { slug: slug ?? null }),
    designSlots: (convId, page) => get(`/conversations/${enc(convId)}/design/slots${page ? `?page=${enc(page)}` : ''}`),
    // the design is a path segment, so the signature names it; `studio=1` is added after signing. The pane's frame
    // takes the address unsigned and signs it when the frame is made (design.js `signedFrameUrl`).
    designPageAddress: (convId, design, version, page) => `${base}/conversations/${enc(convId)}/design/${enc(design)}/v/${enc(version)}/${enc(page)}`,
    designPageUrl: (convId, design, version, page) => signUrl(`${base}/conversations/${enc(convId)}/design/${enc(design)}/v/${enc(version)}/${enc(page)}`),
    saveDesignChanges: (convId, body) => post(`/conversations/${enc(convId)}/design/changes`, body),
    restoreDesign: (convId, version, newest) => post(`/conversations/${enc(convId)}/design/restore`, { version, newest }),
    designZipUrl: convId => signUrl(`${base}/conversations/${enc(convId)}/design/export.zip`),
    selectConversation: (botId, id) => post(`/bots/${enc(botId)}/conversations/${enc(id)}/current`),
    conversationAttachmentUrl: (convId, attId) => signUrl(`${base}/conversations/${enc(convId)}/attachments/${enc(attId)}`),
    // a single-use token that opens one attachment (conversation or room) with its scripts' network reach; the viewer asks on the user's click
    openToken: async attUrl => {
      if (typeof attUrl !== 'string' || !attUrl.startsWith(base + '/')) throw new HarnessError(0, 'That file is not served by the harness.');
      // the page's URL for the file carries exp and sig; the POST goes to the bare route with the bearer
      return (await post(`${attUrl.slice(base.length).split('?')[0]}/open`))?.token || '';
    },
    mediaConsent: async urls => (await post('/media/consent', { urls }))?.tokens || {},
    sessions: () => get('/sessions'),
    session: id => get(`/sessions/${enc(id)}`),
    stopSession: id => post(`/sessions/${enc(id)}/stop`),
    resumeSession: id => post(`/sessions/${enc(id)}/resume`),
    wrapUpSession: id => post(`/sessions/${enc(id)}/wrap-up`),
    retrySession: id => post(`/sessions/${enc(id)}/retry`),
    events: (sessionId, onEvent) => stream(`/sessions/${enc(sessionId)}/events`, onEvent),
    // onboarding
    onboardingStart: topics => post('/onboarding/start', topics ? { topics } : undefined),
    onboardingReply: (id, text) => post(`/onboarding/${enc(id)}/reply`, { text }),
    onboarding: id => get(`/onboarding/${enc(id)}`),
    // directory import
    scanDir: dir => post('/vault/scan', { dir }),
    importDir: token => post('/vault/import', { token }),
    importFile: path => post('/vault/import-file', { path }),
    importStatus: id => get(`/vault/import/${enc(id)}`),
    stopImport: id => post(`/vault/import/${enc(id)}/stop`),
    importEvents: (id, onEvent) => stream(`/vault/import/${enc(id)}/events`, onEvent),
    // scope
    scopeCheck: (sessionId, text) => post(`/sessions/${enc(sessionId)}/scope`, { text }),
    scopeConfirm: (sessionId, { task = null, constraints = null } = {}) => post(`/sessions/${enc(sessionId)}/scope/confirm`, { task, constraints }),
    scopeReject: sessionId => post(`/sessions/${enc(sessionId)}/scope/reject`),
    // approvals
    approvals: state => get('/approvals', { state }),
    decide: (id, approved) => post(`/approvals/${enc(id)}/decide`, { approved }),
    // skills and fit
    skills: () => get('/skills'),
    mcps: () => get('/mcps'),
    setMcpKeys: (name, body) => put(`/mcps/${encodeURIComponent(name)}/keys`, body),
    recheckMcp: name => post(`/mcps/${encodeURIComponent(name)}/recheck`),
    clearMcpKey: (name, key) => del(`/mcps/${encodeURIComponent(name)}/keys/${encodeURIComponent(key)}`),
    probeRemoteMcp: body => post('/mcps/remote/probe', body),
    addRemoteMcp: body => post('/mcps/remote', body),
    updateRemoteMcp: (name, body) => patch(`/mcps/remote/${encodeURIComponent(name)}`, body),
    removeRemoteMcp: name => del(`/mcps/remote/${encodeURIComponent(name)}`),
    suggestFit: slug => post(`/skills/${enc(slug)}/fit`),
    fits: state => get('/fits', { state }),
    confirmFit: (fitId, botId) => post(`/fits/${enc(fitId)}/confirm`, { bot_id: botId }),
    denyFit: fitId => post(`/fits/${enc(fitId)}/deny`),
    // rooms
    rooms: () => get('/rooms'),
    createRoom: (name, members) => post('/rooms', { name, members }),
    setRoomMembers: (roomId, members) => put(`/rooms/${enc(roomId)}/members`, { members }),
    postToRoom: (roomId, text, { reply_to = null, author = 'user' } = {}) => post(`/rooms/${enc(roomId)}/posts`, { text, reply_to, author }),
    roomTurn: roomId => get(`/rooms/${enc(roomId)}/turn`),
    orchestrate: (text, { newTopic = false, uploads = [] } = {}) =>
      post('/orchestrate', { text, new_topic: newTopic, ...(uploads.length ? { uploads } : {}) }),
    archiveRoom: (roomId, archived) => put(`/rooms/${enc(roomId)}/archived`, { archived }),
    deleteRoom: roomId => del(`/rooms/${enc(roomId)}`),
    newRoomConversation: roomId => post(`/rooms/${enc(roomId)}/conversations`),
    selectRoomConversation: (roomId, id) => post(`/rooms/${enc(roomId)}/conversations/${enc(id)}/current`),
    attachmentUrl: (roomId, attId) => signUrl(`${base}/rooms/${enc(roomId)}/attachments/${enc(attId)}`),
    // recorder
    recorderStatus: () => get('/recorder/status'),
    startRecording: name => post('/recorder/start', { name }),
    recordAction: body => post('/recorder/actions', body),
    stopRecording: () => post('/recorder/stop'),
    draftSkill: (name, use) => post('/recorder/draft', { name, use }),
    // memory
    memory: namespace => get('/memory', { namespace }),
    recall: (botId, task, sessionId) => get('/memory/recall', { bot: botId, q: task, session_id: sessionId }),
    remember: fact => post('/memory', fact),
    forget: id => del(`/memory/${enc(id)}`),
    promote: (id, body) => post(`/memory/${enc(id)}/promote`, body),
    confirmPromotion: id => post(`/memory/${enc(id)}/promote/confirm`),
    denyPromotion: id => post(`/memory/${enc(id)}/promote/deny`),
    knowledgeUi: () => get('/knowledge/ui'),
    rebuildPreview: () => get('/memory/rebuild'),
    rebuild: () => post('/memory/rebuild'),
    obsidianStatus: () => get('/obsidian/status'),
    saveObsidianSettings: body => put('/obsidian/settings', body),
    refreshObsidian: () => post('/obsidian/refresh'),
    cacheFacts: sessionId => get('/memory/cache', { session_id: sessionId }),
    addCacheFact: (sessionId, text, entities = []) => post('/memory/cache', { text, entities }, { session_id: sessionId }),
    // vault
    vaultUpload: (name, text) => post('/vault/upload', { name, text }),
    ingest: path => post('/vault/ingest', { path }),
    vaultSync: () => get('/vault/sync'),
    rescan: () => post('/vault/rescan'),
    // ledger
    ledger: params => get('/ledger', params),
  };
}
