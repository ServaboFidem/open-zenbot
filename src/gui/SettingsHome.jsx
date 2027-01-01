import React from 'react';
import { Field, Input } from '@fluentui/react-components';
import { Alert24Regular, Apps24Regular, CalendarLtr24Regular, Camera24Regular, BrainCircuit24Regular, Code24Regular, Database24Regular, Document24Regular, Folder24Regular, Info24Regular, PlugConnected24Regular, Phone24Regular, Pulse24Regular, Search24Regular, Sparkle24Regular, Speaker224Regular } from '@fluentui/react-icons';
import { PANELS, searchSettings } from './settings-index';

export const PANEL_ICONS = {
  models: <BrainCircuit24Regular/>, mcps: <PlugConnected24Regular/>, skills: <Sparkle24Regular/>, programs: <Code24Regular/>, folders: <Folder24Regular/>, calendar: <CalendarLtr24Regular/>,
  tracing: <Pulse24Regular/>, ledger: <Document24Regular/>, memory: <Database24Regular/>, notifications: <Alert24Regular/>, apps: <Apps24Regular/>, speakers: <Speaker224Regular/>, webcam: <Camera24Regular/>, phone: <Phone24Regular/>, about: <Info24Regular/>,
};

// The Settings home screen: a tile per panel, and a search that lists the panels and sections holding the words typed.
// query, setQuery: what is typed, kept by the page so it is still there after a look at one result;
// extra: live sections for the search (settings-index.js); onOpen(panelId, anchor) opens a panel, at a section when anchor is set;
// badges: a count per panel id (SkillTuner's waiting suggestions on Skills), shown on its tile when above 0.
export function SettingsHome({ query, setQuery, extra, onOpen, badges = {} }) {
  const searching = !!query.trim();
  const results = searching ? searchSettings(query, extra) : [];
  return <>
    <div className="search-field settings-search"><Field label="Search settings">
      <Input type="search" contentBefore={<Search24Regular/>} value={query} placeholder="A setting, a key, a program…"
        onChange={(e, d) => setQuery(d.value)} onKeyDown={e => { if (e.key === 'Escape') setQuery(''); }}/>
    </Field></div>
    {!searching && <div className="settings-grid">{PANELS.map(p => <button key={p.id} type="button" className="settings-tile" onClick={() => onOpen(p.id, '')}>
      <span className="settings-tile-icon">{PANEL_ICONS[p.id]}</span><strong>{p.name}{badges[p.id] > 0 && <> <span className="nav-count settings-tile-count" aria-label={`${badges[p.id]} waiting`}>{badges[p.id]}</span></>}</strong><span className="settings-tile-text">{p.description}</span>
    </button>)}</div>}
    {/* always on the page, so a screen reader hears the first count too */}
    <p className="field-hint settings-count" aria-live="polite">{!searching ? '' : !results.length ? `No settings match “${query.trim()}”.` : results.length === 1 ? '1 match' : `${results.length} matches`}</p>
    {searching && !!results.length && <>
      <div className="settings-panel" role="list">
        {results.map((m, i) => <div role="listitem" key={`${m.panel}:${m.anchor}:${m.section}:${i}`}><button type="button" className="settings-result" onClick={() => onOpen(m.panel, m.anchor)}>
          <span className="settings-tile-icon">{PANEL_ICONS[m.panel]}</span>
          <span className="od-field od-fill"><strong>{m.section === m.panelName ? m.panelName : `${m.panelName} › ${m.section}`}</strong>{m.text !== m.section && <span>{m.text}</span>}</span>
        </button></div>)}
      </div>
    </>}
  </>;
}
