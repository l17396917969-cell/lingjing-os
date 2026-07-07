import { useState, useMemo, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  X, ChevronRight, ChevronDown, CheckCircle, XCircle,
  AlertTriangle, Layers, Sparkles, Lightbulb,
  FileSearch, Search, Target, Info,
} from 'lucide-react';
import type { ConclusionData, ActionProposal } from '@/hooks/useIntentSubmit';

const PROPOSAL_TYPE_LABEL: Record<string, string> = {
  issue_purchase_order:    '下达采购订单',
  create_purchase_draft:   '创建采购草案',
  request_alternative_part:'申请替代件分析',
};

const STATUS_LABEL: Record<string, string> = {
  pending_approval: '待拍板',
  approved:         '已确认',
  rejected:         '已否决',
  mock_executed:    '执行中',
};

const CONFIDENCE_LABEL: Record<string, string> = {
  high: '高置信',
  medium: '中等置信',
  low: '低置信',
};

interface ConclusionCardProps {
  data: ConclusionData;
  actionProposals?: ActionProposal[];
  onFollowUp: () => void;
  onClose: () => void;
  onEnterWorkbench?: () => void;
  onApprove?: (id: string) => void;
  onReject?: (id: string) => void;
}

export default function ConclusionCard({
  data,
  actionProposals = [],
  onFollowUp,
  onClose,
  onEnterWorkbench,
  onApprove,
  onReject,
}: ConclusionCardProps) {
  const navigate = useNavigate();
  const [localStatuses, setLocalStatuses] = useState<Record<string, ActionProposal['status']>>({});
  const [proposalsOpen, setProposalsOpen] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);

  const handleEnterWorkbench = () => {
    if (onEnterWorkbench) { onEnterWorkbench(); return; }
    if (data.workbenchUrl) navigate(data.workbenchUrl);
  };

  const getStatus = (p: ActionProposal): ActionProposal['status'] =>
    localStatuses[p.id] ?? p.status;

  const handleApprove = (p: ActionProposal) => {
    setLocalStatuses(prev => ({ ...prev, [p.id]: 'approved' }));
    onApprove?.(p.id);
  };

  const handleReject = (p: ActionProposal) => {
    setLocalStatuses(prev => ({ ...prev, [p.id]: 'rejected' }));
    onReject?.(p.id);
  };

  const pendingCount = actionProposals.filter(p => getStatus(p) === 'pending_approval').length;

  // 三个 KPI：P1 数 / 总条目 / 可立即处置（有货）数
  const kpis = useMemo(() => {
    const p1 = data.topItems.filter(i => String(i.priority).toUpperCase() === 'P1').length;
    const actionable = data.topItems.filter(i => i.supplier_available).length;
    return [
      { key: 'p1',         value: p1,              label: 'P1 紧急', tone: 'red',    icon: AlertTriangle,
        hint: p1 > 0 ? '需立即处理' : '当前无紧急' },
      { key: 'total',      value: data.totalCount, label: '影响事项',  tone: 'blue',   icon: Layers,
        hint: '共发现项数' },
      { key: 'actionable', value: actionable,      label: '可立即处置', tone: 'green',  icon: Sparkles,
        hint: actionable > 0 ? '供应商有货' : '需排查方案' },
    ];
  }, [data.topItems, data.totalCount]);

  const suggestion = data.aiSuggestion || (data.reply ? data.reply.slice(0, 100) : '');

  // 后端数据源不可达 → 显示明确错误,而不是退化为"今日暂无"
  if (data.status === 'error') {
    return (
      <div className="pj-cc2-card pj-cc2-card--error" role="region" aria-label="分析结论">
        <button type="button" className="pj-cc2-close" onClick={onClose} aria-label="关闭">
          <X size={14} />
        </button>
        <h2 className="pj-cc2-hero pj-cc2-hero--error">
          <AlertTriangle size={18} aria-hidden="true" />
          {data.headline || '数据源临时不可达'}
        </h2>
        {data.aiSuggestion ? (
          <p className="pj-cc2-error-hint">{data.aiSuggestion}</p>
        ) : null}
      </div>
    );
  }

  return (
    <div className="pj-cc2-card" role="region" aria-label="分析结论">
      {/* 关闭 */}
      <button type="button" className="pj-cc2-close" onClick={onClose} aria-label="关闭">
        <X size={14} />
      </button>

      {/* Hero 标题 */}
      <h2 className="pj-cc2-hero">{data.headline}</h2>

      {/* KPI 数字卡 */}
      <div className="pj-cc2-kpis">
        {kpis.map(k => {
          const Icon = k.icon;
          return (
            <div key={k.key} className={`pj-cc2-kpi pj-cc2-kpi--${k.tone}`}>
              <div className="pj-cc2-kpi-icon"><Icon size={16} /></div>
              <div className="pj-cc2-kpi-body">
                <div className="pj-cc2-kpi-value">{k.value}</div>
                <div className="pj-cc2-kpi-label">{k.label}</div>
              </div>
              <div className="pj-cc2-kpi-hint">{k.hint}</div>
            </div>
          );
        })}
      </div>

      {/* AI 建议 */}
      {suggestion && (
        <div className="pj-cc2-suggestion">
          <Lightbulb size={14} className="pj-cc2-suggestion-icon" />
          <span className="pj-cc2-suggestion-text">{suggestion}</span>
        </div>
      )}

      {/* 分析过程（默认收起）— 解释性 / 汇报框架：事实→分析→结论→推荐理由 */}
      {data.report && (
        <div className="pj-cc2-report-wrap">
          <button
            type="button"
            className="pj-cc2-proposals-toggle"
            onClick={() => setReportOpen(v => !v)}
          >
            <span>
              查看分析过程
              <span className={`pj-cc2-report-tag pj-cc2-report-tag--${data.report.confidence}`}>
                {CONFIDENCE_LABEL[data.report.confidence] ?? data.report.confidence} · {data.report.advice}
              </span>
            </span>
            {reportOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>

          {reportOpen && (
            <div className="pj-cc2-report-body">
              {/* 事实层 */}
              {data.report.facts.length > 0 && (
                <section className="pj-cc2-report-section">
                  <h4 className="pj-cc2-report-h4">
                    <FileSearch size={13} /> 事实
                  </h4>
                  <ul className="pj-cc2-report-facts">
                    {data.report.facts.map((f, i) => (
                      <li key={i}>
                        <span className="pj-cc2-report-fact-label">{f.label}：</span>
                        <span className="pj-cc2-report-fact-value">{f.value}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {/* 分析层 */}
              {data.report.analysis_steps.length > 0 && (
                <section className="pj-cc2-report-section">
                  <h4 className="pj-cc2-report-h4">
                    <Search size={13} /> 分析过程
                  </h4>
                  <ol className="pj-cc2-report-steps">
                    {data.report.analysis_steps.map((s, i) => (
                      <li key={i}>
                        <span className="pj-cc2-report-step-name">{s.step}：</span>
                        <span className="pj-cc2-report-step-find">{s.finding}</span>
                      </li>
                    ))}
                  </ol>
                </section>
              )}

              {/* 结论层 */}
              {data.report.conclusion_reason && (
                <section className="pj-cc2-report-section">
                  <h4 className="pj-cc2-report-h4">
                    <Target size={13} /> 结论判断
                  </h4>
                  <p className="pj-cc2-report-conclusion">{data.report.conclusion_reason}</p>
                </section>
              )}

              {/* 推荐理由层 */}
              {data.report.recommendation_rationale.length > 0 && (
                <section className="pj-cc2-report-section">
                  <h4 className="pj-cc2-report-h4">
                    <Info size={13} /> 推荐理由
                  </h4>
                  <ul className="pj-cc2-report-recom">
                    {data.report.recommendation_rationale.map((r, i) => (
                      <li key={i}>
                        <span className="pj-cc2-report-rank">#{r.rank}</span>
                        <span className="pj-cc2-report-recom-id">{r.proposal_id}</span>
                        <span className="pj-cc2-report-recom-reason">{r.reason}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
          )}
        </div>
      )}

      {/* 处理建议（默认收起） */}
      {actionProposals.length > 0 && (
        <div className="pj-cc2-proposals-wrap">
          <button
            type="button"
            className="pj-cc2-proposals-toggle"
            onClick={() => setProposalsOpen(v => !v)}
          >
            <span>
              查看处理建议
              {pendingCount > 0 && (
                <span className="pj-cc2-proposals-badge">{pendingCount} 条待拍板</span>
              )}
            </span>
            {proposalsOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>

          {proposalsOpen && (
            <div className="pj-cc2-proposals-list">
              {actionProposals.map(p => (
                <ConclusionProposalItem
                  key={p.id}
                  proposal={p}
                  status={getStatus(p)}
                  onApprove={handleApprove}
                  onReject={handleReject}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {/* 底部 CTA */}
      <div className="pj-cc2-cta-row">
        <button type="button" className="pj-cc-btn pj-cc-btn--secondary" onClick={onFollowUp}>
          继续追问
        </button>
        {(data.workbenchRoute === 'material-shortage' || data.workbenchUrl) && (
          <button type="button" className="pj-cc-btn pj-cc-btn--primary pj-cc2-cta-primary" onClick={handleEnterWorkbench}>
            展开缺料处置工作面
            <ChevronRight size={14} />
          </button>
        )}
      </div>
    </div>
  );
}

// ── 单条 proposal 渲染 + 轮询 ─────────────────────────────────────────────
// 拍板后定期查询 orchestrator/proposals/{id} 获取 tracking 推进状态
// 接入真实业务后此轮询由 SSE/WebSocket 推送替换
const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';
const POLL_INTERVAL_MS = 5000;

interface ConclusionProposalItemProps {
  proposal: ActionProposal;
  status: ActionProposal['status'];
  onApprove: (p: ActionProposal) => void;
  onReject: (p: ActionProposal) => void;
}

function ConclusionProposalItem({ proposal, status, onApprove, onReject }: ConclusionProposalItemProps) {
  const isPending = status === 'pending_approval';
  const isAlternative = proposal.type === 'request_alternative_part';
  const confirmLabel = isAlternative ? '提交工艺员审批' : '确认';
  const rejectLabel = isAlternative ? '驳回申请' : '否决';

  // 拍板后从后端拉最新 tracking 状态（按 current_step 切换文案）
  const [latestTracking, setLatestTracking] = useState(proposal.tracking ?? null);

  useEffect(() => {
    setLatestTracking(proposal.tracking ?? null);
  }, [proposal.tracking]);

  useEffect(() => {
    // 仅在已拍板且未到终态时轮询
    if (status !== 'mock_executed' && status !== 'approved') return;
    const terminalSteps = isAlternative
      ? ['event_resolved']
      : ['delivered'];
    if (latestTracking && terminalSteps.includes(latestTracking.current_step ?? '')) return;

    let cancelled = false;
    const poll = async () => {
      try {
        const r = await fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals/${proposal.id}`);
        if (!r.ok) return;
        const data = await r.json();
        if (!cancelled && data?.tracking) {
          setLatestTracking(data.tracking);
        }
      } catch { /* ignore */ }
    };
    poll();
    const id = window.setInterval(poll, POLL_INTERVAL_MS);
    return () => { cancelled = true; window.clearInterval(id); };
  }, [proposal.id, status, isAlternative, latestTracking?.current_step]);

  // 按 tracking.current_step 决定回执文案（替代真实接入路径前的 mock）
  const receiptText = useMemo(() => {
    if (status === 'rejected') return '已否决';
    if (status !== 'mock_executed' && status !== 'approved') return null;

    const currentStep = latestTracking?.current_step;

    if (isAlternative) {
      // 替代件流程 5 步
      switch (currentStep) {
        case 'compatibility_check':     return '✓ 工艺员审批中（兼容性分析完成）';
        case 'engineering_approved':    return '✓ 工艺员已批准，待 WMS 启用替代件';
        case 'wms_substitution_active': return '✓ WMS 已启用替代件 SKU，缺口即将解决';
        case 'event_resolved':          return '✓ 缺口已通过替代件解决';
        default:                         return '✓ 已提交工艺员审批，等待替代件入库';
      }
    } else {
      // 采购流程 4 步 → 引擎驱动 6 步
      switch (currentStep) {
        case 'check_po':             return '✓ 订单逾期情况已核实';
        case 'notify_supp':          return '✓ 催单通知已发送';
        case 'build_receipt':        return '✓ 执行中，跟进供应商反馈';
        case 'supplier_acknowledged': return '✓ 供应商已确认加急';
        case 'in_transit':           return '✓ 在途加急运输中';
        case 'delivered':            return '✓ 物料已到货，逾期已闭环';
        default:                      return '✓ 已确认，待执行';
      }
    }
  }, [status, isAlternative, latestTracking?.current_step]);

  const isRejectedReceipt = status === 'rejected';

  return (
    <div className={`pj-cc-proposal pj-cc-proposal--${status}`}>
      <div className="pj-cc-proposal-top">
        <span className="pj-cc-proposal-type">
          {PROPOSAL_TYPE_LABEL[proposal.type] ?? proposal.type}
        </span>
        <span className={`pj-cc-proposal-status pj-cc-proposal-status--${status}`}>
          {STATUS_LABEL[status] ?? status}
        </span>
      </div>
      <p className="pj-cc-proposal-desc">{proposal.description}</p>
      {proposal.risk && <p className="pj-cc-proposal-risk">⚠ {proposal.risk}</p>}
      {isPending && (
        <div className="pj-cc-proposal-btns">
          <button type="button" className="pj-cc-proposal-btn pj-cc-proposal-btn--confirm" onClick={() => onApprove(proposal)}>
            <CheckCircle size={12} /> {confirmLabel}
          </button>
          <button type="button" className="pj-cc-proposal-btn pj-cc-proposal-btn--reject" onClick={() => onReject(proposal)}>
            <XCircle size={12} /> {rejectLabel}
          </button>
        </div>
      )}
      {receiptText && (
        <p className={`pj-cc-proposal-receipt ${isRejectedReceipt ? 'pj-cc-proposal-receipt--rejected' : ''}`}>
          {receiptText}
        </p>
      )}
    </div>
  );
}
