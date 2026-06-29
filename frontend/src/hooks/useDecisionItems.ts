import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

const API_BASE = '/api/v1/home';
const REQUEST_TIMEOUT_MS = 8000;
const POLL_INTERVAL_MS = 30000;

export interface DecisionUrgencyVM {
  label: string;
  level: 'critical' | 'high' | 'medium' | 'low';
}

export interface DecisionPrimaryActionVM {
  label: string;
  type: 'confirm' | 'delegate' | 'review';
}

export interface DecisionRecommendationVM {
  path: string;
  path_label: string;
  confidence: string;
  reason: string;
  rejected?: boolean;
  rejection_reason?: string;
}

export interface CompatibilityCheck {
  status: 'ok' | 'warning' | 'risk';
  note: string;
}

export interface CompatibilityHintVM {
  to_part: string;
  electrical: CompatibilityCheck;
  mechanical: CompatibilityCheck;
  process: CompatibilityCheck;
  cost_diff_pct: number | null;
}

export interface RejectionRateHintVM {
  total: number;
  rejected: number;
  percent: number;
}

// 飞轮 L2 crosstalk:意图区"你近期反复问的物料"关注信号(按不同天数计)
export interface AttentionSignalVM {
  days: number;
  queryCount: number;
  lastAskedAt: string | null;
}

export interface DecisionItemVM {
  id: string;
  agentRole: string;
  agentLabel: string;
  summary: string;
  impactDescription: string;
  urgency: DecisionUrgencyVM;
  primaryAction: DecisionPrimaryActionVM;
  hasDetail: boolean;
  sourceEventId: string | null;
  appId: string | null;
  targetPath: string | null;
  // 描述符注册表下发的渲染承接（命中场景才有，否则 null → 走前端兜底）。[[card_scenarios]]
  metaChips: string[] | null;
  deepQuery: string | null;
  recommendation: DecisionRecommendationVM | null;
  proposalId: string | null;
  proposalCategory: string | null;
  partName: string | null;
  affectedOrdersCount: number | null;
  earliestDueDate: string | null;
  riskyPartsCount: number | null;
  moRef: string | null;
  stopWarning: { trigger_mo: string; days_late: number; customer: string; affected_count: number } | null;
  compatibilityHint: CompatibilityHintVM | null;
  rejectionRateHint: RejectionRateHintVM | null;
  categoryLesson: string | null;
  attentionSignal: AttentionSignalVM | null;
  // 工艺规程升级专属(EVT-PROCESS,飞轮第二层闭环)
  patternTotalSamples: number | null;
  patternPrimaryCode: string | null;
  patternPrimaryPct: number | null;
  applicableRouteHint: string | null;
  // 采购订单逾期专属(EVT-PO-OVERDUE,卡 3)
  poReference: string | null;
  poDaysOverdue: number | null;
  poExpectedArrival: string | null;
  poSupplierName: string | null;
  poSupplierOnTimePct: number | null;
  poSupplierRiskFlag: string | null;
  poQtyOrdered: number | null;
  poPartName: string | null;
  // 采购订单逾期风险预测卡专属(EVT-PO-ATRISK,雷达,诚实风险预警)
  poDaysUntilDue: number | null;
  poRiskScore: number | null;
  poLongLead: boolean | null;
  poLeadTimeDays: number | null;
  // 901 厂房权限到期专属(EVT-901-EXPIRE,车间主任视角)
  permissionPersonName: string | null;
  permissionBuildingCode: string | null;
  permissionExpireDate: string | null;
  permissionRemainingDays: number | null;
  permissionSupervisorName: string | null;
  permissionAuthType: string | null;
}

type DecisionItemsState = 'loading' | 'empty' | 'ready' | 'error';

interface DecisionItemsResponse {
  code: number;
  message: string;
  data: {
    items: DecisionItemVM[];
    totalCount: number;
    emptyStateText: string | null;
  } | null;
}

function isValidUrgencyLevel(v: unknown): v is DecisionUrgencyVM['level'] {
  return v === 'critical' || v === 'high' || v === 'medium' || v === 'low';
}

function isValidActionType(v: unknown): v is DecisionPrimaryActionVM['type'] {
  return v === 'confirm' || v === 'delegate' || v === 'review';
}

