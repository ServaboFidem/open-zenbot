import { useEffect, useRef, useState } from 'react';
import { createPlayer, createReader, readSpeakOn, toSpeak, writeSpeakOn } from '../speech.js';

/**
 * Manages Read Aloud toggle, per-session speech queue, and cancellation on chat switches.
 */
export function useSpeechReader({ api, exchanges, botId, convCurrent, mode, roomId }) {
  const [speakOn, setSpeakOn] = useState(() => {
    try { return readSpeakOn(localStorage); } catch { return false; }
  });
  const speakOnRef = useRef(speakOn);
  speakOnRef.current = speakOn;
  const speakWaiting = useRef(new Set());
  const speakEpoch = useRef(0);
  const [speechFailed, setSpeechFailed] = useState(null);
  const speech = useRef(null);

  if (speech.current === null) {
    const player = typeof Audio === 'undefined'
      ? { enqueue() {}, stop() {}, playing: () => false, started: () => false }
      : createPlayer({ Audio, URL });
    speech.current = createReader({
      speak: (text, signal) => api.speak(text, signal),
      player,
      onError: (item, e, { played } = {}) => setSpeechFailed({
        sessionId: item.sessionId,
        message: e?.message || '',
        played: !!played,
      }),
    });
  }

  function toggleSpeak() {
    const on = !speakOn;
    setSpeakOn(on);
    try { writeSpeakOn(localStorage, on); } catch { /* no storage: this page only */ }
    if (!on) {
      speakWaiting.current.clear();
      speakEpoch.current++;
      speech.current.cancel();
    }
  }

  useEffect(() => { speech.current.cancel(); }, [botId, convCurrent, mode, roomId]);
  useEffect(() => () => speech.current.cancel(), []);
  useEffect(() => {
    const next = toSpeak(exchanges, speakWaiting.current);
    if (!next) return;
    speakWaiting.current.delete(next.sessionId);
    setSpeechFailed(null);
    speech.current.read(next, () => speakOnRef.current);
  }, [exchanges]);

  return {
    speakOn,
    speakOnRef,
    speakWaiting,
    speakEpoch,
    speechFailed,
    setSpeechFailed,
    speech,
    toggleSpeak,
  };
}
