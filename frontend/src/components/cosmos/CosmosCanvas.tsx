import { useMemo, useRef, useImperativeHandle, useEffect, useState, forwardRef } from 'react';
import {
  GraphCanvas,
  GraphCanvasRef,
  Theme,
  lightTheme,
} from 'reagraph';
import * as THREE from 'three';
import type { NodeRendererProps } from 'reagraph';
import type { CosmosNode, CosmosEdge, CosmosCriticalPath } from '@/hooks/useCosmos';

export interface CosmosCanvasHandle {
  zoomIn: () => void;
  zoomOut: () => void;
  reset: () => void;
}

interface Props {
  nodes: CosmosNode[];
  edges: CosmosEdge[];
  criticalPaths: CosmosCriticalPath[];
  focusedNodeId: string | null;
  onNodeClick: (nodeId: string | null) => void;
  highlightCriticalPaths?: boolean;
  showEdgeLabels?: boolean;
  /** 单实体追溯页：不走 selections/actives 高亮（所有节点维持基础显示） */
  disableSelection?: boolean;
  /** 当前选中的风险档：仅当 tier 在集合中时才上 RISK_FILL 颜色，否则走后端原生色 */
  selectedTiers?: Set<string>;
  /** 多节点同时高亮(意图答问页图谱抽屉用):传入则覆盖 focusedNodeId 的单点高亮逻辑,
   * 所有 highlight 节点 + 1 跳邻居进 actives,其余节点 dim */
  highlightedNodeIds?: string[];
}

const RISK_FILL: Record<string, string> = {
  critical: '#ef4444',
  watch:    '#f59e0b',
  // safe 不覆盖颜色：正常状态不需要特殊标记，走实体类型色即可
};

// TYPE_FILL 已移除 — 实体类型颜色统一由后端 ontology/api.py 的
// NODE_TYPE_COLORS / SOURCE_SYSTEM_COLORS / NODE_GROUP_COLORS 三档降级决定
// 前端仅保留 RISK_FILL 作为最高优先级覆盖（红色/琥珀色警告）

// scene → 已注入的灯组，避免重复注入 + 正确 cleanup
const _sceneLights = new Map<object, THREE.Light[]>();

function EnhancedSphere({ node, size, active, selected, dimMode }: NodeRendererProps & { dimMode?: boolean }) {
  const meshRef = useRef<THREE.Mesh>(null);
  const s = (size ?? 8) * 0.9;
  // 用 node.fill 而不是 color，避免 activeFill 覆盖节点本色
  const nodeColor = (node as unknown as { fill?: string }).fill ?? '#94a3b8';
  // dimMode=true 表示当前在"有选中 + 全景态"，未在 actives 里的节点要半透
  const dimmed = !!dimMode && !active && !selected;

  useEffect(() => {
    if (!meshRef.current) return;
    let obj: THREE.Object3D = meshRef.current;
    while (obj.parent) obj = obj.parent;
    if (!(obj as THREE.Scene).isScene) return;
    const scene = obj as THREE.Scene;
    if (_sceneLights.has(scene)) return;  // 已注入，跳过

    const key = new THREE.DirectionalLight(0xffffff, 0.6);
    key.position.set(400, 500, 300);
    const fill = new THREE.DirectionalLight(0x99aaee, 0.25);
    fill.position.set(-300, -200, 200);
    const rim = new THREE.DirectionalLight(0xaaddff, 0.3);
    rim.position.set(0, 0, -500);
    scene.add(key, fill, rim);
    _sceneLights.set(scene, [key, fill, rim]);
    // 不在这里 cleanup：灯跟 scene 生命周期绑定，不跟单个球绑定
  }, []);

  return (
    <mesh ref={meshRef}>
      <sphereGeometry args={[s, 40, 40]} />
      {/* 磨砂内发光玻璃球：emissive 用白色做纯亮度提升，不叠加饱和色避免过曝 */}
      <meshPhysicalMaterial
        color={nodeColor}
        roughness={0.38}
        metalness={0.0}
        transmission={dimmed ? 0.0 : 0.35}
        thickness={6.0}
        ior={1.45}
        clearcoat={dimmed ? 0.0 : 0.4}
        clearcoatRoughness={0.25}
        emissive={'#ffffff'}
        emissiveIntensity={selected ? 0.08 : active ? 0.04 : 0.0}
        transparent={dimmed}
        opacity={dimmed ? 0.22 : 1.0}
        depthWrite={!dimmed}
      />
    </mesh>
  );
}

