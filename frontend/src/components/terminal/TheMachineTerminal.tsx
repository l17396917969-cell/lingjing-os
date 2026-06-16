import React, { useState, useEffect, useCallback, useRef } from 'react';
import KnowledgeGraph from '@/components/graph/KnowledgeGraph';
import { useOntologyGraph } from '@/hooks/useOntologyGraph';
import { Send, Loader2, Database, ArrowRight, CheckCircle, Bot, User, Package, ClipboardList, Wrench, ChevronRight, X, Server, Layers } from 'lucide-react';
import Markdown from 'react-markdown';
import { RichBlockRenderer } from './rich/RichBlockRenderer';
import type { RichBlock } from './rich/types';
import chatBgImg from '@/assets/homepage/agent-query/chat-bg.png';
import emptyIconImg from '@/assets/homepage/agent-query/empty-icon.png';

export interface DiscoverySessionResult {
  ontologyNodes: string[];
  cypherQuery: string;
  generatedApp: {
    id: string;
    name: string;
    icon: string;
    color: string;
    badge?: number;
    ontologyNodes: string[];
    subwayMap: { nodes: { id: string; label: string; system: string; status: string }[] };
  };
  presetEvents?: import('@/types/app').EventInstance[];
}

interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  toolCalls?: { tool_name: string; arguments: Record<string, unknown>; result_preview: string }[];
  ontologyNodes?: string[];
  richBlocks?: RichBlock[];
}

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

interface TheMachineTerminalProps {
  onConfirm?: (session: DiscoverySessionResult) => void;
  onDiscard?: () => void;
  initialQuery?: string;
}

