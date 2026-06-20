import { useCallback, useEffect, useMemo, useState } from 'react';
import type { GraphNode as ReagraphNode, GraphEdge as ReagraphEdge } from 'reagraph';

export interface GraphData {
  nodes: ReagraphNode[];
  edges: ReagraphEdge[];
}

export interface QueryTraceStep {
  step: number;
  action: string;
  description: string;
  mcp_tool?: string;
  timestamp?: number;
}

export interface OntologyQueryResult {
  object_type: {
    api_name: string;
    display_name: string;
    mcp_tool: string;
    mcp_detail_tool: string;
    source_system: string;
    description: string;
  };
  instances: Record<string, unknown>[];
  query_trace: QueryTraceStep[];
  error?: string;
}

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

function isGraphData(value: unknown): value is GraphData {
  return Boolean(
    value &&
    typeof value === 'object' &&
    Array.isArray((value as GraphData).nodes) &&
    Array.isArray((value as GraphData).edges),
  );
}

export function useOntologyGraph() {
  const [selectedNodeIds, setSelectedNodeIds] = useState<string[]>([]);
  const [activeNodeIds, setActiveNodeIds] = useState<string[]>([]);
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], edges: [] });
  const [loading, setLoading] = useState(true);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [queryResult, setQueryResult] = useState<OntologyQueryResult | null>(null);
  const [querying, setQuerying] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function loadGraph() {
      setLoading(true);
      try {
        const response = await fetch(`${ONTOLOGY_API}/graph`);
        const payload = await response.json().catch(() => null) as
          | GraphData
          | { detail?: string }
          | null;

        if (!response.ok) {
          throw new Error(
            (payload && typeof payload === 'object' && 'detail' in payload && payload.detail) ||
              `图谱接口请求失败（${response.status}）`,
          );
        }

        const data: GraphData = isGraphData(payload)
          ? payload
          : { nodes: [], edges: [] };

        if (!cancelled) {
          setGraphData(data);
          setGraphError(null);
        }
      } catch (err) {
        // 不 fallback 假数据：接口失败显式报错，由页面显示错误态（守"不出假数据"铁律）
        if (!cancelled) {
          setGraphData({ nodes: [], edges: [] });
          setGraphError(`图谱加载失败: ${err instanceof Error ? err.message : String(err)}`);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void loadGraph();

    return () => {
      cancelled = true;
    };
  }, []);

  const neighborMap = useMemo(() => {
    const map = new Map<string, Set<string>>();
    for (const edge of graphData.edges) {
      if (!map.has(edge.source)) map.set(edge.source, new Set());
      if (!map.has(edge.target)) map.set(edge.target, new Set());
      map.get(edge.source)!.add(edge.target);
      map.get(edge.target)!.add(edge.source);
    }
    return map;
  }, [graphData.edges]);

  const expandWithNeighbors = useCallback((nodeIds: string[]) => {
    const expanded = new Set(nodeIds);
    for (const id of nodeIds) {
      const neighbors = neighborMap.get(id);
      if (neighbors) for (const n of neighbors) expanded.add(n);
    }
    return expanded;
  }, [neighborMap]);

  const connectedEdgeIds = useCallback((nodeIdSet: Set<string>) => {
    return graphData.edges
      .filter((e) => nodeIdSet.has(e.source) && nodeIdSet.has(e.target))
      .map((e) => e.id);
  }, [graphData.edges]);

  const highlightNodes = useCallback((nodeIds: string[]) => {
    const expanded = expandWithNeighbors(nodeIds);
    setSelectedNodeIds(nodeIds);
    const neighborOnly = [...expanded].filter((id) => !nodeIds.includes(id));
    const edgeIds = connectedEdgeIds(expanded);
    setActiveNodeIds([...neighborOnly, ...edgeIds]);
  }, [expandWithNeighbors, connectedEdgeIds]);

  const highlightNodeWithNeighbors = useCallback((nodeId: string) => {
    const neighbors = neighborMap.get(nodeId) ?? new Set<string>();
    const allNodes = new Set([nodeId, ...neighbors]);
    setSelectedNodeIds([nodeId]);
    const edgeIds = connectedEdgeIds(allNodes);
    setActiveNodeIds([...neighbors, ...edgeIds]);
  }, [neighborMap, connectedEdgeIds]);

  const clearHighlight = useCallback(() => {
    setSelectedNodeIds([]);
    setActiveNodeIds([]);
    setQueryResult(null);
  }, []);

  const queryInstances = useCallback(async (objectTypeRid: string, params: Record<string, unknown> = {}) => {
    setQuerying(true);
    setQueryResult(null);
    try {
      const resp = await fetch(`${ONTOLOGY_API}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ object_type_rid: objectTypeRid, params }),
      });
      if (!resp.ok) throw new Error(`${resp.status}`);
      const data: OntologyQueryResult = await resp.json();
      setQueryResult(data);
      return data;
    } catch {
      // 不 fallback 假数据：查询失败返回 null，由页面处理空态
      setQueryResult(null);
      return null;
    } finally {
      setQuerying(false);
    }
  }, []);

  return {
    graphData,
    loading,
    graphError,
    selections: selectedNodeIds,
    actives: activeNodeIds,
    highlightNodes,
    highlightNodeWithNeighbors,
    expandWithNeighbors,
    clearHighlight,
    queryInstances,
    queryResult,
    querying,
  };
}
