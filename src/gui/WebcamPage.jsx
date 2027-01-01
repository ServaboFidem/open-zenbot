import React, { useEffect, useRef, useState } from 'react';
import { Badge, Button, Field, Input, Spinner, Switch } from '@fluentui/react-components';
import {
  Camera24Regular,
  Delete20Regular,
  PersonAdd24Regular,
  ArrowClockwise24Regular,
  Settings24Regular,
} from '@fluentui/react-icons';
import {
  errorLine,
  eventBadge,
  formatConfidence,
  formatDuration,
  modelProgressText,
  presenceSummaryLine,
  watcherColor,
  watcherLabel,
} from './webcam.js';
import './webcam.css';

export function WebcamPage({ api, online, status, onRefreshStatus, openSettings, notify }) {
  const webcam = api.webcam;
  const [people, setPeople] = useState([]);
  const [memoryPeople, setMemoryPeople] = useState([]);
  const [events, setEvents] = useState([]);
  const [previewUrl, setPreviewUrl] = useState('');
  const [livePreview, setLivePreview] = useState(false);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [enrollName, setEnrollName] = useState('');
  const [enrollMemoryPerson, setEnrollMemoryPerson] = useState('__auto__');
  const prevUrlRef = useRef('');
  const mountedRef = useRef(true);
  const eventsSeqRef = useRef(0);
  const captureAcRef = useRef(null);

  function replacePreview(blob) {
    if (!mountedRef.current) return;
    const next = URL.createObjectURL(blob);
    if (prevUrlRef.current) URL.revokeObjectURL(prevUrlRef.current);
    prevUrlRef.current = next;
    setPreviewUrl(next);
  }

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      captureAcRef.current?.abort();
      if (prevUrlRef.current) URL.revokeObjectURL(prevUrlRef.current);
    };
  }, []);

  async function refreshEvents() {
    if (!online) return;
    const seq = ++eventsSeqRef.current;
    try {
      const eRes = await webcam.events({ limit: 30 });
      if (!mountedRef.current || seq !== eventsSeqRef.current) return;
      setEvents(Array.isArray(eRes?.events) ? eRes.events : []);
    } catch { /* keep current events */ }
  }

  async function loadAll() {
    if (!online) return;
    const seq = ++eventsSeqRef.current;
    try {
      const [fRes, eRes, mRes] = await Promise.all([
        webcam.faces(),
        webcam.events({ limit: 30 }),
        webcam.memoryPeople().catch(() => ({ people: [] })),
      ]);
      if (!mountedRef.current) return;
      setPeople(Array.isArray(fRes?.people) ? fRes.people : []);
      if (seq === eventsSeqRef.current) {
        setEvents(Array.isArray(eRes?.events) ? eRes.events : []);
      }
      setMemoryPeople(Array.isArray(mRes?.people) ? mRes.people : []);
    } catch (err) {
      if (mountedRef.current) setError(errorLine(err, 'Could not load webcam data.'));
    }
  }

  useEffect(() => {
    if (!online) return;
    loadAll();
    capturePreview({ silent: true });
  }, [online]); // eslint-disable-line react-hooks/exhaustive-deps

  // Refresh recent greetings & presence activity when background watcher updates status
  useEffect(() => {
    if (!online || (!status?.last_frame_at && !status?.unread_alerts)) return;
    refreshEvents();
  }, [online, status?.last_frame_at, status?.unread_alerts]); // eslint-disable-line react-hooks/exhaustive-deps

  // Poll model download progress while downloading
  useEffect(() => {
    if (!online || status?.models?.state !== 'downloading') return undefined;
    const t = setInterval(() => { onRefreshStatus?.(); }, 1000);
    return () => clearInterval(t);
  }, [online, status?.models?.state]); // eslint-disable-line react-hooks/exhaustive-deps

  async function capturePreview({ silent = false } = {}) {
    if (!online) return;
    captureAcRef.current?.abort();
    const ac = new AbortController();
    captureAcRef.current = ac;
    if (!silent) {
      setBusy('scan');
      setError('');
    }
    try {
      const blob = await webcam.snapshotBlob({ annotated: true, fresh: true, signal: ac.signal });
      if (!mountedRef.current || ac.signal.aborted) return;
      replacePreview(blob);
      setError('');
      await onRefreshStatus?.();
      if (mountedRef.current) await loadAll();
    } catch (err) {
      if (!mountedRef.current || err?.name === 'AbortError') return;
      setError(errorLine(err, 'Could not capture from webcam.'));
    } finally {
      if (mountedRef.current && !silent) setBusy('');
    }
  }

  // Optional live preview loop (every 2.5s)
  useEffect(() => {
    if (!online || !livePreview) return undefined;
    let alive = true;
    let timer = null;
    const tick = async () => {
      if (!alive) return;
      await capturePreview({ silent: true });
      if (alive) timer = setTimeout(tick, 2500);
    };
    tick();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [online, livePreview]); // eslint-disable-line react-hooks/exhaustive-deps

  async function enroll(name, personId = null) {
    const trimmed = String(name || '').trim();
    if (!trimmed) {
      setError('Enter a name before capturing a face.');
      return;
    }
    setBusy(personId ? `sample:${personId}` : 'enroll');
    setError('');
    try {
      const payload = { name: trimmed, person_id: personId || undefined };
      if (!personId) {
        if (enrollMemoryPerson === '__new__') payload.memory_person = trimmed;
        else if (enrollMemoryPerson === '__none__') payload.memory_person = '';
        else if (enrollMemoryPerson !== '__auto__') payload.memory_person = enrollMemoryPerson;
      }
      const res = await webcam.enrollFace(payload);
      setPeople(Array.isArray(res?.people) ? res.people : []);
      if (!personId) {
        setEnrollName('');
        setEnrollMemoryPerson('__auto__');
      }
      notify?.(`Saved face sample for ${trimmed}`);
      await capturePreview({ silent: true });
    } catch (err) {
      setError(errorLine(err, 'Could not enroll face.'));
    } finally {
      setBusy('');
    }
  }

  async function linkMemory(person, memoryPerson) {
    setBusy(`link:${person.id}`);
    setError('');
    try {
      const res = await webcam.linkFace(person.id, memoryPerson);
      setPeople(Array.isArray(res?.people) ? res.people : []);
      await onRefreshStatus?.();
      notify?.(memoryPerson ? `Linked ${person.name} to ${memoryPerson} in Hindsight` : `Unlinked ${person.name} from Hindsight`);
    } catch (err) {
      setError(errorLine(err, 'Could not update Hindsight link.'));
    } finally {
      setBusy('');
    }
  }

  async function removePerson(person) {
    setBusy(`del:${person.id}`);
    setError('');
    try {
      const res = await webcam.deleteFace(person.id);
      setPeople(Array.isArray(res?.people) ? res.people : []);
      await onRefreshStatus?.();
      notify?.(`Removed ${person.name}`);
    } catch (err) {
      setError(errorLine(err, 'Could not remove person.'));
    } finally {
      setBusy('');
    }
  }

  async function downloadModels() {
    setBusy('models');
    setError('');
    try {
      await webcam.downloadModels();
      await onRefreshStatus?.();
      notify?.('Downloading face recognition models…');
    } catch (err) {
      setError(errorLine(err, 'Could not start model download.'));
    } finally {
      setBusy('');
    }
  }

  async function markAllRead() {
    eventsSeqRef.current += 1;
    try {
      await webcam.markAllRead();
      await refreshEvents();
      await onRefreshStatus?.();
    } catch (err) {
      if (mountedRef.current) setError(errorLine(err, 'Could not mark alerts read.'));
    }
  }

  const models = status?.models;
  const modelsReady = models?.state === 'ready';
  const downloading = models?.state === 'downloading';
  const present = status?.present || [];
  const peoplePresence = status?.people_presence || [];
  const localTime = status?.local_time || null;
  const unknownFaces = status?.unknown_faces || 0;

  return (
    <div className="od-stack">
      <section className="page-heading od-row-top">
        <div className="od-fill">
          <div className="eyebrow">LOCAL PRESENCE</div>
          <h1>Webcam</h1>
          <p>On-device face detection &amp; recognition. Frames and embeddings stay on this computer; optional hosted speech may send greeting text to your speech provider.</p>
        </div>
        <div className="od-row">
          {localTime && (
            <Badge appearance="outline" color={localTime.period === 'late_night' || localTime.period === 'early_morning' ? 'warning' : 'informative'}>
              {localTime.label} · {localTime.time}
            </Badge>
          )}
          {status && (
            <Badge appearance="tint" color={watcherColor(status.watcher_state)}>
              {watcherLabel(status.watcher_state)}
            </Badge>
          )}
          <Button appearance="outline" icon={<Settings24Regular/>} onClick={openSettings}>
            Webcam settings
          </Button>
        </div>
      </section>

      {error && <div className="form-error" role="alert">{error}</div>}

      {!modelsReady && (
        <div className="inline-note od-row" role="status">
          <Camera24Regular/>
          <span className="od-fill">
            <strong>Face recognition models:</strong> {modelProgressText(models)}
          </span>
          {downloading && <Spinner size="tiny"/>}
          <Button appearance="primary" disabled={!online || busy === 'models' || downloading} onClick={downloadModels}>
            {downloading ? 'Downloading…' : 'Download models'}
          </Button>
        </div>
      )}

      <div className="webcam-layout">
        <section className="webcam-card" aria-label="Live webcam preview">
          <div className="od-row">
            <h2 className="od-fill">Camera preview</h2>
            <Switch
              checked={livePreview}
              label="Auto-refresh"
              disabled={!online}
              onChange={(e, d) => setLivePreview(d.checked)}
            />
            <Button
              appearance="primary"
              icon={<ArrowClockwise24Regular/>}
              disabled={!online || busy === 'scan'}
              onClick={() => capturePreview()}
            >
              {busy === 'scan' ? 'Scanning…' : 'Scan now'}
            </Button>
          </div>

          <div className="webcam-preview-wrap">
            {previewUrl ? (
              <img className="webcam-preview-img" src={previewUrl} alt="Latest webcam frame with face detections"/>
            ) : (
              <div className="webcam-preview-empty">
                <Camera24Regular/>
                <span>Click <strong>Scan now</strong> or turn on <strong>Auto-refresh</strong> to grab a frame from your webcam.</span>
              </div>
            )}
          </div>

          <div className="webcam-presence-strip" role="status">
            <strong className="od-fill">{presenceSummaryLine(present, unknownFaces)}</strong>
            {present.map(p => (
              <Badge key={p.id} appearance="tint" color="success">
                {p.name}{formatConfidence(p.confidence) ? ` · ${formatConfidence(p.confidence)}` : ''}
              </Badge>
            ))}
            {status?.last_frame_at && (
              <span className="quiet-label">Last scan: {status.last_frame_at.replace('T', ' ').slice(0, 19)} UTC</span>
            )}
          </div>
        </section>

        <section className="webcam-card" aria-label="Enrolled people">
          <h2>Enrolled people ({people.length})</h2>
          <p className="field-hint">
            Look at the camera in normal lighting and capture your face. Adding 2–3 samples from slightly different angles improves recognition.
          </p>

          <form
            className="webcam-enroll-form"
            onSubmit={e => { e.preventDefault(); enroll(enrollName); }}
          >
            <div className="webcam-enroll-fields">
              <Field label="Name">
                <Input
                  value={enrollName}
                  onChange={(e, d) => setEnrollName(d.value)}
                  placeholder="e.g. Gordon"
                  maxLength={60}
                />
              </Field>
              <Field label="Hindsight person">
                {fieldProps => (
                  <select
                    {...fieldProps}
                    className="webcam-select"
                    value={enrollMemoryPerson}
                    onChange={e => {
                      const v = e.target.value;
                      setEnrollMemoryPerson(v);
                      if (!enrollName.trim() && !v.startsWith('__')) setEnrollName(v);
                    }}
                  >
                    <option value="__auto__">Auto-match by name</option>
                    {memoryPeople.map(mp => (
                      <option key={mp.name} value={mp.name}>
                        {mp.name}{mp.is_owner ? ' (Owner)' : mp.relation ? ` (${mp.relation})` : ''}
                      </option>
                    ))}
                    <option value="__new__">Add as new person in memory</option>
                    <option value="__none__">Don&apos;t link to memory</option>
                  </select>
                )}
              </Field>
            </div>
            <div className="webcam-enroll-actions">
              <Button
                appearance="primary"
                type="submit"
                icon={<PersonAdd24Regular/>}
                disabled={!online || !modelsReady || !enrollName.trim() || busy === 'enroll'}
              >
                {busy === 'enroll' ? 'Capturing…' : 'Capture & enroll'}
              </Button>
            </div>
          </form>

          {people.length === 0 ? (
            <p className="field-hint">No faces enrolled yet.</p>
          ) : (
            <div className="webcam-people-list">
              {people.map(p => {
                const pres = peoplePresence.find(x => x.id === p.id);
                const stateLine = pres?.state === 'present'
                  ? `Here · ${pres.sessions_today === 1 ? '1st time today' : `visit #${pres.sessions_today} today`}`
                  : pres?.state === 'away'
                    ? `Away ${formatDuration(pres.away_seconds)}`
                    : 'Not seen today';
                return (
                <article className="webcam-person-card" key={p.id}>
                  <div className="webcam-person-top">
                    {p.thumbnail_b64 ? (
                      <img
                        className="webcam-avatar"
                        src={`data:image/jpeg;base64,${p.thumbnail_b64}`}
                        alt={p.name}
                      />
                    ) : (
                      <span className="webcam-avatar">{(p.name || '?')[0].toUpperCase()}</span>
                    )}
                    <div className="webcam-person-meta">
                      <div className="webcam-person-title">
                        <strong>{p.name}</strong>
                        {p.memory_person && (
                          <Badge appearance="tint" color={p.memory_is_owner ? 'brand' : 'informative'} size="small">
                            {p.memory_is_owner ? 'Owner' : p.memory_relation || `Hindsight: ${p.memory_person}`}
                          </Badge>
                        )}
                      </div>
                      <span>{p.sample_count} {p.sample_count === 1 ? 'sample' : 'samples'} · {stateLine}</span>
                    </div>
                    <div className="webcam-person-actions">
                      <Button
                        appearance="outline"
                        size="small"
                        disabled={!online || !modelsReady || busy === `sample:${p.id}`}
                        title="Capture another sample to improve accuracy"
                        onClick={() => enroll(p.name, p.id)}
                      >
                        + Sample
                      </Button>
                      <Button
                        appearance="subtle"
                        size="small"
                        icon={<Delete20Regular/>}
                        aria-label={`Remove ${p.name}`}
                        disabled={!online || busy === `del:${p.id}`}
                        onClick={() => removePerson(p)}
                      />
                    </div>
                  </div>
                  {memoryPeople.length > 0 && (
                    <select
                      className="webcam-select"
                      aria-label={`Hindsight link for ${p.name}`}
                      value={p.memory_person || ''}
                      disabled={!online || busy === `link:${p.id}`}
                      onChange={e => linkMemory(p, e.target.value)}
                    >
                      <option value="">Not linked to Hindsight</option>
                      {memoryPeople.map(mp => (
                        <option key={mp.name} value={mp.name}>
                          Memory: {mp.name}{mp.is_owner ? ' (Owner)' : mp.relation ? ` (${mp.relation})` : ''}
                        </option>
                      ))}
                    </select>
                  )}
                </article>
                );
              })}
            </div>
          )}
        </section>
      </div>

      <section className="webcam-card" aria-label="Presence activity">
        <div className="od-row">
          <h2 className="od-fill">Recent greetings &amp; presence</h2>
          {events.some(e => !e.read_at) && (
            <Button appearance="subtle" onClick={markAllRead}>Mark all read</Button>
          )}
        </div>
        {events.length === 0 ? (
          <p className="field-hint">No welcome-back events recorded yet. Turn on background watching in Webcam settings to be greeted when you return.</p>
        ) : (
          <div className="webcam-events-list">
            {events.map(ev => {
              const badge = eventBadge(ev.kind);
              const awayNote = ev.metadata?.away_seconds && ev.kind === 'welcome_back'
                ? ` · away ${formatDuration(ev.metadata.away_seconds)}`
                : '';
              return (
              <div className={`webcam-event-row ${ev.read_at || ev.kind === 'person_away' ? '' : 'unread'}`} key={ev.id}>
                <div className="od-field od-fill">
                  <strong>{ev.summary}</strong>
                  <span className="quiet-label">
                    {ev.person_name}
                    {ev.confidence ? ` · ${formatConfidence(ev.confidence)} match` : ''}
                    {awayNote}
                    {ev.metadata?.local_time ? ` · ${ev.metadata.local_time}` : ''}
                  </span>
                </div>
                <Badge appearance="tint" color={badge.color}>
                  {badge.label}
                </Badge>
              </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
