import { useEffect, useMemo, useRef, useState } from 'react';
import { keepShownPage, pageFor, picksFor, shownPageFor, siteVersions, withPicks, withShownPage } from '../design.js';
import { dropMissing, dropStale, EMPTY as NO_DESIGN_CHANGES, HOLD as HOLD_FOR_CHANGES, holdsSend, pendingFor, withPending } from '../design-edits.js';

/**
 * Manages Design Studio per-conversation state: design systems, element picks,
 * active page selection, and unsaved direct edits / tweaks.
 */
export function useDesignPaneState({ api, page, mode, bot, conv, online, setNotice }) {
  const [designSystems, setDesignSystems] = useState([]);
  const shownRecord = conv && conv.botId === bot?.id ? conv.record : null;
  const revisions = useMemo(() => (bot?.studio ? siteVersions(shownRecord) : []), [bot?.studio, shownRecord]);
  const newestRev = revisions.at(-1);
  const newestKey = newestRev?.key;
  const designConv = conv && conv.botId === bot?.id ? conv.record?.id || '' : '';

  const [picksByConv, setPicksByConv] = useState({});
  const picks = picksFor(picksByConv, designConv, newestKey);
  const setPicks = next => setPicksByConv(m => withPicks(m, designConv, newestKey, next));
  useEffect(() => { setPicksByConv(m => dropStale(m, designConv, newestKey)); }, [designConv, newestKey]);

  const [designPageByConv, setDesignPageByConv] = useState({});
  const paneDesignPage = shownPageFor(designPageByConv, designConv, newestKey, newestRev?.pages, newestRev?.by) ?? newestRev?.page;
  const setPaneDesignPage = p => setDesignPageByConv(m => withShownPage(m, designConv, newestKey, p));
  const keepPaneDesignPage = (design, version, p, by) => setDesignPageByConv(m => keepShownPage(m, designConv, design, version, p, by));
  const designPage = newestRev ? pageFor(newestRev, paneDesignPage) : undefined;

  const [designChangesByConv, setDesignChangesByConv] = useState({});
  const changesHeld = pendingFor(designChangesByConv, designConv, newestKey);
  const newestPages = newestRev?.pages;
  const designChanges = useMemo(
    () => (changesHeld === NO_DESIGN_CHANGES ? changesHeld : dropMissing(changesHeld, newestPages || [])),
    [changesHeld, newestPages],
  );
  const setDesignChanges = p => setDesignChangesByConv(m => withPending(m, designConv, newestKey, p));
  useEffect(() => { setDesignChangesByConv(m => dropStale(m, designConv, newestKey)); }, [designConv, newestKey]);

  const [revealDesign, setRevealDesign] = useState(0);
  const holdForChanges = () => { setNotice(HOLD_FOR_CHANGES); setRevealDesign(k => k + 1); };
  const sendHeld = holdsSend(designChanges);
  const sendHeldRef = useRef(sendHeld);
  sendHeldRef.current = sendHeld;

  useEffect(() => {
    if (page === 'Conversation' && mode === 'bot' && bot?.studio && online) {
      api.designSystems().then(setDesignSystems, () => setDesignSystems([]));
    }
  }, [api, page, mode, bot?.id, bot?.studio, online]);

  return {
    designSystems,
    revisions,
    newestRev,
    newestKey,
    designConv,
    picks,
    setPicks,
    paneDesignPage,
    setPaneDesignPage,
    keepPaneDesignPage,
    designPage,
    designChanges,
    setDesignChanges,
    revealDesign,
    holdForChanges,
    sendHeld,
    sendHeldRef,
  };
}
