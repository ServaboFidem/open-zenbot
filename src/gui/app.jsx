import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { FluentProvider, webLightTheme, Button, Input, Textarea, Field, Badge, Switch, Dialog, DialogSurface, DialogBody, DialogTitle, DialogContent, DialogActions, Spinner, ProgressBar } from '@fluentui/react-components';
import { Speaker224Regular, Code20Regular, Add24Regular, DesignIdeas24Regular, ArrowLeft24Regular, Chat24Regular, ArrowRight24Regular, ArrowUp24Regular, Checkmark24Regular, ChevronRight24Regular, Clock24Regular, Dismiss24Regular, Grid24Regular, People24Regular, Play24Regular, PlugConnected24Regular, Search24Regular, Settings24Regular, ShieldCheckmark24Regular, Sparkle24Regular, Stop24Regular, Document24Regular, Bot24Regular, Navigation24Regular, Record24Regular, CalendarLtr24Regular, Mail24Regular, Folder24Regular, Globe20Regular, Search20Regular, WindowConsole20Regular, BrainCircuit20Regular, Wrench20Regular, ChatSparkle20Regular, Play20Regular, CheckmarkCircle20Regular, ErrorCircle20Regular, Pause20Regular, ShieldCheckmark20Regular, ArrowMinimize20Regular, BookOpen20Regular, Database20Regular, Flag20Regular, Attach24Regular, Dismiss16Regular, PanelRightContract20Regular, PanelRightExpand20Regular } from '@fluentui/react-icons';
import './styles.css';
import KnowledgePanel from './KnowledgePanel';
import Markdown from './Markdown';
import { MediaGrid, MediaProvider } from './MediaCards';
import { addChips, afterSend, blindLine, chipRefused, chipUploaded, DOCUMENT_SUFFIXES, holdLine, PICTURE_TYPES, removeChip, sendable, sentFiles, stillSendable, sizeLabel, toBase64, uploadName } from './chat-files.js';
import { attachmentItem, previewFrameUrl } from './media.js';
import ConversationPicker from './ConversationPicker';
import { TodayCard } from './TodayCard';
import { MorningSettings } from './MorningSettings';
import { todayChatKey } from './morning.js';
import DesignSystemPicker from './DesignSystemPicker';
import DesignPane, { PickChips, SentComments } from './DesignPane';
import { clearsComposer, commentsFor, keepShownPage, pageFor, picksFor, picksSent, redoTarget, shownPageFor, siteVersions, startedFrom, withPicks, withShownPage } from './design.js';
import { dropMissing, dropStale, EMPTY as NO_DESIGN_CHANGES, HOLD as HOLD_FOR_CHANGES, holdsSend, pendingFor, withPending } from './design-edits.js';
import { JobModels, ModelProvidersTab } from './ModelSettings';
import { ModelsPage } from './ModelsPage';
import { ToolCard, toolForm } from './ToolCard';
import { DreamSection } from './DreamSection.jsx';
import { TracingSettingsTab } from './TracingSettings';
import { AllowedFoldersTab } from './AllowedFolders';
import { ProgramsPage } from './AgentSettings';
import { CalendarSettings } from './CalendarSettings';
import { MailSettings } from './MailSettings';
import { TelnyxSettings } from './TelnyxSettings';
import { PhoneSettings } from './PhoneSettings';
import { TextReminders } from './TextReminders';
import { NotificationsPage } from './NotificationsPage';
import { SonosSettings } from './SonosSettings';
import { WifiSpeakers } from './WifiSpeakers';
import SonosPage from './SonosPage';
import { showsSonos } from './sonos-panel.js';
import MailPage from './MailPage';
import { showsNav } from './mail.js';
import { SettingsHome } from './SettingsHome';
import { PANELS, anchorId, liveSections, tabOf, LEARN_FROM_FILES, LEARN_FROM_FILES_HOW } from './settings-index';
import { UpdateNotice, VersionSection } from './UpdateNotice';
import { WelcomeKey } from './WelcomeKey';
import { showWelcome } from './welcome';
import McpKeys from './McpKeys';
import McpDeps from './McpDeps';
import MusicArea from './music/MusicArea';
import EventsArea from './events/EventsArea';
import RoutineDialog from './RoutineSchedule';
import BriefingsSection from './BriefingsSection.jsx';
import { SkillsPage } from './SkillsPage.jsx';
import { createLatest, waitingCount, waitingLine } from './skilltuner.js';
import { retiredMoves } from './retired-models.js';
import { RetiredNotice } from './RetiredNotice';
import ApprovalDialog from './ApprovalDialog';
import SummaryContextDialog from './SummaryContextDialog';
import { NOTICE, NOTICE_LINK } from './summary-context';
import { applyDecided, botLabel, countLine, keepDeferred, nextApproval, readOrder } from './approval-dialog.js';
import { importLegacyRoutines, persistWorkspace, dropLegacyRoutines, importNotice } from './routines-import.js';
import { describeOutcome, formatWhen } from './routine-schedule.js';
import { arrivalText, scheduleLabel, weeklyArrival } from './music/helpers.js';
import { choiceKey, defaultModelLabel, enabledByKind, modelName, modelLabel, parseChoice } from './models.js';
import { POLL_MS as SPEECH_POLL_MS, shouldPoll, withLocal } from './speech-settings.js';
import { createPlayer, createReader, readSpeakOn, toSpeak, writeSpeakOn } from './speech.js';
import { createApi, HarnessError, harnessUrl, harnessToken } from './api';
import { startTelemetry } from './telemetry';
import { recallAdapter } from './knowledge-adapter';
import { latestWins, emptyReplyNote, rememberPayload, showOnboarding, showNewTopicsOffer, extractionNote, extractionEstimate, rebuildSummary, pollExtraction, scanSummary, warming, bootProgress, activityFeed, directSessions, sortRooms, afterRoomDeleted, conversationTitle, recentConversationMeta, designMeta, ONBOARDING_DISMISSED, NEW_TOPICS_DISMISSED, ASSISTANT_ID, WAIT_FOR_SWITCH, waitsForSwitch, stopNote, outcomeLabel, haltActions, sessionBadge, askThenReload, plainReply, STOP_NOTE_HEADING } from './actions';
import logo from '../assets/zenbot-enso.svg';
import zenbotLogo from '../assets/zenbot-logo.png';

