/**
 * proposalVm — 通用 Proposal 视图模型类型 + 共享工具。
 *
 * 保留：
 *   1. CategoryDisposition / ProposalActionVM 等类型定义
 *   2. FALLBACK_DISPOSITION — 端点不可用时的兜底
 *   3. fetchDisposition() — 从后端 category-meta 端点取 disposition（单一真相源）
 */
// ── proposalVm 类型 + 共享工具（单一真相源：类型定义 + fetchDisposition）──

const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';

// ── CategoryDisposition ──────────────────────────────────────────────────────

export interface CategoryDisposition {
  confirmLabel: string;       // "发送催单" | "安排送检" | "确认续期" | "确认下达"
  rejectLabel: string;        // "暂不处理" | "否决" | "暂缓送检"
  agentRole: string;          // "procurement" | "inspector" | "security" | "engineer"
  agentLabel: string;         // "采购助手" | "设备助手" | "安全助手" | "工艺助手"
  receiptApproved: string;    // 审批后回执文案（模板占位值，待审批预览用）
  receiptRejected: string;    // 否决后回执文案
  showAlternatives: boolean;  // 是否显示"申请替代件"按钮
  showPODetails: boolean;     // 是否显示 PO 明细区
}

// ── ProposalActionVM ─────────────────────────────────────────────────────────

export interface ProposalTrackingStep {
  key: string;
  label: string;
  completed_at: string | null;
}

export interface ProposalTracking {
  current_step: string;
  steps: ProposalTrackingStep[];
}

export interface ContextFact {
  label: string;
  value: string;
}

export interface ProposalActionVM {
  id: string;
  eventId: string;
  category: string;
  title: string;
  status: string;
  recommendation: string;
  contextFacts: ContextFact[];
  workflowId?: string;
  tracking?: ProposalTracking | null;
  executionReceipt?: Record<string, unknown> | null;
  disposition: CategoryDisposition;
}

// ── 默认 disposition（category-meta 端点不可用时的兜底） ──────────────────

export const FALLBACK_DISPOSITION: CategoryDisposition = {
  confirmLabel: '确认下达',
  rejectLabel: '否决',
  agentRole: 'procurement',
  agentLabel: '采购助手',
  receiptApproved: '已确认',
  receiptRejected: '已否决',
  showAlternatives: false,
  showPODetails: false,
};

export async function fetchDisposition(category: string): Promise<CategoryDisposition> {
  try {
    const resp = await fetch(
      `${ORCHESTRATOR_URL}/orchestrator/category-meta/${encodeURIComponent(category)}`,
    );
    if (resp.ok) {
      const d = await resp.json();
      return {
        confirmLabel: d.confirm_label || FALLBACK_DISPOSITION.confirmLabel,
        rejectLabel: d.reject_label || FALLBACK_DISPOSITION.rejectLabel,
        agentRole: d.agent_role || FALLBACK_DISPOSITION.agentRole,
        agentLabel: d.agent_label || FALLBACK_DISPOSITION.agentLabel,
        receiptApproved: d.receipt_approved || FALLBACK_DISPOSITION.receiptApproved,
        receiptRejected: d.receipt_rejected || FALLBACK_DISPOSITION.receiptRejected,
        showAlternatives: d.show_alternatives ?? FALLBACK_DISPOSITION.showAlternatives,
        showPODetails: d.show_po_details ?? FALLBACK_DISPOSITION.showPODetails,
      };
    }
  } catch { /* network error → fallback */ }
  return FALLBACK_DISPOSITION;
}

// ── buildContextFacts（保持，由 DraftPOCard buildActionVM 需要时复用）──
