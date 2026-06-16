import React, { useCallback, useMemo, useState } from 'react';
import { Loader2 } from 'lucide-react';
import KnowledgeGraph from '@/components/graph/KnowledgeGraph';
import type { GraphData } from '@/hooks/useOntologyGraph';

interface EventGraphPanelProps {
  graphData: GraphData | null;
  loading: boolean;
  seedNodeId?: string;
  // Phase 2: highlighted path node IDs driven by SSE agent trace
  highlightedPath?: string[];
}

export const EventGraphPanel: React.FC<EventGraphPanelProps> = ({
  graphData,
  loading,
  seedNodeId,
  highlightedPath = [],
}) => {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(
    seedNodeId ?? null,
  );

  const handleNodeClick = useCallback((nodeId: string) => {
    setSelectedNodeId((prev) => (prev === nodeId ? null : nodeId));
  }, []);

  const selections = useMemo(
    () => (selectedNodeId ? [selectedNodeId] : []),
    [selectedNodeId],
  );

  const actives = useMemo(() => {
    const set = new Set(highlightedPath);
    if (selectedNodeId) set.delete(selectedNodeId);
    return [...set];
  }, [highlightedPath, selectedNodeId]);

  if (loading) {
    return (
      <div className="pj-el-graph-loading">
        <Loader2 className="pj-el-graph-loading__icon" />
        <span>加载知识图谱...</span>
      </div>
    );
  }

  if (!graphData || graphData.nodes.length === 0) {
    return (
      <div className="pj-el-graph-empty">
        <p>暂无图谱数据</p>
        {seedNodeId && (
          <p className="pj-el-graph-empty__seed">种子节点：{seedNodeId}</p>
        )}
      </div>
    );
  }

  return (
    <div className="pj-el-graph-canvas">
      {seedNodeId && (
        <div className="pj-el-graph-seed">
          <span className="pj-el-graph-seed__label">种子节点</span>
          <span className="pj-el-graph-seed__value">{seedNodeId}</span>
        </div>
      )}
      <KnowledgeGraph
        nodes={graphData.nodes}
        edges={graphData.edges}
        selections={selections}
        actives={actives}
        layoutType="forceDirected2d"
        onNodeClick={handleNodeClick}
      />
    </div>
  );
};
