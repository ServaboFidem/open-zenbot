// The /unifi routes, one function per route. Built on createApi's `call(method, path, body, params)`.
// Every POST and PUT sends a JSON body; the API key is never returned by the harness.
const enc = encodeURIComponent;

export function createUnifiApi(call, { fetchBlob } = {}) {
  return {
    status: () => call('GET', '/unifi/status', undefined, undefined),
    saveSettings: patch => call('PUT', '/unifi/settings', patch),
    saveKey: key => call('PUT', '/unifi/key', { key }),
    forgetKey: () => call('DELETE', '/unifi/key'),
    testConnection: () => call('POST', '/unifi/test-connection', {}),
    refresh: () => call('POST', '/unifi/refresh', {}),
    cameraSnapshot: (cameraId, { highQuality = false, signal } = {}) => {
      if (typeof fetchBlob !== 'function') return Promise.resolve(null);
      return fetchBlob(
        `/unifi/cameras/${enc(cameraId)}/snapshot`,
        highQuality ? { high_quality: 'true' } : undefined,
        'image/jpeg',
        signal,
      );
    },
    events: ({ limit = 50, kind = '', unread = false } = {}) =>
      call('GET', '/unifi/events', undefined, { limit, ...(kind ? { kind } : {}), ...(unread ? { unread: 'true' } : {}) }),
    markRead: id => call('POST', `/unifi/events/${enc(id)}/read`, {}),
    markAllRead: () => call('POST', '/unifi/events/read-all', {}),
    testAlert: () => call('POST', '/unifi/test-alert', {}),
  };
}
