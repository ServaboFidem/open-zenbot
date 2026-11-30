import React, { useState } from 'react';
import { signedFrameUrl, withFragment } from './design.js';
import { signUrl } from './url-sign.js';

// One preview frame of a design page. Its address is signed once, when the frame is made, so a pane left open for
// hours never holds a lapsed signature: the parent keys this component by the unsigned address, so a new page or
// version makes a new frame (and a new signature). A fragment goes on after the signature; changing only the
// fragment moves the same frame to it without reloading.
export default function PreviewFrame({ unsigned, hash = '', frameRef, onLoad, title }) {
  const [signed] = useState(() => signedFrameUrl(unsigned, signUrl));
  return <iframe ref={frameRef} className="design-frame" sandbox="allow-scripts" src={withFragment(signed, hash)} onLoad={onLoad} title={title}/>;
}
