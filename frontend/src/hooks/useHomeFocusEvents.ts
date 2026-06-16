import { useCallback, useEffect, useMemo, useState } from 'react';
import type { HomeFocusEventCardVM, HomeFocusEventStatus, HomeFocusTabId } from '@/types/homepage';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';
const REQUEST_TIMEOUT_MS = 15000;

interface HomeEventItemResponse {
  eventId?: string;
  eventCode?: string;
  title?: string;
  priority?: string;
  status?: string;
  appId?: string;
  affectedEntity?: string;
  affectedScope?: string;
  businessSummary?: string;
  impactSummary?: string;
  updatedAt?: string;
}

interface HomeEventGroupResponse {
  events?: HomeEventItemResponse[];
}

interface HomeEventsResponse {
  groups?: HomeEventGroupResponse[];
  events?: HomeEventItemResponse[];
  items?: HomeEventItemResponse[];
}

type HomeFocusEventsState = 'loading' | 'empty' | 'ready' | 'error';

function buildFocusEventsQuery(tab: HomeFocusTabId) {
  const params = new URLSearchParams();

  params.set('page', '1');
  params.set('pageSize', '4');
  params.set('timeRange', '24h');

  if (tab === 'high_priority') {
    params.set('priority', 'P1,P2');
    params.set('sortBy', 'priority_desc,updatedAt_desc');
  }

  if (tab === 'pending') {
    params.set('status', 'pending');
    params.set('sortBy', 'updatedAt_desc');
  }

  if (tab === 'escalating') {
    params.set('status', 'escalating');
    params.set('sortBy', 'updatedAt_desc');
  }

  return params.toString();
}

function normalizePriority(priority?: string | null): HomeFocusEventCardVM['priority'] {
  const normalized = String(priority || '').trim().toUpperCase();
  if (normalized === 'P1' || normalized === 'HIGH') return 'P1';
  if (normalized === 'P2' || normalized === 'MEDIUM') return 'P2';
  if (normalized === 'P3' || normalized === 'LOW') return 'P3';
  return 'P4';
}

function normalizeStatus(status?: string | null): HomeFocusEventStatus {
  const normalized = String(status || '').trim().toLowerCase();
  if (normalized.includes('升级') || normalized.includes('escalat')) return 'escalating';
  if (normalized.includes('恢复') || normalized.includes('resolved')) return 'recovered';
  if (normalized.includes('关闭') || normalized.includes('closed')) return 'closed';
  if (normalized.includes('处理') || normalized.includes('progress') || normalized.includes('mitigat')) return 'processing';
  return 'pending';
}

function formatUpdatedAt(updatedAt?: string) {
  if (!updatedAt) return '待更新时间';

  const date = new Date(updatedAt);
  if (Number.isNaN(date.getTime())) return '待更新时间';

  const now = new Date();
  const sameDay =
    now.getFullYear() === date.getFullYear() &&
    now.getMonth() === date.getMonth() &&
    now.getDate() === date.getDate();

  if (sameDay) {
    return new Intl.DateTimeFormat('zh-CN', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(date);
  }

  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}

function adaptEventItem(item: HomeEventItemResponse): HomeFocusEventCardVM {
  const affectedValue = item.affectedEntity || item.affectedScope || '影响范围待补充';
  const adviceText = item.businessSummary || item.impactSummary || '建议先进入事件库查看当前事件详情。';

  return {
    eventId: item.eventId || item.eventCode || item.title || 'unknown-event',
    title: item.title || '未命名重点事项',
    priority: normalizePriority(item.priority),
    status: normalizeStatus(item.status),
    affectedText: `影响范围：${affectedValue}`,
    updatedAtText: formatUpdatedAt(item.updatedAt),
    adviceText,
    actionText: '立即处理',
    appId: item.appId,
  };
}

function flattenEvents(response: HomeEventsResponse) {
  if (response.events?.length) {
    return response.events;
  }

  if (response.items?.length) {
    return response.items;
  }

  if (response.groups?.length) {
    return response.groups.flatMap((group) => group.events || []);
  }

  return [];
}

async function fetchFocusEvents(tab: HomeFocusTabId, signal: AbortSignal) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const abortCurrent = () => controller.abort();
  signal.addEventListener('abort', abortCurrent, { once: true });

  try {
    const response = await fetch(`${ONTOLOGY_API}/events?${buildFocusEventsQuery(tab)}`, {
      cache: 'no-store',
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`重点事项接口返回 ${response.status}`);
    }

    const data = (await response.json()) as HomeEventsResponse;
    return flattenEvents(data).slice(0, 4).map(adaptEventItem);
  } finally {
    signal.removeEventListener('abort', abortCurrent);
    window.clearTimeout(timeoutId);
  }
}

export function useHomeFocusEvents(activeTab: HomeFocusTabId) {
  const [items, setItems] = useState<HomeFocusEventCardVM[]>([]);
  const [state, setState] = useState<HomeFocusEventsState>('loading');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    setState('loading');
    setErrorMessage(null);

    fetchFocusEvents(activeTab, controller.signal)
      .then((nextItems) => {
        setItems(nextItems);
        setState(nextItems.length === 0 ? 'empty' : 'ready');
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setItems([]);
        setState('error');
        setErrorMessage(error instanceof Error ? error.message : '重点事项加载失败');
      });

    return () => controller.abort();
  }, [activeTab, reloadToken]);

  const reload = useCallback(() => {
    setReloadToken((value) => value + 1);
  }, []);

  return useMemo(
    () => ({
      items,
      state,
      errorMessage,
      reload,
    }),
    [items, state, errorMessage, reload],
  );
}
