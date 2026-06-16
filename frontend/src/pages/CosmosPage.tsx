import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import AIGradientBackdrop from '@/components/shell/AIGradientBackdrop';
import CosmosCanvas, { type CosmosCanvasHandle } from '@/components/cosmos/CosmosCanvas';
import CosmosStatsCards from '@/components/cosmos/CosmosStatsCards';
import CosmosNodeDrawer from '@/components/cosmos/CosmosNodeDrawer';
import CosmosFilterPanel, { type RiskTier } from '@/components/cosmos/CosmosFilterPanel';
import CosmosSearchBox from '@/components/cosmos/CosmosSearchBox';
import CosmosViewportTools from '@/components/cosmos/CosmosViewportTools';
import { useCosmos, type CosmosRole } from '@/hooks/useCosmos';
import { useRole } from '@/context/RoleContext';
import '@/styles/cosmos.css';

const ENTITY_TYPE_LABELS: Record<string, string> = {
  Material: '物料',
  Supplier: '供应商',
  ManufacturingOrder: '工单',
  SalesOrder: '销售订单',
  ProcessStep: '工序',
  ProcessRoute: '工艺路线',
  Equipment: '设备',
};

// ENTITY_TYPE_COLORS 已移除 — 实体颜色统一走后端 ontology/api.py 的
// NODE_TYPE_COLORS / SOURCE_SYSTEM_COLORS / NODE_GROUP_COLORS 三档降级
// 筛选项图例色直接从节点 .fill 读取，不再前端硬编码

// 全局 RoleContext 的 UserRole 映射到 cosmos role（暂未支持 planner，回退 admin）
const SYSTEM_ROLE_TO_COSMOS_ROLE: Record<string, CosmosRole> = {
  admin: 'admin',
  procurement: 'procurement',
  engineer: 'engineer',
};

