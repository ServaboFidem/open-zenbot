import React, { useState } from 'react';
import { Dropdown, Option } from '@fluentui/react-components';
import { compareDefaults, NOT_IN_VERSION } from './design-edits.js';
import PreviewFrame from './PreviewFrame';

// Compare: the same page in two site versions side by side, each with its own Version dropdown (left the previous
// version, right the newest at first). Both are the ordinary closed preview; the pane sends them nothing, so no pick,
// edit or tweak reaches them. A version without the page says so in place of its frame. Each frame signs its
// address when it is made (PreviewFrame).
export default function DesignCompare({ revisions, addressFor, label, page }) {
  const [keys, setKeys] = useState(() => compareDefaults(revisions));
  const side = (i, name) => {
    const r = revisions.find(x => x.key === keys[i]) || revisions.at(-1);
    const has = (r.pages || []).includes(page);
    return <div className="design-compare-side od-stack" key={i}>
      <Dropdown className="design-version" aria-label={`${name} version`} value={label(r)} selectedOptions={[r.key]} onOptionSelect={(e, d) => d.optionValue && setKeys(now => now.map((x, j) => j === i ? d.optionValue : x))}>{[...revisions].reverse().map(x => <Option key={x.key} value={x.key} text={label(x)}>{label(x)}</Option>)}</Dropdown>
      {has
        ? <PreviewFrame key={`${r.key}/${page}`} unsigned={addressFor(r, page)} title={`${name}: ${page}, version ${r.version}`}/>
        : <p className="design-note">{NOT_IN_VERSION(r.version)}</p>}
    </div>;
  };
  return <div className="design-compare">{side(0, 'Left')}{side(1, 'Right')}</div>;
}
