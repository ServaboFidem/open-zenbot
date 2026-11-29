// Reads a text/event-stream body from a fetch Response. EventSource cannot send the
// Authorization header, so streams go through fetch and this parser. Only `data:` lines
// matter here; comments and event:, id:, retry: lines are ignored. An event ends at a blank
// line; line ends may be LF, CRLF or a lone CR. An abort ends the promise without an error.
export async function readEvents(response, onData, signal) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const onAbort = () => { reader.cancel().catch(() => {}); };
  if (signal) { if (signal.aborted) onAbort(); else signal.addEventListener('abort', onAbort, { once: true }); }
  let buffer = ''; let data = [];
  const line = text => {
    if (text === '') { if (data.length) { const d = data.join('\n'); data = []; onData(d); } return; }
    if (text.startsWith(':')) return;
    const i = text.indexOf(':');
    const field = i < 0 ? text : text.slice(0, i);
    if (field !== 'data') return;
    let value = i < 0 ? '' : text.slice(i + 1);
    if (value.startsWith(' ')) value = value.slice(1);
    data.push(value);
  };
  const feed = chunk => {
    buffer += chunk;
    for (;;) {
      const m = /\r\n|\n|\r/.exec(buffer);
      if (!m) return;
      // a lone CR at the very end may be the first half of CRLF: wait for more
      if (m[0] === '\r' && m.index === buffer.length - 1) return;
      line(buffer.slice(0, m.index));
      buffer = buffer.slice(m.index + m[0].length);
    }
  };
  try {
    for (;;) {
      if (signal?.aborted) return;
      let r;
      try { r = await reader.read(); } catch (e) { if (signal?.aborted) return; throw e; }
      if (r.done) break;
      feed(decoder.decode(r.value, { stream: true }));
    }
    feed(decoder.decode());
    if (buffer.endsWith('\r')) line(buffer.slice(0, -1));
  } finally {
    signal?.removeEventListener?.('abort', onAbort);
    try { await reader.cancel(); } catch { /* already closed */ }
  }
}
