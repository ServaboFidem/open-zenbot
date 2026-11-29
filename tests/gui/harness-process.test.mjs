// Starting, adopting and stopping the harness. Nothing real runs: spawn, fetch, the port probe, the kills and the
// clock are all fakes, so "wait 45 s" and "100 failed polls" take no time.
import test from 'node:test';
import assert from 'node:assert/strict';
import os from 'node:os';
import fs from 'node:fs';
import path from 'node:path';
import { EventEmitter } from 'node:events';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { createHarness, rotateLog, ownPort } = require('../../src/electron/harness-process.cjs');
const { runtimePaths } = require('../../src/electron/runtime-paths.cjs');
const { readyProof, createGate, READY_PREFIX } = require('../../src/electron/harness-auth.cjs');

// what a harness started with the rig's token prints on stdout once it is listening on 8765
const READY = `${READY_PREFIX}${readyProof('tok', 8765)}\n`;

function fakeChild(pid = 4242) {
  const c = new EventEmitter();
  c.pid = pid;
  c.stdout = new EventEmitter();
  c.stderr = new EventEmitter();
  return c;
}

// bots(t) is the status GET /bots answers (200 for the run's token, 401 for another); record is what harness.json
// holds; startTimes maps a pid to what processStartTime answers (absent: the process is gone).
const mine = t => t.child !== null;

// ready: the child prints its ready line as soon as it is spawned (false: the test says it, t.sayReady())
function rig({ platform = 'linux', healthy = () => false, bots = () => 200, portBusy = () => false, record = null, startTimes = {}, baseEnv = { PATH: '/usr/bin' }, ready = true, gate } = {}) {
  const resources = platform === 'win32' ? 'C:\\App\\resources' : '/opt/OpenZenBot/resources';
  const userData = platform === 'win32' ? 'C:\\Users\\a\\AppData\\Roaming\\OpenZenBot' : '/home/a/.config/OpenZenBot';
  const paths = runtimePaths({ userData, resources, platform });
  const t = { spawned: [], kills: [], tree: [], log: [], sleeps: 0, polls: 0, child: null, onSleep: () => {}, groupAlive: true, record, written: [], removed: 0, botCalls: [], fetched: [], startTimes, portChecks: 0 };
  const h = createHarness({
    paths, platform, baseEnv, token: 'tok', gate,
    spawn: (cmd, args, opts) => {
      t.spawned.push([cmd, args, opts]);
      const c = fakeChild();
      t.child = c;
      if (ready) queueMicrotask(() => c.stdout.emit('data', READY));
      return c;
    },
    fetch: async (u, o) => {
      t.fetched.push(o);
      if (u.endsWith('/bots')) { t.botCalls.push(o); return { ok: bots(t) === 200, status: bots(t), json: async () => [] }; }
      t.polls++;
      return { ok: true, status: 200, json: async () => ({ ok: healthy(t) }) };
    },
    portInUse: async () => { t.portChecks++; return portBusy(t); },
    record: { read: () => t.record, write: r => { t.written.push(r); t.record = r; }, remove: () => { t.removed++; t.record = null; } },
    processStartTime: async pid => (pid in t.startTimes ? t.startTimes[pid] : null),
    killTree: async pid => { t.tree.push(pid); },
    // signal 0 only asks whether the group is there (t.groupAlive); it is not recorded as a kill
    kill: (pid, sig) => {
      if (sig === 0) { if (!t.groupAlive) throw Object.assign(new Error('no such process'), { code: 'ESRCH' }); return; }
      t.kills.push([pid, sig]);
      if (sig === 'SIGTERM' && t.dies) t.groupAlive = false;
    },
    logStream: { write: c => t.log.push(String(c)) },
    sleep: async () => { t.sleeps++; await t.onSleep(t); },
  });
  t.sayReady = (line = READY, stream = 'stdout') => t.child[stream].emit('data', line);
  return { t, h, paths, resources };
}

test('a squatter answering 200 to everything is not adopted and never sees the token', async () => {
  const { t, h } = rig({ healthy: () => true });
  assert.deepEqual(await h.start(), { ok: false, reason: 'foreign', detail: 'Another OpenZenBot is already running on port 8765. Quit it and start again.' });
  assert.deepEqual([t.spawned.length, t.botCalls.length, t.kills, t.tree], [0, 0, [], []]);
  assert.equal(t.fetched.some(o => o && o.headers && o.headers.Authorization), false);
});

