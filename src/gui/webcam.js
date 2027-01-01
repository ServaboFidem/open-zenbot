// Pure helpers for the Webcam & facial recognition UI.

export const WEBCAM_LINE = 'Use a local webcam with on-device YuNet + SFace facial recognition to detect who is at your desk and greet you when you return. Frames and face embeddings never leave this computer.';

export function showsWebcam(status) {
  return Boolean(status?.enabled);
}

export function watcherLabel(state) {
  switch (state) {
    case 'watching': return 'Watching';
    case 'models_missing': return 'Models needed';
    case 'error': return 'Camera error';
    default: return 'Off';
  }
}

export function watcherColor(state) {
  switch (state) {
    case 'watching': return 'success';
    case 'models_missing': return 'warning';
    case 'error': return 'danger';
    default: return 'subtle';
  }
}

export function modelProgressText(models) {
  if (!models) return 'Not checked';
  const mb = n => `${(Number(n || 0) / (1024 * 1024)).toFixed(1)} MB`;
  if (models.state === 'ready') return `Installed (${mb(models.total)})`;
  if (models.state === 'downloading') {
    const pct = models.total > 0 ? Math.min(100, Math.round((models.done / models.total) * 100)) : 0;
    return `Downloading… ${pct}% (${mb(models.done)} / ${mb(models.total)})`;
  }
  if (models.state === 'failed') return `Download failed (${models.error || 'error'})`;
  return `Not downloaded (${mb(models.total)})`;
}

export function presenceBannerText(ev) {
  if (!ev) return '';
  return ev.summary || `Welcome back, ${ev.person_name || 'there'}!`;
}

export function presenceSummaryLine(present, unknownFaces = 0) {
  const names = (Array.isArray(present) ? present : []).map(p => p.name).filter(Boolean);
  const unk = Number(unknownFaces || 0);
  if (!names.length && !unk) return 'No one detected at the desk.';
  const parts = [];
  if (names.length) parts.push(`${names.join(', ')} ${names.length === 1 ? 'is' : 'are'} here`);
  if (unk > 0) parts.push(`${unk} unrecognized ${unk === 1 ? 'face' : 'faces'}`);
  return `${parts.join(' · ')}.`;
}

export function formatConfidence(score) {
  const n = Number(score);
  if (!Number.isFinite(n) || n <= 0) return '';
  return `${Math.round(n * 100)}%`;
}

export function formatDuration(seconds) {
  const s = Math.max(0, Math.round(Number(seconds || 0)));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  const rem = m % 60;
  return rem ? `${h}h ${rem}m` : `${h}h`;
}

export function eventBadge(kind) {
  switch (kind) {
    case 'first_today': return { label: 'First today', color: 'brand' };
    case 'welcome_back': return { label: 'Returned', color: 'success' };
    case 'person_away': return { label: 'Away', color: 'subtle' };
    case 'test_greeting': return { label: 'Test', color: 'informative' };
    default: return { label: kind || 'Event', color: 'subtle' };
  }
}

export function errorLine(err, fallback = 'Request failed.') {
  if (!err) return fallback;
  const msg = typeof err === 'string' ? err : err.message;
  return msg && msg.trim() ? msg.trim() : fallback;
}
