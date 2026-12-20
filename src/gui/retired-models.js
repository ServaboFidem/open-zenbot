// The notice of models ZenBot moved off because OpenRouter no longer offers them (`GET /settings/models/retired`).
// One paragraph per retired model, plain text only. The harness's labels are "Chat model", "Summary model",
// "Decision model", "Dreaming model", "Image generation", "Read aloud" and "bot <name>".

const DREAM_OFF = 'Dreaming is off until you pick a model on Settings > Memory > Dreaming. '
  + 'SkillTuner stops too unless it has a model of its own.';

const name = label => String(label ?? '').replace(/^bot /, '');

// "A", "A and B", "A, B and C"
export function joinNames(names) {
  if (names.length < 2) return names.join('');
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

// The moves from the route's answer; anything else is no move.
export const retiredMoves = answer => (Array.isArray(answer?.moves) ? answer.moves : []);

function sentences(moved) {
  const groups = []; // in the order each first appears
  const byTo = new Map();
  let removed = null;
  for (const m of Array.isArray(moved) ? moved : []) {
    if (!m || typeof m !== 'object') continue;
    const label = name(m.label);
    if (!label) continue;
    if ((m.how === 'successor' || m.how === 'default') && m.to) {
      if (!byTo.has(m.to)) { const g = { kind: 'to', to: m.to, names: [] }; byTo.set(m.to, g); groups.push(g); }
      byTo.get(m.to).names.push(label);
    } else if (m.how === 'removed') {
      if (!removed) { removed = { kind: 'removed', names: [] }; groups.push(removed); }
      removed.names.push(label);
    } else if (m.how === 'chat') {
      groups.push({ kind: 'line', text: `${label} now uses the chat model.` });
    } else if (m.how === 'cleared') {
      groups.push({ kind: 'line', text: DREAM_OFF });
    } else if (m.how === 'off') {
      groups.push({ kind: 'line', text: `${label} is off until you pick a model on Settings > Models > Jobs.` });
    }
  }
  return groups.map(g => {
    if (g.kind === 'to') return `ZenBot moved ${joinNames(g.names)} to ${g.to}.`;
    if (g.kind === 'removed') return `${joinNames(g.names)} now ${g.names.length === 1 ? 'uses' : 'use'} the chat model.`;
    return g.text;
  });
}

// One paragraph per move: which model OpenRouter dropped, then what ZenBot moved where.
export function retiredLines(moves) {
  if (!Array.isArray(moves)) return [];
  return moves
    .filter(m => m && typeof m === 'object' && typeof m.model === 'string' && m.model)
    .map(m => [`OpenRouter no longer offers ${m.model}.`, ...sentences(m.moved)].join(' '));
}
