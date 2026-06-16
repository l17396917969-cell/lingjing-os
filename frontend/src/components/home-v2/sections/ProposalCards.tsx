import { useState } from 'react';
import { CheckCircle, XCircle, Loader2, AlertTriangle } from 'lucide-react';
import type { ActionProposal } from '@/hooks/useIntentSubmit';

const STATUS_CONFIG = {
  pending_approval: { label: '待拍板', cls: 'pj-proposal-status--pending' },
  approved:         { label: '已确认', cls: 'pj-proposal-status--approved' },
  rejected:         { label: '已否决', cls: 'pj-proposal-status--rejected' },
  mock_executed:    { label: '执行中', cls: 'pj-proposal-status--executing' },
};

interface ProposalCardProps {
  proposal: ActionProposal;
  onApprove: (id: string) => Promise<void>;
  onReject: (id: string) => Promise<void>;
}

function ProposalCard({ proposal, onApprove, onReject }: ProposalCardProps) {
  const [busy, setBusy] = useState<'approve' | 'reject' | null>(null);
  const isPending = proposal.status === 'pending_approval';
  const cfg = STATUS_CONFIG[proposal.status] ?? STATUS_CONFIG.pending_approval;

  const handleApprove = async () => {
    if (!isPending || busy) return;
    setBusy('approve');
    await onApprove(proposal.id);
    setBusy(null);
  };

  const handleReject = async () => {
    if (!isPending || busy) return;
    setBusy('reject');
    await onReject(proposal.id);
    setBusy(null);
  };

  return (
    <div className={`pj-proposal-card pj-proposal-card--${proposal.status}`}>
      <div className="pj-proposal-header">
        <span className="pj-proposal-title">{proposal.title}</span>
        <span className={`pj-proposal-status ${cfg.cls}`}>{cfg.label}</span>
      </div>

      <p className="pj-proposal-desc">{proposal.description}</p>

      <div className="pj-proposal-meta">
        <div className="pj-proposal-meta-row">
          <span className="pj-proposal-meta-label">原因</span>
          <span className="pj-proposal-meta-val">{proposal.reason}</span>
        </div>
        <div className="pj-proposal-meta-row pj-proposal-meta-row--risk">
          <AlertTriangle size={11} />
          <span className="pj-proposal-meta-val">{proposal.risk}</span>
        </div>
      </div>

      {isPending && (
        <div className="pj-proposal-actions">
          <button
            type="button"
            className="pj-proposal-btn pj-proposal-btn--confirm"
            onClick={handleApprove}
            disabled={busy !== null}
          >
            {busy === 'approve' ? <Loader2 size={13} className="pj-stepflow-spin" /> : <CheckCircle size={13} />}
            确认
          </button>
          <button
            type="button"
            className="pj-proposal-btn pj-proposal-btn--reject"
            onClick={handleReject}
            disabled={busy !== null}
          >
            {busy === 'reject' ? <Loader2 size={13} className="pj-stepflow-spin" /> : <XCircle size={13} />}
            否决
          </button>
        </div>
      )}

      {proposal.status === 'mock_executed' && (
        <div className="pj-proposal-receipt">✓ 采购跟单助手已接手，正在跟进补货进度</div>
      )}
      {proposal.status === 'rejected' && (
        <div className="pj-proposal-receipt pj-proposal-receipt--rejected">已否决，本次不处理</div>
      )}
    </div>
  );
}

interface ProposalCardsProps {
  proposals: ActionProposal[];
  onApprove: (id: string) => Promise<void>;
  onReject: (id: string) => Promise<void>;
}

export default function ProposalCards({ proposals, onApprove, onReject }: ProposalCardsProps) {
  if (proposals.length === 0) return null;

  const pending = proposals.filter(p => p.status === 'pending_approval').length;

  return (
    <section className="pj-proposals-section" aria-label="待你拍板的处理建议">
      <div className="pj-proposals-header">
        <span className="pj-proposals-title">待你拍板</span>
        {pending > 0 && <span className="pj-proposals-badge">{pending}</span>}
      </div>
      <div className="pj-proposals-list">
        {proposals.map(p => (
          <ProposalCard key={p.id} proposal={p} onApprove={onApprove} onReject={onReject} />
        ))}
      </div>
    </section>
  );
}
