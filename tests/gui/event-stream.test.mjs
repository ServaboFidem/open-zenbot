// readEvents: the text/event-stream parser that replaces EventSource (which cannot send a header).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readEvents } from '../../src/gui/event-stream.js';

function responseOf(chunks) {
  const enc = new TextEncoder();
  let i = 0;
  const body = new ReadableStream({
    pull(c) { if (i < chunks.length) c.enqueue(enc.encode(chunks[i++])); else c.close(); },
  });
  return { body };
}
async function parse(chunks) {
  const got = [];
  await readEvents(responseOf(chunks), t => got.push(t), new AbortController().signal);
  return got;
}

test('chunks split mid-line and mid-event give the same events', async () => {
  const whole = 'data: {"a":1}\n\ndata: {"b":2}\n\n';
  const expected = await parse([whole]);
  assert.deepEqual(expected, ['{"a":1}', '{"b":2}']);
  for (let cut = 1; cut < whole.length; cut++) assert.deepEqual(await parse([whole.slice(0, cut), whole.slice(cut)]), expected, `cut at ${cut}`);
  assert.deepEqual(await parse([...whole]), expected);
});

test('several data lines join with a newline', async () => {
  assert.deepEqual(await parse(['data: a\ndata: b\n\n']), ['a\nb']);
});

test('comments and other fields give nothing', async () => {
  assert.deepEqual(await parse([': ping\n\n']), []);
  assert.deepEqual(await parse(['event: x\nid: 4\nretry: 100\n\n']), []);
  assert.deepEqual(await parse([': ping\ndata: ok\nevent: x\n\n']), ['ok']);
});

test('CRLF line ends parse, also split between the CR and the LF', async () => {
  assert.deepEqual(await parse(['data: a\r\n\r\ndata: b\r\n\r\n']), ['a', 'b']);
  assert.deepEqual(await parse(['data: a\r', '\n\r', '\ndata: b\r\n\r\n']), ['a', 'b']);
});

test('an event with no blank line at the end is not delivered', async () => {
  assert.deepEqual(await parse(['data: a\n\ndata: half']), ['a']);
});

test('an abort ends the promise without an error', async () => {
  const ac = new AbortController();
  const body = new ReadableStream({ pull() { return new Promise(() => {}); }, cancel() {} });
  const p = readEvents({ body }, () => {}, ac.signal);
  setTimeout(() => ac.abort(), 5);
  await p;
});
