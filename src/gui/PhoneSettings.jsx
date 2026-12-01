import React, { useEffect, useRef, useState } from 'react';
import { Button, Field, Input, Switch } from '@fluentui/react-components';
import { anchorId } from './settings-index';
import { DESKTOP_LINE, PORT_BUSY, SECTION_NOTE, canChangePort, canSwitch, createCodeActions, countdown, curlLine, expiresLine, keptPortDraft, pairHost, pairLink, pollMs, portProblem, qrModules, switchedOn } from './phone.js';
import { createLatest } from './skilltuner.js';
import './mail.css';

const message = e => String(e?.detail || e?.message || 'Something went wrong. Try again.');

function Qr({ text }) {
  const rows = qrModules(text);
  const n = rows.length, quiet = 4;
  const size = n + quiet * 2;
  return <svg role="img" aria-label="QR code to pair a phone" viewBox={`0 0 ${size} ${size}`} width="240" height="240" shapeRendering="crispEdges">
    <rect width={size} height={size} fill="#fff"/>
    {rows.flatMap((row, y) => row.map((dark, x) => dark && <rect key={`${x}-${y}`} x={x + quiet} y={y + quiet} width="1" height="1" fill="#000"/>))}
  </svg>;
}

// Settings > Phone: switch Tailscale serve on, pair a phone with a short-lived code, see and sign out paired phones.
// Props: { api, online, notify }
export function PhoneSettings({ api, online, notify }) {
  const phones = api.phones;
  const [status, setStatus] = useState(null);
  const [list, setList] = useState(null);
  const [code, setCode] = useState(null);   // { code, expires_at, address } while one is shown
  const [now, setNow] = useState(Date.now());
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  const [portText, setPortText] = useState(null);  // the port as typed; null until edited, then kept across polls
  const live = useRef(false);               // a code is out, to be voided on unmount
  const alive = useRef(true);
  const latest = useRef(createLatest());
  const pairingRef = useRef(null);
  const pairing = list?.pairing;

  // Only the newest read's answer is applied (createLatest), so a poll and an action's read cannot overwrite each other.
  async function load() {
    const token = latest.current.start();
    try {
      const [st, ls] = await Promise.all([phones.status(), phones.list()]);
      if (!alive.current || !latest.current.fresh(token)) return;
      setStatus(st); setList(ls);
      pairingRef.current = ls.pairing;
      if (!ls.pairing?.live) { live.current = false; setCode(null); }
    } catch (e) { if (alive.current && latest.current.fresh(token)) setError(message(e)); }
  }
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  // a self-rescheduling poll: the next read is armed after every read, failed or not
  useEffect(() => {
    if (!online) return undefined;
    let timer;
    let stopped = false;
    const tick = async () => {
      await load();
      if (!stopped) timer = setTimeout(tick, pollMs(pairingRef.current));
    };
    tick();
    return () => { stopped = true; clearTimeout(timer); };
  }, [online]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!code) return undefined;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [code]);
  useEffect(() => () => { if (live.current) phones.voidCode().catch(() => {}); }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  async function act(label, fn, done) {
    setBusy(label); setError('');
    try { const r = await fn(); if (done) notify(done); return r; }
    catch (e) { setError(message(e)); return null; }
    finally { setBusy(''); await load(); }
  }
  const toggle = on => act('serve', () => phones.serve(on));
  const portValue = portText ?? String(status?.port ?? '');
  async function savePort(e) {
    e.preventDefault();
    const submitted = portValue;
    const r = await act('port', () => phones.setPort(Number(submitted.trim())), 'Port saved');
    if (r) setPortText(prev => keptPortDraft(prev, submitted));
  }
  // Make and Cancel (phone.js createCodeActions): Make stays busy until its code is shown, a code that arrives after
  // the section has gone is voided, and Cancel takes the code off screen only once the harness voided it.
  const fresh = useRef({});
  fresh.current = { phones, load };  // the actions are made once; they reach this render's api and load
  const codes = useRef(null);
  if (!codes.current) codes.current = createCodeActions({
    makeCode: () => fresh.current.phones.makeCode(),
    voidCode: () => fresh.current.phones.voidCode(),
  }, {
    alive: () => alive.current,
    show: c => {
      latest.current.bump();  // a read sent before this change cannot put the old state back
      if (c) { live.current = true; setCode(c); setNow(Date.now()); } else { live.current = false; setCode(null); }
    },
    error: e => setError(e ? message(e) : ''),
    busy: setBusy,
    reload: () => fresh.current.load(),
  });
  const makeCode = () => codes.current.make();
  const voidCode = () => codes.current.cancel();
  const revoke = p => { if (window.confirm(`Sign out ${p.name}?`)) act('revoke', () => phones.revoke(p.id), 'Phone signed out'); };
  const revokeAll = () => { if (window.confirm('Sign out all phones?')) act('revokeAll', () => phones.revokeAll(), 'All phones signed out'); };
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); setCopied(true); } catch { /* fails quietly */ }
  }

  const heading = <h2 id={anchorId('phone', 'Reach ZenBot from your phone')}>Reach ZenBot from your phone</h2>;
  if (!online) return <section className="resource-row editor-form mail-settings">{heading}<p className="field-hint">ZenBot is offline.</p></section>;

  const on = status?.state === 'on';
  const fix = status?.fix;
  const left = code ? countdown(code.expires_at, now) : '';
  const address = code?.address || status?.address || '';
  return <section className="resource-row editor-form mail-settings">
    {heading}
    {!status && !error && <p className="field-hint">Loading…</p>}
    {status && <>
      <p className="field-hint" role="status">{status.sentence}</p>
      {fix && (fix.startsWith('https://')
        ? <p className="field-hint"><a href={fix} target="_blank" rel="noreferrer">{fix}</a></p>
        : <p className="field-hint"><code>{fix}</code> <Button size="small" appearance="outline" onClick={() => copy(fix)}>{copied ? 'Copied' : 'Copy'}</Button></p>)}
      <Switch label="Reach ZenBot from your phone" checked={switchedOn(status.state)} disabled={!canSwitch(status.state) || busy !== ''}
        onChange={(e, d) => toggle(d.checked)}/>
      <form className="mail-key" onSubmit={savePort}>
        <Field label="Port" hint={canChangePort(status.state)
          ? 'The HTTPS port ZenBot uses on your tailnet name. Pick one no other Tailscale serve uses.'
          : PORT_BUSY}
          validationMessage={portText !== null && portProblem(portValue) ? portProblem(portValue) : undefined}>
          <Input inputMode="numeric" value={portValue} disabled={!canChangePort(status.state) || busy !== ''}
            onChange={(e, d) => setPortText(d.value)}/>
        </Field>
        <div className="mail-actions">
          <Button appearance="primary" type="submit"
            disabled={!canChangePort(status.state) || busy !== '' || portProblem(portValue) !== null || portValue.trim() === String(status.port)}>
            {busy === 'port' ? 'Saving…' : 'Save port'}
          </Button>
        </div>
      </form>
    </>}
    {error && <p className="form-error" role="alert">{error}</p>}
    {on && status.address && <p className="field-hint">Address: <strong>{status.address}</strong></p>}
    <p className="field-hint">{SECTION_NOTE}</p>

    {on && <div className="mail-inbox">
      <h3>Pair a phone</h3>
      {!code && <div className="mail-actions">
        <Button appearance="primary" disabled={busy !== ''} onClick={makeCode}>{busy === 'code' ? 'Making…' : 'Make a pairing code'}</Button>
      </div>}
      {code && <>
        {left ? <>
          <Qr text={pairLink(pairHost(status.name || '', status.port), code.code)}/>
          <p>Code: <code>{code.code}</code></p>
          <p className="field-hint">Or from a terminal:</p>
          {/* no Copy here: the line carries the code, which must not reach the clipboard unless copied by hand */}
          <p><code>{curlLine(address, code.code)}</code></p>
          <p className="field-hint">{left}</p>
          <Button appearance="outline" disabled={busy !== ''} onClick={voidCode}>Cancel this code</Button>
        </> : <>
          <p className="field-hint">That code has expired.</p>
          <Button appearance="outline" onClick={() => { live.current = false; setCode(null); }}>Close</Button>
        </>}
      </>}
      {pairing?.voided && <p className="field-hint">The last code was cancelled after too many wrong tries.</p>}
    </div>}

    <div className="mail-inbox">
      <h3>Paired phones</h3>
      {list && list.phones.length === 0 && <p className="field-hint">No phones are paired.</p>}
      {list?.error && <p className="form-error" role="alert">{list.error}</p>}
      <ul>
        {(list?.phones || []).map(p => <li key={p.id}>
          <strong>{p.name}</strong>{p.you ? ' (this device)' : ''} <span className="field-hint">{expiresLine(p)}</span>{' '}
          <Button size="small" appearance="outline" disabled={busy !== ''} onClick={() => revoke(p)}>Revoke</Button>
        </li>)}
      </ul>
      {list?.phones.length > 0 && <Button appearance="outline" disabled={busy !== ''} onClick={revokeAll}>Sign out all phones</Button>}
    </div>
    <p className="field-hint">{DESKTOP_LINE}</p>
  </section>;
}
