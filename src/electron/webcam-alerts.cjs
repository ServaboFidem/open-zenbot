// Desktop notification poller for webcam welcome-back presence alerts.
// Mirrors src/electron/unifi-alerts.cjs: keeps the last 100 notified event IDs in userData so restarts never
// repeat a greeting notification, skips stale events older than 5 minutes on the very first run, and stays
// silent whenever the harness gate is closed or unreachable.
const KEEP = 100;
const STALE_MS = 5 * 60 * 1000;

function createWebcamAlerts({ get, headers = () => null, show, load = () => null, save = () => {}, now = Date.now }) {
  let ids;
  async function poll() {
    const reqHeaders = headers();
    if (!reqHeaders) return;
    let res;
    try { res = await get('/webcam/events?unread=1&limit=5', reqHeaders); } catch { return; }
    if (!res?.notify_desktop) return;
    const events = Array.isArray(res.events) ? res.events : [];
    if (!events.length) return;
    if (ids === undefined) { try { ids = load(); } catch { ids = null; } }
    const first = !Array.isArray(ids);
    if (first) ids = [];
    let changed = false;
    for (const ev of [...events].reverse()) {
      if (!ev?.id || ids.includes(ev.id)) continue;
      if (ev.kind !== 'welcome_back' && ev.kind !== 'first_today' && ev.kind !== 'test_greeting') continue;
      const made = Date.parse(ev.occurred_at || '');
      const stale = first && Number.isFinite(made) && now() - made > STALE_MS;
      ids = [...ids, ev.id].slice(-KEEP);
      changed = true;
      if (stale) continue;
      show({
        title: 'ZenBot',
        body: ev.summary || `Welcome back, ${ev.person_name || 'there'}!`,
        eventId: ev.id,
      });
    }
    if (changed) {
      try { save(ids); } catch { /* an unsaved id may notify again after restart */ }
    }
  }
  return { poll };
}

module.exports = { createWebcamAlerts, STALE_MS };
