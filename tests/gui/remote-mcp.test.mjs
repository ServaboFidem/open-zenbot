import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = name => readFileSync(new URL(`../../src/gui/${name}`, import.meta.url), 'utf8');

test('Settings > MCP servers shows a prominent Add remote MCP server button in the upper right header', () => {
  const app = read('app.jsx');
  assert.ok(app.includes("settingsTab === 'mcps' && <Button appearance=\"primary\" size=\"large\""));
  assert.ok(app.includes('onClick={() => setRemoteMcpOpen(true)}>Add remote MCP server</Button>'));
  assert.ok(app.includes('<RemoteMcpDialog'));
  assert.ok(app.includes('api.removeRemoteMcp(m.name)'));
  assert.ok(app.includes('prev[m.name] && updated[m.name]'));
});

test('api.js exposes probe, add, update, and remove remote MCP endpoints', () => {
  const api = read('api.js');
  assert.ok(api.includes("probeRemoteMcp: body => post('/mcps/remote/probe', body)"));
  assert.ok(api.includes("addRemoteMcp: body => post('/mcps/remote', body)"));
  assert.ok(api.includes('updateRemoteMcp: (name, body) => patch(`/mcps/remote/${encodeURIComponent(name)}`, body)'));
  assert.ok(api.includes('removeRemoteMcp: name => del(`/mcps/remote/${encodeURIComponent(name)}`)'));
});

test('RemoteMcpDialog supports URL probing, Streamable HTTP / HTTP+SSE, bearer token prompt, connection test, and hint editing', () => {
  const dlg = read('RemoteMcpDialog.jsx');
  assert.ok(dlg.includes('Check server'));
  assert.ok(dlg.includes('Streamable HTTP'));
  assert.ok(dlg.includes('HTTP+SSE'));
  assert.ok(dlg.includes('Authentication required'));
  assert.ok(dlg.includes('Bearer token'));
  assert.ok(dlg.includes('Test connection'));
  assert.ok(dlg.includes('api.probeRemoteMcp'));
  assert.ok(dlg.includes('api.addRemoteMcp'));
  assert.ok(dlg.includes('export function RemoteMcpUseEditor'));
  assert.ok(dlg.includes('Edit hint'));
  assert.ok(dlg.includes('Save hint'));
  assert.ok(dlg.includes('ctx.api.updateRemoteMcp'));
  assert.ok(dlg.includes("setToken('')"));
  assert.ok(dlg.includes('reqSeq.current'));
});
