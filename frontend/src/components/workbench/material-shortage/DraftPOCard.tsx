import { useEffect, useState, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, Wrench, RefreshCw } from 'lucide-react';
import ProposalActionPanel from '@/components/workbench/proposal/ProposalActionPanel';
import DraftPODetails from './DraftPODetails';
import type { ProposalActionVM, ContextFact, CategoryDisposition } from '@/components/workbench/proposal/proposalVm';
import { fetchDisposition } from '@/components/workbench/proposal/proposalVm';
import { FALLBACK_DISPOSITION } from '@/components/workbench/proposal/proposalVm';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';
const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';
const TRACKING_POLL_MS = 5000;

export type POStatus = 'pending_approval' | 'pending' | 'approved' | 'mock_executed' | 'rejected';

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
  execution_receipt?: Record<string, unknown> | null;
}

export interface DraftPO {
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
  // DAG 流程可视化
  workflow_id?: string;
}

interface ShortageWithoutPO {
  part_name: string;
  shortage_qty: number | null;
  reason: string;
  event_id: string;
}

export interface RecoverySim {
  action_description: string;
  timeline: Array<{ day: string; date: string; event: string; type: string }>;
  after: { delay_days: number; sla_status: string };
  cost: { premium_pct: number | null; premium_cost: number | null; penalty_avoided: number | null; note: string };
}

interface Props {
  eventId: string;
  /** 预加载的 PO 数据——页面编排层传入，有则跳过内部 ontology fetch */
  preloadedPOData?: DraftPO[] | null;
  /** 事件 appId——用于空态门控（如替代件按钮仅缺料场景显示） */
  appId?: string;
  /** 确认成功后回调，传 partName 供首页时间轴 prepend */
  onApproved?: (partName: string, proposalId: string, category: string | null, eventId: string) => void;
}

// ── DraftPO → orchestrator proposal 转换（PO 上下文字段归一化）──

const PO_DEFAULT_LABELS: Record<string, string> = {
  part_name: '名称',
  supplier_name: '供应商',
  quantity: '数量',
  estimated_delivery: '到期/到货',
  days_overdue: '超期/剩余天数',
  po_number: '编号',
  notes: '建议',
};

function buildContextFacts(po: DraftPO, fieldLabels?: Record<string, string>): ContextFact[] {
  const facts: ContextFact[] = [];
  const hasLabels = fieldLabels && Object.keys(fieldLabels).length > 0;
  // G6: 有 data_labels 时只用映射表中的字段，无则用 PO 默认标签
  const add = (key: string, labelDefault: string, value: string) => {
    if (hasLabels) {
      const lbl = fieldLabels![key];
      if (lbl !== undefined) facts.push({ label: lbl, value });
      return;
    }
    facts.push({ label: labelDefault, value });
  };
  if (po.part_name) add('part_name', PO_DEFAULT_LABELS.part_name!, po.part_name);
  if (po.supplier_name) add('supplier_name', PO_DEFAULT_LABELS.supplier_name!, po.supplier_name);
  if (po.quantity != null) add('quantity', PO_DEFAULT_LABELS.quantity!, `${po.quantity} 件`);
  if (po.estimated_delivery) add('estimated_delivery', PO_DEFAULT_LABELS.estimated_delivery!, po.estimated_delivery);
  if (po.days_overdue != null) add('days_overdue', PO_DEFAULT_LABELS.days_overdue!, `${po.days_overdue}天`);
  if (po.po_number && po.po_number !== po.id) add('po_number', PO_DEFAULT_LABELS.po_number!, po.po_number);
  if (po.notes) add('notes', PO_DEFAULT_LABELS.notes!, po.notes);
  return facts;
}

function buildActionVM(
  po: DraftPO,
  eventId: string,
  proposalState: ProposalState | undefined,
  disposition: CategoryDisposition,
  fieldLabels?: Record<string, string>,
  contextFactsFromBackend?: Array<{ label: string; value: string }>,
): ProposalActionVM {
  return {
    id: po.id,
    eventId,
    category: po.category ?? '',
    title: po.part_name,
    status: proposalState?.status ?? normalizeStatus(po.status),
    recommendation: po.notes ?? '',
    // G6-4: 后端有 context_facts 则优先用，无则回退 buildContextFacts
    contextFacts: (contextFactsFromBackend && contextFactsFromBackend.length > 0) ? contextFactsFromBackend : buildContextFacts(po, fieldLabels),
    workflowId: po.workflow_id,
    tracking: proposalState?.tracking ?? po.tracking ?? null,
    executionReceipt: proposalState?.execution_receipt ?? null,
    disposition,
  };
}

// ── DraftPOCard ──────────────────────────────────────────────────────────────

