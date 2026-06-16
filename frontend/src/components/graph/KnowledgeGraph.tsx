import { useRef, useCallback, useMemo, useEffect, useState } from 'react';
import {
  GraphCanvas,
  GraphCanvasRef,
  GraphNode,
  GraphEdge,
  InternalGraphNode,
  Theme,
  lightTheme,
  Sphere,
} from 'reagraph';

export type GraphLayoutType =
  | 'forceDirected2d'
  | 'circular2d'
  | 'treeTd2d' | 'treeLr2d'
  | 'radialOut2d'
  | 'hierarchicalTd' | 'hierarchicalLr'
  | 'nooverlap';

interface KnowledgeGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selections?: string[];
  actives?: string[];
  layoutType?: GraphLayoutType;
  enableClustering?: boolean;
  onNodeClick?: (nodeId: string) => void;
}

const factoryTheme: Theme = {
  ...lightTheme,
  canvas: { background: '' },
  node: {
    ...lightTheme.node,
    fill: '#4f8ef7',
    activeFill: '#1d4ed8',
    opacity: 1,
    selectedOpacity: 1,
    inactiveOpacity: 0.15,
    label: {
      color: '#1e293b',
      stroke: 'rgba(255,255,255,0.85)',
      activeColor: '#1d4ed8',
    },
  },
  ring: { fill: '#c7d9fd', activeFill: '#4f8ef7' },
  edge: {
    ...lightTheme.edge,
    fill: '#c7d9fd',
    activeFill: '#4f8ef7',
    opacity: 0.7,
    selectedOpacity: 1,
    inactiveOpacity: 0.05,
    label: {
      color: '#64748b',
      stroke: 'rgba(255,255,255,0.85)',
      activeColor: '#1d4ed8',
      fontSize: 6,
    },
  },
  arrow: { fill: '#93c5fd', activeFill: '#4f8ef7' },
  cluster: {
    stroke: '#bfdbfe',
    opacity: 0.8,
    selectedOpacity: 1,
    inactiveOpacity: 0.1,
    label: { stroke: 'rgba(255,255,255,0.85)', color: '#475569' },
  },
  lasso: { border: '1px solid #3b82f6', background: 'rgba(59,130,246,0.08)' },
};

const MINIMAP_W = 130;
const MINIMAP_H = 86;
const MINIMAP_PAD = 10;

interface MinimapDot { x: number; y: number; selected: boolean; active: boolean }

function GraphMinimap({ posMap, selections, actives }: {
  posMap: React.RefObject<Map<string, { x: number; y: number }>>;
  selections: string[];
  actives: string[];
}) {
  const [dots, setDots] = useState<MinimapDot[]>([]);
  const rafRef = useRef<number>(0);

  useEffect(() => {
    const tick = () => {
      const map = posMap.current;
      if (map && map.size > 0) {
        const entries = [...map.entries()];
        const xs = entries.map(([, p]) => p.x);
        const ys = entries.map(([, p]) => p.y);
        const minX = Math.min(...xs), maxX = Math.max(...xs);
        const minY = Math.min(...ys), maxY = Math.max(...ys);
        const rangeX = maxX - minX || 1;
        const rangeY = maxY - minY || 1;

        setDots(entries.map(([id, p]) => ({
          x: MINIMAP_PAD + ((p.x - minX) / rangeX) * (MINIMAP_W - MINIMAP_PAD * 2),
          y: MINIMAP_PAD + ((p.y - minY) / rangeY) * (MINIMAP_H - MINIMAP_PAD * 2),
          selected: selections.includes(id),
          active: actives.includes(id),
        })));
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [posMap, selections, actives]);

  if (dots.length === 0) return null;

  return (
    <div style={{
      position: 'absolute',
      bottom: 16,
      right: 16,
      zIndex: 3,
      borderRadius: 10,
      overflow: 'hidden',
      background: 'rgba(255,255,255,0.55)',
      backdropFilter: 'blur(10px)',
      WebkitBackdropFilter: 'blur(10px)',
      border: '1px solid rgba(255,255,255,0.6)',
      boxShadow: '0 4px 16px rgba(15,23,42,0.10)',
      width: MINIMAP_W,
      height: MINIMAP_H,
    }}>
      <svg width={MINIMAP_W} height={MINIMAP_H}>
        {dots.map((d, i) => (
          <circle
            key={i}
            cx={d.x}
            cy={d.y}
            r={d.selected ? 4.5 : d.active ? 3.5 : 2.5}
            fill={d.selected ? '#6366f1' : d.active ? '#4f8ef7' : '#93c5fd'}
            opacity={d.selected || d.active ? 1 : 0.65}
          />
        ))}
      </svg>
    </div>
  );
}

export default function KnowledgeGraph({
  nodes,
  edges,
  selections = [],
  actives = [],
  layoutType = 'forceDirected2d',
  enableClustering = false,
  onNodeClick,
}: KnowledgeGraphProps) {
  const graphRef = useRef<GraphCanvasRef | null>(null);
  const posMap = useRef<Map<string, { x: number; y: number }>>(new Map());

  const handleNodeClick = useCallback(
    (node: InternalGraphNode) => {
      onNodeClick?.(node.id);
    },
    [onNodeClick],
  );

  const layoutOverrides = useMemo(
    () => ({ nodeLevelRatio: 1.5, linkDistance: 80 }),
    [],
  );

  const canCluster = enableClustering && layoutType === 'forceDirected2d';

  return (
    <div className="w-full h-full" style={{ background: 'transparent', position: 'relative' }}>
      <GraphCanvas
        ref={graphRef}
        nodes={nodes}
        edges={edges}
        theme={factoryTheme}
        layoutType={layoutType}
        clusterAttribute={canCluster ? 'group' : undefined}
        selections={selections}
        actives={actives}
        animated
        draggable
        labelType="nodes"
        labelFontUrl="/fonts/NotoSansSC-Regular.ttf"
        sizingType="centrality"
        edgeArrowPosition="end"
        edgeInterpolation="curved"
        defaultNodeSize={6}
        minNodeSize={3}
        maxNodeSize={14}
        glOptions={{ alpha: true }}
        onNodeClick={handleNodeClick}
        layoutOverrides={layoutOverrides}
        renderNode={({ node, ...rest }) => {
          if (node.position) {
            posMap.current.set(node.id, { x: node.position.x, y: node.position.y });
          }
          return (
            <Sphere
              {...rest}
              node={node}
              color={
                rest.active ? '#1d4ed8' :
                rest.selected ? '#6366f1' :
                '#4f8ef7'
              }
            />
          );
        }}
      />
      <GraphMinimap posMap={posMap} selections={selections} actives={actives} />
    </div>
  );
}