test('our own live child is adopted by a later start(), with no second spawn', async () => {
  const { t, h } = rig({ healthy: mine });
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  assert.deepEqual(await h.start(), { ok: true, adopted: true });
  assert.equal(t.spawned.length, 1);
  assert.equal(t.botCalls[0].headers.Authorization, 'Bearer tok');
});

test('the port held by something else is reported, and nothing is spawned', async () => {
  const { t, h } = rig({ portBusy: () => true });
  assert.deepEqual(await h.start(), { ok: false, reason: 'port-in-use', detail: 'Port 8765 is in use by another program.' });
  assert.equal(t.spawned.length, 0);
});

test('start spawns the venv python in the harness folder with the managed environment', async () => {
  const { t, h, paths, resources } = rig({ healthy: t2 => t2.child !== null });
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  const [cmd, args, opts] = t.spawned[0];
  assert.deepEqual([cmd, args, opts.cwd], [paths.python, ['-m', 'src.harness.main', '--token-stdin'], paths.harness]);
  assert.equal(opts.detached, true);
  assert.equal(opts.windowsHide, true);
  assert.equal(opts.env.ZEN_USER_CONTENT, '1');
  assert.equal(opts.env.ZEN_PORT, '8765');
  assert.equal(opts.env.ZEN_HARNESS_URL, 'http://127.0.0.1:8765');
  assert.equal(opts.env.ZEN_ENV_FILE, paths.envFile);
  assert.equal(opts.env.PYTHONUNBUFFERED, '1');
  // the harness's own venv is never a uv project target for a bot's shell or a stdio server (I1)
  assert.equal('UV_PROJECT_ENVIRONMENT' in opts.env, false);
  assert.equal(opts.env.UV_PYTHON_INSTALL_DIR, paths.pythonInstalls);
  assert.equal(opts.env.UV_CACHE_DIR, paths.uvCache);
  assert.equal(opts.env.UV_TOOL_DIR, paths.uvTools);
  // the venv's python leads PATH as under `uv run`, but VIRTUAL_ENV stays unset so `--active` cannot reach it
  assert.equal('VIRTUAL_ENV' in opts.env, false);
  assert.equal(opts.env.PATH, `${path.posix.dirname(paths.python)}:${path.posix.join(resources, 'bin')}:${paths.nodeBin}:/usr/bin`);  // the rig is linux
  assert.equal(h.url, 'http://127.0.0.1:8765');
});

test('on windows the existing Path spelling leads with ; and no second PATH appears', async () => {
  const { t, h, paths } = rig({ platform: 'win32', baseEnv: { Path: 'C:\\Windows' }, healthy: t2 => t2.child !== null });
  await h.start();
  const { env, detached } = t.spawned[0][2];
  assert.equal(detached, false);
  assert.equal(env.Path, `${path.win32.dirname(paths.python)};C:\\App\\resources\\bin;${paths.nodeBin};C:\\Windows`);
  assert.equal(path.win32.dirname(paths.python), path.win32.join(paths.venv, 'Scripts'));
  assert.equal('UV_PROJECT_ENVIRONMENT' in env, false);
  assert.equal('VIRTUAL_ENV' in env, false);
  assert.deepEqual(Object.keys(env).filter(k => k.toUpperCase() === 'PATH'), ['Path']);
});

test('start waits as long as the child lives, and resolves when /health answers', async () => {
  const { t, h } = rig({ healthy: t2 => t2.polls > 101 });
  const r = await h.start();
  assert.deepEqual(r, { ok: true, adopted: false });
  assert.ok(t.sleeps >= 100);
});

test('a VIRTUAL_ENV or UV_PROJECT_ENVIRONMENT from the launching environment does not reach the harness', async () => {
  const { t, h } = rig({ baseEnv: { PATH: '/usr/bin', VIRTUAL_ENV: '/elsewhere/.venv', UV_PROJECT_ENVIRONMENT: '/elsewhere/env' }, healthy: t2 => t2.child !== null });
  await h.start();
  const { env } = t.spawned[0][2];
  assert.equal('VIRTUAL_ENV' in env, false);
  assert.equal('UV_PROJECT_ENVIRONMENT' in env, false);
});

