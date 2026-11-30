// The activity side panel beside the chat collapses to a narrow rail and expands
// again, mirroring the design pane's collapse pattern (.design-pane:not(.open)).
// The panel has no DOM tests; these pin the collapsed behavior in app.jsx and styles.css.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const app = readFileSync(new URL('../../src/gui/app.jsx', import.meta.url), 'utf8');
const css = readFileSync(new URL('../../src/gui/styles.css', import.meta.url), 'utf8');

// the collapsed rail asides, one each in the room and the bot conversation layouts
const rails = app.match(/<aside className="task-panel activity-side" aria-label="Activity">.*?<\/aside>/g) || [];

test('the activity panel starts open beside the chat', () => {
  assert.ok(app.includes('const [activityOpen, setActivityOpen] = useState(true);'));
});

test('collapsing hides the feed and leaves a rail with a show control', () => {
  assert.equal(rails.length, 2);
  for (const rail of rails) {
    assert.ok(!rail.includes('ActivityFeed'), 'the rail carries no feed');
    assert.ok(rail.includes('aria-label="Show activity"'), 'the rail can be expanded');
    assert.ok(rail.includes('setActivityOpen(true)'), 'showing sets the panel open');
  }
});

test('the show control is present in both the room and the bot layouts', () => {
  assert.equal(app.split('aria-label="Show activity"').length - 1, 2);
  assert.equal(app.split('setActivityOpen(true)').length - 1, 2);
});

test('expanding brings the feed back with a hide control', () => {
  assert.equal(app.split('<aside className="task-panel activity-side open">').length - 1, 2);
  assert.equal(app.split('aria-label="Hide activity"').length - 1, 2);
  assert.equal(app.split('setActivityOpen(false)').length - 1, 2);
  assert.equal(app.split('<ActivityFeed').length - 1, 2);
});

test('the collapse and expand controls use the design pane rail icons', () => {
  assert.ok(app.includes('PanelRightContract20Regular') && app.includes('PanelRightExpand20Regular'));
  assert.ok(app.includes('<PanelRightContract20Regular/>} aria-label="Hide activity"'));
  assert.ok(app.includes('<PanelRightExpand20Regular/>} aria-label="Show activity"'));
});

test('the collapsed panel narrows to a rail in the conversation layout', () => {
  assert.ok(css.includes('collapsible activity side panel; collapsed is a narrow rail'));
  assert.ok(css.includes('.task-panel.activity-side:not(.open){'));
  assert.ok(css.includes('.conversation-layout:has(>.activity-side:not(.open))'));
});

test('the collapsed rail gives way on narrow screens', () => {
  assert.ok(css.includes('@media(max-width:1023px){.task-panel.activity-side:not(.open){display:none}}'));
});
