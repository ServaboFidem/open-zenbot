import React, { useEffect, useRef, useState } from 'react';
import { Badge, Button, Field, Textarea } from '@fluentui/react-components';
import { anchorId } from './settings-index';
import { PROMPT_TUNER_PRIVACY, promptTunerErrorLine, promptTunerStatusLine, serverCardLine, serverSourceLine } from './prompttuner.js';
import { createLatest } from './skilltuner.js';

const POLL_MS = 10000;

/**
 * Settings > Memory > Prompt refinements:
 * Approval-gated bot prompt tweaks proposed by PromptTuner while ZenBot dreams.
 */
export function PromptTunerSection({ ctx, onBotUpdated }) {
  const { api, online, guard, notify } = ctx;
  const [status, setStatus] = useState(null);
  const [suggestions, setSuggestions] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [busyId, setBusyId] = useState('');
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState('');
  const latest = useRef(createLatest()).current;

  async function refresh() {
    const seq = latest.start();
    const [st, list] = await Promise.all([
      guard(() => api.promptTuner.status(), { quiet: true }),
      guard(() => api.promptTuner.suggestions(), { quiet: true }),
    ]);
    if (!latest.fresh(seq)) return;
    if (st) setStatus(st);
    if (Array.isArray(list)) setSuggestions(list);
  }

  useEffect(() => {
    if (!online) return undefined;
    refresh();
    const t = setInterval(refresh, POLL_MS);
    return () => clearInterval(t);
  }, [online]);

  async function toggle(enabled) {
    setError('');
    try {
      const st = await api.promptTuner.saveSettings({ enabled });
      latest.bump();
      setStatus(st);
      notify(enabled ? 'Prompt refinements are on' : 'Prompt refinements are off');
    } catch (e) {
      setError(e?.message || 'Could not save PromptTuner setting.');
    }
  }

  async function checkNow() {
    setError('');
    setChecking(true);
    try {
      const st = await api.promptTuner.runNow();
      latest.bump();
      setStatus(st);
      notify('Checking quiet conversations for prompt refinements…');
    } catch (e) {
      setError(e?.message || 'Could not start PromptTuner.');
    } finally {
      setChecking(false);
    }
  }

  async function approve(item, serverOnly = false) {
    setError('');
    setBusyId(item.id);
    try {
      const edited = drafts[item.id];
      const res = await api.promptTuner.approve(item.id, serverOnly ? '' : edited !== undefined ? edited : item.addition);
      latest.bump();
      setSuggestions(list => (list || []).filter(x => x.id !== item.id));
      if (res?.bot && onBotUpdated) onBotUpdated(res.bot);
      notify(item.mcp ? `Updated ${item.bot_name}` : `Updated ${item.bot_name}'s prompt`);
      refresh();
    } catch (e) {
      setError(e?.message || 'Could not apply prompt tweak.');
    } finally {
      setBusyId('');
    }
  }

  async function reject(item) {
    setError('');
    setBusyId(item.id);
    try {
      await api.promptTuner.reject(item.id);
      latest.bump();
      setSuggestions(list => (list || []).filter(x => x.id !== item.id));
      notify(`Rejected prompt tweak for ${item.bot_name}`);
      refresh();
    } catch (e) {
      setError(e?.message || 'Could not reject prompt tweak.');
    } finally {
      setBusyId('');
    }
  }

  const problem = promptTunerErrorLine(status);
  const canToggleOn = Boolean(status && (!status.why_not || status.why_not !== 'Switch on dreaming first.'));

  return (
    <div className="resource-row editor-form od-stack">
      <h3 id={anchorId('memory', 'Prompt refinements')}>Prompt refinements (PromptTuner)</h3>
      {!status ? (
        <p className="field-hint">{online ? 'Loading…' : 'The harness is offline.'}</p>
      ) : (
        <>
          <div className="od-row">
            <label className="od-row od-fill">
              <input
                type="checkbox"
                checked={status.enabled}
                disabled={!online || (!status.enabled && !canToggleOn)}
                onChange={e => toggle(e.target.checked)}
              />
              Propose bot prompt refinements while ZenBot dreams (requires your approval)
            </label>
            <Button
              appearance="outline"
              disabled={!online || !status.ready || checking}
              onClick={checkNow}
            >
              {checking ? 'Starting…' : 'Check now'}
            </Button>
          </div>
          <p className="field-hint">{PROMPT_TUNER_PRIVACY}</p>
          <p className="quiet-line" aria-live="polite">{promptTunerStatusLine(status)}</p>
          {(problem || error) && <p className="form-error" role="alert">{error || problem}</p>}

          <h4>Pending prompt tweaks</h4>
          {suggestions === null ? null : suggestions.length === 0 ? (
            <p className="quiet-line">No pending prompt refinements.</p>
          ) : (
            <div className="od-stack" aria-label="Pending prompt refinements">
              {suggestions.map(s => {
                const draft = drafts[s.id] !== undefined ? drafts[s.id] : s.addition;
                const busy = busyId === s.id;
                const isServer = Boolean(s.mcp);
                const cleared = !draft.trim();
                const sourceLine = serverSourceLine(s);
                return (
                  <article className="resource-row od-stack" key={s.id}>
                    <div className="od-row">
                      <Badge appearance="tint" color="brand" size="small">{s.bot_name}</Badge>
                      <strong className="od-fill">{s.title}</strong>
                    </div>
                    {isServer && <p className="quiet-label">{serverCardLine(s)}</p>}
                    {isServer && sourceLine && <p className="quiet-label">{sourceLine}</p>}
                    <p>{s.reason}</p>
                    <Field label="Proposed addition (editable before approval)">
                      <Textarea
                        rows={3}
                        resize="vertical"
                        value={draft}
                        disabled={busy || !s.bot_exists}
                        onChange={(e, v) => setDrafts(d => ({ ...d, [s.id]: v.value }))}
                      />
                    </Field>
                    <details>
                      <summary>Preview current vs. updated instructions</summary>
                      <div className="od-stack">
                        <p className="quiet-label">Current instructions</p>
                        <pre className="full-text">{s.current_instructions || '(none)'}</pre>
                        <p className="quiet-label">After approval</p>
                        <pre className="full-text">{cleared ? 'No change to the prompt' : s.current_instructions ? `${s.current_instructions.trimEnd()}\n\n${draft.trim()}` : draft.trim()}</pre>
                      </div>
                    </details>
                    <div className="od-row">
                      <Button
                        appearance="primary"
                        disabled={!online || busy || !s.bot_exists || (cleared && !isServer)}
                        onClick={() => approve(s)}
                      >
                        {busy ? 'Applying…' : 'Approve & apply'}
                      </Button>
                      {isServer && (
                        <Button
                          appearance="outline"
                          disabled={!online || busy || !s.bot_exists}
                          onClick={() => approve(s, true)}
                        >
                          Add server only
                        </Button>
                      )}
                      <Button
                        appearance="outline"
                        disabled={!online || busy}
                        onClick={() => reject(s)}
                      >
                        Reject
                      </Button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
