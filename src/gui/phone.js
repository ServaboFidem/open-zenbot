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
