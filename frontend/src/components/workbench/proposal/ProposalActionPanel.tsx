/**
 * ProposalActionPanel — 通用 proposal 处置面板。
 *
 * 所有 category 统一使用此组件。UI 行为全部从 ProposalActionVM.disposition 读取，零 category 分支。
 * PO 明细由调用方通过 DraftPODetails 在外层组合。
 */
import { CheckCircle, XCircle, Wrench, Loader2 } from 'lucide-react';
import type { ProposalActionVM } from './proposalVm';
import ProposalFlowPanel from '@/components/flow/ProposalFlowPanel';

interface Props {
  vm: ProposalActionVM;
  /** 审批操作中（按钮禁用 + loading） */
  busy?: boolean;
  /** 确认回调 */
  onApprove?: () => void;
  /** 否决回调 */
  onReject?: () => void;
  /** 替代件回调（仅 disposition.showAlternatives 为 true 时显示） */
  onAlternatives?: () => void;
}

const STATUS_LABELS: Record<string, string> = {
  pending_approval: '待审批',
  pending: '待审批',
  approved: '已确认',
  mock_executed: '执行中',
  rejected: '已否决',
};

export default function ProposalActionPanel({ vm, busy, onApprove, onReject, onAlternatives }: Props) {
  const isDone = vm.status === 'mock_executed' || vm.status === 'approved' || vm.status === 'rejected';
  const statusLabel = STATUS_LABELS[vm.status] || vm.status;

  return (
    <div className={`pj-dpo-card pj-dpo-card--${vm.status}`}>
      {/* ── Header: title + status badge ── */}
      <div className="pj-dpo-header">
        <div>
          <span className="pj-dpo-part">{vm.title}</span>
          <span className="pj-dpo-id">{vm.id}</span>
        </div>
        <span className={`pj-dpo-status pj-dpo-status--${vm.status}`}>
          {statusLabel}
        </span>
      </div>

      {/* ── System recommendation ── */}
      {vm.recommendation && (
        <p style={{ fontSize: 13, color: 'var(--theme-text-secondary)', margin: '0 0 12px 0', lineHeight: 1.5 }}>
          {vm.recommendation}
        </p>
      )}

      {/* ── Context facts ── */}
      {vm.contextFacts.length > 0 && (
        <div className="pj-dpo-meta-grid">
          {vm.contextFacts.map((f, i) => (
            <div className="pj-dpo-meta-item" key={i}>
              <span className="pj-dpo-meta-label">{f.label}</span>
              <span className="pj-dpo-meta-val">{f.value}</span>
            </div>
          ))}
        </div>
      )}

      {/* ── DAG workflow visualization ── */}
      {vm.workflowId && (
        <div className="mt-3">
          <ProposalFlowPanel
            workflowId={vm.workflowId}
            trackingSteps={vm.tracking?.steps ?? []}
            currentStep={vm.tracking?.current_step}
            receipt={vm.executionReceipt as any}
          />
        </div>
      )}

      {/* ── Actions: confirm / reject / alternatives ── */}
      {!isDone && (
        <div className="pj-dpo-actions">
          <button
            type="button"
            className="pj-dpo-btn pj-dpo-btn--confirm"
            disabled={busy}
            onClick={onApprove}
          >
            {busy ? <Loader2 size={13} className="pj-stepflow-spin" /> : <CheckCircle size={13} />}
            {vm.disposition.confirmLabel}
          </button>
          <button
            type="button"
            className="pj-dpo-btn pj-dpo-btn--reject"
            disabled={busy}
            onClick={onReject}
          >
            {busy ? <Loader2 size={13} className="pj-stepflow-spin" /> : <XCircle size={13} />}
            {vm.disposition.rejectLabel}
          </button>
          {vm.disposition.showAlternatives && onAlternatives && (
            <button type="button" className="pj-dpo-btn pj-dpo-btn--alt" onClick={onAlternatives}>
              <Wrench size={13} /> 申请替代件
            </button>
          )}
        </div>
      )}

      {/* ── Receipt: approved / mock_executed ── */}
      {(vm.status === 'mock_executed' || vm.status === 'approved') && (
        <p className="pj-dpo-receipt pj-dpo-receipt--approved">
          <CheckCircle size={13} /> {vm.disposition.receiptApproved}
        </p>
      )}

      {/* ── Receipt: rejected ── */}
      {vm.status === 'rejected' && (
        <div className="pj-dpo-receipt pj-dpo-receipt--rejected">
          <XCircle size={13} /> {vm.disposition.receiptRejected}
        </div>
      )}
    </div>
  );
}
