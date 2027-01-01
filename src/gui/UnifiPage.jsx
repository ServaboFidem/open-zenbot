import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Badge, Button, Spinner, Tab, TabList } from '@fluentui/react-components';
import {
  ArrowClockwise24Regular,
  Chat24Regular,
  Checkmark24Regular,
  Open24Regular,
} from '@fluentui/react-icons';
import {
  DEVICE_FILTER_MIN,
  UNIFI_LIVE_POLL_MS,
  activeDeviceFilter,
  buildStepChartPaths,
  channelLabel,
  deviceKindLabel,
  errorLine,
  fleetUpdateStatus,
  formatAlertTime,
  formatBitrate,
  formatBytes,
  formatUptime,
  liveState,
  protectCameraUrl,
  scheduleSerialPoll,
  totalTraffic,
  updateStatus,
  watcherLabel,
} from './unifi.js';
import './unifi.css';

function GatewayGraphic() {
  return (
    <svg viewBox="0 0 64 20" width="58" height="18" aria-hidden="true">
      <rect x="1" y="3" width="62" height="14" rx="2" fill="#d8dee9" stroke="#9aa4b2" strokeWidth="1" />
      <rect x="4" y="6" width="8" height="8" rx="1" fill="#232833" />
      <rect x="16" y="8" width="18" height="4" rx="1" fill="#aeb7c4" />
      <circle cx="40" cy="8" r="1.3" fill="#232833" />
      <circle cx="44" cy="8" r="1.3" fill="#232833" />
      <circle cx="48" cy="8" r="1.3" fill="#232833" />
      <circle cx="52" cy="8" r="1.3" fill="#232833" />
      <circle cx="40" cy="12" r="1.3" fill="#232833" />
      <circle cx="44" cy="12" r="1.3" fill="#232833" />
      <circle cx="48" cy="12" r="1.3" fill="#232833" />
      <circle cx="52" cy="12" r="1.3" fill="#232833" />
      <circle cx="58" cy="10" r="1.6" fill="#38bdf8" />
    </svg>
  );
}

function TopoIcon({ kind }) {
  if (kind === 'gateway') {
    return (
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <rect x="2" y="6" width="16" height="8" rx="2" />
        <line x1="5" y1="10" x2="9" y2="10" />
        <circle cx="14.5" cy="10" r="1" fill="currentColor" />
      </svg>
    );
  }
  if (kind === 'switch') {
    return (
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <rect x="3" y="3" width="14" height="5" rx="1.2" />
        <rect x="3" y="12" width="14" height="5" rx="1.2" />
        <line x1="10" y1="8" x2="10" y2="12" />
      </svg>
    );
  }
  if (kind === 'ap') {
    return (
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <circle cx="10" cy="10" r="7" />
        <circle cx="10" cy="10" r="2.2" />
      </svg>
    );
  }
  if (kind === 'camera') {
    return (
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
        <rect x="3" y="5" width="10" height="10" rx="2" />
        <path d="M13 8.5l4-2v7l-4-2" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <rect x="2.5" y="4" width="11" height="8.5" rx="1.5" />
      <line x1="5.5" y1="15.5" x2="10.5" y2="15.5" />
      <rect x="14.5" y="7" width="3.5" height="8.5" rx="0.8" />
    </svg>
  );
}

function GlobeIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <circle cx="10" cy="10" r="7.5" />
      <ellipse cx="10" cy="10" rx="3.5" ry="7.5" />
      <line x1="2.5" y1="10" x2="17.5" y2="10" />
    </svg>
  );
}

function monitorColor(label) {
  const low = String(label || '').toLowerCase();
  if (low.includes('microsoft')) return '#38bdf8';
  if (low.includes('google')) return '#facc15';
  if (low.includes('cloudflare')) return '#fb923c';
  return '#4ade80';
}

const CAMERA_THUMB_POLL_MS = 30000;

