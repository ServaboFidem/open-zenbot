// Starts, adopts and stops the Python harness for the installed app. Only our own live child is adopted; anything
// else answering /health on our port is a leftover (see doStart), never sent the token. Otherwise the venv's Python
// runs `src.harness.main --token-stdin` in the bundled harness folder, with the managed environment, and is waited for
// as long as the child is alive: the first start downloads tools and memory models and can take many minutes, so
// there is deliberately no deadline. The bearer is sent only after the child has printed its ready line.
//
// Everything with a side effect is passed in, so this file needs no Electron:
//   spawn(cmd, args, opts) -> child (pid, stdin, stdout, stderr, on('exit'|'error'))   no shell
//   token: the run's sign-in token, written to the child's stdin and sent as a bearer on the launch poll, only once
//          the child has printed its ready line (READY_PREFIX + readyProof(token, port)) on its stdout
//   gate: createGate (harness-auth.cjs), opened with our child once it is established, closed when it exits or stop()
//         begins: every other main-process caller of the harness asks it before sending the bearer
//   fetch(url) -> { ok, json() }; portInUse(port) -> Promise<boolean>
//   killTree(pid) -> Promise<void>   Windows: taskkill /PID <pid> /T /F
//   kill(pid, signal)                process.kill (negative pid = the process group on Linux and macOS)
//   logStream: { write(chunk) }; sleep(ms) -> Promise<void>
//   record: { read() -> {pid, started, port} | null, write(r), remove() }   <userData>/harness.json
//   processStartTime(pid) -> Promise<string | null>   the same string for the same process, null when it is gone
const path = require('node:path');
const { uvEnv } = require('./runtime-paths.cjs');
const { authHeaders, readyProof, READY_PREFIX } = require('./harness-auth.cjs');

const POLL_MS = 500;
const STOP_STEP_MS = 250;
const STOP_STEPS = 180; // 45 s, as scripts/dev.sh
const TAIL_LINES = 40;
const GRACE_MS = 100;
const GRACE_STEPS = 20;
const LEFTOVER_WAIT_STEPS = 60;  // a harness that does not take our token is given 60 s to go, polled once a second
const LEFTOVER_STEP_MS = 1000;
const PORT_FREE_STEPS = 40;      // after a leftover is stopped, up to 10 s for the port to free

// Keep harness.log and one harness.log.1: call before opening the log for a new start.
function rotateLog({ dir, fs, platform = process.platform }) {
  const p = platform === 'win32' ? path.win32 : path.posix;
  fs.mkdirSync(dir, { recursive: true });
  const current = p.join(dir, 'harness.log');
  if (!fs.existsSync(current)) return;
  const old = p.join(dir, 'harness.log.1');
  fs.rmSync(old, { force: true });
  fs.renameSync(current, old);
}

const NO_RECORD = { read: () => null, write: () => {}, remove: () => {} };
const NO_GATE = { open: () => {}, close: () => {} };

