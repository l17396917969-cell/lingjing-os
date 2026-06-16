import { Clock } from 'lucide-react';
import type { DecisionItemVM } from '@/hooks/useDecisionItems';

interface DecisionSectionProps {
  loading: boolean;
  errorMessage?: string;
  items: DecisionItemVM[];
  totalCount: number;
  emptyStateText: string | null;
  onRetry: () => void;
  onViewAll: () => void;
  onAction: (itemId: string, action: 'confirm' | 'delegate' | 'review') => void;
  onViewDetail: (itemId: string) => void;
}

function DecisionCardSkeleton() {
  return (
    <div className="pj-home-v2-decision-card pj-home-v2-decision-card--skeleton">
      <div className="pj-home-v2-decision-card-top">
        <div className="pj-home-v2-skeleton" style={{ width: '80px', height: '22px', borderRadius: '999px' }} />
      </div>
      <div className="pj-home-v2-decision-card-body">
        <div className="pj-home-v2-skeleton pj-home-v2-skeleton--title" />
        <div className="pj-home-v2-skeleton pj-home-v2-skeleton--meta" />
        <div className="pj-home-v2-skeleton pj-home-v2-skeleton--meta short" />
      </div>
    </div>
  );
}

function DecisionCard({
  item,
  onAction,
  onViewDetail,
}: {
  item: DecisionItemVM;
  onAction: (itemId: string, action: 'confirm' | 'delegate' | 'review') => void;
  onViewDetail: (itemId: string) => void;
}) {
  return (
    <article className={`pj-home-v2-decision-card urgency-${item.urgency.level}`}>
      <div className="pj-home-v2-decision-card-top">
        <span className="pj-home-v2-expand-kicker">{item.agentLabel}</span>
        <span className={`pj-home-v2-continue-badge level-${item.urgency.level}`}>
          {item.urgency.level === 'high' ? '紧急' : item.urgency.level === 'medium' ? '较紧' : '待处理'}
        </span>
      </div>
      <div className="pj-home-v2-decision-card-body">
        <p className="pj-home-v2-decision-summary">{item.summary}</p>
        {item.impactDescription ? (
          <p className="pj-home-v2-decision-impact">{item.impactDescription}</p>
        ) : null}
        {item.urgency.label ? (
          <div className="pj-home-v2-decision-urgency">
            <Clock size={13} aria-hidden="true" />
            <span>{item.urgency.label}</span>
          </div>
        ) : null}
      </div>
      <div className="pj-home-v2-decision-card-foot">
        <button
          type="button"
          className="btn-primary btn-sm"
          onClick={() => onAction(item.id, item.primaryAction.type)}
        >
          {item.primaryAction.label}
        </button>
        {item.hasDetail ? (
          <button
            type="button"
            className="pj-home-v2-inline-link"
            onClick={() => onViewDetail(item.id)}
          >
            查看详情
          </button>
        ) : null}
      </div>
    </article>
  );
}

export default function DecisionSection({
  loading,
  errorMessage,
  items,
  totalCount,
  emptyStateText,
  onRetry,
  onViewAll,
  onAction,
  onViewDetail,
}: DecisionSectionProps) {
  const visibleItems = items.slice(0, 3);
  const hasMore = totalCount > 3;

  return (
    <section className="pj-home-v2-panel pj-home-v2-decision-panel content-card">
      <div className="pj-home-v2-section-head">
        <div>
          <h2 className="card-title">需要你决策</h2>
        </div>
        {hasMore && !loading && !errorMessage ? (
          <button type="button" className="pj-home-v2-inline-link" onClick={onViewAll}>
            查看全部 {totalCount} 项
          </button>
        ) : null}
      </div>

      {loading ? (
        <div className="pj-home-v2-decision-list">
          <DecisionCardSkeleton />
          <DecisionCardSkeleton />
        </div>
      ) : errorMessage ? (
        <div className="pj-home-v2-state-card pj-home-v2-state-card--compact" role="status">
          <div className="pj-home-v2-state-title">决策事项暂时不可用</div>
          <p className="pj-home-v2-state-desc">{errorMessage}</p>
          <button type="button" className="btn-ghost btn-sm" onClick={onRetry}>
            重新加载
          </button>
        </div>
      ) : items.length === 0 ? (
        <div className="pj-home-v2-state-card pj-home-v2-state-card--compact" role="status">
          <div className="pj-home-v2-state-title">
            {emptyStateText || '今天暂无需要你决策的事项，系统运转正常'}
          </div>
          <button type="button" className="pj-home-v2-inline-link" onClick={onViewAll}>
            查看历史决策记录
          </button>
        </div>
      ) : (
        <div className="pj-home-v2-decision-list">
          {visibleItems.map((item) => (
            <DecisionCard
              key={item.id}
              item={item}
              onAction={onAction}
              onViewDetail={onViewDetail}
            />
          ))}
        </div>
      )}
    </section>
  );
}
