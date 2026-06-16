import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, Loader2, RefreshCw, Sparkles, Bot, User, Clock } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import KnowledgeGraph from '@/components/graph/KnowledgeGraph';
import GraphToggle, { VIEW_CONFIGS } from '@/components/graph/GraphToggle';
import { useOntologyGraph } from '@/hooks/useOntologyGraph';
import { useAppContext } from '@/context/AppContext';

interface DiscoveryQuery {
  node: string;
  object_type?: { display_name?: string; source_system?: string; mcp_tool?: string } | null;
  instances: Record<string, unknown>[];
  error?: string;
}

interface DiscoveryItem {
  id: string;
  name: string;
  ontology_nodes: string[];
  logic: string;
  source: string;
  discovered_at: string;
  queries?: DiscoveryQuery[];
}

function InstancesTable({ instances }: { instances: Record<string, unknown>[] }) {
  if (!instances || instances.length === 0) {
    return <div className="text-[11px] text-slate-400 italic">无数据</div>;
  }
  // Pick up to 6 informative columns from the first instance
  const PREFERRED = ['id', 'name', 'ref', 'pk', 'description', 'status', 'quantity', 'in_stock', 'IPN'];
  const allKeys = Array.from(new Set(instances.flatMap((i) => Object.keys(i))));
  const ordered = [
    ...PREFERRED.filter((k) => allKeys.includes(k)),
    ...allKeys.filter((k) => !PREFERRED.includes(k)),
  ].slice(0, 6);
  const rows = instances.slice(0, 8);
  return (
    <div className="overflow-x-auto rounded-lg border border-[rgba(28,102,196,0.1)]">
      <table className="w-full text-[11px]">
        <thead className="bg-[rgba(0,102,204,0.05)] text-slate-600">
          <tr>
            {ordered.map((k) => (
              <th key={k} className="text-left px-2 py-1 font-medium border-b border-[rgba(28,102,196,0.08)]">
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="text-slate-700 hover:bg-[rgba(0,102,204,0.03)]">
              {ordered.map((k) => {
                const v = row[k];
                const display =
                  v === null || v === undefined
                    ? ''
                    : typeof v === 'object'
                      ? JSON.stringify(v).slice(0, 40)
                      : String(v).slice(0, 60);
                return (
                  <td key={k} className="px-2 py-1 border-b border-[rgba(28,102,196,0.05)] truncate max-w-[140px]">
                    {display}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {instances.length > rows.length && (
        <div className="text-[10px] text-slate-400 px-2 py-1 text-right">
          共 {instances.length} 条 · 仅显示前 {rows.length} 条
        </div>
      )}
    </div>
  );
}

const DISCOVERIES_API = '/discoveries';

function formatTime(iso: string): string {
  try {
    const d = new Date(iso);
    const pad = (n: number) => n.toString().padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  } catch {
    return iso;
  }
}

export default function AiDiscoveryLogPage() {
  const navigate = useNavigate();
  const { graphViewId, setGraphViewId } = useAppContext();
  const viewConfig = VIEW_CONFIGS[graphViewId];
  const {
    graphData,
    loading: graphLoading,
    selections,
    actives,
    highlightNodes,
    clearHighlight,
  } = useOntologyGraph();

  const [discoveries, setDiscoveries] = useState<DiscoveryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const fetchDiscoveries = useCallback(async () => {
    setLoading(true);
    try {
      const r = await fetch(DISCOVERIES_API);
      if (r.ok) {
        const data = await r.json();
        setDiscoveries(data.discoveries || []);
      }
    } catch (e) {
      console.warn('Failed to load discoveries:', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchDiscoveries();
  }, [fetchDiscoveries]);

  const handleRunNow = useCallback(async () => {
    setRunning(true);
    try {
      await fetch(`${DISCOVERIES_API}/run`, { method: 'POST' });
      await fetchDiscoveries();
    } finally {
      setRunning(false);
    }
  }, [fetchDiscoveries]);

  const handleClick = (item: DiscoveryItem) => {
    if (expandedId === item.id) {
      setExpandedId(null);
      clearHighlight();
    } else {
      setExpandedId(item.id);
      if (item.ontology_nodes.length > 0) {
        highlightNodes(item.ontology_nodes);
      }
    }
  };

  return (
    <PageTransition>
      <div className="flex flex-col h-[calc(100vh-6rem)]">
        {/* Top bar */}
        <div className="flex items-center justify-between p-4 shrink-0">
          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/define')}
              className="p-2 hover:bg-[rgba(0,102,204,0.08)] rounded-lg transition-colors"
              title="返回事件定义"
            >
              <ArrowLeft className="w-5 h-5 text-slate-800" />
            </button>
            <h1 className="text-2xl font-bold text-slate-800">AI 发现日志</h1>
            {graphLoading && <Loader2 className="w-5 h-5 animate-spin text-[#0066CC]" />}
            <span className="text-xs text-slate-400 bg-[rgba(0,102,204,0.06)] px-2 py-1 rounded-full">
              {discoveries.length} 条发现
            </span>
          </div>
          <GraphToggle viewId={graphViewId} onToggle={setGraphViewId} />
          <div className="flex items-center gap-2">
            <button
              onClick={() => void handleRunNow()}
              disabled={running}
              className="px-4 py-2 rounded-lg text-[#0066CC] border border-[rgba(0,102,204,0.25)] hover:bg-[rgba(0,102,204,0.06)] transition-colors flex items-center gap-2 font-medium text-sm disabled:opacity-50"
            >
              {running ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Sparkles className="w-4 h-4" />
              )}
              <span>立即运行</span>
            </button>
            <button
              onClick={() => void fetchDiscoveries()}
              className="px-4 py-2 rounded-lg text-slate-600 border border-[rgba(28,102,196,0.15)] hover:bg-[rgba(0,102,204,0.06)] transition-colors flex items-center gap-2 font-medium text-sm"
            >
              <RefreshCw className="w-4 h-4" />
              <span>刷新</span>
            </button>
          </div>
        </div>

        <div className="flex flex-1 overflow-hidden">
          {/* Graph */}
          <div className="flex-[3] relative border-r border-[rgba(28,102,196,0.1)]">
            <KnowledgeGraph
              nodes={graphData.nodes}
              edges={graphData.edges}
              selections={selections}
              actives={actives}
              layoutType={viewConfig.layout}
              enableClustering={viewConfig.clustering}
            />
          </div>

          {/* Discovery list */}
          <div className="flex-[2] overflow-y-auto">
            <div className="p-4 pb-2">
              <h2 className="text-sm font-semibold text-slate-800 mb-1">AI 发现的事件</h2>
              <p className="text-xs text-slate-400">每 30 分钟自动运行 · 点击查看本体子图</p>
            </div>

            {loading ? (
              <div className="flex items-center gap-2 text-sm text-slate-400 p-4">
                <Loader2 className="w-4 h-4 animate-spin" /> 加载中...
              </div>
            ) : discoveries.length === 0 ? (
              <div className="text-center text-sm text-slate-400 py-12">
                暂无 AI 发现记录
                <br />
                <span className="text-xs">点击「立即运行」触发一次发现</span>
              </div>
            ) : (
              <div className="px-4 space-y-2 pb-4">
                {discoveries.map((item) => {
                  const expanded = expandedId === item.id;
                  const isAuto = item.source === 'auto';
                  return (
                    <div
                      key={item.id}
                      className={`rounded-xl border transition-all ${
                        expanded
                          ? 'border-[rgba(0,102,204,0.3)] bg-[rgba(0,102,204,0.04)]'
                          : 'border-[rgba(28,102,196,0.1)] hover:border-[rgba(28,102,196,0.2)]'
                      }`}
                    >
                      <button
                        onClick={() => handleClick(item)}
                        className="w-full flex items-start gap-3 p-3 text-left"
                      >
                        {isAuto ? (
                          <Bot className="w-5 h-5 flex-shrink-0 text-[#0066CC] mt-0.5" />
                        ) : (
                          <User className="w-5 h-5 flex-shrink-0 text-purple-500 mt-0.5" />
                        )}
                        <div className="flex-1 min-w-0">
                          <div className="text-sm font-medium text-slate-800 truncate">
                            {item.name}
                          </div>
                          <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-400">
                            <Clock className="w-3 h-3" />
                            <span>{formatTime(item.discovered_at)}</span>
                            <span
                              className={`px-1.5 py-0.5 rounded-full ${
                                isAuto
                                  ? 'bg-blue-50 text-blue-600'
                                  : 'bg-purple-50 text-purple-600'
                              }`}
                            >
                              {isAuto ? '自动' : '手动'}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500 mt-1 truncate">
                            {item.ontology_nodes.join(' → ')}
                          </div>
                        </div>
                      </button>

                      {expanded && (
                        <div className="px-4 pb-3 border-t border-[rgba(28,102,196,0.06)] pt-2 space-y-3">
                          <div>
                            <div className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-1">AI 分析</div>
                            <pre className="text-xs text-slate-700 whitespace-pre-wrap break-words font-sans leading-relaxed max-h-48 overflow-y-auto">
                              {item.logic || '(无 AI 输出)'}
                            </pre>
                          </div>
                          {item.queries && item.queries.length > 0 && (
                            <div>
                              <div className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-1">实例数据</div>
                              <div className="space-y-2">
                                {item.queries.map((q) => (
                                  <div key={q.node} className="bg-white/60 rounded-lg p-2 border border-[rgba(28,102,196,0.08)]">
                                    <div className="flex items-center justify-between mb-1">
                                      <div className="text-[11px] font-medium text-slate-700">
                                        {q.object_type?.display_name || q.node}
                                        {q.object_type?.source_system && (
                                          <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-blue-50 text-blue-600">
                                            {q.object_type.source_system}
                                          </span>
                                        )}
                                      </div>
                                      <div className="text-[10px] text-slate-400">{(q.instances || []).length} 条</div>
                                    </div>
                                    {q.error ? (
                                      <div className="text-[11px] text-red-500">{q.error}</div>
                                    ) : (
                                      <InstancesTable instances={q.instances || []} />
                                    )}
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </PageTransition>
  );
}
