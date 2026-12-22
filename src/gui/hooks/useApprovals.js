import { useEffect, useRef, useState } from 'react';
import { keepDeferred, nextApproval, readOrder } from '../approval-dialog.js';

/**
 * Manages approval list polling, out-of-order read protection, deferral, and dialog selection.
 */
export function useApprovals({ api, page, harnessStatus, online, guard }) {
  const [approvals, setApprovals] = useState([]);
  const approvalReads = useRef(null);
  if (!approvalReads.current) approvalReads.current = readOrder();
  const readApprovals = () => {
    const n = approvalReads.current.start();
    return api.approvals().then(list => {
      if (approvalReads.current.accept(n)) setApprovals(list);
    });
  };
  const [deferred, setDeferred] = useState([]);
  const [deciding, setDeciding] = useState(false);
  const decidingRef = useRef(false);

  const pending = approvals.filter(a => a.state === 'pending');
  const asking = page === 'Approvals' ? null : nextApproval(approvals, deferred);

  useEffect(() => {
    if (harnessStatus !== 'online') return;
    const t = setInterval(() => { readApprovals().catch(() => {}); }, 5000);
    return () => clearInterval(t);
  }, [harnessStatus]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { setDeferred(d => keepDeferred(d, approvals)); }, [approvals]);
  useEffect(() => { if (page === 'Approvals' && online) guard(() => readApprovals(), { quiet: true }); }, [page, online]); // eslint-disable-line react-hooks/exhaustive-deps

  return {
    approvals,
    setApprovals,
    approvalReads,
    readApprovals,
    deferred,
    setDeferred,
    deciding,
    setDeciding,
    decidingRef,
    pending,
    asking,
  };
}