function adaptDecisionItem(raw: Record<string, unknown>, index: number): DecisionItemVM | null {
  const id = typeof raw.id === 'string' && raw.id.trim() ? raw.id.trim() : `decision-${index}`;
  const agentRole = typeof raw.agentRole === 'string' ? raw.agentRole.trim() : '';
  const agentLabel = typeof raw.agentLabel === 'string' ? raw.agentLabel.trim() : '';
  const summary = typeof raw.summary === 'string' ? raw.summary.trim() : '';
  const impactDescription = typeof raw.impactDescription === 'string' ? raw.impactDescription.trim() : '';

  if (!agentLabel || !summary) return null;

  const urgencyRaw = raw.urgency as Record<string, unknown> | undefined;
  const urgencyLabel = typeof urgencyRaw?.label === 'string' ? urgencyRaw.label.trim() : '';
  const urgencyLevel = isValidUrgencyLevel(urgencyRaw?.level) ? urgencyRaw.level : 'low';

  const actionRaw = raw.primaryAction as Record<string, unknown> | undefined;
  const actionLabel = typeof actionRaw?.label === 'string' ? actionRaw.label.trim() : '查看处理';
  const actionType = isValidActionType(actionRaw?.type) ? actionRaw.type : 'review';

  const recRaw = raw.recommendation as Record<string, unknown> | undefined;
  const recommendation: DecisionRecommendationVM | null = recRaw && typeof recRaw.path === 'string'
    ? {
        path: recRaw.path as string,
        path_label: typeof recRaw.path_label === 'string' ? recRaw.path_label : '',
        confidence: typeof recRaw.confidence === 'string' ? recRaw.confidence : '',
        reason: typeof recRaw.reason === 'string' ? recRaw.reason : '',
        rejected: recRaw.rejected === true,
        rejection_reason: typeof recRaw.rejection_reason === 'string' ? recRaw.rejection_reason : undefined,
      }
    : null;

  return {
    id,
    agentRole,
    agentLabel,
    summary,
    impactDescription,
    urgency: { label: urgencyLabel, level: urgencyLevel },
    primaryAction: { label: actionLabel, type: actionType },
    hasDetail: raw.hasDetail === true,
    sourceEventId: typeof raw.sourceEventId === 'string' && raw.sourceEventId.trim() ? raw.sourceEventId.trim() : null,
    appId: typeof raw.appId === 'string' && raw.appId.trim() ? raw.appId.trim() : null,
    targetPath: typeof raw.targetPath === 'string' && raw.targetPath.trim() ? raw.targetPath.trim() : null,
    metaChips: Array.isArray(raw.metaChips)
      ? (raw.metaChips as unknown[]).filter((c): c is string => typeof c === 'string')
      : null,
    deepQuery: typeof raw.deepQuery === 'string' && raw.deepQuery.trim() ? raw.deepQuery.trim() : null,
    recommendation,
    proposalId: typeof raw.proposalId === 'string' && raw.proposalId.trim() ? raw.proposalId.trim() : null,
    proposalCategory: typeof raw.proposalCategory === 'string' && raw.proposalCategory.trim() ? raw.proposalCategory.trim() : null,
    partName: typeof raw.partName === 'string' && raw.partName.trim() ? raw.partName.trim() : null,
    affectedOrdersCount: typeof raw.affectedOrdersCount === 'number' ? raw.affectedOrdersCount : null,
    earliestDueDate: typeof raw.earliestDueDate === 'string' && raw.earliestDueDate.trim() ? raw.earliestDueDate.trim() : null,
    riskyPartsCount: typeof raw.riskyPartsCount === 'number' ? raw.riskyPartsCount : null,
    moRef: typeof raw.moRef === 'string' && raw.moRef.trim() ? raw.moRef.trim() : null,
    stopWarning: raw.stopWarning && typeof raw.stopWarning === 'object'
      ? (raw.stopWarning as unknown as DecisionItemVM['stopWarning'])
      : null,
    compatibilityHint: raw.compatibilityHint && typeof raw.compatibilityHint === 'object' ? raw.compatibilityHint as unknown as CompatibilityHintVM : null,
    rejectionRateHint: raw.rejectionRateHint && typeof raw.rejectionRateHint === 'object' ? raw.rejectionRateHint as unknown as RejectionRateHintVM : null,
    categoryLesson: typeof raw.categoryLesson === 'string' && raw.categoryLesson.trim() ? raw.categoryLesson.trim() : null,
    attentionSignal: raw.attentionSignal && typeof raw.attentionSignal === 'object'
      ? (raw.attentionSignal as unknown as AttentionSignalVM)
      : null,
    patternTotalSamples: typeof raw.patternTotalSamples === 'number' ? raw.patternTotalSamples : null,
    patternPrimaryCode: typeof raw.patternPrimaryCode === 'string' && raw.patternPrimaryCode.trim() ? raw.patternPrimaryCode.trim() : null,
    patternPrimaryPct: typeof raw.patternPrimaryPct === 'number' ? raw.patternPrimaryPct : null,
    applicableRouteHint: typeof raw.applicableRouteHint === 'string' && raw.applicableRouteHint.trim() ? raw.applicableRouteHint.trim() : null,
    poReference: typeof raw.poReference === 'string' && raw.poReference.trim() ? raw.poReference.trim() : null,
    poDaysOverdue: typeof raw.poDaysOverdue === 'number' ? raw.poDaysOverdue : null,
    poExpectedArrival: typeof raw.poExpectedArrival === 'string' && raw.poExpectedArrival.trim() ? raw.poExpectedArrival.trim() : null,
    poSupplierName: typeof raw.poSupplierName === 'string' && raw.poSupplierName.trim() ? raw.poSupplierName.trim() : null,
    poSupplierOnTimePct: typeof raw.poSupplierOnTimePct === 'number' ? raw.poSupplierOnTimePct : null,
    poSupplierRiskFlag: typeof raw.poSupplierRiskFlag === 'string' && raw.poSupplierRiskFlag.trim() ? raw.poSupplierRiskFlag.trim() : null,
    poQtyOrdered: typeof raw.poQtyOrdered === 'number' ? raw.poQtyOrdered : null,
    poPartName: typeof raw.poPartName === 'string' && raw.poPartName.trim() ? raw.poPartName.trim() : null,
    poDaysUntilDue: typeof raw.poDaysUntilDue === 'number' ? raw.poDaysUntilDue : null,
    poRiskScore: typeof raw.poRiskScore === 'number' ? raw.poRiskScore : null,
    poLongLead: typeof raw.poLongLead === 'boolean' ? raw.poLongLead : null,
    poLeadTimeDays: typeof raw.poLeadTimeDays === 'number' ? raw.poLeadTimeDays : null,
    permissionPersonName: typeof raw.permissionPersonName === 'string' && raw.permissionPersonName.trim() ? raw.permissionPersonName.trim() : null,
    permissionBuildingCode: typeof raw.permissionBuildingCode === 'string' && raw.permissionBuildingCode.trim() ? raw.permissionBuildingCode.trim() : null,
    permissionExpireDate: typeof raw.permissionExpireDate === 'string' && raw.permissionExpireDate.trim() ? raw.permissionExpireDate.trim() : null,
    permissionRemainingDays: typeof raw.permissionRemainingDays === 'number' ? raw.permissionRemainingDays : null,
    permissionSupervisorName: typeof raw.permissionSupervisorName === 'string' && raw.permissionSupervisorName.trim() ? raw.permissionSupervisorName.trim() : null,
    permissionAuthType: typeof raw.permissionAuthType === 'string' && raw.permissionAuthType.trim() ? raw.permissionAuthType.trim() : null,
  };
}

