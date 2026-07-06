import { Bookmark } from 'lucide-react';
import type { PatternCandidateVM } from '@/types/homepage';

interface Props {
  title: string;
  data: unknown;
}

export default function PatternCandidatesCard({ title, data }: Props) {
  const candidates = (Array.isArray(data) ? data : []) as PatternCandidateVM[];

  if (candidates.length === 0) {
    return (
      <div className="pj-hv3-dashboard-card">
        <div className="pj-hv3-dashboard-card-header">
          <span className="pj-hv3-dashboard-card-title">{title}</span>
        </div>
        <div className="pj-hv3-dashboard-card-body pj-hv3-dashboard-empty">
          <Bookmark size={20} className="pj-hv3-dashboard-empty-icon" />
          <span>暂无待固化经验</span>
        </div>
      </div>
    );
  }

  return (
    <div className="pj-hv3-dashboard-card">
      <div className="pj-hv3-dashboard-card-header">
        <span className="pj-hv3-dashboard-card-title">{title}</span>
        <span className="pj-hv3-dashboard-card-badge">{candidates.length}</span>
      </div>
      <div className="pj-hv3-dashboard-card-body">
        <div className="pj-hv3-dashboard-list">
          {candidates.map((c) => (
            <div key={c.proposal_id} className="pj-hv3-dashboard-pattern-row">
              <div className="pj-hv3-dashboard-pattern-info">
                <span className="pj-hv3-dashboard-pattern-title">{c.title}</span>
                <span className="pj-hv3-dashboard-pattern-desc">{c.description}</span>
              </div>
              <div className="pj-hv3-dashboard-pattern-meta">
                <span className="pj-hv3-dashboard-pattern-route">{c.applicable_route}</span>
                <span className="pj-hv3-dashboard-pattern-samples">{c.sample_count} 样本</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
