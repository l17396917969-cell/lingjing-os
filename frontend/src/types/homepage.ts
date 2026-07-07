export interface HomeAppItem {
  id: string;
  name: string;
  icon: string;
  color: string;
  description: string;
  badge?: number;
  externalUrl?: string;
  route?: string;
  disabled?: boolean;
}

export interface HomeAppCategory {
  id: string;
  title: string;
  description: string;
  apps: HomeAppItem[];
}

export type HomeFocusTabId = 'high_priority' | 'pending' | 'escalating';

export type HomeFocusEventPriority = 'P1' | 'P2' | 'P3' | 'P4';

export type HomeFocusEventStatus = 'pending' | 'processing' | 'escalating' | 'recovered' | 'closed';

export interface HomeFocusEventCardVM {
  eventId: string;
  title: string;
  priority: HomeFocusEventPriority;
  status: HomeFocusEventStatus;
  affectedText: string;
  updatedAtText: string;
  adviceText: string;
  actionText: string;
  appId?: string;
}

export interface HomeOverviewVM {
  totalEvents: number;
  highPriorityCount: number;
  pendingCount: number;
  affectedAppsCount: number;
  newIn24h: number;
  escalatedCount: number;
}

export interface HomeTrendPointVM {
  ts: string;
  value: number;
}

export interface HomeOverviewTrendVM {
  highPriorityCountTrend24h?: HomeTrendPointVM[];
  pendingCountTrend24h?: HomeTrendPointVM[];
  escalatedCountTrend24h?: HomeTrendPointVM[];
  totalEventsTrend24h?: HomeTrendPointVM[];
  note?: string;
}

export interface HomeFocusJudgementVM {
  type: string;
  title: string;
  content: string;
  priority?: number;
  evidence?: Record<string, unknown>;
}

export interface HomeRecommendationVM {
  id: string;
  title: string;
  domain?: string;
  type?: string;
  reason: string;
  statusText?: string;
  statusLevel?: string;
  relatedEventCount?: number;
  highPriorityCount?: number;
  pendingCount?: number;
  escalatingCount?: number;
  targetPath?: string;
}

export type HomeIntentKey =
  | 'focus_today'
  | 'handle_high_priority'
  | 'sort_pending_tasks'
  | 'confirm_required'
  | 'system_suggestions';

export interface HomeIntentResultCardVM {
  id: string;
  title: string;
  desc: string;
  tags?: string[];
  actionText?: string;
  actionUrl?: string;
}

export interface HomeIntentSuggestionCardVM {
  id: string;
  title: string;
  desc: string;
  actionText?: string;
  actionUrl?: string;
}

export interface HomeIntentActionVM {
  key: string;
  text: string;
  type?: 'primary' | 'secondary' | 'ghost';
  url?: string;
}

export interface HomeIntentExpandDataVM {
  intentType: HomeIntentKey;
  intentTitle: string;
  replyText: string;
  statusTags: string[];
  resultCards: HomeIntentResultCardVM[];
  suggestionCards: HomeIntentSuggestionCardVM[];
  actions: HomeIntentActionVM[];
}

// ── B1: 首页二期VM类型扩展 ──────────────────────────────────────────────────

export interface CardDescriptorVM {
  id: string;
  type: 'metric_big_number' | 'supplier_risk' | 'material_gap' | 'trend_indicators' | 'rejection_pattern' | 'pattern_candidates';
  data_key: string;
  title: string;
}

export interface DashboardProfileVM {
  role: string;
  cards: CardDescriptorVM[];
  briefing_template: string;
}

export interface SupplierRiskItemVM {
  supplier_id: string; supplier_name: string;
  on_time_rate: number; on_time_rate_prev: number;
  delta_pct: number; direction: 'up' | 'down' | 'flat';
  overdue_po_count: number; risk_flag: string;
  risk_level: 'high' | 'medium' | 'low';
}

export interface MaterialGapItemVM {
  part_name: string; in_stock: number; min_stock: number;
  gap_qty: number; severity: 'critical' | 'medium' | 'low';
  affected_mo_count: number; has_substitute: boolean;
}

export interface WeeklyDeltaItemVM {
  key: string; label: string; current: number;
  previous: number; delta: number; direction: 'up' | 'down' | 'flat';
}

export interface RejectionPatternVM {
  overall: { total: number; rejected: number; rate_pct: number; trend: string };
  top_rejected_parts: Array<{ part_name: string; rejected_count: number; total_count: number; primary_reason: string }>;
}

export interface PatternCandidateVM {
  proposal_id: string; pattern_code: string; title: string;
  description: string; applicable_route: string; sample_count: number;
}

export interface MessageVM {
  id: string; type: string; title: string; body: string;
  timestamp: string; source: string; read: boolean;
}

export const DataKey = {
  PENDING_DECISIONS: 'pending_decisions', PENDING_REVIEWS: 'pending_reviews',
  SUPPLIER_RISK: 'supplier_risk', MATERIAL_GAPS: 'material_gaps',
  WEEKLY_TREND: 'weekly_trend', REJECTION_PATTERN: 'rejection_pattern',
  PATTERN_CANDIDATES: 'pattern_candidates',
} as const;
export type DataKey = (typeof DataKey)[keyof typeof DataKey];
