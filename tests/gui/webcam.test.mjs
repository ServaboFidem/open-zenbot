import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import {
  eventBadge,
  formatConfidence,
  formatDuration,
  modelProgressText,
  presenceBannerText,
  presenceSummaryLine,
  showsWebcam,
  watcherLabel,
} from '../../src/gui/webcam.js';
import { createWebcamApi } from '../../src/gui/webcam-api.js';

const require = createRequire(import.meta.url);
const { createWebcamAlerts, STALE_MS } = require('../../src/electron/webcam-alerts.cjs');

test('webcam helpers format presence, models, and watcher states', () => {
  assert.equal(showsWebcam({ enabled: true }), true);
  assert.equal(showsWebcam({ enabled: false }), false);
  assert.equal(watcherLabel('watching'), 'Watching');
  assert.equal(watcherLabel('models_missing'), 'Models needed');
  assert.equal(formatConfidence(0.846), '85%');
  assert.equal(formatDuration(45), '45s');
  assert.equal(formatDuration(780), '13m');
  assert.equal(formatDuration(4500), '1h 15m');
  assert.equal(eventBadge('first_today').label, 'First today');
  assert.equal(eventBadge('person_away').label, 'Away');
  assert.equal(presenceSummaryLine([], 0), 'No one detected at the desk.');
  assert.equal(presenceSummaryLine([{ name: 'Gordon' }], 1), 'Gordon is here · 1 unrecognized face.');
  assert.equal(presenceBannerText({ person_name: 'Gordon', summary: 'Welcome back, Gordon!' }), 'Welcome back, Gordon!');
  assert.match(modelProgressText({ state: 'downloading', done: 10 * 1024 * 1024, total: 40 * 1024 * 1024 }), /25%/);
});

test('createWebcamApi calls expected endpoints', async () => {
  const calls = [];
  const blobs = [];
  const api = createWebcamApi(
    (method, path, body, params) => {
      calls.push({ method, path, body, params });
      return Promise.resolve({});
    },
    {
      fetchBlob: (path, params, accept) => {
        blobs.push({ path, params, accept });
        return Promise.resolve(new Blob());
      },
    },
  );
  await api.status();
  await api.memoryPeople();
  await api.saveSettings({ enabled: true });
  await api.enrollFace({ name: 'Gordon', memory_person: 'Gordon Mott' });
  await api.linkFace('p1', 'Gordon Mott');
  await api.deleteFace('p1');
  await api.testGreeting('Gordon');
  await api.greetingAudioBlob('ev1');
  assert.deepEqual(
    calls.map(c => `${c.method} ${c.path}`),
    [
      'GET /webcam/status',
      'GET /webcam/memory-people',
      'PUT /webcam/settings',
      'POST /webcam/faces/enroll',
      'PUT /webcam/faces/p1/link',
      'DELETE /webcam/faces/p1',
      'POST /webcam/test-greeting',
    ],
  );
  assert.deepEqual(blobs, [{ path: '/webcam/events/ev1/audio', params: undefined, accept: 'audio/wav' }]);
});

test('createWebcamAlerts deduplicates greetings, skips stale on first run, and respects gate', async () => {
  const shown = [];
  let saved = null;
  let now = Date.parse('2027-01-01T12:10:00Z');
  let gateOpen = false;
  let payload = {
    notify_desktop: true,
    events: [
      { id: 'away1', kind: 'person_away', person_name: 'Gordon', summary: 'Gordon stepped away.', occurred_at: '2027-01-01T12:09:40Z' },
      { id: 'fresh', kind: 'first_today', person_name: 'Gordon', summary: 'Good morning, Gordon!', occurred_at: '2027-01-01T12:09:30Z' },
      { id: 'stale', kind: 'welcome_back', person_name: 'Gordon', summary: 'Old greeting', occurred_at: new Date(now - STALE_MS - 10_000).toISOString() },
    ],
  };

  const alerts = createWebcamAlerts({
    headers: () => (gateOpen ? { Authorization: 'Bearer tok' } : null),
    get: async () => payload,
    show: msg => shown.push(msg),
    load: () => saved,
    save: ids => { saved = ids; },
    now: () => now,
  });

  // Gate closed -> silent
  await alerts.poll();
  assert.equal(shown.length, 0);

  // Gate open -> notifies fresh only, records both so neither repeats
  gateOpen = true;
  await alerts.poll();
  assert.equal(shown.length, 1);
  assert.equal(shown[0].body, 'Good morning, Gordon!');
  assert.deepEqual(saved, ['stale', 'fresh']);

  // Second poll -> deduplicated
  await alerts.poll();
  assert.equal(shown.length, 1);
});
