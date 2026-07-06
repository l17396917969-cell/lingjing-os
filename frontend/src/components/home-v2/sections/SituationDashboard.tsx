import { AlertTriangle } from 'lucide-react';
import { useRole } from '@/context/RoleContext';
import { useSupplierRisk } from '@/hooks/useSupplierRisk';
import { useMaterialGaps } from '@/hooks/useMaterialGaps';
import { useRejectionPattern } from '@/hooks/useRejectionPattern';
import { useDecisionItems } from '@/hooks/useDecisionItems';
import type { SupplierRiskItemVM, MaterialGapItemVM } from '@/types/homepage';

// risk_flag 内部标识符 → 中文业务标签（禁止暴露内部标识符在 UI 上）
const RISK_FLAG_LABELS: Record<string, string> = {
  lead_time_risk: '交期风险',
  shipment_delay: '发货延迟',
  none: '',
};

type MetricTone = 'normal' | 'warn' | 'danger';
interface Metric {
  key: string;
  value: number | string;
  unit: string;
  label: string;
  sub: string | null;
  tone: MetricTone;
  trend?: 'up' | 'down' | 'flat';
}

const TREND_GLYPH: Record<string, string> = { up: '↑', down: '↓', flat: '→' };

export default function SituationDashboard() {
  const { role } = useRole();
  const { suppliers } = useSupplierRisk(role);
  const { gaps } = useMaterialGaps(role);
  const rejection = useRejectionPattern(role);
  const { items: decisionItems } = useDecisionItems(role);

  const gapList = (Array.isArray(gaps) ? gaps : []) as MaterialGapItemVM[];
  const supplierList = (Array.isArray(suppliers) ? suppliers : []) as SupplierRiskItemVM[];
  const riskySuppliers = supplierList.filter((s) => s.risk_flag && s.risk_flag !== 'none');

  // ── 指标带：一眼扫全盘 ──────────────────────────────────────────
  const criticalGaps = gapList.filter((g) => g.severity === 'critical').length;
  const overduePO = decisionItems.filter(
    (d) => d.proposalCategory === 'po_expedite' || d.proposalCategory === 'po_at_risk',
  ).length;
  const rejRate = rejection?.overall?.rate_pct;
  const rejTrend = rejection?.overall?.trend as Metric['trend'] | undefined;

  const metrics: Metric[] = [];
  if (gapList.length > 0) {
    metrics.push({
      key: 'gap', value: gapList.length, unit: '种', label: '缺料物料',
      sub: criticalGaps > 0 ? `${criticalGaps} 紧急` : null,
      tone: criticalGaps > 0 ? 'danger' : 'normal',
    });
  }
  if (overduePO > 0) {
    metrics.push({ key: 'po', value: overduePO, unit: '张', label: '逾期待催 PO', sub: null, tone: 'warn' });
  }
  if (riskySuppliers.length > 0) {
    metrics.push({ key: 'sup', value: riskySuppliers.length, unit: '家', label: '风险供应商', sub: null, tone: 'warn' });
  }
  if (typeof rejRate === 'number') {
    metrics.push({ key: 'rej', value: rejRate, unit: '%', label: '近30天驳回率', sub: null, tone: 'normal', trend: rejTrend });
  }

  // ── 物料缺口：按"影响工单数"排名（真正的严重度维度） ──────────
  const gapRanked = [...gapList]
    .sort((a, b) => (b.affected_mo_count ?? 0) - (a.affected_mo_count ?? 0))
    .slice(0, 4);
  const maxMo = Math.max(1, ...gapRanked.map((g) => g.affected_mo_count ?? 0));

  // ── 供应商：只呈现有风险的（了解层聚焦风险，不铺全量） ─────────
  const supplierShown = [...riskySuppliers].sort((a, b) => a.on_time_rate - b.on_time_rate).slice(0, 4);

  if (metrics.length === 0 && gapRanked.length === 0 && supplierShown.length === 0) {
    return null;
  }

  return (
    <section className="pj-sit" aria-label="当前态势">
      <div className="pj-sit-head">当前态势</div>

      {metrics.length > 0 && (
        <div className="pj-sit-metrics">
          {metrics.map((m) => (
            <div key={m.key} className={`pj-sit-metric pj-sit-metric--${m.tone}`}>
              <div className="pj-sit-metric-num">
                {m.value}
                <span className="pj-sit-metric-unit">{m.unit}</span>
                {m.trend && (
                  <span className={`pj-sit-metric-trend pj-sit-metric-trend--${m.trend}`}>
                    {TREND_GLYPH[m.trend]}
                  </span>
                )}
              </div>
              <div className="pj-sit-metric-label">
                {m.label}
                {m.sub && <span className="pj-sit-metric-sub">{m.sub}</span>}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="pj-sit-cols">
        {gapRanked.length > 0 && (
          <div className="pj-sit-block">
            <div className="pj-sit-block-title">
              物料缺口<span className="pj-sit-block-sub">按影响工单</span>
            </div>
            <div className="pj-sit-rank">
              {gapRanked.map((g, i) => {
                const mo = g.affected_mo_count ?? 0;
                return (
                  <div key={`${g.part_name}-${i}`} className="pj-sit-rank-row">
                    <span className="pj-sit-rank-name">{g.part_name}</span>
                    <div className="pj-sit-rank-bar-wrap">
                      <div
                        className={`pj-sit-rank-bar ${mo === 0 ? 'pj-sit-rank-bar--muted' : ''}`}
                        style={{ width: `${Math.max(6, (mo / maxMo) * 100)}%` }}
                      />
                    </div>
                    {g.has_substitute && <span className="pj-sit-tag pj-sit-tag--ok">有替代</span>}
                    <span className="pj-sit-rank-val">{mo} 单</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {supplierShown.length > 0 && (
          <div className="pj-sit-block">
            <div className="pj-sit-block-title">供应商准时率</div>
            <div className="pj-sit-rank">
              {supplierShown.map((s) => (
                <div key={s.supplier_id} className="pj-sit-rank-row">
                  <span className="pj-sit-rank-name">{s.supplier_name}</span>
                  <div className="pj-sit-rank-bar-wrap">
                    <div
                      className={`pj-sit-rank-bar pj-sit-rank-bar--pct pj-sit-rank-bar--${s.risk_level}`}
                      style={{ width: `${Math.round(s.on_time_rate * 100)}%` }}
                    />
                  </div>
                  {s.risk_flag && s.risk_flag !== 'none' && (
                    <span className="pj-sit-tag pj-sit-tag--warn">
                      <AlertTriangle size={10} />
                      {RISK_FLAG_LABELS[s.risk_flag] || ''}
                    </span>
                  )}
                  <span className="pj-sit-rank-val">{Math.round(s.on_time_rate * 100)}%</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
