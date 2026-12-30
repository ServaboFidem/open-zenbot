// Desktop notification poller for UniFi Protect doorbell rings.
// Mirrors src/electron/arrival.cjs: keeps the last 100 notified event IDs in userData so restarts never
// repeat a ring notification, skips stale events older than 5 minutes on the very first run, and stays
// silent whenever the harness gate is closed or unreachable.
const KEEP = 100;
const STALE_MS = 5 * 60 * 1000;

function createUnifiAlerts({ get, headers = () => null, show, load = () => null, save = () => {}, now = Date.now }) {
  let ids; // undefined until read
  async function poll() {
    const reqHeaders = headers();
    if (!reqHeaders) return;
    let res;
    try { res = await get('/unifi/events?unread=1&kind=doorbell_ring&limit=5', reqHeaders); } catch { return; }
    if (!res?.notify_desktop) return;
    const events = Array.isArray(res.events) ? res.events : [];
    if (!events.length) return;
    if (ids === undefined) { try { ids = load(); } catch { ids = null; } }
    const first = !Array.isArray(ids);
    if (first) ids = [];
    let changed = false;
    // Notify oldest-first so rapid rings read in order
    for (const ev of [...events].reverse()) {
      if (!ev?.id || ids.includes(ev.id)) continue;
      const made = Date.parse(ev.occurred_at || '');
      const stale = first && Number.isFinite(made) && now() - made > STALE_MS;
      ids = [...ids, ev.id].slice(-KEEP);
      changed = true;
      if (stale) continue;
      show({ title: 'Doorbell', body: ev.summary || `Doorbell rang at ${ev.device_name || 'your door'}.`, eventId: ev.id });
    }
    if (changed) {
      try { save(ids); } catch { /* an unsaved id may notify again after restart */ }
    }
  }
  return { poll };
}

module.exports = { createUnifiAlerts, STALE_MS };
