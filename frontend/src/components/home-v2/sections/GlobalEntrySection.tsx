import { useNavigate } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { useGlobalSummary } from '@/hooks/useGlobalSummary';
import { GLOBAL_ENTRY_ICONS } from '@/config/homepageAssets';

export default function GlobalEntrySection() {
  const navigate = useNavigate();
  const summary = useGlobalSummary();

  const entries = [
    {
      id: 'events',
      label: '事件与风险',
      line1: `当前 ${summary.eventsToday} 条`,
      line2: '异常、告警与风险变化',
      link: '进入事件库',
      path: '/library',
    },
    {
      id: 'apps',
      label: '业务应用',
      line1: `待处理 ${summary.appsPending}`,
      line2: '业务应用与接入配置',
      link: '应用中心',
      path: '/apps',
    },
    {
      id: 'cosmos',
      label: '本体图谱',
      line1: `节点 ${summary.cosmosNodes ?? '—'}`,
      line2: '实体维度本体图谱',
      link: '探索图谱',
      path: '/cosmos',
    },
    {
      id: 'agents',
      label: '助手跟进',
      line1: `运行中 ${summary.agentsRunning}`,
      line2: '持续推进的链路',
      link: '查看状态',
      path: '/hr',
    },
  ];

  return (
    <section className="pj-hv3-ge-card-section" aria-label="继续查看全局">
      <div className="pj-hv3-ge-card-section-header">
        <span className="pj-hv3-section-title">继续查看全局</span>
      </div>
      <div className="pj-hv3-ge-card-grid">
        {entries.map((entry) => (
          <button
            key={entry.id}
            type="button"
            className="pj-hv3-ge-card"
            onClick={() => navigate(entry.path)}
          >
            <div className="pj-hv3-ge-card-main">
              <div className="pj-hv3-ge-card-head">
                <span className="pj-hv3-ge-card-bar" aria-hidden="true" />
                <span className="pj-hv3-ge-card-title">{entry.label}</span>
              </div>
              <div className="pj-hv3-ge-card-stats">
                <span className="pj-hv3-ge-card-stat">{entry.line1}</span>
                <span className="pj-hv3-ge-card-stat">{entry.line2}</span>
              </div>
              <span className="pj-hv3-ge-card-link">
                {entry.link}
                <ArrowRight size={13} className="pj-hv3-ge-card-link-arrow" />
              </span>
            </div>
            {GLOBAL_ENTRY_ICONS[entry.id] && (
              <img
                className="pj-hv3-ge-card-illus"
                src={GLOBAL_ENTRY_ICONS[entry.id]}
                alt=""
                aria-hidden="true"
              />
            )}
          </button>
        ))}
      </div>
    </section>
  );
}