test('stop() during the first moments of start() means nothing is launched', async () => {
  let release;
  const gate = new Promise(r => { release = r; });
  const t = { spawned: [], kills: [] };
  const h = createHarness({
    paths: runtimePaths({ userData: '/home/a/.config/OpenZenBot', resources: '/opt/OpenZenBot/resources', platform: 'linux' }),
    platform: 'linux', baseEnv: { PATH: '/usr/bin' },
    // a child that dies at once, so a wrong launch ends the start instead of polling for ever
    spawn: (...a) => { t.spawned.push(a); const c = fakeChild(); setImmediate(() => c.emit('close', 1, null)); return c; },
    fetch: async () => ({ ok: false }),
    portInUse: async () => { await gate; return false; },  // start() is held here, just before it would launch
    killTree: async () => {}, kill: (pid, sig) => { t.kills.push([pid, sig]); },
    logStream: { write: () => {} }, sleep: () => new Promise(r => setImmediate(r)),
  });
  const started = h.start();
  await h.stop();
  release();
  const r = await started;
  assert.deepEqual([r.ok, r.reason, t.spawned.length, t.kills], [false, 'stopped', 0, []]);
  // and a later start() does not launch either
  assert.equal((await h.start()).reason, 'stopped');
  assert.equal(t.spawned.length, 0);
});

test('start called while a start is in flight returns the same promise', async () => {
  const { t, h } = rig({ healthy: t2 => t2.polls > 3 });
  const a = h.start();
  const b = h.start();
  assert.equal(a, b);
  await a;
  assert.equal(t.spawned.length, 1);
});

test('the child dying before /health is reason "exited" with its last lines', async () => {
  const { t, h } = rig();
  t.onSleep = () => {
    if (t.sleeps === 1) {
      t.child.stdout.emit('data', Array.from({ length: 60 }, (_, i) => `line ${i}`).join('\n') + '\n');
      t.child.emit('exit', 1, null);
    }
  };
  const r = await h.start();
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'exited');
  const lines = r.detail.split('\n');
  assert.equal(lines.length, 40);
  assert.equal(lines.at(-1), 'line 59');
  assert.ok(t.log.join('').includes('line 0'));
});

test('stop on linux sends TERM to the group, then KILL after 45 s', async () => {
  const { t, h } = rig({ healthy: t2 => t2.child !== null });
  await h.start();
  const sleepsBefore = t.sleeps;
  await h.stop();
  assert.deepEqual(t.kills, [[-4242, 'SIGTERM'], [-4242, 'SIGKILL']]);
  assert.equal((t.sleeps - sleepsBefore) * 250, 45000);
});

test('stop on linux ends early when the whole group is gone after TERM', async () => {
  const { t, h } = rig({ healthy: t2 => t2.child !== null });
  await h.start();
  t.onSleep = () => { t.groupAlive = false; t.child.emit('exit', 0, 'SIGTERM'); };
  await h.stop();
  assert.deepEqual(t.kills, [[-4242, 'SIGTERM']]);
});

test('stop on linux still kills the group when the harness exits but something it started stays', async () => {
  const { t, h } = rig({ healthy: t2 => t2.child !== null });
  await h.start();
  t.onSleep = () => t.child.emit('exit', 0, 'SIGTERM');  // the leader goes; a shell command ignores TERM
  const sleepsBefore = t.sleeps;
  await h.stop();
  assert.deepEqual(t.kills, [[-4242, 'SIGTERM'], [-4242, 'SIGKILL']]);
  assert.equal((t.sleeps - sleepsBefore) * 250, 45000);
});

test('a harness that dies on its own has its group asked to end; on windows nothing is signalled', async () => {
  const a = rig({ healthy: t2 => t2.child !== null });
  await a.h.start();
  a.t.child.emit('exit', 1, null);
  assert.deepEqual(a.t.kills, [[-4242, 'SIGTERM']]);
  await a.h.stop();  // already gone: nothing more
  assert.deepEqual(a.t.kills, [[-4242, 'SIGTERM']]);

  const b = rig({ platform: 'win32', healthy: t2 => t2.child !== null });
  await b.h.start();
  b.t.child.emit('exit', 1, null);
  assert.deepEqual([b.t.kills, b.t.tree], [[], []]);
});

