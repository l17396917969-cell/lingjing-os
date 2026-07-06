import { Package } from 'lucide-react';
import type { MaterialGapItemVM } from '@/types/homepage';

interface Props {
  title: string;
  data: unknown;
}

const SEVERITY_CLASS: Record<string, string> = {
  critical: 'pj-hv3-dashboard-gap-bar-fill--critical',
  medium: 'pj-hv3-dashboard-gap-bar-fill--medium',
  low: 'pj-hv3-dashboard-gap-bar-fill--low',
};

export default function MaterialGapCard({ title, data }: Props) {
  const gaps = (Array.isArray(data) ? data : []) as MaterialGapItemVM[];

  if (gaps.length === 0) {
    return (
      <div className="pj-hv3-dashboard-card">
        <div className="pj-hv3-dashboard-card-header">
          <span className="pj-hv3-dashboard-card-title">{title}</span>
        </div>
        <div className="pj-hv3-dashboard-card-body pj-hv3-dashboard-empty">
          <Package size={20} className="pj-hv3-dashboard-empty-icon" />
          <span>暂无物料缺口</span>
        </div>
      </div>
    );
  }

  return (
    <div className="pj-hv3-dashboard-card">
      <div className="pj-hv3-dashboard-card-header">
        <span className="pj-hv3-dashboard-card-title">{title}</span>
      </div>
      <div className="pj-hv3-dashboard-card-body">
        <div className="pj-hv3-dashboard-list">
          {gaps.map((g, i) => {
            const ratio = g.min_stock > 0 ? Math.min(1, g.gap_qty / g.min_stock) : 1;
            return (
              <div key={`${g.part_name}-${i}`} className="pj-hv3-dashboard-gap-row">
                <div className="pj-hv3-dashboard-gap-info">
                  <span className="pj-hv3-dashboard-gap-name">{g.part_name}</span>
                  <span className="pj-hv3-dashboard-gap-meta">
                    缺口 {g.gap_qty} · 影响 {g.affected_mo_count} 工单
                    {g.has_substitute && <span className="pj-hv3-dashboard-gap-sub">有替代件</span>}
                  </span>
                </div>
                <div className="pj-hv3-dashboard-gap-bar">
                  <div
                    className={`pj-hv3-dashboard-gap-bar-fill ${SEVERITY_CLASS[g.severity] || SEVERITY_CLASS.medium}`}
                    style={{ width: `${ratio * 100}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