function createHarness({ paths, platform, port = 8765, baseEnv = process.env, token = '', spawn, fetch, portInUse, killTree, kill = process.kill.bind(process), logStream, sleep, record = NO_RECORD, processStartTime = async () => null, gate = NO_GATE }) {
  const p = platform === 'win32' ? path.win32 : path.posix;
  const sep = platform === 'win32' ? ';' : ':';
  const url = `http://127.0.0.1:${port}`;
  let child = null;
  let exited = true;
  let closed = true;
  let flushAll = () => {};
  let stopping = false;
  let starting = null;
  let started = false;
  let stopped = false;  // stop() was called: no launch from then on, even by a start() already under way
  const exitCallbacks = [];
  let tail = [];
  // The line our child prints on its stdout once its socket is bound (src/harness/main.py ready_line). Only a process
  // holding the token can print it, and a stray already holding the port would have made our child's bind fail, so
  // once it is read from the child we spawned, the listener on the port is ours. Until then no request carries the
  // bearer.
  const readyLine = READY_PREFIX + readyProof(token, port);
  let ready = false;

  // The harness and everything it starts (a bot's shell commands, stdio MCP servers) share the managed Python,
  // cache and tool folders, but never get UV_PROJECT_ENVIRONMENT: the harness's Python is started by full path, and
  // with that variable a bot's own `uv sync` or `uv run` in its workspace would sync its project into the
  // harness's venv. As under `uv run` in developer mode, the venv's bin folder leads PATH, so a bot's `python` (the
  // shipped pdf, docx and pptx skills call it) has the harness's packages. VIRTUAL_ENV, which `uv run` also sets,
  // is left unset on purpose: with it, a bot's `uv sync --active` or `uv run --active` would write into the harness's
  // venv. One from the launching environment is dropped too, so no other venv stands in.
  function childEnv() {
    const env = uvEnv(paths, baseEnv);
    delete env.UV_PROJECT_ENVIRONMENT;
    for (const k of Object.keys(env)) if ((platform === 'win32' ? k.toUpperCase() : k) === 'VIRTUAL_ENV') delete env[k];
    const key = platform === 'win32' ? (Object.keys(env).find(k => k.toUpperCase() === 'PATH') || 'PATH') : 'PATH';
    const lead = [p.dirname(paths.python), p.dirname(paths.uv), paths.nodeBin].join(sep);
    env[key] = env[key] ? lead + sep + env[key] : lead;
    Object.assign(env, {
      ZEN_PORT: String(port),
      ZEN_HARNESS_URL: url,
      ZEN_USER_CONTENT: '1',
      ZEN_ENV_FILE: paths.envFile,
      PYTHONUNBUFFERED: '1',
    });
    return env;
  }

  // Does something answer /health on our port (a bare call: all it says is ok)?
  async function answering() {
    try {
      const res = await fetch(`${url}/health`);
      if (!res || !res.ok) return false;
      const body = await res.json();
      return !!body && body.ok === true;
    } catch {
      return false;
    }
  }

  // Does our spawned child answer to this run's token? Called only once that child has said it is listening: an
  // authorized GET /bots, 200 is yes, 'none' when nothing answers. Its exit is checked again just before the bearer
  // goes, since a child gone after its ready line frees the port.
  async function whoAnswers(c) {
    if (!(await answering())) return 'none';
    if (child !== c || exited || !ready) return 'none';
    try {
      const res = await fetch(`${url}/bots`, { headers: authHeaders(token) });
      return res && res.status === 200 ? 'ours' : 'other';
    } catch {
      return 'none';
    }
  }

  // Returns a flush that moves a last line without a newline into the tail. onLine(line) sees each whole line first;
  // a line it answers true for (the ready line) stays out of the tail.
  function collect(stream, onLine = () => false) {
    if (!stream || typeof stream.on !== 'function') return () => {};
    let partial = '';
    const push = l => { if (onLine(l)) return; tail.push(l); if (tail.length > TAIL_LINES) tail = tail.slice(-TAIL_LINES); };
    stream.on('data', chunk => {
      try { logStream.write(chunk); } catch { /* a broken log must not stop the harness */ }
      const lines = (partial + String(chunk)).split(/\r?\n/);
      partial = lines.pop();
      lines.forEach(push);
    });
    const flush = () => { if (partial) { push(partial); partial = ''; } };
    stream.on('end', flush);
    return flush;
  }

  function launch() {
    tail = [];
    stopping = false;
    started = false;
    ready = false;
    exited = false;
    closed = false;
    const c = spawn(paths.python, ['-m', 'src.harness.main', '--token-stdin'], {
      cwd: paths.harness,
      env: childEnv(),
      stdio: ['pipe', 'pipe', 'pipe'],
      detached: platform !== 'win32',
      windowsHide: true,
    });
    child = c;
    // Remember which process this is, so a harness left running after a crash can be told from a stranger's.
    if (c.pid) {
      Promise.resolve(processStartTime(c.pid)).then(startedAt => {
        if (startedAt && child === c && !exited) record.write({ pid: c.pid, started: startedAt, port });
      }).catch(() => {});
    }
    // The token goes in on stdin and nowhere else: never the environment or the command line. A child that dies at
    // once breaks the pipe; that must not take the main process down (its exit is handled below).
    if (c.stdin) {
      if (typeof c.stdin.on === 'function') c.stdin.on('error', () => {});
      try { c.stdin.write(`${token}
`); c.stdin.end(); } catch { /* the child is gone; 'exit' says so */ }
    }
    // the ready line counts only from this child's stdout, whole on its own line (stderr is shared with what the
    // harness starts, an MCP server's included)
    const onStdoutLine = l => {
      if (l !== readyLine) return false;
      if (child === c && !exited) ready = true;
      return true;
    };
    const flushes = [collect(c.stdout, onStdoutLine), collect(c.stderr)];
    flushAll = () => flushes.forEach(f => f());
    // 'exit' means the process is gone (stop() and onExit act on it); 'close' comes after its output streams end,
    // so start() waits for that before it reads the tail.
    const gone = () => {
      if (child !== c || exited) return;
      exited = true;
      ready = false;
      gate.close(c);
      record.remove();
      // It died on its own: what it started (a bot's shell command) is still in its group, and a restart would
      // know nothing of it. Asked to end now, while the group id is certainly still ours; stop() does its own.
      if (platform !== 'win32' && !stopping) { try { kill(-c.pid, 'SIGTERM'); } catch { /* nothing left */ } }
      if (started && !stopping) for (const cb of exitCallbacks) cb();
    };
    c.on('exit', gone);
    c.on('close', () => { gone(); flushAll(); closed = true; });
    c.on('error', err => { gone(); tail.push(`could not start: ${err && err.message}`); closed = true; });
  }

  // Stops a process group (Linux, macOS) or tree (Windows) the way a child is stopped: TERM, then KILL after 45 s.
  async function terminate(pid) {
    if (platform === 'win32') {
      await killTree(pid);
      return;
    }
    const signal = sig => { try { kill(-pid, sig); } catch { /* already gone */ } };
    // The group can outlive its leader (a shell command that ignores TERM), so the wait and the KILL are on the
    // group, not on the Python process.
    const groupGone = () => {
      try { kill(-pid, 0); return false; } catch (err) { return !(err && err.code === 'EPERM'); }
    };
    signal('SIGTERM');
    for (let i = 0; i < STOP_STEPS; i++) {
      if (groupGone()) return;
      await sleep(STOP_STEP_MS);
    }
    if (!groupGone()) signal('SIGKILL');
  }

  // A harness answering on our port that refuses this run's token. It is the one this app started earlier only when
  // harness.json names a process whose start time still matches (a reused pid does not).
  async function leftoverIsOurs() {
    const r = record.read();
    if (!r || !Number.isInteger(r.pid) || r.pid <= 0 || r.port !== port || typeof r.started !== 'string') return null;
    const now = await processStartTime(r.pid);
    return now && now === r.started ? r : null;
  }

  async function replaceLeftover() {
    for (let i = 0; i < LEFTOVER_WAIT_STEPS; i++) {
      if (stopped) return { ok: false, reason: 'stopped', detail: '' };
      await sleep(LEFTOVER_STEP_MS);
      if (!(await answering())) return null;  // it went by itself
    }
    const mineToStop = await leftoverIsOurs();
    if (!mineToStop) return { ok: false, reason: 'foreign', detail: `Another OpenZenBot is already running on port ${port}. Quit it and start again.` };
    if (stopped) return { ok: false, reason: 'stopped', detail: '' };
    await terminate(mineToStop.pid);
    record.remove();
    for (let i = 0; i < PORT_FREE_STEPS && await portInUse(port); i++) await sleep(STOP_STEP_MS);
    return null;
  }

  async function doStart() {
    if (stopped) return { ok: false, reason: 'stopped', detail: '' };
    // The token is this run's own: only a harness this run spawned can hold it, so it is sent to nothing else. A live
    // child of ours that answers is adopted; anything else answering is a leftover, never sent the token.
    if (child && !exited && await answering()) return { ok: true, adopted: true };
    if (await answering()) {
      const r = await replaceLeftover();
      if (r) return r;
    }
    if (await portInUse(port)) return { ok: false, reason: 'port-in-use', detail: `Port ${port} is in use by another program.` };
    if (stopped) return { ok: false, reason: 'stopped', detail: '' };
    launch();
    const c = child;
    let grace = GRACE_STEPS;
    while (!closed) {
      if (exited) {
        // gone, but its output may still be arriving: wait a little, never for ever
        if (grace-- <= 0) break;
        await sleep(GRACE_MS);
        continue;
      }
      // Nothing is sent with the bearer before our child has said it is listening: until then whatever answers on
      // the port may be a stray that took it first. After that, only an answer to our token counts.
      if (ready && (await whoAnswers(c)) === 'ours') {
        // a stop() that ran while /bots was out has closed the gate: the 200 must not open it again
        if (stopped || stopping) return { ok: false, reason: 'stopped', detail: '' };
        if (exited || child !== c) continue;
        started = true;
        gate.open(c);
        return { ok: true, adopted: false };
      }
      await sleep(POLL_MS);
    }
    flushAll();
    return { ok: false, reason: 'exited', detail: tail.slice(-TAIL_LINES).join('\n') };
  }

  function start() {
    if (!starting) starting = doStart().finally(() => { starting = null; });
    return starting;
  }

  async function stop() {
    stopped = true;
    const c = child;
    if (!c || exited) return;
    stopping = true;
    gate.close(c);  // from here nothing more is sent to it with the bearer
    await terminate(c.pid);
  }

  return {
    start,
    stop,
    onExit: cb => { exitCallbacks.push(cb); },
    get url() { return url; },
  };
}

// The port of a harness URL this app can serve itself: plain http on 127.0.0.1 with a port. Anything else is null.
function ownPort(url) {
  let u;
  try { u = new URL(String(url || '')); } catch { return null; }
  const port = Number(u.port);
  return u.protocol === 'http:' && u.hostname === '127.0.0.1' && Number.isInteger(port) && port > 0 ? port : null;
}

module.exports = { createHarness, rotateLog, ownPort };
