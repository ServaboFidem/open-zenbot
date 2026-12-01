// The /tailscale and /phones routes, one function per route. Built on createApi's `call(method, path, body, params)`.
// No route returns a phone's credential: a paired phone gets it once, from the pairing itself.
export function createPhoneApi(call) {
  return {
    status: () => call('GET', '/tailscale/status'),
    serve: on => call('PUT', '/tailscale/serve', { on }),
    setPort: port => call('PUT', '/tailscale/port', { port }),
    list: () => call('GET', '/phones'),
    makeCode: () => call('POST', '/phones/pairing', {}),
    voidCode: () => call('DELETE', '/phones/pairing'),
    revoke: id => call('DELETE', `/phones/${encodeURIComponent(id)}`),
    revokeAll: () => call('POST', '/phones/revoke-all', {}),
  };
}
