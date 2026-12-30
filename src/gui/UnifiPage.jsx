import React, { useCallback, useEffect, useState } from 'react';
import { Badge, Button, Spinner } from '@fluentui/react-components';
import { Chat24Regular, Checkmark24Regular, ArrowClockwise24Regular } from '@fluentui/react-icons';
import { channelLabel, errorLine, formatAlertTime, watcherLabel } from './unifi.js';

export default function UnifiPage({ api, online, status, onRefreshStatus, onAskEngineer, notify }) {
  const [eventsData, setEventsData] = useState(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const loadEvents = useCallback(async () => {
    if (!online) return;
    try {
      setError('');
      setEventsData(await api.unifi.events({ limit: 50 }));
    } catch (e) {
      setError(errorLine(e));
    }
  }, [api, online]);

  useEffect(() => { loadEvents(); }, [loadEvents]);

  async function refresh() {
    setBusy('refresh');
    setError('');
    try {
      await api.unifi.refresh();
      await Promise.all([onRefreshStatus?.(), loadEvents()]);
      notify?.('UniFi status refreshed');
    } catch (e) {
      setError(errorLine(e));
    } finally {
      setBusy('');
    }
  }

  async function markRead(id) {
    try {
      await api.unifi.markRead(id);
      await Promise.all([onRefreshStatus?.(), loadEvents()]);
    } catch (e) {
      setError(errorLine(e));
    }
  }

  async function markAllRead() {
    try {
      await api.unifi.markAllRead();
      await Promise.all([onRefreshStatus?.(), loadEvents()]);
      notify?.('All UniFi alerts marked read');
    } catch (e) {
      setError(errorLine(e));
    }
  }

  const snap = status?.snapshot;
  const cameras = status?.cameras || snap?.cameras || [];
  const events = eventsData?.events || [];
  const unread = eventsData?.unread ?? status?.unread_alerts ?? 0;

  return (
    <>
      <section className="page-heading od-row-top">
        <div className="od-fill">
          <div className="eyebrow">READ-ONLY NETWORK &amp; PROTECT</div>
          <h1>UniFi</h1>
          <p>Live local console health, Protect cameras and doorbells, and recent doorbell alerts.</p>
        </div>
        <div className="od-row">
          <Button appearance="outline" icon={<ArrowClockwise24Regular/>} disabled={!online || busy !== ''} onClick={refresh}>
            {busy === 'refresh' ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button appearance="primary" icon={<Chat24Regular/>} onClick={onAskEngineer}>
            Chat with NetworkEngineer
          </Button>
        </div>
      </section>

      <div className="od-row" role="status">
        <Badge appearance="tint" color={status?.watcher_state === 'watching' ? 'success' : 'subtle'}>
          Doorbell watcher: {watcherLabel(status)}
        </Badge>
        {status?.default_site && <Badge appearance="outline">Site: {status.default_site}</Badge>}
        {unread > 0 && <Badge appearance="tint" color="warning">{unread} unread</Badge>}
      </div>

      {error && <p className="form-error" role="alert">{error}</p>}

      <section className="summary-strip od-grid" aria-label="UniFi summary">
        <div className="od-row">
          <div className="od-stat">
            <strong>{snap ? `${snap.devices_online} / ${snap.devices_total}` : '—'}<span> devices online</span></strong>
            <span>{snap ? `${snap.devices_offline} offline` : 'Click Refresh to pull live stats'}</span>
          </div>
        </div>
        <div className="od-row">
          <div className="od-stat">
            <strong>{snap ? snap.client_count : '—'}<span> connected clients</span></strong>
            <span>{snap ? `${snap.site_count} site${snap.site_count === 1 ? '' : 's'}` : 'Read-only integration API'}</span>
          </div>
        </div>
        <div className="od-row">
          <div className="od-stat">
            <strong>{cameras.length}<span> Protect cameras</span></strong>
            <span>{cameras.filter(c => c.is_doorbell).length} doorbell{cameras.filter(c => c.is_doorbell).length === 1 ? '' : 's'}</span>
          </div>
        </div>
      </section>

      {cameras.length > 0 && (
        <section>
          <div className="section-heading od-row">
            <h2>Cameras &amp; doorbells</h2>
            <span className="section-count">{cameras.length}</span>
          </div>
          <div className="list-panel">
            {cameras.map(cam => (
              <div className="resource-row od-row" key={cam.id || cam.name}>
                <div className="od-field od-fill">
                  <strong>{cam.name}</strong>
                  <span>{cam.model || 'Protect camera'}</span>
                </div>
                {cam.is_doorbell && <Badge appearance="tint" color="brand" size="small">Doorbell</Badge>}
                <Badge appearance="outline" size="small">{cam.state || 'unknown'}</Badge>
              </div>
            ))}
          </div>
        </section>
      )}

      <section>
        <div className="section-heading od-row">
          <h2>Doorbell &amp; alert history</h2>
          <span className="section-count">{events.length}</span>
          <div className="od-fill"/>
          {unread > 0 && (
            <Button appearance="subtle" icon={<Checkmark24Regular/>} onClick={markAllRead}>
              Mark all read
            </Button>
          )}
        </div>
        {!eventsData && online ? (
          <Spinner size="tiny" label="Loading alerts…"/>
        ) : events.length === 0 ? (
          <div className="resource-row"><p>No doorbell rings or UniFi alerts recorded yet.</p></div>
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
    </>
  );
}
