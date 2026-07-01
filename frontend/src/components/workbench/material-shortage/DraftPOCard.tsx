import { useEffect, useState, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircle, XCircle, AlertTriangle, Wrench, Loader2, RefreshCw } from 'lucide-react';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';
const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';
const TRACKING_POLL_MS = 5000;

type POStatus = 'pending_approval' | 'pending' | 'approved' | 'mock_executed' | 'rejected';

const TRACKING_ETA_SECONDS: Record<string, number> = {
  check_po: 0,
  notify_supp: 0,
  build_receipt: 0,
  supplier_acknowledged: 8,
  in_transit: 15,
  delivered: 22,
};

function normalizeStatus(s: string | undefined): POStatus {
  if (s === 'mock_executed') return 'mock_executed';
  if (s === 'approved') return 'approved';
  if (s === 'rejected') return 'rejected';
  if (s === 'pending_approval') return 'pending_approval';
  return 'pending_approval';
}

interface ProposalTrackingStep {
  key: string;
  label: string;
  completed_at: string | null;
}

interface ProposalTracking {
  current_step: string;
  steps: ProposalTrackingStep[];
}

interface ProposalState {
  status: POStatus;
  approved_at: string | null;
  tracking: ProposalTracking | null;
}

interface DraftPO {
  id: string;
  part_name: string;
  supplier_name: string | null;
  quantity: number | null;
  unit_price: number | null;
  total_amount: number | null;
  standard_price: number | null;
  price_premium_pct: number | null;
  estimated_delivery: string | null;
  status: string;
  notes?: string;
  tracking?: ProposalTracking | null;
  approved_at?: string | null;
  category?: string | null;
  // po_expedite 额外字段
  po_number?: string | null;
  days_overdue?: number | null;
  supplier_on_time_rate?: number | null;
}

interface ShortageWithoutPO {
  part_name: string;
  shortage_qty: number | null;
  reason: string;
  event_id: string;
}

interface RecoverySim {
  action_description: string;
  timeline: Array<{ day: string; date: string; event: string; type: string }>;
  after: { delay_days: number; sla_status: string };
  cost: { premium_pct: number | null; premium_cost: number | null; penalty_avoided: number | null; note: string };
}

interface Props {
  eventId: string;
  /** 确认成功后回调，传 partName 供首页时间轴 prepend */
  onApproved?: (partName: string, proposalId: string, category: string | null) => void;
}

function formatHm(value: string | null | undefined): string {
  if (!value) return '';
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return '';
  return dt.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });
}

function getEtaLabel(stepKey: string): string {
  const sec = TRACKING_ETA_SECONDS[stepKey];
  return sec ? `预计 +${sec} 秒` : '待推进';
}