export const TheMachineTerminal: React.FC<TheMachineTerminalProps> = ({ initialQuery = '' }) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState(initialQuery);
  const [isLoading, setIsLoading] = useState(false);
  const [currentTime, setCurrentTime] = useState('');
  const { graphData, selections, actives, highlightNodes, highlightNodeWithNeighbors, clearHighlight, queryInstances, queryResult, querying } = useOntologyGraph();
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setCurrentTime(
        `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}:${now.getSeconds().toString().padStart(2, '0')}`
      );
    };
    updateTime();
    const interval = setInterval(updateTime, 1000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const autoSubmittedRef = useRef(false);

  useEffect(() => {
    if (!initialQuery || autoSubmittedRef.current) return;
    autoSubmittedRef.current = true;

    const userMsg: ChatMessage = { role: 'user', content: initialQuery };
    setMessages([userMsg]);
    setIsLoading(true);

    const history: { role: string; content: string }[] = [];
    fetch(`${ONTOLOGY_API}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: initialQuery, history }),
    })
      .then(async (resp) => {
        if (!resp.ok) {
          const errText = await resp.text();
          setMessages((prev) => [...prev, { role: 'assistant', content: `请求失败: ${resp.status} ${errText.slice(0, 200)}` }]);
          return;
        }
        const data = await resp.json();
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            content: data.reply || '未获取到回复',
            toolCalls: data.tool_calls || [],
            ontologyNodes: data.ontology_nodes || [],
            richBlocks: data.rich_blocks || [],
          },
        ]);
        if (data.ontology_nodes?.length > 0) highlightNodes(data.ontology_nodes);
      })
      .catch((err) => {
        setMessages((prev) => [...prev, { role: 'assistant', content: `网络错误: ${String(err)}` }]);
      })
      .finally(() => {
        setIsLoading(false);
        inputRef.current?.focus();
      });
  }, [initialQuery, highlightNodes]);

  const handleSubmit = useCallback(async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputValue.trim() || isLoading) return;

    const userMsg: ChatMessage = { role: 'user', content: inputValue.trim() };
    setMessages((prev) => [...prev, userMsg]);
    setInputValue('');
    setIsLoading(true);

    try {
      const history = messages.map((m) => ({ role: m.role, content: m.content }));
      const resp = await fetch(`${ONTOLOGY_API}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: userMsg.content, history }),
      });

      if (!resp.ok) {
        const errText = await resp.text();
        setMessages((prev) => [...prev, { role: 'assistant', content: `请求失败: ${resp.status} ${errText.slice(0, 200)}` }]);
        return;
      }

      const data = await resp.json();
      const assistantMsg: ChatMessage = {
        role: 'assistant',
        content: data.reply || '未获取到回复',
        toolCalls: data.tool_calls || [],
        ontologyNodes: data.ontology_nodes || [],
        richBlocks: data.rich_blocks || [],
      };
      setMessages((prev) => [...prev, assistantMsg]);

      if (data.ontology_nodes?.length > 0) {
        highlightNodes(data.ontology_nodes);
      }
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'assistant', content: `网络错误: ${String(err)}` }]);
    } finally {
      setIsLoading(false);
      inputRef.current?.focus();
    }
  }, [inputValue, isLoading, messages, highlightNodes]);

  const handleAction = useCallback((_tool: string, args: Record<string, unknown>, label: string) => {
    const argsDesc = Object.entries(args).map(([k, v]) => `${k}: ${v}`).join(', ');
    const actionMsg = `请执行操作: ${label}${argsDesc ? ` (${argsDesc})` : ''}`;
    setInputValue(actionMsg);
    setTimeout(() => {
      formRef.current?.requestSubmit();
    }, 100);
  }, []);

  const handleExampleClick = useCallback((text: string) => {
    if (isLoading) return;
    setInputValue(text);
    setTimeout(() => {
      formRef.current?.requestSubmit();
    }, 50);
  }, [isLoading]);

  const linkedCount = selections.length + actives.length;

  return (
    <section className="pj-agent-shell">
      <div className="pj-agent-layout">
        <aside className="pj-agent-chat" style={{ backgroundImage: `url(${chatBgImg})` }}>
          <div className="pj-agent-chat-header">
            <div className="pj-agent-chat-header-left">
              <div className="pj-agent-chat-header-group">
                <Bot size={14} />
                <span className="pj-agent-chat-header-title">智能查询</span>
                <span className="pj-agent-chat-header-badge">
                  {isLoading ? '查询中' : messages.length > 0 ? '会话中' : '就绪'}
                </span>
              </div>
              <p className="pj-agent-chat-subtitle">面向事件、物料、工单与关系的智能分析</p>
            </div>
            <div className="pj-agent-chat-header-status">
              <span className={`status-dot ${isLoading ? 'status-dot-warning' : messages.length > 0 ? 'status-dot-success' : 'status-dot-muted'}`} />
              {currentTime}
            </div>
          </div>

          <div className="pj-agent-chat-body">
            <div className="chat-messages pj-agent-chat-messages">
              {messages.length === 0 && (
                <div className="pj-agent-empty-state">
                  <img src={emptyIconImg} alt="" aria-hidden="true" width={64} height={64} className="block mx-auto mb-[18px]" />
                  <div className="pj-agent-empty-title">从当前业务问题开始查询</div>
                  <p className="pj-agent-empty-desc">输入自然语言问题，系统会基于现有数据返回分析结果、执行轨迹与关联对象。</p>
                  <div className="pj-agent-empty-examples">
                    {[
                      { text: '有哪些零件缺货？', icon: <Package size={16} /> },
                      { text: '查看所有生产工单', icon: <ClipboardList size={16} /> },
                      { text: '工单 MO-2026-0102 用了哪些物料？', icon: <Wrench size={16} /> },
                    ].map(({ text, icon }) => (
                      <button
                        key={text}
                        type="button"
                        className="pj-agent-empty-example"
                        onClick={() => handleExampleClick(text)}
                        disabled={isLoading}
                      >
                        <span className="pj-agent-empty-example-icon" aria-hidden="true">{icon}</span>
                        <span className="pj-agent-empty-example-text">试试：{text}</span>
                        <ChevronRight size={15} className="pj-agent-empty-example-arrow" aria-hidden="true" />
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((msg, i) => (
                <div key={i} className={`message-bubble pj-agent-message${msg.role === 'user' ? ' message-bubble-user' : ' message-bubble-ai'}`}>
                  <div className={`message-avatar ${msg.role === 'user' ? 'message-avatar-user' : 'message-avatar-ai'}`}>
                    {msg.role === 'user' ? <User size={16} /> : <Bot size={16} />}
                  </div>
                  <div className="message-content pj-agent-message-content">
                    {msg.toolCalls && msg.toolCalls.length > 0 && (
                      <div className="pj-agent-tool-call-group">
                        {msg.toolCalls.map((tc, j) => (
                          <div key={j} className="tool-call-card pj-agent-tool-call-card">
                            <span className="tool-call-status tool-call-status-success" />
                            <Database size={12} />
                            <ArrowRight size={12} />
                            <span className="pj-agent-tool-call-label">{tc.tool_name}</span>
                            <CheckCircle size={12} />
                          </div>
                        ))}
                      </div>
                    )}

                    {msg.richBlocks && msg.richBlocks.length > 0 && (
                      <div className="pj-agent-rich-blocks">
                        <RichBlockRenderer blocks={msg.richBlocks} onAction={handleAction} />
                      </div>
                    )}

                    <div className="message-text pj-agent-message-text">
                      {msg.role === 'user' ? (
                        <span className="pj-agent-user-text">{msg.content}</span>
                      ) : (
                        <Markdown
                          components={{
                            h3: ({ children }) => <h3 className="pj-agent-markdown-h3">{children}</h3>,
                            h4: ({ children }) => <h4 className="pj-agent-markdown-h4">{children}</h4>,
                            p: ({ children }) => <p className="pj-agent-markdown-p">{children}</p>,
                            strong: ({ children }) => <strong className="pj-agent-markdown-strong">{children}</strong>,
                            ul: ({ children }) => <ul className="pj-agent-markdown-list">{children}</ul>,
                            ol: ({ children }) => <ol className="pj-agent-markdown-list is-ordered">{children}</ol>,
                            li: ({ children }) => <li className="pj-agent-markdown-li">{children}</li>,
                            code: ({ children }) => <code className="pj-agent-markdown-code">{children}</code>,
                            pre: ({ children }) => <pre className="pj-agent-markdown-pre">{children}</pre>,
                            table: ({ children }) => (
                              <div className="pj-agent-markdown-table-shell">
                                <table className="pj-agent-markdown-table">{children}</table>
                              </div>
                            ),
                            th: ({ children }) => <th className="pj-agent-markdown-th">{children}</th>,
                            td: ({ children }) => <td className="pj-agent-markdown-td">{children}</td>,
                          }}
                        >
                          {msg.content}
                        </Markdown>
                      )}
                    </div>

                    {msg.ontologyNodes && msg.ontologyNodes.length > 0 && (
                      <div className="pj-agent-chip-group">
                        {msg.ontologyNodes.map((n) => (
                          <span key={n} className="pj-agent-chip">
                            {n.replace('obj:', '')}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="message-bubble pj-agent-message message-bubble-ai">
                  <div className="message-avatar message-avatar-ai">
                    <Bot size={16} />
                  </div>
                  <div className="agent-thinking pj-agent-thinking">
                    <Loader2 size={15} className="pj-agent-thinking-icon" />
                    <div className="thinking-dots">
                      <div className="thinking-dot" />
                      <div className="thinking-dot" />
                      <div className="thinking-dot" />
                    </div>
                    <span>正在查询数据并整理结果...</span>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            <div className="chat-input-area pj-agent-input-area">
              <form ref={formRef} onSubmit={handleSubmit} className="pj-agent-input-form">
                <div className="chat-input-wrapper pj-agent-input-wrapper">
                  <input
                    ref={inputRef}
                    type="text"
                    value={inputValue}
                    onChange={(e) => setInputValue(e.target.value)}
                    placeholder="输入查询问题..."
                    disabled={isLoading}
                    className="chat-input pj-agent-input"
                    aria-label="输入智能查询问题"
                  />
                  <div className="chat-input-actions pj-agent-input-actions">
                    <div className="pj-agent-input-hint">基于当前数据直接发起分析</div>
                    <button
                      type="submit"
                      disabled={isLoading || !inputValue.trim()}
                      className="btn-primary pj-agent-send-btn"
                      aria-label="发送查询"
                    >
                      <Send size={16} />
                    </button>
                  </div>
                </div>
              </form>
            </div>
          </div>
        </aside>

        <section className="pj-agent-result">
          <div className="pj-agent-result-head">
            <div className="pj-agent-chat-header-left">
              <div className="pj-agent-chat-header-group">
                <span className="pj-agent-chat-header-title">分析结果区</span>
                <span className="pj-agent-chat-header-badge">
                  {linkedCount > 0 ? `${linkedCount} 个节点已关联` : '等待查询结果'}
                </span>
                {initialQuery ? <span className="pj-agent-chat-header-badge" style={{ background: 'color-mix(in srgb, var(--theme-primary) 15%, white)', color: 'var(--theme-primary)' }}>当前查询已带入</span> : null}
              </div>
              <p className="pj-agent-chat-subtitle">知识图谱节点关系与结构化查询结果</p>
            </div>
          </div>

          <div className="pj-agent-result-body">
            <KnowledgeGraph
              nodes={graphData.nodes}
              edges={graphData.edges}
              selections={selections}
              actives={actives}
              layoutType="forceDirected2d"
              onNodeClick={(nodeId) => {
                if (selections.includes(nodeId)) {
                  clearHighlight();
                  setSelectedNodeId(null);
                } else {
                  highlightNodeWithNeighbors(nodeId);
                  setSelectedNodeId(nodeId);
                  queryInstances(nodeId);
                }
              }}
            />
            <div className="pj-agent-graph-overlay">
              <div className="glass-popup pj-agent-graph-pill">
                <span className="pj-agent-graph-pill__status" />
                <span>{linkedCount > 0 ? `${linkedCount} 个节点已关联` : '等待查询...'}</span>
              </div>
            </div>

            {selectedNodeId && (
              <div className="pj-agent-node-panel">
                <div className="pj-agent-node-panel-header">
                  <div className="pj-agent-node-panel-title-row">
                    <div className="pj-agent-node-panel-icon">
                      <Layers size={15} />
                    </div>
                    <div className="pj-agent-node-panel-title">
                      {queryResult?.object_type.display_name ?? selectedNodeId.replace('obj:', '')}
                    </div>
                    {queryResult && (
                      <span className="pj-agent-node-panel-source">
                        <Server size={10} />
                        {queryResult.object_type.source_system}
                      </span>
                    )}
                  </div>
                  {queryResult && (
                    <p className="pj-agent-node-panel-desc">{queryResult.object_type.description}</p>
                  )}
                  <button
                    type="button"
                    className="pj-agent-node-panel-close"
                    onClick={() => { clearHighlight(); setSelectedNodeId(null); }}
                    aria-label="关闭"
                  >
                    <X size={14} />
                  </button>
                </div>

                <div className="pj-agent-node-panel-body">
                  {querying && (
                    <div className="pj-agent-node-panel-loading">
                      <Loader2 size={16} className="pj-agent-thinking-icon" />
                      <span>正在查询实例数据...</span>
                    </div>
                  )}

                  {!querying && queryResult && queryResult.instances.length > 0 && (
                    <>
                      <div className="pj-agent-node-panel-count">
                        共 <strong>{queryResult.instances.length}</strong> 条记录
                      </div>
                      <div className="pj-agent-node-instance-list">
                        {queryResult.instances.map((row, i) => {
                          const entries = Object.entries(row);
                          const [, primaryVal] = entries[0];
                          const rest = entries.slice(1);
                          return (
                            <div key={i} className="pj-agent-node-instance-card">
                              <div className="pj-agent-node-instance-id">{String(primaryVal)}</div>
                              <div className="pj-agent-node-instance-fields">
                                {rest.map(([k, v]) => (
                                  <div key={k} className="pj-agent-node-instance-field">
                                    <span className="pj-agent-node-instance-field-label">{k}</span>
                                    <span className="pj-agent-node-instance-field-value">{String(v)}</span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </>
                  )}

                  {!querying && queryResult && queryResult.instances.length === 0 && (
                    <div className="pj-agent-node-panel-empty">暂无实例数据</div>
                  )}
                </div>
              </div>
            )}
          </div>
        </section>
      </div>
    </section>
  );
};
