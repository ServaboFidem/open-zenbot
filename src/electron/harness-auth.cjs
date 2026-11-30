// The harness's sign-in token, held by the main process only: made once per Electron run, handed to each harness it
// starts on stdin, sent as a bearer on every call the main process makes, and used to sign the URLs a window it makes
// fetches by itself. Must agree with src/gui/url-sign.js and src/harness/auth.py. The token never goes in an
// environment, a command line, a URL, a log or an error message.
const crypto = require('node:crypto');

const WINDOW_S = 21600;
const STDIN_WAIT_MS = 2000;

// Also in src/harness/auth.py and src/gui/url-sign.js: tests/fixtures/signed_routes.json checks all three.
const SIGNED_ROUTES = [
  /^\/media$/,
  /^\/conversations\/[^/]+\/attachments\/[^/]+$/,
  /^\/rooms\/[^/]+\/attachments\/[^/]+$/,
  /^\/uploads\/[^/]+$/,
  /^\/discover\/images\/[^/]+$/,
  /^\/discover\/events\/[^/]+\/image$/,
  /^\/music\/covers\/[^/]+$/,
  /^\/conversations\/[^/]+\/design\/export\.zip$/,
  /^\/conversations\/[^/]+\/design\/[^/]+\/v\/[^/]+\/[^/]+$/,
];

const isSignedRoute = path => SIGNED_ROUTES.some(re => re.test(path));

const makeToken = () => crypto.randomBytes(32).toString('base64url');

const authHeaders = token => ({ Authorization: `Bearer ${token}` });

/** `url` with `exp` and `sig` added when it is one of the signed routes; anything else (or unparsable) as it came. */
function signUrl(token, url, nowMs = Date.now()) {
  let u, p;
  try { u = new URL(url); p = decodeURIComponent(u.pathname); } catch { return url; }
  if (!token || !isSignedRoute(p)) return url;
  const key = crypto.createHmac('sha256', Buffer.from(token, 'utf8')).update('openzenbot-url-v1').digest();
  const exp = (Math.floor(nowMs / 1000 / WINDOW_S) + 2) * WINDOW_S;
  const resource = p === '/media' ? `url=${u.searchParams.get('url') ?? ''}&ok=${u.searchParams.get('ok') ?? ''}` : '';
  u.searchParams.set('exp', String(exp));
  u.searchParams.set('sig', crypto.createHmac('sha256', key).update(`GET\n${p}\n${resource}\n${exp}`, 'utf8').digest('base64url'));
  return u.toString();
}

// What a harness started with --token-stdin prints on stdout once it is listening (src/harness/main.py ready_line):
// the prefix and an HMAC of the port under the run's token, so only the holder of the token can print it, and it says
// nothing of the token. Must agree with src/harness/auth.py ready_proof.
const READY_PREFIX = 'openzenbot-ready ';
const readyProof = (token, port) => crypto.createHmac('sha256', Buffer.from(String(token), 'utf8')).update(`openzenbot-ready-v1\n${port}`, 'utf8').digest('base64url');

/**
 * The one gate every main-process caller of the harness asks before it sends the bearer or signs a URL. It is open
 * only while a holder holds it: in the installed app our own harness child, from the moment it is established
 * (spawned by this run, said on its stdout that it is listening, and answered our token) until it exits or is being
 * stopped (harness-process.cjs opens and closes it); in developer mode the harness the dev script started with this
 * token ('dev', opened once the token is read). close(holder) is ignored for any other holder, so an old child's
 * late exit cannot shut a newer child's gate. headers() is the bearer headers or null; token() the token or ''.
 */
function createGate(getToken) {
  let holder = null;
  const live = () => (holder !== null ? String(getToken() || '') : '');
  return {
    open(h) {
      if (h === undefined || h === null) throw new Error('a gate is opened by a holder');
      holder = h;
    },
    close(h) { if (holder === h) holder = null; },
    headers() { const t = live(); return t ? authHeaders(t) : null; },
    token: live,
  };
}

const TOKEN_FILE = /^dev-token-[0-9a-f]{32}$/;
const FILE_FLAG = '--zen-token-file=';

/**
 * The one-time fallback file of developer mode: `--zen-token-file=<path>` names a file directly inside `settingsDir`
 * called dev-token-<32 hex>, a regular file and not a link. Reads its first line and deletes it. Any failed check
 * answers '' and leaves the file alone. Nothing about the path or the contents is logged.
 */
function tokenFromFile({ argv, fs, settingsDir }) {
  try {
    const arg = (argv || []).find(a => typeof a === 'string' && a.startsWith(FILE_FLAG));
    if (!arg || !fs || !settingsDir) return '';
    const path = require('node:path');
    const file = path.resolve(arg.slice(FILE_FLAG.length));
    if (!TOKEN_FILE.test(path.basename(file))) return '';
    if (fs.realpathSync(path.dirname(file)) !== fs.realpathSync(settingsDir)) return '';
    if (!fs.lstatSync(file).isFile()) return '';
    const text = fs.readFileSync(file, 'utf8');
    fs.unlinkSync(file);
    return text.replace(/^\uFEFF/, '').split(/\r?\n/)[0].trim();
  } catch { return ''; }
}

/**
 * Developer mode: scripts/dev.* start Electron with the token on stdin, one line. Answers it, or '' when none comes
 * within 2 s (a terminal, a closed stdin, nothing written). A leading BOM is dropped. With nothing on stdin, the
 * `--zen-token-file=` fallback is tried (see tokenFromFile).
 */
async function devToken({ stdin, waitMs = STDIN_WAIT_MS, argv, fs, settingsDir } = {}) {
  const line = await stdinLine(stdin, waitMs);
  return line || tokenFromFile({ argv, fs, settingsDir });
}

function stdinLine(stdin, waitMs) {
  return new Promise(resolve => {
    if (!stdin || stdin.isTTY || typeof stdin.on !== 'function') { resolve(''); return; }
    let buf = '';
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      for (const [ev, fn] of listeners) stdin.removeListener(ev, fn);
      try { stdin.pause(); } catch { /* nothing to pause */ }
      resolve(buf.replace(/^\uFEFF/, '').split(/\r?\n/)[0].trim());
    };
    const onData = chunk => {
      buf += String(chunk);
      if (/\n/.test(buf)) finish();
    };
    const listeners = [['data', onData], ['end', finish], ['error', finish], ['close', finish]];
    const timer = setTimeout(finish, waitMs);
    if (typeof stdin.setEncoding === 'function') stdin.setEncoding('utf8');
    for (const [ev, fn] of listeners) stdin.on(ev, fn);
  });
}

module.exports = { makeToken, signUrl, authHeaders, devToken, isSignedRoute, SIGNED_ROUTES, WINDOW_S, READY_PREFIX, readyProof, createGate };
