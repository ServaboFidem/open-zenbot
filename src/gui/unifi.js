// Pure helpers and copy for Settings > Connected apps > UniFi and the UniFi page.

export const UNIFI_LINE = 'Monitor your local UniFi OS console (Network and Protect) read-only, with doorbell ring alerts on your desktop, Sonos speakers, and phone (Telnyx SMS).';
export const UNIFI_STATUS_RETRY_MS = 5000;
export const UNIFI_STREAM_BACKOFF_MS = 2000;
export const UNIFI_STREAM_MAX_BACKOFF_MS = 30000;

export function showsUnifi(status) {
  return !!(status && status.active);
}

export function isUnifiAuthError(err, signedOut = false) {
  return Boolean(signedOut || err?.status === 401);
}

export function applyUnifiStatusResult(prev, { ok, status, error, signedOut = false }) {
  if (ok) {
    return { status, unread: Number(status?.unread_alerts || 0), retry: false };
  }
  return {
    status: prev?.status ?? null,
    unread: Number(prev?.unread || 0),
    retry: !isUnifiAuthError(error, signedOut),
  };
}

export function scheduleSerialPoll(fn, delayMs, { setTimer = setTimeout, clearTimer = clearTimeout } = {}) {
  let alive = true;
  let timer = null;
  const arm = () => {
    if (!alive) return;
    timer = setTimer(async () => {
      timer = null;
      try { await fn(); } finally { arm(); }
    }, delayMs);
  };
  arm();
  return () => {
    alive = false;
    if (timer !== null) { clearTimer(timer); timer = null; }
  };
}

export function subscribeUnifiEvents({
  subscribe,
  onEvent,
  onOpen,
  isSignedOut,
  baseDelayMs = UNIFI_STREAM_BACKOFF_MS,
  maxDelayMs = UNIFI_STREAM_MAX_BACKOFF_MS,
  setTimer = setTimeout,
  clearTimer = clearTimeout,
  now = Date.now,
}) {
  if (typeof subscribe !== 'function') return () => {};
  let alive = true;
  let attempt = 0;
  let retryTimer = null;
  let stopCurrent = null;

  function connect() {
    if (!alive || isSignedOut?.()) return;
    const openedAt = now();
    let sawEvent = false;
    let ended = false;
    const stop = subscribe(ev => {
      if (!alive || ended || !ev || ev.kind === 'stream_error') return;
      if (ev.kind === 'connected') {
        onOpen?.();
        return;
      }
      if (ev.kind === 'end') {
        ended = true;
        stopCurrent = null;
        if (ev.state === 'auth' || isSignedOut?.()) return;
        if (sawEvent || (now() - openedAt) >= maxDelayMs) attempt = 0;
        const delay = Math.min(maxDelayMs, baseDelayMs * (2 ** attempt));
        attempt += 1;
        retryTimer = setTimer(() => { retryTimer = null; connect(); }, delay);
        return;
      }
      sawEvent = true;
      attempt = 0;
      onEvent?.(ev);
    });
    if (!alive) { stop?.(); return; }
    if (!ended) stopCurrent = stop || null;
  }

  connect();
  return () => {
    alive = false;
    if (retryTimer !== null) { clearTimer(retryTimer); retryTimer = null; }
    stopCurrent?.();
    stopCurrent = null;
  };
}

export function watcherLabel(status) {
  if (!status?.active) return 'Inactive';
  if (!status.doorbell_watch) return 'Paused';
  switch (status.watcher_state) {
    case 'watching': return 'Watching';
    case 'connecting': return 'Connecting…';
    case 'unavailable': return 'Protect unavailable';
    case 'error': return status.watcher_error ? `Error (${status.watcher_error})` : 'Error';
    default: return 'Off';
  }
}

export function hostError(value) {
  const host = String(value ?? '').trim();
  if (!host) return '';
  if (host.length > 253 || /[\s/\\?#@]/.test(host)) {
    return 'Enter a valid local IP address or hostname (no https:// or path).';
  }
  return '';
}

export function portError(value) {
  if (value === '' || value === null || value === undefined) return '';
  const n = Number(value);
  if (!Number.isInteger(n) || n < 1 || n > 65535) {
    return 'Port must be a whole number from 1 to 65535.';
  }
  return '';
}

export function errorLine(err) {
  return err?.message || 'Could not reach UniFi settings.';
}

export function doorbellBannerText(event) {
  if (!event) return '';
  return event.summary || `Doorbell rang at ${event.device_name || 'your door'}.`;
}

export function channelLabel(channel, outcome) {
  const names = { desktop: 'Desktop', sonos: 'Sonos', sms: 'SMS' };
  const label = names[channel] || channel;
  switch (outcome) {
    case 'sent': return `${label}: sent`;
    case 'queued': return `${label}: notified`;
    case 'off': return `${label}: off`;
    case 'unavailable': return `${label}: unavailable`;
    case 'not_configured': return `${label}: not set up`;
    case 'capped': return `${label}: daily limit`;
    case 'volume_zero': return `${label}: volume 0`;
    case 'duplicate': return `${label}: skipped (duplicate)`;
    case 'failed': return `${label}: failed`;
    default: return outcome ? `${label}: ${outcome}` : label;
  }
}

export function formatAlertTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}
