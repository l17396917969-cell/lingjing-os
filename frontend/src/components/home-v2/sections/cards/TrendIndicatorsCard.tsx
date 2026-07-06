import { ArrowUp, ArrowDown, ArrowRight, TrendingUp } from 'lucide-react';
import type { WeeklyDeltaItemVM } from '@/types/homepage';

interface Props {
  title: string;
  data: unknown;
}

export default function TrendIndicatorsCard({ title, data }: Props) {
  const deltas = (Array.isArray(data) ? data : []) as WeeklyDeltaItemVM[];

  if (deltas.length === 0) {
    return (
      <div className="pj-hv3-dashboard-card">
        <div className="pj-hv3-dashboard-card-header">
          <span className="pj-hv3-dashboard-card-title">{title}</span>
        </div>
        <div className="pj-hv3-dashboard-card-body pj-hv3-dashboard-empty">
          <TrendingUp size={20} className="pj-hv3-dashboard-empty-icon" />
          <span>暂无本周变化数据</span>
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
        <div className="pj-hv3-dashboard-trend-grid">
          {deltas.map((d) => {
            const ArrowIcon =
              d.direction === 'up' ? ArrowUp : d.direction === 'down' ? ArrowDown : ArrowRight;
            const colorClass =
              d.direction === 'up'
                ? 'pj-hv3-dashboard-trend--up'
                : d.direction === 'down'
                  ? 'pj-hv3-dashboard-trend--down'
                  : 'pj-hv3-dashboard-trend--flat';
            return (
              <div key={d.key} className={`pj-hv3-dashboard-trend-item ${colorClass}`}>
                <ArrowIcon size={16} className="pj-hv3-dashboard-trend-arrow" />
                <span className="pj-hv3-dashboard-trend-delta">
                  {d.delta > 0 ? '+' : ''}{d.delta}
                </span>
                <span className="pj-hv3-dashboard-trend-label">{d.label}</span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
