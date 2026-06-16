import { X } from 'lucide-react';
import type { CosmosNode, CosmosActionTypeSpec, CosmosCriticalPath, CosmosRole } from '@/hooks/useCosmos';
import AvailableActionsCard from './insights/AvailableActionsCard';
import { collectFields, collectStatusBadges, RISK_LABEL } from './insights/cosmos-shared';

interface Props {
  node: CosmosNode | null;
  actionRegistry: Record<string, CosmosActionTypeSpec>;
  criticalPaths: CosmosCriticalPath[];
  role: CosmosRole;
  onClose: () => void;
}

export default function CosmosNodeDrawer({ node, actionRegistry, criticalPaths, role, onClose }: Props) {
  if (!node) return null;

  const data = node.data;
  const derived = data.derived ?? {};
  const tier = derived.risk_tier;

  const fields = collectFields(data);
  const statusBadges = collectStatusBadges(derived);
  const allActions = derived.available_actions ?? [];
  const relatedPaths = criticalPaths.filter((p) => p.node_ids.includes(node.id));

  return (
    <aside className="pj-cosmos-drawer" role="dialog" aria-label="节点详情">
      <div className="pj-cosmos-drawer-header">
        <div className="pj-cosmos-drawer-title-wrap">
          <h2 className="pj-cosmos-drawer-title">{node.label}</h2>
          {tier && (
            <span className={`pj-cosmos-drawer-tier pj-cosmos-tier-${tier}`}>
              {RISK_LABEL[tier] ?? tier}
            </span>
          )}
        </div>
        <button
          type="button"
          className="pj-cosmos-drawer-close"
          onClick={onClose}
          aria-label="关闭"
        >
          <X size={16} />
        </button>
      </div>

      {statusBadges.length > 0 && (
        <div className="pj-cosmos-drawer-section">
          <div className="pj-cosmos-drawer-section-title">业务状态</div>
          <div className="pj-cosmos-drawer-badges">
            {statusBadges.map((b) => (
              <span key={b.key} className={`pj-cosmos-status-pill pj-cosmos-status-${b.tone}`}>
                <span className="pj-cosmos-status-pill-key">{b.label}</span>
                <span className="pj-cosmos-status-pill-val">{b.value}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {fields.length > 0 && (
        <div className="pj-cosmos-drawer-section">
          <div className="pj-cosmos-drawer-section-title">属性</div>
          <dl className="pj-cosmos-drawer-fields">
            {fields.map((f) => (
              <div key={f.key} className="pj-cosmos-drawer-field">
                <dt>{f.label}</dt>
                <dd>{f.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      {relatedPaths.length > 0 && (
        <div className="pj-cosmos-drawer-section">
          <div className="pj-cosmos-drawer-section-title">关联关键路径</div>
          <ul className="pj-cosmos-drawer-paths">
            {relatedPaths.map((p) => (
              <li key={p.anchor + p.reason} className="pj-cosmos-path-item">
                <span className="pj-cosmos-path-label">{p.label}</span>
                <span className="pj-cosmos-path-meta">{p.node_ids.length} 节点 · {p.edge_ids.length} 边</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <AvailableActionsCard
        actions={allActions}
        actionRegistry={actionRegistry}
        role={role}
        node={node}
        variant="drawer"
      />
    </aside>
  );
}
