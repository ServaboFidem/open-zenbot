import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Badge, Button, Field, Switch } from '@fluentui/react-components';
import { anchorId } from './settings-index.js';

export function ObsidianSettings({ api, online, notify, onChanged }) {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const seqRef = useRef(0);

  const load = useCallback(async () => {
    if (!online) return;
    const seq = ++seqRef.current;
    try {
      setError('');
      const next = await api.obsidianStatus();
      if (seq !== seqRef.current) return;
      setStatus(next);
    } catch (e) {
      if (seq !== seqRef.current) return;
      setError(e?.message || 'Could not check Obsidian status.');
    }
  }, [api, online]);

  useEffect(() => { load(); }, [load]);

  async function refresh() {
    const seq = ++seqRef.current;
    setBusy(true);
    setError('');
    try {
      const next = await api.refreshObsidian();
      if (seq !== seqRef.current) return;
      setStatus(next);
      onChanged?.();
      notify?.(next.active ? 'Obsidian knowledgebase active.' : 'Checked Obsidian status.');
    } catch (e) {
      if (seq !== seqRef.current) return;
      setError(e?.message || 'Could not re-check Obsidian.');
    } finally {
      if (seq === seqRef.current) setBusy(false);
    }
  }

  async function save(patch) {
    const seq = ++seqRef.current;
    setBusy(true);
    setError('');
    try {
      const next = await api.saveObsidianSettings(patch);
      if (seq !== seqRef.current) return;
      setStatus(next);
      onChanged?.();
    } catch (e) {
      if (seq !== seqRef.current) return;
      setError(e?.message || 'Could not save Obsidian settings.');
    } finally {
      if (seq === seqRef.current) setBusy(false);
    }
  }

  const installed = !!status?.installed;
  const cliEnabled = !!status?.cli_enabled;
  const available = !!status?.available;
  const active = !!status?.active;
  const vaults = status?.vaults || [];

  return (
    <div className="resource-row od-stack">
      <div className="od-row">
        <div className="od-field od-fill">
          <h3 id={anchorId('memory', 'Obsidian knowledgebase')}>Obsidian knowledgebase</h3>
          <p>Search your local Obsidian vault alongside Hindsight memory, and enable the Librarian bot with Obsidian skills.</p>
        </div>
        <Button appearance="outline" disabled={!online || busy} onClick={refresh}>Check again</Button>
      </div>

      {!online ? (
        <p className="field-hint">The harness is offline.</p>
      ) : !status ? (
        <p className="field-hint">Checking Obsidian…</p>
      ) : (
        <>
          <div className="od-row">
            <span className="od-fill">Obsidian desktop app</span>
            <Badge appearance="tint" color={installed ? 'success' : 'subtle'}>
              {installed ? 'Installed' : 'Not detected'}
            </Badge>
          </div>
          <div className="od-row">
            <span className="od-fill">Obsidian CLI</span>
            <Badge appearance="tint" color={cliEnabled ? 'success' : installed ? 'warning' : 'subtle'}>
              {cliEnabled ? 'Enabled' : 'Not enabled'}
            </Badge>
          </div>
          <div className="od-row">
            <span className="od-fill">Librarian bot &amp; Obsidian skills</span>
            <Badge appearance="tint" color={active ? 'success' : 'subtle'}>
              {active ? 'Active' : 'Inactive'}
            </Badge>
          </div>

          {!available && (
            <p className="field-hint">
              {!installed
                ? 'Install Obsidian and turn on Obsidian CLI in Obsidian Settings > General to enable Obsidian as a local knowledgebase.'
                : 'Obsidian is installed, but Obsidian CLI is off. Turn on Command line interface in Obsidian Settings > General, then click Check again.'}
            </p>
          )}

          <Switch
            checked={active}
            disabled={!available || busy}
            label="Use Obsidian as a local knowledgebase"
            onChange={(_, d) => save({ enabled: d.checked })}
          />

          {vaults.length > 0 && (
            <Field label="Obsidian vault" hint="Leave on All detected vaults to search every vault listed in Obsidian.">
              <select
                value={status.vault || ''}
                disabled={!available || busy}
                onChange={e => save({ vault: e.target.value })}
              >
                <option value="">All detected vaults (default)</option>
                {vaults.map(v => (
                  <option key={v.id} value={v.name}>{v.name}{v.open ? ' (open)' : ''}</option>
                ))}
              </select>
            </Field>
          )}
        </>
      )}

      {error && <p className="form-error" role="alert">{error}</p>}
    </div>
  );
}
