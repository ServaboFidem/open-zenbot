import { useEffect, useRef, useState } from 'react';
import { showsNav } from '../mail.js';
import { showsSonos } from '../sonos-panel.js';
import { UNIFI_STATUS_RETRY_MS, applyUnifiStatusResult, scheduleSerialPoll, showsUnifi, subscribeUnifiEvents } from '../unifi.js';
import { showsWebcam } from '../webcam.js';
import { createLatest, waitingCount } from '../skilltuner.js';
import { retiredMoves } from '../retired-models.js';
import { weeklyArrival } from '../music/helpers.js';

const TUNER_POLL_MS = 15000;
const RETIRED_POLL_MS = 60000;

/**
 * Manages background status polling for AgentMail, Sonos, UniFi, Music digests, SkillTuner, and retired models.
 */
export function useStatusPolls({ api, online, signedOut = false, page, setPage, navigate }) {
  const [mailStatus, setMailStatus] = useState(null);
  const mailOn = showsNav(mailStatus);
  const [sonosStatus, setSonosStatus] = useState(null);
  const sonosOn = showsSonos(sonosStatus);
  const [unifiState, setUnifiState] = useState({ status: null, unread: 0, retry: false });
  const unifiStatus = unifiState.status;
  const unifiUnread = unifiState.unread;
  const unifiStatusRetry = unifiState.retry;
  const unifiOn = showsUnifi(unifiStatus);
  const unifiReads = useRef(createLatest()).current;
  const unifiAlertReads = useRef(createLatest()).current;
  const setUnifiUnread = next => setUnifiState(prev => ({
    ...prev,
    unread: typeof next === 'function' ? next(prev.unread) : next,
  }));
  const [unifiAlert, setUnifiAlert] = useState(null);
  const [webcamStatus, setWebcamStatus] = useState(null);
  const webcamOn = showsWebcam(webcamStatus);
  const [webcamUnread, setWebcamUnread] = useState(0);
  const [webcamAlert, setWebcamAlert] = useState(null);
  const [webcamRetry, setWebcamRetry] = useState(0);
  const webcamReads = useRef(createLatest()).current;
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
  useEffect(() => { if (page === 'Webcam' && webcamStatus && !webcamOn) setPage('Overview'); }, [page, webcamStatus, webcamOn, setPage]);

  async function refreshMail() {
    try { const st = await api.mail.status(); setMailStatus(st); return st; } catch { setMailStatus(null); return null; }
  }
  async function refreshSonos() {
    try { const st = await api.sonos.status(); setSonosStatus(st); return st; } catch { setSonosStatus(null); return null; }
  }
  async function refreshUnifi() {
    const t = unifiReads.start();
    try {
      const st = await api.unifi.status();
      if (!unifiReads.fresh(t)) return st;
      setUnifiState(prev => applyUnifiStatusResult(prev, { ok: true, status: st }));
      return st;
    } catch (err) {
      if (!unifiReads.fresh(t)) return null;
      setUnifiState(prev => applyUnifiStatusResult(prev, {
        ok: false,
        error: err,
        signedOut: signedOut || Boolean(api.isSignedOut?.()),
      }));
      return null;
    }
  }
  async function dismissUnifiAlert() {
    const id = unifiAlert?.id;
    const rev = unifiAlertReads.start();
    setUnifiAlert(null);
    if (id) {
      try {
        const res = await api.unifi.markRead(id);
        if (unifiAlertReads.fresh(rev)) setUnifiUnread(Number(res?.unread ?? 0));
      } catch { /* banner stays dismissed for this load */ }
    }
  }
  async function refreshWebcam() {
    const t = webcamReads.start();
    try {
      const st = await api.webcam.status();
      if (!webcamReads.fresh(t)) return st;
      setWebcamStatus(st);
      setWebcamUnread(Number(st?.unread_alerts ?? 0));
      setWebcamRetry(0);
      return st;
    } catch {
      if (!webcamReads.fresh(t)) return null;
      if (!signedOut && !api.isSignedOut?.()) {
        setWebcamRetry(n => (n < 5 ? n + 1 : n));
      }
      return null;
    }
  }
  async function dismissWebcamAlert() {
    const id = webcamAlert?.id;
    setWebcamAlert(null);
    if (id) {
      try {
        const res = await api.webcam.markRead(id);
        setWebcamUnread(Number(res?.unread ?? 0));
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
    if (!online || signedOut || !unifiStatusRetry) return undefined;
    return scheduleSerialPoll(refreshUnifi, UNIFI_STATUS_RETRY_MS);
  }, [online, signedOut, unifiStatusRetry]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!online || signedOut || !unifiOn) return undefined;
    let alive = true;
    const syncUnread = () => {
      const rev = unifiAlertReads.start();
      api.unifi.events({ unread: true, kind: 'doorbell_ring', limit: 1 }).then(res => {
        if (!alive || !unifiAlertReads.fresh(rev)) return;
        setUnifiUnread(Number(res?.unread ?? 0));
        if (res?.notify_desktop && res?.events?.[0]) setUnifiAlert(res.events[0]);
      }).catch(() => {});
    };
    if (typeof api.unifiEvents !== 'function') {
      syncUnread();
      return () => { alive = false; };
    }
    const stop = subscribeUnifiEvents({
      subscribe: api.unifiEvents,
      isSignedOut: () => signedOut || Boolean(api.isSignedOut?.()),
      onOpen: () => { if (!alive) return; syncUnread(); refreshUnifi(); },
      onEvent: ev => {
        if (!alive) return;
        if (ev.kind === 'doorbell_ring' && !ev.read_at) {
          unifiAlertReads.bump();
          if (ev.channels?.desktop === 'queued') setUnifiAlert(ev);
          setUnifiUnread(u => Math.max(u, 1));
        }
        refreshUnifi();
      },
    });
    return () => { alive = false; stop(); };
  }, [api, online, signedOut, unifiOn]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!online || signedOut || !unifiOn || unifiStatus?.watcher_state !== 'connecting') return undefined;
    return scheduleSerialPoll(refreshUnifi, 2000);
  }, [online, signedOut, unifiOn, unifiStatus?.watcher_state]); // eslint-disable-line react-hooks/exhaustive-deps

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
    if (!online || signedOut || webcamStatus !== null || webcamRetry <= 0 || webcamRetry >= 5) return undefined;
    const t = setTimeout(() => { refreshWebcam(); }, 5000);
    return () => clearTimeout(t);
  }, [online, signedOut, webcamStatus, webcamRetry]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!online || signedOut || !webcamOn || typeof api.webcamEvents !== 'function') return undefined;
    let alive = true;
    let stop = null;
    let reconnectTimer = null;
    let healthyTimer = null;
    let retries = 0;
    const MAX_RECONNECTS = 5;
    const clearHealthy = () => {
      if (healthyTimer !== null) {
        clearTimeout(healthyTimer);
        healthyTimer = null;
      }
    };
    const speakLocal = async ev => {
      const text = ev?.summary || `Welcome back, ${ev?.person_name || 'there'}!`;
      const speakFallback = () => {
        if (!alive) return;
        try {
          if (typeof window !== 'undefined' && window.speechSynthesis && typeof SpeechSynthesisUtterance === 'function') {
            window.speechSynthesis.cancel();
            window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
          }
        } catch { /* ignore OS speech synthesis errors */ }
      };
      if (ev?.channels?.spoken === 'ready' && typeof api.webcam?.greetingAudioBlob === 'function') {
        try {
          const blob = await api.webcam.greetingAudioBlob(ev.id);
          if (!alive || !blob) return;
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          const cleanup = () => URL.revokeObjectURL(url);
          audio.onended = cleanup;
          audio.onerror = () => { cleanup(); speakFallback(); };
          await Promise.resolve(audio.play()).catch(() => { cleanup(); speakFallback(); });
          return;
        } catch {
          speakFallback();
          return;
        }
      }
      if (ev?.channels?.spoken === 'fallback') speakFallback();
    };
    const connect = () => {
      if (!alive || signedOut || api.isSignedOut?.()) return;
      clearHealthy();
      stop = api.webcamEvents(msg => {
        if (!alive) return;
        if (msg?.kind === 'end') {
          clearHealthy();
          if (msg.state === 'auth' || signedOut || api.isSignedOut?.()) return;
          if (retries < MAX_RECONNECTS) {
            const delay = Math.min(30000, 2000 * (2 ** retries));
            retries += 1;
            reconnectTimer = setTimeout(() => {
              reconnectTimer = null;
              if (!alive) return;
              refreshWebcam();
              connect();
            }, delay);
          }
          return;
        }
        if (msg?.watcher_state !== undefined && healthyTimer === null) {
          healthyTimer = setTimeout(() => {
            healthyTimer = null;
            if (alive) retries = 0;
          }, 15000);
        }
        if (msg?.event === 'presence' && msg?.data) {
          retries = 0;
          const ev = msg.data;
          if (ev.channels?.desktop === 'sent') setWebcamAlert(ev);
          if (ev.channels?.spoken === 'ready' || ev.channels?.spoken === 'fallback') speakLocal(ev);
          if ((ev.kind === 'welcome_back' || ev.kind === 'first_today') && !ev.read_at) setWebcamUnread(u => u + 1);
          refreshWebcam();
        }
      });
    };
    connect();
    return () => {
      alive = false;
      clearHealthy();
      if (reconnectTimer !== null) clearTimeout(reconnectTimer);
      stop?.();
    };
  }, [api, online, signedOut, webcamOn]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const sub = window.openzenbot?.onOpenUnifi;
    if (typeof sub !== 'function') return undefined;
    return sub(() => navigate('UniFi'));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const sub = window.openzenbot?.onOpenWebcam;
    if (typeof sub !== 'function') return undefined;
    return sub(() => navigate('Webcam'));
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
    webcamStatus,
    webcamOn,
    webcamAlert,
    webcamUnread,
    refreshWebcam,
    dismissWebcamAlert,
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
