import { useState, useMemo, useRef, useEffect, useCallback } from 'react';
import type { ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { RefreshCw, ChevronRight, ChevronDown } from 'lucide-react';
import DispatchBriefing from '@/components/home-v2/sections/DispatchBriefing';
import DecisionCards from '@/components/home-v2/sections/DecisionCards';
import AgentTimelineSection from '@/components/home-v2/sections/AgentTimelineSection';
import ReceiptBar from '@/components/home-v2/sections/ReceiptBar';
import StepFlow from '@/components/home-v2/sections/StepFlow';
import ConclusionCard from '@/components/home-v2/sections/ConclusionCard';
import GlobalEntrySection from '@/components/home-v2/sections/GlobalEntrySection';
import ImpactCascadeChain from '@/components/workbench/material-shortage/ImpactCascadeChain';
import DraftPOCard from '@/components/workbench/material-shortage/DraftPOCard';
import AgentWorkPanel from '@/components/workbench/AgentWorkPanel';
import { useDecisionItems } from '@/hooks/useDecisionItems';
import { useAgentSummary } from '@/hooks/useAgentSummary';
import { useAgentTimeline } from '@/hooks/useAgentTimeline';
import { useIntentSubmit } from '@/hooks/useIntentSubmit';
import { useShortageWorkbench } from '@/hooks/useShortageWorkbench';
import { useRole } from '@/context/RoleContext';
import AIGradientBackdrop from '@/components/shell/AIGradientBackdrop';

// 7 个状态
type HomePhase =
  | 'standby'
  | 'received'
  | 'working'
  | 'conclusion'
  | 'workbench'
  | 'drilling'
  | 'action';

function pickHotPartName(decisionItems: { partName: string | null; urgency: { level: string }; affectedOrdersCount: number | null }[]): string {
  // 采购员视角:取 high 紧迫度 + affectedOrdersCount 最大的卡的 partName
  // 工艺员/其他:取第一张有 partName 的卡
  const candidates = decisionItems.filter(d => d.partName);
  if (candidates.length === 0) return 'Polyfuse 1A 1812'; // fallback 样例,贯穿 mock 数据
  const high = candidates.filter(d => d.urgency.level === 'high');
  const pool = high.length > 0 ? high : candidates;
  pool.sort((a, b) => (b.affectedOrdersCount ?? 0) - (a.affectedOrdersCount ?? 0));
  return pool[0].partName!;
}

// 开放问答 chip 候选池(每次点击随机抽一条,而不是 render 时锁定一条)
// 全部不带规则关键词(避免误命中 impact/history/graph/shortage 承接),走 LLM 兜底
const OPEN_QA_POOL: Record<string, string[]> = {
  procurement: [
    '这周排产压力最大的环节在哪条线?',
    '最近一段时间哪类物料的采购周期变长了?',
    '我手上待处理的事项里,先做哪一件最划算?',
    '本周新到货的物料里,质量问题集中在谁?',
    '从履约表现看,哪些供应商值得长期合作?',
    '如果只能保一个紧急工单,优先保哪一个?',
    '我们最近一次缺料是怎么扛过来的?',
    '同样规格的物料,A 货 B 货成本差多少?',
  ],
  engineer: [
    '最近这条线的异常率为什么上来了?',
    '同类件历史驳回主因集中在什么环节?',
    'SMT 工序最近一周的良率波动正常吗?',
    '哪些规程版本的现场反馈不太理想?',
    '相似工艺路线之间能不能合并优化?',
  ],
};

// chip 用 sentinel 占位,真正的随机问句在用户点击时才生成
const OPEN_QA_SENTINEL_PREFIX = '__OPEN_QA__:';

function pickOpenQuery(role: string): string {
  const pool = OPEN_QA_POOL[role] || OPEN_QA_POOL.procurement;
  return pool[Math.floor(Math.random() * pool.length)];
}

function buildSuggestions(role: string, decisionItems: { partName: string | null; urgency: { level: string }; affectedOrdersCount: number | null }[], phase: HomePhase) {
  if (phase === 'workbench') {
    return [
      { id: 'w1', label: '供应商表现', query: '这个供应商历史表现怎么样' },
      { id: 'w2', label: '替代件方案', query: '有没有替代件方案可以替换缺料物料' },
      { id: 'w3', label: '影响范围', query: '缺料影响了几张在产工单' },
    ];
  }
  const part = pickHotPartName(decisionItems);
  // 6 个 chip 严格对应 5 类承接：impact / history / graph(relation) / shortage-snapshot / LLM 兜底
  // 标签命名 + 提示词关键词必须能稳定落到目标承接页，避免被 _classify_intent 关键词错判
  if (role === 'engineer') {
    return [
      // → graph (replace 关键词)
      { id: 'e1', label: '查兼容性', query: `${part} 替代件的电气、机械、工艺兼容性如何?` },
      // → graph (工艺路线 关键词)
      { id: 'e2', label: '看工艺路线', query: `${part} 在 SMT 工序的工艺路线和关键步骤?` },
      // → history (历史驳回 关键词)
      { id: 'e3', label: '查驳回历史', query: `${part} 同类件历史驳回案例和理由有哪些?` },
      // → impact (如果 + 影响)
      { id: 'e4', label: '看影响范围', query: `如果驳回 ${part} 替代件方案,会影响哪些工单?` },
      // → LLM 兜底（不含任何规则关键词，且无英文实体被抽出）
      { id: 'e5', label: '开放问答', query: `${OPEN_QA_SENTINEL_PREFIX}engineer` },
    ];
  }
  // 默认采购员视角（5 个）
  return [
    // → impact (如果 + 影响 + 几天)
    { id: 'p1', label: '看影响范围', query: `如果 ${part} 缺料持续 3 天,会影响哪些工单和客户交期?` },
    // → graph (用在哪/上下游 关键词)
    { id: 'p2', label: '看关联物料', query: `${part} 用在哪些在产工单?上下游还有哪些关联?` },
    // → history (上次 关键词)
    { id: 'p3', label: '找历史案例', query: `${part} 上次缺料是怎么解决的?用了多久?` },
    // → shortage-snapshot (库存还剩/还能用多久 关键词)
    { id: 'p4', label: '看物料快照', query: `${part} 库存还剩多少?还能用多久?` },
    // → LLM 兜底（不含任何规则关键词，无实体抽取）
    { id: 'p5', label: '开放问答', query: `${OPEN_QA_SENTINEL_PREFIX}procurement` },
  ];
}

function highlightNumbers(text: string): ReactNode {
  const trimmed = text.replace(/[。.]+$/, '');
  const parts = trimmed.split(/(\d+)/);
  if (parts.length === 1) return trimmed;
  return parts.map((part, i) =>
    /^\d+$/.test(part)
      ? <strong key={i} className="pj-hv3-briefing-headline-num">{part}</strong>
      : part,
  );
}

const PRI_CLS: Record<string, string> = {
  p1: 'pj-wb2-pri--p1', p2: 'pj-wb2-pri--p2', p3: 'pj-wb2-pri--p3',
};
const DEBUG_SERVER_URL = 'data:text/plain;base64,bm9vcA==';
const DEBUG_SESSION_ID = 'homepage-missing-data';

export default function HomePageV2() {
  const navigate = useNavigate();
  const { role } = useRole();
  const [query, setQuery] = useState('');
  const [submitError, setSubmitError] = useState<string | undefined>(undefined);
  const [phase, setPhase] = useState<HomePhase>('standby');
  const [rawQuery, setRawQuery] = useState('');
  // 工作台是否显示 Agent 面板（默认展开）
  const [agentPanelOpen, setAgentPanelOpen] = useState(true);
  // 工作台筛选器
  const [wbPriFilter, setWbPriFilter] = useState<'all' | 'P1' | 'P2' | 'P3'>('all');
  const [wbPlanFilter, setWbPlanFilter] = useState<'all' | 'withPlan' | 'withoutPlan'>('all');
  // workbench 态的回执消息
  const [wbReceiptMsg, setWbReceiptMsg] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  const {
    items: decisionItems,
    totalCount: decisionTotalCount,
    emptyStateText: decisionEmptyText,
    state: decisionState,
    errorMessage: decisionError,
    reload: reloadDecision,
  } = useDecisionItems(role);

  const { foldedSummary } = useAgentSummary(role);
  const { items: timelineItems, groups: timelineGroups, state: timelineState, prepend } = useAgentTimeline();
  const {
    submit, steps, result, isWorking, error: intentError, clear: clearIntent,
    approveProposal, rejectProposal,
  } = useIntentSubmit();

  // 工作台数据（仅 workbench 态下使用）
  const wb = useShortageWorkbench();
  const reloadWorkbench = wb.retryEvents;

  const suggestions = useMemo(
    () => buildSuggestions(role, decisionItems, phase),
    [role, decisionItems, phase],
  );

  const rawHeadline = decisionState === 'loading' ? '正在整理今日事项…' : foldedSummary;
  const headline = highlightNumbers(rawHeadline);
  const subtitle = '';

  // conclusion 拿到 → 切换到 conclusion 态
  useEffect(() => {
    // #region debug-point D:conclusion-change
    fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'D', location: 'HomePageV2.tsx:113', msg: '[DEBUG] conclusion effect fired', data: { hasConclusion: !!result.conclusion, phase }, ts: Date.now() }) }).catch(() => {});
    // #endregion
    if (result.conclusion) setPhase('conclusion');
  }, [result.conclusion]);

  // isWorking → working 态
  useEffect(() => {
    // #region debug-point A:working-change
    fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'A', location: 'HomePageV2.tsx:120', msg: '[DEBUG] working effect fired', data: { isWorking, phase }, ts: Date.now() }) }).catch(() => {});
    // #endregion
    if (isWorking) setPhase('working');
  }, [isWorking]);

  // 背景：AI Native 渐变弥散，由 <AIGradientBackdrop /> 渲染（无 useEffect 副作用）

  // 跨页 sessionStorage 回执
  useEffect(() => {
    const check = () => {
      const pending = sessionStorage.getItem('wb_pending_receipt');
      if (pending) {
        try {
          const { partName, proposalId, timestamp, category } = JSON.parse(pending);
          if (Date.now() - timestamp < 60_000) {
            // 按 proposal category 决定 agent 角色（接入 SSO 后由后端推导）
            const isSubstitution = category === 'substitution_request';
            const agentRole = isSubstitution ? 'engineer' : 'procurement';
            const agentLabel = isSubstitution ? '工艺助手' : '采购助手';
            const actionText = isSubstitution
              ? `正在跟进 ${partName} 替代件审批`
              : `正在跟进 ${partName} 补货`;
            const triggerText = isSubstitution
              ? `你提交了 ${partName} 替代件审批申请`
              : `你确认了 ${partName} 直采订单`;
            prepend({
              id: `wb-approve-${proposalId}`,
              time: new Date(timestamp).toISOString(),
              agentRole,
              agentLabel,
              action: actionText,
              trigger: triggerText,
              evidenceLabel: null,
              evidenceUrl: null,
              status: 'in_progress',
              source: 'system',
            });
            setWbReceiptMsg(`${agentLabel}${isSubstitution ? '已收到 ' + partName + ' 替代件审批申请' : '正在跟进 ' + partName + ' 补货'}`);
            reloadDecision();
          }
        } catch { /* malformed */ }
        sessionStorage.removeItem('wb_pending_receipt');
      }
    };
    window.addEventListener('focus', check);
    check();
    return () => window.removeEventListener('focus', check);
  }, [prepend, reloadDecision]);

  useEffect(() => {
    if (!wbReceiptMsg) return;
    const t = window.setTimeout(() => setWbReceiptMsg(null), 4000);
    return () => window.clearTimeout(t);
  }, [wbReceiptMsg]);

  const isSubmitDisabled = phase === 'received' || phase === 'working';

  const placeholderText = (() => {
    if (phase === 'workbench') return '继续追问，比如：供应商历史表现怎么样';
    if (role === 'engineer') return '例如：同类件历史驳回案例和理由有哪些？';
    const part = pickHotPartName(decisionItems);
    return `例如：如果 ${part} 缺料 3 天，影响哪些工单？`;
  })();

  // ── 用户提交意图 ──────────────────────────────────────────────────────────
  const handleDispatchSubmit = useCallback(async () => {
    const text = query.trim();
    if (!text) return;
    setSubmitError(undefined);

    // 先调意图路由层判断走哪条线
    try {
      const r = await fetch('/api/v1/intent/route', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, role }),
        signal: AbortSignal.timeout(5000),
      });
      const payload = await r.json();
      const route = payload?.data;
      if (route?.redirect) {
        // 命中专项能力：跳转
        prepend({
          id: `user-${Date.now()}`,
          time: new Date().toISOString(),
          agentRole: 'user',
          agentLabel: '你',
          action: `探索：${text.slice(0, 20)}`,
          trigger: text.slice(0, 30),
          evidenceLabel: null,
          evidenceUrl: null,
          status: 'in_progress',
          source: 'user',
        });
        setQuery('');
        navigate(route.redirect);
        return;
      }
      if (route?.fallback_message) {
        setSubmitError(route.fallback_message);
        return;
      }
    } catch {
      // 路由超时或不可用 → 跳 LLM 兜底答问页，不走废弃的 chat 链路
      setQuery('');
      navigate(`/intent/answer?q=${encodeURIComponent(text)}`);
      return;
    }

    // fallback：现有缺料分析链路（仅路由返回无 redirect 且无 fallback_message 时到达）
    setRawQuery(text);
    setQuery('');
    setPhase('received');
    prepend({
      id: `user-${Date.now()}`,
      time: new Date().toISOString(),
      agentRole: 'user',
      agentLabel: '你',
      action: `查询：${text.slice(0, 20)}`,
      trigger: text.slice(0, 30),
      evidenceLabel: null,
      evidenceUrl: null,
      status: 'in_progress',
      source: 'user',
    });
  }, [query, prepend, role, navigate]);

  const handleReceiptDone = useCallback(() => {
    // #region debug-point B:receipt-done
    fetch(DEBUG_SERVER_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sessionId: DEBUG_SESSION_ID, runId: 'pre-fix', hypothesisId: 'B', location: 'HomePageV2.tsx:213', msg: '[DEBUG] receipt done callback', data: { hasRawQuery: !!rawQuery, rawQueryLength: rawQuery.length }, ts: Date.now() }) }).catch(() => {});
    // #endregion
    if (rawQuery) submit(rawQuery);
  }, [rawQuery, submit]);

  const handleClose = useCallback(() => {
    clearIntent();
    setPhase('standby');
    setRawQuery('');
  }, [clearIntent]);

  // 停止按钮：中止 working 态，回 standby
  const handleStop = useCallback(() => {
    clearIntent();
    setPhase('standby');
  }, [clearIntent]);

  const handleFollowUp = useCallback(() => {
    // 结论态/工作台态：清内容，回 standby，用户可重新输入
    clearIntent();
    setPhase('standby');
  }, [clearIntent]);

  // 结论卡点"进入工作台" → workbench 态
  const handleEnterWorkbench = useCallback(() => {
    setPhase('workbench');
    setAgentPanelOpen(true);
    setWbPriFilter('all');
    setWbPlanFilter('all');
  }, []);

  // workbench 态：DraftPOCard 确认后 → receipt 4s → standby
  const handleWbApproved = useCallback((partName: string, proposalId: string, category: string | null) => {
    const isSubstitution = category === 'substitution_request';
    const agentRole = isSubstitution ? 'engineer' : 'procurement';
    const agentLabel = isSubstitution ? '工艺助手' : '采购助手';
    const actionText = isSubstitution
      ? `正在跟进 ${partName} 替代件审批`
      : `正在跟进 ${partName} 补货`;
    const triggerText = isSubstitution
      ? `你提交了 ${partName} 替代件审批申请`
      : `你确认了 ${partName} 直采订单`;
    prepend({
      id: `wb-approve-${proposalId}-${Date.now()}`,
      time: new Date().toISOString(),
      agentRole,
      agentLabel,
      action: actionText,
      trigger: triggerText,
      evidenceLabel: null,
      evidenceUrl: null,
      status: 'in_progress',
      source: 'system',
    });
    setWbReceiptMsg(`${agentLabel}${isSubstitution ? '已收到 ' + partName + ' 替代件审批申请' : '正在跟进 ' + partName + ' 补货'}`);
    reloadDecision();
    reloadWorkbench();
    // 4 秒后回 standby
    window.setTimeout(() => {
      clearIntent();
      setPhase('standby');
    }, 4000);
  }, [prepend, reloadDecision, reloadWorkbench, clearIntent]);

  const [submittingId, setSubmittingId] = useState<string | null>(null);

  const handleDecisionAction = useCallback(async (itemId: string, _action: 'confirm' | 'delegate' | 'review') => {
    const item = decisionItems.find((d) => d.id === itemId);
    if (!item) return;

    // 有 proposalId：直接在首页提交 proposal，不跳转
    if (item.proposalId) {
      setSubmittingId(itemId);
      const isSubstitution = item.proposalCategory === 'substitution_request';
      const agentLabel = isSubstitution ? '工艺助手' : '采购助手';
      try {
        const ctrl = new AbortController();
        const tid = window.setTimeout(() => ctrl.abort(), 8000);
        await fetch('/orchestrator/proposals/action', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ proposal_id: item.proposalId, action: 'approve' }),
          signal: ctrl.signal,
        });
        window.clearTimeout(tid);
        const partName = item.partName || item.summary.split(' ')[0] || '该物料';
        sessionStorage.setItem('wb_pending_receipt', JSON.stringify({
          partName,
          proposalId: item.proposalId,
          timestamp: Date.now(),
          category: item.proposalCategory ?? 'purchase_order',
        }));
        setWbReceiptMsg(`${agentLabel}已收到申请，正在跟进${isSubstitution ? '替代件审批' : '补货'}`);
        reloadDecision();
      } catch {
        setWbReceiptMsg(`提交失败，请重试`);
      } finally {
        setSubmittingId(null);
      }
      return;
    }

    if (item.targetPath) {
      navigate(item.targetPath);
    } else if (item.appId && item.sourceEventId) {
      navigate(`/app/${item.appId}?eventId=${item.sourceEventId}`);
    } else if (item.sourceEventId) {
      navigate(`/library?eventId=${item.sourceEventId}`);
    } else {
      navigate('/library');
    }
  }, [decisionItems, navigate, reloadDecision]);

  const handleEngineerDecision = useCallback(async (
    item: typeof decisionItems[number],
    decision: 'approve' | 'reject',
    rationale: string,
    rejectionCode?: string,
  ) => {
    if (!item.proposalId) return;
    setSubmittingId(item.id);
    try {
      const resp = await fetch(`/orchestrator/substitution/applications/${encodeURIComponent(item.proposalId)}/decision`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision,
          decided_by: { role: 'engineer', user_id: 'mock-engineer-01' },
          rationale,
          rejection_code: rejectionCode,
        }),
      });
      if (!resp.ok) throw new Error(`提交失败：${resp.status}`);
      const partName = item.partName ?? '替代件';
      prepend({
        id: `eng-decision-${item.proposalId}-${Date.now()}`,
        time: new Date().toISOString(),
        agentRole: 'engineer',
        agentLabel: '工艺助手',
        action: decision === 'approve'
          ? `工艺员已批准 ${partName} 替代件方案`
          : `工艺员已驳回 ${partName} 替代件申请（${rationale}）`,
        trigger: `${partName} 替代件审批进度`,
        evidenceLabel: '查看完整记录',
        evidenceUrl: `/workbench/substitution-review?id=${item.proposalId}`,
        status: 'done',
        source: 'user',
      });
      setWbReceiptMsg(decision === 'approve'
        ? `已批准 ${partName} 替代件方案`
        : `已驳回 ${partName}，已推回采购员重新决策`);
      reloadDecision();
    } catch (err) {
      setWbReceiptMsg(`提交失败：${(err as Error).message}`);
    } finally {
      setSubmittingId(null);
    }
  }, [prepend, reloadDecision]);

  const handleProcessRevisionDecision = useCallback(async (
    item: typeof decisionItems[number],
    decision: 'approve' | 'reject',
    rationale: string,
  ) => {
    if (!item.proposalId) return;
    setSubmittingId(item.id);
    try {
      const resp = await fetch(`/orchestrator/process-revision/applications/${encodeURIComponent(item.proposalId)}/decision`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision,
          decided_by: { role: 'engineer', user_id: 'mock-engineer-01' },
          rationale,
          target_route_id: item.applicableRouteHint ?? undefined,
        }),
      });
      if (!resp.ok) throw new Error(`提交失败：${resp.status}`);
      const cat = item.partName ?? '同类件';
      const route = item.applicableRouteHint ?? '对应规程';
      prepend({
        id: `process-revision-${item.proposalId}-${Date.now()}`,
        time: new Date().toISOString(),
        agentRole: 'engineer',
        agentLabel: '工艺助手',
        action: decision === 'approve'
          ? `工艺员已批准固化 ${cat} 类件经验进 ${route}`
          : `工艺员判断 ${cat} 类件经验本期不固化进规程（${rationale}）`,
        trigger: `${cat} 类件驳回率经验回写`,
        evidenceLabel: '查看完整记录',
        evidenceUrl: `/intent/history?part=${encodeURIComponent(item.partName ?? '')}`,
        status: 'done',
        source: 'user',
      });
      setWbReceiptMsg(decision === 'approve'
        ? `已固化 ${cat} 类件经验,系统下次推荐将采用新规程`
        : `已记录 ${cat} 类件经验本期不固化`);
      reloadDecision();
    } catch (err) {
      setWbReceiptMsg(`提交失败：${(err as Error).message}`);
    } finally {
      setSubmittingId(null);
    }
  }, [prepend, reloadDecision]);

  const handleViewDetail = (itemId: string) => {
    const item = decisionItems.find((d) => d.id === itemId);
    // 工艺员替代审批 → 替代件审查页(targetPath 含 application_id)
    if (item?.targetPath) {
      navigate(item.targetPath);
      return;
    }
    // 缺料决策卡 → 缺料工作面,自动选中该事件(MaterialShortageWorkbenchPage 已接 eventId 参数)
    if (item?.sourceEventId) {
      navigate(`/workbench/material-shortage?eventId=${item.sourceEventId}`);
      return;
    }
    // 兜底:回工作面首屏
    navigate('/workbench/material-shortage');
  };

  // ── 工作台内联区块（v2：左清单 + 右详情） ──────────────────────────────
  const wbPriFilters: Array<{ key: 'all' | 'P1' | 'P2' | 'P3'; label: string }> = [
    { key: 'all', label: '全部' },
    { key: 'P1',  label: 'P1'  },
    { key: 'P2',  label: 'P2'  },
    { key: 'P3',  label: 'P3'  },
  ];

  const filteredEvents = wb.events.filter(evt => {
    const pri = String(evt.priority || '').toUpperCase();
    if (wbPriFilter !== 'all' && pri !== wbPriFilter) return false;
    const hasplan = evt.businessImpactLevel !== 'critical';
    if (wbPlanFilter === 'withPlan' && !hasplan) return false;
    if (wbPlanFilter === 'withoutPlan' && hasplan) return false;
    return true;
  });

  const selectedEvt = wb.events.find(e => e.eventId === wb.selectedId);
  const selectedShortage = selectedEvt ? wb.parseShortageQty(selectedEvt.affectedScope) : null;
  const selectedPriCls = selectedEvt
    ? (PRI_CLS[selectedEvt.priority?.toLowerCase()] ?? '')
    : '';

  const WorkbenchInline = (
    <div className="pj-hwb2-shell">
      <div className="pj-hwb2-grid">

        {/* ── 左列：toolbar + 列表 ─────────────────────────────────── */}
        <div className="pj-hwb2-list-col">
          <div className="pj-hwb2-toolbar">
            <div className="pj-library-priority-tabs">
              {wbPriFilters.map(f => (
                <button
                  key={f.key}
                  type="button"
                  className={`pj-library-priority-tab ${wbPriFilter === f.key ? 'active' : ''}`}
                  onClick={() => setWbPriFilter(f.key)}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <select
              className={`pj-hwb2-plan-select ${wbPlanFilter !== 'all' ? 'pj-hwb2-plan-select--active' : ''}`}
              value={wbPlanFilter}
              onChange={(e) => setWbPlanFilter(e.target.value as 'all' | 'withPlan' | 'withoutPlan')}
            >
              <option value="all">全部</option>
              <option value="withPlan">有方案</option>
              <option value="withoutPlan">待处理</option>
            </select>
          </div>

          <div className="pj-hwb2-list-meta">
            <span className="pj-hwb2-meta-total">共 <strong>{filteredEvents.length}</strong> 项</span>
            <span className="pj-hwb2-meta-sep" />
            {(wbPriFilter === 'all' || wbPriFilter === 'P1') && wb.summary.p1 > 0 && (
              <span className="pj-hwb2-meta-chip pj-hwb2-meta-chip--p1">P1·{wb.summary.p1}</span>
            )}
            {(wbPriFilter === 'all' || wbPriFilter === 'P2') && wb.summary.p2 > 0 && (
              <span className="pj-hwb2-meta-chip pj-hwb2-meta-chip--p2">P2·{wb.summary.p2}</span>
            )}
            {(wbPriFilter === 'all' || wbPriFilter === 'P3') && wb.summary.p3 > 0 && (
              <span className="pj-hwb2-meta-chip pj-hwb2-meta-chip--p3">P3·{wb.summary.p3}</span>
            )}
          </div>

          <div className="pj-hwb2-list-scroll">
            {wb.loadingEvents && <div className="pj-wb2-loading">加载中…</div>}
            {wb.eventsError && (
              <div className="pj-wb2-error-block">
                <span className="pj-wb2-error-msg">事件加载失败</span>
                <button type="button" className="pj-wb2-retry-btn" onClick={wb.retryEvents}>
                  <RefreshCw size={12} /> 重试
                </button>
              </div>
            )}
            {!wb.loadingEvents && !wb.eventsError && filteredEvents.length === 0 && (
              <div className="pj-hwb2-empty">当前筛选下无事项</div>
            )}
            {!wb.loadingEvents && !wb.eventsError && filteredEvents.map(evt => {
              const shortage = wb.parseShortageQty(evt.affectedScope);
              const hasplan = evt.businessImpactLevel !== 'critical';
              const isSelected = evt.eventId === wb.selectedId;
              const priLower = String(evt.priority || '').toLowerCase();
              return (
                <button
                  key={evt.eventId}
                  type="button"
                  className={`pj-hwb2-row ${isSelected ? 'selected' : ''}`}
                  onClick={() => wb.setSelectedId(evt.eventId)}
                >
                  <span className={`pj-library-event-priority-dot priority-${priLower}`} />
                  <div className="pj-hwb2-row-body">
                    <div className="pj-hwb2-row-title">
                      <span className="pj-hwb2-row-name">{evt.affectedEntity || evt.title}</span>
                      <span className={`pj-hwb2-row-pri ${PRI_CLS[priLower] ?? ''}`}>{evt.priority}</span>
                    </div>
                    <div className="pj-hwb2-row-meta">
                      {shortage != null && <span className="pj-hwb2-row-shortage">缺口 {shortage} 件</span>}
                      <span className={`pj-hwb2-row-plan ${hasplan ? 'has-plan' : 'no-plan'}`}>
                        {hasplan ? '有方案' : '待处理'}
                      </span>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* ── 右列：详情面板 ───────────────────────────────────────── */}
        <div className="pj-hwb2-detail-col">
          {!selectedEvt && (
            <div className="pj-hwb2-empty pj-hwb2-empty--detail">从左侧选择一项缺料事项查看详情</div>
          )}

          {selectedEvt && (
            <>
              {/* 顶部：事件标识 + 跳转事件库 */}
              <div className="pj-hwb2-detail-header">
                <div className="pj-hwb2-detail-headline">
                  <span className={`pj-hwb2-row-pri ${selectedPriCls}`}>{selectedEvt.priority}</span>
                  <h3 className="pj-hwb2-detail-title">{selectedEvt.affectedEntity || selectedEvt.title}</h3>
                  {selectedShortage != null && (
                    <span className="pj-hwb2-detail-shortage">缺口 {selectedShortage} 件</span>
                  )}
                </div>
                <button
                  type="button"
                  className="pj-hwb2-detail-link"
                  onClick={() => navigate(`/library?eventId=${selectedEvt.eventId}&from=workbench&scene=material-shortage`)}
                >
                  查看完整事件 <ChevronRight size={12} />
                </button>
              </div>

              {/* 详情滚动区 */}
              <div className="pj-hwb2-detail-scroll">
                {/* 卡片：根因影响链 */}
                <div className="pj-library-detail-card">
                  <div className="pj-library-detail-card-title">根因影响链</div>
                  {wb.loadingChain && <div className="pj-wb2-loading">分析中…</div>}
                  {wb.chainError && (
                    <div className="pj-wb2-error-block">
                      <span className="pj-wb2-error-msg">影响链加载失败</span>
                      <button type="button" className="pj-wb2-retry-btn" onClick={wb.retryChain}>
                        <RefreshCw size={12} /> 重试
                      </button>
                    </div>
                  )}
                  {!wb.loadingChain && !wb.chainError && wb.impactChain && (
                    <ImpactCascadeChain data={wb.impactChain} />
                  )}
                </div>

                {/* 卡片：落地行动建议 */}
                <div className="pj-library-detail-card pj-hwb2-action-card">
                  <div className="pj-library-detail-card-title">落地行动建议</div>
                  <DraftPOCard eventId={selectedEvt.eventId} onApproved={handleWbApproved} />
                </div>

                {/* 卡片：Agent 面板 */}
                <div className="pj-library-detail-card">
                  <button
                    type="button"
                    className="pj-hwb2-agent-toggle"
                    onClick={() => setAgentPanelOpen(v => !v)}
                  >
                    <span className="pj-library-detail-card-title" style={{ marginBottom: 0 }}>采购助手状态</span>
                    {agentPanelOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  </button>
                  {agentPanelOpen && (
                    <div className="pj-hwb2-agent-body">
                      <AgentWorkPanel agentName="procurement-agent" />
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>

      </div>
    </div>
  );

  // ── 渲染 ──────────────────────────────────────────────────────────────────
  return (
    <div ref={rootRef} className="pj-hv3-root pj-hv3-root--fixed-input">
      <AIGradientBackdrop intensity="strong" />
      {/* 上方动态内容区 */}
      <div className={`pj-hv3-content-row pj-hv3-content-row--scrollable ${phase === 'workbench' ? 'pj-hv3-content-row--workbench' : ''}`}>
        {/* 左列 */}
        <div className="pj-hv3-main-col">

          {/* standby：标题文案 */}
          {phase === 'standby' && (
            <div className="pj-hv3-briefing-text pj-hv3-briefing-text--top">
              <h1 className="pj-hv3-briefing-headline">{headline}</h1>
              <p className="pj-hv3-briefing-subtitle">{subtitle}</p>
            </div>
          )}

          {/* workbench：结论摘要行 */}
          {phase === 'workbench' && result.conclusion && (
            <div className="pj-hv3-wb-headline">
              <span className="pj-hv3-wb-headline-text">{result.conclusion.headline}</span>
              <button type="button" className="pj-hv3-wb-close-btn" onClick={handleClose}>
                结束工作面 ✕
              </button>
            </div>
          )}

          {/* 工作台确认回执（独立漂浮） */}
          {wbReceiptMsg && (
            <ReceiptBar text={wbReceiptMsg} onDone={() => setWbReceiptMsg(null)} />
          )}

          {/* 承接：received 直接显示回执条，working/conclusion 显示步骤流 */}
          {phase === 'received' && (
            <ReceiptBar text="收到，正在分析…" onDone={handleReceiptDone} />
          )}
          {(phase === 'working' || (phase === 'conclusion' && steps.length > 0)) && (
            <StepFlow steps={steps} isWorking={isWorking} />
          )}

          {/* S3: 结论卡 */}
          {phase === 'conclusion' && result.conclusion && (
            <ConclusionCard
              data={result.conclusion}
              actionProposals={result.actionProposals}
              onFollowUp={handleFollowUp}
              onClose={handleClose}
              onEnterWorkbench={handleEnterWorkbench}
              onApprove={(id) => {
                const proposal = result.actionProposals.find(p => p.id === id);
                approveProposal(id);
                const partName = proposal?.part_name || '该物料';
                // 按 proposal category 决定 agent 角色（接入 SSO 后由后端推导）
                const isSubstitution = proposal?.type === 'request_alternative_part';
                const agentRole = isSubstitution ? 'engineer' : 'procurement';
                const agentLabel = isSubstitution ? '工艺助手' : '采购助手';
                const actionText = isSubstitution
                  ? `正在跟进 ${partName} 替代件审批`
                  : `正在跟进 ${partName} 补货`;
                const triggerText = isSubstitution
                  ? `你在结论卡提交了 ${partName} 替代件审批申请`
                  : `你在结论卡确认了 ${partName} 直采订单`;
                prepend({
                  id: `cc-approve-${id}-${Date.now()}`,
                  time: new Date().toISOString(),
                  agentRole,
                  agentLabel,
                  action: actionText,
                  trigger: triggerText,
                  evidenceLabel: null,
                  evidenceUrl: null,
                  status: 'in_progress',
                  source: 'system',
                });
                setWbReceiptMsg(`${agentLabel}${isSubstitution ? '已收到 ' + partName + ' 替代件审批申请' : '正在跟进 ' + partName + ' 补货'}`);
                reloadDecision();
                reloadWorkbench();
              }}
              onReject={rejectProposal}
            />
          )}

          {/* workbench 态：内联工作面 */}
          {phase === 'workbench' && WorkbenchInline}

          {/* standby：待拍板卡片 */}
          {phase === 'standby' && (
            <section className="pj-hv3-decision-col" aria-label="待你拍板">
              <DecisionCards
                loading={decisionState === 'loading'}
                errorMessage={decisionError ?? undefined}
                items={decisionItems}
                totalCount={decisionTotalCount}
                emptyStateText={decisionEmptyText}
                onRetry={reloadDecision}
                onAction={handleDecisionAction}
                onViewDetail={handleViewDetail}
                submittingId={submittingId}
                onEngineerDecision={handleEngineerDecision}
                onProcessRevisionDecision={handleProcessRevisionDecision}
                currentRole={role}
              />
            </section>
          )}

          {phase === 'standby' && <GlobalEntrySection />}
        </div>

        {/* 右列：时间轴（所有状态下显示） */}
        <AgentTimelineSection
          items={timelineItems}
          groups={timelineGroups}
          state={timelineState}
        />
      </div>

      {/* 底部固定输入框 */}
      <div className="pj-hv3-fixed-input-bar">
        <DispatchBriefing
          briefingSentence={null as unknown as ReactNode}
          briefingSubtitle=""
          query={query}
          onQueryChange={(v) => {
            // chip 命中开放问答 sentinel → 当场随机抽一条真实问句填入
            if (v.startsWith(OPEN_QA_SENTINEL_PREFIX)) {
              const r = v.slice(OPEN_QA_SENTINEL_PREFIX.length) || 'procurement';
              setQuery(pickOpenQuery(r));
              return;
            }
            setQuery(v);
          }}
          onSubmit={handleDispatchSubmit}
          isSubmitting={phase === 'received'}
          isSubmitDisabled={isSubmitDisabled}
          submitError={submitError ?? intentError ?? undefined}
          onClearError={() => { setSubmitError(undefined); }}
          suggestions={suggestions}
          placeholder={placeholderText}
          isProcessing={phase === 'working'}
          onStop={handleStop}
        />
      </div>
    </div>
  );
}