const BASE_COSMOS_THEME: Theme = {
  ...lightTheme,
  canvas: { background: '' },
  node: {
    ...lightTheme.node,
    fill: '#94a3b8',
    activeFill: '#1d4ed8',
    opacity: 1,
    selectedOpacity: 1,
    inactiveOpacity: 0.18,
    label: {
      color: '#0f172a',
      stroke: '#ffffff',
      activeColor: '#0f172a',
    },
  },
  ring: { fill: '#cbd5e1', activeFill: '#60a5fa' },
  edge: {
    ...lightTheme.edge,
    fill: 'rgba(148,163,184,0.45)',
    activeFill: '#60a5fa',
    opacity: 0.55,
    selectedOpacity: 1,
    inactiveOpacity: 0.06,
    label: {
      color: '#475569',
      stroke: '#ffffff',
      activeColor: '#1d4ed8',
      fontSize: 6,
    },
  },
  arrow: { fill: 'rgba(148,163,184,0.55)', activeFill: '#60a5fa' },
  cluster: {
    stroke: '#475569',
    opacity: 0.4,
    selectedOpacity: 0.7,
    inactiveOpacity: 0.06,
    label: { stroke: '#ffffff', color: '#0f172a' },
  },
  lasso: { border: '1px solid #60a5fa', background: 'rgba(96,165,250,0.08)' },
};

