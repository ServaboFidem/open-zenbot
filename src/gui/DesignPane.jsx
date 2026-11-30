import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Button, Dropdown, Input, Option } from '@fluentui/react-components';
import { Comment20Regular, Dismiss16Regular, Edit20Regular, History20Regular, Options20Regular, PanelRightContract20Regular, PanelRightExpand20Regular, SplitVertical20Regular } from '@fluentui/react-icons';
import { acceptGo, acceptPick, acceptReady, addPick, commentState, fragmentFor, frameKey, goTo, keepHeld, MAX_PICKS, pageFor, pinsFor, showingLine, versionLabel } from './design.js';
import { body, canChange, count, EMPTY, frameMessages, HOLD, onPage as pendingOn, RESTORE_CONFIRM, restorable, saveLabel, saveWhy, setImage, setText, setTweak, slotFor, slotsBehind, unsavedLabel, whyNot } from './design-edits.js';
import DesignCompare from './DesignCompare';
import DesignEditor from './DesignEditor';
import DesignPendingBar from './DesignPendingBar';
import ExportMenu from './ExportMenu';
import PreviewFrame from './PreviewFrame';
import TweaksPanel from './TweaksPanel';

// The docked design pane in a studio bot's conversation: frames one page of a site version (the newest unless the menu
// picks another; the page the app holds, `page`, when that version has it, else its entry) with the harness's bridge.
// A page picker lists the shown version's pages, and a link between pages in the frame opens that page of the same
// version. Three exclusive modes on the newest version: Comment (a click in the frame comes back as a pick, which becomes
// a chip on the page shown), Edit (a pick on a slot opens the editor) and Tweaks (the knobs). Edits and tweaks collect as
// `pending` (the app holds it, per page) and the frame shows the page's own; one save sends every page's changes and
// makes a new site version. The framed page is made by a bot: every message from it goes through acceptReady, acceptGo
// or acceptPick, and a pick only ever becomes a chip or opens the editor on text the harness gave (the slots answer).
const post = (frame, msg) => { try { frame.current?.contentWindow?.postMessage(msg, '*'); } catch { /* frame gone */ } };  // opaque origin: '*' is the only target
const NOT_A_SLOT = "This element can't be edited directly. Comment on it instead.";

