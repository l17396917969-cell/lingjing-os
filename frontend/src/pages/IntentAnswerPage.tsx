import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ChevronRight, ChevronDown, AlertTriangle, Database, Bot, User, Send, Lightbulb } from 'lucide-react';
import Markdown from 'react-markdown';
import PageTransition from '@/components/layout/PageTransition';
import { useRole } from '@/context/RoleContext';
import { RichBlockRenderer } from '@/components/terminal/rich/RichBlockRenderer';
import type { RichBlock } from '@/components/terminal/rich/types';
import IntentGraphDrawer from '@/components/intent/IntentGraphDrawer';

const API_ANSWER = '/api/v1/intent/answer';

interface SourceItem {
  type: string;
  id: string;
  label: string;
  link: string | null;
}
interface ToolCallTrace {
  tool_name: string;
  arguments: Record<string, unknown>;
  result_summary: string;
}
interface ReasoningStep {
  tool_name: string;
  label: string;
  summary: string;
  args?: Record<string, unknown>;
}
interface AnswerData {
  reply: string;
  sources: SourceItem[];
  tool_calls_trace: ToolCallTrace[];
  reasoning_steps?: ReasoningStep[];
  rich_blocks?: RichBlock[];
  ontology_nodes: string[];
  fallback?: string;
}
interface ChatTurn {
  role: 'user' | 'assistant';
  content: string;
  sources?: SourceItem[];
  toolCalls?: ToolCallTrace[];
  reasoningSteps?: ReasoningStep[];
  richBlocks?: RichBlock[];
  fallback?: string;
}

const SOURCE_TYPE_LABEL: Record<string, string> = {
  part: '物料',
  supplier: '供应商',
  mo: '工单',
  event: '事件',
  so: '销售订单',
  equipment: '设备',
  route: '工艺路线',
  workstep: '工序',
};

export default function IntentAnswerPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { role } = useRole();
  const initialQuery = searchParams.get('q') ?? '';

  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [followUp, setFollowUp] = useState('');
  const [loading, setLoading] = useState(false);
  const askedRef = useRef(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const ask = useCallback((text: string) => {
    if (!text.trim() || loading) return;
    const userTurn: ChatTurn = { role: 'user', content: text };
    setTurns(prev => [...prev, userTurn]);
    setFollowUp('');
    setLoading(true);

    fetch(API_ANSWER, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, role }),
    })
      .then(r => r.json())
      .then((res: { code: number; message: string; data: AnswerData | null }) => {
        if (res.code !== 0 || !res.data) {
          setTurns(prev => [...prev, { role: 'assistant', content: `请求失败：${res.message || '未知错误'}` }]);
        } else {
          setTurns(prev => [...prev, {
            role: 'assistant',
            content: res.data!.reply,
            sources: res.data!.sources,
            toolCalls: res.data!.tool_calls_trace,
            reasoningSteps: res.data!.reasoning_steps,
            richBlocks: res.data!.rich_blocks,
            fallback: res.data!.fallback,
          }]);
        }
      })
      .catch(e => {
        setTurns(prev => [...prev, { role: 'assistant', content: `网络错误：${(e as Error).message}` }]);
      })
      .finally(() => setLoading(false));
  }, [loading, role]);

  // 初次进入：自动问 q
  useEffect(() => {
    if (initialQuery && !askedRef.current) {
      askedRef.current = true;
      ask(initialQuery);
    }
  }, [initialQuery, ask]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [turns, loading]);

  const handleFollowUp = useCallback(() => {
    ask(followUp);
  }, [followUp, ask]);

  // 累加所有 turn 的 sources 给图谱抽屉精确点亮
  // sources.id 已经是 cosmos node 完整格式(如 'part:IC ATmega328P'),无需转换
  const graphHighlightIds = useMemo(() => {
    const set = new Set<string>();
    for (const t of turns) {
      if (t.role !== 'assistant') continue;
      for (const s of t.sources ?? []) {
        if (s.id) set.add(s.id);
      }
    }
    return [...set];
  }, [turns]);

  return (
    <PageTransition>
      <div className="pj-iansr-shell">
        <div className="pj-msw-root pj-iansr-root">
        {/* ── 顶栏 ── */}
        <div className="pj-msw-header">
          <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
            <ArrowLeft size={13} /> 返回
          </button>
          <h1 className="pj-msw-title">系统解答</h1>
          <div className="pj-msw-ai-badge">
            <span className="pj-msw-ai-dot" />
            {loading ? '正在查证业务数据' : '已基于业务数据回答'}
          </div>
        </div>

        {/* ── 主区：对话流 ── */}
        <div className="pj-iansr-body">
          {turns.length === 0 && !loading ? (
            <div className="pj-iansr-empty">
              <p className="pj-iansr-empty-title">输入你想问的问题，系统会基于真实数据为你回答。</p>
              <p className="pj-iansr-empty-hint">所有答案附带数据来源，可点回原始信息。</p>
            </div>
          ) : null}

          {turns.map((turn, i) => (
            <div key={i} className={`pj-iansr-turn pj-iansr-turn--${turn.role}`}>
              {/* 头像 */}
              <div className={`pj-iansr-avatar pj-iansr-avatar--${turn.role}`}>
                {turn.role === 'assistant' ? (
                  <Bot size={16} />
                ) : (
                  <User size={16} />
                )}
              </div>

              {/* 消息内容 */}
              <div className="pj-iansr-msg-content">
                {turn.role === 'user' ? (
                  <div className="pj-iansr-user-bubble">{turn.content}</div>
                ) : (
                  <AssistantTurn turn={turn} navigate={navigate} />
                )}
              </div>
            </div>
          ))}

          {/* 加载态 */}
          {loading ? (
            <div className="pj-iansr-loading">
              <div className="pj-iansr-loading-avatar">
                <Bot size={16} />
              </div>
              <div className="pj-iansr-loading-bubble">
                <span className="pj-iansr-loading-dot" />
                <span className="pj-iansr-loading-dot" />
                <span className="pj-iansr-loading-dot" />
                <span className="pj-iansr-loading-text">正在查证业务数据，请稍候</span>
              </div>
            </div>
          ) : null}

          <div ref={bottomRef} />
        </div>

        {/* ── 底部追问栏 ── */}
        <div className="pj-iansr-footer">
          <input
            type="text"
            className="pj-iansr-footer-input"
            value={followUp}
            onChange={e => setFollowUp(e.target.value)}
            placeholder="追问：比如那它影响哪些工单 / 上次怎么处理的"
            onKeyDown={e => { if (e.key === 'Enter') handleFollowUp(); }}
            disabled={loading}
          />
          <button
            type="button"
            className="pj-iansr-footer-go"
            onClick={handleFollowUp}
            disabled={loading || !followUp.trim()}
          >
            <Send size={14} />
            发送
          </button>
        </div>
      </div>
        <IntentGraphDrawer highlightedNodeIds={graphHighlightIds} />
      </div>
    </PageTransition>
  );
}


