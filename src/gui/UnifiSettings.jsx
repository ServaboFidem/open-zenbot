import React, { useEffect, useState } from 'react';
import { Badge, Button, Field, Input, Switch, Spinner } from '@fluentui/react-components';
import { anchorId } from './settings-index';
import { UNIFI_LINE, errorLine, hostError, portError, watcherLabel } from './unifi.js';
import './mail.css';

// Settings > Connected apps > UniFi: read-only local UniFi OS console connection (Network & Protect),
// API key (saved in vault-settings/unifi_keys.json; saved wins over UNIFI_API_KEY in .env), and
// multi-channel doorbell ring alert preferences.
export function UnifiSettings({ api, online, notify, onChange, openSettings }) {
  const unifi = api.unifi;
  const [status, setStatus] = useState(null);
  const [form, setForm] = useState(null);
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState('');
  const [probe, setProbe] = useState(null);
  const [error, setError] = useState({ at: '', text: '' });

  function syncForm(st) {
    setForm({
      enabled: !!st.enabled,
      host: st.host || '',
      port: String(st.port ?? 443),
      default_site: st.default_site || 'default',
      verify_ssl: st.verify_ssl !== false,
      ca_file: st.ca_file || '',
      tls_server_name: st.tls_server_name || '',
      doorbell_watch: !!st.doorbell_watch,
      notify_desktop: !!st.notify_desktop,
      notify_sonos: !!st.notify_sonos,
      notify_sms: !!st.notify_sms,
      sonos_volume: String(st.sonos_volume ?? 45),
      sonos_speakers: Array.isArray(st.sonos_speakers) ? [...st.sonos_speakers] : [],
      cooldown_seconds: String(st.cooldown_seconds ?? 30),
    });
  }

  async function load() {
    try {
      const st = await unifi.status();
      setStatus(st);
      syncForm(st);
    } catch (e) {
      setError({ at: 'load', text: errorLine(e) });
    }
  }
  useEffect(() => { if (online) load(); }, [online]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!online || status?.watcher_state !== 'connecting') return undefined;
    let alive = true;
    const t = setInterval(async () => {
      try {
        const st = await unifi.status();
        if (!alive) return;
        setStatus(prev => {
          if (prev && prev.watcher_state !== st.watcher_state) onChange?.(st);
          return st;
        });
      } catch { /* ignore transient poll errors */ }
    }, 2000);
    return () => { alive = false; clearInterval(t); };
  }, [online, status?.watcher_state]); // eslint-disable-line react-hooks/exhaustive-deps

  async function run(at, label, call, done) {
    setBusy(label);
    setError({ at: '', text: '' });
    try {
      const res = await call();
      const st = res?.status || res;
      setStatus(st);
      syncForm(st);
      if (done) notify?.(done);
      onChange?.(st);
      return res;
    } catch (e) {
      setError({ at, text: errorLine(e) });
      return null;
    } finally {
      setBusy('');
    }
  }

  async function saveKey(e) {
    e.preventDefault();
    const ok = await run('key', 'save-key', () => unifi.saveKey(key.trim()), 'UniFi API key saved');
    if (ok) setKey('');
  }

  const forgetKey = () => run('key', 'forget-key', () => unifi.forgetKey(), 'UniFi saved API key cleared');

  async function saveSettings(e) {
    if (e) e.preventDefault();
    if (!form) return;
    const hErr = hostError(form.host);
    const pErr = portError(form.port);
    if (hErr || pErr) {
      setError({ at: 'settings', text: hErr || pErr });
      return;
    }
    const patch = {
      enabled: !!form.enabled,
      host: form.host.trim(),
      port: Number(form.port),
      default_site: form.default_site.trim() || 'default',
      verify_ssl: !!form.verify_ssl,
      ca_file: form.ca_file.trim(),
      tls_server_name: form.tls_server_name.trim(),
      doorbell_watch: !!form.doorbell_watch,
      notify_desktop: !!form.notify_desktop,
      notify_sonos: !!form.notify_sonos,
      notify_sms: !!form.notify_sms,
      sonos_volume: Number(form.sonos_volume),
      sonos_speakers: form.sonos_speakers.length ? form.sonos_speakers : null,
      cooldown_seconds: Number(form.cooldown_seconds),
    };
    await run('settings', 'save-settings', () => unifi.saveSettings(patch), 'UniFi settings saved');
  }

  async function testConnection() {
    setBusy('test');
    setError({ at: '', text: '' });
    setProbe(null);
    try {
      const res = await unifi.testConnection();
      setProbe(res.probe);
      setStatus(res.status);
      syncForm(res.status);
      onChange?.(res.status);
      notify?.('UniFi console check finished');
    } catch (e) {
      setError({ at: 'test', text: errorLine(e) });
    } finally {
      setBusy('');
    }
  }

  async function sendTestAlert() {
    setBusy('alert');
    setError({ at: '', text: '' });
    try {
      await unifi.testAlert();
      notify?.('Test doorbell alert triggered');
      onChange?.();
    } catch (e) {
      setError({ at: 'alert', text: errorLine(e) });
    } finally {
      setBusy('');
    }
  }

  function toggleSpeaker(name, checked) {
    setForm(f => {
      const next = new Set(f.sonos_speakers || []);
      if (checked) next.add(name);
      else next.delete(name);
      return { ...f, sonos_speakers: [...next] };
    });
  }

  const off = !online;
  const here = at => error.at === at && error.text && <p className="form-error" role="alert">{error.text}</p>;
  const hErr = form ? hostError(form.host) : '';
  const pErr = form ? portError(form.port) : '';
  const sonosRooms = status?.sonos_rooms || [];
  const ceiling = Number(status?.sonos_ceiling ?? 0);

  return (
    <section className="resource-row editor-form mail-settings" id={anchorId('apps', 'UniFi')}>
      <div className="od-row">
        <h2 className="od-fill">UniFi</h2>
        {status && (
          <Badge
            appearance="tint"
            color={status.watcher_state === 'watching' ? 'success' : status.active ? 'informative' : 'subtle'}
          >
            {watcherLabel(status)}
          </Badge>
        )}
      </div>
      <p className="field-hint">{UNIFI_LINE}</p>
      <p className="field-hint">
        Strictly read-only: OpenZenBot and the NetworkEngineer bot only inspect status and receive Protect doorbell events.
      </p>
      {off && <p className="field-hint">Start the harness to configure UniFi.</p>}
      {online && !status && !error.text && <Spinner size="tiny" label="Loading UniFi…"/>}
      {here('load')}

      <form className="mail-key" onSubmit={saveKey}>
        <Field
          label="API key"
          hint={
            status?.key_source === '.env'
              ? `Using UNIFI_API_KEY from .env (ending …${status.key_hint}). Paste a key here to override it in vault-settings.`
              : 'Generate a local API key on the specific UniFi OS console (UniFi OS > Settings > Control Plane > Integrations), not a Site Manager cloud key. Saved in vault-settings, readable by you only. Never sent back to this app.'
          }
        >
          <Input
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={key}
            disabled={off || busy === 'save-key'}
            placeholder={status?.key_set ? 'Saved. Paste a new one to replace it.' : undefined}
            onChange={(e, d) => setKey(d.value)}
          />
        </Field>
        <div className="mail-actions">
          <Button appearance="primary" type="submit" disabled={off || busy !== '' || !key.trim()}>
            {busy === 'save-key' ? 'Saving…' : 'Save key'}
          </Button>
          {status?.key_set && (
            <span>
              {status.key_source === 'saved' ? 'Saved key' : '.env key'} ending …{status.key_hint}
            </span>
          )}
          {status?.key_source === 'saved' && (
            <Button appearance="outline" disabled={off || busy !== ''} onClick={forgetKey}>
              {busy === 'forget-key' ? 'Clearing…' : 'Clear saved key'}
            </Button>
          )}
        </div>
        {here('key')}
      </form>

      {form && (
        <form className="editor-form" onSubmit={saveSettings}>
          <Switch
            checked={form.enabled}
            disabled={off || busy !== ''}
            label="Enable UniFi monitoring"
            onChange={(_, d) => setForm(f => ({ ...f, enabled: d.checked }))}
          />
          <Field label="Local console host" validationMessage={hErr || undefined} hint="Local IP or hostname of your UniFi OS console (e.g. 192.168.1.1).">
            <Input
              value={form.host}
              disabled={off || busy !== ''}
              placeholder="192.168.1.1"
              onChange={(e, d) => setForm(f => ({ ...f, host: d.value }))}
            />
          </Field>
          <div className="od-row">
            <Field label="Port" validationMessage={pErr || undefined} className="od-fill">
              <Input
                type="number"
                min={1}
                max={65535}
                value={form.port}
                disabled={off || busy !== ''}
                onChange={(e, d) => setForm(f => ({ ...f, port: d.value }))}
              />
            </Field>
            <Field label="Default site" className="od-fill">
              <Input
                value={form.default_site}
                disabled={off || busy !== ''}
                onChange={(e, d) => setForm(f => ({ ...f, default_site: d.value }))}
              />
            </Field>
          </div>
          <Switch
            checked={form.verify_ssl}
            disabled={off || busy !== ''}
            label="Verify TLS certificate"
            onChange={(_, d) => setForm(f => ({ ...f, verify_ssl: d.checked }))}
          />
          <Field label="Custom CA certificate file (optional)" hint="PEM path for a self-signed or private-CA console certificate.">
            <Input
              value={form.ca_file}
              disabled={off || busy !== ''}
              onChange={(e, d) => setForm(f => ({ ...f, ca_file: d.value }))}
            />
          </Field>
          <Field label="TLS server name (optional)" hint="For example unifi.local when verifying UniFi OS’s built-in certificate.">
            <Input
              value={form.tls_server_name}
              disabled={off || busy !== ''}
              onChange={(e, d) => setForm(f => ({ ...f, tls_server_name: d.value }))}
            />
          </Field>

          <div className="od-stack">
            <h3>Doorbell alerts</h3>
            <Switch
              checked={form.doorbell_watch}
              disabled={off || busy !== ''}
              label="Watch UniFi Protect for doorbell rings"
              onChange={(_, d) => setForm(f => ({ ...f, doorbell_watch: d.checked }))}
            />
            <Field label="Cooldown (seconds)" hint="Ignore repeated rings from the same doorbell within this window (5–300).">
              <Input
                type="number"
                min={5}
                max={300}
                value={form.cooldown_seconds}
                disabled={off || busy !== ''}
                onChange={(e, d) => setForm(f => ({ ...f, cooldown_seconds: d.value }))}
              />
            </Field>
            <Switch
              checked={form.notify_desktop}
              disabled={off || busy !== ''}
              label="Desktop notification and in-app alert banner"
              onChange={(_, d) => setForm(f => ({ ...f, notify_desktop: d.checked }))}
            />
            <Switch
              checked={form.notify_sonos}
              disabled={off || busy !== ''}
              label="Spoken announcement on Sonos speakers"
              onChange={(_, d) => setForm(f => ({ ...f, notify_sonos: d.checked }))}
            />
            {!status?.sonos_ready && form.notify_sonos && (
              <p className="field-hint">
                Sonos announcements require Sonos speakers and a configured Read aloud voice.
              </p>
            )}
            {form.notify_sonos && (
              <>
                <Field
                  label="Sonos announcement volume (1–100)"
                  hint={ceiling > 0 ? `Clamped to your Sonos volume limit (${ceiling}) when played.` : 'Set your Sonos volume limit on Settings > Speakers.'}
                >
                  <Input
                    type="number"
                    min={1}
                    max={100}
                    value={form.sonos_volume}
                    disabled={off || busy !== ''}
                    onChange={(e, d) => setForm(f => ({ ...f, sonos_volume: d.value }))}
                  />
                </Field>
                {sonosRooms.length > 0 && (
                  <Field label="Sonos speakers" hint="Leave all unchecked to announce on every speaker.">
                    <div className="od-stack">
                      {sonosRooms.map(name => (
                        <label key={name} className="od-row">
                          <input
                            type="checkbox"
                            checked={form.sonos_speakers.includes(name)}
                            disabled={off || busy !== ''}
                            onChange={e => toggleSpeaker(name, e.target.checked)}
                          />
                          <span>{name}</span>
                        </label>
                      ))}
                    </div>
                  </Field>
                )}
              </>
            )}
            <Switch
              checked={form.notify_sms}
              disabled={off || busy !== ''}
              label="SMS alert via Telnyx"
              onChange={(_, d) => setForm(f => ({ ...f, notify_sms: d.checked }))}
            />
            {!status?.sms_ready && form.notify_sms && (
              <p className="field-hint">
                Telnyx SMS is not set up yet.{' '}
                <button
                  type="button"
                  className="text-link"
                  onClick={() => openSettings?.('notifications', anchorId('notifications', 'Text reminders'))}
                >
                  Open Text reminders
                </button>
              </p>
            )}
          </div>

          <div className="mail-actions">
            <Button appearance="primary" type="submit" disabled={off || busy !== '' || !!hErr || !!pErr}>
              {busy === 'save-settings' ? 'Saving…' : 'Save settings'}
            </Button>
            <Button appearance="outline" disabled={off || busy !== '' || !status?.configured} onClick={testConnection}>
              {busy === 'test' ? 'Testing…' : 'Test connection'}
            </Button>
            <Button appearance="outline" disabled={off || busy !== ''} onClick={sendTestAlert}>
              {busy === 'alert' ? 'Sending…' : 'Send test doorbell alert'}
            </Button>
          </div>
          {here('settings')}
          {here('test')}
          {here('alert')}
          {probe && (
            <p className="field-hint" role="status">
              Network: {probe.network_ok ? `OK (${probe.site_count} site${probe.site_count === 1 ? '' : 's'})` : `unavailable (${probe.network_error || 'error'})`}
              {' · '}
              Protect: {probe.protect_ok ? `OK (${probe.camera_count} camera${probe.camera_count === 1 ? '' : 's'}, ${probe.doorbell_count} doorbell${probe.doorbell_count === 1 ? '' : 's'})` : `unavailable (${probe.protect_error || 'error'})`}
            </p>
          )}
        </form>
      )}
    </section>
  );
}