async function fetchDecisionItems(signal: AbortSignal, role: string) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const abortCurrent = () => controller.abort();
  signal.addEventListener('abort', abortCurrent, { once: true });

  try {
    const response = await fetch(`${API_BASE}/decision-items?role=${encodeURIComponent(role)}`, {
      cache: 'no-store',
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`决策事项接口返回 ${response.status}`);
    }

    const payload = (await response.json()) as DecisionItemsResponse;

    if (payload.code !== 0) {
      throw new Error(payload.message?.trim() || '决策事项接口返回异常');
    }

    const data = payload.data;
    if (!data) return { items: [], totalCount: 0, emptyStateText: null };

    const items = Array.isArray(data.items)
      ? data.items
          .map((raw, i) => adaptDecisionItem(raw as unknown as Record<string, unknown>, i))
          .filter((item): item is DecisionItemVM => item !== null)
      : [];

    return {
      items,
      totalCount: typeof data.totalCount === 'number' ? data.totalCount : items.length,
      emptyStateText: typeof data.emptyStateText === 'string' && data.emptyStateText.trim()
        ? data.emptyStateText.trim()
        : null,
    };
  } finally {
    signal.removeEventListener('abort', abortCurrent);
    window.clearTimeout(timeoutId);
  }
}

export function useDecisionItems(role = 'procurement') {
  const [items, setItems] = useState<DecisionItemVM[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [emptyStateText, setEmptyStateText] = useState<string | null>(null);
  const [state, setState] = useState<DecisionItemsState>('loading');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  // 区分"需要显示骨架屏的加载"和"静默后台刷新"
  const showLoadingRef = useRef(true);

  // role 变化：标记下次加载需要骨架屏
  useEffect(() => {
    showLoadingRef.current = true;
  }, [role]);

  useEffect(() => {
    const controller = new AbortController();
    const showLoading = showLoadingRef.current;
    showLoadingRef.current = false; // 之后的轮询都静默

    if (showLoading) {
      setState('loading');
      setErrorMessage(null);
    }

    fetchDecisionItems(controller.signal, role)
      .then((result) => {
        setItems(result.items);
        setTotalCount(result.totalCount);
        setEmptyStateText(result.emptyStateText);
        setState(result.items.length === 0 ? 'empty' : 'ready');
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setItems([]);
        setTotalCount(0);
        setState('error');
        setErrorMessage(error instanceof Error ? error.message : '决策事项加载失败');
      });

    return () => controller.abort();
  }, [reloadToken, role]);

  useEffect(() => {
    const id = window.setInterval(() => {
      setReloadToken((v) => v + 1);
    }, POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => {
    setReloadToken((v) => v + 1);
  }, []);

  return useMemo(
    () => ({ items, totalCount, emptyStateText, state, errorMessage, reload }),
    [items, totalCount, emptyStateText, state, errorMessage, reload],
  );
}