test('ownPort takes only a plain http 127.0.0.1 url with a port', () => {
  assert.equal(ownPort('http://127.0.0.1:9876'), 9876);
  assert.equal(ownPort('http://127.0.0.1:9876/'), 9876);
  for (const url of [undefined, '', 'nonsense', 'http://127.0.0.1', 'https://127.0.0.1:9876', 'http://localhost:9876', 'http://example.com:9876']) {
    assert.equal(ownPort(url), null, String(url));
  }
});

test('stop on windows runs the tree kill', async () => {
  const { t, h } = rig({ platform: 'win32', healthy: t2 => t2.child !== null });
  await h.start();
  await h.stop();
  assert.deepEqual(t.tree, [4242]);
  assert.deepEqual(t.kills, []);
});

test('onExit fires when the harness dies after start, not after stop()', async () => {
  const a = rig({ healthy: t2 => t2.child !== null });
  let fired = 0;
  a.h.onExit(() => fired++);
  await a.h.start();
  a.t.child.emit('exit', 1, null);
  assert.equal(fired, 1);

  const b = rig({ healthy: t2 => t2.child !== null });
  b.h.onExit(() => fired++);
  await b.h.start();
  b.t.onSleep = () => { b.t.groupAlive = false; b.t.child.emit('exit', 0, 'SIGTERM'); };
  await b.h.stop();
  assert.equal(fired, 1);
});

test('onExit does not fire for a start that failed', async () => {
  const { t, h } = rig();
  let fired = 0;
  h.onExit(() => fired++);
  t.onSleep = () => t.child.emit('exit', 1, null);
  assert.equal((await h.start()).reason, 'exited');
  assert.equal(fired, 0);
});

