// What the main process sends to GlitchTip (Sentry's beforeSend, beforeSendTransaction and beforeBreadcrumb): every
// string anywhere in an event, a transaction (its spans) or a breadcrumb loses a signed URL's fields (exp, sig, open,
// ok), any `#token=` fragment and any bearer; an Authorization or Cookie header loses its value. The same rules as
// src/gui/telemetry-scrub.js (the renderer) and src/harness/telemetry.py; tests/gui/telemetry-scrub.test.mjs runs one
// case list over both scrubbers. Never throws: an odd shape is sent as it came.
const SIGNED = /(?<![^?&])(exp|sig|open|ok)=[^&#\s"']*/g;
const FRAGMENT = /#token=[^&\s"']*/g;
const BEARER = /\bBearer\s+[A-Za-z0-9._~+/=-]+/gi;
const CREDENTIAL_HEADERS = new Set(['authorization', 'proxy-authorization', 'cookie', 'set-cookie']);

function scrubText(s) {
  return s.replace(SIGNED, '$1=[filtered]').replace(FRAGMENT, '#token=[filtered]').replace(BEARER, 'Bearer [filtered]');
}

function walk(v, seen) {
  if (typeof v === 'string') return scrubText(v);
  if (v === null || typeof v !== 'object') return v;
  if (seen.has(v)) return '[cycle]';
  seen.add(v);
  if (Array.isArray(v)) return v.map(x => walk(x, seen));
  const proto = Object.getPrototypeOf(v);
  if (proto !== Object.prototype && proto !== null) return v;
  const out = {};
  for (const [k, x] of Object.entries(v)) out[k] = CREDENTIAL_HEADERS.has(k.toLowerCase()) ? '[filtered]' : walk(x, seen);
  return out;
}

const scrub = v => { try { return walk(v, new WeakSet()); } catch { return v; } };

const scrubEvent = event => scrub(event);
const scrubBreadcrumb = crumb => scrub(crumb);

module.exports = { scrubText, scrubEvent, scrubBreadcrumb };
