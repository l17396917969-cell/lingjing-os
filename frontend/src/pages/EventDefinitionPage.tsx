import { useState, useEffect, useRef, useCallback, type DragEvent } from 'react';
import { useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { CheckCircle, Sparkles, X, Loader2, Workflow } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import OntologySidebar from '@/components/logic-forge/OntologySidebar';
import KnowledgeGraph from '@/components/graph/KnowledgeGraph';
import GraphToggle, { VIEW_CONFIGS } from '@/components/graph/GraphToggle';
import { useOntologyGraph } from '@/hooks/useOntologyGraph';
import type { GraphNode } from 'reagraph';
import { useAppContext } from '@/context/AppContext';
import aiDiscoveryData from '@/data/ai_discovery.json';
import { pickRandomConnectedSubgraph } from '@/utils/randomSubgraph';
import { DiscoverySessionResult } from '@/components/terminal/TheMachineTerminal';

export default function EventDefinitionPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const { graphViewId, setGraphViewId } = useAppContext();
  const viewConfig = VIEW_CONFIGS[graphViewId];
  const [showSuccess, setShowSuccess] = useState(false);
  const [generating, setGenerating] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const isAiSource = searchParams.get('source') === 'ai-discovery';

  const [eventName, setEventName] = useState('');
  const [showAiPanel, setShowAiPanel] = useState(false);
  const [selectedNodeIds, setSelectedNodeIds] = useState<string[]>([]);
  const [aiDiscovering, setAiDiscovering] = useState(false);
  const [aiLogic, setAiLogic] = useState<string>('');
  const [aiQueries, setAiQueries] = useState<unknown[]>([]);

  const { graphData, selections, actives, highlightNodes, clearHighlight, queryInstances } = useOntologyGraph();
  const ONTOLOGY_API = (import.meta as unknown as { env: { VITE_ONTOLOGY_API?: string } }).env.VITE_ONTOLOGY_API || '/ontology';

  const sessionFromState = (location.state as { session?: DiscoverySessionResult } | null)?.session;

  // Build a label lookup from graph data
  const nodeLabelMap = useCallback(
    (id: string): string => {
      const node = graphData.nodes.find((n: GraphNode) => n.id === id);
      return (node?.label && node.label !== id) ? node.label : id;
    },
    [graphData.nodes],
  );

  useEffect(() => {
    if (isAiSource) {
      const name = sessionFromState?.generatedApp?.name ?? aiDiscoveryData.generatedApp.name;
      const aiNodes = sessionFromState?.ontologyNodes ?? aiDiscoveryData.generatedApp.ontologyNodes;
      setEventName(name);
      setSelectedNodeIds(aiNodes);
      highlightNodes(aiNodes);
    }
  }, [isAiSource, highlightNodes, sessionFromState]);

  const updateHighlights = useCallback(
    (ids: string[]) => {
      setSelectedNodeIds(ids);
      if (ids.length > 0) {
        highlightNodes(ids);
      } else {
        clearHighlight();
      }
    },
    [highlightNodes, clearHighlight],
  );

  const handleDrop = useCallback(
    (event: DragEvent) => {
      event.preventDefault();
      const raw = event.dataTransfer.getData('application/reactflow');
      if (!raw) return;
      const data = JSON.parse(raw) as { ontologyId: string };
      if (!data?.ontologyId) return;
      if (selectedNodeIds.includes(data.ontologyId)) return;
      updateHighlights([...selectedNodeIds, data.ontologyId]);
    },
    [selectedNodeIds, updateHighlights],
  );

  const handleDragOver = useCallback((event: DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
  }, []);

  const handleNodeClick = useCallback(
    (nodeId: string) => {
      if (selectedNodeIds.includes(nodeId)) {
        updateHighlights(selectedNodeIds.filter((id) => id !== nodeId));
      } else {
        updateHighlights([...selectedNodeIds, nodeId]);
      }
    },
    [selectedNodeIds, updateHighlights],
  );

  const removeNode = useCallback(
    (nodeId: string) => {
      updateHighlights(selectedNodeIds.filter((id) => id !== nodeId));
    },
    [selectedNodeIds, updateHighlights],
  );

  const canGenerate = eventName.trim().length > 0 && !generating;

  const handleGenerate = async () => {
    if (!canGenerate) return;
    setGenerating(true);
    const trimmedName = eventName.trim();
    try {
      await fetch('/discoveries', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: trimmedName,
          ontology_nodes: selectedNodeIds,
          logic: aiLogic || '(用户手动确认，无 AI 输出)',
          source: 'manual',
          queries: aiQueries,
        }),
      });
    } catch (e) {
      console.warn('Failed to record confirmed event:', e);
    }
    try {
      await fetch('/api/v1/define/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          event_name: trimmedName,
          ontology_nodes: selectedNodeIds,
          logic: aiLogic || '',
        }),
      });
    } catch (e) {
      console.warn('Failed to register event to rule engine:', e);
    }
    setShowSuccess(true);
    setTimeout(() => navigate('/define/discoveries'), 2500);
  };

  const handleAiDiscovery = useCallback(async () => {
    if (aiDiscovering || graphData.nodes.length === 0) return;
    setAiDiscovering(true);
    setAiLogic('');
    setShowAiPanel(true);
    try {
      const size = 3 + Math.floor(Math.random() * 3);
      const ids = pickRandomConnectedSubgraph(graphData.nodes, graphData.edges, size);
      if (ids.length === 0) {
        setAiLogic('本体图谱为空，无法发现事件。');
        return;
      }
      updateHighlights(ids);

      const queries: Array<{
        node: string;
        object_type?: unknown;
        instances: unknown[];
        query_trace?: unknown;
        error?: string;
      }> = [];
      const samples: Record<string, unknown> = {};
      for (const id of ids) {
        const r = await queryInstances(id);
        if (r) {
          queries.push({
            node: id,
            object_type: r.object_type,
            instances: r.instances ?? [],
            query_trace: r.query_trace,
            error: r.error,
          });
          samples[id] = {
            display: r.object_type?.display_name,
            count: r.instances?.length ?? 0,
            first: r.instances?.[0] ?? null,
          };
        } else {
          queries.push({ node: id, instances: [], error: 'query failed' });
        }
      }

      const prompt =
        `我从工厂本体图谱中随机选取了一组互连的节点，并查询了它们的数据样例。\n` +
        `请基于这些节点和数据，发现一个潜在的业务事件，给出：\n` +
        `1) 一个 5-12 字的中文事件名称（首行，单独一行，不要任何前缀）\n` +
        `2) 该事件的查询逻辑（Cypher 或自然语言描述）\n` +
        `3) 你发现的潜在关联或业务价值\n\n` +
        `本体节点: ${ids.join(', ')}\n` +
        `数据样例: ${JSON.stringify(samples).slice(0, 1500)}`;

      const resp = await fetch(`${ONTOLOGY_API}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: prompt, history: [] }),
      });
      if (resp.ok) {
        const data = await resp.json();
        const content: string = data.reply || '未获取到回复';
        setAiLogic(content);
        setAiQueries(queries);
        const firstLine = content.split('\n').map((s: string) => s.trim()).find(Boolean);
        if (firstLine && firstLine.length <= 30) {
          const cleaned = firstLine
            .replace(/^[#\-*0-9.)\s]+/, '')
            .replace(/^事件名称[:：]?\s*/, '')
            .replace(/^[「『"']|[」』"']$/g, '');
          if (cleaned) setEventName(cleaned);
        }
      } else {
        setAiLogic(`AI 调用失败: ${resp.status}`);
      }
    } catch (err) {
      setAiLogic(`错误: ${String(err)}`);
    } finally {
      setAiDiscovering(false);
    }
  }, [aiDiscovering, graphData.nodes, graphData.edges, updateHighlights, queryInstances, ONTOLOGY_API]);

  return (
    <PageTransition>
      <div className="pj-define-shell">

        {/* Top Bar */}
        <div className="pj-define-topbar">
          {/* Left: page identity */}
          <div className="pj-define-topbar-left">
            <Workflow size={18} style={{ color: 'var(--theme-primary)', flexShrink: 0 }} />
            <h1>事件定义</h1>
          </div>

          {/* Center: event name + AI discover */}
          <div className="pj-define-topbar-center">
            <input
              ref={inputRef}
              type="text"
              value={eventName}
              onChange={(e) => setEventName(e.target.value)}
              placeholder="输入事件名称..."
              className="pj-define-event-input"
              disabled={aiDiscovering}
            />
            {!isAiSource && (
              <button
                onClick={() => void handleAiDiscovery()}
                disabled={aiDiscovering}
                className="pj-define-ai-btn"
                title="AI 事件发现"
              >
                {aiDiscovering
                  ? <Loader2 size={14} className="pj-define-spin" />
                  : <Sparkles size={14} />}
                {aiDiscovering ? '分析中...' : 'AI 事件发现'}
              </button>
            )}
          </div>

          {/* Right: actions */}
          <div className="pj-define-topbar-right">
            <button
              onClick={() => navigate('/define/discoveries')}
              className="pj-define-action-btn"
            >
              AI 发现日志
            </button>
            <button
              onClick={() => void handleGenerate()}
              disabled={!canGenerate}
              className="pj-define-action-btn pj-define-action-btn--primary"
            >
              {generating
                ? <><Loader2 size={14} className="pj-define-spin" />保存中...</>
                : '确认生成'}
            </button>
          </div>
        </div>

        {/* AI discovery panel */}
        <AnimatePresence>
          {showAiPanel && !isAiSource && (
            <motion.div
              className="pj-define-ai-panel"
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2 }}
            >
              <div className="pj-define-ai-panel-body">
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="pj-define-ai-panel-label">AI 事件发现</div>
                  {aiDiscovering && !aiLogic ? (
                    <div className="pj-define-ai-panel-thinking">
                      <Loader2 size={13} className="pj-define-spin" />
                      AI 正在分析随机选取的本体子图...
                    </div>
                  ) : (
                    <div className="pj-define-ai-panel-content-wrap">
                      <div className="pj-define-ai-panel-content">{aiLogic}</div>
                    </div>
                  )}
                </div>
                <button
                  className="pj-define-ai-panel-close"
                  onClick={() => setShowAiPanel(false)}
                  title="关闭"
                >
                  <X size={14} />
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Main Content */}
        <div className="pj-define-body">
          {/* Left: ontology sidebar */}
          <aside className="pj-define-sidebar">
            <OntologySidebar />
          </aside>

          {/* Center: knowledge graph canvas */}
          <div
            className="pj-define-canvas"
            onDrop={handleDrop}
            onDragOver={handleDragOver}
          >
            <div style={{ position: 'absolute', top: 16, right: 332, zIndex: 20 }}>
              <GraphToggle viewId={graphViewId} onToggle={setGraphViewId} />
            </div>
            <KnowledgeGraph
              nodes={graphData.nodes}
              edges={graphData.edges}
              selections={selections}
              actives={actives}
              layoutType={viewConfig.layout}
              enableClustering={viewConfig.clustering}
              onNodeClick={handleNodeClick}
            />

            {selectedNodeIds.length > 0 && (
              <div className="pj-define-node-pills">
                {selectedNodeIds.map((id) => {
                  const label = nodeLabelMap(id);
                  const showBoth = label !== id;
                  return (
                    <span key={id} className="pj-define-node-pill">
                      <span className="pj-define-node-pill-label">{label}</span>
                      {showBoth && (
                        <span className="pj-define-node-pill-id">{id}</span>
                      )}
                      <button
                        className="pj-define-node-pill-remove"
                        onClick={() => removeNode(id)}
                        title={`移除 ${label}`}
                      >
                        <X size={11} />
                      </button>
                    </span>
                  );
                })}
              </div>
            )}

            {selectedNodeIds.length === 0 && (
              <div className="pj-define-canvas-hint">
                <span className="pj-define-canvas-hint-text">
                  从左侧拖拽节点或点击图谱节点来选择
                </span>
              </div>
            )}
          </div>

          {/* Right: 操作引导 / 事件预览 */}
          <EventDefinitionGuide
            nodeIds={selectedNodeIds}
            nodeLabelMap={nodeLabelMap}
            eventName={eventName}
          />

          {/* Success Overlay */}
          <AnimatePresence>
            {showSuccess && (
              <motion.div
                className="pj-define-success-overlay"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
              >
                <motion.div
                  className="pj-define-success-card"
                  initial={{ opacity: 0, scale: 0.85 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ type: 'spring', stiffness: 280, damping: 22 }}
                >
                  <CheckCircle size={52} color="var(--color-signal-green)" />
                  <h2>{eventName.trim()} 已创建</h2>
                  <p style={{ fontSize: 13, color: 'var(--theme-text-secondary)', marginTop: 4 }}>
                    规则骨架已写入引擎管道，前往规则管理补全触发条件
                  </p>
                  <button
                    onClick={() => navigate('/admin/rules')}
                    style={{
                      marginTop: 16, padding: '8px 24px', borderRadius: 8,
                      background: 'var(--theme-primary, #2563eb)', color: '#fff',
                      border: 'none', cursor: 'pointer', fontSize: 14, fontWeight: 500,
                    }}
                  >
                    前往规则管理
                  </button>
                </motion.div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </PageTransition>
  );
}

function EventDefinitionGuide({
  nodeIds,
  nodeLabelMap,
  eventName,
}: {
  nodeIds: string[];
  nodeLabelMap: (id: string) => string;
  eventName: string;
}) {
  const hasNodes = nodeIds.length > 0;
  const hasName = eventName.trim().length > 0;

  return (
    <div className="pj-define-cypher-panel">
      <h3 className="pj-define-cypher-title" style={{ flexShrink: 0 }}>
        {hasNodes ? '事件预览' : '使用说明'}
      </h3>

      {!hasNodes && (
        <div className="pj-define-guide-steps">
          <div className="pj-define-guide-step">
            <span className="pj-define-guide-num">1</span>
            <span>从左侧侧边栏将节点拖入画布，或直接点击图谱中的节点</span>
          </div>
          <div className="pj-define-guide-step">
            <span className="pj-define-guide-num">2</span>
            <span>在顶部输入栏填写事件名称（必填）</span>
          </div>
          <div className="pj-define-guide-step">
            <span className="pj-define-guide-num">3</span>
            <span>点击「AI 事件发现」让系统分析这些节点的潜在异常</span>
          </div>
          <div className="pj-define-guide-step">
            <span className="pj-define-guide-num">4</span>
            <span>点「确认生成」，规则骨架自动写入巡检引擎</span>
          </div>
          <div className="pj-define-guide-note">
            生成后前往「规则管理」补全触发条件，引擎即可识别该场景
          </div>
        </div>
      )}

      {hasNodes && (
        <div className="pj-define-guide-preview">
          <div className="pj-define-preview-row">
            <span className="pj-define-preview-label">事件名称</span>
            <span className="pj-define-preview-val" style={{ color: hasName ? 'var(--theme-text-primary)' : 'var(--theme-text-tertiary)' }}>
              {hasName ? eventName.trim() : '请在顶部输入栏填写'}
            </span>
          </div>
          <div className="pj-define-preview-row">
            <span className="pj-define-preview-label">关联节点</span>
            <div className="pj-define-preview-nodes">
              {nodeIds.map(id => (
                <span key={id} className="pj-define-preview-node">{nodeLabelMap(id)}</span>
              ))}
            </div>
          </div>
          <div className="pj-define-preview-row">
            <span className="pj-define-preview-label">引擎入口</span>
            <span className="pj-define-preview-val" style={{ color: 'var(--theme-text-tertiary)', fontSize: 12 }}>
              确认生成后自动写入三层注册表
            </span>
          </div>
          {!hasName && (
            <div className="pj-define-guide-note" style={{ marginTop: 8 }}>
              还差一步：在顶部输入框填写事件名称，即可点「确认生成」
            </div>
          )}
        </div>
      )}
    </div>
  );
}
