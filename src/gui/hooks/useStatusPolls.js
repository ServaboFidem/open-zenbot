import { useEffect, useRef, useState } from 'react';
import { showsNav } from '../mail.js';
import { showsSonos } from '../sonos-panel.js';
import { showsUnifi } from '../unifi.js';
import { createLatest, waitingCount } from '../skilltuner.js';
import { retiredMoves } from '../retired-models.js';
import { weeklyArrival } from '../music/helpers.js';

const TUNER_POLL_MS = 15000;
const RETIRED_POLL_MS = 60000;

/**
 * Manages background status polling for AgentMail, Sonos, UniFi, Music digests, SkillTuner, and retired models.
 */
export function useStatusPolls({ api, online, page, setPage, navigate }) {
  const [mailStatus, setMailStatus] = useState(null);
  const mailOn = showsNav(mailStatus);
  const [sonosStatus, setSonosStatus] = useState(null);
  const sonosOn = showsSonos(sonosStatus);
  const [unifiStatus, setUnifiStatus] = useState(null);
  const unifiOn = showsUnifi(unifiStatus);
  const [unifiAlert, setUnifiAlert] = useState(null);
  const [unifiUnread, setUnifiUnread] = useState(0);
  const [musicStatus, setMusicStatus] = useState(null);
  const [arrival, setArrival] = useState(null);
  const [arrivalDismissed, setArrivalDismissed] = useState([]);
  const [musicKey, setMusicKey] = useState(0);

  const [tunerPending, setTunerPending] = useState(0);
  const tunerReads = useRef(createLatest()).current;
  const [retired, setRetired] = useState([]);
  const retiredReads = useRef(createLatest()).current;

  useEffect(() => { if (page === 'AgentMail' && !mailOn) setPage('Overview'); }, [page, mailOn, setPage]);
  useEffect(() => { if (page === 'Sonos' && sonosStatus && !sonosOn) setPage('Music'); }, [page, sonosStatus, sonosOn, setPage]);
  useEffect(() => { if (page === 'UniFi' && unifiStatus && !unifiOn) setPage('Overview'); }, [page, unifiStatus, unifiOn, setPage]);

  async function refreshMail() {
    try { const st = await api.mail.status(); setMailStatus(st); return st; } catch { setMailStatus(null); return null; }
  }
  async function refreshSonos() {
    try { const st = await api.sonos.status(); setSonosStatus(st); return st; } catch { setSonosStatus(null); return null; }
  }
  async function refreshUnifi() {
    try {
      const st = await api.unifi.status();
      setUnifiStatus(st);
      setUnifiUnread(Number(st?.unread_alerts || 0));
      return st;
    } catch {
      setUnifiStatus(null);
      setUnifiUnread(0);
      return null;
    }
  }
  async function dismissUnifiAlert() {
    const id = unifiAlert?.id;
    setUnifiAlert(null);
    if (id) {
      try {
        const res = await api.unifi.markRead(id);
        setUnifiUnread(Number(res?.unread ?? 0));
      } catch { /* banner stays dismissed for this load */ }
    }
  }
  async function refreshMusic() {
    try { const st = await api.music.status(); setMusicStatus(st); return st; } catch { return null; }
  }
  async function refreshTuner() {
    const t = tunerReads.start();
    let n = 0;
    try { n = waitingCount(await api.tuner.status()); } catch { n = 0; }
    if (tunerReads.fresh(t)) setTunerPending(n);
  }
  async function refreshRetired() {
    const t = retiredReads.start();
    let moves;
    try { moves = retiredMoves(await api.retiredModels()); } catch { return; }
    if (retiredReads.fresh(t)) setRetired(moves);
  }
  async function dismissRetired() {
    retiredReads.bump();
    setRetired([]);
    try { await api.ackRetiredModels(); } catch { /* the next read shows it again */ }
    refreshRetired();
  }

  useEffect(() => {
    if (!online || !unifiOn) return undefined;
    let alive = true;
    api.unifi.events({ unread: true, kind: 'doorbell_ring', limit: 1 }).then(res => {
      if (!alive) return;
      setUnifiUnread(Number(res?.unread ?? 0));
      if (res?.notify_desktop && res?.events?.[0]) setUnifiAlert(res.events[0]);
    }).catch(() => {});
    const stop = api.unifiEvents?.(ev => {
      if (!alive || !ev || ev.kind === 'end' || ev.kind === 'stream_error') return;
      if (ev.kind === 'doorbell_ring' && !ev.read_at) {
        if (ev.channels?.desktop === 'queued') setUnifiAlert(ev);
        setUnifiUnread(u => Math.max(u, 1));
      }
      refreshUnifi();
    });
    return () => { alive = false; stop?.(); };
  }, [api, online, unifiOn]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!online || !unifiOn || unifiStatus?.watcher_state !== 'connecting') return undefined;
    const t = setInterval(refreshUnifi, 2000);
    return () => clearInterval(t);
  }, [online, unifiOn, unifiStatus?.watcher_state]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!online) { tunerReads.bump(); setTunerPending(0); return undefined; }
    refreshTuner();
    const t = setInterval(refreshTuner, TUNER_POLL_MS);
    return () => clearInterval(t);
  }, [online]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!online) { retiredReads.bump(); setRetired([]); return undefined; }
    refreshRetired();
    const t = setInterval(refreshRetired, RETIRED_POLL_MS);
    return () => clearInterval(t);
  }, [online]); // eslint-disable-line react-hooks/exhaustive-deps

  const unreadCount = musicStatus?.unread;
  useEffect(() => {
    if (!unreadCount) { setArrival(null); return undefined; }
    let alive = true;
    api.music.digests({ limit: 1 }).then(list => {
      const a = weeklyArrival(list?.[0]);
      if (alive) setArrival(a && !arrivalDismissed.includes(a.id) ? a : null);
    }).catch(() => {});
    return () => { alive = false; };
  }, [api, unreadCount, arrivalDismissed]);

  async function markArrivalRead() {
    const id = arrival?.id;
    setArrivalDismissed(d => [...d, id]);
    if (id) {
      try { await api.music.markRead(id); } catch { /* the banner stays dismissed for this load */ }
      refreshMusic();
    }
  }

  useEffect(() => {
    const sub = window.openzenbot?.onOpenMusic;
    if (typeof sub !== 'function') return undefined;
    return sub(() => { setMusicKey(k => k + 1); navigate('Music'); });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const sub = window.openzenbot?.onOpenUnifi;
    if (typeof sub !== 'function') return undefined;
    return sub(() => navigate('UniFi'));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return {
    mailStatus,
    setMailStatus,
    mailOn,
    refreshMail,
    sonosStatus,
    setSonosStatus,
    sonosOn,
    refreshSonos,
    unifiStatus,
    unifiOn,
    unifiAlert,
    unifiUnread,
    refreshUnifi,
    dismissUnifiAlert,
    musicStatus,
    setMusicStatus,
    arrival,
    musicKey,
    setMusicKey,
    refreshMusic,
    markArrivalRead,
    tunerPending,
    refreshTuner,
    retired,
    refreshRetired,
    dismissRetired,
  };
}