export default function DesignPane({ api, convId, revisions, page, onPage, onKeepPage, picks, onPicks, pending = EMPTY, onPending, onSaved, onStale, disabled, reveal = 0 }) {
  const newest = revisions.at(-1);
  const [shownKey, setShownKey] = useState(null);  // null follows the newest
  const [open, setOpen] = useState(true);
  const [loads, setLoads] = useState(0);         // ready signals from the current frame; 0 until its script runs
  const [loaded, setLoaded] = useState(false);   // the frame's load event; loaded with no ready means no bridge (over 5 MB)
  const [mode, setMode] = useState(null);        // null | 'comment' | 'edit' | 'tweaks'
  const [comparing, setComparing] = useState(false);
  const [slots, setSlots] = useState(null);      // GET .../design/slots?page= for the newest version; null until read
  const [slotsWhy, setSlotsWhy] = useState('');  // the harness's sentence when the slots could not be read
  const [editing, setEditing] = useState(null);  // { slot, rect, before }: the editor open on one slot
  const [note, setNote] = useState('');          // a sentence under the frame: a save's refusal, "Nothing changed.", not a slot
  const [saving, setSaving] = useState(false);   // a save or restore on its way: the editor and the tweaks wait
  const [slotsRead, setSlotsRead] = useState(0); // bumped to read the slots again after a refusal
  const busy = useRef(false);                    // the same, at once: a second click before the next render does nothing
  const frame = useRef(null), stage = useRef(null);
  const shown = revisions.find(r => r.key === shownKey) || newest;
  const onNewest = shown.key === newest.key;
  const shownPage = pageFor(shown, page);        // the page on screen
  const editPage = pageFor(newest, page);        // the newest version's page: slots, edits and picks go on it (shownPage on the newest)
  const pages = shown.pages || [];
  // the page's address unsigned: the frame signs it when it is made (PreviewFrame), keyed by this address
  const unsigned = useMemo(() => api.designPageAddress(convId, shown.design, shown.version, shownPage), [api, convId, shown.design, shown.version, shownPage]);
  const [held, setHeld] = useState(null);  // the last page link taken: its address, fragment and count (design.js `goTo`)
  const hash = fragmentFor(held, unsigned);
  const key = frameKey(held, unsigned);  // every link makes a new frame, signed afresh
  const ready = loads > 0;
  const many = new Set(revisions.map(r => r.design)).size > 1;
  const newestName = `Version ${newest.version}`;
  const n = count(pending);
  const full = picks.length >= MAX_PICKS;
  // a newest version with no attachment of its own cannot take a comment (design.js `commentState`)
  const { can: canPick, why } = commentState({ onNewest, ready, loaded, disabled, comparing, full, attId: newest.attId, newestName });
  const commenting = mode === 'comment' && canPick;
  const pageSlots = slots && slots.page === editPage ? slots : null;  // an answer for another page is never edited with
  const changeable = canChange({ onNewest, ready, disabled, comparing }) && !!pageSlots;
  const whyChange = whyNot({ onNewest, ready, loaded, disabled, comparing, newestLabel: newestName }) || (pageSlots ? '' : slotsWhy || 'The design is still loading.');
  const editingOn = mode === 'edit' && changeable, tweaking = mode === 'tweaks' && changeable;
  const canRestore = restorable(shown, newest, comparing);
  const pins = onNewest ? pinsFor(picks, shownPage) : [];
  const pinsKey = JSON.stringify(pins);
  const onShown = pendingOn(pending, editPage);
  const latest = useRef({});
  latest.current = { commenting, editingOn: editingOn && !saving, picks, onPicks, slots: pageSlots, pending, pages, onPage, shownPage,
    addressOf: p => api.designPageAddress(convId, shown.design, shown.version, p) };

  // A layout effect runs before the frame can post anything, so no message from it is missed.
  useLayoutEffect(() => {
    const onMessage = e => {
      const win = frame.current?.contentWindow;
      if (acceptReady(e, win)) { setLoads(k => k + 1); return; }
      const l = latest.current;
      const go = acceptGo(e, win, l.pages);  // only a page the shown version lists; the same version, changes waiting or not
      if (go) {
        setHeld(was => goTo(was, go, l.addressOf(go.page)));  // the fragment goes on after the frame's signature
        if (go.page !== l.shownPage) l.onPage(go.page);
        return;
      }
      const p = acceptPick(e, win);
      if (!p) return;
      if (l.commenting) {
        const next = addPick(l.picks, p, l.shownPage);
        if (next !== l.picks) { l.picks = next; l.onPicks(next); }  // a second pick before the next render builds on the first
      } else if (l.editingOn) {
        const slot = slotFor(l.slots, p);  // the text shown comes from the slots answer, never from the pick
        setNote(slot ? '' : NOT_A_SLOT);
        setEditing(slot ? { slot, rect: p.rect, before: l.pending } : null);
      }
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, []);
  // A new frame (another version or page, a new conversation, the pane shown again, Compare closed) starts unready, in no mode.
  useLayoutEffect(() => { setLoads(0); setLoaded(false); setMode(null); setHeld(h => keepHeld(h, unsigned)); }, [unsigned, open, comparing]);
  // a link within the page shown makes a new frame too: it starts unready, in the same mode, and is sent it all again
  useLayoutEffect(() => { setLoads(0); setLoaded(false); }, [key]);
  useEffect(() => { setShownKey(null); }, [newest.key]);  // a new version brings the pane to it (the app opens it on its page)
  useEffect(() => { if (reveal) setOpen(true); }, [reveal]);  // the app held a message for the pending changes: show them
  useEffect(() => { if ((mode === 'comment' && !canPick) || ((mode === 'edit' || mode === 'tweaks') && !changeable)) setMode(null); }, [mode, canPick, changeable]);
  useEffect(() => { if (!editingOn) setEditing(null); }, [editingOn]);
  useEffect(() => { if (ready) post(frame, { zen: 'mode', pick: commenting || editingOn }); }, [commenting, editingOn, loads]);
  useEffect(() => { if (ready) post(frame, { zen: 'pins', pins }); }, [pinsKey, loads]);
  // Every change to pending, and every new frame, shows the page's own pending state (and the tweaks) again from the saved design.
  useEffect(() => { if (ready && onNewest) for (const m of frameMessages(pending, shownPage, slots)) post(frame, m); }, [pending, slots, loads, onNewest, shownPage]);
  // The slots are read for the newest version's page: again when the page changes, and when a task ends (it may have
  // changed the files).
  useEffect(() => {
    if (disabled || !editPage) return undefined;
    let current = true;
    setSlots(null); setSlotsWhy('');
    api.designSlots(convId, editPage).then(s => {
      if (!current) return;
      setSlots(s);
      if (slotsBehind(s, newest)) { onKeepPage?.(newest.design, s.version, editPage, 'catch_up'); onStale?.(); }  // a catch-up stays on this page; a bot's version does not
    }).catch(e => { if (current) setSlotsWhy(e?.message || ''); });
    return () => { current = false; };
  }, [convId, newest.key, editPage, disabled, slotsRead]);

  // A 409 means the design or the task moved on: the conversation and the slots are read again, the sentence stays.
  function refused(e, fallback) {
    setNote(e?.message || fallback);
    if (e?.status === 409) { onStale?.(); setSlotsRead(k => k + 1); }
  }
  async function save() {
    if (busy.current || !pageSlots) return;
    if (slotsBehind(pageSlots, newest)) { setNote(saveWhy({ slots: pageSlots, newest })); return; }  // the pane is behind the files
    busy.current = true; setSaving(true); setNote('');
    try {
      const r = await api.saveDesignChanges(convId, body(pending, pageSlots.version, editPage));  // every page's changes and the tweaks, one request
      onPending(EMPTY); setEditing(null);
      if (r?.version == null) setNote('Nothing changed.');
      else onKeepPage?.(newest.design, r.version, shownPage);  // the new version opens on the page on screen when it has it
      if (r?.conversation) onSaved(r.conversation);
    } catch (e) { refused(e, 'The changes could not be saved.'); }  // the changes stay
    finally { busy.current = false; setSaving(false); }
  }
  async function restore() {
    if (busy.current || !window.confirm(RESTORE_CONFIRM(shown.version))) return;
    busy.current = true; setSaving(true); setNote('');
    try {
      const r = await api.restoreDesign(convId, shown.version, newest.version);
      onPending(EMPTY);
      if (r?.version == null) setNote('Nothing changed.');
      else onKeepPage?.(newest.design, r.version, shownPage);
      if (r?.conversation) onSaved(r.conversation);
    } catch (e) { refused(e, 'This version could not be restored.'); }
    finally { busy.current = false; setSaving(false); }
  }
  const restoreWhy = disabled ? 'Wait for the task to finish before changing the design.' : n ? HOLD : '';
  const modeButton = (key, label, icon, can, title) => <Button appearance={mode === key && can ? 'primary' : 'outline'} icon={icon} aria-pressed={mode === key && can} disabledFocusable={!can} title={title} onClick={() => { setNote(''); setMode(m => m === key ? null : key); }}>{label}</Button>;

  const saveBlocked = saveWhy({ disabled, slots: pageSlots, newest });
  if (!open) return <section className="design-pane" aria-label="Design"><Button appearance="subtle" icon={<PanelRightExpand20Regular/>} aria-label="Show the design" title="Show the design" onClick={() => setOpen(true)}/>{n > 0 && <Button className="design-unsaved" appearance="transparent" size="small" title="Show the design to save or discard them" onClick={() => setOpen(true)}>{unsavedLabel(n)}</Button>}</section>;
  return <section className="design-pane open" aria-label="Design">
    <header className="design-pane-head">
      <div className="od-row design-pane-top">
        <strong className="od-fill">{shown.title}</strong>
        {pages.length > 1 && <Dropdown className="design-page" aria-label="Page" value={shownPage} selectedOptions={[shownPage]} onOptionSelect={(e, d) => d.optionValue && d.optionValue !== shownPage && onPage(d.optionValue)}>{pages.map(p => <Option key={p} value={p} text={p}>{p}</Option>)}</Dropdown>}
        {!comparing && <Dropdown className="design-version" aria-label="Version" value={versionLabel(shown, many)} selectedOptions={[shown.key]} onOptionSelect={(e, d) => d.optionValue && setShownKey(d.optionValue === newest.key ? null : d.optionValue)}>{[...revisions].reverse().map(r => <Option key={r.key} value={r.key} text={versionLabel(r, many)}>{versionLabel(r, many)}</Option>)}</Dropdown>}
        {revisions.length > 1 && <Button appearance={comparing ? 'primary' : 'subtle'} icon={<SplitVertical20Regular/>} aria-pressed={comparing} title="Show this page in two versions side by side" onClick={() => { setComparing(v => !v); setEditing(null); }}>Compare</Button>}
        {canRestore && <Button appearance="outline" icon={<History20Regular/>} disabledFocusable={!!restoreWhy || saving} title={restoreWhy || `Make Version ${shown.version} the newest version`} onClick={restore}>Restore</Button>}
        {!comparing && <ExportMenu key={`${shown.key}/${shownPage}`} api={api} convId={convId} shown={shown} page={shownPage} pages={pages} isNewest={onNewest} disabled={disabled}/>}
        <Button appearance="subtle" icon={<PanelRightContract20Regular/>} aria-label="Hide the design" title="Hide the design" onClick={() => setOpen(false)}/>
      </div>
      {!comparing && <p className="design-shown" aria-live="polite">{showingLine(shown, shownPage, newest)}</p>}
      <div className="od-row design-modes" role="toolbar" aria-label="Design tools">
        {modeButton('comment', 'Comment', <Comment20Regular/>, canPick, why)}
        {modeButton('edit', 'Edit', <Edit20Regular/>, changeable, whyChange || 'Click a text or a picture in the design to change it')}
        {modeButton('tweaks', 'Tweaks', <Options20Regular/>, changeable, whyChange || 'Adjust the colours and sizes the Designer made adjustable, on every page')}
      </div>
    </header>
    {tweaking && <TweaksPanel disabled={saving} knobs={pageSlots.tweaks} values={pending.tweaks} onChange={(name, value) => onPending(setTweak(pending, name, value, pageSlots))} onReset={() => onPending({ ...pending, tweaks: {} })}/>}
    {comparing
      ? <DesignCompare revisions={revisions} page={shownPage} addressFor={(r, p) => api.designPageAddress(convId, r.design, r.version, p)} label={r => versionLabel(r, many)}/>
      : <div className="design-stage" ref={stage}>
        <PreviewFrame key={key} unsigned={unsigned} hash={hash} frameRef={frame} onLoad={() => setLoaded(true)} title={`${shown.title}: ${shownPage}, version ${shown.version}`}/>
        {editing && <DesignEditor key={editing.slot.id} disabled={saving} slot={editing.slot} rect={editing.rect} stage={stage.current}
          text={onShown.texts[editing.slot.id] ?? editing.slot.text} picture={onShown.images[editing.slot.id]}
          onText={t => onPending(setText(pending, editPage, editing.slot.id, t, pageSlots))} onPicture={p => onPending(setImage(pending, editPage, editing.slot.id, p, pageSlots))}
          onDone={() => setEditing(null)} onCancel={() => { onPending(editing.before); setEditing(null); }}/>}
      </div>}
    {note && <p className="design-note" role="status">{note}</p>}
    {n > 0 && <DesignPendingBar count={n} label={saveLabel(pending, pageSlots?.version ?? newest.version)} saving={saving} canSave={!!pageSlots && !saveBlocked} why={saveBlocked} onSave={save} onDiscard={() => { onPending(EMPTY); setEditing(null); }}/>}
  </section>;
}

// Above the composer: one row per pick, its pin number, what was picked and the note to send with it.
export function PickChips({ picks, onPicks }) {
  if (!picks.length) return null;
  const setNote = (i, note) => onPicks(picks.map((p, j) => j === i ? { ...p, note } : p));
  return <ol className="pick-chips" aria-label="Comments on the design">{picks.map((p, i) => <li className="pick-chip od-row" key={i}><span className="pick-n">{i + 1}</span><span className="pick-target" title={p.text || p.selector}>[{p.elementId || p.tag}]</span><Input className="od-fill" size="small" value={p.note} maxLength={1000} placeholder="What should change here?" aria-label={`Note for comment ${i + 1}`} onChange={(e, d) => setNote(i, d.value)}/><Button appearance="subtle" size="small" icon={<Dismiss16Regular/>} aria-label={`Remove comment ${i + 1}`} title="Remove" onClick={() => onPicks(picks.filter((_, j) => j !== i))}/></li>)}</ol>;
}

// Under a sent message: the comments it carried, numbered as they were pinned.
export function SentComments({ comments }) {
  return <ol className="pick-chips sent">{comments.map((c, i) => <li className="pick-chip od-row" key={i}><span className="pick-n">{i + 1}</span><span className="pick-target">[{String(c.element_id || c.tag || '')}]</span><span className="od-fill">{String(c.note || '')}</span></li>)}</ol>;
}
