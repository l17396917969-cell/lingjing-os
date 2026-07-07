import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { AgentTimelineItemVM, TimelineGroupVM } from '@/hooks/useAgentTimeline';

interface AgentTimelineSectionProps {
  items: AgentTimelineItemVM[];
  groups?: TimelineGroupVM[];
  state?: 'loading' | 'ready' | 'error' | 'empty';
}

function formatTime(iso: string): string {
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 60) return '刚刚';
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
  const d = new Date(iso);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

function statusDot(status: AgentTimelineItemVM['status']) {
  if (status === 'in_progress') return 'pj-hv3-tl-dot--active';
  if (status === 'failed') return 'pj-hv3-tl-dot--failed';
  return 'pj-hv3-tl-dot--done';
}

function severityClass(s: string) {
  if (s === 'critical') return 'pj-hv3-tlg-sev--critical';
  if (s === 'high') return 'pj-hv3-tlg-sev--high';
  if (s === 'medium') return 'pj-hv3-tlg-sev--medium';
  return 'pj-hv3-tlg-sev--normal';
}

function statusBadge(s: TimelineGroupVM['currentStatus']): { label: string; cls: string } {
  if (s === 'resolved') return { label: '已解决', cls: 'pj-hv3-tlg-status--resolved' };
  if (s === 'rejected') return { label: '已驳回', cls: 'pj-hv3-tlg-status--rejected' };
  if (s === 'needs_redecision') return { label: '待重决策', cls: 'pj-hv3-tlg-status--redecision' };
  return { label: '进行中', cls: 'pj-hv3-tlg-status--inprogress' };
}

function stageDotClass(s: string) {
  if (s === 'rejected') return 'pj-hv3-tlg-stage-dot--rejected';
  if (s === 'redecision') return 'pj-hv3-tlg-stage-dot--redecision';
  return 'pj-hv3-tlg-stage-dot--done';
}

