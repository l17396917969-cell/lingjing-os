import { useCallback, useEffect, useMemo, useState } from 'react';
import type { HomeFocusJudgementVM, HomeOverviewTrendVM, HomeOverviewVM, HomeRecommendationVM } from '@/types/homepage';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';
const REQUEST_TIMEOUT_MS = 15000;

interface HomeOverviewResponse {
  totalEvents?: number;
  highPriorityCount?: number;
  pendingCount?: number;
  affectedAppsCount?: number;
  newIn24h?: number;
  escalatedCount?: number;
  summaryItems?: unknown[];
  focusJudgements?: unknown[];
  recommendations?: unknown[];
  weeklyDelta?: Record<string, { label: string; current: number; previous: number; delta: number; direction: string }>;
  trend?: {
    highPriorityCountTrend24h?: unknown[];
    pendingCountTrend24h?: unknown[];
    escalatedCountTrend24h?: unknown[];
    totalEventsTrend24h?: unknown[];
    _note?: string;
  };
}

type HomeOverviewState = 'loading' | 'ready' | 'error';

function adaptSummaryItems(items: unknown): string[] {
  if (!Array.isArray(items)) return [];

  return items
    .map((item) => (typeof item === 'string' ? item.trim() : ''))
    .filter(Boolean)
    .slice(0, 3);
}

function adaptFocusJudgements(input: unknown): HomeFocusJudgementVM[] {
  if (!Array.isArray(input)) return [];

  const judgements: HomeFocusJudgementVM[] = [];

  input.forEach((item) => {
    const judgement = item as Record<string, unknown>;
    const title = typeof judgement.title === 'string' ? judgement.title.trim() : '';
    const content = typeof judgement.content === 'string' ? judgement.content.trim() : '';
    const type = typeof judgement.type === 'string' ? judgement.type.trim() : 'default';
    const priority = typeof judgement.priority === 'number' ? judgement.priority : undefined;
    const evidence =
      judgement.evidence && typeof judgement.evidence === 'object' && !Array.isArray(judgement.evidence)
        ? (judgement.evidence as Record<string, unknown>)
        : undefined;

    if (!title || !content) return;

    judgements.push({
      type,
      title,
      content,
      priority,
      evidence,
    });
  });

  return judgements
    .sort((a, b) => (a.priority ?? Number.MAX_SAFE_INTEGER) - (b.priority ?? Number.MAX_SAFE_INTEGER))
    .slice(0, 3);
}

function adaptRecommendations(input: unknown): HomeRecommendationVM[] {
  if (!Array.isArray(input)) return [];

  const recommendations: HomeRecommendationVM[] = [];

  input.forEach((item) => {
    const recommendation = item as Record<string, unknown>;
    const id = typeof recommendation.id === 'string' ? recommendation.id.trim() : '';
    const title = typeof recommendation.title === 'string' ? recommendation.title.trim() : '';
    const reason = typeof recommendation.reason === 'string' ? recommendation.reason.trim() : '';

    if (!id || !title || !reason) return;

    recommendations.push({
      id,
      title,
      domain: typeof recommendation.domain === 'string' ? recommendation.domain.trim() : undefined,
      type: typeof recommendation.type === 'string' ? recommendation.type.trim() : undefined,
      reason,
      statusText: typeof recommendation.statusText === 'string' ? recommendation.statusText.trim() : undefined,
      statusLevel: typeof recommendation.statusLevel === 'string' ? recommendation.statusLevel.trim() : undefined,
      relatedEventCount: typeof recommendation.relatedEventCount === 'number' ? recommendation.relatedEventCount : undefined,
      highPriorityCount: typeof recommendation.highPriorityCount === 'number' ? recommendation.highPriorityCount : undefined,
      pendingCount: typeof recommendation.pendingCount === 'number' ? recommendation.pendingCount : undefined,
      escalatingCount: typeof recommendation.escalatingCount === 'number' ? recommendation.escalatingCount : undefined,
      targetPath: typeof recommendation.targetPath === 'string' ? recommendation.targetPath.trim() : undefined,
    });
  });

  return recommendations.slice(0, 3);
}