export default function DraftPOCard({ eventId, preloadedPOData, appId, onApproved }: Props) {
  const navigate = useNavigate();
  const [draftPos, setDraftPos] = useState<DraftPO[]>([]);
  const [shortageWithoutPO, setShortageWithoutPO] = useState<ShortageWithoutPO[]>([]);
  const [recovery, setRecovery] = useState<RecoverySim | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(false);
  const [proposalStates, setProposalStates] = useState<Record<string, ProposalState>>({});
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set());
  const [dispMap, setDispMap] = useState<Record<string, CategoryDisposition>>({});
  const [fieldLabels, setFieldLabels] = useState<Record<string, string>>({});
  const [backendFacts, setBackendFacts] = useState<Array<{ label: string; value: string }>>([]);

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
          execution_receipt: patch.execution_receipt ?? current.execution_receipt,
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
      execution_receipt?: Record<string, unknown> | null;
    };
    const nextState: ProposalState = {
      status: normalizeStatus(data.status),
      approved_at: data.approved_at ?? null,
      tracking: data.tracking ?? null,
      execution_receipt: data.execution_receipt ?? null,
    };
    mergeProposalState(proposalId, nextState);
    return nextState;
  }, [mergeProposalState]);

  const loadData = useCallback(() => {
    // 页面编排层已预加载数据，直接使用（不依赖 eventId）
    if (preloadedPOData) {
      setDraftPos(preloadedPOData);
      const init: Record<string, ProposalState> = {};
      preloadedPOData.forEach((p) => {
        init[p.id] = {
          status: normalizeStatus(p.status),
          approved_at: p.approved_at ?? null,
          tracking: p.tracking ?? null,
        };
      });
      setProposalStates(init);
      setLoading(false);
      Promise.allSettled(
        preloadedPOData.map((p) => fetchProposalState(p.id))
      ).catch(() => {});
      // G6-4: preloaded 路径补拉 context_facts（orchestrator proposal 不含此字段）
      if (eventId) {
        fetch(`${ONTOLOGY_API}/events/${eventId}/draft-po`)
          .then(r => r.ok ? r.json() : null)
          .then((poData: any) => {
            if (poData?.context_facts?.length) setBackendFacts(poData.context_facts);
            if (poData?.field_labels) setFieldLabels(poData.field_labels);
          })
          .catch(() => {});
      }
      return;
    }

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
        // G6: 从响应提取字段标签映射 + context_facts
        setFieldLabels(poData.field_labels ?? {});
        setBackendFacts(poData.context_facts ?? []);

        // R1: disposition 从后端 category-meta 端点取（单一真相源）
        const uniqueCats = [...new Set(pos.map(p => p.category).filter(Boolean))] as string[];
        Promise.all(
          uniqueCats.map(cat =>
            fetchDisposition(cat).then(d => ({ cat, d }))
          )
        ).then(entries => {
          const map: Record<string, CategoryDisposition> = {};
          for (const { cat, d } of entries) map[cat] = d;
          setDispMap(map);
        });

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
        ).catch(() => {});
      })
      .catch(() => setFetchError(true))
      .finally(() => setLoading(false));
  }, [eventId, preloadedPOData, fetchProposalState]);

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
            agentRole: receipt.agentRole ?? 'procurement',
          }));
          onApproved?.(po.part_name, pid, po.category ?? null, eventId);
        }
      }
    } catch { /* keep current state */ }
    finally {
      setBusyIds(prev => { const s = new Set(prev); s.delete(pid); return s; });
    }
  }, [fetchProposalState, mergeProposalState, onApproved]);

  // ── Render ──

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
        <p className="pj-dpo-empty-title">暂无处置方案</p>
        {shortageWithoutPO.map((s, i) => (
          <p key={i} className="pj-dpo-empty-reason">{s.reason}</p>
        ))}
        {appId === 'material-shortage' && (
        <button type="button" className="pj-dpo-alt-btn" onClick={() => navigate('/workbench/substitution-review')}>
          <Wrench size={13} /> 申请替代件分析
        </button>
        )}
      </div>
    );
  }

  return (
    <div className="pj-dpo-list">
      {draftPos.map(po => {
        const proposalState = proposalStates[po.id];
        const status = proposalState?.status ?? normalizeStatus(po.status);
        const busy = busyIds.has(po.id);
        const disposition = dispMap[po.category ?? ''] ?? FALLBACK_DISPOSITION;

        // 构建通用 ProposalActionVM
        const vm = buildActionVM(po, eventId, proposalState, disposition, fieldLabels, backendFacts);

        return (
          <div key={po.id}>
            <div style={{ marginBottom: 12 }}>
            <DraftPODetails
              po={po}
              recovery={recovery}
              status={status}
              disposition={disposition}
            />
            </div>
            <ProposalActionPanel
              vm={vm}
              busy={busy}
              onApprove={() => callAction(po, 'approve')}
              onReject={() => callAction(po, 'reject')}
              onAlternatives={() => navigate('/workbench/substitution-review')}
            />
          </div>
        );
      })}
    </div>
  );
}