function CameraThumb({ api, online, camera, refreshKey }) {
  const [src, setSrc] = useState('');
  const [state, setState] = useState('loading'); // loading | ready | error
  const [takenAt, setTakenAt] = useState('');

  useEffect(() => {
    if (!online || !camera?.id || typeof api?.unifi?.cameraSnapshot !== 'function') {
      setState('error');
      return undefined;
    }
    const ac = new AbortController();
    let alive = true;
    let nextUrl = '';
    setState(prev => (prev === 'ready' ? 'ready' : 'loading'));

    api.unifi.cameraSnapshot(camera.id, { signal: ac.signal })
      .then(blob => {
        if (!alive || !blob) {
          if (alive) setState('error');
          return;
        }
        nextUrl = URL.createObjectURL(blob);
        setSrc(prev => {
          if (prev) URL.revokeObjectURL(prev);
          return nextUrl;
        });
        setTakenAt(new Date().toISOString());
        setState('ready');
      })
      .catch(err => {
        if (!alive || err?.name === 'AbortError') return;
        setState('error');
      });

    return () => {
      alive = false;
      ac.abort();
    };
  }, [api, online, camera?.id, refreshKey]);

  useEffect(() => () => {
    if (src) URL.revokeObjectURL(src);
  }, [src]);

  const connected = camera.state === 'connected' || camera.state === 'online';
  // Keep the last picture when a refresh fails or we go offline, but say it is old.
  const stale = Boolean(src) && state !== 'ready';

  return (
    <div className="unifi-cam-thumb">
      {src ? (
        <img src={src} alt={`${camera.name} snapshot${stale ? ' (stale)' : ''}`} />
      ) : (
        <div className="unifi-cam-placeholder">
          <TopoIcon kind="camera" />
          <span>{state === 'loading' ? 'Loading snapshot…' : 'Snapshot unavailable'}</span>
        </div>
      )}
      <div className="unifi-cam-overlay">
        <span className="unifi-cam-pill">
          <span className={`unifi-dev-dot ${connected ? '' : 'offline'}`} aria-hidden="true" />
          {camera.state || 'unknown'}
        </span>
        {camera.is_doorbell && <span className="unifi-cam-pill doorbell">Doorbell</span>}
      </div>
      {stale && <span className="unifi-cam-pill stale">Stale · from {formatAlertTime(takenAt)}</span>}
    </div>
  );
}

