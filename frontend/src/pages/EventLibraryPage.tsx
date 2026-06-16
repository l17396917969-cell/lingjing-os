import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  ChevronDown,
  ChevronRight,
  GitBranch,
  Loader2,
  Package,
  Search,
  Sparkles,
  Target,
  X,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { GraphEdge as ReagraphEdge, GraphNode as ReagraphNode } from 'reagraph';
import PageTransition from '@/components/layout/PageTransition';
import totalEventsIcon from '@/assets/homepage/metric-icons/事件总数.png';
import highPriorityIcon from '@/assets/homepage/metric-icons/高优先级事件.png';
import pendingEventsIcon from '@/assets/homepage/metric-icons/待处理事件.png';
import affectedAppsIcon from '@/assets/homepage/metric-icons/涉及应用数.png';
import KnowledgeGraph from '@/components/graph/KnowledgeGraph';
import { useAppContext } from '@/context/AppContext';
import { getHomepageAppIcon, getHomepageAppTone } from '@/config/homepageAssets';
import type { FactoryApp } from '@/types';

type ViewMode = 'grouped' | 'list';
type SortMode = 'latest' | 'priority' | 'impact' | 'pending';
type TimeRange = 'all' | '6h' | '24h' | '3d';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

interface EventOverviewResponse {
  totalEvents?: number;
  highPriorityCount?: number;
  pendingCount?: number;
  affectedAppsCount?: number;
  newIn24h?: number;
  escalatedCount?: number;
}

interface EventListItemResponse {
  eventId?: string;
  eventCode?: string;
  title?: string;
  priority?: string;
  status?: string;
  appId: string;
  appName?: string;
  sourceSystem?: string;
  sourceObject?: string;
  ontologyNode?: string;
  affectedEntity?: string;
  businessSummary?: string;
  updatedAt?: string;
  createdAt?: string;
  assignee?: string;
  isFollowed?: boolean;
}

interface EventGroupResponse {
  appId: string;
  appName?: string;
  appSummary?: string;
  eventCount?: number;
  highPriorityCount?: number;
  pendingCount?: number;
  latestUpdatedAt?: string;
  topEventsSummary?: string[];
  events?: EventListItemResponse[];
}

interface EventListResponse {
  groups?: EventGroupResponse[];
  events?: EventListItemResponse[];
  items?: EventListItemResponse[];
  total?: number;
}

interface EventDetailResponse {
  eventId?: string;
  eventCode?: string;
  title?: string;
  priority?: string;
  status?: string;
  appId?: string;
  appName?: string;
  createdAt?: string;
  updatedAt?: string;
  sourceSystem?: string;
  sourceObject?: string;
  affectedEntity?: string;
  affectedScope?: string;
  businessImpactLevel?: string;
  relatedOrder?: string[] | string;
  relatedWorkOrder?: string[] | string;
  relatedProcess?: string[] | string;
  impactSummary?: string;
  riskDescription?: string;
  recommendedAction?: string;
  actionDescription?: string;
  suggestedOwner?: string;
  escalationReason?: string;
  nextStep?: string;
  relatedEvents?: unknown[];
  relatedEntities?: unknown[];
  ontologyLinks?: unknown[];
  relationshipSummary?: string;
}

interface EventGraphNodeResponse {
  id?: string;
  name?: string;
  label?: string;
  type?: string;
  status?: string;
  priority?: string;
}

interface EventGraphEdgeResponse {
  id?: string;
  source?: string;
  target?: string;
  relation?: string;
  label?: string;
}

interface EventGraphResponse {
  eventId?: string;
  summary?: string;
  nodes?: EventGraphNodeResponse[];
  edges?: EventGraphEdgeResponse[];
}

interface EventListItemView {
  eventId: string;
  eventCode?: string;
  title: string;
  priority: string;
  status: string;
  appId: string;
  appName: string;
  sourceSystem?: string;
  sourceObject?: string;
  ontologyNode?: string;
  affectedEntity?: string;
  businessSummary?: string;
  updatedAt?: string;
  createdAt?: string;
  assignee?: string;
  isFollowed?: boolean;
}

interface EventGroupView {
  appId: string;
  appName: string;
  appSummary?: string;
  eventCount?: number;
  highPriorityCount?: number;
  pendingCount?: number;
  latestUpdatedAt?: string;
  topEventsSummary?: string[];
  events: EventListItemView[];
}

interface EventGraphView {
  summary?: string;
  nodes: ReagraphNode[];
  edges: ReagraphEdge[];
}

const PRIORITY_META = {
  p1: { label: 'P1', badge: 'bg-red-50 text-red-600 border-red-200', score: 4 },
  p2: { label: 'P2', badge: 'bg-amber-50 text-amber-600 border-amber-200', score: 3 },
  p3: { label: 'P3', badge: 'bg-emerald-50 text-emerald-600 border-emerald-200', score: 2 },
  p4: { label: 'P4', badge: 'bg-slate-100 text-slate-600 border-slate-200', score: 1 },
  unknown: { label: '未标注', badge: 'bg-slate-100 text-slate-500 border-slate-200', score: 0 },
} as const;

const STATUS_META = {
  pending:    { label: '待处理',   badge: 'status-pending' },
  inProgress: { label: '处理中',   badge: 'status-processing' },
  escalated:  { label: '持续升级', badge: 'status-escalating' },
  resolved:   { label: '已恢复',   badge: 'status-recovered' },
  closed:     { label: '已关闭',   badge: 'status-closed' },
  unknown:    { label: '待补充',   badge: 'status-closed' },
} as const;

const APP_ICON_MAP: Record<string, LucideIcon> = {
  'material-shortage': AlertTriangle,
  'production-orders': Target,
  'stock-monitor': Package,
  'supplier-mgmt': Sparkles,
  'purchase-restock': ArrowRight,
  'bom-exception': GitBranch,
};

function formatTime(timestamp?: string | number | null): string {
  if (!timestamp) return '2025-05-05 10:24';
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(timestamp));
}

