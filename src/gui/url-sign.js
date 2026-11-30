// Signs the harness URLs the browser fetches by itself (<img>, <video>, <iframe>).
// Must agree byte for byte with src/harness/auth.py (ApiAuth._mac, SIGNED_ROUTES).
import { hmac } from '@noble/hashes/hmac';
import { sha256 } from '@noble/hashes/sha256';

export const WINDOW_S = 21600;

// Also in src/harness/auth.py and src/electron/harness-auth.cjs: tests/fixtures/signed_routes.json checks all three.
export const SIGNED_ROUTES = [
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

const enc = new TextEncoder();
let key = null;

export function setSigningKey(token) {
  key = token ? hmac(sha256, enc.encode(token), enc.encode('openzenbot-url-v1')) : null;
}

export function isSignedRoute(path) {
  return SIGNED_ROUTES.some(re => re.test(path));
}

function b64url(bytes) {
  let s = '';
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function signUrl(url, nowMs = Date.now()) {
  if (!key) return url;
  let u;
  try { u = new URL(url); } catch { return url; }  // relative or malformed: nothing to sign, never throw
  let path;
  try { path = decodeURIComponent(u.pathname); } catch { return url; }
  if (!isSignedRoute(path)) return url;
  const exp = (Math.floor(nowMs / 1000 / WINDOW_S) + 2) * WINDOW_S;
  const resource = path === '/media'
    ? 'url=' + (u.searchParams.get('url') ?? '') + '&ok=' + (u.searchParams.get('ok') ?? '')
    : '';
  const msg = 'GET\n' + path + '\n' + resource + '\n' + exp;
  u.searchParams.set('exp', String(exp));
  u.searchParams.set('sig', b64url(hmac(sha256, key, enc.encode(msg))));
  return u.toString();
}
