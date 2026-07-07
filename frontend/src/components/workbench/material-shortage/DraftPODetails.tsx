/**
 * DraftPODetails — 场景详情区（F2: 逾期告警对所有场景可见）。
 *
 * 缺料场景：逾期横幅 + PO 元数据网格 + 恢复预测
 * 非缺料场景：仅逾期横幅（有超期天数时）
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
  const hasOverdue = po.days_overdue != null;
  const isPending = status === 'pending_approval' || status === 'pending';
  const showPO = disposition.showPODetails;

  if (!hasOverdue && !showPO) return null;

  return (
    <>
      {/* 逾期告警 — F2: 所有场景通用 */}
      {hasOverdue && (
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

      {/* PO 元数据网格 + 恢复预测 — 仅缺料场景 */}
      {showPO && (
        <>
          <div className="pj-dpo-meta-grid">
            {po.supplier_name && (
              <div className="pj-dpo-meta-item">
                <span className="pj-dpo-meta-label">供应商</span>
                <span className="pj-dpo-meta-val">{po.supplier_name}</span>
              </div>
            )}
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
          {po.notes && <p className="pj-dpo-expedite-note">{po.notes}</p>}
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
      )}
    </>
  );
}