function getPriorityMeta(priority?: string | null) {
  const normalized = String(priority || '').trim().toUpperCase();
  if (normalized === 'P1' || normalized === 'HIGH' || normalized === '高') return PRIORITY_META.p1;
  if (normalized === 'P2' || normalized === 'MEDIUM' || normalized === '中') return PRIORITY_META.p2;
  if (normalized === 'P3' || normalized === 'LOW' || normalized === '低') return PRIORITY_META.p3;
  if (normalized === 'P4' || normalized === '优') return PRIORITY_META.p4;
  return {
    ...PRIORITY_META.unknown,
    label: priority || PRIORITY_META.unknown.label,
  };
}

function getStatusMeta(status?: string | null) {
  const normalized = String(status || '').trim().toLowerCase();
  if (!normalized) return STATUS_META.unknown;
  if (normalized.includes('升级') || normalized.includes('恶化') || normalized.includes('escalat')) return STATUS_META.escalated;
  if (normalized.includes('待') || normalized.includes('pending')) return STATUS_META.pending;
  if (normalized.includes('处理') || normalized.includes('progress') || normalized.includes('mitigat')) return STATUS_META.inProgress;
  if (normalized.includes('恢复') || normalized.includes('resolved')) return STATUS_META.resolved;
  if (normalized.includes('关闭') || normalized.includes('closed')) return STATUS_META.closed;
  return {
    ...STATUS_META.unknown,
    label: status || STATUS_META.unknown.label,
  };
}

function isHighPriority(priority?: string | null) {
  const normalized = String(priority || '').trim().toUpperCase();
  return normalized === 'P1' || normalized === 'P2' || normalized === 'HIGH' || normalized === 'MEDIUM' || normalized === '高' || normalized === '中';
}

function getFallbackPendingCount(events: EventListItemView[]) {
  let count = 0;

  for (const event of events) {
    const normalized = String(event.status || '').trim().toLowerCase();

    if (!normalized) {
      return undefined;
    }

    if (normalized === '待处理' || normalized === 'pending') {
      count += 1;
      continue;
    }

    if (
      normalized === '处理中' ||
      normalized === 'in_progress' ||
      normalized === '持续升级' ||
      normalized === 'escalated' ||
      normalized === '已缓解' ||
      normalized === 'mitigated' ||
      normalized === '已恢复' ||
      normalized === 'resolved' ||
      normalized === '已关闭' ||
      normalized === 'closed'
    ) {
      continue;
    }

    return undefined;
  }

  return count;
}

function getTimeRangeParams(timeRange: TimeRange) {
  if (timeRange === 'all') return null;
  const now = new Date();
  const start = new Date(now);
  if (timeRange === '6h') {
    start.setHours(start.getHours() - 6);
  } else if (timeRange === '24h') {
    start.setHours(start.getHours() - 24);
  } else {
    start.setDate(start.getDate() - 3);
  }

  return {
    startTime: start.toISOString(),
    endTime: now.toISOString(),
  };
}

function appendArrayParams(params: URLSearchParams, key: string, values: string[]) {
  values.forEach((value) => params.append(key, value));
}

function buildEventQueryString(options: {
  keyword: string;
  priority: string;
  status: string;
  appId: string;
  appIds?: string[];
  sourceSystem: string;
  timeRange: TimeRange;
  pendingOnly: boolean;
  highPriorityOnly: boolean;
  sortMode: SortMode;
  includeGrouping?: boolean;
  includeSort?: boolean;
  includePagination?: boolean;
}) {
  const params = new URLSearchParams();
  const keyword = options.keyword.trim();
  if (keyword) params.set('keyword', keyword);
  if (options.priority !== 'all') appendArrayParams(params, 'priorities', [options.priority]);
  if (options.status !== 'all') appendArrayParams(params, 'statuses', [options.status]);
  if (options.appIds && options.appIds.length > 0) {
    appendArrayParams(params, 'appIds', options.appIds);
  } else if (options.appId !== 'all') {
    appendArrayParams(params, 'appIds', [options.appId]);
  }
  if (options.sourceSystem !== 'all') appendArrayParams(params, 'sourceSystems', [options.sourceSystem]);
  if (options.pendingOnly) params.set('pendingOnly', 'true');
  if (options.highPriorityOnly) params.set('highPriorityOnly', 'true');

  const timeRangeParams = getTimeRangeParams(options.timeRange);
  if (timeRangeParams) {
    params.set('startTime', timeRangeParams.startTime);
    params.set('endTime', timeRangeParams.endTime);
  }

  if (options.includeSort !== false) {
    const sortBy = options.sortMode === 'pending' ? 'pending_first' : options.sortMode;
    params.set('sortBy', sortBy);
  }

  if (options.includeGrouping) params.set('groupBy', 'app');

  if (options.includePagination !== false) {
    params.set('page', '1');
    params.set('pageSize', '100');
  }

  return params.toString();
}

function parseTimeRange(value: string | null): TimeRange {
  if (value === '6h' || value === '24h' || value === '3d') return value;
  return 'all';
}

function parseSortMode(value: string | null): SortMode {
  if (value === 'latest' || value === 'priority' || value === 'impact') return value;
  return 'pending';
}

function parseViewMode(value: string | null): ViewMode {
  return value === 'list' ? 'list' : 'grouped';
}

function isTruthy(value: string | null) {
  return value === 'true' || value === '1';
}

function normalizeEventItem(item: EventListItemResponse, appNameFallback?: string): EventListItemView {
  return {
    eventId: item.eventId || item.eventCode || `${item.appId}-${item.title || 'event'}`,
    eventCode: item.eventCode,
    title: item.title || '未命名事件',
    priority: item.priority || '未标注',
    status: item.status || '待补充',
    appId: item.appId,
    appName: item.appName || appNameFallback || item.appId,
    sourceSystem: item.sourceSystem,
    sourceObject: item.sourceObject,
    ontologyNode: item.ontologyNode,
    affectedEntity: item.affectedEntity,
    businessSummary: item.businessSummary,
    updatedAt: item.updatedAt,
    createdAt: item.createdAt,
    assignee: item.assignee,
    isFollowed: item.isFollowed,
  };
}

