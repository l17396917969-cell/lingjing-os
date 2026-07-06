import { ArrowRight } from 'lucide-react';

interface Props {
  title: string;
  data: unknown;
}

export default function MetricBigNumberCard({ title, data }: Props) {
  const d = data as { total_pending?: number; shortage_count?: number; overdue_count?: number; critical_count?: number; expire_count?: number } | undefined;
  const total = d?.total_pending ?? 0;
  const shortage = d?.shortage_count ?? 0;
  const overdue = d?.overdue_count ?? 0;
  const critical = d?.critical_count ?? 0;
  const expire = d?.expire_count ?? 0;

  return (
    <div className="pj-hv3-dashboard-card">
      <div className="pj-hv3-dashboard-card-header">
        <span className="pj-hv3-dashboard-card-title">{title}</span>
      </div>
      <div className="pj-hv3-dashboard-card-body">
        <div className="pj-hv3-dashboard-big-number">{total}</div>
        {critical > 0 && <div className="pj-hv3-dashboard-big-subtitle">其中 {critical} 项今日必拍</div>}
        <div className="pj-hv3-dashboard-big-detail">
          {shortage > 0 && <span className="pj-hv3-dashboard-big-tag pj-hv3-dashboard-big-tag--warn">缺料 {shortage}</span>}
          {overdue > 0 && <span className="pj-hv3-dashboard-big-tag pj-hv3-dashboard-big-tag--danger">逾期 {overdue}</span>}
          {expire > 0 && <span className="pj-hv3-dashboard-big-tag pj-hv3-dashboard-big-tag--info">权限 {expire}</span>}
        </div>
      </div>
      <a className="pj-hv3-dashboard-card-link" href="#decisions">
        查看全部待办 <ArrowRight size={12} />
      </a>
    </div>
  );
}
