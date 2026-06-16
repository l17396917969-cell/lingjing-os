import type { CosmosResponse } from '@/hooks/useCosmos';
import { findEdgesFromCenter, findNodeById, RISK_LABEL } from './cosmos-shared';

interface Props {
  data: CosmosResponse | null;
  centerId: string | null;
  onNodeHighlight?: (id: string) => void;
}

/** 替代件卡：沿 CAN_REPLACE 出边找替代物料，列出库存/成本差/风险等级 */
export default function SubstitutesCard({ data, centerId, onNodeHighlight }: Props) {
  const edges = findEdgesFromCenter(data, centerId, 'CAN_REPLACE');
  if (edges.length === 0) return null;

  const items = edges
    .map((e) => {
      const target = findNodeById(data, e.target);
      if (!target) return null;
      const td = target.data;
      const derived = td.derived ?? {};
      return {
        id: target.id,
        label: target.label,
        spec: (td.spec as string) ?? '',
        currentStock: (td.current_stock as number) ?? 0,
        safetyStock: (td.safety_stock as number) ?? 0,
        leadTime: (td.lead_time_days as number) ?? null,
        costDiff: (e.cost_diff_pct as number) ?? null,
        riskTier: derived.risk_tier ?? null,
        statusStock: derived.status_stock ?? null,
      };
    })
    .filter(Boolean) as Array<{
      id: string;
      label: string;
      spec: string;
      currentStock: number;
      safetyStock: number;
      leadTime: number | null;
      costDiff: number | null;
      riskTier: string | null;
      statusStock: string | null;
    }>;

  return (
    <section className="pj-insight-card pj-insight-card--substitutes">
      <header className="pj-insight-card-header">
        <h3 className="pj-insight-card-title">替代件方案</h3>
        <span className="pj-insight-card-meta">{items.length} 条</span>
      </header>
      <ul className="pj-insight-list">
        {items.map((it) => (
          <li
            key={it.id}
            className="pj-insight-list-item pj-insight-substitute"
            onClick={() => onNodeHighlight?.(it.id)}
          >
            <div className="pj-insight-row">
              <span className="pj-insight-name" title={it.label}>{it.label}</span>
              {it.riskTier && (
                <span className={`pj-insight-tier-pill pj-cosmos-tier-${it.riskTier}`}>
                  {RISK_LABEL[it.riskTier] ?? it.riskTier}
                </span>
              )}
            </div>
            {it.spec && <div className="pj-insight-sub">{it.spec}</div>}
            <div className="pj-insight-meta-row">
              <span>库存 {it.currentStock} / 安全 {it.safetyStock}</span>
              {it.leadTime !== null && <span>· 前置 {it.leadTime} 天</span>}
              {it.costDiff !== null && (
                <span className={it.costDiff > 0 ? 'is-up' : 'is-down'}>
                  · 成本 {it.costDiff > 0 ? '+' : ''}{it.costDiff}%
                </span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
