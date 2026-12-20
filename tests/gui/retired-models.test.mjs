import test from 'node:test';
import assert from 'node:assert/strict';
import { retiredLines, retiredMoves } from '../../src/gui/retired-models.js';

const OLD = 'meta/muse-spark-1.3-contributor';
const NEW = 'deepseek/deepseek-v4.1-flash-1214';
const move = moved => ({ at: '2026-12-19T10:00:00+00:00', provider: 'openrouter', model: OLD, successor: NEW,
  reason: 'shipped', moved, acknowledged: false });

test('five bots moved to the successor, in one sentence', () => {
  const names = ['Music librarian', 'Designer', 'Darkroom bot', 'Event scout', 'Research partner'];
  const lines = retiredLines([move(names.map(n => ({ label: `bot ${n}`, to: NEW, how: 'successor' })))]);
  assert.deepEqual(lines, ['OpenRouter no longer offers meta/muse-spark-1.3-contributor. ZenBot moved Music librarian, '
    + 'Designer, Darkroom bot, Event scout and Research partner to deepseek/deepseek-v4.1-flash-1214.']);
});

test('one bot removed now uses the chat model; two use it', () => {
  assert.deepEqual(retiredLines([move([{ label: 'bot Designer', to: null, how: 'removed' }])]),
    [`OpenRouter no longer offers ${OLD}. Designer now uses the chat model.`]);
  assert.deepEqual(retiredLines([move([{ label: 'bot Designer', to: null, how: 'removed' },
    { label: 'bot Event scout', to: null, how: 'removed' }])]),
  [`OpenRouter no longer offers ${OLD}. Designer and Event scout now use the chat model.`]);
});

test('the dreaming role cleared says dreaming and SkillTuner stop', () => {
  assert.deepEqual(retiredLines([move([{ label: 'Dreaming model', to: null, how: 'cleared' }])]),
    [`OpenRouter no longer offers ${OLD}. Dreaming is off until you pick a model on Settings > Memory > Dreaming. `
      + 'SkillTuner stops too unless it has a model of its own.']);
});

test('defaults group by target, then the summary, then a tool switched off', () => {
  const lines = retiredLines([move([
    { label: 'Chat model', to: 'a/default', how: 'default' },
    { label: 'Decision model', to: 'b/decider', how: 'default' },
    { label: 'Summary model', to: 'a/default', how: 'chat' },
    { label: 'Image generation', to: null, how: 'off' },
  ])]);
  assert.deepEqual(lines, [`OpenRouter no longer offers ${OLD}. ZenBot moved Chat model to a/default. `
    + 'ZenBot moved Decision model to b/decider. Summary model now uses the chat model. '
    + 'Image generation is off until you pick a model on Settings > Models > Jobs.']);
});

test('one paragraph per move; nothing for nothing', () => {
  const two = [move([{ label: 'Chat model', to: NEW, how: 'successor' }]),
    { ...move([{ label: 'Read aloud', to: null, how: 'off' }]), model: 'x/tts' }];
  assert.equal(retiredLines(two).length, 2);
  assert.match(retiredLines(two)[1], /^OpenRouter no longer offers x\/tts\. Read aloud is off/);
  assert.deepEqual(retiredLines([]), []);
  assert.deepEqual(retiredLines(undefined), []);
  assert.deepEqual(retiredLines([{ model: '' }, null, { model: OLD, moved: 'no' }]),
    [`OpenRouter no longer offers ${OLD}.`]);
});

test('retiredMoves keeps only a list of moves', () => {
  assert.deepEqual(retiredMoves({ moves: [move([])] }).length, 1);
  assert.deepEqual(retiredMoves({ moves: 'x' }), []);
  assert.deepEqual(retiredMoves(null), []);
});