const CosmosCanvas = forwardRef<CosmosCanvasHandle, Props>(function CosmosCanvas({
  nodes,
  edges,
  criticalPaths: _criticalPaths,
  focusedNodeId,
  onNodeClick,
  highlightCriticalPaths: _highlightCriticalPaths,
  showEdgeLabels = false,
  disableSelection = false,
  selectedTiers,
  highlightedNodeIds,
}, ref) {
  const graphRef = useRef<GraphCanvasRef | null>(null);
  const hoveredRef = useRef(false);
  const [autoEdgeLabels, setAutoEdgeLabels] = useState(false);

  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const tick = () => {
      const ctrl = graphRef.current?.getControls?.() as
        | { distance?: number; rotate?: (a: number, p: number, t?: boolean) => void }
        | undefined;
      if (ctrl) {
        if (typeof ctrl.distance === 'number') {
          const near = ctrl.distance < 1500;
          setAutoEdgeLabels((prev) => (prev !== near ? near : prev));
        }
        if (!hoveredRef.current && typeof ctrl.rotate === 'function') {
          const t = performance.now() - start;
          const dPolar = Math.cos(t * 0.001) * 0.0005;
          ctrl.rotate(0.0015, dPolar, false);
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  const effectiveShowEdgeLabels = showEdgeLabels || autoEdgeLabels;

  useImperativeHandle(ref, () => ({
    zoomIn: () => graphRef.current?.zoomIn?.(),
    zoomOut: () => graphRef.current?.zoomOut?.(),
    reset: () => graphRef.current?.resetControls?.(true),
  }), []);

  const styledNodes = useMemo(() => {
    return nodes.map((n) => {
      const tier = n.data?.derived?.risk_tier;
      // 仅当用户主动选中了该风险档时才上 RISK_FILL，否则走后端原生色
      const fill = (tier && selectedTiers?.has(tier) && RISK_FILL[tier]) || n.fill;
      const sizeBoost = tier === 'critical' ? 14 : tier === 'watch' ? 11 : 8;
      return {
        ...n,
        fill,
        size: n.id === focusedNodeId ? Math.max(sizeBoost, 16) : sizeBoost,
      };
    });
  }, [nodes, focusedNodeId, selectedTiers]);

  const styledEdges = useMemo(() => {
    return edges.map((e) => ({ ...e, size: 1 }));
  }, [edges]);

  const { selections, actives } = useMemo(() => {
    // 多节点高亮模式(意图答问页图谱抽屉):highlightedNodeIds 非空时优先
    if (highlightedNodeIds && highlightedNodeIds.length > 0) {
      const highlightSet = new Set(highlightedNodeIds);
      const connectedEdgeIds = edges
        .filter((e) => highlightSet.has(e.source) || highlightSet.has(e.target))
        .map((e) => e.id);
      const connectedNodeIds = edges
        .filter((e) => highlightSet.has(e.source) || highlightSet.has(e.target))
        .flatMap((e) => [e.source, e.target])
        .filter((id) => !highlightSet.has(id));
      return {
        selections: [...highlightSet],
        actives: [...connectedEdgeIds, ...connectedNodeIds, ...highlightSet],
      };
    }
    if (!focusedNodeId) return { selections: [] as string[], actives: undefined };
    if (disableSelection) {
      // 单实体页：不给 selections/actives，让所有节点走 theme.node.opacity=1 不被衰减；
      // 焦点放大已由 styledNodes 的 size 直接加 boost 处理
      return { selections: [] as string[], actives: undefined };
    }
    const connectedEdgeIds = edges
      .filter((e) => e.source === focusedNodeId || e.target === focusedNodeId)
      .map((e) => e.id);
    const connectedNodeIds = edges
      .filter((e) => e.source === focusedNodeId || e.target === focusedNodeId)
      .flatMap((e) => [e.source, e.target])
      .filter((id) => id !== focusedNodeId);
    return {
      selections: [focusedNodeId],
      actives: [...connectedEdgeIds, ...connectedNodeIds, focusedNodeId],
    };
  }, [focusedNodeId, edges, disableSelection, highlightedNodeIds]);

  const dimNonActive = (highlightedNodeIds && highlightedNodeIds.length > 0) || (!disableSelection && !!focusedNodeId);

  // 有焦点+全景态时非连接节点文字 dim，单实体页/无焦点时全深色
  // 关键：reagraph Label 内部 fillOpacity = opacity，半透 + 白描边 + 小字号会看不清
  // 所以 dim 状态下 inactiveOpacity 设 1 让 label 全不透，靠纯色区分；球的半透由 EnhancedSphere 自己处理
  const theme: Theme = useMemo(() => ({
    ...BASE_COSMOS_THEME,
    node: {
      ...BASE_COSMOS_THEME.node,
      // activeFill 保持原色：用 EnhancedSphere 的 node.fill，不靠 activeFill
      activeFill: '#94a3b8',
      // dim 状态下 inactiveOpacity 给 1：验证字色修改是否生效（按用户要求）
      inactiveOpacity: dimNonActive ? 1 : (BASE_COSMOS_THEME.node?.inactiveOpacity ?? 0.18),
      label: {
        // dim 字色用 slate-900 #0f172a：fillOpacity=0.3 衰减后仍能识别
        color: dimNonActive ? '#0f172a' : '#0f172a',
        stroke: '#ffffff',
        activeColor: '#0f172a',
      },
    },
    edge: {
      ...BASE_COSMOS_THEME.edge,
      label: {
        color: dimNonActive ? '#475569' : '#475569',
        stroke: '#ffffff',
        // 边线变蓝高亮，但 label 文字保持深色，不再蓝
        activeColor: '#1f2937',
        fontSize: 6,
      },
    },
  }), [dimNonActive]);

  return (
    <div
      className="pj-cosmos-canvas"
      onMouseEnter={() => { hoveredRef.current = true; }}
      onMouseLeave={() => { hoveredRef.current = false; }}
    >
      <GraphCanvas
        ref={graphRef}
        nodes={styledNodes}
        edges={styledEdges}
        theme={theme}
        layoutType="forceDirected3d"
        cameraMode="rotate"
        selections={selections}
        actives={actives}
        animated
        draggable
        labelType={effectiveShowEdgeLabels ? 'all' : 'nodes'}
        edgeLabelPosition="natural"
        labelFontUrl="/fonts/NotoSansSC-Regular.ttf"
        sizingType="default"
        edgeArrowPosition="end"
        edgeInterpolation="curved"
        defaultNodeSize={8}
        minNodeSize={5}
        maxNodeSize={18}
        glOptions={{ alpha: true }}
        onNodeClick={(node) => onNodeClick(node.id)}
        onCanvasClick={() => onNodeClick(null)}
        renderNode={(props) => <EnhancedSphere {...props} dimMode={dimNonActive} />}
      />
    </div>
  );
});

export default CosmosCanvas;
