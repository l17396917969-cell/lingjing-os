import { ArrowRight, Loader2 } from 'lucide-react';
import type { HomeFocusEventCardVM, HomeFocusTabId } from '@/types/homepage';

interface HomeFocusEventsSectionProps {
  activeTab: HomeFocusTabId;
  onTabChange: (tab: HomeFocusTabId) => void;
  tabCounts: Record<HomeFocusTabId, number | undefined>;
  state: 'loading' | 'empty' | 'ready' | 'error';
  items: HomeFocusEventCardVM[];
  errorMessage: string | null;
  onRetry: () => void;
  onViewAll: () => void;
  onHandleEvent: (item: HomeFocusEventCardVM) => void;
}

const TAB_META: Array<{ id: HomeFocusTabId; label: string }> = [
  { id: 'high_priority', label: '等您决策' },
  { id: 'pending', label: '系统处理中' },
  { id: 'escalating', label: '持续升级中' },
];

const STATUS_LABELS: Record<HomeFocusEventCardVM['status'], string> = {
  pending: '待处理',
  processing: '处理中',
  escalating: '持续升级',
  recovered: '已恢复',
  closed: '已关闭',
};

export default function HomeFocusEventsSection({
  activeTab,
  onTabChange,
  tabCounts,
  state,
  items,
  errorMessage,
  onRetry,
  onViewAll,
  onHandleEvent,
}: HomeFocusEventsSectionProps) {
  const emptyTitle = activeTab === 'escalating' ? '当前暂无持续升级事项' : activeTab === 'pending' ? '系统暂无正在处理的事项' : '当前没有等待您决策的事项';
  const emptyDesc =
    activeTab === 'escalating'
      ? '风险暂未出现升级中的事件，可继续查看其他事项或进入事件库。'
      : activeTab === 'pending'
        ? '当前没有系统正在自动跟进的事项，可切换到其他维度查看。'
        : '当前没有需要您决策的高优先级事项，系统运行正常。';
  const emptyActionText = activeTab === 'escalating' ? '查看系统处理中事项' : '查看全部事件';

  return (
    <section className="pj-home-v2-panel pj-home-v2-focus-panel content-card">
      <div className="pj-home-v2-section-head">
        <div>
          <h2 className="card-title">需要您关注的事项</h2>
        </div>
      </div>

      <div className="pj-home-v2-tab-list" role="tablist" aria-label="重点事项切换">
        {TAB_META.map((tab) => {
          const active = tab.id === activeTab;
          const count = tabCounts[tab.id];

          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              className={`pj-home-v2-tab${active ? ' is-active' : ''}`}
              onClick={() => onTabChange(tab.id)}
              disabled={state === 'loading'}
            >
              <span>{tab.label}</span>
              {typeof count === 'number' ? <span className="pj-home-v2-tab-count">{count}</span> : null}
            </button>
          );
        })}
      </div>

      {state === 'loading' ? (
        <div className="pj-home-v2-focus-list" aria-live="polite">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="pj-home-v2-focus-card is-skeleton">
              <div className="pj-home-v2-skeleton pj-home-v2-skeleton--title" />
              <div className="pj-home-v2-skeleton pj-home-v2-skeleton--meta" />
              <div className="pj-home-v2-skeleton pj-home-v2-skeleton--meta short" />
            </div>
          ))}
        </div>
      ) : null}

      {state === 'error' ? (
        <div className="pj-home-v2-state-card" role="status">
          <div className="pj-home-v2-state-title">重点事项加载失败，请稍后重试</div>
          <p className="pj-home-v2-state-desc">{errorMessage || '当前无法连接重点事项接口。'}</p>
          <div className="pj-home-v2-state-actions">
            <button type="button" className="btn-outline btn-sm" onClick={onRetry}>
              重试
            </button>
            <button type="button" className="btn-ghost btn-sm" onClick={onViewAll}>
              查看全部事件
            </button>
          </div>
        </div>
      ) : null}

      {state === 'empty' ? (
        <div className="pj-home-v2-state-card" role="status">
          <div className="pj-home-v2-state-title">{emptyTitle}</div>
          <p className="pj-home-v2-state-desc">{emptyDesc}</p>
          <div className="pj-home-v2-state-actions">
            <button type="button" className="btn-ghost btn-sm" onClick={onViewAll}>
              {emptyActionText}
            </button>
          </div>
        </div>
      ) : null}

      {state === 'ready' ? (
        <div className="pj-home-v2-focus-list">
          {items.map((item) => (
            <article key={item.eventId} className={`pj-home-v2-focus-card priority-${item.priority.toLowerCase()}`}>
              <div className="pj-home-v2-focus-main">
                <div className="pj-home-v2-focus-icon-shell">
                  <div className={`pj-home-v2-focus-icon priority-${item.priority.toLowerCase()}`}>{item.priority}</div>
                </div>
                <div className="pj-home-v2-focus-copy">
                  <div className="pj-home-v2-focus-title-row">
                    <h3 className="pj-home-v2-focus-title">{item.title}</h3>
                    <span className={`pj-home-v2-focus-status status-${item.status}`}>{STATUS_LABELS[item.status]}</span>
                  </div>
                  <div className="pj-home-v2-focus-meta">
                    <span>{item.affectedText}</span>
                    <span>{item.adviceText}</span>
                  </div>
                </div>
              </div>

              <div className="pj-home-v2-focus-side">
                <span className="pj-home-v2-focus-time">{item.updatedAtText}</span>
                <button type="button" className="pj-home-v2-inline-link" onClick={() => onHandleEvent(item)}>
                  <span>{item.actionText}</span>
                  <ArrowRight size={14} />
                </button>
              </div>
            </article>
          ))}
        </div>
      ) : null}

      <div className="pj-home-v2-section-foot">
        {state === 'loading' ? (
          <span className="pj-home-v2-loading-hint">
            <Loader2 size={14} className="is-spinning" />
            正在同步重点事项
          </span>
        ) : null}
        <button type="button" className="pj-home-v2-inline-link" onClick={onViewAll}>
          <span>查看全部事件</span>
          <ArrowRight size={14} />
        </button>
      </div>
    </section>
  );
}
