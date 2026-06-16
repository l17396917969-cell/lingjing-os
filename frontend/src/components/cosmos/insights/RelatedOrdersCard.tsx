import type { CosmosResponse } from '@/hooks/useCosmos';
import { findEdgesTargetingCenter, findNodeById, STATUS_PROGRESS_LABEL } from './cosmos-shared';

interface Props {
  data: CosmosResponse | null;
  centerId: string | null;
  onNodeHighlight?: (id: string) => void;
}

/** 受影响工单卡：找指向中心物料的 CONSUMES 边，列出工单/工序/需求量 */
export default function RelatedOrdersCard({ data, centerId, onNodeHighlight }: Props) {
  const edges = findEdgesTargetingCenter(data, centerId, 'CONSUMES');
  if (edges.length === 0) return null;

  const items = edges
    .map((e) => {
      const mo = findNodeById(data, e.source);
      if (!mo) return null;
      const md = mo.data;
      const derived = md.derived ?? {};
      return {
        id: mo.id,
        ref: (md.ref as string) ?? mo.label,
        status: (md.status as string) ?? '',
        statusProgress: (derived.status_progress as string) ?? '',
        dueDate: (md.due_date as string) ?? '',
        qtyPlanned: (md.qty_planned as number) ?? 0,
        completeness: (md.completeness_pct as number) ?? 0,
        currentStep: (md.current_step as string) ?? '',
        qtyRequired: (e.qty_required as number) ?? 0,
        qtyInStock: (e.qty_in_stock as number) ?? 0,
        riskTier: derived.risk_tier ?? null,
      };
    })
    .filter(Boolean) as Array<{
      id: string;
      ref: string;
      status: string;
      statusProgress: string;
      dueDate: string;
      qtyPlanned: number;
      completeness: number;
      currentStep: string;
      qtyRequired: number;
      qtyInStock: number;
      riskTier: string | null;
    }>;

  const totalRequired = items.reduce((s, it) => s + it.qtyRequired, 0);
  const totalInStock = items[0]?.qtyInStock ?? 0;

  return (
    <section className="pj-insight-card pj-insight-card--related-orders">
      <header className="pj-insight-card-header">
        <h3 className="pj-insight-card-title">受影响工单</h3>
        <span className="pj-insight-card-meta">{items.length} 张 · 合计需求 {totalRequired} 件</span>
      </header>
      <ul className="pj-insight-list">
        {items.map((it) => (
          <li
            key={it.id}
            className="pj-insight-list-item pj-insight-order"
            onClick={() => onNodeHighlight?.(it.id)}
          >
            <div className="pj-insight-row">
              <span className="pj-insight-name">{it.ref}</span>
              <span className="pj-insight-due">交期 {it.dueDate}</span>
            </div>
            <div className="pj-insight-meta-row">
              <span>{it.currentStep || STATUS_PROGRESS_LABEL[it.statusProgress] || it.status}</span>
              <span>· 完成 {it.completeness}%</span>
              <span>· 计划 {it.qtyPlanned} 件</span>
            </div>
            <div className="pj-insight-meta-row pj-insight-meta-emph">
              需求 {it.qtyRequired} 件
            </div>
            {it.completeness > 0 && (
              <div className="pj-insight-progress">
                <div className="pj-insight-progress-fill" style={{ width: `${Math.min(100, it.completeness)}%` }} />
              </div>
            )}
          </li>
        ))}
      </ul>
      <footer className="pj-insight-card-footer">
        当前库存 {totalInStock} 件 · 缺口 {Math.max(0, totalRequired - totalInStock)} 件
      </footer>
    </section>
  );
}
