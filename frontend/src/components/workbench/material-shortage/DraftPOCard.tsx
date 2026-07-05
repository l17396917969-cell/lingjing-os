import { useEffect, useState, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, Wrench, RefreshCw } from 'lucide-react';
import ProposalActionPanel from '@/components/workbench/proposal/ProposalActionPanel';
import DraftPODetails from './DraftPODetails';
import type { ProposalActionVM, ContextFact, CategoryDisposition } from '@/components/workbench/proposal/proposalVm';
import { fetchDisposition } from '@/components/workbench/proposal/proposalVm';
import { FALLBACK_DISPOSITION } from '@/components/workbench/proposal/proposalVm';
import { proposalToDraftPO } from './draftPoAdapter';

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
  /** 确认成功后回调，传 partName 供首页时间轴 prepend */
  onApproved?: (partName: string, proposalId: string, category: string | null, eventId: string) => void;
}

// ── DraftPO → orchestrator proposal 转换（PO 上下文字段归一化）──

function buildContextFacts(po: DraftPO): ContextFact[] {
  const facts: ContextFact[] = [];
  if (po.po_number) facts.push({ label: 'PO编号', value: po.po_number });
  if (po.supplier_name) facts.push({ label: '供应商', value: po.supplier_name });
  if (po.days_overdue != null) facts.push({ label: '逾期天数', value: `${po.days_overdue}天` });
  if (po.estimated_delivery) facts.push({ label: '预计到货', value: po.estimated_delivery });
  return facts;
}

function buildActionVM(
  po: DraftPO,
  eventId: string,
  proposalState: ProposalState | undefined,
  disposition: CategoryDisposition,
): ProposalActionVM {
  return {
    id: po.id,
    eventId,
    category: po.category ?? '',
    title: po.part_name,
    status: proposalState?.status ?? normalizeStatus(po.status),
    recommendation: po.notes ?? '',
    contextFacts: buildContextFacts(po),
    workflowId: po.workflow_id,
    tracking: proposalState?.tracking ?? po.tracking ?? null,
    executionReceipt: proposalState?.execution_receipt ?? null,
    disposition,
  };
}

// ── DraftPOCard ──────────────────────────────────────────────────────────────

export default function DraftPOCard({ eventId, preloadedPOData, onApproved }: Props) {
  const navigate = useNavigate();
  const [draftPos, setDraftPos] = useState<DraftPO[]>([]);
  const [shortageWithoutPO, setShortageWithoutPO] = useState<ShortageWithoutPO[]>([]);
  const [recovery, setRecovery] = useState<RecoverySim | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(false);
  const [proposalStates, setProposalStates] = useState<Record<string, ProposalState>>({});
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set());
  const [dispMap, setDispMap] = useState<Record<string, CategoryDisposition>>({});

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
        let pos: DraftPO[] = poData.draft_pos ?? [];
        // 非 po_expedite 类 proposal 在 draft-po 中无数据，fallback 到 orchestrator
        if (pos.length === 0) {
          return fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals`)
            .then(r => (r.ok ? r.json() : { proposals: [] }))
            .then((propData: { proposals?: Record<string, any>[] }) => {
              const allProposals = propData.proposals || [];
              const match = allProposals.filter(
                (p: Record<string, any>) => p.eventId === eventId && p.status === 'pending_approval'
              );
              if (match.length > 0) {
                pos = match.map((p: Record<string, any>) => proposalToDraftPO(p) as DraftPO);
              }
              return { pos, simData, shortageWithoutPO: pos.length === 0 ? (poData.shortage_without_po ?? []) : [] };
            })
            .catch(() => ({ pos, simData, shortageWithoutPO: poData.shortage_without_po ?? [] }));
        }
        return { pos, simData, shortageWithoutPO: poData.shortage_without_po ?? [] };
      })
      .then(({ pos, simData, shortageWithoutPO }) => {
        setDraftPos(pos);
        setShortageWithoutPO(shortageWithoutPO);
        setRecovery(simData);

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
        const busy = busyIds.has(po.id);
        const disposition = dispMap[po.category ?? ''] ?? FALLBACK_DISPOSITION;

        // 构建通用 ProposalActionVM
        const vm = buildActionVM(po, eventId, proposalState, disposition);

        return (
          <div key={po.id}>
            <ProposalActionPanel
              vm={vm}
              busy={busy}
              onApprove={() => callAction(po, 'approve')}
              onReject={() => callAction(po, 'reject')}
              onAlternatives={() => navigate('/workbench/substitution-review')}
            />
            <DraftPODetails
              po={po}
              recovery={recovery}
              status={status}
              disposition={disposition}
            />
          </div>
        );
      })}
    </div>
  );
}
