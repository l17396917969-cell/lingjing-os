import { XCircle } from 'lucide-react';
import type { RejectionPatternVM } from '@/types/homepage';

interface Props {
  title: string;
  data: unknown;
}

export default function RejectionPatternCard({ title, data }: Props) {
  const d = data as RejectionPatternVM | undefined;
  const overall = d?.overall;
  const parts = d?.top_rejected_parts ?? [];

  if (!overall) {
    return (
      <div className="pj-hv3-dashboard-card">
        <div className="pj-hv3-dashboard-card-header">
          <span className="pj-hv3-dashboard-card-title">{title}</span>
        </div>
        <div className="pj-hv3-dashboard-card-body pj-hv3-dashboard-empty">
          <XCircle size={20} className="pj-hv3-dashboard-empty-icon" />
          <span>暂无驳回数据</span>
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
        <div className="pj-hv3-dashboard-reject-overall">
          <span className="pj-hv3-dashboard-reject-rate">{overall.rate_pct.toFixed(1)}%</span>
          <span className="pj-hv3-dashboard-reject-detail">
            驳回率 · {overall.rejected}/{overall.total} 次
          </span>
          {overall.trend && (
            <span className="pj-hv3-dashboard-reject-trend">{overall.trend}</span>
          )}
        </div>
        {parts.length > 0 && (
          <div className="pj-hv3-dashboard-list">
            {parts.map((p, i) => (
              <div key={`${p.part_name}-${i}`} className="pj-hv3-dashboard-reject-row">
                <span className="pj-hv3-dashboard-reject-name">{p.part_name}</span>
                <span className="pj-hv3-dashboard-reject-count">
                  {p.rejected_count}/{p.total_count}
                </span>
                <span className="pj-hv3-dashboard-reject-reason">{p.primary_reason}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
