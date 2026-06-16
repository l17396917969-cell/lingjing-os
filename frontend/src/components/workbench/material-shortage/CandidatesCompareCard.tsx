import { CheckCircle2, AlertTriangle, Ban } from 'lucide-react';

interface Compat {
  electrical?: 'ok' | 'warning' | 'error';
  mechanical?: 'ok' | 'warning' | 'error';
  process?: 'ok' | 'warning' | 'error';
}

interface Metrics {
  unit_price?: number;
  total_amount?: number;
  lead_time_days?: number;
  on_time_rate?: number;
  premium_pct?: number;
  cost_diff_pct?: number;
  est_engineer_review_days?: number;
}

export interface Candidate {
  id: string;
  type: 'purchase_order' | 'substitution';
  label: string;
  supplier_name?: string;
  supplier_tier?: string;
  compat?: Compat;
  metrics?: Metrics;
  is_recommended: boolean;
  recommend_reason?: string;
  rejected_severity?: 'warn' | 'block';
  rejected_reason?: string;
  linked_po_id?: string;
}

interface Props {
  candidates: Candidate[];
  onApproveRecommended?: (cand: Candidate) => void;
}

function CompatDot({ label, status }: { label: string; status?: 'ok' | 'warning' | 'error' }) {
  const cls = status === 'ok' ? 'ok' : status === 'warning' ? 'warn' : 'block';
  return (
    <span className={`pj-cand-compat-dot pj-cand-compat-dot--${cls}`} title={`${label}: ${status ?? '—'}`}>
      <span className="pj-cand-compat-dot-mark" />
      {label}
    </span>
  );
}

function MetricsRow({ metrics, type }: { metrics?: Metrics; type: Candidate['type'] }) {
  if (!metrics) return null;
  if (type === 'purchase_order') {
    return (
      <div className="pj-cand-metrics">
        {metrics.total_amount != null && (
          <div className="pj-cand-metric">
            <span className="pj-cand-metric-val">¥{metrics.total_amount.toLocaleString()}</span>
            <span className="pj-cand-metric-label">总价</span>
          </div>
        )}
        {metrics.lead_time_days != null && (
          <div className="pj-cand-metric">
            <span className="pj-cand-metric-val">{metrics.lead_time_days} 天</span>
            <span className="pj-cand-metric-label">交期</span>
          </div>
        )}
        {metrics.on_time_rate != null && (
          <div className="pj-cand-metric">
            <span className="pj-cand-metric-val">{Math.round(metrics.on_time_rate * 100)}%</span>
            <span className="pj-cand-metric-label">交付率</span>
          </div>
        )}
        {metrics.premium_pct != null && (
          <div className="pj-cand-metric">
            <span className={`pj-cand-metric-val ${metrics.premium_pct > 0 ? 'pj-cand-metric-val--warn' : 'pj-cand-metric-val--ok'}`}>
              {metrics.premium_pct > 0 ? '+' : ''}{metrics.premium_pct.toFixed(1)}%
            </span>
            <span className="pj-cand-metric-label">较标准价</span>
          </div>
        )}
      </div>
    );
  }
  // substitution
  return (
    <div className="pj-cand-metrics">
      {metrics.cost_diff_pct != null && (
        <div className="pj-cand-metric">
          <span className={`pj-cand-metric-val ${metrics.cost_diff_pct > 0 ? 'pj-cand-metric-val--warn' : 'pj-cand-metric-val--ok'}`}>
            {metrics.cost_diff_pct > 0 ? '+' : ''}{metrics.cost_diff_pct}%
          </span>
          <span className="pj-cand-metric-label">成本差</span>
        </div>
      )}
      {metrics.est_engineer_review_days != null && (
        <div className="pj-cand-metric">
          <span className="pj-cand-metric-val">{metrics.est_engineer_review_days} 天</span>
          <span className="pj-cand-metric-label">预计审批</span>
        </div>
      )}
    </div>
  );
}

export default function CandidatesCompareCard({ candidates, onApproveRecommended: _onApproveRecommended }: Props) {
  if (!candidates || candidates.length === 0) return null;

  const recommended = candidates.find(c => c.is_recommended);
  const rejected = candidates.filter(c => !c.is_recommended);

  return (
    <div className="pj-cand-root">
      {/* 推荐方案 */}
      {recommended && (
        <div className="pj-cand-card pj-cand-card--recommended">
          <div className="pj-cand-head">
            <span className="pj-cand-badge pj-cand-badge--rec">
              <CheckCircle2 size={12} /> 推荐方案
            </span>
            <span className="pj-cand-label">{recommended.label}</span>
          </div>
          {recommended.supplier_name && (
            <div className="pj-cand-sub">
              <span>{recommended.supplier_name}</span>
              {recommended.supplier_tier && (
                <span className="pj-cand-tier">{recommended.supplier_tier === 'tier_1' ? 'Tier-1 主力' : 'Tier-2 备选'}</span>
              )}
            </div>
          )}
          {recommended.compat && (
            <div className="pj-cand-compat-row">
              <CompatDot label="电气" status={recommended.compat.electrical} />
              <CompatDot label="机械" status={recommended.compat.mechanical} />
              <CompatDot label="工艺" status={recommended.compat.process} />
            </div>
          )}
          <MetricsRow metrics={recommended.metrics} type={recommended.type} />
          {recommended.recommend_reason && (
            <p className="pj-cand-reason pj-cand-reason--rec">
              <span className="pj-cand-reason-tag">推荐理由</span>
              {recommended.recommend_reason}
            </p>
          )}
          <div className="pj-cand-actions">
            <p className="pj-cand-hint">
              {recommended.type === 'purchase_order'
                ? '系统已生成对应草稿采购单，请到下方"草稿采购单"区域执行批准'
                : '系统建议提交替代件审批，请到下方继续操作'}
            </p>
          </div>
        </div>
      )}

      {/* 候选方案（已淘汰） */}
      {rejected.length > 0 && (
        <div className="pj-cand-rejected-group">
          <span className="pj-cand-rejected-title">候选方案（系统已评估，未推荐）</span>
          {rejected.map(c => (
            <div key={c.id} className={`pj-cand-card pj-cand-card--rejected pj-cand-card--${c.rejected_severity ?? 'warn'}`}>
              <div className="pj-cand-head">
                <span className={`pj-cand-badge pj-cand-badge--${c.rejected_severity ?? 'warn'}`}>
                  {c.rejected_severity === 'block' ? <Ban size={11} /> : <AlertTriangle size={11} />}
                  {c.rejected_severity === 'block' ? '不可行' : '风险高'}
                </span>
                <span className="pj-cand-label">{c.label}</span>
              </div>
              {c.supplier_name && (
                <div className="pj-cand-sub">
                  <span>{c.supplier_name}</span>
                  {c.supplier_tier && (
                    <span className="pj-cand-tier">{c.supplier_tier === 'tier_1' ? 'Tier-1 主力' : 'Tier-2 备选'}</span>
                  )}
                </div>
              )}
              {c.compat && (
                <div className="pj-cand-compat-row">
                  <CompatDot label="电气" status={c.compat.electrical} />
                  <CompatDot label="机械" status={c.compat.mechanical} />
                  <CompatDot label="工艺" status={c.compat.process} />
                </div>
              )}
              <MetricsRow metrics={c.metrics} type={c.type} />
              {c.rejected_reason && (
                <p className="pj-cand-reason pj-cand-reason--rejected">
                  <span className="pj-cand-reason-tag">未推荐原因</span>
                  {c.rejected_reason}
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
