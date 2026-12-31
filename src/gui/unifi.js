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

export const UNIFI_LIVE_POLL_MS = 15000;

export function formatUptime(seconds) {
  if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return '—';
  const total = Math.max(0, Math.floor(Number(seconds)));
  const d = Math.floor(total / 86400);
  const h = Math.floor((total % 86400) / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (d > 0) return `${d}d ${h}h ${m}m ${s}s`;
  if (h > 0) return `${h}h ${m}m ${s}s`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

export function formatBitrate(bps) {
  if (bps === null || bps === undefined || Number.isNaN(Number(bps))) return '—';
  const n = Math.max(0, Number(bps));
  if (n >= 1e9) return `${(n / 1e9).toFixed(2)} Gbps`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(n >= 1e8 ? 1 : 2)} Mbps`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(n >= 1e5 ? 0 : 1)} Kbps`;
  return `${Math.round(n)} bps`;
}

export function formatBytes(bytes) {
  if (bytes === null || bytes === undefined || Number.isNaN(Number(bytes))) return '—';
  const n = Math.max(0, Number(bytes));
  if (n >= 1e12) return `${(n / 1e12).toFixed(2)} TB`;
  if (n >= 1e9) return `${(n / 1e9).toFixed(n >= 1e11 ? 1 : 2)} GB`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)} MB`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(1)} KB`;
  return `${Math.round(n)} B`;
}

export function deviceKindLabel(kind) {
  switch (kind) {
    case 'gateway': return 'Gateway';
    case 'switch': return 'Switch';
    case 'ap': return 'Access point';
    default: return 'Device';
  }
}

export function totalTraffic(wan) {
  const rx = wan?.rx_bytes ?? null;
  const tx = wan?.tx_bytes ?? null;
  return rx === null || tx === null ? null : Number(rx) + Number(tx);
}

// null means the console did not report it, which is not the same as up to date.
export function updateStatus(upToDate) {
  if (upToDate === true) return { text: 'Up to date', tone: 'ok' };
  if (upToDate === false) return { text: 'Update available', tone: 'warn' };
  return { text: 'Unknown', tone: 'ok' };
}

export function fleetUpdateStatus(snap) {
  if (!snap?.devices_total) return { text: '—', tone: 'ok' };
  const n = snap.devices_updatable || 0;
  if (n > 0) return { text: `${n} update${n === 1 ? '' : 's'}`, tone: 'warn' };
  return updateStatus(snap.devices_update_unknown > 0 ? null : true);
}

export function liveState({ online, snap, failed }) {
  if (!online) return 'Offline';
  if (failed) return snap ? 'Stale' : 'Unavailable';
  return snap ? 'Live' : 'Connecting';
}

// The filter chips only show for lists longer than this, and only for kinds in the list.
export const DEVICE_FILTER_MIN = 3;

export function activeDeviceFilter(devices, filter) {
  return devices.length >= DEVICE_FILTER_MIN && devices.some(d => d.kind === filter) ? filter : 'all';
}

export function protectCameraUrl(status, cameraId) {
  const host = String(status?.host || '').trim();
  const id = String(cameraId || '').trim();
  if (!host || !id) return '';
  const safeHost = host.includes(':') && !host.startsWith('[') ? `[${host}]` : host;
  const port = Number(status?.port);
  const portPart = Number.isInteger(port) && port > 0 && port !== 443 ? `:${port}` : '';
  return `https://${safeHost}${portPart}/protect/devices/${encodeURIComponent(id)}`;
}

export function buildStepChartPaths(samples, width = 320, height = 76) {
  const list = Array.isArray(samples) ? samples.filter(Boolean) : [];
  if (list.length === 0) {
    return { rxLine: '', rxArea: '', txLine: '', txArea: '', maxBps: 0 };
  }
  const padTop = 6;
  const baseline = height - 2;
  const usableH = Math.max(8, baseline - padTop);
  const maxBps = Math.max(
    1000,
    ...list.map(s => Math.max(Number(s.rx_bps || 0), Number(s.tx_bps || 0))),
  );

  const yFor = bps => {
    const clamped = Math.max(0, Number(bps || 0));
    const ratio = clamped / maxBps;
    return Number((baseline - ratio * usableH).toFixed(1));
  };

  const makeSeries = key => {
    const pts = list.length === 1 ? [list[0], list[0]] : list;
    const stepW = width / pts.length;
    // Each run of known samples is its own shape, so an unknown sample leaves a gap.
    const runs = [];
    let run = null;
    for (let i = 0; i < pts.length; i += 1) {
      const bps = pts[i][key] ?? null;
      if (bps === null) { run = null; continue; }
      const x0 = Number((i * stepW).toFixed(1));
      const x1 = Number(((i + 1) * stepW).toFixed(1));
      const y = yFor(bps);
      if (run) {
        run.line += ` V ${y} H ${x1}`;
      } else {
        run = { x0, line: `M ${x0} ${y} H ${x1}` };
        runs.push(run);
      }
    }
    return {
      line: runs.map(r => r.line).join(' '),
      area: runs.map(r => `${r.line} V ${baseline} H ${r.x0} Z`).join(' '),
    };
  };

  const rx = makeSeries('rx_bps');
  const tx = makeSeries('tx_bps');
  return {
    rxLine: rx.line,
    rxArea: rx.area,
    txLine: tx.line,
    txArea: tx.area,
    maxBps,
  };
}
