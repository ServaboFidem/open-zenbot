// Pure helpers and copy for Settings > Connected apps > UniFi and the UniFi page.

export const UNIFI_LINE = 'Monitor your local UniFi OS console (Network and Protect) read-only, with doorbell ring alerts on your desktop, Sonos speakers, and phone (Telnyx SMS).';

export function showsUnifi(status) {
  return !!(status && status.active);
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