export default function AgentTimelineSection({ items, groups = [], state = 'ready' }: AgentTimelineSectionProps) {
  const navigate = useNavigate();
  const [userView, setUserView] = useState<'grouped' | 'flat' | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const view: 'grouped' | 'flat' = userView ?? (groups.length > 0 ? 'grouped' : 'flat');

  const renderFlat = (list: AgentTimelineItemVM[]) => (
    <ol className="pj-hv3-timeline-list" role="list">
      {list.map((item) => (
        <li key={item.id} className={`pj-hv3-timeline-item${item.source === 'user' ? ' pj-hv3-timeline-item--user' : ''}${item.eventId ? ' pj-hv3-timeline-item--clickable' : ''}`}
          onClick={item.eventId ? () => {
            const navId = (item as any).proposalId || item.eventId;
            const param = (item as any).proposalId ? 'proposalId' : 'eventId';
            navigate(`/workbench/material-shortage?${param}=${encodeURIComponent(navId!)}`);
          } : undefined}
          title={item.eventId ? '点击查看处置详情' : undefined}>
          <div className="pj-hv3-timeline-rail">
            <span className={`pj-hv3-tl-dot ${statusDot(item.status)}`} aria-hidden="true" />
            <span className="pj-hv3-tl-line" aria-hidden="true" />
          </div>
          <div className="pj-hv3-timeline-body">
            <div className="pj-hv3-tl-header">
              <span className="pj-hv3-tl-agent">{item.agentLabel}</span>
              <time className="pj-hv3-tl-time" dateTime={item.time}>{formatTime(item.time)}</time>
            </div>
            <p className="pj-hv3-tl-action">{item.action}</p>
            {item.trigger ? (
              <p className="pj-hv3-tl-trigger">{item.source === 'user' ? '你交办：' : '因：'}{item.trigger}</p>
            ) : null}
            {item.eventId ? (
              <span className="pj-hv3-tl-nav-hint">查看处置详情 →</span>
            ) : null}
            {item.evidenceUrl && item.evidenceLabel ? (
              <button
                type="button"
                className="pj-hv3-tl-evidence"
                onClick={(e) => { e.stopPropagation(); navigate(item.evidenceUrl!); }}
              >
                {item.evidenceLabel} →
              </button>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  );

  return (
    <aside className="pj-hv3-timeline-panel" aria-label="系统正在为你跟进">
      <div className="pj-hv3-timeline-header-row">
        <p className="pj-hv3-timeline-heading">系统正在为你跟进</p>
        {items.length > 0 ? (
          <div className="pj-hv3-timeline-toggle" role="tablist" aria-label="视图切换">
            <button
              type="button"
              role="tab"
              aria-selected={view === 'grouped'}
              className={`pj-hv3-timeline-toggle-btn${view === 'grouped' ? ' is-active' : ''}`}
              onClick={() => setUserView('grouped')}
            >
              按处置
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={view === 'flat'}
              className={`pj-hv3-timeline-toggle-btn${view === 'flat' ? ' is-active' : ''}`}
              onClick={() => setUserView('flat')}
            >
              时序
            </button>
          </div>
        ) : null}
      </div>

      {state === 'loading' ? (
        <div className="pj-hv3-timeline-state pj-hv3-timeline-state--loading" role="status" aria-live="polite">
          <span className="pj-hv3-timeline-skeleton-line" />
          <span className="pj-hv3-timeline-skeleton-line" />
          <span className="pj-hv3-timeline-skeleton-line" />
        </div>
      ) : state === 'error' ? (
        <div className="pj-hv3-timeline-state pj-hv3-timeline-state--error" role="alert">
          <p>数据源暂时不可达，无法加载跟进记录</p>
        </div>
      ) : state === 'empty' ? (
        <div className="pj-hv3-timeline-state pj-hv3-timeline-state--empty">
          <p>暂无跟进记录</p>
        </div>
      ) : view === 'flat' || groups.length === 0 ? (
        renderFlat(items)
      ) : (
        <ul className="pj-hv3-tlg-list" role="list">
          {groups.map((g) => {
            const isOpen = expanded[g.eventId] ?? false;
            const badge = statusBadge(g.currentStatus);
            const lastStage = g.stages[g.stages.length - 1];
            return (
              <li key={g.eventId} className="pj-hv3-tlg-card">
                <button
                  type="button"
                  className="pj-hv3-tlg-head"
                  onClick={() => setExpanded((p) => ({ ...p, [g.eventId]: !p[g.eventId] }))}
                  aria-expanded={isOpen}
                >
                  <span className={`pj-hv3-tlg-sev ${severityClass(g.severity)}`} aria-hidden="true" />
                  <span className="pj-hv3-tlg-title">{g.partName || g.title || g.eventId}</span>
                  <span className={`pj-hv3-tlg-status ${badge.cls}`}>{badge.label}</span>
                  <button
                    type="button"
                    className="pj-hv3-tlg-nav-btn"
                    onClick={(e) => { e.stopPropagation(); 
                      const navId = g.proposalId || g.eventId;
                      navigate(`/workbench/material-shortage?${g.proposalId ? 'proposalId' : 'eventId'}=${encodeURIComponent(navId)}`);
                    }}
                    title="查看处置详情"
                  >
                    查看 →
                  </button>
                  <time className="pj-hv3-tlg-time" dateTime={g.lastUpdate}>{formatTime(g.lastUpdate)}</time>
                  <span className="pj-hv3-tlg-caret" aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
                </button>

                <div className="pj-hv3-tlg-stages-row">
                  {g.stages.map((s, idx) => (
                    <div key={s.id || idx} className="pj-hv3-tlg-stage-mini" title={`${s.stage} · ${formatTime(s.time)}`}>
                      <span className={`pj-hv3-tlg-stage-dot ${stageDotClass(s.stageStatus)}`} aria-hidden="true" />
                      <span className="pj-hv3-tlg-stage-label">{s.stage}</span>
                      {idx < g.stages.length - 1 ? <span className="pj-hv3-tlg-stage-line" aria-hidden="true" /> : null}
                    </div>
                  ))}
                </div>

                {isOpen ? (
                  <ol className="pj-hv3-tlg-detail" role="list">
                    {g.stages.map((s) => (
                      <li key={s.id} className="pj-hv3-tlg-detail-item">
                        <div className="pj-hv3-tlg-detail-head">
                          <span className="pj-hv3-tlg-detail-agent">{s.agentLabel}</span>
                          <time className="pj-hv3-tlg-detail-time" dateTime={s.time}>{formatTime(s.time)}</time>
                        </div>
                        <p className="pj-hv3-tlg-detail-action">{s.action}</p>
                        {s.evidenceUrl && s.evidenceLabel ? (
                          <button
                            type="button"
                            className="pj-hv3-tl-evidence"
                            onClick={() => navigate(s.evidenceUrl!)}
                          >
                            {s.evidenceLabel} →
                          </button>
                        ) : null}
                      </li>
                    ))}
                  </ol>
                ) : (
                  lastStage ? (
                    <p className="pj-hv3-tlg-foot">最近：{lastStage.action}</p>
                  ) : null
                )}
              </li>
            );
          })}
        </ul>
      )}
    </aside>
  );
}