function adaptTrendPoints(input: unknown) {
  if (!Array.isArray(input)) return undefined;

  const points = input
    .map((item) => {
      const point = item as Record<string, unknown>;
      const ts = typeof point.ts === 'string' ? point.ts : '';
      const value = typeof point.value === 'number' ? point.value : Number(point.value);

      if (!ts || Number.isNaN(value)) return null;

      return { ts, value };
    })
    .filter((item): item is NonNullable<typeof item> => Boolean(item));

  return points.length ? points : undefined;
}

function adaptTrend(input: HomeOverviewResponse['trend']): HomeOverviewTrendVM | null {
  if (!input) return null;

  const trend: HomeOverviewTrendVM = {
    highPriorityCountTrend24h: adaptTrendPoints(input.highPriorityCountTrend24h),
    pendingCountTrend24h: adaptTrendPoints(input.pendingCountTrend24h),
    escalatedCountTrend24h: adaptTrendPoints(input.escalatedCountTrend24h),
    totalEventsTrend24h: adaptTrendPoints(input.totalEventsTrend24h),
    note: typeof input._note === 'string' ? input._note : undefined,
  };

  return trend.highPriorityCountTrend24h ||
    trend.pendingCountTrend24h ||
    trend.escalatedCountTrend24h ||
    trend.totalEventsTrend24h
    ? trend
    : null;
}

function adaptHomeOverview(response: HomeOverviewResponse) {
  const totalEvents = response.totalEvents ?? 0;
  const highPriorityCount = response.highPriorityCount ?? 0;
  const pendingCount = response.pendingCount ?? 0;
  const affectedAppsCount = response.affectedAppsCount ?? 0;
  const newIn24h = response.newIn24h ?? 0;
  const escalatedCount = response.escalatedCount ?? 0;

  const overview: HomeOverviewVM = {
    totalEvents,
    highPriorityCount,
    pendingCount,
    affectedAppsCount,
    newIn24h,
    escalatedCount,
  };

  return {
    overview,
    summaryItems: adaptSummaryItems(response.summaryItems),
    focusJudgements: adaptFocusJudgements(response.focusJudgements),
    recommendations: adaptRecommendations(response.recommendations),
    trend24h: adaptTrend(response.trend),
    weeklyDelta: response.weeklyDelta ?? {},
  };
}

function createEmptyOverviewState() {
  return {
    overview: {
      totalEvents: 0,
      highPriorityCount: 0,
      pendingCount: 0,
      affectedAppsCount: 0,
      newIn24h: 0,
      escalatedCount: 0,
    } satisfies HomeOverviewVM,
    summaryItems: [] as string[],
    focusJudgements: [] as HomeFocusJudgementVM[],
    recommendations: [] as HomeRecommendationVM[],
    trend24h: null as HomeOverviewTrendVM | null,
    weeklyDelta: {} as Record<string, { label: string; current: number; previous: number; delta: number; direction: string }>,
  };
}

async function fetchHomeOverview(signal: AbortSignal) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  const abortCurrent = () => controller.abort();
  signal.addEventListener('abort', abortCurrent, { once: true });

  try {
    const params = new URLSearchParams();
    params.set('include', 'summary,judgement,recommendations,trend');

    const response = await fetch(`${ONTOLOGY_API}/events/overview?${params.toString()}`, {
      cache: 'no-store',
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`当前情况接口返回 ${response.status}`);
    }

    const data = (await response.json()) as HomeOverviewResponse;
    return adaptHomeOverview(data);
  } finally {
    signal.removeEventListener('abort', abortCurrent);
    window.clearTimeout(timeoutId);
  }
}

export function useHomeOverview() {
  const [data, setData] = useState(createEmptyOverviewState());
  const [state, setState] = useState<HomeOverviewState>('loading');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    setState('loading');
    setErrorMessage(null);

    fetchHomeOverview(controller.signal)
      .then((nextData) => {
        setData(nextData);
        setState('ready');
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setData(createEmptyOverviewState());
        setState('error');
        setErrorMessage(error instanceof Error ? error.message : '当前情况暂时不可用');
      });

    return () => controller.abort();
  }, [reloadToken]);

  const reload = useCallback(() => {
    setReloadToken((value) => value + 1);
  }, []);

  return useMemo(
    () => ({
      ...data,
      state,
      errorMessage,
      reload,
    }),
    [data, state, errorMessage, reload],
  );
}
