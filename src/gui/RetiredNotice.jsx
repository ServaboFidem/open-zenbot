import React from 'react';
import { Button } from '@fluentui/react-components';
import { retiredLines } from './retired-models.js';

// The models ZenBot moved off because OpenRouter no longer offers them: one plain-text paragraph per retired model
// and Dismiss (POST /settings/models/retired/ack). Shown on the Overview and at the top of Settings > Models > Jobs.
export function RetiredNotice({ moves, onDismiss }) {
  const lines = retiredLines(moves);
  if (!lines.length) return null;
  return <div className="storage-warning od-row-top" role="status">
    <div className="od-field od-fill">{lines.map((line, i) => <p key={i}>{line}</p>)}</div>
    <Button appearance="subtle" onClick={onDismiss}>Dismiss</Button>
  </div>;
}
