import React, { useEffect, useRef, useState } from 'react';
import {
  Badge,
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  Spinner,
  Textarea,
} from '@fluentui/react-components';
import { CheckmarkCircle20Regular, Dismiss24Regular, ErrorCircle20Regular, ShieldCheckmark20Regular } from '@fluentui/react-icons';

const TRANSPORT_LABEL = {
  streamable_http: 'Streamable HTTP',
  sse: 'HTTP+SSE',
};

/**
 * Guided dialog for adding a user-defined remote MCP server:
 * 1. Enter remote URL -> probe endpoint for transport (Streamable HTTP vs HTTP+SSE) and auth requirement.
 * 2. If auth is required, prompt for bearer token and test the connection.
 * 3. Save to vault-settings/user_mcps.json (token stored separately in vault-settings/mcp_keys.json) and connect live.
 */
export default function RemoteMcpDialog({ open, api, online, onAdded, onClose }) {
  const [url, setUrl] = useState('');
  const [probing, setProbing] = useState(false);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [probe, setProbe] = useState(null); // { ok, auth_required, transport, error, tools, suggested_name, server_info }
  const [transport, setTransport] = useState('streamable_http');
  const [token, setToken] = useState('');
  const [tested, setTested] = useState(null); // { ok, error, tools }
  const [name, setName] = useState('');
  const [use, setUse] = useState('');
  const [error, setError] = useState('');
  const reqSeq = useRef(0);

  useEffect(() => {
    reqSeq.current += 1;
    if (!open) return;
    setUrl('');
    setProbing(false);
    setTesting(false);
    setSaving(false);
    setProbe(null);
    setTransport('streamable_http');
    setToken('');
    setTested(null);
    setName('');
    setUse('');
    setError('');
  }, [open]);

  async function handleProbe(e) {
    if (e) e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) { setError('Enter a remote MCP server URL.'); return; }
    const seq = ++reqSeq.current;
    setError('');
    setProbing(true);
    setTested(null);
    try {
      const res = await api.probeRemoteMcp({ url: trimmed, transport: 'auto', test: false });
      if (reqSeq.current !== seq) return;
      setProbe(res);
      if (res.transport) setTransport(res.transport);
      if (res.suggested_name && !name) setName(res.suggested_name);
      if (res.error && !res.auth_required) setError(res.error);
      if (res.ok && !res.auth_required) {
        // No auth required: run a live handshake/list_tools check so the user sees discovered tools right away.
        try {
          const check = await api.probeRemoteMcp({ url: trimmed, transport: res.transport || 'streamable_http', test: true });
          if (reqSeq.current !== seq) return;
          setTested(check);
        } catch { /* initial probe already succeeded */ }
      }
    } catch (err) {
      if (reqSeq.current !== seq) return;
      setProbe(null);
      setError(err?.message || 'Could not probe that URL.');
    } finally {
      if (reqSeq.current === seq) setProbing(false);
    }
  }

  async function handleTest() {
    const trimmed = url.trim();
    if (!trimmed) return;
    if (probe?.auth_required && !token.trim()) {
      setError('Enter your bearer token before testing the connection.');
      return;
    }
    const seq = ++reqSeq.current;
    setError('');
    setTesting(true);
    try {
      const res = await api.probeRemoteMcp({
        url: trimmed,
        token: probe?.auth_required ? (token.trim() || null) : null,
        transport,
        test: true,
      });
      if (reqSeq.current !== seq) return;
      setTested(res);
      if (!res.ok) setError(res.error || 'Connection test failed.');
    } catch (err) {
      if (reqSeq.current !== seq) return;
      setTested({ ok: false, error: err?.message || 'Connection test failed.', tools: [] });
      setError(err?.message || 'Connection test failed.');
    } finally {
      if (reqSeq.current === seq) setTesting(false);
    }
  }

  async function handleSave() {
    const cleanName = name.trim().toLowerCase();
    if (!cleanName) { setError('Enter a server name.'); return; }
    const needsAuth = Boolean(probe?.auth_required);
    if (needsAuth && !token.trim()) {
      setError('This server requires authentication. Enter your token first.');
      return;
    }
    setError('');
    setSaving(true);
    try {
      const updated = await api.addRemoteMcp({
        name: cleanName,
        url: url.trim(),
        transport,
        auth_required: needsAuth,
        token: needsAuth ? (token.trim() || null) : null,
        use: use.trim(),
      });
      onAdded(updated, cleanName);
      onClose();
    } catch (err) {
      setError(err?.message || 'Could not add remote MCP server.');
    } finally {
      setSaving(false);
    }
  }

  const readyToAdd = Boolean(
    probe
    && probe.transport
    && name.trim()
    && (!probe.auth_required || (token.trim() && tested?.ok)),
  );

  return (
    <Dialog open={open} onOpenChange={(e, v) => { if (!v.open && !saving) onClose(); }}>
      <DialogSurface className="edit-dialog">
        <DialogBody>
          <DialogTitle
            action={<Button appearance="subtle" icon={<Dismiss24Regular />} aria-label="Close dialog" disabled={saving} onClick={onClose} />}
          >
            Add remote MCP server
          </DialogTitle>
          <DialogContent>
            <div className="editor-form od-stack">
              <p className="field-hint">
                Connect a remote HTTP MCP server (Streamable HTTP or HTTP+SSE). Saved in your vault settings; tokens are stored owner-only and never written to <code>mcp.json</code>.
              </p>
              {error && <div role="alert" className="form-error">{error}</div>}
              <form onSubmit={handleProbe} className="od-stack">
                <Field label="Remote server URL" required hint="Must start with https:// or http://">
                  <div className="od-row">
                    <Input
                      className="od-fill"
                      autoFocus
                      placeholder="https://mcp.example.com/mcp"
                      value={url}
                      disabled={probing || testing || saving}
                      onChange={(e, v) => {
                        reqSeq.current += 1;
                        setUrl(v.value);
                        setToken('');
                        setProbe(null);
                        setTested(null);
                        setError('');
                      }}
                    />
                    <Button
                      type="submit"
                      appearance={probe ? 'secondary' : 'primary'}
                      disabled={!online || !url.trim() || probing || testing || saving}
                    >
                      {probing ? 'Checking…' : 'Check server'}
                    </Button>
                  </div>
                </Field>
              </form>

              {probing && (
                <div className="od-row" role="status">
                  <Spinner size="tiny" />
                  <span>Polling endpoint for transport and authentication…</span>
                </div>
              )}

              {probe && probe.transport && (
                <div className="od-stack">
                  <div className="od-row">
                    <Badge appearance="tint" color="brand" size="medium">
                      {TRANSPORT_LABEL[transport] || transport}
                    </Badge>
                    {probe.auth_required ? (
                      <Badge appearance="tint" color="warning" size="medium" icon={<ShieldCheckmark20Regular />}>
                        Authentication required
                      </Badge>
                    ) : (
                      <Badge appearance="tint" color="success" size="medium" icon={<CheckmarkCircle20Regular />}>
                        No authentication required
                      </Badge>
                    )}
                  </div>

                  <Field label="Transport">
                    <select
                      aria-label="Transport"
                      value={transport}
                      disabled={testing || saving}
                      onChange={e => { reqSeq.current += 1; setTransport(e.target.value); setTested(null); }}
                    >
                      <option value="streamable_http">Streamable HTTP</option>
                      <option value="sse">HTTP+SSE</option>
                    </select>
                  </Field>

                  {probe.auth_required && (
                    <Field
                      label="Bearer token"
                      required
                      hint="Sent as Authorization: Bearer <token>. Stored owner-only beside your vault."
                    >
                      <div className="od-row">
                        <Input
                          className="od-fill"
                          type="password"
                          autoComplete="off"
                          placeholder="Paste your access token"
                          value={token}
                          disabled={testing || saving}
                          onChange={(e, v) => { reqSeq.current += 1; setToken(v.value); setTested(null); setError(''); }}
                        />
                        <Button
                          appearance="secondary"
                          disabled={!online || !token.trim() || testing || saving}
                          onClick={handleTest}
                        >
                          {testing ? 'Testing…' : 'Test connection'}
                        </Button>
                      </div>
                    </Field>
                  )}

                  {!probe.auth_required && (
                    <div className="od-row">
                      <Button appearance="outline" disabled={!online || testing || saving} onClick={handleTest}>
                        {testing ? 'Testing…' : 'Test connection'}
                      </Button>
                    </div>
                  )}

                  {tested && (
                    <div className="inline-note od-row" role="status">
                      {tested.ok ? <CheckmarkCircle20Regular /> : <ErrorCircle20Regular />}
                      <span>
                        {tested.ok
                          ? `Connection verified (${tested.tools?.length || 0} ${tested.tools?.length === 1 ? 'tool' : 'tools'} found).`
                          : (tested.error || 'Connection test failed.')}
                      </span>
                    </div>
                  )}

                  <Field label="Server name" required hint="Lowercase letters, digits, hyphens or underscores (used as the tool prefix).">
                    <Input
                      maxLength={64}
                      value={name}
                      disabled={saving}
                      onChange={(e, v) => setName(v.value)}
                      placeholder="my-remote-mcp"
                    />
                  </Field>

                  <Field label="When to use (optional)" hint="One sentence helping ZenBot route tasks to this server.">
                    <Textarea
                      rows={2}
                      resize="vertical"
                      value={use}
                      disabled={saving}
                      onChange={(e, v) => setUse(v.value)}
                      placeholder="Query project tickets and issues."
                    />
                  </Field>
                </div>
              )}
            </div>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" disabled={saving} onClick={onClose}>Cancel</Button>
            <Button appearance="primary" disabled={!online || !readyToAdd || saving} onClick={handleSave}>
              {saving ? 'Adding…' : 'Add server'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/**
 * Inline editor for a user-added remote MCP server's routing usage hint.
 */
export function RemoteMcpUseEditor({ server, ctx, onSaved }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(server.use || '');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!editing) setDraft(server.use || '');
  }, [server.use, editing]);

  async function save(e) {
    e.preventDefault();
    setSaving(true);
    const updated = await ctx.guard(() => ctx.api.updateRemoteMcp(server.name, { use: draft.trim() }));
    setSaving(false);
    if (!updated) return;
    onSaved(updated);
    setEditing(false);
    ctx.notify(`Updated usage hint for ${server.name}`);
  }

  if (!editing) {
    return (
      <div className="od-row">
        <p className="od-fill">{server.use || 'No description.'}</p>
        <Button appearance="subtle" size="small" disabled={!ctx.online} onClick={() => setEditing(true)}>
          Edit hint
        </Button>
      </div>
    );
  }

  return (
    <form className="od-stack" onSubmit={save}>
      <Field label="When to use" hint="One sentence helping ZenBot route tasks to this server.">
        <Textarea
          rows={2}
          resize="vertical"
          autoFocus
          value={draft}
          disabled={saving}
          onChange={(e, v) => setDraft(v.value)}
          placeholder="Query project tickets and issues."
        />
      </Field>
      <div className="od-row">
        <Button appearance="primary" size="small" type="submit" disabled={!ctx.online || saving}>
          {saving ? 'Saving…' : 'Save hint'}
        </Button>
        <Button appearance="secondary" size="small" disabled={saving} onClick={() => { setDraft(server.use || ''); setEditing(false); }}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
