import type { CosmosNode } from '@/hooks/useCosmos';
import { collectStatusBadges, ENTITY_TYPE_LABEL, RISK_LABEL } from './cosmos-shared';

interface Props {
  node: CosmosNode | null;
  /** 标题，默认"中心节点状态" */
  title?: string;
}

export default function NodeStatusCard({ node, title = '中心节点状态' }: Props) {
  if (!node) return null;
  const data = node.data;
  const derived = data.derived ?? {};
  const apiName = data.api_name;
  const tier = derived.risk_tier;
  const badges = collectStatusBadges(derived);

  return (
    <section className="pj-insight-card pj-insight-card--node-status">
      <header className="pj-insight-card-header">
        <span className="pj-insight-card-eyebrow">{ENTITY_TYPE_LABEL[apiName] ?? apiName}</span>
        <h3 className="pj-insight-card-title" title={node.label}>{node.label}</h3>
        {tier && (
          <span className={`pj-insight-tier-pill pj-cosmos-tier-${tier}`}>
            {RISK_LABEL[tier] ?? tier}
          </span>
        )}
        {!tier && title && <span className="pj-insight-card-meta">{title}</span>}
      </header>
      {badges.length > 0 ? (
        <div className="pj-insight-status-badges">
          {badges.map((b) => (
            <span key={b.key} className={`pj-cosmos-status-pill pj-cosmos-status-${b.tone}`}>
              <span className="pj-cosmos-status-pill-key">{b.label}</span>
              <span className="pj-cosmos-status-pill-val">{b.value}</span>
            </span>
          ))}
        </div>
      ) : (
        <div className="pj-insight-empty">无派生状态</div>
      )}
    </section>
  );
}
