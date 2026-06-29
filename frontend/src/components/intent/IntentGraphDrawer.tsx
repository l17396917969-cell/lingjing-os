import { useEffect, useMemo, useState, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronRight, ChevronLeft, Network, ExternalLink } from 'lucide-react';
import CosmosCanvas, { type CosmosCanvasHandle } from '@/components/cosmos/CosmosCanvas';
import { useCosmos } from '@/hooks/useCosmos';

interface IntentGraphDrawerProps {
  /** 当前对话所有 turn 的 sources 累加(node id 完整带前缀,如 'part:IC ATmega328P') */
  highlightedNodeIds: string[];
}

const STORAGE_KEY = 'intent-graph-drawer-open';

/**
 * 意图答问页右侧图谱抽屉(深度分析模式辅助呈现)。
 * - 默认收起,点击折叠把手切换
 * - sessionStorage 保留收起态(只在本次浏览会话保留)
 * - 复用 cosmos 同源 reagraph + 数据(useCosmos role=admin 全谱)
 * - 按 highlightedNodeIds 精确点亮(节点 + 1 跳邻居),其余 dim
 * - 不让用户在抽屉里做 cosmos 主页所有交互(简化:disableSelection + selectedTiers=空Set)
 */
export default function IntentGraphDrawer({ highlightedNodeIds }: IntentGraphDrawerProps) {
  const navigate = useNavigate();
  const canvasRef = useRef<CosmosCanvasHandle>(null);
  const [open, setOpen] = useState<boolean>(() => {
    try {
      return sessionStorage.getItem(STORAGE_KEY) === '1';
    } catch {
      return false;
    }
  });

  const { data, loading, error } = useCosmos({ role: 'admin' });

  // 持久化开合状态(本次会话)
  useEffect(() => {
    try {
      sessionStorage.setItem(STORAGE_KEY, open ? '1' : '0');
    } catch {
      /* ignore */
    }
  }, [open]);

  const nodes = data?.nodes ?? [];
  const edges = data?.edges ?? [];
  const criticalPaths = data?.critical_paths ?? [];

  // 命中节点（sources 里能在图谱找到的）
  const matchedHighlights = useMemo(() => {
    if (highlightedNodeIds.length === 0 || nodes.length === 0) return [];
    const nodeIdSet = new Set(nodes.map((n) => n.id));
    return highlightedNodeIds.filter((id) => nodeIdSet.has(id));
  }, [highlightedNodeIds, nodes]);

  // 子图：命中节点 + 1 跳邻居，不相关节点剔出
  const subgraph = useMemo(() => {
    if (matchedHighlights.length === 0) return { nodes, edges };
    const hitSet = new Set(matchedHighlights);
    const neighborIds = new Set<string>();
    const subEdges = edges.filter((e) => hitSet.has(e.source) || hitSet.has(e.target));
    subEdges.forEach((e) => {
      neighborIds.add(e.source);
      neighborIds.add(e.target);
    });
    const visibleIds = new Set([...hitSet, ...neighborIds]);
    return {
      nodes: nodes.filter((n) => visibleIds.has(n.id)),
      edges: subEdges,
    };
  }, [matchedHighlights, nodes, edges]);

  return (
    <aside className={`pj-iansr-graph-drawer${open ? ' is-open' : ' is-collapsed'}`}>
      {/* 折叠把手 */}
      <button
        type="button"
        className="pj-iansr-graph-handle"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        title={open ? '收起图谱' : '展开图谱'}
      >
        {open ? (
          <ChevronRight size={14} />
        ) : (
          <>
            <ChevronLeft size={14} className="pj-iansr-graph-handle-chevron" />
            <span className="pj-iansr-graph-handle-label">
              图谱{matchedHighlights.length > 0 ? ` · ${matchedHighlights.length}` : ''}
            </span>
          </>
        )}
      </button>

      {open ? (
        <div className="pj-iansr-graph-body">
          <header className="pj-iansr-graph-header">
            <div className="pj-iansr-graph-title">
              <Network size={14} />
              <span>本体图谱</span>
              {matchedHighlights.length > 0 ? (
                <span className="pj-iansr-graph-count">· {matchedHighlights.length} 个节点已关联</span>
              ) : null}
            </div>
            <button
              type="button"
              className="pj-iansr-graph-jump"
              onClick={() => navigate('/cosmos')}
              title="去图谱看完整全景"
            >
              全景
              <ExternalLink size={11} />
            </button>
          </header>

          <div className="pj-iansr-graph-canvas-wrap">
            {loading ? (
              <div className="pj-iansr-graph-state">载入图谱中…</div>
            ) : error ? (
              <div className="pj-iansr-graph-state pj-iansr-graph-state--error">图谱加载失败：{error}</div>
            ) : nodes.length === 0 ? (
              <div className="pj-iansr-graph-state">暂无图谱数据</div>
            ) : subgraph.nodes.length === 0 ? (
              <div className="pj-iansr-graph-state">暂无关联节点</div>
            ) : (
              <CosmosCanvas
                ref={canvasRef}
                nodes={subgraph.nodes}
                edges={subgraph.edges}
                criticalPaths={criticalPaths}
                focusedNodeId={null}
                highlightedNodeIds={matchedHighlights}
                onNodeClick={() => { /* 抽屉里不做下钻,留给 cosmos 主页 */ }}
                selectedTiers={new Set()}
                showEdgeLabels={false}
              />
            )}
          </div>
        </div>
      ) : null}
    </aside>
  );
}
