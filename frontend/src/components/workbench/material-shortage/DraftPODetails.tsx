/**
 * DraftPODetails — PO 专属明细区（供应商、数量、单价、逾期告警、恢复预测等）。
 *
 * 由 DraftPOCard 在 ProposalActionPanel 下方渲染，仅当 disposition.showPODetails 为 true 时显示。
 * 不包含任何 category 分支判断 —— 数据本身自然区分了不同 category 展示内容。
 */
import { AlertTriangle } from 'lucide-react';
import type { DraftPO, RecoverySim, POStatus } from './DraftPOCard';
import type { CategoryDisposition } from '../proposal/proposalVm';

interface Props {
  po: DraftPO;
  recovery: RecoverySim | null;
  status: POStatus;
  disposition: CategoryDisposition;
}

export default function DraftPODetails({ po, recovery, status, disposition }: Props) {
  if (!disposition.showPODetails) return null;

  const isPending = status === 'pending_approval' || status === 'pending';

  return (
    <>
      {/* ── 逾期告警 ── */}
      {po.days_overdue != null && (
        <div className="pj-dpo-overdue-banner">
          <AlertTriangle size={13} />
          <span>已逾期 <strong>{po.days_overdue}</strong> 天</span>
          {po.supplier_on_time_rate != null && (
            <span className="pj-dpo-overdue-rate">
              供应商准时率 {Math.round(po.supplier_on_time_rate * 100)}%
            </span>
          )}
        </div>
      )}

      {/* ── PO 关键数字 ── */}
      <div className="pj-dpo-meta-grid">
        <div className="pj-dpo-meta-item">
          <span className="pj-dpo-meta-label">供应商</span>
          <span className="pj-dpo-meta-val">{po.supplier_name ?? '待确认'}</span>
        </div>
        {po.quantity != null && (
          <div className="pj-dpo-meta-item">
            <span className="pj-dpo-meta-label">数量</span>
            <span className="pj-dpo-meta-val">{po.quantity} 件</span>
          </div>
        )}
        {po.unit_price != null && (
          <div className="pj-dpo-meta-item">
            <span className="pj-dpo-meta-label">单价</span>
            <span className="pj-dpo-meta-val">¥{po.unit_price}</span>
          </div>
        )}
        {po.price_premium_pct != null && (
          <div className="pj-dpo-meta-item">
            <span className="pj-dpo-meta-label">溢价</span>
            <span className="pj-dpo-meta-val pj-dpo-meta-val--warn">+{po.price_premium_pct}%</span>
          </div>
        )}
        {po.estimated_delivery && (
          <div className="pj-dpo-meta-item">
            <span className="pj-dpo-meta-label">预计到货</span>
            <span className="pj-dpo-meta-val">{po.estimated_delivery}</span>
          </div>
        )}
        {po.total_amount != null && (
          <div className="pj-dpo-meta-item">
            <span className="pj-dpo-meta-label">总额</span>
            <span className="pj-dpo-meta-val">¥{po.total_amount}</span>
          </div>
        )}
      </div>

      {/* ── 催单 / 备注建议 ── */}
      {po.notes && (
        <p className="pj-dpo-expedite-note">{po.notes}</p>
      )}

      {/* ── 恢复预测（仅缺料场景有数据） ── */}
      {recovery && isPending && (
        <div className="pj-dpo-recovery">
          <p className="pj-dpo-recovery-title">恢复预测</p>
          <div className="pj-dpo-timeline">
            {recovery.timeline.map((t, i) => (
              <div key={i} className={`pj-dpo-tl-item pj-dpo-tl-item--${t.type}`}>
                <span className="pj-dpo-tl-day">{t.day}</span>
                <span className="pj-dpo-tl-event">{t.event}</span>
              </div>
            ))}
          </div>
          <div className="pj-dpo-recovery-footer">
            <span className="pj-dpo-sla">{recovery.after.sla_status}</span>
            {recovery.cost.note && (
              <span className="pj-dpo-cost-note">{recovery.cost.note}</span>
            )}
          </div>
        </div>
      )}
    </>
  );
}
