import { useNavigate } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { useGlobalSummary } from '@/hooks/useGlobalSummary';

export default function GlobalEntrySection() {
  const navigate = useNavigate();
  const summary = useGlobalSummary();

  const entries = [
    {
      id: 'cosmos',
      label: '本体图谱',
      desc: '查看实体维度的本体图谱，按角色翻译',
      badge: `节点 ${summary.cosmosNodes ?? '—'}`,
      path: '/cosmos',
    },
    {
      id: 'events',
      label: '事件与风险',
      desc: '查看更多异常、告警与风险变化',
      badge: `今日新增 ${summary.eventsToday}`,
      path: '/library',
    },
    {
      id: 'agents',
      label: '助手与跟进',
      desc: '查看有哪些链路仍在持续推进',
      badge: `运行中 ${summary.agentsRunning}`,
      path: '/hr',
    },
    {
      id: 'apps',
      label: '业务应用',
      desc: '进入应用侧继续处理具体流程与任务',
      badge: `待处理 ${summary.appsPending}`,
      path: '/apps',
    },
  ];

  return (
    <section className="pj-hv3-global-entry" aria-label="继续查看全局">
      <div className="pj-hv3-ge-header">
        <span className="pj-hv3-ge-title">继续查看全局</span>
      </div>
      <ul className="pj-hv3-ge-list" role="list">
        {entries.map((entry) => (
          <li key={entry.id}>
            <button
              type="button"
              className="pj-hv3-ge-row"
              onClick={() => navigate(entry.path)}
            >
              <span className="pj-hv3-ge-row-label">{entry.label}</span>
              <span className="pj-hv3-ge-row-desc">{entry.desc}</span>
              <span className="pj-hv3-ge-row-badge">{entry.badge}</span>
              <ArrowRight size={13} className="pj-hv3-ge-row-arrow" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
