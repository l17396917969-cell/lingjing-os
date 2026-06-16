import { useEffect, useState } from 'react';
import { CheckCircle, Loader2 } from 'lucide-react';

const DEBUG_SERVER_URL = 'data:text/plain;base64,bm9vcA==';
const DEBUG_SESSION_ID = 'homepage-missing-data';

interface ReceiptBarProps {
  text: string;
  onDone: () => void;
}

export default function ReceiptBar({ text, onDone }: ReceiptBarProps) {
  const [phase, setPhase] = useState<'receiving' | 'done'>('receiving');

  useEffect(() => {
    // #region debug-point B:receipt-mounted
    fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'B', location: 'ReceiptBar.tsx:16', msg: '[DEBUG] receipt mounted', data: { text }, ts: Date.now() }) }).catch(() => {});
    // #endregion
    const t1 = window.setTimeout(() => setPhase('done'), 1800);
    const t2 = window.setTimeout(() => {
      // #region debug-point B:receipt-timeout
      fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'B', location: 'ReceiptBar.tsx:20', msg: '[DEBUG] receipt timeout fires onDone', data: { text }, ts: Date.now() }) }).catch(() => {});
      // #endregion
      onDone();
    }, 3200);
    return () => { window.clearTimeout(t1); window.clearTimeout(t2); };
  }, [onDone]);

  return (
    <div className={`pj-hv3-receipt-bar pj-hv3-receipt-bar--${phase}`} role="status" aria-live="polite">
      <span className="pj-hv3-receipt-bar-icon" aria-hidden="true">
        {phase === 'receiving'
          ? <Loader2 size={13} className="pj-hv3-receipt-spinning" />
          : <CheckCircle size={13} />}
      </span>
      <span className="pj-hv3-receipt-bar-text">{text}</span>
    </div>
  );
}
