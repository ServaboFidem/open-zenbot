import { useEffect, useRef, useState } from 'react';
import { showsNav } from '../mail.js';
import { showsSonos } from '../sonos-panel.js';
import { createLatest, waitingCount } from '../skilltuner.js';
import { retiredMoves } from '../retired-models.js';
import { weeklyArrival } from '../music/helpers.js';

const TUNER_POLL_MS = 15000;
const RETIRED_POLL_MS = 60000;

/**
 * Manages background status polling for AgentMail, Sonos, Music digests, SkillTuner, and retired models.
 */
export function useStatusPolls({ api, online, page, setPage, navigate }) {
  const [mailStatus, setMailStatus] = useState(null);
  const mailOn = showsNav(mailStatus);
  const [sonosStatus, setSonosStatus] = useState(null);
  const sonosOn = showsSonos(sonosStatus);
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

  async function refreshMail() {
    try { const st = await api.mail.status(); setMailStatus(st); return st; } catch { setMailStatus(null); return null; }
  }
  async function refreshSonos() {
    try { const st = await api.sonos.status(); setSonosStatus(st); return st; } catch { setSonosStatus(null); return null; }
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

  return {
    mailStatus,
    setMailStatus,
    mailOn,
    refreshMail,
    sonosStatus,
    setSonosStatus,
    sonosOn,
    refreshSonos,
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
