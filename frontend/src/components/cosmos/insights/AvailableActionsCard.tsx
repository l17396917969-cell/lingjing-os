import { useNavigate } from 'react-router-dom';
import type {
  AvailableAction,
  CosmosActionTypeSpec,
  CosmosNode,
  CosmosRole,
} from '@/hooks/useCosmos';
import {
  WORKBENCH_AVAILABLE_PATHS,
  ACTION_NAVIGATE_HINT,
  buildDisabledHint,
  filterActionsByRole,
} from './cosmos-shared';

interface Props {
  /** 可用动作列表（来自 node.data.derived.available_actions） */
  actions: AvailableAction[];
  /** 行动注册表（来自 cosmos response.action_registry） */
  actionRegistry: Record<string, CosmosActionTypeSpec>;
  /** 当前角色，决定哪些 action 可见（按 permission_scope 过滤） */
  role: CosmosRole;
  /** 节点（用于 disabled_reason 展示，可选） */
  node?: CosmosNode | null;
  /** 标题，默认"接下来可以"，追溯页可改为"对此节点可执行" */
  title?: string;
  /** 容器外层 className，默认走 drawer 样式；追溯页传 'pj-cosmos-actions-card' 走卡片样式 */
  variant?: 'drawer' | 'card';
}

export default function AvailableActionsCard({
  actions,
  actionRegistry,
  role,
  node,
  title = '接下来可以',
  variant = 'drawer',
}: Props) {
  const navigate = useNavigate();
  const visibleActions = filterActionsByRole(actions, actionRegistry, role);

  if (visibleActions.length === 0) return null;

  const wrapClass = variant === 'card'
    ? 'pj-insight-card pj-insight-card--actions'
    : 'pj-cosmos-drawer-section';

  return (
    <section className={wrapClass}>
      <div className="pj-cosmos-drawer-section-title">{title}</div>
      <div className="pj-cosmos-drawer-actions">
        {visibleActions.map((a) => {
          const enabled = a.preconditions_met;
          const spec = actionRegistry[a.action_type_id];
          const semantic = spec?.semantic ?? '';
          const targetPath = a.navigates_to;
          const targetReady = !!(targetPath && WORKBENCH_AVAILABLE_PATHS.has(targetPath));
          const businessVerb = ACTION_NAVIGATE_HINT[a.action_type_id] ?? '去处理';
          const navigateHint = targetReady
            ? businessVerb
            : targetPath
              ? '暂未上线'
              : a.mcp_tool_name
                ? '直接执行'
                : '';
          const blockedByCondition = !enabled;
          const pendingRoute = enabled && !!targetPath && !targetReady;
          return (
            <button
              key={a.action_type_id}
              type="button"
              className={`pj-cosmos-action-btn ${blockedByCondition ? 'is-disabled' : ''} ${pendingRoute ? 'is-pending' : ''}`}
              disabled={blockedByCondition}
              title={a.disabled_reason ?? (pendingRoute ? `目标工作面 ${targetPath} 待上线` : semantic)}
              onClick={() => {
                if (blockedByCondition) return;
                if (targetReady && targetPath) {
                  navigate(targetPath);
                } else if (pendingRoute) {
                  alert(`「${a.label}」工作面建设中，敬请期待`);
                }
              }}
            >
              <span className="pj-cosmos-action-row">
                <span className="pj-cosmos-action-label">{a.label}</span>
                {navigateHint && (
                  <span className={`pj-cosmos-action-target ${pendingRoute ? 'is-pending' : ''}`}>{navigateHint}</span>
                )}
              </span>
              {(semantic || a.disabled_reason) && (
                <span className="pj-cosmos-action-hint">
                  {blockedByCondition ? buildDisabledHint(a) : semantic}
                </span>
              )}
            </button>
          );
        })}
      </div>
      {/* node 仅作为未来扩展位（如显示节点上下文），当前不渲染 */}
      {void node}
    </section>
  );
}
