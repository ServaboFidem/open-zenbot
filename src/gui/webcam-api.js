// HTTP client for the /webcam endpoints on the harness.
const enc = encodeURIComponent;

export function createWebcamApi(call, { fetchBlob } = {}) {
  return {
    status: () => call('GET', '/webcam/status'),
    saveSettings: patch => call('PUT', '/webcam/settings', patch),
    devices: () => call('GET', '/webcam/devices'),
    downloadModels: () => call('POST', '/webcam/models/download', {}),
    removeModels: () => call('DELETE', '/webcam/models'),
    detect: () => call('POST', '/webcam/detect', {}),
    snapshotBlob: ({ annotated = true, fresh = true, signal } = {}) => {
      if (typeof fetchBlob !== 'function') {
        throw new Error('Snapshot loading is not available in this client.');
      }
      return fetchBlob(
        '/webcam/snapshot',
        { annotated: annotated ? 'true' : 'false', fresh: fresh ? 'true' : 'false' },
        'image/jpeg',
        signal,
      );
    },
    memoryPeople: () => call('GET', '/webcam/memory-people'),
    faces: () => call('GET', '/webcam/faces'),
    enrollFace: ({ name, person_id, image_b64, memory_person }) => call('POST', '/webcam/faces/enroll', {
      name,
      ...(person_id ? { person_id } : {}),
      ...(image_b64 ? { image_b64 } : {}),
      ...(memory_person !== undefined ? { memory_person } : {}),
    }),
    linkFace: (personId, memory_person) => call('PUT', `/webcam/faces/${enc(personId)}/link`, { memory_person }),
    deleteFace: personId => call('DELETE', `/webcam/faces/${enc(personId)}`),
    events: ({ limit = 50, kind = '', unread = false } = {}) => call('GET', '/webcam/events', undefined, {
      limit,
      ...(kind ? { kind } : {}),
      ...(unread ? { unread: 'true' } : {}),
    }),
    markRead: id => call('POST', `/webcam/events/${enc(id)}/read`, {}),
    markAllRead: () => call('POST', '/webcam/events/read-all', {}),
    testGreeting: (name = '') => call('POST', '/webcam/test-greeting', { name }),
    greetingAudioBlob: (eventId, { signal } = {}) => {
      if (typeof fetchBlob !== 'function') {
        throw new Error('Audio playback is not available in this client.');
      }
      return fetchBlob(`/webcam/events/${enc(eventId)}/audio`, undefined, 'audio/wav', signal);
    },
  };
}
