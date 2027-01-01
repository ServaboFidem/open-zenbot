import React, { useEffect, useState } from 'react';
import { Badge, Button, Field, Input, Spinner, Switch } from '@fluentui/react-components';
import { anchorId } from './settings-index';
import {
  WEBCAM_LINE,
  errorLine,
  modelProgressText,
  watcherColor,
  watcherLabel,
} from './webcam.js';

export function WebcamSettings({ api, online, notify, onChange, openWebcam }) {
  const webcam = api.webcam;
  const [status, setStatus] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [devices, setDevices] = useState([]);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const [enabled, setEnabled] = useState(false);
  const [deviceIndex, setDeviceIndex] = useState(0);
  const [presenceWatch, setPresenceWatch] = useState(false);
  const [pollInterval, setPollInterval] = useState('5');
  const [awayAfter, setAwayAfter] = useState('120');
  const [cooldown, setCooldown] = useState('600');
  const [threshold, setThreshold] = useState('0.38');
  const [notifyDesktop, setNotifyDesktop] = useState(true);
  const [notifySpoken, setNotifySpoken] = useState(false);
  const [rememberInHindsight, setRememberInHindsight] = useState(false);
  const [greetingTemplate, setGreetingTemplate] = useState('Welcome back, {name}!');

  function hydrate(st) {
    setStatus(st);
    setLoaded(true);
    const s = st?.settings || {};
    setEnabled(Boolean(s.enabled));
    setDeviceIndex(Number(s.device_index ?? 0));
    setPresenceWatch(Boolean(s.presence_watch));
    setPollInterval(String(s.poll_interval_seconds ?? 5));
    setAwayAfter(String(s.away_after_seconds ?? 120));
    setCooldown(String(s.greeting_cooldown_seconds ?? 600));
    setThreshold(String(s.match_threshold ?? 0.38));
    setNotifyDesktop(s.notify_desktop !== false);
    setNotifySpoken(Boolean(s.notify_spoken));
    setRememberInHindsight(Boolean(s.remember_in_hindsight));
    setGreetingTemplate(s.greeting_template || 'Welcome back, {name}!');
  }

  async function load() {
    if (!online) return;
    try {
      const st = await webcam.status();
      hydrate(st);
    } catch (err) {
      setError(errorLine(err, 'Could not load webcam settings.'));
    }
  }

  useEffect(() => { load(); }, [online]); // eslint-disable-line react-hooks/exhaustive-deps

  // Poll model download progress while downloading
  useEffect(() => {
    if (!online || status?.models?.state !== 'downloading') return undefined;
    const t = setInterval(async () => {
      try {
        const st = await webcam.status();
        setStatus(st);
        if (st?.models?.state !== 'downloading') onChange?.();
      } catch { /* ignore transient poll error */ }
    }, 1000);
    return () => clearInterval(t);
  }, [online, status?.models?.state]); // eslint-disable-line react-hooks/exhaustive-deps

  async function scanDevices() {
    setBusy('devices');
    setError('');
    try {
      const res = await webcam.devices();
      const list = Array.isArray(res?.devices) ? res.devices : [];
      setDevices(list);
      notify?.(list.length ? `Found ${list.length} ${list.length === 1 ? 'camera' : 'cameras'}` : 'No webcams detected');
    } catch (err) {
      setError(errorLine(err, 'Could not scan for cameras.'));
    } finally {
      setBusy('');
    }
  }

  async function save(e) {
    e?.preventDefault?.();
    if (!loaded) return;
    setBusy('save');
    setError('');
    try {
      const st = await webcam.saveSettings({
        enabled,
        device_index: Number.parseInt(String(deviceIndex), 10) || 0,
        presence_watch: presenceWatch,
        poll_interval_seconds: Number.parseInt(pollInterval, 10),
        away_after_seconds: Number.parseInt(awayAfter, 10),
        greeting_cooldown_seconds: Number.parseInt(cooldown, 10),
        match_threshold: Number.parseFloat(threshold),
        notify_desktop: notifyDesktop,
        notify_spoken: notifySpoken,
        remember_in_hindsight: rememberInHindsight,
        greeting_template: greetingTemplate.trim() || 'Welcome back, {name}!',
      });
      hydrate(st);
      onChange?.();
      notify?.('Webcam settings saved');
    } catch (err) {
      setError(errorLine(err, 'Could not save webcam settings.'));
    } finally {
      setBusy('');
    }
  }

  async function downloadModels() {
    setBusy('models');
    setError('');
    try {
      const res = await webcam.downloadModels();
      setStatus(prev => (prev ? { ...prev, models: res.models } : prev));
      notify?.('Downloading face recognition models…');
    } catch (err) {
      setError(errorLine(err, 'Could not start model download.'));
    } finally {
      setBusy('');
    }
  }

  async function removeModels() {
    setBusy('models');
    setError('');
    try {
      const res = await webcam.removeModels();
      setStatus(prev => (prev ? { ...prev, models: res.models } : prev));
      onChange?.();
      notify?.('Face recognition models removed');
    } catch (err) {
      setError(errorLine(err, 'Could not remove models.'));
    } finally {
      setBusy('');
    }
  }

  async function sendTest() {
    setBusy('test');
    setError('');
    try {
      await webcam.testGreeting();
      notify?.('Test welcome-back greeting sent');
    } catch (err) {
      setError(errorLine(err, 'Could not send test greeting.'));
    } finally {
      setBusy('');
    }
  }

  const models = status?.models;
  const downloading = models?.state === 'downloading';
  const modelsReady = models?.state === 'ready';

  return (
    <div className="od-stack">
      <div className="resource-row od-stack" id={anchorId('webcam', 'Webcam & presence')}>
        <div className="od-row">
          <div className="od-field od-fill">
            <h3>Webcam &amp; facial recognition</h3>
            <p>{WEBCAM_LINE}</p>
          </div>
          {status && (
            <Badge appearance="tint" color={watcherColor(status.watcher_state)}>
              {watcherLabel(status.watcher_state)}
            </Badge>
          )}
        </div>
        {error && <div className="form-error" role="alert">{error}</div>}
        {status?.watcher_error && <p className="field-hint" role="status">{status.watcher_error}</p>}

        <div className="od-row">
          <div className="od-field od-fill">
            <strong>Face recognition models (YuNet + SFace)</strong>
            <span>{modelProgressText(models)}</span>
          </div>
          {downloading && <Spinner size="tiny"/>}
          {!modelsReady && (
            <Button appearance="primary" disabled={!online || busy === 'models' || downloading} onClick={downloadModels}>
              {downloading ? 'Downloading…' : 'Download models'}
            </Button>
          )}
          {modelsReady && (
            <Button appearance="subtle" disabled={!online || busy === 'models'} onClick={removeModels}>
              Remove models
            </Button>
          )}
        </div>

        <form className="editor-form" onSubmit={save}>
          <Switch
            checked={enabled}
            label="Enable webcam support (shows Webcam in sidebar and gives bots presence tools)"
            onChange={(e, d) => setEnabled(d.checked)}
          />

          <div className="od-row">
            {devices.length > 0 && (
              <Field label="Detected cameras" hint="Pick a detected camera, or enter an index (0–15) manually.">
                {fieldProps => (
                  <select
                    {...fieldProps}
                    value={devices.some(d => d.index === deviceIndex) ? String(deviceIndex) : '__custom__'}
                    onChange={e => {
                      if (e.target.value !== '__custom__') setDeviceIndex(Number(e.target.value));
                    }}
                  >
                    {devices.map(d => (
                      <option key={d.index} value={String(d.index)}>{d.name}</option>
                    ))}
                    <option value="__custom__">Custom index ({deviceIndex})</option>
                  </select>
                )}
              </Field>
            )}
            <Field label="Camera index" hint="0–15 (0 is usually your default webcam).">
              <Input
                type="number"
                min={0}
                max={15}
                value={String(deviceIndex)}
                onChange={(e, d) => setDeviceIndex(Number(d.value || 0))}
              />
            </Field>
            <Button appearance="outline" disabled={!online || busy === 'devices'} onClick={scanDevices}>
              {busy === 'devices' ? 'Scanning…' : 'Scan cameras'}
            </Button>
          </div>

          <Switch
            checked={presenceWatch}
            label="Watch for my presence in the background"
            onChange={(e, d) => setPresenceWatch(d.checked)}
          />

          <div className="od-row">
            <Field label="Check every (seconds)" hint="2 to 60">
              <Input type="number" min={2} max={60} value={pollInterval} onChange={(e, d) => setPollInterval(d.value)}/>
            </Field>
            <Field label="Away after (seconds)" hint="15 to 3600">
              <Input type="number" min={15} max={3600} value={awayAfter} onChange={(e, d) => setAwayAfter(d.value)}/>
            </Field>
            <Field label="Greeting cooldown (seconds)" hint="30 to 86400">
              <Input type="number" min={30} max={86400} value={cooldown} onChange={(e, d) => setCooldown(d.value)}/>
            </Field>
            <Field label="Match threshold" hint="0.20–0.85 (0.38 default)">
              <Input type="number" step="0.01" min={0.20} max={0.85} value={threshold} onChange={(e, d) => setThreshold(d.value)}/>
            </Field>
          </div>

          <Switch
            checked={notifyDesktop}
            label="Show a desktop / in-app greeting when you return"
            onChange={(e, d) => setNotifyDesktop(d.checked)}
          />
          <Switch
            checked={notifySpoken}
            label="Speak the greeting through this computer's speakers"
            onChange={(e, d) => setNotifySpoken(d.checked)}
          />
          {notifySpoken && (
            <p className="field-hint">
              Plays locally on this computer using your Read aloud voice (Kokoro or hosted TTS), or your system voice if Read aloud is not configured.
            </p>
          )}

          <Switch
            checked={rememberInHindsight}
            label="Remember daily presence milestones in Hindsight"
            onChange={(e, d) => setRememberInHindsight(d.checked)}
          />
          {rememberInHindsight && (
            <p className="field-hint">
              Records a lightweight fact on enrollment and once per day on first arrival for faces linked to a person in Hindsight. Raw images and face embeddings never enter memory.
            </p>
          )}

          <Field label="Greeting message" hint="Use {name} for the recognized person's name.">
            <Input value={greetingTemplate} onChange={(e, d) => setGreetingTemplate(d.value)}/>
          </Field>

          <div className="od-row">
            <Button appearance="primary" type="submit" disabled={!online || !loaded || busy === 'save'}>
              {busy === 'save' ? 'Saving…' : 'Save settings'}
            </Button>
            <Button appearance="outline" disabled={!online || busy === 'test'} onClick={sendTest}>
              Send test greeting
            </Button>
            {status?.enabled && openWebcam && (
              <Button appearance="subtle" onClick={openWebcam}>
                Open Webcam page
              </Button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
