// Pure helpers and API client for PromptTuner (approval-gated bot prompt refinements while ZenBot dreams).

export const PROMPT_TUNER_PRIVACY =
  'Reads the messages you typed in quiet one-to-one bot conversations along with that bot\u2019s current instructions (filtered for secrets), and counts from the activity log which servers each bot used, using PromptTuner\u2019s model or your dreaming model. No bot prompt or server list is ever changed until you review and approve a suggestion below.';

export function serverCardLine(item) {
  return item?.mcp ? `Adds server: ${item.mcp}` : '';
}

export function serverSourceLine(item) {
  if (item?.source === 'evidence') return 'From your usage';
  if (item?.source === 'judgement') return 'From your conversations';
  return '';
}

export function promptTunerApi(call) {
  const enc = encodeURIComponent;
  return {
    status: () => call('GET', '/prompttuner/status'),
    saveSettings: ({ enabled }) => call('PUT', '/prompttuner/settings', { enabled: !!enabled }),
    runNow: () => call('POST', '/prompttuner/run', {}),
    suggestions: () => call('GET', '/prompttuner/suggestions'),
    approve: (id, addition = null) =>
      call('POST', `/prompttuner/suggestions/${enc(id)}/approve`, addition !== null ? { addition } : {}),
    reject: id => call('POST', `/prompttuner/suggestions/${enc(id)}/reject`, {}),
  };
}

export function promptTunerErrorLine(status) {
  if (!status?.error) return '';
  if (status.error === 'unreachable') return 'PromptTuner\u2019s model could not be reached. Trying again tomorrow.';
  if (status.error === 'model_provider') return 'PromptTuner\u2019s model provider refused the request. Check its key and limits. Trying again tomorrow.';
  if (status.error === 'store') return 'A prompt suggestion could not be saved. Trying again tomorrow.';
  return `PromptTuner error: ${status.error}.`;
}

export function promptTunerStatusLine(status) {
  if (!status) return '';
  if (!status.enabled) return 'Off.';
  if (status.why_not) return status.why_not;
  const parts = [];
  if (status.pending > 0) {
    parts.push(`${status.pending} ${status.pending === 1 ? 'suggestion' : 'suggestions'} waiting for your approval`);
  } else {
    parts.push('No pending suggestions');
  }
  const servers = status.waiting_servers > 0 ? status.waiting_servers : 0;
  const quiet = (status.waiting || 0) - servers;
  if (quiet > 0) {
    parts.push(`${quiet} quiet ${quiet === 1 ? 'conversation' : 'conversations'} waiting`);
  }
  if (servers > 0) {
    parts.push(`${servers} server ${servers === 1 ? 'suggestion' : 'suggestions'} ready`);
  }
  if (status.last_pass_at) {
    parts.push(`last checked ${status.last_pass_at.replace('T', ' ').slice(0, 16)} UTC`);
  }
  return parts.join(' \u00b7 ');
}