export default function DraftPOCard({ eventId, onApproved }: Props) {
  const navigate = useNavigate();
  const [draftPos, setDraftPos] = useState<DraftPO[]>([]);
  const [shortageWithoutPO, setShortageWithoutPO] = useState<ShortageWithoutPO[]>([]);
  const [recovery, setRecovery] = useState<RecoverySim | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(false);
  const [proposalStates, setProposalStates] = useState<Record<string, ProposalState>>({});
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set());

  const mergeProposalState = useCallback((proposalId: string, patch: Partial<ProposalState>) => {
    setProposalStates((prev) => {
      const current = prev[proposalId] ?? {
        status: 'pending_approval' as POStatus,
        approved_at: null,
        tracking: null,
      };
      return {
        ...prev,
        [proposalId]: {
          ...current,
          ...patch,
          status: patch.status ?? current.status,
          approved_at: patch.approved_at ?? current.approved_at,
          tracking: patch.tracking ?? current.tracking,
        },
      };
    });
  }, []);

  const fetchProposalState = useCallback(async (proposalId: string) => {
    const resp = await fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals/${proposalId}`);
    if (!resp.ok) return null;
    const data = await resp.json() as {
      id: string;
      status?: string;
      approved_at?: string | null;
      tracking?: ProposalTracking | null;
    };
    const nextState: ProposalState = {
      status: normalizeStatus(data.status),
      approved_at: data.approved_at ?? null,
      tracking: data.tracking ?? null,
    };
    mergeProposalState(proposalId, nextState);
    return nextState;
  }, [mergeProposalState]);

  const loadData = useCallback(() => {
    if (!eventId) return;
    setLoading(true);
    setFetchError(false);
    setDraftPos([]);
    setShortageWithoutPO([]);
    setRecovery(null);
    setProposalStates({});

    Promise.all([
      fetch(`${ONTOLOGY_API}/events/${eventId}/draft-po`)
        .then(r => { if (!r.ok) throw new Error(); return r.json(); }),
      fetch(`${ONTOLOGY_API}/events/${eventId}/recovery-simulation`)
        .then(r => { if (!r.ok) throw new Error(); return r.json(); }),
    ])
      .then(([poData, simData]) => {
        const pos: DraftPO[] = poData.draft_pos ?? [];
        setDraftPos(pos);
        setShortageWithoutPO(poData.shortage_without_po ?? []);
        setRecovery(simData);

        const init: Record<string, ProposalState> = {};
        pos.forEach((p) => {
          init[p.id] = {
            status: normalizeStatus(p.status),
            approved_at: p.approved_at ?? null,
            tracking: p.tracking ?? null,
          };
        });
        setProposalStates(init);

        Promise.allSettled(
          pos.map((p) => fetchProposalState(p.id))
        ).catch(() => { /* 单条状态查不到不影响主卡加载 */ });
      })
      .catch(() => setFetchError(true))
      .finally(() => setLoading(false));
  }, [eventId, fetchProposalState]);

  useEffect(() => { loadData(); }, [loadData]);

  const pollingIds = useMemo(
    () =>
      draftPos
        .map((po) => po.id)
        .filter((id) => {
          const proposal = proposalStates[id];
          return proposal?.status === 'mock_executed'
            && proposal.tracking?.current_step !== 'delivered';
        }),
    [draftPos, proposalStates],
  );

  useEffect(() => {
    if (pollingIds.length === 0) return undefined;
    const timer = window.setInterval(() => {
      void Promise.allSettled(pollingIds.map((id) => fetchProposalState(id)));
    }, TRACKING_POLL_MS);
    return () => window.clearInterval(timer);
  }, [fetchProposalState, pollingIds]);

  const callAction = useCallback(async (po: DraftPO, action: 'approve' | 'reject') => {
    const pid = po.id;
    setBusyIds(prev => new Set(prev).add(pid));
    try {
      const resp = await fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ proposal_id: pid, action }),
      });
      if (resp.ok) {
        const body = await resp.json() as { status?: string; message?: string; receipt?: Record<string, string> };
        const newStatus: POStatus = normalizeStatus(body.status) !== 'pending_approval'
          ? normalizeStatus(body.status)
          : (action === 'approve' ? 'mock_executed' : 'rejected');
        mergeProposalState(pid, {
          status: newStatus,
          approved_at: action === 'approve' ? new Date().toISOString() : null,
          tracking: action === 'reject' ? null : undefined,
        });
        await fetchProposalState(pid).catch(() => { /* fallback to optimistic status */ });
        if (action === 'approve') {
          // 文案真相源在后端 category_meta 注册表，透传 response，不再本地拼 category→文案
          const receipt = body.receipt || {};
          sessionStorage.setItem('wb_pending_receipt', JSON.stringify({
            proposalId: pid,
            timestamp: Date.now(),
            message: body.message ?? '',
            agentLabel: receipt.agentLabel ?? '采购助手',
            action: receipt.action ?? '',
            trigger: receipt.trigger ?? '',
            agentRole: receipt.agentLabel === '工艺助手' ? 'engineer' : 'procurement',
          }));
          onApproved?.(po.part_name, pid, po.category ?? null);
        }
      }
    } catch { /* keep current state */ }
    finally {
      setBusyIds(prev => { const s = new Set(prev); s.delete(pid); return s; });
    }
  }, [fetchProposalState, mergeProposalState, onApproved]);

  if (loading) return <div className="pj-dpo-loading">方案加载中…</div>;

  if (fetchError) {
    return (
      <div className="pj-wb2-error-block">
        <span className="pj-wb2-error-msg">数据加载失败，请检查网络后重试</span>
        <button type="button" className="pj-wb2-retry-btn" onClick={loadData}>
          <RefreshCw size={12} /> 重试
        </button>
      </div>
    );
  }

  if (draftPos.length === 0) {
    return (
      <div className="pj-dpo-empty-card">
        <div className="pj-dpo-empty-icon"><AlertTriangle size={16} /></div>
        <p className="pj-dpo-empty-title">暂无采购方案</p>
        {shortageWithoutPO.map((s, i) => (
          <p key={i} className="pj-dpo-empty-reason">{s.reason}</p>
        ))}
        <button type="button" className="pj-dpo-alt-btn" onClick={() => navigate('/workbench/substitution-review')}>
          <Wrench size={13} /> 申请替代件分析
        </button>
      </div>
    );
  }

  return (
    <div className="pj-dpo-list">
      {draftPos.map(po => {
        const proposalState = proposalStates[po.id];
        const status = proposalState?.status ?? normalizeStatus(po.status);
        const tracking = proposalState?.tracking ?? po.tracking ?? null;
        const busy = busyIds.has(po.id);
        const isDone = status === 'mock_executed' || status === 'approved' || status === 'rejected';
        const statusLabel: Record<POStatus, string> = {
          pending_approval: '草案', pending: '草案',
          approved: '已确认', mock_executed: '执行中', rejected: '已否决',
        };

        const isExpedite = po.category === 'po_expedite';

        return (
          <div key={po.id} className={`pj-dpo-card pj-dpo-card--${status}`}>
            {/* PO 头部 */}
            <div className="pj-dpo-header">
              <div>
                <span className="pj-dpo-part">{po.part_name}</span>
                <span className="pj-dpo-id">{po.po_number ?? po.id}</span>
              </div>
              <span className={`pj-dpo-status pj-dpo-status--${status}`}>
                {isExpedite && status === 'pending_approval' ? '待催单' : statusLabel[status]}
              </span>
            </div>

            {/* 逾期告警（po_expedite 专属） */}
            {isExpedite && po.days_overdue != null && (
              <div className="pj-dpo-overdue-banner">
                <AlertTriangle size={13} />
                <span>已逾期 <strong>{po.days_overdue}</strong> 天</span>
                {po.supplier_on_time_rate != null && (
                  <span className="pj-dpo-overdue-rate">
                    供应商准时率 {Math.round(po.supplier_on_time_rate * 100)}%
                  </span>
                )}
              </div>
            )}

            {/* 关键数字 */}
            <div className="pj-dpo-meta-grid">
              <div className="pj-dpo-meta-item">
                <span className="pj-dpo-meta-label">供应商</span>
                <span className="pj-dpo-meta-val">{po.supplier_name ?? '待确认'}</span>
              </div>
              {po.quantity != null && (
                <div className="pj-dpo-meta-item">
                  <span className="pj-dpo-meta-label">{isExpedite ? '订购数量' : '数量'}</span>
                  <span className="pj-dpo-meta-val">{po.quantity} 件</span>
                </div>
              )}
              {po.unit_price != null && (
                <div className="pj-dpo-meta-item">
                  <span className="pj-dpo-meta-label">单价</span>
                  <span className="pj-dpo-meta-val">¥{po.unit_price}</span>
                </div>
              )}
              {po.price_premium_pct != null && (
                <div className="pj-dpo-meta-item">
                  <span className="pj-dpo-meta-label">溢价</span>
                  <span className="pj-dpo-meta-val pj-dpo-meta-val--warn">+{po.price_premium_pct}%</span>
                </div>
              )}
              {po.estimated_delivery && (
                <div className="pj-dpo-meta-item">
                  <span className="pj-dpo-meta-label">{isExpedite ? '原计划到货' : '预计到货'}</span>
                  <span className="pj-dpo-meta-val">{po.estimated_delivery}</span>
                </div>
              )}
              {po.total_amount != null && (
                <div className="pj-dpo-meta-item">
                  <span className="pj-dpo-meta-label">总额</span>
                  <span className="pj-dpo-meta-val">¥{po.total_amount}</span>
                </div>
              )}
            </div>

            {/* 催单建议（po_expedite + notes） */}
            {isExpedite && po.notes && (
              <p className="pj-dpo-expedite-note">{po.notes}</p>
            )}

            {/* 恢复预测摘要（仅缺料场景） */}
            {!isExpedite && recovery && (status === 'pending_approval' || status === 'pending') && (
              <div className="pj-dpo-recovery">
                <p className="pj-dpo-recovery-title">恢复预测</p>
                <div className="pj-dpo-timeline">
                  {recovery.timeline.map((t, i) => (
                    <div key={i} className={`pj-dpo-tl-item pj-dpo-tl-item--${t.type}`}>
                      <span className="pj-dpo-tl-day">{t.day}</span>
                      <span className="pj-dpo-tl-event">{t.event}</span>
                    </div>
                  ))}
                </div>
                <div className="pj-dpo-recovery-footer">
                  <span className="pj-dpo-sla">{recovery.after.sla_status}</span>
                  {recovery.cost.note && (
                    <span className="pj-dpo-cost-note">{recovery.cost.note}</span>
                  )}
                </div>
              </div>
            )}

            {(status === 'mock_executed' || status === 'approved') && tracking && (
              <div className="pj-dpo-recovery">
                <p className="pj-dpo-recovery-title">实际推进进度</p>
                <div className="pj-dpo-timeline">
                  {tracking.steps.map((step, idx) => {
                    const hasNextStep = idx < tracking.steps.length - 1;
                    const nextCompleted = tracking.steps[idx + 1]?.completed_at ?? null;
                    const isCurrent = tracking.current_step === step.key && hasNextStep && !nextCompleted;
                    const isCompleted = !!step.completed_at;
                    const itemCls = isCompleted
                      ? (isCurrent ? 'pj-dpo-tl-item--active' : 'pj-dpo-tl-item--completed')
                      : 'pj-dpo-tl-item--pending';
                    return (
                      <div key={step.key} className={`pj-dpo-tl-item ${itemCls}`}>
                        <span className="pj-dpo-tl-day">
                          {isCompleted ? formatHm(step.completed_at) : 'ETA'}
                        </span>
                        <div className="pj-dpo-tl-copy">
                          <span className="pj-dpo-tl-event">{step.label}</span>
                          <span className="pj-dpo-tl-sub">
                            {isCompleted
                              ? `${formatHm(step.completed_at)} 已完成`
                              : isCurrent
                                ? '正在进行...'
                                : getEtaLabel(step.key)}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* 操作区 */}
            {!isDone ? (
              <div className="pj-dpo-actions">
                <button
                  type="button"
                  className="pj-dpo-btn pj-dpo-btn--confirm"
                  disabled={busy}
                  onClick={() => callAction(po, 'approve')}
                >
                  {busy ? <Loader2 size={13} className="pj-stepflow-spin" /> : <CheckCircle size={13} />}
                  {isExpedite ? '发送催单' : '确认下达'}
                </button>
                <button
                  type="button"
                  className="pj-dpo-btn pj-dpo-btn--reject"
                  disabled={busy}
                  onClick={() => callAction(po, 'reject')}
                >
                  {busy ? <Loader2 size={13} className="pj-stepflow-spin" /> : <XCircle size={13} />}
                  {isExpedite ? '暂不处理' : '否决'}
                </button>
                <button type="button" className="pj-dpo-btn pj-dpo-btn--alt" onClick={() => navigate('/workbench/substitution-review')}>
                  <Wrench size={13} /> 申请替代件
                </button>
              </div>
            ) : (status === 'mock_executed' || status === 'approved') ? (
              <div className="pj-dpo-tracking">
                <div className="pj-dpo-tracking-steps">
                  {(tracking?.steps ?? []).map((step, idx, arr) => {
                    const hasNextStep = idx < arr.length - 1;
                    const nextCompleted = arr[idx + 1]?.completed_at ?? null;
                    const isCurrent = tracking?.current_step === step.key && hasNextStep && !nextCompleted;
                    const isCompleted = !!step.completed_at;
                    const stepCls = isCompleted
                      ? (isCurrent ? 'pj-dpo-tracking-step--active' : 'pj-dpo-tracking-step--completed')
                      : 'pj-dpo-tracking-step--pending';
                    return (
                      <div
                        key={step.key}
                        className={`pj-dpo-tracking-step ${stepCls}`}
                      >
                        <span className="pj-dpo-tracking-dot" />
                        <span className="pj-dpo-tracking-label">{step.label}</span>
                        {step.completed_at && (
                          <span className="pj-dpo-tracking-time">{formatHm(step.completed_at)}</span>
                        )}
                      </div>
                    );
                  })}
                </div>
                <p className="pj-dpo-receipt pj-dpo-receipt--approved">
                  <CheckCircle size={13} /> 采购助手正在按最新进度推进补货
                </p>
              </div>
            ) : (
              <div className="pj-dpo-receipt pj-dpo-receipt--rejected">
                <XCircle size={13} /> 已否决，本次不处理
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