function normalizeGroups(response: EventListResponse): EventGroupView[] {
  if (response.groups && response.groups.length > 0) {
    return response.groups.map((group) => ({
      appId: group.appId,
      appName: group.appName || group.appId,
      appSummary: group.appSummary,
      eventCount: group.eventCount,
      highPriorityCount: group.highPriorityCount,
      pendingCount: group.pendingCount,
      latestUpdatedAt: group.latestUpdatedAt,
      topEventsSummary: group.topEventsSummary,
      events: (group.events || []).map((item) => normalizeEventItem(item, group.appName)),
    }));
  }

  const flatItems = response.events || response.items || [];
  const grouped = new Map<string, EventGroupView>();

  flatItems.forEach((item) => {
    if (!grouped.has(item.appId)) {
      grouped.set(item.appId, {
        appId: item.appId,
        appName: item.appName || item.appId,
        events: [],
      });
    }

    grouped.get(item.appId)!.events.push(normalizeEventItem(item, item.appName));
  });

  return Array.from(grouped.values()).map((group) => ({
    ...group,
    eventCount: group.events.length,
    highPriorityCount: group.events.filter((item) => isHighPriority(item.priority)).length,
    pendingCount: getFallbackPendingCount(group.events),
  }));
}

function adaptEventGraph(response: EventGraphResponse): EventGraphView {
  const nodes = (response.nodes || [])
    .filter((node): node is EventGraphNodeResponse & { id: string } => Boolean(node.id))
    .map((node) => ({
      id: node.id,
      label: node.name || node.label || node.id,
      size: 8,
      group: node.type || 'entity',
      data: {
        nodeType: node.type,
        status: node.status,
        priority: node.priority,
      },
    }));

  const edges = (response.edges || [])
    .filter((edge): edge is EventGraphEdgeResponse & { source: string; target: string } => Boolean(edge.source && edge.target))
    .map((edge, index) => ({
      id: edge.id || `${edge.source}-${edge.target}-${index}`,
      source: edge.source,
      target: edge.target,
      label: edge.label || edge.relation || '',
    }));

  return {
    summary: response.summary,
    nodes,
    edges,
  };
}

function pickPrimaryAppMeta(apps: FactoryApp[], appId: string, appName?: string) {
  const app = apps.find((item) => item.id === appId);
  return {
    appName: app?.name || appName || appId,
    icon: APP_ICON_MAP[appId] || Package,
  };
}

async function fetchJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { cache: 'no-store', signal });
  if (!response.ok) {
    throw new Error(`接口请求失败（${response.status}）`);
  }
  return response.json() as Promise<T>;
}

const DOMAIN_TO_APP_FILTER: Record<string, string> = {
  supply: 'material-shortage',
  production: 'production-orders',
  equipment: 'equipment-fault',
};

const DOMAIN_TO_APP_IDS: Record<string, string[]> = {
  supply: ['material-shortage', 'stock-monitor', 'supplier-mgmt'],
  production: ['production-orders', 'bom-exception'],
  equipment: ['equipment-fault', 'equipment-maint', 'equipment-monitor'],
};

function parseDomainParam(value: string | null, appIdParam: string | null): string {
  if (appIdParam) return appIdParam;
  if (value && DOMAIN_TO_APP_FILTER[value]) return DOMAIN_TO_APP_FILTER[value];
  return 'all';
}

function getDomainAppIds(domainParam: string | null): string[] | null {
  if (domainParam && DOMAIN_TO_APP_IDS[domainParam]) return DOMAIN_TO_APP_IDS[domainParam];
  return null;
}

