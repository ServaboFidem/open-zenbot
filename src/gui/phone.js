import qrcode from 'qrcode-generator';

// Decisions for Settings > Phone (PhoneSettings.jsx): plain functions, tested by node.
export const SECTION_NOTE = "Any device signed in to your tailnet can reach this address. It still needs a paired phone's sign-in.";
export const DESKTOP_LINE = "The desktop app's own sign-in ends when ZenBot quits: restart ZenBot to end it.";

// The switch is offered from off, on and funnel (the harness refuses what it cannot do, with a sentence). Anything
// else needs a fix made outside ZenBot first.
export const canSwitch = state => state === 'off' || state === 'on' || state === 'funnel';

// The switch reads on while serve is on, and in funnel too: there a click sends off, the only way out ZenBot offers
// (the harness switches off only its own handler).
export const switchedOn = state => state === 'on' || state === 'funnel';

// ZenBot is served on its own HTTPS port (Settings > Phone, default 8443) so it can sit beside other `tailscale serve`
// handlers. The harness's sentences, word for word (src/tailscale/service.py, routes.py).
export const PORT_BUSY = 'Turn off Reach ZenBot from your phone first.';
export const BAD_PORT = 'Pick a port from 1 to 65535.';

// The sentence a typed port is refused with, or null: digits only, no leading zero, 1 to 65535.
export function portProblem(text) {
  const t = String(text ?? '').trim();
  if (!/^[1-9][0-9]{0,4}$/.test(t) || Number(t) > 65535) return BAD_PORT;
  return null;
}

// The port changes only while ZenBot's handler is not on (the harness refuses it in on and in funnel on its own handler).
export const canChangePort = state => state !== 'on' && state !== 'funnel';

// The host a phone pairs with: the tailnet name, with the port unless it is 443.
/** The port draft to keep once a save of `submitted` worked: a newer draft typed meanwhile stays. */
export const keptPortDraft = (current, submitted) => (current === submitted ? null : current);
export const pairHost = (name, port) => (port && port !== 443 ? `${name}:${port}` : name);

export const pairLink = (host, code) => `openzenbot-pair:v1?host=${encodeURIComponent(host)}&code=${encodeURIComponent(code)}`;

export const curlLine = (address, code) =>
  `curl -X POST ${address}phones/pair -H "Content-Type: application/json" -d '{"code":"${code}","name":"My phone"}'`;

// The QR code as rows of dark (true) and light (false) modules.
export function qrModules(text) {
  const qr = qrcode(0, 'M');
  qr.addData(String(text));
  qr.make();
  const n = qr.getModuleCount();
  return Array.from({ length: n }, (_, r) => Array.from({ length: n }, (_, c) => qr.isDark(r, c)));
}

// "9:58 left", or '' once the time has passed or cannot be read.
export function countdown(expiresAt, now) {
  const t = Date.parse(expiresAt);
  if (!Number.isFinite(t)) return '';
  const s = Math.ceil((t - now) / 1000);
  if (s <= 0) return '';
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} left`;
}

export const expiresLine = phone => `Signs out if unused after ${new Date(phone.expires_at).toLocaleDateString()}`;

export const pollMs = pairing => (pairing && pairing.live ? 3000 : 30000);

// Making and cancelling the pairing code, one at a time. `view` is the section: alive(), show(code or null),
// error(e), busy(label or ''), reload(). Make stays busy until its code is shown (so a second click starts
// nothing and a late answer cannot replace a newer code); a code that arrives after the section has gone is voided.
// Cancel takes the code off screen only once the harness has voided it: on a failure the code and its Cancel stay,
// with the error, so it can be tried again. A failed Make shows its error and can be tried again.
export function createCodeActions(phones, view) {
  let out = false;  // a make or cancel is under way: until its answer is applied, another starts nothing
  async function run(label, fn, apply) {
    if (out) return null;
    out = true;
    view.busy(label); view.error('');
    let value, failed = false;
    try { value = await fn(); } catch (e) { failed = true; if (view.alive()) view.error(e); }
    try {
      if (!view.alive()) return apply(value, failed, false);
      const r = apply(value, failed, true);
      view.busy('');
      return r;
    } finally {
      out = false;
      if (view.alive()) await view.reload();
    }
  }
  return {
    make: () => run('code', () => phones.makeCode(), (code, failed, alive) => {
      if (failed || !code) return null;
      if (!alive) { phones.voidCode().catch(() => {}); return null; }  // the section went while the code was made
      view.show(code);
      return code;
    }).then(r => r ?? null),
    cancel: () => run('void', () => phones.voidCode(), (_, failed, alive) => {
      if (!failed && alive) view.show(null);
      return !failed;
    }).then(r => r ?? false),
  };
}