test('rotateLog keeps harness.log and one harness.log.1', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'zen-log-'));
  try {
    const logs = path.join(dir, 'logs');
    rotateLog({ dir: logs, fs, platform: 'linux' });
    assert.deepEqual(fs.readdirSync(logs), []);
    fs.writeFileSync(path.join(logs, 'harness.log'), 'first');
    rotateLog({ dir: logs, fs, platform: 'linux' });
    fs.writeFileSync(path.join(logs, 'harness.log'), 'second');
    rotateLog({ dir: logs, fs, platform: 'linux' });
    assert.deepEqual(fs.readdirSync(logs).sort(), ['harness.log.1']);
    assert.equal(fs.readFileSync(path.join(logs, 'harness.log.1'), 'utf8'), 'second');
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('output arriving after "exit" but before "close" is still in detail, with an unterminated last line', async () => {
  const { t, h } = rig();
  t.onSleep = () => {
    if (t.sleeps === 1) t.child.emit('exit', 1, null);
    if (t.sleeps === 2) t.child.stderr.emit('data', 'Traceback (most recent call last):\n  File "x.py"\nImportError: no module');
    if (t.sleeps === 3) t.child.emit('close', 1, null);
  };
  const r = await h.start();
  assert.equal(r.reason, 'exited');
  assert.deepEqual(r.detail.split('\n'), ['Traceback (most recent call last):', '  File "x.py"', 'ImportError: no module']);
});

test('a child whose streams never close does not hang start() or stop()', async () => {
  const a = rig();
  a.t.onSleep = () => { if (a.t.sleeps === 1) a.t.child.emit('exit', 1, null); };
  assert.equal((await a.h.start()).reason, 'exited');

  const b = rig({ healthy: t2 => t2.child !== null });
  await b.h.start();
  b.t.onSleep = () => { b.t.groupAlive = false; b.t.child.emit('exit', 0, 'SIGTERM'); };
  await b.h.stop();
  assert.deepEqual(b.t.kills, [[-4242, 'SIGTERM']]);
});

// --- the token: handed over on stdin, never in the environment or the arguments ---
test('the token goes to the child on stdin as one line, which is then ended, and nowhere else', async () => {
  const token = 'tok-' + 'x'.repeat(39);
  const written = [];
  let ended = false;
  const { t, h } = rigWith({ token, healthy: t2 => t2.child !== null, stdin: { write: c => { written.push(String(c)); }, end: () => { ended = true; }, on() {} } });
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  const [, args, opts] = t.spawned[0];
  assert.deepEqual(args, ['-m', 'src.harness.main', '--token-stdin']);
  assert.deepEqual(opts.stdio, ['pipe', 'pipe', 'pipe']);
  assert.deepEqual(written, [token + '\n']);
  assert.equal(ended, true);
  for (const v of Object.values(opts.env)) assert.notEqual(v, token);
  assert.equal(args.some(a => a.includes(token)), false);
});

test('a stdin that errors (the child died at once) does not crash the main process', async () => {
  const stdin = new EventEmitter();
  stdin.write = () => { setImmediate(() => stdin.emit('error', Object.assign(new Error('EPIPE'), { code: 'EPIPE' }))); };
  stdin.end = () => {};
  const { h } = rigWith({ token: 't', healthy: t2 => t2.child !== null, stdin });
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  await new Promise(r => setImmediate(r));  // the error fires after start; an unhandled one would throw here
});

// --- a harness already on the port: adopted only when it answers to this run's token ---
const SENTENCE = 'Another OpenZenBot is already running on port 8765. Quit it and start again.';

test('a harness that answers 401 to the token and then stops answering is waited out, and a new one launched', async () => {
  const { t, h } = rig({ healthy: t2 => mine(t2) || t2.polls <= 4, bots: t2 => (mine(t2) ? 200 : 401) });
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  assert.equal(t.spawned.length, 1);
  assert.deepEqual([t.kills, t.tree], [[], []]);
  assert.ok(t.sleeps >= 3);
});

test('a leftover of our own that stays is stopped like a child, the port is waited for, and a new one launched', async () => {
  const { t, h } = rig({
    healthy: t2 => mine(t2) || t2.kills.length === 0,
    bots: t2 => (mine(t2) ? 200 : 401),
    portBusy: t2 => !mine(t2) && t2.kills.length === 0,
    record: { pid: 777, started: 'A', port: 8765 }, startTimes: { 777: 'A', 4242: 'B' },
  });
  t.dies = true;
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  assert.deepEqual(t.kills, [[-777, 'SIGTERM']]);
  assert.equal(t.spawned.length, 1);
  assert.ok(t.removed >= 1);
  assert.deepEqual(t.written, [{ pid: 4242, started: 'B', port: 8765 }]);
  assert.ok(t.sleeps >= 59);  // the 60 s wait ran first, polling about once a second
});

test('on Windows the leftover is stopped with killTree', async () => {
  const { t, h } = rig({
    platform: 'win32',
    healthy: t2 => mine(t2) || t2.tree.length === 0,
    bots: t2 => (mine(t2) ? 200 : 401),
    portBusy: t2 => !mine(t2) && t2.tree.length === 0,
    record: { pid: 777, started: 'A', port: 8765 }, startTimes: { 777: 'A' },
  });
  assert.equal((await h.start()).ok, true);
  assert.deepEqual(t.tree, [777]);
});

test('a leftover whose pid was reused (another start time) is never stopped: foreign', async () => {
  const { t, h } = rig({ healthy: () => true, bots: () => 401, record: { pid: 777, started: 'A', port: 8765 }, startTimes: { 777: 'Z' } });
  assert.deepEqual(await h.start(), { ok: false, reason: 'foreign', detail: SENTENCE });
  assert.deepEqual([t.kills, t.tree, t.spawned.length], [[], [], 0]);
});

test('a recorded process that is gone (no start time) is foreign too, and nothing is stopped', async () => {
  const { t, h } = rig({ healthy: () => true, bots: () => 401, record: { pid: 777, started: 'A', port: 8765 }, startTimes: {} });
  assert.equal((await h.start()).reason, 'foreign');
  assert.deepEqual([t.kills, t.tree], [[], []]);
});

test('with no record a harness answering 401 is foreign and never stopped', async () => {
  const { t, h } = rig({ healthy: () => true, bots: () => 401 });
  assert.deepEqual(await h.start(), { ok: false, reason: 'foreign', detail: SENTENCE });
  assert.deepEqual([t.kills, t.tree, t.spawned.length], [[], [], 0]);
});

test('the launch poll counts only an answer to our token: a stray on the port is not our child', async () => {
  const { t, h } = rig({ healthy: mine, bots: () => 401 });
  t.onSleep = () => { if (t.sleeps === 3) t.child.emit('exit', 1, null); };
  const r = await h.start();
  assert.equal(r.ok, false);
  assert.equal(r.reason, 'exited');
});

test('the record is written once the child is spawned with its start time, and removed when it exits', async () => {
  const { t, h } = rig({ healthy: mine, startTimes: { 4242: 'B' } });
  await h.start();
  assert.deepEqual(t.written, [{ pid: 4242, started: 'B', port: 8765 }]);
  t.child.emit('exit', 1, null);
  assert.equal(t.removed, 1);
});

function rigWith({ token, healthy, stdin, onFetch = () => {} }) {
  const platform = 'linux';
  const paths = runtimePaths({ userData: '/home/a/.config/OpenZenBot', resources: '/opt/OpenZenBot/resources', platform });
  const t = { spawned: [], child: null };
  const h = createHarness({
    paths, platform, baseEnv: { PATH: '/usr/bin' }, token,
    spawn: (cmd, args, opts) => {
      t.spawned.push([cmd, args, opts]);
      const c = fakeChild();
      c.stdin = stdin;
      t.child = c;
      queueMicrotask(() => c.stdout.emit('data', `${READY_PREFIX}${readyProof(token, 8765)}\n`));
      return c;
    },
    fetch: async (u, o) => { onFetch(u, o); return { ok: true, status: 200, json: async () => ({ ok: healthy(t) }) }; },
    portInUse: async () => false, killTree: async () => {}, kill: () => {},
    logStream: { write() {} }, sleep: async () => {},
  });
  return { t, h };
}

// --- the bearer goes out only once our own child has said, on its stdout, that it is listening ---
test('the ready proof is the shared vector (the same literal is in tests/test_auth.py)', () => {
  assert.equal(readyProof('abc_DEF-123', 8765), 'foVfogfhId8L3xKKr-kDQA6ICy74GDPXfwc1ZP1smkk');
  assert.equal(READY_PREFIX, 'openzenbot-ready ');
});

test('a stray answering before our child says it is listening never gets the bearer, and the child that exits is "exited"', async () => {
  const { t, h } = rig({ ready: false, healthy: mine });
  t.onSleep = () => { if (t.sleeps === 6) t.child.emit('exit', 1, null); };
  const r = await h.start();
  assert.equal(r.reason, 'exited');
  assert.equal(t.botCalls.length, 0);
  assert.equal(t.fetched.some(o => o && o.headers && o.headers.Authorization), false);
});

test('after the ready line the poll sends the bearer, and not before', async () => {
  const { t, h } = rig({ ready: false, healthy: mine });
  let botsBeforeReady = null;
  t.onSleep = () => { if (t.sleeps === 4) { botsBeforeReady = t.botCalls.length; t.sayReady(); } };
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  assert.equal(botsBeforeReady, 0);
  assert.equal(t.botCalls.length, 1);
  assert.equal(t.botCalls[0].headers.Authorization, 'Bearer tok');
});

test('a ready line with the wrong proof, for another port, on stderr, or not alone on its line does not count', async () => {
  const cases = [['openzenbot-ready nope\n', 'stdout'], [`${READY_PREFIX}${readyProof('tok', 8766)}\n`, 'stdout'], [READY, 'stderr'], [`x ${READY}`, 'stdout']];
  for (const [line, stream] of cases) {
    const { t, h } = rig({ ready: false, healthy: mine });
    t.onSleep = () => {
      if (t.sleeps === 1) t.sayReady(line, stream);
      if (t.sleeps === 5) t.child.emit('exit', 1, null);
    };
    assert.equal((await h.start()).reason, 'exited', line);
    assert.equal(t.botCalls.length, 0, line);
  }
});

test('a ready line split across two chunks, or ending in CRLF, still counts', async () => {
  const a = rig({ ready: false, healthy: mine });
  a.t.onSleep = () => {
    if (a.t.sleeps === 1) a.t.sayReady(READY.slice(0, 10));
    if (a.t.sleeps === 2) a.t.sayReady(READY.slice(10));
  };
  assert.deepEqual(await a.h.start(), { ok: true, adopted: false });
  const b = rig({ ready: false, healthy: mine });
  b.t.onSleep = () => { if (b.t.sleeps === 1) b.t.sayReady(READY.replace('\n', '\r\n')); };
  assert.deepEqual(await b.h.start(), { ok: true, adopted: false });
});

// --- the gate every main-process sender asks: open only while our own established child lives ---
test('the gate opens when our child is established and closes when it exits', async () => {
  const gate = createGate(() => 'tok');
  const { t, h } = rig({ healthy: mine, gate });
  assert.equal(gate.headers(), null);
  assert.deepEqual(await h.start(), { ok: true, adopted: false });
  assert.deepEqual(gate.headers(), { Authorization: 'Bearer tok' });
  assert.equal(gate.token(), 'tok');
  t.child.emit('exit', 1, null);
  assert.equal(gate.headers(), null);
  assert.equal(gate.token(), '');
});

test('the gate closes as soon as stop() begins, before the child has gone', async () => {
  const gate = createGate(() => 'tok');
  const { t, h } = rig({ healthy: mine, gate });
  await h.start();
  let openDuringStop = null;
  t.onSleep = () => { if (openDuringStop === null) openDuringStop = gate.headers() !== null; };
  await h.stop();
  assert.equal(openDuringStop, false);
  assert.equal(gate.headers(), null);
});

test('a start that fails never opens the gate, and neither does a leftover answering on the port', async () => {
  const gate = createGate(() => 'tok');
  const a = rig({ gate });
  a.t.onSleep = () => a.t.child.emit('exit', 1, null);
  assert.equal((await a.h.start()).reason, 'exited');
  assert.equal(gate.headers(), null);
  const b = rig({ healthy: () => true, bots: () => 401, gate });
  assert.equal((await b.h.start()).reason, 'foreign');
  assert.equal(gate.headers(), null);
});

test('a restarted child must say it is listening again, and an old child\'s late exit does not close the new one\'s gate', async () => {
  const gate = createGate(() => 'tok');
  const a = rig({ healthy: mine, gate });
  assert.equal((await a.h.start()).ok, true);
  const oldChild = a.t.child;
  // a second harness object (Restart) whose child never says it is listening: no bearer, and the gate stays shut
  const b = rig({ ready: false, healthy: mine, gate });
  oldChild.emit('exit', 1, null);
  b.t.onSleep = () => { if (b.t.sleeps === 4) b.t.child.emit('exit', 1, null); };
  assert.equal((await b.h.start()).reason, 'exited');
  assert.equal(b.t.botCalls.length, 0);
  assert.equal(gate.headers(), null);
  // a third whose child does: open, and the old child's exit arriving late changes nothing
  const c = rig({ healthy: mine, gate });
  assert.equal((await c.h.start()).ok, true);
  a.t.child = oldChild;
  oldChild.emit('close', 1, null);
  assert.deepEqual(gate.headers(), { Authorization: 'Bearer tok' });
});

test('the gate never answers without a token, opens only with a holder, and closes only for that holder', () => {
  const none = createGate(() => '');
  none.open('dev');
  assert.equal(none.headers(), null);
  assert.equal(none.token(), '');
  const g = createGate(() => 'tok');
  g.open('dev');
  assert.deepEqual(g.headers(), { Authorization: 'Bearer tok' });
  g.close('someone else');
  assert.notEqual(g.headers(), null);
  g.close('dev');
  assert.equal(g.headers(), null);
  assert.throws(() => g.open());
});

test('a stop() that runs while the launch poll waits on /bots is not undone by its 200: the gate stays shut', async () => {
  const gate = createGate(() => 'tok');
  let stopping = null;
  const { t, h } = rig({ healthy: mine, gate, bots: () => { if (!stopping) stopping = h.stop(); return 200; } });
  t.dies = true;
  const result = await h.start();
  await stopping;
  assert.deepEqual(result, { ok: false, reason: 'stopped', detail: '' });
  assert.equal(gate.headers(), null);
  assert.equal(gate.token(), '');
});
