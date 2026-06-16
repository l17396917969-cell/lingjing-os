import { useNavigate } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { useAgentActivity } from '@/hooks/useAgentActivity';

const AGENT_DISPLAY: Record<string, { label: string; dot: string }> = {
  engineer: { label: '工艺员', dot: 'blue' },
  planner:  { label: '计划员', dot: 'cyan' },
  worker:   { label: '工人',   dot: 'green' },
  procurement: { label: '采购员', dot: 'orange' },
  sales:    { label: '销售员', dot: 'purple' },
};

function relativeTime(isoString: string): string {
  const diff = Date.now() - new Date(isoString).getTime();
  const seconds = Math.floor(diff / 1000);
  if (seconds < 60) return '刚刚';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.floor(minutes / 60);
  return `${hours} 小时前`;
}

export default function AgentActivityPanel() {
  const navigate = useNavigate();
  const { items, state } = useAgentActivity();

  return (
    <section className="pj-home-v2-panel pj-home-v2-summary-panel pj-agent-activity-panel content-card">
      <div className="pj-home-v2-section-head">
        <div>
          <h2 className="card-title">数字员工动态</h2>
        </div>
      </div>

      {state === 'loading' && (
        <div className="pj-home-v2-summary-empty">正在加载数字员工动态…</div>
      )}

      {state === 'error' && (
        <div className="pj-home-v2-summary-empty">暂时无法获取动态，后台服务可能未启动</div>
      )}

      {state === 'ready' && items.length === 0 && (
        <div className="pj-home-v2-summary-empty">数字员工暂无最新动作</div>
      )}

      {state === 'ready' && items.length > 0 && (
        <div className="pj-home-v2-summary-list">
          {items.slice(0, 3).map((item) => {
            const display = AGENT_DISPLAY[item.name] ?? { label: item.displayName, dot: 'blue' };
            const log = item.lastLog!;
            return (
              <article key={item.name} className="pj-home-v2-summary-item pj-agent-activity-item">
                <div className={`pj-agent-activity-dot dot-${display.dot}`} aria-hidden="true" />
                <div className="pj-home-v2-summary-text">
                  <div className="pj-agent-activity-meta">
                    <span className="pj-agent-activity-name">{display.label}</span>
                    <span className="pj-agent-activity-time">{relativeTime(log.timestamp)}</span>
                  </div>
                  <p>{log.detail}</p>
                </div>
              </article>
            );
          })}
        </div>
      )}

      <button
        type="button"
        className="pj-agent-activity-more btn-ghost btn-sm"
        onClick={() => navigate('/hr')}
      >
        <span>查看全部动态</span>
        <ArrowRight size={13} />
      </button>
    </section>
  );
}
