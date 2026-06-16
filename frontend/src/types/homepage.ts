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