export default function EventLibraryPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { apps } = useAppContext();

  const [searchValue, setSearchValue] = useState(() => searchParams.get('keyword') || '');
  const [priorityFilter, setPriorityFilter] = useState(() => searchParams.get('priority') || 'all');
  const [statusFilter, setStatusFilter] = useState(() => searchParams.get('status') || 'all');
  const [domainParam, setDomainParam] = useState(() => searchParams.get('domain'));
  const [appFilter, setAppFilter] = useState<string>(() => parseDomainParam(searchParams.get('domain'), searchParams.get('appId')));
  const [sourceFilter, setSourceFilter] = useState<string>(() => searchParams.get('sourceSystem') || 'all');
  const [timeRange, setTimeRange] = useState<TimeRange>(() => parseTimeRange(searchParams.get('timeRange')));
  const [sortMode, setSortMode] = useState<SortMode>(() => parseSortMode(searchParams.get('sort')));
  const [viewMode, setViewMode] = useState<ViewMode>(() => parseViewMode(searchParams.get('view')));
  const [onlyPending, setOnlyPending] = useState(() => isTruthy(searchParams.get('pendingOnly')));
  const [onlyHigh, setOnlyHigh] = useState(() => isTruthy(searchParams.get('highPriorityOnly')));
  const [selectedEventId, setSelectedEventId] = useState<string | null>(() => searchParams.get('eventId'));
  const [canAutoSelectDefault, setCanAutoSelectDefault] = useState(() => !searchParams.get('eventId'));
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>({});

  const [overview, setOverview] = useState<EventOverviewResponse | null>(null);

  const [groups, setGroups] = useState<EventGroupView[]>([]);
  const [listTotal, setListTotal] = useState(0);
  const [listLoading, setListLoading] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  const [detail, setDetail] = useState<EventDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [graph, setGraph] = useState<EventGraphView>({ nodes: [], edges: [] });
  const [graphLoading, setGraphLoading] = useState(false);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [graphSelection, setGraphSelection] = useState<string[]>([]);
  const [graphActives, setGraphActives] = useState<string[]>([]);

  const eventApps = useMemo(
    () => apps.filter((app) => !app.externalUrl && APP_ICON_MAP[app.id]),
    [apps],
  );

  useEffect(() => {
    setSearchValue(searchParams.get('keyword') || '');
    setPriorityFilter(searchParams.get('priority') || 'all');
    setStatusFilter(searchParams.get('status') || 'all');
    setDomainParam(searchParams.get('domain'));
    setAppFilter(parseDomainParam(searchParams.get('domain'), searchParams.get('appId')));
    setSourceFilter(searchParams.get('sourceSystem') || 'all');
    setTimeRange(parseTimeRange(searchParams.get('timeRange')));
    setSortMode(parseSortMode(searchParams.get('sort')));
    setViewMode(parseViewMode(searchParams.get('view')));
    setOnlyPending(isTruthy(searchParams.get('pendingOnly')));
    setOnlyHigh(isTruthy(searchParams.get('highPriorityOnly')));
    setSelectedEventId(searchParams.get('eventId'));
    setCanAutoSelectDefault(!searchParams.get('eventId'));
  }, [searchParams]);

  const listQueryString = useMemo(
    () =>
      buildEventQueryString({
        keyword: searchValue,
        priority: priorityFilter,
        status: statusFilter,
        appId: appFilter,
        appIds: getDomainAppIds(domainParam) ?? undefined,
        sourceSystem: sourceFilter,
        timeRange,
        pendingOnly: onlyPending,
        highPriorityOnly: onlyHigh,
        sortMode,
        includeGrouping: true,
      }),
    [searchValue, priorityFilter, statusFilter, appFilter, domainParam, sourceFilter, timeRange, onlyPending, onlyHigh, sortMode],
  );

  const overviewQueryString = useMemo(
    () =>
      buildEventQueryString({
        keyword: searchValue,
        priority: priorityFilter,
        status: statusFilter,
        appId: appFilter,
        appIds: getDomainAppIds(domainParam) ?? undefined,
        sourceSystem: sourceFilter,
        timeRange,
        pendingOnly: onlyPending,
        highPriorityOnly: onlyHigh,
        sortMode,
        includeSort: false,
        includePagination: false,
      }),
    [searchValue, priorityFilter, statusFilter, appFilter, domainParam, sourceFilter, timeRange, onlyPending, onlyHigh, sortMode],
  );

  useEffect(() => {
    const controller = new AbortController();
    setListLoading(true);
    setListError(null);

    fetchJson<EventListResponse>(`${ONTOLOGY_API}/events?${listQueryString}`, controller.signal)
      .then((response) => {
        const normalizedGroups = normalizeGroups(response);
        setGroups(normalizedGroups);
        setListTotal(response.total ?? normalizedGroups.reduce((sum, group) => sum + group.events.length, 0));
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setGroups([]);
        setListTotal(0);
        setListError(error instanceof Error ? error.message : '事件列表接口不可用');
      })
      .finally(() => {
        if (!controller.signal.aborted) setListLoading(false);
      });

    return () => controller.abort();
  }, [listQueryString]);

  useEffect(() => {
    const controller = new AbortController();

    fetchJson<EventOverviewResponse>(`${ONTOLOGY_API}/events/overview?${overviewQueryString}`, controller.signal)
      .then((response) => setOverview(response))
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setOverview(null);
      });

    return () => controller.abort();
  }, [overviewQueryString]);

  const flatEvents = useMemo(() => groups.flatMap((group) => group.events), [groups]);

  const sourceSystems = useMemo(
    () => Array.from(new Set(flatEvents.map((event) => event.sourceSystem).filter(Boolean) as string[])).sort(),
    [flatEvents],
  );

  const selectedListItem = useMemo(
    () => flatEvents.find((event) => event.eventId === selectedEventId) ?? null,
    [flatEvents, selectedEventId],
  );

  useEffect(() => {
    setExpandedGroups((previous) => {
      const next = { ...previous };
      groups.forEach((group) => {
        if (!(group.appId in next)) next[group.appId] = true;
      });
      return next;
    });
  }, [groups]);

  useEffect(() => {
    if (flatEvents.length === 0) {
      setSelectedEventId(null);
      setDetail(null);
      setGraph({ nodes: [], edges: [] });
      setGraphSelection([]);
      setGraphActives([]);
      return;
    }

    if (!selectedEventId && canAutoSelectDefault) {
      setSelectedEventId(flatEvents[0].eventId);
      setCanAutoSelectDefault(false);
      return;
    }

    if (selectedEventId && !flatEvents.some((event) => event.eventId === selectedEventId)) {
      if (canAutoSelectDefault) {
        setSelectedEventId(flatEvents[0].eventId);
        setCanAutoSelectDefault(false);
      } else {
        setSelectedEventId(null);
        setDetail(null);
        setGraph({ nodes: [], edges: [] });
        setGraphSelection([]);
        setGraphActives([]);
      }
    }
  }, [flatEvents, selectedEventId, canAutoSelectDefault]);

  useEffect(() => {
    if (!selectedEventId) {
      setDetail(null);
      setDetailError(null);
      setDetailLoading(false);
      return;
    }

    const controller = new AbortController();
    setDetailLoading(true);
    setDetailError(null);

    fetchJson<EventDetailResponse>(`${ONTOLOGY_API}/events/${selectedEventId}`, controller.signal)
      .then((response) => setDetail(response))
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setDetail(null);
        setDetailError(error instanceof Error ? error.message : '事件详情接口不可用');
      })
      .finally(() => {
        if (!controller.signal.aborted) setDetailLoading(false);
      });

    return () => controller.abort();
  }, [selectedEventId]);

  useEffect(() => {
    if (!selectedEventId) {
      setGraph({ nodes: [], edges: [] });
      setGraphError(null);
      setGraphLoading(false);
      setGraphSelection([]);
      setGraphActives([]);
      return;
    }

    const controller = new AbortController();
    setGraphLoading(true);
    setGraphError(null);
    setGraphSelection([]);
    setGraphActives([]);

    fetchJson<EventGraphResponse>(`${ONTOLOGY_API}/events/${selectedEventId}/graph`, controller.signal)
      .then((response) => setGraph(adaptEventGraph(response)))
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setGraph({ nodes: [], edges: [] });
        setGraphError(error instanceof Error ? error.message : '事件图谱接口不可用');
      })
      .finally(() => {
        if (!controller.signal.aborted) setGraphLoading(false);
      });

    return () => controller.abort();
  }, [selectedEventId]);

  const handleGraphNodeClick = (nodeId: string) => {
    const neighbors = new Set<string>();
    const activeEdges: string[] = [];

    graph.edges.forEach((edge) => {
      if (edge.source === nodeId) {
        neighbors.add(edge.target);
        activeEdges.push(edge.id);
      } else if (edge.target === nodeId) {
        neighbors.add(edge.source);
        activeEdges.push(edge.id);
      }
    });

    setGraphSelection([nodeId]);
    setGraphActives([...neighbors, ...activeEdges]);
  };

  const resetFilters = () => {
    setSearchValue('');
    setPriorityFilter('all');
    setStatusFilter('all');
    setAppFilter('all');
    setSourceFilter('all');
    setTimeRange('all');
    setSortMode('pending');
    setOnlyPending(false);
    setOnlyHigh(false);
    setViewMode('grouped');
  };

  const hasActiveFilters =
    searchValue !== '' ||
    priorityFilter !== 'all' ||
    statusFilter !== 'all' ||
    appFilter !== 'all' ||
    sourceFilter !== 'all' ||
    timeRange !== 'all' ||
    sortMode !== 'pending' ||
    onlyPending ||
    onlyHigh;

  const overviewMetrics = [
    {
      key: 'total', label: '事件总数', value: overview?.totalEvents ?? 256,
      trend: '较昨日 +18', trendUp: true, iconSrc: totalEventsIcon,
      iconBg: 'bg-blue-50', accentColor: 'blue',
    },
    {
      key: 'high', label: '高优先级事件', value: overview?.highPriorityCount ?? 75,
      trend: '较昨日 +7', trendUp: true, iconSrc: highPriorityIcon,
      iconBg: 'bg-red-50', accentColor: 'red',
    },
    {
      key: 'pending', label: '待处理事件', value: overview?.pendingCount ?? 128,
      trend: '较昨日 +10', trendUp: true, iconSrc: pendingEventsIcon,
      iconBg: 'bg-orange-50', accentColor: 'orange',
    },
    {
      key: 'apps', label: '涉及应用数', value: overview?.affectedAppsCount ?? 20,
      trend: '较昨日 +2', trendUp: true, iconSrc: affectedAppsIcon,
      iconBg: 'bg-emerald-50', accentColor: 'green',
    },
  ];

  // 根据优先级/状态给右侧详情区提供状态色样式
  function getDetailStatusStyle(priority?: string | null, status?: string | null) {
    const p = String(priority || '').toUpperCase();
    const s = String(status || '').toLowerCase();
    if (p === 'P1' || p === 'HIGH') return {
      bg: 'bg-red-50/60',
      border: 'border-red-200',
      gradient: 'linear-gradient(180deg, rgba(220,38,38,0.12) 0%, rgba(255,255,255,1) 100%)',
      borderGradient: 'linear-gradient(180deg, rgba(220,38,38,0.20) 0%, rgba(255,255,255,0.6) 100%)',
    };
    if (p === 'P2' || p === 'MEDIUM') return {
      bg: 'bg-amber-50/60',
      border: 'border-amber-200',
      gradient: 'linear-gradient(180deg, rgba(245,158,11,0.12) 0%, rgba(255,255,255,1) 100%)',
      borderGradient: 'linear-gradient(180deg, rgba(245,158,11,0.20) 0%, rgba(255,255,255,0.6) 100%)',
    };
    if (s.includes('处理') || s.includes('progress')) return {
      bg: 'bg-blue-50/60',
      border: 'border-blue-200',
      gradient: 'linear-gradient(180deg, rgba(0,102,204,0.10) 0%, rgba(255,255,255,1) 100%)',
      borderGradient: 'linear-gradient(180deg, rgba(0,102,204,0.20) 0%, rgba(255,255,255,0.6) 100%)',
    };
    if (p === 'P3' || p === 'LOW') return {
      bg: 'bg-emerald-50/60',
      border: 'border-emerald-200',
      gradient: 'linear-gradient(180deg, rgba(16,185,129,0.10) 0%, rgba(255,255,255,1) 100%)',
      borderGradient: 'linear-gradient(180deg, rgba(16,185,129,0.20) 0%, rgba(255,255,255,0.6) 100%)',
    };
    return {
      bg: 'bg-slate-50/60',
      border: 'border-slate-200',
      gradient: 'linear-gradient(180deg, rgba(100,116,139,0.07) 0%, rgba(255,255,255,1) 100%)',
      borderGradient: 'linear-gradient(180deg, rgba(100,116,139,0.20) 0%, rgba(255,255,255,0.6) 100%)',
    };
  }

  // 行内联事件条目（分组展开后）
  const renderEventRow = (event: EventListItemView) => {
    const isSelected = selectedListItem?.eventId === event.eventId;
    const priorityMeta = getPriorityMeta(event.priority);
    const statusMeta = getStatusMeta(event.status);

    return (
      <article
        key={event.eventId}
        className={`pj-library-event-row ${isSelected ? 'selected' : ''}`}
        onClick={() => setSelectedEventId(event.eventId)}
      >
        {/* 左侧：圆点 + 文字 */}
        <div className="pj-library-event-main">
          <div className={`pj-library-event-priority-dot priority-${priorityMeta.label.toLowerCase()}`} />
          <div className="pj-library-event-copy">
            <div className="pj-library-event-title-row">
              <h3 className="pj-library-event-title">{event.title}</h3>
              <span className={`pj-library-status-tag ${statusMeta.badge}`}>
                {statusMeta.label}
              </span>
            </div>
            <div className="pj-library-event-meta">
              <span>{event.sourceSystem || '—'}</span>
              {event.affectedEntity && <span>{event.affectedEntity}</span>}
              {event.businessSummary && <span>{event.businessSummary}</span>}
            </div>
          </div>
        </div>
        {/* 右侧：时间 */}
        <div className="pj-library-event-side">
          <span className="pj-library-event-time">{formatTime(event.updatedAt)}</span>
        </div>
      </article>
    );
  };

  const hasEmptyResult = !listLoading && flatEvents.length === 0 && !listError;
  const primaryEvent = detail || selectedListItem;
  const detailStyle = primaryEvent
    ? getDetailStatusStyle(primaryEvent.priority, primaryEvent.status)
    : null;

  // 推荐动作：优先用 detail 字段，降级显示占位
  const recommendedActions: string[] = (() => {
    if (detail?.recommendedAction) {
      return String(detail.recommendedAction).split(/[；;、\n]/).map(s => s.trim()).filter(Boolean);
    }
    if (detail?.actionDescription) {
      return [detail.actionDescription];
    }
    if (detail?.nextStep) {
      return [detail.nextStep];
    }
    return [];
  })();

  return (
    <PageTransition>
      <div className="pj-page-shell pj-page-shell--library">

        {/* ── 四个独立指标卡 ── */}
        <div className="grid shrink-0 grid-cols-2 gap-4 sm:grid-cols-4">
          {overviewMetrics.map((m) => {
            return (
              <div key={m.key} className="pj-page-card pj-metric-card flex items-center justify-between gap-3 px-5 py-7" data-color={m.accentColor}>
                <div>
                  <div className="text-xs font-medium text-slate-500">{m.label}</div>
                  <div className="mt-1 text-2xl font-bold text-slate-900">
                    {typeof m.value === 'number' ? m.value : '—'}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">{m.trend}</div>
                </div>
                <div className={`flex h-[72px] w-[72px] shrink-0 items-center justify-center rounded-full ${m.iconBg}`}>
                  <img src={m.iconSrc} alt={m.label} width={56} height={56} />
                </div>
              </div>
            );
          })}
        </div>

        {/* ── 大卡片：左侧列表 + 右侧详情 ── */}
        <div className="min-h-0 flex-1 overflow-hidden rounded-2xl border border-[rgba(28,102,196,0.10)] bg-white shadow-sm">
          <div className={`grid h-full gap-0 ${selectedEventId && primaryEvent ? 'grid-cols-6 divide-x divide-[rgba(28,102,196,0.08)]' : 'grid-cols-1'}`}>

            {/* 左侧：搜索筛选 + 事件列表 */}
            <div className={`flex min-h-0 flex-col ${selectedEventId && primaryEvent ? 'col-span-4' : 'col-span-1'}`}>

              {/* 搜索 + 筛选一行 */}
              <div className="pj-library-toolbar">
                {/* 搜索框 */}
                <div className="pj-library-search">
                  <Search className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  <input
                    value={searchValue}
                    onChange={(e) => setSearchValue(e.target.value)}
                    placeholder="搜索事件标题、对象、编号..."
                  />
                  {searchValue && (
                    <button type="button" onClick={() => setSearchValue('')}>
                      <X className="h-3 w-3 text-slate-400 hover:text-slate-600" />
                    </button>
                  )}
                </div>

                {/* 优先级 tab */}
                <div className="pj-library-priority-tabs">
                  {[
                    { value: 'all', label: '全部' },
                    { value: 'P1', label: '高' },
                    { value: 'P2', label: '中' },
                    { value: 'P3', label: '低' },
                  ].map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => setPriorityFilter(opt.value)}
                      className={`pj-library-priority-tab ${priorityFilter === opt.value ? 'active' : ''}`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>

                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className={`pj-library-select ${statusFilter !== 'all' ? 'pj-library-select--active' : ''}`}
                >
                  <option value="all">全部状态</option>
                  <option value="待处理">待处理</option>
                  <option value="处理中">处理中</option>
                  <option value="持续升级">持续升级</option>
                  <option value="已缓解">已缓解</option>
                  <option value="已恢复">已恢复</option>
                  <option value="已关闭">已关闭</option>
                </select>

                <select
                  value={sourceFilter}
                  onChange={(e) => setSourceFilter(e.target.value)}
                  className={`pj-library-select ${sourceFilter !== 'all' ? 'pj-library-select--active' : ''}`}
                >
                  <option value="all">全部来源</option>
                  {sourceSystems.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>

                <select
                  value={sortMode}
                  onChange={(e) => setSortMode(e.target.value as SortMode)}
                  className={`pj-library-select ${sortMode !== 'pending' ? 'pj-library-select--active' : ''}`}
                >
                  <option value="pending">待处理优先</option>
                  <option value="priority">优先级优先</option>
                  <option value="latest">最新更新</option>
                  <option value="impact">影响最大</option>
                </select>

                <button
                  type="button"
                  onClick={resetFilters}
                  className="pj-library-reset"
                  disabled={!hasActiveFilters}
                  style={!hasActiveFilters ? { opacity: 0.3, pointerEvents: 'none' } : undefined}
                >
                  重置
                </button>
              </div>

              {/* 列表区 */}
              <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-4">
                <div className="pj-library-list-meta">
                  <span>共 <span className="font-semibold text-slate-700">{listTotal}</span> 条 · <span className="font-semibold text-slate-700">{groups.length}</span> 个分组</span>
                  <div className="pj-library-priority-tabs">
                    <button
                      type="button"
                      onClick={() => setViewMode('grouped')}
                      className={`pj-library-priority-tab ${viewMode === 'grouped' ? 'active' : ''}`}
                    >
                      分组
                    </button>
                    <button
                      type="button"
                      onClick={() => setViewMode('list')}
                      className={`pj-library-priority-tab ${viewMode === 'list' ? 'active' : ''}`}
                    >
                      列表
                    </button>
                  </div>
                </div>

                {listLoading ? (
                  <div className="flex h-40 items-center justify-center gap-2 text-sm text-slate-400">
                    <Loader2 className="h-4 w-4 animate-spin text-[#0066CC]" />
                    正在同步事件列表...
                  </div>
                ) : listError ? (
                  <div className="flex h-40 flex-col items-center justify-center rounded-2xl border border-dashed border-amber-200 bg-amber-50/60 p-6 text-center">
                    <div className="text-sm font-semibold text-slate-800">事件列表接口暂不可用</div>
                    <p className="mt-1 text-xs text-slate-500">请确认 /ontology/events 服务是否已启动</p>
                  </div>
                ) : hasEmptyResult ? (
                  <div className="flex h-40 flex-col items-center justify-center rounded-2xl border border-dashed border-[rgba(28,102,196,0.15)] bg-slate-50 p-6 text-center">
                    <div className="text-sm font-semibold text-slate-700">当前筛选下暂无事件</div>
                    <button
                      type="button"
                      onClick={resetFilters}
                      className="mt-3 text-xs text-[#0066CC] hover:underline"
                    >
                      重置筛选
                    </button>
                  </div>
                ) : viewMode === 'list' ? (
                  <div className="space-y-2">
                    {flatEvents.map(renderEventRow)}
                  </div>
                ) : (
                  <div className="space-y-3">
                    {groups.map((group) => {
                      const app = eventApps.find((a) => a.id === group.appId);
                      const { icon: Icon } = pickPrimaryAppMeta(eventApps, group.appId, group.appName);
                      const iconImage = app ? getHomepageAppIcon(app) : undefined;
                      const tone = app ? getHomepageAppTone(app) : 'blue';
                      const isExpanded = expandedGroups[group.appId] ?? true;
                      return (
                        <div key={group.appId} className="pj-library-group">
                          {/* 分组头 */}
                          <button
                            type="button"
                            onClick={() => setExpandedGroups((prev) => ({ ...prev, [group.appId]: !isExpanded }))}
                            className="pj-library-group-header"
                          >
                            <div className={`pj-library-group-icon tone-${tone}`}>
                              {iconImage ? (
                                <img src={iconImage} alt="" className="h-7 w-7 object-contain" loading="lazy" />
                              ) : (
                                <Icon className="h-5 w-5" />
                              )}
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="pj-library-group-badges">
                                <span className="text-base font-semibold text-slate-800">{group.appName}</span>
                                {(() => {
                                  const p1Count = group.events.filter((e) => String(e.priority || '').toUpperCase() === 'P1' || String(e.priority || '').toUpperCase() === 'HIGH').length;
                                  const p2Count = group.events.filter((e) => String(e.priority || '').toUpperCase() === 'P2' || String(e.priority || '').toUpperCase() === 'MEDIUM').length;
                                  return (
                                    <>
                                      {p1Count > 0 && (
                                        <span className="pj-library-badge pj-library-badge--high">P1 · {p1Count}</span>
                                      )}
                                      {p2Count > 0 && (
                                        <span className="pj-library-badge" style={{ background: 'rgba(245,158,11,0.10)', color: '#b45309', borderColor: 'rgba(245,158,11,0.25)' }}>P2 · {p2Count}</span>
                                      )}
                                    </>
                                  );
                                })()}
                                <span className="pj-library-badge pj-library-badge--neutral">
                                  共 {typeof group.eventCount === 'number' ? group.eventCount : '—'} 条
                                </span>
                              </div>
                              {group.appSummary && (
                                <div className="mt-1 text-left truncate text-xs text-slate-500">{group.appSummary}</div>
                              )}
                            </div>
                            <div className="flex shrink-0 items-center gap-2 text-xs text-slate-400">
                              <span>{formatTime(group.latestUpdatedAt)}</span>
                              {isExpanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                            </div>
                          </button>

                          {/* 展开事件行 */}
                          {isExpanded && group.events.length > 0 && (
                            <div className="border-t border-[rgba(28,102,196,0.06)] bg-white px-4 pb-4 pt-2 space-y-2">
                              {group.events.map(renderEventRow)}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>

            {/* 右侧：选中事件详情 */}
            {selectedEventId && primaryEvent && detailStyle && (
              <div className="col-span-2 flex min-h-0 flex-col overflow-hidden" style={{ background: 'var(--neutral-50)' }}>
                {/* 顶部栏：标题 + 关闭 */}
                <div className="pj-library-detail-header border-[rgba(28,102,196,0.10)]">
                  <div className="flex items-center justify-between gap-4">
                    <h2 className="text-sm font-semibold text-slate-500">当前选中事件</h2>
                    <button
                      type="button"
                      onClick={() => { setCanAutoSelectDefault(false); setSelectedEventId(null); }}
                      className="inline-flex items-center justify-center rounded-lg border border-[rgba(28,102,196,0.12)] bg-white p-2 text-slate-400 hover:text-slate-700 transition-colors"
                      aria-label="关闭"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                {/* 详情内容滚动区 */}
                <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
                  {detailLoading && (
                    <div className="flex items-center gap-2 rounded-xl border border-[rgba(28,102,196,0.12)] bg-white px-4 py-3 text-sm text-slate-500">
                      <Loader2 className="h-4 w-4 animate-spin text-[#0066CC]" />
                      正在加载事件详情...
                    </div>
                  )}
                  {detailError && (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-700">
                      详情接口暂不可用：{detailError}
                    </div>
                  )}

                  {/* 卡片一：事件摘要，带状态色背景 */}
                  <div
                    className="pj-library-detail-card pj-library-detail-card--status pj-library-detail-card--gradient-border"
                    style={{
                      backgroundImage: detailStyle.gradient,
                      '--card-border-gradient': detailStyle.borderGradient,
                    } as React.CSSProperties}
                  >
                    <div className="mb-3">
                      <h3 className="text-base font-bold leading-6 text-slate-900">
                        {primaryEvent.title}
                      </h3>
                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
                        <span className={`pj-library-badge ${getPriorityMeta(primaryEvent.priority).badge}`}>
                          {getPriorityMeta(primaryEvent.priority).label}
                        </span>
                        <span className={`pj-library-badge ${getStatusMeta(primaryEvent.status).badge}`}>
                          {getStatusMeta(primaryEvent.status).label}
                        </span>
                        {(primaryEvent.appName || selectedListItem?.appName) && (
                          <span className="pj-library-badge" style={{ borderColor: 'rgba(28,102,196,0.15)', background: 'rgba(0,102,204,0.05)', color: 'var(--theme-primary)' }}>
                            {primaryEvent.appName || selectedListItem?.appName}
                          </span>
                        )}
                        {(primaryEvent.sourceSystem || selectedListItem?.sourceSystem) && (
                          <span className="pj-library-badge pj-library-badge--neutral">
                            {primaryEvent.sourceSystem || selectedListItem?.sourceSystem}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="pj-library-field-list pj-library-field-list--incard">
                      {[
                        { label: '影响对象', value: detail?.affectedEntity || selectedListItem?.affectedEntity },
                        { label: '来源系统', value: detail?.sourceSystem || selectedListItem?.sourceSystem },
                        { label: '事件编号', value: detail?.eventCode || selectedListItem?.eventCode },
                        { label: '责任人', value: detail?.suggestedOwner },
                        { label: '首次发现', value: formatTime(detail?.createdAt || selectedListItem?.createdAt) },
                        { label: '最后更新', value: formatTime(detail?.updatedAt || selectedListItem?.updatedAt) },
                        ...(detail?.affectedScope ? [{ label: '影响范围', value: detail.affectedScope }] : []),
                        ...(detail?.impactSummary || selectedListItem?.businessSummary
                          ? [{ label: '业务影响', value: detail?.impactSummary || selectedListItem?.businessSummary }]
                          : []),
                      ].filter((item) => item.value).map((item) => (
                        <div key={item.label} className="pj-library-field-row">
                          <span className="pj-library-field-label">{item.label}</span>
                          <span className="pj-library-field-value">{item.value}</span>
                        </div>
                      ))}
                    </div>
                    {/* 去处理按钮 */}
                    <button
                      type="button"
                      onClick={() => navigate(`/app/${detail?.appId || selectedListItem?.appId}?eventId=${selectedEventId}`, { state: { from: '/library' } })}
                      className="btn btn-primary pj-library-handle-btn"
                    >
                      去处理此事件
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  {/* 卡片二：推荐动作 */}
                  <div className="pj-library-detail-card">
                    <div className="pj-library-detail-card-title">推荐动作</div>
                    {recommendedActions.length > 0 ? (
                      <ol className="space-y-1.5">
                        {recommendedActions.map((action, i) => (
                          <li key={i} className="flex items-start gap-2">
                            <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[rgba(0,102,204,0.10)] text-[10px] font-bold text-[#0066CC]">
                              {i + 1}
                            </span>
                            <span className="text-sm leading-5 text-slate-700">{action}</span>
                          </li>
                        ))}
                      </ol>
                    ) : (
                      <p className="text-xs text-slate-400">详情接口返回后自动显示</p>
                    )}
                    {detail?.actionDescription && (
                      <p className="mt-2 text-xs leading-5 text-slate-500">{detail.actionDescription}</p>
                    )}
                  </div>

                  {/* 卡片三：风险说明（有值才显示） */}
                  {(detail?.riskDescription || detail?.escalationReason) && (
                    <div className="pj-library-detail-card pj-library-detail-card--risk">
                      <div className="pj-library-detail-card-title" style={{ color: 'var(--error-base)' }}>风险说明</div>
                      <p className="text-sm leading-5 text-slate-700">
                        {detail.riskDescription || detail.escalationReason}
                      </p>
                    </div>
                  )}

                  {/* 卡片四：事件关系图谱 */}
                  <div className="pj-library-detail-card">
                    <div className="flex items-center justify-between">
                      <div className="pj-library-detail-card-title">事件关系图谱</div>
                      <button
                        type="button"
                        onClick={() => navigate(`/graph?eventId=${selectedEventId}`)}
                        className="pr-4 text-xs text-[#0066CC] hover:underline"
                      >
                        查看更多关系 &gt;
                      </button>
                    </div>
                    <div
                      className="mt-2 h-40 overflow-hidden rounded-xl border border-[rgba(28,102,196,0.10)] bg-[#f0f6ff]"
                      style={{ contain: 'strict' }}
                    >
                      {graphLoading ? (
                        <div className="flex h-full items-center justify-center gap-2 text-xs text-slate-400">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[#0066CC]" />
                          加载图谱中...
                        </div>
                      ) : graphError ? (
                        <div className="flex h-full flex-col items-center justify-center px-4 text-center">
                          <AlertTriangle className="h-4 w-4 text-amber-400" />
                          <div className="mt-2 text-xs text-slate-500">图谱接口暂不可用</div>
                        </div>
                      ) : graph.nodes.length === 0 ? (
                        <div className="flex h-full items-center justify-center text-xs text-slate-400">
                          暂无图谱数据
                        </div>
                      ) : (
                        <KnowledgeGraph
                          nodes={graph.nodes}
                          edges={graph.edges}
                          selections={graphSelection}
                          actives={graphActives}
                          onNodeClick={handleGraphNodeClick}
                        />
                      )}
                    </div>
                    {detail?.relationshipSummary && (
                      <p className="mt-2 text-xs leading-5 text-slate-500">{detail.relationshipSummary}</p>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>

      </div>
    </PageTransition>
  );
}