export default function UnifiPage({ api, online, status, onRefreshStatus, onAskEngineer, notify }) {
  const [tab, setTab] = useState('network');
  const [eventsData, setEventsData] = useState(null);
  const [busy, setBusy] = useState('');
  // One slot per operation, so one succeeding never hides another's failure.
  const [errors, setErrors] = useState({});
  const [deviceFilter, setDeviceFilter] = useState('all');
  const [thumbTick, setThumbTick] = useState(0);
  const [camTicks, setCamTicks] = useState({});

  const setErrorFor = useCallback((op, message) => {
    setErrors(prev => ((prev[op] || '') === message ? prev : { ...prev, [op]: message }));
  }, []);

  const loadEvents = useCallback(async () => {
    if (!online) return;
    try {
      setEventsData(await api.unifi.events({ limit: 50 }));
      setErrorFor('alerts', '');
    } catch (e) {
      setErrorFor('alerts', errorLine(e));
    }
  }, [api, online, setErrorFor]);

  const pullSnapshot = useCallback(async ({ silent = false } = {}) => {
    if (!online || !status?.active) return;
    if (!silent) setBusy('refresh');
    try {
      await api.unifi.refresh();
      setErrorFor('refresh', '');
      await Promise.all([onRefreshStatus?.(), loadEvents()]);
      if (!silent) {
        setThumbTick(t => t + 1);
        notify?.('UniFi telemetry refreshed');
      }
    } catch (e) {
      setErrorFor('refresh', errorLine(e));
    } finally {
      if (!silent) setBusy('');
    }
  }, [api, online, status?.active, onRefreshStatus, loadEvents, notify, setErrorFor]);

  useEffect(() => { loadEvents(); }, [loadEvents]);

  // Auto-load live telemetry when opening the UniFi page, then keep it gently updated.
  useEffect(() => {
    if (!online || !status?.active) return undefined;
    if (!status?.snapshot) {
      pullSnapshot({ silent: true });
    }
    return scheduleSerialPoll(() => pullSnapshot({ silent: true }), UNIFI_LIVE_POLL_MS);
  }, [online, status?.active]); // eslint-disable-line react-hooks/exhaustive-deps

  // Gently refresh camera thumbnails while the Cameras & doorbells tab is open.
  useEffect(() => {
    if (!online || !status?.active || tab !== 'cameras') return undefined;
    return scheduleSerialPoll(() => { setThumbTick(t => t + 1); }, CAMERA_THUMB_POLL_MS);
  }, [online, status?.active, tab]);

  async function markRead(id) {
    try {
      await api.unifi.markRead(id);
      setErrorFor('dismiss', '');
      await Promise.all([onRefreshStatus?.(), loadEvents()]);
    } catch (e) {
      setErrorFor('dismiss', errorLine(e));
    }
  }

  async function markAllRead() {
    try {
      await api.unifi.markAllRead();
      setErrorFor('dismiss', '');
      await Promise.all([onRefreshStatus?.(), loadEvents()]);
      notify?.('All UniFi alerts marked read');
    } catch (e) {
      setErrorFor('dismiss', errorLine(e));
    }
  }

  const snap = status?.snapshot || null;
  const consoleInfo = snap?.console || null;
  const topo = snap?.topology || null;
  const wan = snap?.wan || null;
  const devices = snap?.devices || [];
  const cameras = status?.cameras || snap?.cameras || [];
  const events = eventsData?.events || [];
  const unread = eventsData?.unread ?? status?.unread_alerts ?? 0;
  const history = status?.throughput_history || [];

  const chart = useMemo(() => buildStepChartPaths(history, 320, 76), [history]);

  const shownFilter = activeDeviceFilter(devices, deviceFilter);
  const filteredDevices = useMemo(() => {
    if (shownFilter === 'all') return devices;
    return devices.filter(d => d.kind === shownFilter);
  }, [devices, shownFilter]);

  const totalBytes = totalTraffic(wan);
  const live = liveState({ online, snap, failed: Boolean(errors.refresh) });
  const networkUpdate = updateStatus(consoleInfo?.network_up_to_date);
  const osUpdate = updateStatus(consoleInfo?.os_up_to_date);
  const deviceUpdate = fleetUpdateStatus(snap);

  const consoleName = consoleInfo?.name || snap?.site_name || status?.host || 'UniFi Console';
  const gatewayIp = consoleInfo?.gateway_ip || status?.host || '—';
  const wiredCount = topo?.clients_wired ?? 0;
  const wifiCount = topo?.clients_wireless ?? 0;
  const knownSplit = wiredCount + wifiCount;
  const wiredPct = knownSplit > 0 ? Math.round((wiredCount / knownSplit) * 100) : 0;

  const monitors = wan?.monitors?.length
    ? wan.monitors
    : (wan?.latency_ms !== null && wan?.latency_ms !== undefined
      ? [{ label: 'WAN', latency_ms: wan.latency_ms }]
      : []);

  return (
    <>
      <section className="page-heading od-row-top">
        <div className="od-fill">
          <div className="eyebrow">READ-ONLY NETWORK &amp; PROTECT</div>
          <h1>UniFi</h1>
          <p>Live local console overview, network devices, Protect cameras, and doorbell alert history.</p>
        </div>
        <div className="od-row">
          <Button
            appearance="outline"
            icon={<ArrowClockwise24Regular />}
            disabled={!online || busy !== ''}
            onClick={() => pullSnapshot({ silent: false })}
          >
            {busy === 'refresh' ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button appearance="primary" icon={<Chat24Regular />} onClick={onAskEngineer}>
            Chat with NetworkEngineer
          </Button>
        </div>
      </section>

      <div className="od-row unifi-status-bar" role="status">
        <Badge appearance="tint" color={status?.watcher_state === 'watching' ? 'success' : 'subtle'}>
          Doorbell watcher: {watcherLabel(status)}
        </Badge>
        {status?.default_site && <Badge appearance="outline">Site: {status.default_site}</Badge>}
        {snap && (
          <Badge appearance="tint" color={snap.devices_offline > 0 ? 'warning' : 'success'}>
            {snap.devices_online} / {snap.devices_total} devices online
          </Badge>
        )}
        {unread > 0 && <Badge appearance="tint" color="warning">{unread} unread</Badge>}
      </div>

      {errors.refresh && <p className="form-error" role="alert">Live telemetry did not refresh: {errors.refresh}</p>}
      {errors.alerts && <p className="form-error" role="alert">Alerts did not load: {errors.alerts}</p>}
      {errors.dismiss && <p className="form-error" role="alert">Alerts were not marked read: {errors.dismiss}</p>}

      <TabList
        selectedValue={tab}
        className="skills-tabs"
        aria-label="UniFi sections"
        onTabSelect={(_, d) => setTab(String(d.value))}
      >
        <Tab value="network">Network</Tab>
        <Tab value="cameras">
          Cameras &amp; doorbells{cameras.length > 0 ? ` (${cameras.length})` : ''}
        </Tab>
        <Tab value="alerts">
          Alerts{unread > 0 ? ` (${unread})` : ''}
        </Tab>
      </TabList>

      {tab === 'network' && (
        <div className="unifi-layout">
          {/* Left: Graphical Console & WAN Overview Card */}
          <aside className="unifi-console" aria-label="UniFi console overview">
            <div className="unifi-console-head">
              <span className="unifi-console-icon"><GatewayGraphic /></span>
              <span className="unifi-console-title" title={consoleName}>{consoleName}</span>
              <span className={`unifi-live-badge ${live === 'Live' || live === 'Connecting' ? '' : 'stale'}`}>
                <span className="unifi-live-dot" aria-hidden="true" />
                {live}
              </span>
            </div>

            <div className="unifi-topo" aria-label="Network topology summary">
              <span className="unifi-topo-node" title="Gateways">
                <TopoIcon kind="gateway" />
                <span>{topo ? topo.gateways : '—'}</span>
              </span>
              <span className="unifi-topo-link" aria-hidden="true" />
              <span className="unifi-topo-node" title="Switches">
                <TopoIcon kind="switch" />
                <span>{topo ? topo.switches : '—'}</span>
              </span>
              <span className="unifi-topo-link dotted" aria-hidden="true" />
              <span className="unifi-topo-node" title="Access points">
                <TopoIcon kind="ap" />
                <span>{topo ? topo.aps : '—'}</span>
              </span>
              <span className="unifi-topo-link dotted" aria-hidden="true" />
              <span className="unifi-topo-node" title="Protect cameras">
                <TopoIcon kind="camera" />
                <span>{topo ? topo.cameras : cameras.length}</span>
              </span>
              <span className="unifi-topo-link dotted" aria-hidden="true" />
              <span className="unifi-topo-node" title="Connected clients">
                <TopoIcon kind="clients" />
                <span>{topo ? topo.clients : '—'}</span>
              </span>
            </div>

            <div className="unifi-kv-list">
              <div className="unifi-kv">
                <span className="unifi-kv-label">Gateway IP</span>
                <span className="unifi-kv-val">{gatewayIp}</span>
              </div>
              <div className="unifi-kv">
                <span className="unifi-kv-label">System Uptime</span>
                <span className="unifi-kv-val">{formatUptime(consoleInfo?.uptime_sec)}</span>
              </div>
              {consoleInfo?.network_version && (
                <div className="unifi-kv">
                  <span className="unifi-kv-label">Network {consoleInfo.network_version}</span>
                  <span className={`unifi-kv-val ${networkUpdate.tone}`}>{networkUpdate.text}</span>
                </div>
              )}
              {consoleInfo?.os_version && (
                <div className="unifi-kv">
                  <span className="unifi-kv-label">UniFi OS {consoleInfo.os_version}</span>
                  <span className={`unifi-kv-val ${osUpdate.tone}`}>{osUpdate.text}</span>
                </div>
              )}
              <div className="unifi-kv">
                <span className="unifi-kv-label">Devices</span>
                <span className={`unifi-kv-val ${deviceUpdate.tone}`}>{deviceUpdate.text}</span>
              </div>
            </div>

            {(consoleInfo?.cpu_pct !== null && consoleInfo?.cpu_pct !== undefined) ||
            (consoleInfo?.memory_pct !== null && consoleInfo?.memory_pct !== undefined) ? (
              <div className="unifi-meters">
                {consoleInfo?.cpu_pct !== null && consoleInfo?.cpu_pct !== undefined && (
                  <div className="unifi-meter">
                    <div className="unifi-meter-head">
                      <span>CPU</span>
                      <strong>{consoleInfo.cpu_pct}%</strong>
                    </div>
                    <div className="unifi-meter-track">
                      <div className="unifi-meter-fill" style={{ width: `${Math.min(100, Math.max(0, consoleInfo.cpu_pct))}%` }} />
                    </div>
                  </div>
                )}
                {consoleInfo?.memory_pct !== null && consoleInfo?.memory_pct !== undefined && (
                  <div className="unifi-meter">
                    <div className="unifi-meter-head">
                      <span>Memory</span>
                      <strong>{consoleInfo.memory_pct}%</strong>
                    </div>
                    <div className="unifi-meter-track">
                      <div className="unifi-meter-fill mem" style={{ width: `${Math.min(100, Math.max(0, consoleInfo.memory_pct))}%` }} />
                    </div>
                  </div>
                )}
              </div>
            ) : null}

            <div className="unifi-divider" />

            <div className="unifi-isp-row">
              <span className="unifi-isp-name" title={wan?.isp_name || 'WAN Uplink'}>
                <GlobeIcon />
                <span>{wan?.isp_name || 'WAN Uplink'}</span>
              </span>
              <span className="unifi-isp-pct">
                {wan?.availability_pct !== null && wan?.availability_pct !== undefined
                  ? `${wan.availability_pct}%`
                  : '—'}
              </span>
            </div>

            <div className="unifi-kv-list">
              {wan?.ipv4 && (
                <div className="unifi-kv">
                  <span className="unifi-kv-label">IPv4 Address</span>
                  <span className="unifi-kv-val">{wan.ipv4}</span>
                </div>
              )}
              {totalBytes !== null && (
                <div className="unifi-kv">
                  <span className="unifi-kv-label">Data Transferred</span>
                  <span className="unifi-kv-val">{formatBytes(totalBytes)}</span>
                </div>
              )}
              <div className="unifi-throughput-row">
                <span className="unifi-kv-label">Throughput</span>
                <span className="unifi-throughput-vals">
                  <span className="unifi-rx" title="Download">↓ {formatBitrate(wan?.rx_bps)}</span>
                  <span className="unifi-tx" title="Upload">↑ {formatBitrate(wan?.tx_bps)}</span>
                </span>
              </div>
            </div>

            <div className="unifi-chart-wrap" aria-label="Live throughput chart">
              {chart.rxLine || chart.txLine ? (
                <svg className="unifi-chart-svg" viewBox="0 0 320 76" preserveAspectRatio="none" role="img" aria-label="Download and upload throughput over time">
                  <defs>
                    <linearGradient id="unifiRxGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.42" />
                      <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.04" />
                    </linearGradient>
                    <linearGradient id="unifiTxGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#a78bfa" stopOpacity="0.35" />
                      <stop offset="100%" stopColor="#a78bfa" stopOpacity="0.04" />
                    </linearGradient>
                  </defs>
                  <path d={chart.rxArea} fill="url(#unifiRxGrad)" />
                  <path d={chart.rxLine} fill="none" stroke="#38bdf8" strokeWidth="1.6" />
                  <path d={chart.txArea} fill="url(#unifiTxGrad)" />
                  <path d={chart.txLine} fill="none" stroke="#a78bfa" strokeWidth="1.4" />
                </svg>
              ) : (
                <div className="unifi-chart-empty">
                  {snap ? 'Throughput telemetry unavailable on this endpoint' : 'Loading live throughput…'}
                </div>
              )}
            </div>

            {monitors.length > 0 && (
              <div className="unifi-monitors" aria-label="WAN latency">
                {monitors.map(m => (
                  <div className="unifi-monitor-pill" key={`${m.label}-${m.target || ''}`} title={m.target || m.label}>
                    <span className="unifi-mon-dot" style={{ background: monitorColor(m.label) }} aria-hidden="true" />
                    <span>{m.label}</span>
                    <strong>{m.latency_ms} ms</strong>
                  </div>
                ))}
              </div>
            )}

            <div className="unifi-card-actions">
              <button
                type="button"
                className="unifi-card-btn"
                disabled={!online || busy !== ''}
                onClick={() => pullSnapshot({ silent: false })}
              >
                {busy === 'refresh' ? 'Refreshing Telemetry…' : 'Refresh Live Telemetry'}
              </button>
              <button
                type="button"
                className="unifi-card-btn"
                onClick={onAskEngineer}
              >
                WiFi &amp; Network Health Check
              </button>
            </div>

            {status?.last_snapshot_at && (
              <div className="unifi-card-foot">
                Updated {formatAlertTime(status.last_snapshot_at)} · auto-refreshes every 15s
              </div>
            )}
          </aside>

          {/* Right: Connected Clients & Network Devices */}
          <div className="unifi-main">
            {snap && knownSplit > 0 && (
              <section className="unifi-clients-card" aria-label="Client breakdown">
                <div className="od-row">
                  <strong className="od-fill">Connected clients</strong>
                  <Badge appearance="outline">{snap.client_count} total</Badge>
                </div>
                <div className="unifi-clients-bar" role="img" aria-label={`${wiredCount} wired, ${wifiCount} wireless`}>
                  <div className="unifi-clients-wired" style={{ width: `${wiredPct}%` }} />
                  <div className="unifi-clients-wifi" style={{ width: `${100 - wiredPct}%` }} />
                </div>
                <div className="unifi-clients-legend">
                  <span><span className="unifi-legend-dot" style={{ background: 'var(--brand)' }} />Wired: <strong>{wiredCount}</strong> ({wiredPct}%)</span>
                  <span><span className="unifi-legend-dot" style={{ background: '#7c3aed' }} />Wireless: <strong>{wifiCount}</strong> ({100 - wiredPct}%)</span>
                </div>
              </section>
            )}

            <section>
              <div className="section-heading od-row">
                <h2>Network devices</h2>
                <span className="section-count">{filteredDevices.length}</span>
              </div>
              {devices.length >= DEVICE_FILTER_MIN && (
                <div className="unifi-filter-row" role="tablist" aria-label="Filter devices">
                  {[
                    ['all', `All (${devices.length})`],
                    ['gateway', `Gateways (${topo?.gateways || 0})`],
                    ['switch', `Switches (${topo?.switches || 0})`],
                    ['ap', `APs (${topo?.aps || 0})`],
                  ].filter(([k]) => k === 'all' || devices.some(d => d.kind === k)).map(([k, label]) => (
                    <button
                      key={k}
                      type="button"
                      role="tab"
                      aria-selected={shownFilter === k}
                      className={`unifi-filter-chip ${shownFilter === k ? 'active' : ''}`}
                      onClick={() => setDeviceFilter(k)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              )}
              {snap && devices.length < snap.devices_total && (
                <p>Listing the first {devices.length} of {snap.devices_total} devices. Totals include all of them.</p>
              )}
              {live === 'Connecting' ? (
                <Spinner size="tiny" label="Loading network devices…" />
              ) : !snap ? (
                <div className="list-panel">
                  <div className="resource-row"><p>Network devices are unavailable right now.</p></div>
                </div>
              ) : filteredDevices.length === 0 ? (
                <div className="list-panel">
                  <div className="resource-row"><p>No adopted network devices reported yet.</p></div>
                </div>
              ) : (
                <div className="list-panel">
                  {filteredDevices.map(dev => (
                    <div className="resource-row od-row" key={dev.id || dev.name}>
                      <span className={`unifi-dev-dot ${dev.online ? '' : 'offline'}`} title={dev.online ? 'Online' : 'Offline'} />
                      <div className="od-field od-fill">
                        <strong>{dev.name}</strong>
                        <div className="unifi-dev-meta">
                          <span>{dev.model || deviceKindLabel(dev.kind)}</span>
                          {dev.ip && <span>{dev.ip}</span>}
                          {dev.firmware_version && <span>v{dev.firmware_version}</span>}
                        </div>
                      </div>
                      <Badge appearance="outline" size="small">{deviceKindLabel(dev.kind)}</Badge>
                      {dev.firmware_updatable && (
                        <Badge appearance="tint" color="warning" size="small">Update</Badge>
                      )}
                      <Badge appearance="tint" color={dev.online ? 'success' : 'danger'} size="small">
                        {dev.online ? 'Online' : 'Offline'}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </div>
      )}

      {tab === 'cameras' && (
        <div className="unifi-main">
          <section className="summary-strip od-grid" aria-label="Protect summary">
            <div className="od-row">
              <div className="od-stat">
                <strong>{cameras.length}<span> Protect cameras</span></strong>
                <span>{cameras.filter(c => c.state === 'connected' || c.state === 'online').length} connected</span>
              </div>
            </div>
            <div className="od-row">
              <div className="od-stat">
                <strong>{cameras.filter(c => c.is_doorbell).length}<span> doorbell{cameras.filter(c => c.is_doorbell).length === 1 ? '' : 's'}</span></strong>
                <span>Watcher: {watcherLabel(status)}</span>
              </div>
            </div>
            <div className="od-row">
              <div className="od-stat">
                <strong>{snap?.protect_ok === false ? 'Unavailable' : 'Ready'}<span> Protect API</span></strong>
                <span>Read-only camera inventory</span>
              </div>
            </div>
          </section>

          <section>
            <div className="section-heading od-row">
              <h2>Cameras &amp; doorbells</h2>
              <span className="section-count">{cameras.length}</span>
            </div>
            {cameras.length === 0 ? (
              <div className="list-panel">
                <div className="resource-row">
                  <p>
                    {snap?.protect_ok === false
                      ? 'UniFi Protect was not reachable on this console.'
                      : 'No Protect cameras or doorbells found yet.'}
                  </p>
                </div>
              </div>
            ) : (
              <div className="unifi-cam-grid">
                {cameras.map(cam => {
                  const key = cam.id || cam.name;
                  const protectUrl = protectCameraUrl(status, cam.id);
                  const camRefresh = thumbTick + (camTicks[key] || 0);
                  return (
                    <article className="unifi-cam-card" key={key}>
                      <CameraThumb api={api} online={online} camera={cam} refreshKey={camRefresh} />
                      <div className="unifi-cam-body">
                        <div className="unifi-cam-meta">
                          <strong title={cam.name}>{cam.name}</strong>
                          <span>{cam.model || 'Protect camera'}</span>
                        </div>
                        <div className="unifi-cam-actions">
                          {protectUrl ? (
                            <a
                              className="unifi-protect-link"
                              href={protectUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              <Open24Regular />
                              <span>Open in UniFi Protect</span>
                            </a>
                          ) : (
                            <Badge appearance="outline" size="small">{cam.state || 'unknown'}</Badge>
                          )}
                          <Button
                            appearance="subtle"
                            icon={<ArrowClockwise24Regular />}
                            aria-label={`Refresh ${cam.name} thumbnail`}
                            title="Refresh snapshot"
                            disabled={!online || !cam.id}
                            onClick={() => setCamTicks(prev => ({ ...prev, [key]: (prev[key] || 0) + 1 }))}
                          />
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === 'alerts' && (
        <section>
          <div className="section-heading od-row">
            <h2>Doorbell &amp; alert history</h2>
            <span className="section-count">{events.length}</span>
            <div className="od-fill" />
            {unread > 0 && (
              <Button appearance="subtle" icon={<Checkmark24Regular />} onClick={markAllRead}>
                Mark all read
              </Button>
            )}
          </div>
          {!eventsData && online && !errors.alerts ? (
            <Spinner size="tiny" label="Loading alerts…" />
          ) : !eventsData ? (
            <div className="list-panel">
              <div className="resource-row"><p>Alerts are unavailable right now.</p></div>
            </div>
          ) : events.length === 0 ? (
            <div className="list-panel">
              <div className="resource-row"><p>No doorbell rings or UniFi alerts recorded yet.</p></div>
            </div>
          ) : (
            <div className="list-panel">
              {events.map(ev => (
                <article className="resource-row od-row-top" key={ev.id}>
                  <div className="od-field od-fill">
                    <h3>
                      {ev.summary}{' '}
                      {!ev.read_at && <Badge appearance="tint" color="warning" size="small">New</Badge>}
                    </h3>
                    <p>{ev.device_name} · {formatAlertTime(ev.occurred_at)}</p>
                    <div className="od-row">
                      {Object.entries(ev.channels || {}).map(([ch, outcome]) => (
                        <Badge key={ch} appearance="outline" size="small">{channelLabel(ch, outcome)}</Badge>
                      ))}
                    </div>
                  </div>
                  {!ev.read_at && (
                    <Button appearance="subtle" onClick={() => markRead(ev.id)}>Dismiss</Button>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      )}
    </>
  );
}
