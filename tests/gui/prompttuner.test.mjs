import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PROMPT_TUNER_PRIVACY, promptTunerApi, promptTunerErrorLine, promptTunerStatusLine, serverCardLine, serverSourceLine } from '../../src/gui/prompttuner.js';
import { offeredBots } from '../../src/gui/skilltuner.js';

const read = name => readFileSync(new URL(`../../src/gui/${name}`, import.meta.url), 'utf8');

test('promptTunerStatusLine and promptTunerErrorLine format status cleanly', () => {
  assert.equal(promptTunerStatusLine({ enabled: false }), 'Off.');
  assert.equal(promptTunerStatusLine({ enabled: true, why_not: 'Switch on dreaming first.' }), 'Switch on dreaming first.');
  assert.match(promptTunerStatusLine({ enabled: true, pending: 2, waiting: 1 }), /2 suggestions waiting for your approval/);
  assert.match(promptTunerStatusLine({ enabled: true, pending: 0, waiting: 3, waiting_servers: 1 }), /2 quiet conversations waiting · 1 server suggestion ready/);
  assert.doesNotMatch(promptTunerStatusLine({ enabled: true, pending: 0, waiting: 2, waiting_servers: 2 }), /quiet/);
  assert.match(promptTunerStatusLine({ enabled: true, pending: 0, waiting: 2, waiting_servers: 2 }), /2 server suggestions ready/);
  assert.match(promptTunerErrorLine({ error: 'unreachable' }), /could not be reached/);
  assert.equal(promptTunerErrorLine({ error: '' }), '');
});

test('promptTunerApi calls the expected /prompttuner routes with body as 3rd argument (matching api.js)', async () => {
  const calls = [];
  const api = promptTunerApi((method, path, body, params) => {
    calls.push({ method, path, body, params });
    return Promise.resolve({});
  });
  await api.status();
  await api.saveSettings({ enabled: true });
  await api.runNow();
  await api.suggestions();
  await api.approve('abc123', '- Be concise.');
  await api.reject('abc123');
  assert.deepEqual(calls.map(c => `${c.method} ${c.path}`), [
    'GET /prompttuner/status',
    'PUT /prompttuner/settings',
    'POST /prompttuner/run',
    'GET /prompttuner/suggestions',
    'POST /prompttuner/suggestions/abc123/approve',
    'POST /prompttuner/suggestions/abc123/reject',
  ]);
  assert.deepEqual(calls[1].body, { enabled: true });
  assert.equal(calls[1].params, undefined);
  assert.deepEqual(calls[2].body, {});
  assert.deepEqual(calls[4].body, { addition: '- Be concise.' });
  assert.deepEqual(calls[5].body, {});
});

test('offeredBots excludes PromptTuner bots from SkillTuner skill attachment', () => {
  const bots = [
    { id: 'writer', name: 'Writer' },
    { id: 'prompt-tuner', name: 'PromptTuner', tunes_prompts: true },
    { id: 'skill-tuner', name: 'SkillTuner', tunes_skills: true },
  ];
  assert.deepEqual(offeredBots(bots).map(b => b.id), ['writer']);
});

test('PromptTunerSection is mounted under Settings > Memory and app.jsx guards tunes_prompts bots', () => {
  const app = read('app.jsx');
  assert.ok(app.includes('<PromptTunerSection'));
  assert.ok(app.includes('bot.tunes_prompts'));
  const sec = read('PromptTunerSection.jsx');
  assert.ok(sec.includes('Approve & apply'));
  assert.ok(sec.includes('Reject'));
  assert.ok(sec.includes('Preview current vs. updated instructions'));
  assert.ok(sec.includes('latest.fresh('), 'PromptTunerSection must check createLatest().fresh(...)');
  assert.ok(!sec.includes('latest.current('), 'createLatest() has no .current() method');
});

test('server card helpers describe the server and where the suggestion came from', () => {
  assert.equal(serverCardLine({ mcp: '' }), '');
  assert.equal(serverCardLine({}), '');
  assert.equal(serverCardLine({ mcp: 'github' }), 'Adds server: github');
  assert.equal(serverSourceLine({ source: 'evidence' }), 'From your usage');
  assert.equal(serverSourceLine({ source: 'judgement' }), 'From your conversations');
  assert.equal(serverSourceLine({ source: '' }), '');
});

test('privacy copy mentions the activity log and server lists', () => {
  assert.match(PROMPT_TUNER_PRIVACY, /counts from the activity log which servers each bot used/);
  assert.match(PROMPT_TUNER_PRIVACY, /No bot prompt or server list is ever changed/);
});

test('approve with an empty addition still sends it (server only)', async () => {
  const calls = [];
  const api = promptTunerApi((m, p, b) => { calls.push(b); return Promise.resolve({}); });
  await api.approve('abc', '');
  assert.deepEqual(calls[0], { addition: '' });
});

test('PromptTunerSection offers Add server only and the no-change preview', () => {
  const sec = read('PromptTunerSection.jsx');
  assert.ok(sec.includes('Add server only'));
  assert.ok(sec.includes('No change to the prompt'));
});