interface AssistantTurnProps {
  turn: ChatTurn;
  navigate: ReturnType<typeof useNavigate>;
}

function AssistantTurn({ turn, navigate }: AssistantTurnProps) {
  const [reasoningOpen, setReasoningOpen] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);

  const reasoning = turn.reasoningSteps ?? [];
  const blocks = turn.richBlocks ?? [];
  const sources = turn.sources ?? [];

  return (
    <>
      {/* 思考过程: 答案出现后默认折叠,点击展开 */}
      {reasoning.length > 0 ? (
        <div className="pj-iansr-reasoning">
          <button
            type="button"
            className="pj-iansr-reasoning-toggle"
            onClick={() => setReasoningOpen(v => !v)}
            aria-expanded={reasoningOpen}
          >
            <Lightbulb size={12} />
            查看本次思考过程 ({reasoning.length} 步)
            {reasoningOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
          </button>
          {reasoningOpen ? (
            <ol className="pj-iansr-reasoning-list" role="list">
              {reasoning.map((step, idx) => (
                <li key={idx} className="pj-iansr-reasoning-step">
                  <span className="pj-iansr-reasoning-step-idx">{idx + 1}</span>
                  <div className="pj-iansr-reasoning-step-body">
                    <div className="pj-iansr-reasoning-step-label">{step.label}</div>
                    <div className="pj-iansr-reasoning-step-summary">{step.summary}</div>
                  </div>
                </li>
              ))}
            </ol>
          ) : null}
        </div>
      ) : null}

      {/* AI 回答 */}
      <div className="pj-iansr-reply">
        <Markdown>{turn.content}</Markdown>
      </div>

      {/* fallback */}
      {turn.fallback ? (
        <div className="pj-iansr-fallback">
          <AlertTriangle size={12} /> {turn.fallback === 'no_llm_client' ? '系统暂时无法回答此类问题' : '系统暂时无法处理'}
        </div>
      ) : null}

      {/* 富块: 表格 / 图表 / 进度条 / 卡片 */}
      {blocks.length > 0 ? (
        <RichBlockRenderer blocks={blocks} />
      ) : null}

      {/* 数据来源: 默认折叠,点击展开 */}
      {sources.length > 0 ? (
        <div className="pj-iansr-sources">
          <button
            type="button"
            className="pj-iansr-sources-toggle"
            onClick={() => setSourcesOpen(v => !v)}
            aria-expanded={sourcesOpen}
          >
            <Database size={12} />
            涉及 {sources.length} 项数据来源
            {sourcesOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
          </button>
          {sourcesOpen ? (
            <ul className="pj-iansr-sources-list">
              {sources.map(s => (
                <li key={s.id}>
                  <span className="pj-iansr-source-type">{SOURCE_TYPE_LABEL[s.type] || s.type}</span>
                  {s.link ? (
                    <button
                      type="button"
                      className="pj-iansr-source-link"
                      onClick={() => navigate(s.link!)}
                      title="查看原始数据"
                    >
                      {s.label} <ChevronRight size={11} />
                    </button>
                  ) : (
                    <span className="pj-iansr-source-text">{s.label}</span>
                  )}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
