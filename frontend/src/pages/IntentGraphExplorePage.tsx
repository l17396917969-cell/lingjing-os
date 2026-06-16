import { useEffect, useState, useCallback, useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, RefreshCw, Sparkles } from 'lucide-react';
import AIGradientBackdrop from '@/components/shell/AIGradientBackdrop';
import CosmosCanvas from '@/components/cosmos/CosmosCanvas';
import CosmosNodeDrawer from '@/components/cosmos/CosmosNodeDrawer';
import {
  NodeStatusCard,
  SubstitutesCard,
  RelatedOrdersCard,
  ProcessRoutesCard,
  CriticalPathsCard,
  AvailableActionsCard,
  findCenterNode,
  findNodeById,
} from '@/components/cosmos/insights';
import { useCosmos, type CosmosRole } from '@/hooks/useCosmos';
import { useRole } from '@/context/RoleContext';
import '@/styles/cosmos.css';

const SYSTEM_ROLE_TO_COSMOS_ROLE: Record<string, CosmosRole> = {
  admin: 'admin',
  procurement: 'procurement',
  engineer: 'engineer',
};

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';
const EVENT_ID_PATTERN = /^EVT-[A-Z]+-/i;

export default function IntentGraphExplorePage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialEntity = searchParams.get('entity') ?? '';

  const { role: systemRole } = useRole();
  const role: CosmosRole = SYSTEM_ROLE_TO_COSMOS_ROLE[systemRole] ?? 'admin';

  const [entityInput, setEntityInput] = useState(initialEntity);
  const [activeFocus, setActiveFocus] = useState(
    EVENT_ID_PATTERN.test(initialEntity) ? '' : initialEntity,
  );
  const [drawerNodeId, setDrawerNodeId] = useState<string | null>(null);
  const [highlightNodeId, setHighlightNodeId] = useState<string | null>(null);
  const [routeHint, setRouteHint] = useState<string | null>(null);
  const [resolvingEvent, setResolvingEvent] = useState(false);
  const [resolveError, setResolveError] = useState<string | null>(null);

  const { data, loading, error } = useCosmos({
    role,
    focus: activeFocus || undefined,
    depth: 1,
  });

  // 中心节点：cosmos response._meta.focus 给出
  const centerId = data?._meta?.focus ?? null;
  const centerNode = useMemo(() => findCenterNode(data, centerId), [data, centerId]);
  const drawerNode = drawerNodeId ? findNodeById(data, drawerNodeId) : centerNode;

  // URL entity 变化时：识别事件号自动 resolve 成 affectedEntity
  useEffect(() => {
    if (!initialEntity) {
      setResolvingEvent(false);
      setResolveError(null);
      return;
    }

    if (!EVENT_ID_PATTERN.test(initialEntity)) {
      setResolveError(null);
      setActiveFocus(initialEntity);
      setEntityInput(initialEntity);
      return;
    }

    let cancelled = false;
    setResolvingEvent(true);
    setResolveError(null);
    fetch(`${ONTOLOGY_API}/events/${encodeURIComponent(initialEntity)}`)
      .then(async (resp) => {
        if (!resp.ok) throw new Error(`event ${resp.status}`);
        return resp.json();
      })
      .then((payload) => {
        if (cancelled) return;
        const affected = (payload?.affectedEntity ?? '').toString().trim();
        if (!affected) {
          setResolveError(`事件 ${initialEntity} 没有关联实体，无法定位图谱`);
          setActiveFocus('');
          setEntityInput(initialEntity);
          return;
        }
        setActiveFocus(affected);
        setEntityInput(affected);
      })
      .catch((err) => {
        if (cancelled) return;
        setResolveError(`无法解析事件 ${initialEntity}：${err.message ?? err}`);
        setActiveFocus('');
        setEntityInput(initialEntity);
      })
      .finally(() => {
        if (!cancelled) setResolvingEvent(false);
      });

    return () => {
      cancelled = true;
    };
  }, [initialEntity]);

  const handleSearch = useCallback(async () => {
    const v = entityInput.trim();
    if (!v) return;
    setRouteHint(null);
    setEntityInput(v);
    setSearchParams({ entity: v });
    if (!EVENT_ID_PATTERN.test(v)) {
      setActiveFocus(v);
    }
    setDrawerNodeId(null);
  }, [entityInput, setSearchParams]);

  const handleNodeClick = useCallback((nodeId: string | null) => {
    setDrawerNodeId(nodeId);
  }, []);

  const handleNodeHighlight = useCallback((nodeId: string) => {
    setHighlightNodeId(nodeId);
    setDrawerNodeId(nodeId);
    setTimeout(() => setHighlightNodeId(null), 1500);
  }, []);

  const handleRefocus = useCallback(() => {
    if (!drawerNode || !drawerNode.label) return;
    const v = drawerNode.label;
    setEntityInput(v);
    setSearchParams({ entity: v });
    setActiveFocus(v);
    setDrawerNodeId(null);
  }, [drawerNode, setSearchParams]);

  const stats = data?._meta;
  const nodeCount = data?.nodes.length ?? 0;
  const edgeCount = data?.edges.length ?? 0;

  return (
    <div className="pj-cosmos-page pj-intent-graph-page">
      <AIGradientBackdrop />

      <header className="pj-cosmos-toolbar">
        <div className="pj-cosmos-toolbar-left">
          <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
            <ArrowLeft size={13} /> 返回
          </button>
          <Sparkles size={14} className="pj-intent-topbar-icon" />
          <h1 className="pj-cosmos-title">关联追溯</h1>
          {activeFocus && (
            <>
              <span className="pj-intent-topbar-sep">/</span>
              <span className="pj-cosmos-subtitle">{activeFocus}</span>
            </>
          )}
        </div>
        {stats && stats.scope === 'focus' && nodeCount > 0 && (
          <div className="pj-cosmos-toolbar-meta">
            {nodeCount} 个相关对象 · {edgeCount} 条关联
          </div>
        )}
      </header>

      <div className="pj-cosmos-canvas-wrap">
        {resolvingEvent && (
          <div className="pj-cosmos-loading">
            <RefreshCw size={16} className="pj-intent-graph-spin" /> 正在解析事件关联实体…
          </div>
        )}
        {resolveError && !resolvingEvent && (
          <div className="pj-cosmos-empty">
            {resolveError}
          </div>
        )}
        {!resolvingEvent && !resolveError && loading && (
          <div className="pj-cosmos-loading">
            <RefreshCw size={16} className="pj-intent-graph-spin" /> 探索中…
          </div>
        )}
        {!resolvingEvent && !resolveError && error && (
          <div className="pj-cosmos-error">
            探索失败：{error}
            <button type="button" onClick={() => setActiveFocus((v) => v + '')}>重试</button>
          </div>
        )}
        {!resolvingEvent && !resolveError && !loading && !error && data && nodeCount > 0 && (
          <CosmosCanvas
            nodes={data.nodes}
            edges={data.edges}
            criticalPaths={data.critical_paths}
            focusedNodeId={highlightNodeId ?? drawerNodeId ?? centerId}
            onNodeClick={handleNodeClick}
            highlightCriticalPaths={true}
            showEdgeLabels={true}
            disableSelection
          />
        )}
        {!resolvingEvent && !resolveError && !loading && !error && data && nodeCount === 0 && (
          <div className="pj-cosmos-empty">
            未找到匹配 "{activeFocus}" 的对象。<br />
            试试输入零件名（如 "Polyfuse"）或工单号（如 "MO-2026-001"）。
          </div>
        )}
      </div>

      {/* 左侧浮动卡片：始终显示焦点实体（用户进来要看的那个），不跟随点击 */}
      {data && centerNode && (
        <div className="pj-intent-cards-col pj-intent-cards-col--left">
          <NodeStatusCard node={centerNode} title="中心节点" />
          <SubstitutesCard data={data} centerId={centerId} onNodeHighlight={handleNodeHighlight} />
          <AvailableActionsCard
            actions={centerNode.data.derived?.available_actions ?? []}
            actionRegistry={data.action_registry}
            role={role}
            node={centerNode}
            variant="card"
            title="对此节点可执行"
          />
        </div>
      )}

      {/* 右侧浮动卡片：始终显示焦点实体的关联视图 */}
      {data && centerNode && (
        <div className="pj-intent-cards-col pj-intent-cards-col--right">
          <RelatedOrdersCard data={data} centerId={centerId} onNodeHighlight={handleNodeHighlight} />
          <ProcessRoutesCard data={data} centerId={centerId} onNodeHighlight={handleNodeHighlight} />
          <CriticalPathsCard paths={data.critical_paths} centerId={centerId} />
        </div>
      )}

      {/* 节点抽屉：点击节点时展开（与 cosmos 完全一致） */}
      {drawerNodeId && drawerNode && data && (
        <CosmosNodeDrawer
          node={drawerNode}
          actionRegistry={data.action_registry}
          criticalPaths={data.critical_paths}
          role={role}
          onClose={() => setDrawerNodeId(null)}
        />
      )}

      {/* 节点详情条：选中非中心节点时显示"以此为焦点继续追溯" */}
      {drawerNode && drawerNodeId && drawerNodeId !== centerId && (
        <div className="pj-intent-overlay pj-intent-overlay--node-strip">
          <div className="pj-intent-node-strip pj-glass-panel">
            <span className="pj-intent-node-strip-type">{drawerNode.data?.api_name ?? '对象'}</span>
            <span className="pj-intent-node-strip-name">{drawerNode.label}</span>
            <button
              type="button"
              className="pj-intent-node-strip-explore"
              onClick={handleRefocus}
            >
              以此为焦点继续追溯 →
            </button>
          </div>
        </div>
      )}

      {/* 底部追问输入框 */}
      <div className="pj-cosmos-search-dock">
        {routeHint && (
          <div className="pj-intent-route-hint">{routeHint}</div>
        )}
        <div className="pj-cosmos-search-box">
          <input
            type="text"
            className="pj-cosmos-search-input"
            placeholder="输入实体名切换追溯焦点，如：Polyfuse / MO-2026-001"
            value={entityInput}
            onChange={(e) => setEntityInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
          />
          <button
            type="button"
            className="pj-cosmos-search-btn"
            onClick={handleSearch}
          >
            追溯
          </button>
        </div>
      </div>
    </div>
  );
}
