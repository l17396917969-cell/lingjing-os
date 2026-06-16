import { useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import type { AgentSummaryItemVM } from '@/hooks/useAgentSummary';

interface AgentSummarySectionProps {
  loading: boolean;
  foldedSummary: string;
  items: AgentSummaryItemVM[];
  defaultCollapsed?: boolean;
}

function statusToneClass(statusType: AgentSummaryItemVM['statusType']) {
  if (statusType === 'done') return 'tone-cyan';
  if (statusType === 'in_progress') return 'tone-blue';
  return 'tone-orange';
}

export default function AgentSummarySection({
  loading,
  foldedSummary,
  items,
  defaultCollapsed = true,
}: AgentSummarySectionProps) {
  const [collapsed, setCollapsed] = useState(defaultCollapsed);

  return (
    <section className="pj-home-v2-panel pj-home-v2-agent-summary-panel content-card">
      <button
        type="button"
        className="pj-home-v2-agent-summary-toggle"
        onClick={() => setCollapsed((v) => !v)}
        aria-expanded={!collapsed}
      >
        <div className="pj-home-v2-agent-summary-toggle-left">
          <span className="pj-home-v2-section-meta">系统正在为你跟进</span>
          {loading ? (
            <span className="pj-home-v2-agent-summary-folded">加载中…</span>
          ) : (
            <span className="pj-home-v2-agent-summary-folded">{foldedSummary}</span>
          )}
        </div>
        <span className="pj-home-v2-agent-summary-chevron" aria-hidden="true">
          {collapsed ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
        </span>
      </button>

      {!collapsed && items.length > 0 ? (
        <div className="pj-home-v2-summary-list pj-home-v2-agent-summary-list">
          {items.map((item) => (
            <article key={item.id} className="pj-home-v2-summary-item">
              <div className={`pj-home-v2-summary-icon ${statusToneClass(item.statusType)}`} aria-hidden="true">
                <span className="pj-home-v2-summary-index">
                  {item.statusType === 'in_progress' ? '…' : item.statusType === 'done' ? '✓' : '·'}
                </span>
              </div>
              <div className="pj-home-v2-summary-text">
                <p><strong>{item.agentLabel}</strong></p>
                <p>{item.statusText}</p>
              </div>
            </article>
          ))}
        </div>
      ) : null}

      {!collapsed && !loading && items.length === 0 ? (
        <p className="pj-home-v2-summary-empty">{foldedSummary}</p>
      ) : null}
    </section>
  );
}