// The renderer talks to the harness; nothing here simulates a bot. What
// stays local: bot colours and the workspace activity strip. The provider key passes through Settings to
// the harness once and is never written anywhere in this app.
// A 401 means this page's token is not the harness's (it was restarted): the api sends nothing more, and the
// component shows SIGNED_OUT in place of the offline banner until the page is loaded again.
let signedOutNow = false; let signedOutListener = null;
const api = createApi({ token: harnessToken(), onSignedOut: () => { signedOutNow = true; signedOutListener?.(); } });
const SIGNED_OUT = typeof window !== 'undefined' && window.openzenbot ? 'ZenBot was restarted. Close this window and open it again.' : 'Open the sign-in link the harness printed in its terminal in this tab, then reload the page.';
const knowledge = recallAdapter(api);
const uid = () => `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
const STORAGE = 'openzenbot-workspace-v1';
const initial = {
  meta: {},
  activity: [{ id: 'welcome', title: 'Your workspace is ready', detail: 'Bots, skills, and memory come from the harness on localhost.', time: 'Welcome', type: 'ready' }]
};
let storageAvailable = true;
function load() {
  try {
    const value = localStorage.getItem(STORAGE);
    if (!value) return initial;
    const { routines: _waiting, ...rest } = JSON.parse(value);  // old localStorage routines go to the harness (routines-import.js), not into state
    return { ...initial, ...rest };
  }
  catch { storageAvailable = false; return initial; }
}
// The left bar: [name, icon, children?]. Children are shown indented beneath their parent, always open.
const nav = [
  ['Overview', Grid24Regular],
  ['Bots', Bot24Regular, [['Conversations', Chat24Regular], ['Design', DesignIdeas24Regular], ['Routines', Clock24Regular], ['Approvals', ShieldCheckmark24Regular]]],
  ['Music', Record24Regular], ['Events', CalendarLtr24Regular], ['Knowledge', People24Regular],
];
const suggestions = ['Research a topic', 'Draft a weekly update', 'Plan a project'];
const COLORS = ['blue', 'green', 'violet'];
const clock = () => new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const readFlag = key => { try { return localStorage.getItem(key) === '1'; } catch { return false; } };
const writeFlag = key => { try { localStorage.setItem(key, '1'); } catch {} };
const sortByTime = list => [...list].sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));
// The loading overlay while the harness warms its memory store (Hindsight is slow cold).
function BootOverlay({ connecting, warm }) {
  const label = connecting ? 'Connecting to the harness…' : warm?.state === 'warming' ? `${warm.step}…` : 'Starting…';
  return <div className="boot-overlay" role="status" aria-live="polite" aria-busy="true">
    <img className="boot-logo" src={zenbotLogo} alt="OpenZenBot"/>
    <ProgressBar className="boot-bar" thickness="large" value={connecting ? undefined : bootProgress(warm)} max={1} aria-label="Loading"/>
    <p className="boot-step">{label}</p>
    {!connecting && warm?.state === 'warming' && <p className="boot-detail">Step {warm.done + 1} of {warm.total}</p>}
  </div>;
}

// Enter sends, Shift+Enter is a new line. Only when the form's Send button is there and enabled,
// so Enter can't post while a task runs or the message is empty; never mid IME composition.
const submitOnEnter = e => {
  if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return;
  e.preventDefault();
  const form = e.currentTarget.form, send = form?.querySelector('button[type="submit"]');
  if (send && !send.disabled) form.requestSubmit(send);
};
const stateColor = s => s === 'done' ? 'success' : s === 'failed' || s === 'stopped' ? 'danger' : s === 'paused' || s === 'waiting_approval' ? 'warning' : 'brand';
// an exchange's outcome: routed and interrupted are neither success nor failure
const outcomeColor = o => o === 'routed' ? 'informative' : o === 'interrupted' || o === 'cut_short' ? 'warning' : stateColor(o);
const short = (v, n = 160) => { const s = typeof v === 'string' ? v : JSON.stringify(v); return s && s.length > n ? s.slice(0, n - 1) + '…' : s; };

const TUNER_POLL_MS = 15000;  // how often the SkillTuner waiting count is read
const RETIRED_POLL_MS = 60000;  // how often the models ZenBot moved off a retired model are read

function App() {
  const [data, setData] = useState(load);
  const [page, setPage] = useState('Overview');
  const [selected, setSelected] = useState('');
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState({});
  const [errors, setErrors] = useState({});
  const [query, setQuery] = useState('');
  const [composer, setComposer] = useState('');
  // files added to the message (chat-files.js chips); every change goes through updateChips, so an upload that
  // ends after another change still sees the chips as they now are
  const [chips, setChips] = useState([]);
  const chipsRef = useRef(chips);
  const updateChips = fn => { chipsRef.current = fn(chipsRef.current); setChips(chipsRef.current); };
  const fileInput = useRef(null);
  const [notice, setNotice] = useState('');
  const [designSystems, setDesignSystems] = useState([]);   // for a studio bot's picker
  const [warm, setWarm] = useState(null);  // GET /warmup; null until the first answer
  const [mobileNav, setMobileNav] = useState(false);
  const [activityOpen, setActivityOpen] = useState(true);  // the activity side panel beside the chat; collapsed is a rail
  const [storageError, setStorageError] = useState(!storageAvailable);
  const [harness, setHarness] = useState({ status: 'connecting', settings: null, health: null });
  const [signedOut, setSignedOut] = useState(signedOutNow);
  useEffect(() => { signedOutListener = () => setSignedOut(true); if (signedOutNow) setSignedOut(true); return () => { signedOutListener = null; }; }, []);
  const [bots, setBots] = useState([]);
  const [skills, setSkills] = useState([]);
  const [approvals, setApprovals] = useState([]);
  // list reads can answer out of order; an answer older than one already used, or sent before a decision, is dropped
  const approvalReads = useRef(null);
  if (!approvalReads.current) approvalReads.current = readOrder();
  const readApprovals = () => { const n = approvalReads.current.start(); return api.approvals().then(list => { if (approvalReads.current.accept(n)) setApprovals(list); }); };
  const [deferred, setDeferred] = useState([]);  // approval ids the user put off: not shown again until a reload
  const [deciding, setDeciding] = useState(false);
  const decidingRef = useRef(false);
  const [routines, setRoutines] = useState([]);  // GET /routines: the harness's scheduler owns them
  const [routineDialog, setRoutineDialog] = useState(null);  // { routine } to edit, {} to create
  const [routineBusy, setRoutineBusy] = useState('');
  const [routineStore, setRoutineStore] = useState(null);  // { read_only, errors }: what routines.json could not give
  const [importNote, setImportNote] = useState(null);  // what the routine import moved (paused) and could not read
  const [arrival, setArrival] = useState(null);  // { id, count }: an unread weekly digest to tell the user about
  const [arrivalDismissed, setArrivalDismissed] = useState([]);
  const [musicKey, setMusicKey] = useState(0);  // a new key opens Music on This week
  const importTried = useRef(false);
  const [mailStatus, setMailStatus] = useState(null);  // GET /agentmail/status: the AgentMail entry and page read it
  const mailOn = showsNav(mailStatus);
  const [sonosStatus, setSonosStatus] = useState(null);  // GET /sonos/status: the Music > Sonos entry shows while Sonos is on
  const sonosOn = showsSonos(sonosStatus);
  // AgentMail sits right below Conversations, only once a key is saved and an inbox chosen
  // AgentMail shows beneath Conversations once a key is saved and an inbox chosen; Sonos beneath Music while it is on
  const shownNav = useMemo(() => nav.map(([name, Icon, kids]) => {
    if (name === 'Music' && sonosOn) return [name, Icon, [['Sonos', Speaker224Regular]]];
    if (!kids) return [name, Icon];
    return [name, Icon, mailOn ? kids.flatMap(k => k[0] === 'Conversations' ? [k, ['AgentMail', Mail24Regular]] : [k]) : kids];
  }), [mailOn, sonosOn]);
  useEffect(() => { if (page === 'AgentMail' && !mailOn) setPage('Overview'); }, [page, mailOn]);
  useEffect(() => { if (page === 'Sonos' && sonosStatus && !sonosOn) setPage('Music'); }, [page, sonosStatus, sonosOn]);
  const [musicStatus, setMusicStatus] = useState(null);  // GET /music/status: the Music badge and area read it
  const [fits, setFits] = useState([]);
  const [discoveredSkills, setDiscoveredSkills] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [designs, setDesigns] = useState(null);  // Design page: every design made with a studio bot; null until loaded
  const [recent, setRecent] = useState([]);  // Conversations page: the newest one-to-one conversations, across bots
  const [recorder, setRecorder] = useState(null);
  const [mcps, setMcps] = useState({});
  const [facts, setFacts] = useState([]);            // shared facts; empty means a new workspace
  const [dismissed, setDismissed] = useState(() => readFlag(ONBOARDING_DISMISSED));
  const [interview, setInterview] = useState(null);  // { id, step, done, messages: [{ author, text, facts }] }
  const [scanPrompt, setScanPrompt] = useState(null); // a scan awaiting confirm
  const [rebuildPrompt, setRebuildPrompt] = useState(null); // a rebuild preview awaiting confirm
  const [profile, setProfile] = useState(null);     // GET /profile; null when unavailable (local JSON backend answers 503)
  const [ownerForm, setOwnerForm] = useState({ name: '', also: '' });
  const [settingsTab, setSettingsTab] = useState('');          // the open Settings panel; '' is the home screen
  const [settingsAnchor, setSettingsAnchor] = useState('');    // the section id a search result opened the panel at
  const [settingsNav, setSettingsNav] = useState(0);            // counts openSettings calls: the same link clicked again scrolls again
  const [settingsQuery, setSettingsQuery] = useState('');      // the settings search; kept while a result's panel is open
  const [skillsTab, setSkillsTab] = useState('main');            // Settings > Skills: 'main' or 'tuner'
  const [modelsTab, setModelsTab] = useState('jobs');            // Settings > Models: 'jobs' or 'providers'
  const [notificationsTab, setNotificationsTab] = useState('briefing');  // Settings > Notifications: 'briefing', 'digest' or 'texts'
  const [tunerPending, setTunerPending] = useState(0);            // SkillTuner suggestions waiting for the owner
  const tunerReads = useRef(createLatest()).current;              // the newest count read wins
  const [retired, setRetired] = useState([]);                     // models ZenBot moved off, not yet dismissed
  const retiredReads = useRef(createLatest()).current;            // the newest read wins
  const openSettings = (panel, anchor = '') => {
    const tab = tabOf(panel, anchor, tunerPending);
    if (panel === 'skills') setSkillsTab(tab);
    if (panel === 'models') setModelsTab(tab);
    if (panel === 'notifications') setNotificationsTab(tab);
    setSettingsTab(panel); setSettingsAnchor(anchor); setSettingsNav(n => n + 1);
  };
  const openProviders = () => openSettings('models', anchorId('models', 'Model providers'));
  const [providers, setProviders] = useState(null);       // GET /settings/providers: providers and their enabled models; null until loaded
  const [providerKinds, setProviderKinds] = useState([]);
  const [providerPresets, setProviderPresets] = useState([]);
  const [summaryContextOpen, setSummaryContextOpen] = useState(false);  // the summary model's context dialog, opened from the chat notice or the Jobs card
  const [modelRoles, setModelRoles] = useState(null);     // GET /settings/models: which model runs chat, summaries, decisions
  const [toolSettings, setToolSettings] = useState(null);  // GET /settings/tools: the harness's own tools; null until loaded
  const [toolForms, setToolForms] = useState({});         // tool id -> { provider, model } being edited
  const toolSeq = useRef(0);  // bumped by each tool-settings poll sent and each answer set: a poll answer is used only if nothing came since
  const [newTopicsDismissed, setNewTopicsDismissed] = useState(() => readFlag(NEW_TOPICS_DISMISSED));
  const [importJob, setImportJob] = useState(null);  // { id, dir, total, done, imported, unchanged, refused, state, current }
  const [dirField, setDirField] = useState('');      // the path field when there is no native picker
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState(null);           // { sessionId, botId, events: [] }
  const [trail, setTrail] = useState({ sessionId: null, events: [] });  // the latest session's events once it is no longer streaming
  const [scopePrompt, setScopePrompt] = useState(null); // { sessionId, change, text, botId }
  const [mode, setMode] = useState('bot');          // 'bot' | 'room'
  const [roomId, setRoomId] = useState('');
  const [newTopic, setNewTopic] = useState(false);  // ZenBot page: the next message starts a fresh room
  const [routing, setRouting] = useState(false);    // ZenBot is picking where a message goes
  const [room, setRoom] = useState(null);
  const [conv, setConv] = useState(null);           // { botId, current, conversations, record }: the shown bot's conversation
  const [ledger, setLedger] = useState([]);
  const [ledgerKind, setLedgerKind] = useState('');
  const [memoryKey, setMemoryKey] = useState(0);
  const [fitChoice, setFitChoice] = useState({});
  const [activeFitId, setActiveFitId] = useState(null);
  const activeFit = fits.find(f => f.id === activeFitId) || null;
  const stopEvents = useRef(null);
  const endRef = useRef(null);
  const bot = bots.find(b => b.id === selected) || bots[0];
  const botSessions = useMemo(() => sortByTime(directSessions(sessions, bot?.id)), [sessions, bot]);
  const latest = botSessions.at(-1);  // the activity panel's session; routines included
  const botIdRef = useRef(''); botIdRef.current = page === 'Conversation' && mode === 'bot' ? bot?.id : null;
  const convLoads = useRef(latestWins());
  const switchingConversation = useRef(null);  // the picker's switch under way ({ botId }), read when a task starts
  const [switchingBot, setSwitchingBot] = useState('');  // the same, for the Send button
  const shownRecord = conv && conv.botId === bot?.id ? conv.record : null;
  const exchanges = shownRecord?.exchanges || [];
  // the design's site versions, oldest first (design.js `siteVersions`): what the pane lists and frames
  const revisions = useMemo(() => bot?.studio ? siteVersions(shownRecord) : [], [bot?.studio, shownRecord]);
  const newestRev = revisions.at(-1);
  const newestKey = newestRev?.key;  // design and number: picks, pending changes and the shown page hold for this version
  // reading replies aloud (speech.js): the toggle, the sessions started while it was on, and one player
  const [speakOn, setSpeakOn] = useState(() => { try { return readSpeakOn(localStorage); } catch { return false; } });
  const speakOnRef = useRef(speakOn); speakOnRef.current = speakOn;
  const speakWaiting = useRef(new Set());
  const speakEpoch = useRef(0);  // turning the toggle off ends every message's chance to be read, even one still being sent
  const [speechFailed, setSpeechFailed] = useState(null);  // { sessionId, message, played }: the reply that could not be read
  const speech = useRef(null);  // a newer reply, a new message, the toggle off or a change of chat cancels a reading
  if (speech.current === null) {
    const player = typeof Audio === 'undefined' ? { enqueue() {}, stop() {}, playing: () => false, started: () => false } : createPlayer({ Audio, URL });
    speech.current = createReader({ speak: (text, signal) => api.speak(text, signal), player, onError: (item, e, { played } = {}) => setSpeechFailed({ sessionId: item.sessionId, message: e?.message || '', played: !!played }) });
  }
  function toggleSpeak() {
    const on = !speakOn; setSpeakOn(on);
    try { writeSpeakOn(localStorage, on); } catch { /* no storage: this page only */ }
    if (!on) { speakWaiting.current.clear(); speakEpoch.current++; speech.current.cancel(); }
  }
  useEffect(() => { speech.current.cancel(); }, [bot?.id, conv?.current, mode, roomId]);  // a room has no Read aloud button
  useEffect(() => () => speech.current.cancel(), []);
  useEffect(() => {
    const next = toSpeak(exchanges, speakWaiting.current);
    if (!next) return;
    speakWaiting.current.delete(next.sessionId);
    setSpeechFailed(null);
    speech.current.read(next, () => speakOnRef.current);
  }, [exchanges]);
  const designConv = conv && conv.botId === bot?.id ? conv.record?.id || '' : '';  // the conversation `revisions` come from
  // the user's picks on the newest design revision, sent as comments; kept per conversation (design.js `withPicks`), so
  // opening Settings or another conversation and coming back shows them again with their notes, until a new revision
  const [picksByConv, setPicksByConv] = useState({});
  const picks = picksFor(picksByConv, designConv, newestKey);
  const setPicks = next => setPicksByConv(m => withPicks(m, designConv, newestKey, next));
  useEffect(() => { setPicksByConv(m => dropStale(m, designConv, newestKey)); }, [designConv, newestKey]);
  // the page the design pane shows, per conversation (design.js `withShownPage`): a newer version opens on the page its
  // bot attached, but the pane's own save, restore or catch-up keeps the page on screen when the new version has it
  // (`keepShownPage`). `designPage` is the page the next message is about: the shown one, on the newest version.
  const [designPageByConv, setDesignPageByConv] = useState({});
  const paneDesignPage = shownPageFor(designPageByConv, designConv, newestKey, newestRev?.pages, newestRev?.by) ?? newestRev?.page;
  const setPaneDesignPage = p => setDesignPageByConv(m => withShownPage(m, designConv, newestKey, p));
  const keepPaneDesignPage = (design, version, p, by) => setDesignPageByConv(m => keepShownPage(m, designConv, design, version, p, by));
  const designPage = newestRev ? pageFor(newestRev, paneDesignPage) : undefined;
  // the design pane's unsaved edits and tweaks (design-edits.js), every page's, kept per conversation in this page's
  // memory until that conversation gets a new version or they are discarded; a page the newest version no longer has
  // drops its changes; a message waits while the shown conversation has any
  const [designChangesByConv, setDesignChangesByConv] = useState({});
  const changesHeld = pendingFor(designChangesByConv, designConv, newestKey);
  const newestPages = newestRev?.pages;
  const designChanges = useMemo(() => changesHeld === NO_DESIGN_CHANGES ? changesHeld : dropMissing(changesHeld, newestPages || []), [changesHeld, newestPages]);
  const setDesignChanges = p => setDesignChangesByConv(m => withPending(m, designConv, newestKey, p));
  useEffect(() => { setDesignChangesByConv(m => dropStale(m, designConv, newestKey)); }, [designConv, newestKey]);
  const [revealDesign, setRevealDesign] = useState(0);  // bumped when a message is held, so a hidden pane shows its changes
  const holdForChanges = () => { setNotice(HOLD_FOR_CHANGES); setRevealDesign(k => k + 1); };
  const sendHeld = holdsSend(designChanges);
  const fileHold = holdLine(chips);  // files still uploading, or more pictures than a message takes
  const sendHeldRef = useRef(sendHeld); sendHeldRef.current = sendHeld;  // as it is now, for a send that awaited
  const shownConvRef = useRef(''); shownConvRef.current = conv?.record?.id || '';
  // a save or restore answers the conversation as it now is: show it, so the pane moves to the new version. Taking
  // it moves loadConversation's latest-only guard on, so a read that started before the save cannot put the older
  // record back (and so drop the changes made since as stale).
  const showSavedConversation = record => {
    if (!record?.id || shownConvRef.current !== record.id) return;
    convLoads.current();
    setConv(c => c && c.record?.id === record.id ? { ...c, record } : c);
  };
  const roomGroups = useMemo(() => sortRooms(rooms), [rooms]);
  const roomSession = room ? (room.open_turn?.task_session || room.last_session || '') : '';
  const roomSpeakerId = room?.open_turn?.bot_id || room?.active_speaker || '';
  const pending = approvals.filter(a => a.state === 'pending');
  // the approval the dialog asks about; the Approvals page has the same buttons on screen already
  const asking = page === 'Approvals' ? null : nextApproval(approvals, deferred);
  const online = harness.status === 'online';
  const [welcomeDismissed, setWelcomeDismissed] = useState(false);  // "Not now" on the key screen, for this run only
  const bound = !!harness.settings?.key_set && harness.settings?.provider !== 'unbound';
  const assistant = bots.find(b => b.id === ASSISTANT_ID);
  const studioBot = bots.find(b => b.studio);  // the design bot the Design page starts a new design with
  const onboarding = showOnboarding({ facts, bots, dismissed });
  const newTopics = showNewTopicsOffer({ facts, dismissed: newTopicsDismissed }) && !!assistant && !interview;
  const progressNote = extractionNote(profile?.extraction);
  const interviewing = !!interview && bot?.id === ASSISTANT_ID;
  const canAttach = online && !interviewing;  // files go with a task; the interview takes text only
  const canPick = typeof window !== 'undefined' && typeof window.openzenbot?.pickDirectory === 'function';
  const canBrowseVault = typeof window !== 'undefined' && typeof window.openzenbot?.openVault === 'function';  // the desktop app only
  async function browseVault() {
    try { const problem = await window.openzenbot.openVault(); if (problem) setNotice(problem); }
    catch { setNotice('Your vault could not be opened.'); }
  }
  const canPickFile = typeof window !== 'undefined' && typeof window.openzenbot?.pickFile === 'function';
  const update = fn => setData(d => fn(d));
  const addActivity = (d, title, detail, type = 'ready') => [{ id: uid(), title, detail, time: clock(), type }, ...d.activity].slice(0, 20);
  const log = (title, detail, type) => update(d => ({ ...d, activity: addActivity(d, title, detail, type) }));
  const colorOf = b => data.meta[b?.id]?.color || COLORS[(b?.name?.length || 0) % COLORS.length];

  useEffect(() => { try { persistWorkspace(localStorage, STORAGE, data); } catch { setStorageError(true); } }, [data]);
  useEffect(() => { if (notice) { const t = setTimeout(() => setNotice(''), 5000); return () => clearTimeout(t); } }, [notice]);
  useEffect(() => { if (page === 'Conversation') endRef.current?.scrollIntoView({ block: 'nearest' }); }, [exchanges.length, live?.events.length, page, room?.posts?.length]);
  useEffect(() => () => stopEvents.current?.(), []);

  async function guard(fn, { quiet = false } = {}) {
    try { return await fn(); }
    catch (e) {
      if (e instanceof HarnessError && e.status === 0) setHarness(h => ({ ...h, status: 'offline' }));
      if (!quiet) setNotice(e?.message || 'Something went wrong.');
      return undefined;
    }
  }
  async function refreshHealth() {
    try {
      const [health, settings] = await Promise.all([api.health(), api.settings()]);
      setHarness({ status: 'online', health, settings });
      return true;
    } catch { setHarness(h => ({ ...h, status: 'offline' })); return false; }
  }
  async function refreshProfile() {
    try {
      const p = await api.profile();
      setProfile(p);
      if (p.owner) setOwnerForm(f => f.name || f.also ? f : { name: p.owner.name || '', also: (p.owner.aliases || []).join(', ') });
    } catch { setProfile(null); }  // 503 on the local JSON backend: no graph, nothing to show
  }
  async function refreshMail() {
    try { const st = await api.mail.status(); setMailStatus(st); return st; } catch { setMailStatus(null); return null; }
  }
  async function refreshSonos() {
    try { const st = await api.sonos.status(); setSonosStatus(st); return st; } catch { setSonosStatus(null); return null; }
  }
  // SkillTuner's waiting suggestions: one count for the Settings badge, the Skills tile, the SkillTuner tab and the
  // Overview line, read every 15 s while online and after each Approve or Reject. 0 when offline or unreadable.
  // Only the newest read counts, so a read sent before an Approve, a Reject or going offline cannot put an old count back.
  async function refreshTuner() {
    const t = tunerReads.start();
    let n = 0;
    try { n = waitingCount(await api.tuner.status()); } catch { n = 0; }
    if (tunerReads.fresh(t)) setTunerPending(n);
  }
  useEffect(() => {
    if (!online) { tunerReads.bump(); setTunerPending(0); return undefined; }
    refreshTuner();
    const t = setInterval(refreshTuner, TUNER_POLL_MS);
    return () => clearInterval(t);
  }, [online]);  // eslint-disable-line react-hooks/exhaustive-deps
  // The moves off models OpenRouter no longer offers (GET /settings/models/retired), read when the harness comes
  // online and every 60 s; a failed read keeps what is shown. Only the newest read counts, so one sent before a
  // Dismiss cannot bring the notice back.
  async function refreshRetired() {
    const t = retiredReads.start();
    let moves;
    try { moves = retiredMoves(await api.retiredModels()); } catch { return; }
    if (retiredReads.fresh(t)) setRetired(moves);
  }
  async function dismissRetired() {
    retiredReads.bump();
    setRetired([]);
    try { await api.ackRetiredModels(); } catch { /* the next read shows it again */ }
    refreshRetired();
  }
  useEffect(() => {
    if (!online) { retiredReads.bump(); setRetired([]); return undefined; }
    refreshRetired();
    const t = setInterval(refreshRetired, RETIRED_POLL_MS);
    return () => clearInterval(t);
  }, [online]);  // eslint-disable-line react-hooks/exhaustive-deps
  async function refreshMusic() {
    try { const st = await api.music.status(); setMusicStatus(st); return st; } catch { return null; }
  }
  async function refreshRoutines() {
    try { setRoutines(await api.routines()); } catch { /* keep what was shown */ }
    try { setRoutineStore(await api.routineStore()); } catch { /* keep what was shown */ }
  }
  async function refreshAll() {
    refreshMusic(); refreshRoutines(); refreshMail(); refreshSonos();
    const [b, s, , f, ss, r, rec, m, mem] = await Promise.allSettled([api.bots(), api.skills(), readApprovals(), api.fits(), api.sessions(), api.rooms(), api.recorderStatus(), api.mcps(), api.memory('shared')]);
    if (m.status === 'fulfilled') setMcps(m.value);
    if (mem.status === 'fulfilled') setFacts(mem.value);
    if (b.status === 'fulfilled') { setBots(b.value); setSelected(id => id || b.value[0]?.id || ''); }
    if (s.status === 'fulfilled') setSkills(s.value);
    if (f.status === 'fulfilled') setFits(f.value);
    if (ss.status === 'fulfilled') {
      setSessions(ss.value);
      const l = liveRef.current;
      if (l && !ss.value.some(s => s.id === l.sessionId && s.state === 'running')) { stopEvents.current?.(); stopEvents.current = null; setLive(null); }
    }
    if (r.status === 'fulfilled') setRooms(r.value);
    if (rec.status === 'fulfilled') setRecorder(rec.value);
  }
  useEffect(() => {
    // poll the warm-up while the harness is up and still warming; a harness without /warmup counts as ready
    if (harness.status !== 'online' || (warm && !warming(warm))) return;
    let alive = true;
    const tick = async () => {
      let w;
      try { w = await api.warmup(); } catch (e) { w = e instanceof HarnessError && e.status === 404 ? { state: 'ready' } : null; }
      if (!alive || !w) return;
      setWarm(w);
      if (w.state === 'failed') setNotice(`Memory warm-up failed (${w.error}). It will warm on first use.`);
    };
    tick();
    const t = setInterval(tick, 400);
    return () => { alive = false; clearInterval(t); };
  }, [harness.status, warm?.state]);
  const statusRef = useRef('connecting');
  const liveRef = useRef(null);
  useEffect(() => { liveRef.current = live; }, [live]);
  useEffect(() => { statusRef.current = harness.status; }, [harness.status]);
  useEffect(() => {
    let alive = true;
    (async () => { if (await refreshHealth()) await refreshAll(); })();
    const t = setInterval(async () => { if (!alive) return; const was = statusRef.current; if (await refreshHealth()) { if (was !== 'online') await refreshAll(); else refreshMusic(); } }, 5000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  // an approval can come from a routine, a room turn or another window, with no live stream here: look
  // every 5 s so the dialog opens wherever the user is
  useEffect(() => {
    if (harness.status !== 'online') return;
    const t = setInterval(() => { readApprovals().catch(() => {}); }, 5000);
    return () => clearInterval(t);
  }, [harness.status]);
  useEffect(() => { setDeferred(d => keepDeferred(d, approvals)); }, [approvals]);
  // the routines this browser kept before the harness scheduled them move over once per load
  useEffect(() => {
    if (!online || importTried.current) return;
    importTried.current = true;
    let storage = null; try { storage = localStorage; } catch { /* no storage: nothing to move */ }
    if (!storage) return;
    importLegacyRoutines({ api, storage, key: STORAGE }).then(r => {
      if (!r) return;
      if (r.imported.length || r.unparsed.length) setImportNote(r);
      refreshRoutines();
    });
  }, [online]);
  useEffect(() => {
    if (page !== 'Routines' || !online) return undefined;
    refreshRoutines();
    const t = setInterval(refreshRoutines, 15000);  // next and last run move on their own
    return () => clearInterval(t);
  }, [page, online]);
  // an unread weekly digest tells the user once; an on-demand result never does
  const unreadCount = musicStatus?.unread;
  useEffect(() => {
    if (!unreadCount) { setArrival(null); return undefined; }
    let alive = true;
    api.music.digests({ limit: 1 }).then(list => {
      const a = weeklyArrival(list?.[0]);
      if (alive) setArrival(a && !arrivalDismissed.includes(a.id) ? a : null);
    }).catch(() => {});
    return () => { alive = false; };
  }, [unreadCount, arrivalDismissed]);
  async function markArrivalRead() {
    const id = arrival?.id;
    setArrivalDismissed(d => [...d, id]);
    if (id) { try { await api.music.markRead(id); } catch { /* the banner stays dismissed for this load */ } refreshMusic(); }
  }
  // the desktop notice was clicked: open Music on This week
  useEffect(() => {
    const sub = window.openzenbot?.onOpenMusic;
    if (typeof sub !== 'function') return undefined;
    return sub(() => { setMusicKey(k => k + 1); navigate('Music'); });
  }, []);
  useEffect(() => { if (online) refreshProfile(); }, [online, memoryKey, importJob?.state]);
  useEffect(() => {
    if (!online || !pollExtraction(profile?.extraction)) return;
    const t = setInterval(refreshProfile, 4000);
    return () => clearInterval(t);
  }, [online, profile?.extraction?.queued, profile?.extraction?.waiting_for_owner]);
  useEffect(() => { if (memoryKey && online) guard(async () => setFacts(await api.memory('shared')), { quiet: true }); }, [memoryKey, online]);
  useEffect(() => { if (page === 'Settings' && settingsTab === 'ledger' && online) guard(async () => setLedger(await api.ledger({ n: 100, kind: ledgerKind || undefined })), { quiet: true }); }, [page, settingsTab, ledgerKind, online]);
  useEffect(() => { if (page === 'Settings' && online) { refreshTools(); refreshModels(); } }, [page, online]);
  useEffect(() => { if (page === 'Approvals' && online) guard(() => readApprovals(), { quiet: true }); }, [page, online]);
  useEffect(() => {
    if (page !== 'Design' || !online) return;
    api.designs().then(r => setDesigns(r.designs || []), () => setDesigns([]));
  }, [page, online]);
  useEffect(() => {
    if (page !== 'Conversations' || !online) return;
    guard(async () => setRecent((await api.recentConversations(5)).conversations || []), { quiet: true });
    api.rooms().then(setRooms).catch(() => {});
  }, [page, online]);
  useEffect(() => {
    if (page !== 'Conversation' || mode !== 'room' || !roomId || !online) return;
    let alive = true;
    const tick = () => guard(async () => { const r = await api.roomTurn(roomId); if (alive) setRoom(r); }, { quiet: true });
    tick(); const t = setInterval(tick, 2000);
    return () => { alive = false; clearInterval(t); };
  }, [page, mode, roomId, online]);
  useEffect(() => {
    if (page !== 'Conversation' || mode !== 'bot' || !bot?.id || !online) return;
    loadConversation(bot.id);
    return () => { convLoads.current(); setConv(null); };
  }, [page, mode, bot?.id, online]);
  useEffect(() => { if (page === 'Conversation' && mode === 'bot' && bot?.studio && online) api.designSystems().then(setDesignSystems, () => setDesignSystems([])); }, [page, mode, bot?.id, bot?.studio, online]);
  // the activity feed for a session this window is not streaming (a bot's latest, or the room's
  // current turn): finished ones load once, ones still running re-read the ledger every two seconds
  const trailId = mode === 'room' ? roomSession : (live?.sessionId === latest?.id ? '' : latest?.id || '');
  const trailRunning = mode === 'room' ? !!room?.open_turn : ['running', 'waiting_approval', 'paused'].includes(latest?.state);
  useEffect(() => {
    if (page !== 'Conversation' || !trailId || !online) return;
    let alive = true;
    const load = () => api.ledger({ session_id: trailId, n: 500 }).then(ev => { if (alive) setTrail({ sessionId: trailId, events: ev }); }).catch(() => {});
    load();
    const t = trailRunning ? setInterval(load, 2000) : null;
    return () => { alive = false; if (t) clearInterval(t); };
  }, [page, mode, trailId, trailRunning, online]);
  useEffect(() => {
    if (!recorder || recorder.state !== 'recording') return;
    const t = setInterval(() => guard(async () => { const st = await api.recorderStatus(); setRecorder(r => ({ ...r, ...st })); }, { quiet: true }), 1500);
    return () => clearInterval(t);
  }, [recorder?.state]);

  function navigate(next) { setPage(next); setQuery(''); setMobileNav(false); if (next === 'Settings') { openSettings(''); setSettingsQuery(''); } }
  // Settings > Calendar, from the Events page
  function openCalendarSettings() { navigate('Settings'); openSettings('calendar'); }
  function openBot(id) { setSelected(id); setMode('bot'); setComposer(''); discardChips(); navigate('Conversation'); }
  // -- files with a message: each is uploaded as soon as it is picked, dropped or pasted, one request per file
  function addFiles(list) {
    const files = Array.from(list || []);
    if (!files.length) return;
    const before = chipsRef.current.length;
    updateChips(c => addChips(c, files));
    chipsRef.current.slice(before).forEach((chip, i) => { if (chip.state === 'uploading') uploadChip(chip.key, files[i]); });
  }
  async function uploadChip(key, file) {
    let r;
    try {
      r = await api.upload(uploadName(file), toBase64(await file.arrayBuffer()));
    } catch (e) {
      updateChips(c => chipRefused(c, key, e instanceof HarnessError ? e.message : 'That file could not be read.'));
      return;
    }
    // removed while it was on its way: the harness has it, so take it back
    if (!chipsRef.current.some(c => c.key === key)) { api.removeUpload(r.id).catch(() => {}); return; }
    updateChips(c => chipUploaded(c, key, r));
  }
  function dropChip(chip) {
    updateChips(c => removeChip(c, chip.key));
    if (chip.state === 'ready') api.removeUpload(chip.id).catch(() => {});
  }
  function discardChips() {
    chipsRef.current.filter(c => c.state === 'ready').forEach(c => api.removeUpload(c.id).catch(() => {}));
    updateChips(() => []);
  }
  function pasteFiles(e) {
    const files = Array.from(e.clipboardData?.files || []).filter(f => Object.hasOwn(PICTURE_TYPES, f.type));
    if (!files.length) return;  // text pastes as text
    e.preventDefault();
    addFiles(files);
  }
  // Conversations page: open that bot with that conversation made its current one
  async function openConversation(botId, id) {
    openBot(botId);
    await switchConversation(botId, id);
  }
  // The Design page's button: the studio bot in a fresh conversation, where the first message is the brief
  async function startDesign() {
    if (!studioBot) return;
    openBot(studioBot.id);
    await switchConversation(studioBot.id, null);
  }
  // Overview's main button: ZenBot in a fresh conversation, as the picker's "New conversation" makes one
  async function startConversation() {
    if (!assistant) return;
    openBot(assistant.id);
    await switchConversation(assistant.id, null);
  }
  function openForm(type, item) {
    setErrors({});
    if (type === 'bot' && (!providers || !modelRoles)) refreshModels();  // the Model picker lists enabled text models
    setForm(item ? (type === 'bot' ? { ...item, model: choiceKey(item.model?.provider, item.model?.model) } : item) : (type === 'bot' ? { name: '', role: '', instructions: '', color: 'blue', model: '' }
      : type === 'teach' ? { name: '', use: '' }
      : type === 'room' ? { name: '', members: bots.slice(0, 2).map(b => b.id) }
      : {}));
    setModal(type);
  }
  function checkField(key, value) {
    const message = !String(value || '').trim() ? `Enter ${key === 'instructions' ? 'instructions describing what this bot should do' : key === 'use' ? 'when to use this skill' : 'a ' + key}.` : '';
    setErrors(e => ({ ...e, [key]: message })); return !message;
  }
  async function saveForm(e) {
    e.preventDefault();
    const keys = modal === 'bot' ? ['name', 'role'] : modal === 'teach' ? ['name', 'use'] : ['name'];
    if (!keys.map(k => checkField(k, form[k])).every(Boolean)) return;
    if (modal === 'bot') {
      const body = { name: form.name.trim(), role: form.role.trim(), instructions: form.instructions || '', model: parseChoice(form.model) };
      const saved = await guard(() => form.id ? api.patchBot(form.id, body) : api.createBot({ ...body, skills: [] }));
      if (!saved) return;
      update(d => ({ ...d, meta: { ...d.meta, [saved.id]: { color: form.color || 'blue' } }, activity: addActivity(d, `${saved.name} ${form.id ? 'updated' : 'created'}`, 'Saved in the harness.') }));
      setBots(await api.bots()); setModal(null); setNotice(`${saved.name} saved`); openBot(saved.id);
    } else if (modal === 'teach') {
      const status = await guard(() => api.startRecording(form.name.trim()));
      if (!status) return;
      setRecorder({ ...status, use: form.use.trim(), name: form.name.trim() });
      setModal(null); setNotice('Recording. Work through the task in the driven browser, then stop and draft.');
      log('Recording started', form.name.trim());
    } else if (modal === 'room') {
      const created = await guard(() => api.createRoom(form.name.trim(), form.members || []));
      if (!created) return;
      setRooms(await api.rooms()); setRoomId(created.id); setRoom(created); setMode('room'); setModal(null); navigate('Conversation');
      log('Room created', `${created.name} · ${created.members.length} members`);
    }
  }
  // The bot's conversations and its current one with its exchanges; dropped if another bot is shown by then.
  // Loads overlap (one when a task starts, one when it ends, the picker's, the effect's): only the newest writes.
  async function loadConversation(botId, createdId) {
    if (switchingConversation.current?.botId === botId || botIdRef.current !== botId) return;
    const isLatest = convLoads.current();
    const list = await api.conversations(botId).catch(() => null);
    if (!list) return;
    const record = list.current ? await api.conversation(list.current).catch(() => null) : null;
    if (isLatest() && botIdRef.current === botId) setConv(previous => ({
      botId, current: list.current, conversations: list.conversations || [], record,
      today: todayChatKey(botId, list, previous, createdId),
    }));
  }
  // Picks a design system for the bot's current conversation; with none yet, starts one first. A 422 shows its reason.
  async function pickDesignSystem(botId, slug) {
    let id = conv?.botId === botId ? conv.current : null;
    if (!id) { const made = await guard(() => api.newConversation(botId)); if (!made) return; id = made.id; }
    await guard(() => api.setDesignSystem(id, slug));
    await loadConversation(botId);  // shows the saved value, or the old one when the pick was refused
  }
  async function switchConversation(botId, id) {
    const request = { botId };
    switchingConversation.current = request;
    setSwitchingBot(botId);
    convLoads.current();
    setConv(null);
    const ok = await guard(() => id ? api.selectConversation(botId, id) : api.newConversation(botId));
    if (switchingConversation.current !== request) return;
    switchingConversation.current = null;
    setSwitchingBot('');
    if (!ok) { await loadConversation(botId); return; }
    setScopePrompt(p => p?.botId === botId ? null : p);
    await loadConversation(botId, !id ? ok.id : null);
  }
  async function switchRoomConversation(id) {
    if (!room) return;
    const r = await guard(() => id ? api.selectRoomConversation(room.id, id) : api.newRoomConversation(room.id));
    if (!r) return;
    setRoom(r); api.rooms().then(setRooms).catch(() => {});
  }
  async function send(text, { skipScope = false, answersTo } = {}) {
    const typed = text.trim();
    // a pick left without a note points at the message, when there is one; with no message it is left out
    const designComments = newestRev ? commentsFor(newestRev.attId, picksSent(picks, { answersTo }), typed ? { fallback: 'See my message.' } : {}) : [];
    const page = designPage;  // the page shown when the message was sent; each comment carries its own
    const task = typed || (designComments.length ? 'See my comments on the design.' : '');
    // files go only with a message from the composer, never with a form's answers
    const files = answersTo || (interviewing && !interview.done) ? { held: false, ids: [] } : sendable(chipsRef.current);
    let uploads = files.ids;
    if (!bot || (!task && !uploads.length)) return;
    if (sendHeld) { holdForChanges(); return; }
    if (!answersTo && holdLine(chipsRef.current)) { setNotice(holdLine(chipsRef.current)); return; }
    if (interviewing && !interview.done) return sendInterview(task);
    if (!bound) { setNotice('Bind a provider and key in Settings first.'); navigate('Settings'); openProviders(); return; }
    // a message to ZenBot is routed with its files: a room it goes to is given them ("headshots from this photo"
    // reaches PicassoBot). Files with no words stay ZenBot's own task
    if (bot.id === ASSISTANT_ID && task) {
      setRouting(true);
      const routed = await guard(() => api.orchestrate(task, { newTopic, uploads })).finally(() => setRouting(false));
      setNewTopic(false);
      if (!routed) return;
      // a file removed while the route was out does not go on to a task (the room's files were read already)
      const sentFiles = uploads;
      uploads = stillSendable(uploads, chipsRef.current);
      if (routed.outcome === 'room' && routed.room_id) {
        setComposer('');
        updateChips(c => afterSend(c, sentFiles));
        const r = await api.roomTurn(routed.room_id).catch(() => null);
        api.rooms().then(setRooms).catch(() => {});
        setRoomId(routed.room_id); if (r) setRoom(r); setMode('room');
        log('Sent to a room', r?.name || routed.room_id);
        return;
      }
      if (routed.outcome === 'studio' && routed.bot_id) {
        // a design bot works one to one, where its preview, forms and comments are: open it and start there
        openBot(routed.bot_id);
        log('Sent to a bot', bots.find(b => b.id === routed.bot_id)?.name || routed.bot_id);
        return start(routed.bot_id, task, { conversationId: routed.conversation_id, uploads });
      }
    }
    // comments on a design are refinements, and form answers reply to the bot's own question: no scope check
    if (designComments.length || skipScope) return start(bot.id, task, { designComments, answersTo, uploads, designPage: page });
    // the scope check compares with the conversation's last task; files with no words are no new goal
    const lastTask = exchanges.findLast(x => x.session_id && x.outcome !== 'edit');  // a version the user saved is no task
    if (lastTask && harness.settings?.scorer && task) {
      const change = await guard(() => api.scopeCheck(lastTask.session_id, task), { quiet: true });
      // a file removed while the scope check was out does not go (resolveScope does the same for the prompt)
      uploads = stillSendable(uploads, chipsRef.current);
      if (change?.changed) { setScopePrompt({ sessionId: lastTask.session_id, change, text: task, botId: bot.id, uploads, designPage: page }); return; }
      // design changes made while the scope check was out hold the message too
      if (sendHeldRef.current) { holdForChanges(); return; }
      if (!task && !uploads.length) return;
    }
    await start(bot.id, task, { uploads, designPage: page });
  }
  // Send a helper's change back to the owner: the same message and comments, on the version the helper started from.
  function redoWithOwner(ex) {
    if (sendHeld) { holdForChanges(); return; }  // the Designer's revision would clear the pending changes
    const from = startedFrom(revisions, ex);
    const designComments = from ? (ex.comments || []).map(c => ({ ...c, attachment_id: from })) : [];
    return start(bot.id, ex.user, { designComments, redoOf: ex.session_id });
  }
  // A chat task joins the shown conversation; a routine passes { conversation: false } and joins none.
  async function start(botId, task, { conversation = true, protected: block, designComments, conversationId: into, answersTo, redoOf, uploads = [], designPage: onPage } = {}) {
    // while the picker's switch is out the harness may still hold the old conversation as current, and a chat task
    // sent with no id would land there: hold it (checked now, after any await in send); the composer keeps the text
    if (waitsForSwitch(switchingConversation.current, botId, { conversation, into })) { setNotice(WAIT_FOR_SWITCH); return; }
    const conversationId = into || (conversation && conv?.botId === botId ? conv.current || undefined : undefined);
    const listenEpoch = speakOnRef.current ? speakEpoch.current : -1;  // decided when sent: turning it on later never reads this one
    const r = await guard(() => api.startTask(botId, task, { conversationId, conversation, protected: block, designComments, answersTo, redoOf, uploads, designPage: onPage }));
    if (!r) return;
    // only once the harness took it: a refusal leaves the picks. Only the picks that were sent: the user
    // may have moved to another conversation and picked there while this was on its way
    if (clearsComposer({ conversation, redoOf, answersTo })) { setComposer(''); const sent = picks; setPicks(now => now.filter(p => !sent.includes(p))); updateChips(c => afterSend(c, uploads)); }
    // a routine started while another task streams leaves that stream alone (the chat refetches when it ends);
    // the routine's activity still reaches the panel through the ledger trail
    if (!conversation && liveRef.current) { api.sessions().then(setSessions).catch(() => {}); log('Routine started', task); return; }
    stopEvents.current?.();
    if (conversation) { speech.current.cancel(); if (listenEpoch === speakEpoch.current && speakOnRef.current) speakWaiting.current.add(r.session_id); }  // a new message stops a reading, one on its way too
    setLive({ sessionId: r.session_id, botId, events: [] });
    api.sessions().then(setSessions).catch(() => {});
    if (conversation) loadConversation(botId);
    stopEvents.current = api.events(r.session_id, async e => {
      setLive(l => l && l.sessionId === r.session_id ? { ...l, events: [...l.events, e].slice(-200) } : l);
      if (e.kind === 'end') { stopEvents.current = null; await finishLive(r.session_id, e.state); if (conversation) loadConversation(botId); }
      else if (['pause', 'resume', 'approval_request', 'supervisor', 'session'].includes(e.kind)) {
        if (e.kind === 'approval_request') readApprovals().catch(() => {});  // the dialog opens at once
        const all = await api.sessions().catch(() => null); if (all) setSessions(all);
      }
    });
    log('Task started', task);
  }
  async function finishLive(sessionId, state) {
    const all = await api.sessions().catch(() => null);
    if (all) setSessions(all);
    const s = all?.find(x => x.id === sessionId);
    log(state === 'done' ? 'Task completed' : `Task ${state}`, s?.task || '', state === 'done' ? 'ready' : 'approval');
    setMemoryKey(k => k + 1);
    if (liveRef.current?.sessionId === sessionId) setTrail({ sessionId, events: liveRef.current.events });  // the feed stays put when the stream closes
    setLive(l => (l && l.sessionId === sessionId ? null : l));
    if (state === 'lost') setNotice('The live stream closed; showing the session as the harness has it.');
  }
  async function resolveScope(accept) {
    const p = scopePrompt; setScopePrompt(null);
    if (!p) return;
    const ok = await guard(() => accept ? api.scopeConfirm(p.sessionId, { task: p.text }) : api.scopeReject(p.sessionId));
    if (ok === undefined) return;
    log(accept ? 'Scope change confirmed' : 'Scope change rejected', p.text);
    // confirm: the typed text is the new protected task. Reject: the earlier block carries on, refined by it.
    const prev = sessions.find(s => s.id === p.sessionId);
    const block = prev?.protected || (prev ? { task: prev.task, constraints: [] } : null);
    // the files the message carried, less any the user removed while the prompt was up
    const uploads = stillSendable(p.uploads, chipsRef.current);
    await start(p.botId, p.text, accept || !block ? { uploads, designPage: p.designPage } : { uploads, designPage: p.designPage, protected: { task: block.task, constraints: [...(block.constraints || []), `refine: ${p.text}`] } });
  }
  // -- onboarding and directory import ----------------------------------
  async function startOnboarding(topics) {
    if (!assistant) return;
    if (!bound) { setNotice('Bind a provider and key in Settings first, then come back to meet your assistant.'); navigate('Settings'); openProviders(); return; }
    setSelected(assistant.id); setMode('bot'); setComposer(''); discardChips(); navigate('Conversation');
    setBusy(true);
    const r = await guard(() => api.onboardingStart(topics));
    setBusy(false);
    if (!r) return;
    if (topics === 'new') dismissNewTopics();
    setInterview({ id: r.interview.id, step: r.interview.step, done: r.interview.done, messages: [{ author: 'assistant', text: r.message }] });
    log('Onboarding started', 'Your assistant is getting to know you');
  }
  function dismissOnboarding() { writeFlag(ONBOARDING_DISMISSED); setDismissed(true); }
  function dismissNewTopics() { writeFlag(NEW_TOPICS_DISMISSED); setNewTopicsDismissed(true); }
  // only what changed: a voice change alone must not resend a model choice that may not be enabled
  async function refreshModels() {
    const [p, r] = await Promise.all([guard(() => api.providers(), { quiet: true }), guard(() => api.modelRoles(), { quiet: true })]);
    if (p) { setProviders(p.providers); setProviderKinds(p.kinds); setProviderPresets(p.presets || []); }
    if (r) setModelRoles(r);
  }
  const settingsCtx = { api, online, guard, notify: setNotice, log };
  const settingsPanel = PANELS.find(p => p.id === settingsTab);
  const settingsWas = useRef(null);   // the panel open before this one, while on Settings
  // A panel opened from a search result starts at the section it named. Most panels load their data after they
  // open, so the section is looked for over a few seconds; one that never shows (the harness is offline) leaves
  // the panel at the top.
  useEffect(() => {
    if (page !== 'Settings') { settingsWas.current = null; return; }
    window.scrollTo(0, 0);
    // Opening a panel or going back unmounts what was focused: put focus on the panel's title, or back on the search.
    if (settingsTab) document.getElementById('settings-panel-title')?.focus({ preventScroll: true });
    else if (settingsWas.current) document.querySelector('.settings-search input')?.focus({ preventScroll: true });
    settingsWas.current = settingsTab;
    if (!settingsTab || !settingsAnchor) return;
    let tries = 0;
    // The look stops as soon as the user scrolls, types or touches: a section that shows late must not pull the page back.
    const moves = ['wheel', 'keydown', 'touchstart', 'mousedown'];
    const stop = () => { clearInterval(timer); moves.forEach(m => window.removeEventListener(m, stop)); };
    const timer = setInterval(() => {
      const el = document.getElementById(settingsAnchor);
      if (el) el.scrollIntoView({ block: 'start' });
      if (el || ++tries >= 30) stop();
    }, 100);
    moves.forEach(m => window.addEventListener(m, stop, { passive: true }));
    return stop;
  }, [page, settingsTab, settingsAnchor, settingsNav]);
  const settingsExtra = useMemo(() => liveSections(providers, toolSettings, mcps, skills), [providers, toolSettings, mcps, skills]);
  async function refreshTools() {
    const r = await guard(() => api.toolSettings(), { quiet: true });
    if (r) { toolSeq.current += 1; setToolSettings(r.tools); setToolForms(Object.fromEntries(r.tools.map(t => [t.id, toolForm(t)]))); }
  }
  const speechPolling = online && (toolSettings || []).some(t => t.id === 'speech' && shouldPoll(t.local));
  useEffect(() => {  // while the local voice downloads, read its progress again (only that: the forms and the rest are left as they are)
    if (!speechPolling) return undefined;
    const id = setInterval(async () => { const mine = ++toolSeq.current; const r = await guard(() => api.toolSettings(), { quiet: true }); if (r && mine === toolSeq.current) setToolSettings(ts => withLocal(ts, r.tools)); }, SPEECH_POLL_MS);
    return () => clearInterval(id);
  }, [speechPolling]);  // eslint-disable-line react-hooks/exhaustive-deps
  async function saveTool(id, patch, done) {
    const t = await guard(() => api.setTool(id, patch));
    if (!t) return;
    toolSeq.current += 1;
    setToolSettings(ts => (ts || []).map(x => (x.id === id ? t : x)));
    if (!('enabled' in patch) || Object.keys(patch).length > 1) setToolForms(f => ({ ...f, [id]: toolForm(t) }));
    setNotice(done(t)); log('Tool settings saved', `${t.name}: ${t.enabled ? 'on' : 'off'} · ${t.provider} · ${t.model}`);
  }
  async function saveOwner(e) {
    e.preventDefault();
    const name = ownerForm.name.trim();
    if (!name) { setNotice('Enter your name first.'); return; }
    const aliases = ownerForm.also.split(',').map(a => a.trim()).filter(Boolean);
    const r = await guard(() => api.setOwner(name, aliases));
    if (r) { setNotice('Saved your name.'); log('Owner saved', name); refreshProfile(); }
  }
  async function sendInterview(text) {
    setComposer('');
    setInterview(i => ({ ...i, messages: [...i.messages, { author: 'user', text }] }));
    setBusy(true);
    const r = await guard(() => api.onboardingReply(interview.id, text));
    setBusy(false);
    if (!r) return;
    setInterview(i => ({ ...i, step: r.step, done: r.done, messages: [...i.messages, { author: 'assistant', text: r.message, facts: r.facts_added }] }));
    if (r.facts_added.length) setMemoryKey(k => k + 1);
    if (r.done) log('Onboarding finished', `${facts.length + r.facts_added.length} things remembered`);
  }
  async function pickFolder() {
    let dir = dirField.trim();
    if (canPick) { dir = await window.openzenbot.pickDirectory(); if (!dir) return; }
    if (!dir) { setNotice('Type the folder path first.'); return; }
    const scan = await guard(() => api.scanDir(dir));
    if (scan) setScanPrompt(scan);
  }
  async function confirmImport() {
    const scan = scanPrompt; setScanPrompt(null);
    if (!scan) return;
    const r = await guard(() => api.importDir(scan.token));
    if (!r) return;
    log('Import started', `${scan.files} files from ${scan.dir}`);
    trackImport(r.import_id, scan.dir, scan.files);
  }
  async function previewRebuild() {
    const preview = await guard(() => api.rebuildPreview());
    if (preview) setRebuildPrompt(preview);
  }
  async function confirmRebuild() {
    setRebuildPrompt(null);
    const r = await guard(() => api.rebuild());  // 409 while extraction is queued, 503 without the graph: the notice says so
    if (!r) return;
    log('Memory rebuild started', `${r.queued} shared facts queued for extraction`);
    setNotice(`Rebuilding: ${r.queued} shared ${r.queued === 1 ? 'fact' : 'facts'} queued for extraction.`);
    refreshProfile();
  }
  async function pickFile() {
    let path = dirField.trim();
    if (canPickFile) { path = await window.openzenbot.pickFile(); if (!path) return; }
    if (!path) { setNotice('Type the file path first.'); return; }
    const r = await guard(() => api.importFile(path));
    if (!r) return;
    log('Import started', path);
    trackImport(r.import_id, r.dir, 1);
  }
  function trackImport(id, dir, total) {
    setImportJob({ id, dir, total, done: 0, imported: 0, unchanged: 0, refused: 0, state: 'running', current: '' });
    api.importEvents(id, e => {
      if (e.kind === 'file') setImportJob(j => j && ({ ...j, done: j.done + 1, current: e.path, imported: j.imported + (e.status === 'new' || e.status === 'updated' ? 1 : 0), unchanged: j.unchanged + (e.status === 'unchanged' ? 1 : 0), refused: j.refused + (e.status === 'refused' ? 1 : 0) }));
      else if (e.kind === 'stopping') setImportJob(j => j && j.state === 'running' ? { ...j, state: 'stopping' } : j);
      else if (e.kind === 'end') { setImportJob(j => j && ({ ...j, state: e.state === 'lost' ? 'lost' : e.state === 'stopped' ? 'stopped' : 'done', current: '', imported: e.imported ?? j.imported, unchanged: e.unchanged ?? j.unchanged, refused: e.refused ?? j.refused })); setMemoryKey(k => k + 1); log(e.state === 'stopped' ? 'Import stopped' : 'Import finished', `${e.imported ?? 0} files remembered`); }
    });
  }
  async function stopImport() {
    if (!importJob || importJob.state !== 'running') return;
    setImportJob(j => j && ({ ...j, state: 'stopping' }));  // the click shows at once; the harness confirms with an end event
    await guard(() => api.stopImport(importJob.id));
  }
  async function stopTask() {
    if (!live) return;
    await guard(() => api.stopSession(live.sessionId));
    log('Stop requested', '');
  }
  async function sessionAction(id, action) {
    const r = await guard(() => action === 'resume' ? api.resumeSession(id) : action === 'retry' ? api.retrySession(id) : api.stopSession(id));
    if (r) { setSessions(await api.sessions()); setNotice(action === 'retry' ? (r.resumed ? 'Provider answered; resuming.' : 'Provider still unavailable.') : `Session ${action} sent.`); }
  }
  async function rememberResult(s) {
    const f = await guard(() => api.remember(rememberPayload(s)));
    if (f) { setNotice('Remembered in shared memory. It shows on the Knowledge page and in every recall.'); setMemoryKey(k => k + 1); }
  }
  async function runRoutine(r) {
    setRoutineBusy(r.id);
    const done = await guard(() => api.runRoutine(r.id));
    setRoutineBusy('');
    if (!done) return;
    setNotice(`${r.name} started. It runs apart from your conversations.`);
    log('Routine started', r.name);
    refreshRoutines(); api.sessions().then(setSessions).catch(() => {});
  }
  async function saveRoutine(item) {
    const saved = await guard(() => api.saveRoutine(item));
    if (!saved) return;
    log(`${saved.name} ${item.id ? 'updated' : 'created'}`, scheduleLabel(saved));
    setRoutineDialog(null); setNotice(`${saved.name} saved`); refreshRoutines(); refreshMusic();
  }
  async function toggleRoutine(r, enabled) {
    if (await guard(() => api.saveRoutine({ ...r, enabled }))) refreshRoutines();
  }
  async function deleteRoutine(r) {
    const msg = r.managed_by ? `Delete ${r.name}? This turns the weekly digest off.` : `Delete ${r.name}?`;
    if (!window.confirm(msg)) return;
    if (await guard(() => api.deleteRoutine(r.id))) { setNotice(`${r.name} deleted`); refreshRoutines(); refreshMusic(); }
  }
  async function decide(item, approved) {
    if (decidingRef.current) return;  // a second click while the first is on its way
    decidingRef.current = true; setDeciding(true);
    try {
      const r = await guard(() => api.decide(item.id, approved));
      // refused (already decided in another window, say): read the list again so the dialog lets go of it
      if (!r) { readApprovals().catch(() => {}); return; }
      // a read sent before the decision may still say "pending": drop those, mark the row here, and read again.
      // Nothing below is waited for, so a slow read never holds the next approval's buttons.
      approvalReads.current.drop();
      setApprovals(list => applyDecided(list, { [item.id]: approved ? 'approved' : 'rejected' }));
      readApprovals().catch(() => {});
      api.sessions().then(setSessions).catch(() => {});
      log(approved ? 'Request approved' : 'Request rejected', item.title, 'approval');
      setNotice(approved ? 'Approved. The bot continues with that action.' : 'Rejected. The bot continues without it.');
    } finally { decidingRef.current = false; setDeciding(false); }
  }
  async function refreshSkillLists() {
    setBots(await api.bots().catch(() => bots)); setSkills(await api.skills().catch(() => skills)); setFits(await api.fits().catch(() => fits));
  }
  async function removeDiscovered(skill) {
    if (!window.confirm(`Remove ${skill.name}? Its folder is deleted and bots lose it.`)) return;
    const r = await guard(() => api.tuner.remove(skill.ref));
    if (!r) return;
    setDiscoveredSkills(list => list.filter(x => x !== skill.ref));
    await refreshSkillLists();
    setNotice(`${skill.name} was removed.`);
  }
  async function suggestFit(skill) {
    const fit = await guard(() => api.suggestFit(skill.ref));
    if (!fit) return;
    setFits(await api.fits()); setFitChoice(c => ({ ...c, [fit.id]: fit.bot_ids[0] || '' }));
    setActiveFitId(fit.id);
    setNotice(fit.bot_ids.length ? `Suggested ${fit.bot_ids.length === 1 ? 'one bot' : fit.bot_ids.length + ' bots'} for ${skill.name}. Confirm to attach.` : `No bot fits ${skill.name} well enough. Pick one yourself or deny.`);
  }
  async function settleFit(fit, accept) {
    if (!fit) return;
    const r = await guard(() => accept ? api.confirmFit(fit.id, fitChoice[fit.id] || fit.bot_ids[0] || bots[0]?.id) : api.denyFit(fit.id));
    if (!r) return;
    setActiveFitId(null);
    setFits(await api.fits()); setBots(await api.bots()); setSkills(await api.skills().catch(() => skills));
    log(accept ? 'Skill attached' : 'Fit denied', fit.skill);
  }
  async function stopRecording() {
    const rec = await guard(() => api.stopRecording());
    if (!rec) return;
    const draft = await guard(() => api.draftSkill(recorder?.name || rec.name || 'recorded-task', recorder?.use || 'Repeat the recorded task.'));
    setRecorder(await api.recorderStatus().catch(() => null));
    if (draft) {
      setNotice(draft.path ? `Skill drafted at ${draft.path}` : `Draft ${draft.state}: ${draft.detail || draft.reason || ''}`);
      setSkills(await api.skills().catch(() => skills));
      log('Recording stopped', `${rec.actions?.length ?? ''} actions, ${rec.redactions ?? 0} redactions`);
    }
  }
  async function archiveRoom(r, archived) {
    const out = await guard(() => api.archiveRoom(r.id, archived));
    if (out) { setRooms(await api.rooms().catch(() => rooms)); if (roomId === r.id) setRoom(out); }
  }
  async function deleteRoom(r) {
    if (!window.confirm(`Delete "${r.name}"? Its posts and files go with it.`)) return;
    const done = await guard(async () => { await api.deleteRoom(r.id); return true; });
    if (!done) return;
    const reset = afterRoomDeleted(roomId, r.id);
    if (reset) { setRoomId(reset.roomId); setRoom(reset.room); setMode(reset.mode); }
    setRooms(await api.rooms().catch(() => rooms.filter(x => x.id !== r.id)));
  }
  async function postToRoom(text) {
    if (!roomId || !text.trim()) return;
    const p = await guard(() => api.postToRoom(roomId, text.trim()));
    if (p) { setComposer(''); setRoom(await api.roomTurn(roomId).catch(() => room)); }
  }

  const matches = item => `${item.name} ${item.role || ''} ${item.use || ''} ${item.description || ''}`.toLowerCase().includes(query.toLowerCase());
  const Avatar = ({ item, small = false }) => <div className={`bot-avatar ${colorOf(item)} ${small ? 'small' : ''}`}><Bot24Regular /></div>;
  const Empty = ({ title, text, action, onClick }) => <div className="empty od-stack"><Sparkle24Regular /><h2>{title}</h2><p>{text}</p>{action && <Button appearance="primary" onClick={onClick}>{action}</Button>}</div>;
  const botState = b => { const s = sortByTime(sessions.filter(x => x.bot_id === b.id)).at(-1); return !s ? 'Ready' : s.state === 'running' ? 'Working' : s.state === 'paused' ? 'Paused' : s.state === 'waiting_approval' ? 'Needs approval' : 'Ready'; };
  function BotCard({ item }) { const st = botState(item); return <article className="bot-card od-stack"><div className="od-row"><Avatar item={item}/><Badge appearance="tint" color={st === 'Ready' ? 'success' : st === 'Working' ? 'brand' : 'warning'} size="small">{st}</Badge></div><div><button className="title-link" onClick={() => openBot(item.id)}>{item.name}</button><p>{item.role}</p></div><div className="bot-card-bottom od-row"><span className="category">{item.skills.length} {item.skills.length === 1 ? 'skill' : 'skills'}</span><Button appearance="subtle" icon={<ArrowRight24Regular/>} aria-label={`Open ${item.name}`} onClick={() => openBot(item.id)}/></div></article>; }
  const statusLabel = harness.status === 'offline' ? 'Harness offline' : harness.status === 'connecting' ? 'Connecting…' : bound ? `Connected · ${harness.settings.provider}` : 'Harness online · no provider';
  const bandOf = s => s?.route?.bands?.skill;
  // what needs the user right now: a pause to resume, approvals waiting, supervisor interventions
  const SessionStatus = ({ s }) => <div className="od-stack session-status">
    {s.pause_reason && <div className="inline-note"><Clock24Regular/><span>{s.pause_reason}</span></div>}
    {(s.state === 'paused') && <div className="od-row"><Button appearance="primary" onClick={() => sessionAction(s.id, 'resume')}>Resume</Button><Button appearance="outline" onClick={() => sessionAction(s.id, 'retry')}>Retry provider</Button><Button appearance="subtle" onClick={() => sessionAction(s.id, 'stop')}>Stop</Button></div>}
    {s.approvals?.length > 0 && <p><button className="text-link" onClick={() => navigate('Approvals')}>{s.approvals.length} approval {s.approvals.length === 1 ? 'request' : 'requests'} <span aria-hidden="true">→</span></button></p>}
  </div>;
  // the routing record behind a session: injected skills, band scores, supervisor, the protected task
  const SessionPanel = ({ s }) => <div className="od-stack">
    {s.compactions > 0 && <span className="quiet-label">{s.compactions} compactions</span>}
    <h3>What the decider injected</h3>
    {s.injected?.length ? <ul>{s.injected.map(slug => <li key={slug}><strong>{slug}</strong>{bandOf(s)?.scores?.[slug] != null && <span className="quiet-label"> · {Number(bandOf(s).scores[slug]).toFixed(2)}</span>}</li>)}</ul> : <p>No skills injected.</p>}
    {bandOf(s) && <p className="field-hint">Band {bandOf(s).outcome} · top {Number(bandOf(s).top).toFixed(2)} · floor {Number(bandOf(s).floor).toFixed(2)}{s.route?.cached ? ' · cached' : ''}{s.route?.fallback ? ` · fell open: ${s.route.fallback}` : ''}</p>}
    {(s.nudges > 0 || s.halts > 0) && <div className="inline-note"><ShieldCheckmark24Regular/><span>Supervisor: {s.nudges} {s.nudges === 1 ? 'nudge' : 'nudges'}, {s.halts} {s.halts === 1 ? 'halt' : 'halts'}{s.halts > 0 ? '. A halt pauses the session; Resume confirms continuing.' : ''}</span></div>}
    {s.protected?.task && <><h3>Protected task</h3><div className="instructions-block">{s.protected.task}{s.protected.constraints?.length > 0 && <ul>{s.protected.constraints.map(c => <li key={c}>{c}</li>)}</ul>}</div></>}
  </div>;

  const booting = harness.status === 'connecting' || (harness.status === 'online' && warming(warm));
  const welcome = !booting && showWelcome({ online, settings: harness.settings, dismissed: welcomeDismissed });
  return <FluentProvider theme={webLightTheme} className="provider">
    {booting && <BootOverlay connecting={harness.status === 'connecting'} warm={warm}/>}
    {welcome && <WelcomeKey api={api} onSaved={refreshHealth} onSkip={() => setWelcomeDismissed(true)}/>}
    <div className="workspace" aria-hidden={booting || welcome || undefined} inert={welcome ? '' : undefined}>
      <aside className={`sidebar ${mobileNav ? 'mobile-open' : ''}`}>
        <a className="brand od-row" href="#" onClick={e => { e.preventDefault(); navigate('Overview'); }}><span className="brand-mark"><img src={logo} alt=""/></span><span>OpenZenBot</span></a>
        <div className="workspace-name od-row"><span className="workspace-initial">P</span><div className="od-field od-fill"><strong>Personal workspace</strong><span>Local · {api.baseUrl.replace('http://', '')}</span></div></div>
        <div className="nav-label">WORKSPACE</div>
        <nav aria-label="Workspace">{shownNav.map(([name, Icon, kids]) => { const item = (name, Icon, sub) => <button key={name} className={`nav-item ${sub ? 'nav-sub' : ''} ${page === name || (name === 'Conversations' && page === 'Conversation') ? 'selected' : ''}`} aria-current={page === name ? 'page' : undefined} onClick={() => navigate(name)}><Icon/><span className="od-fill">{name}</span>{name === 'Approvals' && pending.length > 0 && <span className="nav-count">{pending.length}</span>}{name === 'Music' && musicStatus?.unread > 0 && <span className="nav-count" aria-label={`${musicStatus.unread} new ${musicStatus.unread === 1 ? 'digest' : 'digests'}`}>{musicStatus.unread}</span>}</button>; return <React.Fragment key={name}>{item(name, Icon, false)}{kids && <div className="nav-group" role="group" aria-label={name}>{kids.map(([k, KIcon]) => item(k, KIcon, true))}</div>}</React.Fragment>; })}</nav>
        <div className="sidebar-bottom"><button className={`nav-item ${page === 'Settings' ? 'selected' : ''}`} onClick={() => navigate('Settings')}><Settings24Regular/><span className="od-fill">Settings</span>{tunerPending > 0 && <span className="nav-count" aria-label={`${tunerPending} ${tunerPending === 1 ? 'suggestion' : 'suggestions'} waiting`}>{tunerPending}</span>}</button><div className="profile od-row"><span className="profile-avatar">U</span><div className="od-field od-fill"><strong>You</strong><span>{harness.settings?.memory ? `Memory: ${harness.settings.memory}` : 'Local profile'}</span></div><Badge appearance="outline" size="small">Local</Badge></div></div>
      </aside>
      <div className="main-shell">
        <header className="topbar od-row"><Button className="menu-button" appearance="subtle" icon={<Navigation24Regular/>} aria-label="Toggle navigation" onClick={() => setMobileNav(!mobileNav)}/><span className="breadcrumb">Workspace</span><ChevronRight24Regular/><strong>{page === 'Conversation' ? (mode === 'room' ? room?.name || 'Room' : bot?.name) : page}</strong><div className="od-fill"/><span className="simulation-label"><span className="status-dot"/> {statusLabel}</span><Button appearance="subtle" icon={<ShieldCheckmark24Regular/>} aria-label="Open approvals" onClick={() => navigate('Approvals')}/></header>
        {arrival && page !== 'Music' && <div className="storage-warning od-row" role="status"><span className="od-fill">{arrivalText(arrival.count)}.</span><Button appearance="outline" onClick={() => navigate('Music')}>Open digest</Button><Button appearance="subtle" onClick={markArrivalRead}>Mark as read</Button></div>}
        <UpdateNotice/>
        {storageError && <div className="storage-warning" role="status">Local storage is unavailable. Activity will last for this session only.</div>}
        {signedOut && <div className="storage-warning" role="alert">{SIGNED_OUT}</div>}
        {!signedOut && harness.status === 'offline' && <div className="storage-warning" role="status">The harness at {api.baseUrl} is not answering. Start it with <code>uv run python -m src.harness.main</code>; this page retries every few seconds.</div>}
        {online && !bound && page !== 'Settings' && <div className="storage-warning" role="status">No provider is bound. <button className="text-link" onClick={() => { navigate('Settings'); openProviders(); }}>Add a provider key and choose models in Settings</button> before sending tasks.</div>}
        <main className={page === 'Conversation' ? 'conversation-main' : 'content'} id="main-content"><MediaProvider base={api.baseUrl} trusted={harness.settings?.media_trusted_hosts} notify={setNotice} scope={mode === 'room' ? `room:${roomId}:${room?.conversation_id || ''}` : `bot:${bot?.id || ''}:${conv?.current || ''}`}>
          <div hidden={page !== 'Knowledge'}><KnowledgePanel adapter={knowledge} botId={bot?.id || ''} bots={bots} refreshKey={memoryKey + (page === 'Knowledge' ? 1000 : 0)}/></div>
          {page === 'Overview' && <>
            <section className="page-heading od-row-top"><div className="od-fill"><div className="eyebrow">A LITTLE LESS BUSYWORK</div><h1>Make room for your best work.</h1><p>Your bots, skills, and routines. One workspace, built around you.</p></div><div className="od-stack"><Button appearance="primary" icon={<Chat24Regular/>} disabled={!assistant} title={assistant ? 'Open a new conversation with ZenBot' : 'ZenBot appears once the harness is running'} onClick={startConversation}>Start a conversation</Button>{canBrowseVault && <Button appearance="outline" icon={<Folder24Regular/>} title="Open your vault folder in your file manager" onClick={browseVault}>Browse your vault</Button>}</div></section>
            <section className="summary-strip od-grid" aria-label="Workspace summary"><div className="od-row"><span className="summary-icon"><Bot24Regular/></span><div className="od-stat"><strong>{bots.length}<span> bots in your workspace</span></strong><span>{online ? 'Ready when you are' : 'Waiting for the harness'}</span></div></div><div className="od-row"><span className="summary-icon"><Clock24Regular/></span><div className="od-stat"><strong>{routines.filter(r => r.enabled).length}<span> active routines</span></strong><span>Scheduled by the harness</span></div></div><div className="od-row"><span className="summary-icon"><ShieldCheckmark24Regular/></span><div className="od-stat"><strong>{pending.length}<span> awaiting approval</span></strong><button className="text-link" onClick={() => navigate('Approvals')}>You're in control <span aria-hidden="true">→</span></button></div></div></section>
            {!!waitingLine(tunerPending) && <p className="tuner-waiting"><button type="button" className="text-link" onClick={() => { navigate('Settings'); openSettings('skills', anchorId('skills', 'Suggested by SkillTuner')); }}>{waitingLine(tunerPending)} <span aria-hidden="true">→</span></button></p>}
            <RetiredNotice moves={retired} onDismiss={dismissRetired}/>
            {onboarding && <section className="onboarding-card od-row"><span className="getting-started-icon"><Sparkle24Regular/></span><div className="od-field od-fill"><h3>Let's get you set up</h3><p>Your assistant will ask a few questions, remember the answers for every bot, and can learn more from a folder of your files.</p></div><Button appearance="primary" onClick={() => startOnboarding()}>Start</Button><Button appearance="subtle" onClick={dismissOnboarding}>Not now</Button></section>}{newTopics && <section className="onboarding-card od-row"><span className="getting-started-icon"><Sparkle24Regular/></span><div className="od-field od-fill"><h3>Tell your assistant about your people</h3><p>New questions cover your family and the organizations in your life. Your earlier answers stay as they are.</p></div><Button appearance="primary" onClick={() => startOnboarding('new')}>Start</Button><Button appearance="subtle" onClick={dismissNewTopics}>Not now</Button></section>}
            <section><div className="section-heading od-row"><h2>Your bots</h2><span className="section-count">{bots.length}</span><div className="od-fill"/><Button appearance="subtle" onClick={() => navigate('Bots')}>View all <ArrowRight24Regular/></Button></div><div className="bot-grid">{bots.slice(0, 3).map(b => <BotCard key={b.id} item={b}/>)}</div></section>
            <div className="overview-lower"><section className="activity-panel"><div className="section-heading od-row"><h2>Workspace activity</h2><div className="od-fill"/><button className="text-link" onClick={() => { navigate('Settings'); openSettings('ledger'); }}>FULL LEDGER <span aria-hidden="true">→</span></button></div><div className="activity-list">{data.activity.slice(0, 4).map(a => <div className="activity-row od-row-top" key={a.id}><span className={`activity-symbol ${a.type}`}><Checkmark24Regular/></span><div className="od-field od-fill"><strong>{a.title}</strong><span>{a.detail}</span></div><span className="activity-time">{a.time}</span></div>)}</div><div className="activity-foot"><ShieldCheckmark24Regular/><span>Every model call, tool call, and decision is in the harness ledger.</span></div></section>
            <section className="routine-panel"><div className="section-heading od-row"><h2>On your schedule</h2><div className="od-fill"/><Button appearance="subtle" icon={<ArrowRight24Regular/>} aria-label="View routines" onClick={() => navigate('Routines')}/></div>{routines.slice(0, 2).map(r => <button className="schedule-row od-row" key={r.id} onClick={() => navigate('Routines')}><span className="schedule-icon"><Clock24Regular/></span><span className="od-field od-fill"><strong>{r.name}</strong><span>{scheduleLabel(r)}</span></span><ChevronRight24Regular/></button>)}<Button appearance="subtle" icon={<Add24Regular/>} onClick={() => setRoutineDialog({})}>Create a routine</Button></section></div>
            <section className="getting-started od-row"><span className="getting-started-icon"><Sparkle24Regular/></span><div className="od-field od-fill"><h3>Start small. Build something useful.</h3><p>Give a bot one clear job. Teach a task to turn it into a skill, then a routine.</p></div>{bots[0] && <Button appearance="outline" onClick={() => openBot(bots[0].id)}>Try your first task <ArrowRight24Regular/></Button>}</section>
            <footer className="page-footer od-row"><span>OPENZENBOT · BUILT TO BE YOURS</span><div className="od-fill"/><span>Open source. Locally yours.</span></footer>
          </>}
          {page === 'Bots' && <><PageHeading title="Your bots" description="Give each teammate a clear purpose and a little room to work." action="Create a bot" onAction={() => openForm('bot')}/>
            <div className="inline-note od-row"><Record24Regular/><span className="od-fill">{recorder?.state === 'recording' ? `Recording “${recorder.name}”: ${recorder.actions} actions, ${Math.round(recorder.elapsed_s)}s, ${recorder.redactions} redactions.` : recorder?.state === 'unavailable' || !recorder ? 'Teach a task by recording it in a driven browser. The recorder needs Playwright on the harness machine.' : 'Teach a task: record it once in a driven browser and the harness drafts a skill from the intent of each step.'}</span>{recorder?.state === 'recording' ? <Button appearance="primary" icon={<Stop24Regular/>} onClick={stopRecording}>Stop and draft</Button> : <Button appearance="outline" icon={<Record24Regular/>} disabled={!online} onClick={() => openForm('teach')}>Teach a task</Button>}</div>
            <div className="od-row"><Search query={query} setQuery={setQuery} label="Search bots"/></div>
            {onboarding && <section className="onboarding-card od-row"><span className="getting-started-icon"><Sparkle24Regular/></span><div className="od-field od-fill"><h3>Let's get you set up</h3><p>Your assistant will ask a few questions, remember the answers for every bot, and can learn more from a folder of your files.</p></div><Button appearance="primary" onClick={() => startOnboarding()}>Start</Button><Button appearance="subtle" onClick={dismissOnboarding}>Not now</Button></section>}{newTopics && <section className="onboarding-card od-row"><span className="getting-started-icon"><Sparkle24Regular/></span><div className="od-field od-fill"><h3>Tell your assistant about your people</h3><p>New questions cover your family and the organizations in your life. Your earlier answers stay as they are.</p></div><Button appearance="primary" onClick={() => startOnboarding('new')}>Start</Button><Button appearance="subtle" onClick={dismissNewTopics}>Not now</Button></section>}
            <div className="bot-grid">{bots.filter(matches).map(b => <BotCard key={b.id} item={b}/>)}</div>{!bots.filter(matches).length && <Empty title={online ? 'No bots found' : 'Harness offline'} text={online ? 'Try a different name or create a new bot.' : 'Bots live in the harness. Start it to see them.'} action={online ? 'Create a bot' : undefined} onClick={() => openForm('bot')}/>}
          </>}
          {page === 'Design' && <><PageHeading title="Your designs" description="Every page and screen you have designed. Open one to keep working on it, or start a new one." action={studioBot ? 'New design' : undefined} onAction={startDesign}/>
            {designs?.length > 0 ? <div className="design-grid">{designs.map(d => <button key={`${d.conversation_id}:${d.design}`} type="button" className="design-card" onClick={() => openConversation(d.bot_id, d.conversation_id)}>
              <span className="design-card-thumb"><iframe sandbox="allow-scripts" src={previewFrameUrl(api.designPageUrl(d.conversation_id, d.design, d.version, d.entry))} tabIndex={-1} loading="lazy" title="" aria-hidden="true"/></span>
              <strong>{d.title || d.design}</strong><span className="design-card-meta">{designMeta(d)}</span>
            </button>)}</div>
              : <Empty title={!online ? 'Harness offline' : designs === null ? 'Loading your designs…' : 'No designs yet'} text={!online ? 'Designs live in the harness. Start it to see them.' : studioBot ? 'Describe a page or a screen, and the designer builds it beside the chat.' : 'No design bot is set up. A bot whose prompt file sets studio: true designs here.'} action={online && studioBot && designs !== null ? 'New design' : undefined} onClick={startDesign}/>}
          </>}
          {page === 'Conversations' && <><PageHeading title="Your conversations" description="Pick up where you left off with a bot, or open a room where several work together." action="Start a conversation" actionIcon={<Chat24Regular/>} onAction={startConversation}/>
            <section><div className="section-heading od-row"><h2>Recent conversations</h2><span className="section-count">{recent.length}</span></div>
              {recent.length > 0 ? <div className="list-panel">{recent.map(c => { const owner = bots.find(b => b.id === c.owner); return <article className="resource-row od-row" key={c.id}>{owner ? <Avatar item={owner} small/> : <span className="resource-icon"><Bot24Regular/></span>}<div className="od-field od-fill"><h3>{conversationTitle(c)}</h3><p>{recentConversationMeta(c, owner?.name)}</p></div><Button appearance="outline" onClick={() => openConversation(c.owner, c.id)}>Open</Button></article>; })}</div>
                : <Empty title={online ? 'No conversations yet' : 'Harness offline'} text={online ? 'Your five most recent conversations with a bot show here.' : 'Conversations live in the harness. Start it to see them.'} action={online && assistant ? 'Start a conversation' : undefined} onClick={startConversation}/>}
            </section>
            <section><div className="section-heading od-row"><h2>Rooms</h2><span className="section-count">{roomGroups.active.length}</span><div className="od-fill"/><Button appearance="outline" icon={<People24Regular/>} disabled={bots.length < 2} onClick={() => openForm('room')}>Start a room</Button></div>
              {rooms.length === 0 && <Empty title="No rooms yet" text={bots.length < 2 ? 'A room needs at least two bots working together. Create another bot first.' : 'A room puts several bots on one topic. ZenBot opens one when a task needs more than one specialist.'}/>}
              {[['', roomGroups.active], ['Archived', roomGroups.archived]].map(([title, list]) => list.length > 0 && <React.Fragment key={title || 'active'}>{title && <div className="section-heading"><h2>{title}</h2></div>}<div className="list-panel">{list.map(r => <article className="resource-row od-row" key={r.id}><span className="resource-icon"><People24Regular/></span><div className="od-field od-fill"><h3>{r.name}{r.lead === ASSISTANT_ID && <Badge className="lead-badge" appearance="tint" color="brand" size="small">Led by ZenBot</Badge>}</h3>{r.topic && <p className="room-topic">{r.topic}</p>}<p>{r.members.map(m => bots.find(b => b.id === m)?.name || m).join(', ')}{r.active_speaker ? ` · speaking: ${bots.find(b => b.id === r.active_speaker)?.name || r.active_speaker}` : ''}</p></div><Button appearance="outline" onClick={() => { setRoomId(r.id); setRoom(r); setMode('room'); navigate('Conversation'); }}>Open room</Button><Button appearance="subtle" onClick={() => archiveRoom(r, !r.archived)}>{r.archived ? 'Unarchive' : 'Archive'}</Button><Button appearance="subtle" onClick={() => deleteRoom(r)}>Delete</Button></article>)}</div></React.Fragment>)}
            </section>
          </>}
          {page === 'Conversation' && mode === 'room' && room && <div className="conversation-layout"><section className="chat-panel"><header className="chat-heading od-row"><span className="resource-icon"><People24Regular/></span><div className="od-field od-fill"><h2>{room.name}</h2><span>{room.members.length} members{room.topic ? ` · ${room.topic}` : ''} · bots can use their tools here, and files they make show up under their reply</span></div><ConversationPicker current={room.conversation_id} conversations={room.conversations} onNew={() => switchRoomConversation(null)} onSelect={switchRoomConversation} disabled={!online || !!room.open_turn}/><Button appearance="subtle" onClick={() => { setMode('bot'); }}>Back to bots</Button></header><div className="messages" aria-live="polite">{!room.posts.length && <div className="chat-welcome"><h1>Start the conversation</h1><p>Mention a bot with @name or post to the room; the floor goes to one bot at a time.</p></div>}{room.posts.map(p => <article className={`message ${p.author === 'user' ? 'user' : 'assistant'}`} key={p.id}><div className="message-byline">{p.author === 'user' ? 'You' : bots.find(b => b.id === p.author)?.name || p.author}<span>{p.at?.slice(11, 16)}</span></div>{p.author === 'user' ? <div className="message-content">{p.text}</div> : <Markdown text={p.text} attachments={(p.attachments || []).map(att => attachmentItem(att, api.attachmentUrl(room.id, att.id)))}/>}</article>)}<div ref={endRef}/></div><form className="composer" onSubmit={e => { e.preventDefault(); postToRoom(composer); }}><label htmlFor="task-input">Post to {room.name}</label><Textarea id="task-input" value={composer} onChange={(e, v) => setComposer(v.value)} onKeyDown={submitOnEnter} placeholder="Say something to the room…" resize="vertical" rows={2}/><div className="composer-bottom od-row"><span>{room.active_speaker ? `${bots.find(b => b.id === room.active_speaker)?.name || room.active_speaker} has the floor` : 'Floor is open'}</span><div className="od-fill"/><Button appearance="primary" type="submit" icon={<ArrowUp24Regular/>} disabled={!composer.trim() || !bound}>Post</Button></div></form></section>{activityOpen ? <aside className="task-panel activity-side open"><header className="feed-header od-row"><h3>{roomSpeakerId ? `${bots.find(b => b.id === roomSpeakerId)?.name || roomSpeakerId}'s activity` : 'Activity'}</h3>{room.open_turn && <span className="live-pill" role="status"><span className="live-dot" aria-hidden="true"/>Live</span>}<div className="od-fill"/><Button appearance="subtle" icon={<PanelRightContract20Regular/>} aria-label="Hide activity" title="Hide activity" onClick={() => setActivityOpen(false)}/></header><ActivityFeed rows={activityFeed(trail.sessionId === roomSession ? trail.events : [])} live={!!room.open_turn} task={roomSession}/></aside> : <aside className="task-panel activity-side" aria-label="Activity"><Button appearance="subtle" icon={<PanelRightExpand20Regular/>} aria-label="Show activity" title="Show activity" onClick={() => setActivityOpen(true)}/></aside>}</div>}
          {page === 'Conversation' && mode === 'bot' && bot && <div className="conversation-layout"><section className="chat-panel"><header className="chat-heading od-row"><Avatar item={bot} small/><div className="od-field od-fill"><h2>{bot.name}</h2><span>{bot.skills.length} skills{bot.model ? ` · ${modelName(providers, bot.model)}` : ''} · {statusLabel}</span></div><ConversationPicker current={conv?.botId === bot.id ? conv.current : null} conversations={conv?.botId === bot.id ? conv.conversations : []} onNew={() => switchConversation(bot.id, null)} onSelect={id => switchConversation(bot.id, id)} disabled={!online || live?.botId === bot.id}/>{bot.studio && <DesignSystemPicker systems={designSystems} current={conv?.botId === bot.id ? conv.record?.design_system || '' : ''} onPick={slug => pickDesignSystem(bot.id, slug)} disabled={!online || live?.botId === bot.id}/>}{!bot.narrates && !bot.tunes_skills && <Button appearance={speakOn ? 'primary' : 'subtle'} aria-pressed={speakOn} icon={<Speaker224Regular/>} title={speakOn ? 'Replies are read aloud by the Narrator. Click to stop.' : 'Read new replies aloud'} onClick={toggleSpeak}>{speakOn ? 'Reading aloud' : 'Read aloud'}</Button>}<Button appearance="subtle" onClick={() => openForm('bot', { ...bot, color: colorOf(bot) })}>Edit bot</Button></header><div className="messages" aria-live="polite">
            {!interviewing && conv?.botId === bot.id && conv.today && <TodayCard key={conv.today} morning={api.morning} openSettings={() => {
              navigate('Settings'); openSettings('notifications', anchorId('notifications', 'Weather'));
            }}/>}
            {interviewing && interview.messages.map((m, i) => <article className={`message ${m.author === 'user' ? 'user' : 'assistant'}`} key={i}><div className="message-byline">{m.author === 'user' ? 'You' : bot.name}</div>{m.author === 'user' ? <div className="message-content">{m.text}</div> : <Markdown text={m.text}/>}{m.facts?.length > 0 && <div className="fact-chips">{m.facts.map(f => <Badge key={f.id} appearance="tint" color="brand" size="medium" icon={<Sparkle24Regular/>}>Remembered: {short(f.text, 90)}</Badge>)}</div>}</article>)}{interviewing && interview.done && <div className="inline-note od-stack"><Checkmark24Regular/><span>That's the interview. ZenBot can learn more about you from your files, such as a résumé or samples of your work: see <button type="button" className="text-link" onClick={() => { navigate('Settings'); openSettings('memory', anchorId('memory', 'Learn from your files')); }}>Settings &gt; Memory &gt; Learn from your files</button>.</span><div className="od-row"><Button appearance="outline" onClick={() => setInterview(null)}>Done, back to tasks</Button></div></div>}{!interviewing && !exchanges.length && <div className="chat-welcome"><Avatar item={bot}/><h1>What shall we work on?</h1><p>{bot.role}</p><div className="suggestions">{suggestions.map(s => <Button key={s} appearance="outline" onClick={() => setComposer(s)}>{s}<ArrowRight24Regular/></Button>)}</div></div>}{!interviewing && exchanges.map((ex, i) => { const s = sessions.find(x => x.id === ex.session_id); const pendingNow = ex.outcome === 'pending'; const streaming = pendingNow && live?.sessionId === ex.session_id; const waiting = pendingNow && ['paused', 'waiting_approval'].includes(s?.state); if (ex.outcome === 'edit') return <p className="edit-line" key={`${i}-${ex.session_id || ''}`}>{ex.reply}</p>; return <React.Fragment key={`${i}-${ex.session_id || ''}`}><article className="message user"><div className="message-byline">You<span>{ex.at?.slice(11, 16)}</span></div>{(ex.user || !ex.files?.length) && <div className="message-content">{ex.user}</div>}{ex.files?.length > 0 && <div className="sent-files"><MediaGrid items={sentFiles(ex.files, api.uploadUrl)}/></div>}{ex.comments?.length > 0 && <SentComments comments={ex.comments}/>}</article>{!pendingNow && <article className="message assistant"><div className="message-byline">{ex.bot_name || bot.name}<span><Badge appearance="tint" color={outcomeColor(ex.outcome)} size="small">{outcomeLabel(ex.outcome)}</Badge>{ex.set_aside && <Badge appearance="tint" color="informative" size="small">Set aside</Badge>}</span></div>{plainReply(ex) && ex.reply ? <><div className="message-content">{ex.reply}</div>{ex.attachments?.length > 0 && <Markdown text="" attachments={(ex.attachments || []).map(att => attachmentItem(att, api.conversationAttachmentUrl(conv.record.id, att.id)))}/>}</> : ex.reply || ex.attachments?.length ? <Markdown text={ex.reply} form={{ live: i === exchanges.length - 1 && !pendingNow && live?.botId !== bot.id && online, onAnswer: text => send(text, { skipScope: true, answersTo: ex.session_id }) }} attachments={(ex.attachments || []).map(att => attachmentItem(att, api.conversationAttachmentUrl(conv.record.id, att.id)))}/> : emptyReplyNote(ex) && <div className="message-content">{emptyReplyNote(ex)}</div>}{stopNote(ex) && <div className="inline-note od-stack" role="note"><strong>{STOP_NOTE_HEADING}</strong><span>{stopNote(ex)}</span></div>}{ex.outcome === 'done' && ex.reply && <Button appearance="subtle" icon={<Sparkle24Regular/>} onClick={() => rememberResult({ id: ex.session_id, result: ex.reply })}>Remember this</Button>}{speechFailed?.sessionId === ex.session_id && <p className="field-hint" role="status">{speechFailed.played ? 'The rest of this reply could not be read aloud.' : <>Could not read this reply aloud. {speechFailed.message}</>}</p>}{ex.context_overrun && <p className="field-hint" role="status">{NOTICE} <button type="button" className="text-link" onClick={() => setSummaryContextOpen(true)}>{NOTICE_LINK}</button></p>}{!live && online && redoTarget(exchanges) === ex && <Button appearance="subtle" disabledFocusable={sendHeld} title={sendHeld ? HOLD_FOR_CHANGES : undefined} onClick={() => redoWithOwner(ex)}>{`Redo with ${bot.name}`}</Button>}</article>}{waiting && <article className="message assistant"><div className="message-byline">{bot.name}<span><Badge appearance="tint" color={stateColor(s.state)} size="small">{s.state.replace('_', ' ')}</Badge></span></div><div className="message-content">{s.state === 'paused' ? s.pause_reason : 'Waiting for your approval.'}</div>{haltActions(s) && <HaltButtons sessionId={s.id} onSent={async () => setSessions(await api.sessions())}/>}</article>}{(streaming || (pendingNow && s?.state === 'running')) && <div className="working-state od-row"><Spinner size="tiny"/><span>{!streaming ? 'Working' : live.events.at(-1)?.kind === 'tool_call' ? `Tool: ${live.events.at(-1).data?.tool || ''}` : live.events.at(-1)?.kind === 'turn' ? 'Thinking…' : live.events.at(-1)?.kind === 'pause' ? 'Paused' : 'Working'}…</span></div>}</React.Fragment>; })}{scopePrompt?.botId === bot.id && <div className="inline-note od-stack"><ShieldCheckmark24Regular/><span>This looks like a change of {scopePrompt.change.new_goal ? 'goal' : 'constraints'} (confidence {Number(scopePrompt.change.probability).toFixed(2)}). Confirm to make “{short(scopePrompt.text, 80)}” the protected task, or reject to treat it as a refinement.</span><div className="od-row"><Button appearance="primary" onClick={() => resolveScope(true)}>Confirm scope change</Button><Button appearance="outline" onClick={() => resolveScope(false)}>Reject, just refine</Button></div></div>}{progressNote && bot.id === ASSISTANT_ID && <div className="inline-note" role="status">{progressNote}</div>}{busy && <div className="working-state od-row"><Spinner size="tiny"/><span>Thinking…</span></div>}{routing && <div className="working-state od-row" role="status"><Spinner size="tiny"/><span>Finding the right bot…</span></div>}<div ref={endRef}/></div>{bot.narrates ? <div className="inline-note" role="note">The Narrator reads other bots' replies aloud when the Read aloud button in their chat is on. It does not take tasks; change its prompt or model with Edit bot.</div> : bot.tunes_skills ? <div className="inline-note" role="note">SkillTuner looks for skills while ZenBot dreams and offers them in Settings &gt; Skills. It does not take tasks; change its prompt or model with Edit bot.</div> : <form className="composer" onSubmit={e => { e.preventDefault(); send(composer); }} onDragOver={e => { if (canAttach && e.dataTransfer?.types?.includes('Files')) e.preventDefault(); }} onDrop={e => { if (!canAttach || !e.dataTransfer?.files?.length) return; e.preventDefault(); addFiles(e.dataTransfer.files); }}><PickChips picks={picks} onPicks={setPicks}/><FileChips chips={chips} onRemove={dropChip}/><label htmlFor="task-input">Message {bot.name}</label><Textarea id="task-input" value={composer} onChange={(e, v) => setComposer(v.value)} onKeyDown={submitOnEnter} onPaste={e => { if (canAttach) pasteFiles(e); }} placeholder="Give your bot a clear task…" resize="vertical" rows={2}/>{blindLine(bot, chips) && <p className="field-hint composer-note" role="status">{blindLine(bot, chips)}</p>}<div className="composer-bottom od-row"><span role={sendHeld || fileHold ? 'status' : undefined}>{sendHeld ? HOLD_FOR_CHANGES : fileHold ? fileHold : bound ? 'Sends, publishes, and writes outside allowed folders wait for your approval' : 'Bind a provider in Settings to send'}</span><div className="od-fill"/>{!interviewing && <><input ref={fileInput} type="file" multiple hidden accept={[...Object.keys(PICTURE_TYPES), ...DOCUMENT_SUFFIXES].join(',')} onChange={e => { addFiles(e.target.files); e.target.value = ''; }}/><Button appearance="subtle" icon={<Attach24Regular/>} aria-label="Attach files" title="Attach pictures or documents" disabled={!canAttach} onClick={() => fileInput.current?.click()}/></>}{bot.id === ASSISTANT_ID && !interviewing && <Button appearance={newTopic ? 'primary' : 'outline'} aria-pressed={newTopic} icon={<Add24Regular/>} title="The next message starts a new room instead of continuing a matching one" onClick={() => setNewTopic(v => !v)}>New topic</Button>}{live?.botId === bot.id ? <Button icon={<Stop24Regular/>} onClick={stopTask}>Stop task</Button> : <Button appearance="primary" type="submit" icon={<ArrowUp24Regular/>} disabled={!(composer.trim() || picks.some(p => p.note.trim()) || sendable(chips).ids.length) || !online || routing || sendHeld || !!fileHold || switchingBot === bot.id} title={sendHeld ? HOLD_FOR_CHANGES : fileHold ? fileHold : switchingBot === bot.id ? WAIT_FOR_SWITCH : undefined}>Send</Button>}</div></form>}</section>{revisions.length > 0 && <DesignPane key={conv.record.id} api={api} convId={conv.record.id} revisions={revisions} page={paneDesignPage} onPage={setPaneDesignPage} onKeepPage={keepPaneDesignPage} picks={picks} onPicks={setPicks} pending={designChanges} onPending={setDesignChanges} onSaved={showSavedConversation} onStale={() => loadConversation(bot.id)} disabled={live?.botId === bot.id} reveal={revealDesign}/>}{activityOpen ? <aside className="task-panel activity-side open"><header className="feed-header od-row"><h3>Activity</h3>{live?.botId === bot.id ? <span className="live-pill" role="status"><span className="live-dot" aria-hidden="true"/>Live</span> : latest && <Badge appearance="tint" color={sessionBadge(latest, stateColor(latest.state)).color} size="small">{sessionBadge(latest, stateColor(latest.state)).label}</Badge>}<div className="od-fill"/>{latest && <span className="feed-steps">{latest.steps} {latest.steps === 1 ? 'step' : 'steps'}</span>}<Button appearance="subtle" icon={<PanelRightContract20Regular/>} aria-label="Hide activity" title="Hide activity" onClick={() => setActivityOpen(false)}/></header>{latest && <SessionStatus s={latest}/>}<ActivityFeed rows={activityFeed(live?.botId === bot.id ? live.events : trail.sessionId === latest?.id ? trail.events : [])} live={live?.botId === bot.id} task={latest?.task}/>{latest && <details className="feed-routing"><summary>Skills and protected task</summary><SessionPanel s={latest}/></details>}</aside> : <aside className="task-panel activity-side" aria-label="Activity"><Button appearance="subtle" icon={<PanelRightExpand20Regular/>} aria-label="Show activity" title="Show activity" onClick={() => setActivityOpen(true)}/></aside>}</div>}
          {page === 'Music' && <MusicArea key={musicKey} api={api} status={musicStatus} refreshStatus={refreshMusic} notify={setNotice}/>}
          {page === 'Sonos' && <><PageHeading title="Sonos" description="Play your Sonos Favorites on the speakers you choose."/><SonosPage api={api} online={online} bots={bots} notify={setNotice} onMorningRoutine={draft => setRoutineDialog({ draft })} openSonosSettings={() => { navigate('Settings'); openSettings('speakers', anchorId('speakers', 'Sonos')); }}/></>}
          {page === 'AgentMail' && <MailPage api={api} online={online} email={mailStatus?.inbox?.email || ''}/>}
          {page === 'Events' && <EventsArea api={api} online={online} notify={setNotice} openSettings={openCalendarSettings}/>}
          {page === 'Routines' && <><PageHeading title="Put good work on repeat." description="Pair a bot with a skill. Set a schedule. Keep the work moving." action="Create a routine" onAction={() => setRoutineDialog({})}/><div className="inline-note"><Clock24Regular/><span>Spoken briefings are in Settings &gt; Notifications. <button className="text-link" onClick={() => { navigate('Settings'); openSettings('notifications'); }}>Open</button></span></div>{routineStore?.errors?.length > 0 && <div className="form-error" role="alert">{routineStore.read_only ? 'Routines cannot be saved right now. ' : 'Some routines could not be read and are not shown. '}{routineStore.errors.join(' ')}</div>}{importNote && importNotice(importNote) && <div className="inline-note" role="status"><Clock24Regular/><span>{importNotice(importNote)} <button className="text-link" onClick={() => { if (importNote.unparsed.length) { try { dropLegacyRoutines(localStorage, STORAGE); } catch { /* storage unavailable */ } } setImportNote(null); }}>{importNote.unparsed.length ? 'Dismiss for good' : 'Dismiss'}</button></span></div>}<div className="list-panel">{routines.length === 0 && <Empty title="No routines yet" text="Create one to run a skill on a schedule."/>}{routines.map(r => <article className="resource-row od-row-top" key={r.id}><span className="resource-icon"><Clock24Regular/></span><div className="od-field od-fill"><h3>{r.name}{r.managed_by && <> <Badge appearance="tint">Managed by {r.managed_by}</Badge></>}</h3><p>{scheduleLabel(r)}</p><span>{bots.find(b => b.id === r.bot)?.name || r.bot} · {skills.find(s => s.ref === r.skill)?.name || r.skill}</span><span>Next run: {r.error ? 'none' : !r.enabled ? 'paused' : formatWhen(r.next_run) || 'none'} · Last run: {r.last_run ? `${formatWhen(r.last_run.at)}, ${describeOutcome(r.last_run.outcome, r.last_run.reason)}` : 'never'}{r.last_skip && ` · Last skip: ${formatWhen(r.last_skip.at)}, ${describeOutcome(r.last_skip.outcome, r.last_skip.reason)}`}</span>{r.error && <span className="form-error" role="alert">This schedule is not valid ({r.error}). Edit it to fix it, or delete the routine.</span>}</div><div className="routine-controls"><Switch checked={r.enabled} label={r.enabled ? 'Enabled' : 'Paused'} onChange={(e, v) => toggleRoutine(r, v.checked)}/><Button appearance="outline" onClick={() => setRoutineDialog({ routine: r })}>Edit</Button><Button appearance="outline" onClick={() => deleteRoutine(r)}>Delete</Button><Button appearance="primary" icon={<Play24Regular/>} disabled={!online || routineBusy === r.id} onClick={() => runRoutine(r)}>Run now</Button></div></article>)}</div><div className="section-heading"><h2>Run history</h2></div>{sessions.length ? <div className="list-panel">{sortByTime(sessions).reverse().slice(0, 20).map(s => <div className="resource-row od-row" key={s.id}><span className="resource-icon"><Document24Regular/></span><div className="od-field od-fill"><strong>{short(s.task, 90)}</strong><span>{bots.find(b => b.id === s.bot_id)?.name || s.bot_id} · {s.created_at?.replace('T', ' ').slice(0, 16)} · {s.steps} steps</span></div><Badge appearance="tint" color={sessionBadge(s, stateColor(s.state)).color}>{sessionBadge(s, stateColor(s.state)).label}</Badge><Button appearance="subtle" onClick={() => openBot(s.bot_id)}>View</Button></div>)}</div> : <Empty title="A fresh start" text="Run a task or routine to see its history here."/>}</>}
          {page === 'Approvals' && <><PageHeading title="The final say is yours." description="Review what your bots want to do before the next step happens."/><div className="inline-note"><ShieldCheckmark24Regular/><span>A bot pauses on a send, publish, or payment tool call, and on a shell command that may write outside the folders it may use, until you decide. Every decision is in the ledger.</span></div>{!approvals.length ? <Empty title="You're all caught up" text="Ask a bot to send or publish something to see the approval flow." action={bots[0] ? `Open ${bots[0].name}` : undefined} onClick={() => { openBot(bots[0].id); setComposer('Draft and send a weekly team update'); }}/> : <div className="list-panel">{approvals.map(a => <article className="resource-row od-row-top" key={a.id}><span className="resource-icon"><ShieldCheckmark24Regular/></span><div className="od-field od-fill"><Badge appearance="tint" color={a.state === 'pending' ? 'warning' : a.state === 'approved' ? 'success' : 'subtle'}>{a.state === 'pending' ? 'Needs your review' : a.state}</Badge><h3>{a.title}</h3><p>{a.detail}</p><span className="quiet-label">{a.tool ? `tool ${a.tool}` : ''}{a.rule ? ` · rule ${a.rule}` : ''} · {bots.find(b => b.id === a.bot_id)?.name || a.bot_id}</span><Button appearance="subtle" onClick={() => openBot(a.bot_id)}>View session <ArrowRight24Regular/></Button></div>{a.state === 'pending' && <div className="approval-actions"><Button appearance="outline" disabled={deciding} onClick={() => decide(a, false)}>Reject</Button><Button appearance="primary" disabled={deciding} onClick={() => decide(a, true)}>Approve</Button></div>}</article>)}</div>}</>}
          {page === 'Settings' && !settingsTab && <><PageHeading title="Your workspace, your way." description="Pick what you want to change, or search for a setting by its words."/><SettingsHome query={settingsQuery} setQuery={setSettingsQuery} extra={settingsExtra} onOpen={openSettings} badges={{ skills: tunerPending }}/></>}
          {page === 'Settings' && !!settingsTab && <><button type="button" className="text-link settings-back" onClick={() => openSettings('')}><ArrowLeft24Regular/>Settings</button><section className="page-heading od-row-top"><div className="od-fill"><h1 id="settings-panel-title" tabIndex={-1}>{settingsPanel?.name}</h1><p>{settingsPanel?.description}</p></div></section><div className={settingsTab === 'skills' || settingsTab === 'mcps' || settingsTab === 'ledger' ? 'settings-lists' : 'settings-panel'} role="region" aria-label={settingsPanel?.name}>
            {settingsTab === 'models' && <ModelsPage tab={modelsTab} onTab={setModelsTab}
              providers={<ModelProvidersTab ctx={settingsCtx} providers={providers} kinds={providerKinds} presets={providerPresets} reload={() => Promise.all([refreshModels(), refreshTools(), refreshHealth()])}/>}
              jobs={<>
                <JobModels ctx={settingsCtx} providers={providers} roles={modelRoles} onSaved={r => { setModelRoles(r); refreshHealth(); refreshModels(); }} openProviders={openProviders} openContext={() => setSummaryContextOpen(true)} retired={retired} onDismissRetired={dismissRetired}/>
                {toolSettings === null ? <div className="resource-row"><p>{online ? 'Loading the harness tools…' : 'The harness is offline.'}</p></div>
                  : toolSettings.map(t => <ToolCard key={t.id} api={api} online={online} providers={providers} t={t} form={toolForms[t.id] || toolForm(t)}
                    setForm={f => setToolForms(x => ({ ...x, [t.id]: f }))} save={(patch, done) => saveTool(t.id, patch, done)}
                    onLocalStatus={st => { toolSeq.current += 1; setToolSettings(ts => (ts || []).map(x => (x.id === t.id ? st : x))); }}
                    openProviders={openProviders} notify={setNotice}/>)}
                <div className="resource-row"><p className="field-hint">Dreaming picks its model under <button type="button" className="text-link" onClick={() => openSettings('memory', anchorId('memory', 'Dreaming'))}>Memory &gt; Dreaming</button>. A bot can also run on a model of its own, set on the <button type="button" className="text-link" onClick={() => navigate('Bots')}>Bots page</button> (Edit bot).</p></div>
              </>}/>}
            {settingsTab === 'mcps' && <><p className="field-hint">Toolkits built into the harness, like image generation and reading aloud, are on <button type="button" className="text-link" onClick={() => openSettings('models')}>Models</button>.</p><Search query={query} setQuery={setQuery} label="Search MCP servers"/>
            <div className="list-panel">{Object.entries(mcps).map(([name, m]) => ({ name, ...m })).filter(matches).map(m => <article className="resource-row od-row-top" key={m.name} id={anchorId('mcps', m.name)}><span className="resource-icon"><PlugConnected24Regular/></span><div className="od-field od-fill"><h3>{m.name} <Badge appearance="tint" size="small" color={m.state === 'connected' ? 'success' : m.state === 'failed' ? 'danger' : m.state === 'needs_install' ? 'warning' : 'subtle'}>{m.state}</Badge></h3><p>{m.use || 'No description.'}</p><span className="quiet-label">{m.transport} · {m.target}</span>{m.error && <p className="field-hint">{m.error}</p>}<McpDeps server={m} ctx={settingsCtx} onSaved={setMcps}/><McpKeys server={m} ctx={settingsCtx} onSaved={setMcps}/><details><summary>{m.tools.length} {m.tools.length === 1 ? 'tool' : 'tools'}</summary><dl className="full-text">{m.tools.map(t => <div key={t}><dt>{m.name}.{t}</dt></div>)}</dl></details></div></article>)}</div>{!Object.keys(mcps).length && <Empty title={online ? 'No MCP servers configured' : 'Harness offline'} text={online ? 'Add one to mcp.json at the repo root and restart the harness.' : 'MCP servers are listed by the harness.'}/>}
          </>}
            {settingsTab === 'skills' && <SkillsPage tab={skillsTab} onTab={setSkillsTab} pending={tunerPending} ctx={settingsCtx} bots={bots}
              onDiscovered={setDiscoveredSkills} onChanged={refreshSkillLists} onDecided={refreshTuner} openDreaming={() => openSettings('memory', anchorId('memory', 'Dreaming'))}
              main={<><Search query={query} setQuery={setQuery} label="Search skills"/>
            {fits.filter(f => f.state === 'pending').length > 0 && <><div className="section-heading"><h2>Fit suggestions</h2></div><div className="list-panel">{fits.filter(f => f.state === 'pending').map(f => <article className="resource-row od-row-top" key={f.id}><span className="resource-icon"><Sparkle24Regular/></span><div className="od-field od-fill"><h3>{f.skill}</h3><p>{f.bot_ids.length ? `Suggested: ${f.bot_ids.map(id => `${bots.find(b => b.id === id)?.name || id} (${Number(f.role_scores?.[id] ?? 0).toFixed(2)})`).join(', ')}` : 'No bot scored high enough. Choose one yourself.'}</p></div><div className="approval-actions"><Button appearance="primary" onClick={() => { setFitChoice(c => ({ ...c, [f.id]: (c[f.id] ?? f.bot_ids[0]) || '' })); setActiveFitId(f.id); }}>Review</Button></div></article>)}</div></>}
            <div className="list-panel">{skills.filter(s => s.kind !== 'mcp').filter(matches).map(s => <article className="resource-row od-row-top" key={s.ref} id={anchorId('skills', s.ref)}><span className="resource-icon"><Sparkle24Regular/></span><div className="od-field od-fill"><h3>{s.name} <Badge appearance="outline" size="small">{s.kind}</Badge></h3><p>{s.use}</p><p className="quiet-label">Bots with this skill: {bots.filter(b => b.skills.includes(s.ref)).map(b => b.name).join(', ') || 'no bot yet'}</p><details><summary>Frontmatter</summary><dl className="full-text"><div><dt>ref</dt><dd>{s.ref}</dd></div>{s.inputs?.length > 0 && <div><dt>inputs</dt><dd>{s.inputs.map(i => typeof i === 'string' ? i : Object.entries(i).map(([k, v]) => `${k}: ${v}`).join('; ')).join(', ')}</dd></div>}{s.needs?.length > 0 && <div><dt>needs</dt><dd>{s.needs.join(', ')}</dd></div>}{s.limits?.length > 0 && <div><dt>limits</dt><dd>{s.limits.join(', ')}</dd></div>}{s.band_width != null && <div><dt>band width</dt><dd>{s.band_width}</dd></div>}</dl></details></div><Button appearance="outline" disabled={!harness.settings?.scorer || !bots.length} onClick={() => suggestFit(s)}>Suggest a fit</Button>{discoveredSkills.includes(s.ref) && <Button appearance="outline" disabled={!online} onClick={() => removeDiscovered(s)}>Remove</Button>}</article>)}</div>{!skills.filter(s => s.kind !== 'mcp').filter(matches).length && <Empty title={online ? 'No skills found' : 'Harness offline'} text={online ? 'Teach a task from the Bots page to draft a skill, or add one under the skills directory.' : 'Skills come from the harness catalog.'}/>}
            </>}/>}
            {settingsTab === 'programs' && <ProgramsPage ctx={settingsCtx}/>}
            {settingsTab === 'folders' && <AllowedFoldersTab ctx={settingsCtx}/>}
            {settingsTab === 'calendar' && <CalendarSettings api={api} online={online} notify={setNotice}/>}
            {settingsTab === 'tracing' && <TracingSettingsTab ctx={settingsCtx}/>}
            {settingsTab === 'ledger' && <><p className="field-hint">Secrets are redacted before they are written.</p><div className="od-row"><Field label="Kind"><select value={ledgerKind} onChange={e => setLedgerKind(e.target.value)}><option value="">All kinds</option>{['session', 'turn', 'tool_call', 'decider_score', 'promotion', 'pause', 'resume', 'approval_request', 'approval_decision', 'error', 'compaction', 'scope_change', 'supervisor', 'room', 'room_post', 'room_turn', 'handoff', 'helper', 'recording', 'memory', 'ingest', 'learn', 'delegate', 'settings'].map(k => <option key={k} value={k}>{k}</option>)}</select></Field><div className="od-fill"/><Button appearance="outline" onClick={() => guard(async () => setLedger(await api.ledger({ n: 100, kind: ledgerKind || undefined })))}>Refresh</Button></div>{!ledger.length ? <Empty title="Nothing recorded yet" text={online ? 'Run a task and the ledger fills in.' : 'The ledger lives in the harness.'}/> : <div className="activity-list">{[...ledger].reverse().map(e => <div className="activity-row od-row-top" key={e.id}><span className={`activity-symbol ${e.kind === 'error' ? 'approval' : 'ready'}`}><Checkmark24Regular/></span><div className="od-field od-fill"><strong>{e.kind}{e.data?.event ? ` · ${e.data.event}` : ''}{e.data?.tool ? ` · ${e.data.tool}` : ''}{e.data?.action ? ` · ${e.data.action}` : ''}</strong><span>{short(e.data, 200)}</span><span className="quiet-label">{bots.find(b => b.id === e.bot_id)?.name || e.bot_id || 'harness'}{e.session_id ? ` · session ${e.session_id}` : ''}{e.redacted?.length ? ` · ${e.redacted.length} redacted` : ''}</span></div><span className="activity-time">{e.ts?.replace('T', ' ').slice(5, 19)}</span></div>)}</div>}</>}
            {settingsTab === 'memory' && <>{profile ? <form className="resource-row editor-form" onSubmit={saveOwner}><h3 id={anchorId('memory', 'About you')}>About you</h3><Field label="Your name" required><Input required value={ownerForm.name} onChange={(e, d) => setOwnerForm(f => ({ ...f, name: d.value }))}/></Field><Field label="Also called" hint="Nicknames, separated by commas"><Input value={ownerForm.also} onChange={(e, d) => setOwnerForm(f => ({ ...f, also: d.value }))}/></Field><Button appearance="primary" type="submit">Save name</Button></form> : <div className="resource-row"><h3 id={anchorId('memory', 'About you')}>About you</h3><p>Your name and nicknames are kept in the memory store, which this harness is not running.</p></div>}<div className="resource-row"><div className="od-field"><h3 id={anchorId('memory', 'Learn from your files')}>Learn from your files</h3><p>{LEARN_FROM_FILES}</p><p className="field-hint">{LEARN_FROM_FILES_HOW}</p></div><div className="od-row import-actions">{!canPick && <Input className="dir-field" value={dirField} onChange={(e, v) => setDirField(v.value)} placeholder="Folder or file path to import" aria-label="Folder or file path to import"/>}<Button appearance="outline" icon={<Document24Regular/>} disabled={!online || !bound || importJob?.state === 'running' || importJob?.state === 'stopping'} onClick={pickFile}>Import a file</Button><Button appearance="outline" icon={<Folder24Regular/>} disabled={!online || !bound || importJob?.state === 'running' || importJob?.state === 'stopping'} onClick={pickFolder}>Import a folder</Button></div>{online && !bound && <p className="field-hint">Bind a provider first: reading a file uses your chat model.</p>}{importJob && <div className="import-progress od-row" role="status"><Badge appearance="tint" color={importJob.state === 'running' ? 'brand' : importJob.state === 'done' ? 'success' : 'warning'} size="small">{importJob.state === 'running' ? 'importing' : importJob.state === 'stopping' ? 'stopping…' : importJob.state}</Badge><span>{importJob.state === 'running' ? `${importJob.done} / ${importJob.total} · ${importJob.current ? importJob.current.slice(importJob.dir.length + 1) : 'starting'}` : importJob.state === 'stopping' ? `Stopping… ${importJob.done} / ${importJob.total} done. A file already being saved finishes first.` : `${importJob.state === 'stopped' ? 'Stopped. ' : ''}Imported ${importJob.imported} ${importJob.imported === 1 ? 'file' : 'files'}, ${importJob.unchanged} unchanged, ${importJob.refused} refused.`}</span>{importJob.state === 'running' || importJob.state === 'stopping' ? <Button appearance="subtle" icon={<Stop24Regular/>} disabled={importJob.state === 'stopping'} onClick={stopImport}>{importJob.state === 'stopping' ? 'Stopping…' : 'Stop import'}</Button> : <Button appearance="subtle" icon={<People24Regular/>} onClick={() => navigate('Knowledge')}>Open Knowledge</Button>}</div>}</div>{profile && <div className="resource-row od-row"><div className="od-field od-fill"><h3 id={anchorId('memory', 'Rebuild memory')}>Rebuild memory</h3><p>Re-learn everything shared under the current knowledge model: people, organizations, and how they relate. Your facts and each bot's private memory stay.</p>{!profile.owner && <p className="field-hint">Add your name above first: the rebuild re-learns your people under it.</p>}</div><Button appearance="outline" disabled={!online || !bound || !profile.owner} onClick={previewRebuild}>Rebuild memory…</Button></div>}<DreamSection ctx={settingsCtx} providers={providers} roles={modelRoles} onSaved={r => { setModelRoles(r); refreshHealth(); refreshModels(); }} openProviders={openProviders}/></>}
            {settingsTab === 'notifications' && <NotificationsPage tab={notificationsTab} onTab={setNotificationsTab}
              briefing={<BriefingsSection api={api} online={online} notify={setNotice} openSettings={(panel, title) => openSettings(panel, title ? anchorId(panel, title) : '')}/>}
              digest={<MorningSettings api={api} online={online} notify={setNotice}/>}
              texts={<TextReminders api={api} online={online} notify={setNotice} openSettings={openSettings}/>}/>}
            {settingsTab === 'phone' && <PhoneSettings api={api} online={online} notify={setNotice}/>}
            {settingsTab === 'apps' && <><MailSettings api={api} online={online} notify={setNotice} onChange={refreshMail}/><TelnyxSettings api={api} online={online} notify={setNotice} openSettings={openSettings}/></>}
            {settingsTab === 'speakers' && <><SonosSettings api={api} online={online} notify={setNotice} onChange={refreshSonos}/><WifiSpeakers api={api} online={online} notify={setNotice}/></>}
            {settingsTab === 'about' && <><div className="resource-row od-row"><div className="od-field od-fill"><h3 id={anchorId('about', 'Harness')}>Harness</h3><p>{api.baseUrl} · {statusLabel}{harness.settings ? ` · scorer ${harness.settings.scorer || 'none'} · memory ${harness.settings.memory || '?'}` : ''}</p></div><Badge appearance="outline" color={online ? 'success' : 'danger'}>{online ? 'Online' : 'Offline'}</Badge></div><VersionSection/><div className="resource-row"><h3 id={anchorId('about', 'What this app does')}>What this app does</h3><p>Bots, skills, approvals, rooms, memory, and the ledger come from the zen-agents harness on localhost. Bot colours stay in this browser or Electron profile. Routines are scheduled by the harness.</p></div><div className="resource-row"><h3 id={anchorId('about', 'Open source')}>Open source</h3><p>Authored source is MIT licensed. See README.md for setup, source locations, and dependency licenses.</p></div></>}</div></>}
        </MediaProvider></main>
      </div>
    </div>
    <Dialog open={!!modal} onOpenChange={(e, v) => { if (!v.open) setModal(null); }}><DialogSurface className="edit-dialog"><DialogBody><DialogTitle action={<Button appearance="subtle" icon={<Dismiss24Regular/>} aria-label="Close dialog" onClick={() => setModal(null)}/>}>{modal === 'teach' ? 'Teach a task' : modal === 'room' ? 'Start a room' : `${form.id ? 'Edit' : 'Create'} a bot`}</DialogTitle><DialogContent><form id="editor-form" onSubmit={saveForm} className="editor-form">{Object.values(errors).some(Boolean) && <div role="alert" className="form-error">Complete the highlighted fields below.</div>}<Field label="Name" required validationMessage={errors.name}><Input autoFocus maxLength={64} value={form.name || ''} onChange={(e, v) => setForm(f => ({ ...f, name: v.value }))} onBlur={() => checkField('name', form.name)}/></Field>{modal === 'bot' && <><Field label="Role" required validationMessage={errors.role}><Input value={form.role || ''} onChange={(e, v) => setForm(f => ({ ...f, role: v.value }))} onBlur={() => checkField('role', form.role)} placeholder="One line on what this bot is for"/></Field><Field label="Instructions"><Textarea rows={5} resize="vertical" value={form.instructions || ''} onChange={(e, v) => setForm(f => ({ ...f, instructions: v.value }))}/></Field><Field label="Bot color"><select value={form.color || 'blue'} onChange={e => setForm(f => ({ ...f, color: e.target.value }))}><option value="blue">Blue</option><option value="green">Green</option><option value="violet">Violet</option></select></Field><Field label="Model" hint="The text model this bot's tasks run on. Enable more under Settings > Models > Providers."><select aria-label="Model" value={form.model || ''} onChange={e => setForm(f => ({ ...f, model: e.target.value }))}><option value="">{defaultModelLabel(providers, modelRoles)}</option>{form.model && !enabledByKind(providers, 'text').some(g => g.models.some(m => choiceKey(g.provider, m.id) === form.model)) && <option value={form.model}>{parseChoice(form.model).model} (not enabled)</option>}{enabledByKind(providers, 'text').map(g => <optgroup key={g.provider} label={g.name}>{g.models.map(m => <option key={m.id} value={choiceKey(g.provider, m.id)}>{modelLabel(m)}</option>)}</optgroup>)}</select></Field></>}{modal === 'teach' && <><Field label="When to use this skill" required validationMessage={errors.use}><Textarea rows={3} resize="vertical" value={form.use || ''} onChange={(e, v) => setForm(f => ({ ...f, use: v.value }))} onBlur={() => checkField('use', form.use)} placeholder="One or two sentences the decider will score against"/></Field><p className="field-hint">The harness opens a driven browser. Work through the task once; each step is recorded by intent, passwords become handles, and the draft lands in the skills directory for review.</p></>}{modal === 'room' && <><Field label="Members"><div className="od-stack">{bots.map(b => <label key={b.id} className="od-row"><input type="checkbox" checked={(form.members || []).includes(b.id)} onChange={e => setForm(f => ({ ...f, members: e.target.checked ? [...(f.members || []), b.id] : (f.members || []).filter(m => m !== b.id) }))}/> {b.name}</label>)}</div></Field><p className="field-hint">Two to six bots. Posts are text only; each answer runs in that bot’s own session.</p></>}</form></DialogContent><DialogActions><Button appearance="secondary" onClick={() => setModal(null)}>Cancel</Button><Button appearance="primary" type="submit" form="editor-form">{modal === 'teach' ? 'Start recording' : modal === 'room' ? 'Create room' : `Save ${modal}`}</Button></DialogActions></DialogBody></DialogSurface></Dialog>
    {summaryContextOpen && <SummaryContextDialog api={api} onClose={() => setSummaryContextOpen(false)}/>}
    <ApprovalDialog key={asking?.id || 'none'} approval={asking} bot={asking ? botLabel(asking, bots) : ''} count={countLine(approvals, deferred)} busy={deciding} onDecide={decide} onLater={a => setDeferred(d => d.includes(a.id) ? d : [...d, a.id])}/>
    {routineDialog && <RoutineDialog routine={routineDialog.routine || null} draft={routineDialog.draft || null} bots={bots} skills={skills} onSave={saveRoutine} onClose={() => setRoutineDialog(null)}/>}
    <Dialog open={!!rebuildPrompt} onOpenChange={(e, v) => { if (!v.open) setRebuildPrompt(null); }}><DialogSurface className="edit-dialog"><DialogBody><DialogTitle>Rebuild memory</DialogTitle><DialogContent><p>{rebuildPrompt ? rebuildSummary(rebuildPrompt) : ''}</p></DialogContent><DialogActions><Button appearance="outline" onClick={() => setRebuildPrompt(null)}>Cancel</Button><Button appearance="primary" disabled={!rebuildPrompt?.facts} onClick={confirmRebuild}>Rebuild</Button></DialogActions></DialogBody></DialogSurface></Dialog>
    <Dialog open={!!scanPrompt} onOpenChange={(e, v) => { if (!v.open) setScanPrompt(null); }}><DialogSurface className="edit-dialog"><DialogBody><DialogTitle>Import a folder</DialogTitle><DialogContent><p>{scanPrompt ? scanSummary(scanPrompt) : ''}</p>{scanPrompt?.files > 0 && scanPrompt.extraction_calls != null && <p className="field-hint">{extractionEstimate(scanPrompt)}</p>}{scanPrompt?.by_suffix && <p className="field-hint">{Object.entries(scanPrompt.by_suffix).map(([k, n]) => `${n} ${k}`).join(' · ')}</p>}</DialogContent><DialogActions><Button appearance="outline" onClick={() => setScanPrompt(null)}>Cancel</Button><Button appearance="primary" disabled={!scanPrompt?.files} onClick={confirmImport}>Import</Button></DialogActions></DialogBody></DialogSurface></Dialog>
    <Dialog open={!!activeFit} onOpenChange={(e, v) => { if (!v.open) setActiveFitId(null); }}><DialogSurface className="edit-dialog"><DialogBody><DialogTitle action={<Button appearance="subtle" icon={<Dismiss24Regular/>} aria-label="Close dialog" onClick={() => setActiveFitId(null)}/>}>{activeFit ? (skills.find(s => s.ref === activeFit.skill)?.name || activeFit.skill) : 'Fit suggestion'}</DialogTitle>{activeFit && <><DialogContent><div className="od-stack"><p>{activeFit.bot_ids?.length ? `Suggested: ${activeFit.bot_ids.map(id => `${bots.find(b => b.id === id)?.name || id} (${Number(activeFit.role_scores?.[id] ?? 0).toFixed(2)})`).join(', ')}` : 'No bot scored high enough. Choose one yourself.'}</p><Field label="Attach to"><select value={fitChoice[activeFit.id] ?? (activeFit.bot_ids[0] || bots[0]?.id || '')} onChange={e => setFitChoice(c => ({ ...c, [activeFit.id]: e.target.value }))}>{bots.map(b => <option key={b.id} value={b.id}>{b.name}{activeFit.role_scores?.[b.id] != null ? ` · ${Number(activeFit.role_scores[b.id]).toFixed(2)}` : ''}</option>)}</select></Field></div></DialogContent><DialogActions><Button appearance="outline" onClick={() => settleFit(activeFit, false)}>Deny</Button><Button appearance="primary" onClick={() => settleFit(activeFit, true)}>Confirm</Button></DialogActions></>}</DialogBody></DialogSurface></Dialog>
    {notice && <div className="toast od-row" role="status"><Checkmark24Regular/><span>{notice}</span><Button appearance="subtle" icon={<Dismiss24Regular/>} aria-label="Dismiss notification" onClick={() => setNotice('')}/></div>}
  </FluentProvider>;
}
const FEED_ICONS = { search: Search20Regular, web: Globe20Regular, shell: WindowConsole20Regular, think: BrainCircuit20Regular, reply: ChatSparkle20Regular, tool: Wrench20Regular, start: Play20Regular, done: CheckmarkCircle20Regular, end: Flag20Regular, error: ErrorCircle20Regular, pause: Pause20Regular, approval: ShieldCheckmark20Regular, supervisor: ShieldCheckmark20Regular, compact: ArrowMinimize20Regular, learn: BookOpen20Regular, agent: Code20Regular, memory: Database20Regular };
// The bot's session as it happens: searches, page reads, tool calls, thinking, approvals. Follows the
// newest row while the reader is at the bottom; scrolling up to read an older row stops the follow.
// The files added to the message: name, size, a spinner while it uploads, the refusal's sentence, and a remove button.
// A task paused for going in circles has two ways on. Both are off while either is being asked for.
function HaltButtons({ sessionId, onSent }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function ask(request) {
    setBusy(true); setError('');
    setError(await askThenReload(() => request(sessionId), onSent));
    setBusy(false);
  }
  return <><div className="od-row"><Button appearance="outline" disabledFocusable={busy} onClick={() => ask(api.resumeSession)}>Keep trying</Button><Button appearance="primary" disabledFocusable={busy} onClick={() => ask(api.wrapUpSession)}>Give me your best answer</Button></div>{error && <p className="field-hint" role="status">{error}</p>}</>;
}
function FileChips({ chips, onRemove }) {
  if (!chips.length) return null;
  return <ul className="file-chips" aria-label="Files to send">{chips.map(c => <li key={c.key} className={`file-chip od-row ${c.state}`}>{c.state === 'uploading' && <Spinner size="extra-tiny" aria-label="Uploading"/>}<span className="file-chip-name" title={c.name}>{c.name}</span><span className="file-chip-size">{sizeLabel(c.size)}</span>{c.state === 'refused' && <span className="file-chip-error" role="alert">{c.error}</span>}<Button appearance="subtle" size="small" icon={<Dismiss16Regular/>} aria-label={`Remove ${c.name}`} title="Remove" onClick={() => onRemove(c)}/></li>)}</ul>;
}
function ActivityFeed({ rows, live, task }) {
  const box = useRef(null);
  const pinned = useRef(true);
  useEffect(() => { if (pinned.current && box.current) box.current.scrollTop = box.current.scrollHeight; }, [rows.length, rows.at(-1)?.status]);
  const onScroll = () => { const b = box.current; if (b) pinned.current = b.scrollHeight - b.scrollTop - b.clientHeight < 48; };
  if (!rows.length) return <div className="feed-empty">{live ? <><Spinner size="tiny"/><span>Starting…</span></> : <p>{task ? 'No activity recorded for this task.' : 'Nothing yet. Send a task and every search, page read and tool call shows up here as it happens.'}</p>}</div>;
  return <ol className="feed" ref={box} onScroll={onScroll} aria-live="polite" aria-label="Task activity">{rows.map(r => {
    const Icon = FEED_ICONS[r.icon] || Wrench20Regular;
    const args = r.arguments && Object.keys(r.arguments).length ? JSON.stringify(r.arguments, null, 2) : '';
    const more = args || r.output || r.error || (r.full && r.full.length > (r.detail || '').length);
    return <li className={`feed-row ${r.status}`} key={r.id}>
      <span className="feed-icon">{r.status === 'running' ? <Spinner size="extra-tiny"/> : <Icon/>}</span>
      <div className="feed-body">
        <div className="feed-title"><strong>{r.title}</strong>{r.status === 'running' && <span className="feed-running">running</span>}{r.status === 'waiting' && <span className="feed-waiting">waiting</span>}<span className="feed-time">{r.time}</span></div>
        {r.detail && <div className="feed-detail">{r.detail}</div>}
        {r.error && <div className="feed-error">{r.error}</div>}
        {r.meta && <div className="feed-meta">{r.meta}</div>}
        {more && <details className="feed-more"><summary>{r.output ? 'Result' : 'Details'}</summary>{r.full && r.full.length > (r.detail || '').length && <pre>{r.full}</pre>}{args && <><div className="feed-label">Arguments</div><pre>{args}</pre></>}{r.output && <><div className="feed-label">Output</div><pre>{r.output}</pre></>}</details>}
      </div>
    </li>;
  })}</ol>;
}
function PageHeading({ title, description, action, onAction, actionIcon = <Add24Regular/>, actionAppearance = 'primary' }) { return <section className="page-heading od-row-top"><div className="od-fill"><div className="eyebrow">YOUR OPENZENBOT WORKSPACE</div><h1>{title}</h1><p>{description}</p></div>{action && <Button appearance={actionAppearance} icon={actionIcon} onClick={onAction}>{action}</Button>}</section>; }
function Search({ query, setQuery, label }) { return <div className="search-field"><Field label={label}><Input contentBefore={<Search24Regular/>} value={query} onChange={(e, v) => setQuery(v.value)} placeholder="Search by name…"/></Field></div>; }
startTelemetry({ harness: harnessUrl() });
createRoot(document.getElementById('root')).render(<App/>);