export default function CosmosPage() {
  const navigate = useNavigate();
  const { role: systemRole } = useRole();
  const role: CosmosRole = SYSTEM_ROLE_TO_COSMOS_ROLE[systemRole] ?? 'admin';
  const [focusedNodeId, setFocusedNodeId] = useState<string | null>(null);
  const [selectedTiers, setSelectedTiers] = useState<Set<RiskTier>>(
    () => new Set<RiskTier>(),
  );
  const [selectedEntityTypes, setSelectedEntityTypes] = useState<Set<string>>(new Set());
  const [showEdgeLabels, setShowEdgeLabels] = useState(false);
  const canvasRef = useRef<CosmosCanvasHandle | null>(null);
  const pageRef = useRef<HTMLDivElement | null>(null);

  const { data, loading, error } = useCosmos({ role });

  // 当前角色子图中实际存在的实体类型 + 颜色（动态生成）
  const entityTypeOptions = useMemo(() => {
    if (!data) return [];
    const seen = new Map<string, { apiName: string; label: string; color: string }>();
    for (const n of data.nodes) {
      const apiName = n.data?.api_name;
      if (!apiName || seen.has(apiName)) continue;
      seen.set(apiName, {
        apiName,
        label: ENTITY_TYPE_LABELS[apiName] ?? apiName,
        color: n.fill ?? '#94a3b8',
      });
    }
    return [...seen.values()];
  }, [data]);

  // 切角色后，把选中实体类型重置为"全选当前角色子图"
  useEffect(() => {
    if (entityTypeOptions.length === 0) return;
    setSelectedEntityTypes(new Set(entityTypeOptions.map((t) => t.apiName)));
  }, [entityTypeOptions]);

  const focusedNode = useMemo(() => {
    if (!focusedNodeId || !data) return null;
    return data.nodes.find((n) => n.id === focusedNodeId) ?? null;
  }, [focusedNodeId, data]);

  const actionRegistry = data?.action_registry ?? {};

  // 节点按风险档 + 实体类型 双层过滤后再交给 canvas
  const filteredNodes = useMemo(() => {
    if (!data) return [];
    return data.nodes.filter((n) => {
      const tier = n.data?.derived?.risk_tier as string | undefined;
      // 未选中任何风险档 → 全部显示；选中后 → 仅显示匹配的风险档节点
      if (selectedTiers.size > 0 && (tier === 'critical' || tier === 'watch')) {
        if (!selectedTiers.has(tier as RiskTier)) return false;
      }
      const apiName = n.data?.api_name;
      if (apiName && selectedEntityTypes.size > 0 && !selectedEntityTypes.has(apiName)) return false;
      return true;
    });
  }, [data, selectedTiers, selectedEntityTypes]);

  const filteredNodeIds = useMemo(
    () => new Set(filteredNodes.map((n) => n.id)),
    [filteredNodes],
  );

  const filteredEdges = useMemo(() => {
    if (!data) return [];
    return data.edges.filter(
      (e) => filteredNodeIds.has(e.source) && filteredNodeIds.has(e.target),
    );
  }, [data, filteredNodeIds]);

  const toggleTier = (tier: RiskTier) => {
    setSelectedTiers((prev) => {
      const next = new Set(prev);
      if (next.has(tier)) next.delete(tier);
      else next.add(tier);
      return next;
    });
  };

  const toggleEntityType = (apiName: string) => {
    setSelectedEntityTypes((prev) => {
      const next = new Set(prev);
      if (next.has(apiName)) next.delete(apiName);
      else next.add(apiName);
      // 全部取消时复原成全选，避免画布空
      if (next.size === 0) return new Set(entityTypeOptions.map((t) => t.apiName));
      return next;
    });
  };

  useEffect(() => {
    document.title = '本体图谱 · 灵云智';
  }, []);

  const handleFullscreen = () => {
    const el = pageRef.current;
    if (!el) return;
    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else {
      el.requestFullscreen?.();
    }
  };

  return (
    <div ref={pageRef} className="pj-cosmos-page">
      <AIGradientBackdrop intensity="strong" />

      <header className="pj-cosmos-toolbar">
        <div className="pj-cosmos-toolbar-left">
          <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
            <ArrowLeft size={13} /> 返回
          </button>
          <h1 className="pj-cosmos-title">本体图谱</h1>
        </div>
      </header>

      <aside className="pj-cosmos-stats-wrap">
        <CosmosStatsCards data={data} role={role} />
      </aside>

      <CosmosFilterPanel
        selectedTiers={selectedTiers}
        onToggleTier={toggleTier}
        entityTypeOptions={entityTypeOptions}
        selectedEntityTypes={selectedEntityTypes}
        onToggleEntityType={toggleEntityType}
      />

      <div className="pj-cosmos-canvas-wrap">
        {loading && (
          <div className="pj-cosmos-loading">载入本体图谱中…</div>
        )}
        {error && (
          <div className="pj-cosmos-error">图谱加载失败：{error}</div>
        )}
        {data && (
          <CosmosCanvas
            ref={canvasRef}
            nodes={filteredNodes}
            edges={filteredEdges}
            criticalPaths={[]}
            focusedNodeId={focusedNodeId}
            onNodeClick={setFocusedNodeId}
            showEdgeLabels={showEdgeLabels}
            selectedTiers={selectedTiers}
          />
        )}
      </div>

      <CosmosViewportTools
        onCenter={() => canvasRef.current?.reset()}
        onZoomIn={() => canvasRef.current?.zoomIn()}
        onZoomOut={() => canvasRef.current?.zoomOut()}
        onFullscreen={handleFullscreen}
        showEdgeLabels={showEdgeLabels}
        onToggleEdgeLabels={() => setShowEdgeLabels((v) => !v)}
      />

      <div className="pj-cosmos-search-dock">
        <CosmosSearchBox
          nodes={data?.nodes ?? []}
          onSelect={setFocusedNodeId}
        />
      </div>

      <CosmosNodeDrawer
        node={focusedNode}
        actionRegistry={actionRegistry}
        criticalPaths={data?.critical_paths ?? []}
        role={role}
        onClose={() => setFocusedNodeId(null)}
      />
    </div>
  );
}
