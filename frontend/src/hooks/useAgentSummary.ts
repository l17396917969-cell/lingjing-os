import { useCallback, useEffect, useMemo, useState } from 'react';

const API_BASE = '/api/v1/home';
const REQUEST_TIMEOUT_MS = 8000;
const POLL_INTERVAL_MS = 60000;

export interface AgentSummaryItemVM {
  id: string;
  agentRole: string;
  agentLabel: string;
  statusText: string;
  statusType: 'done' | 'in_progress' | 'pending';
  timestamp: string | null;
}

export interface AgentSummaryVM {
  foldedSummary: string;
  items: AgentSummaryItemVM[];
}

type AgentSummaryState = 'loading' | 'ready' | 'error';

interface AgentSummaryResponse {
  code: number;
  message: string;
  data: {
    foldedSummary: string;
    items: unknown[];
  } | null;
}

function isValidStatusType(v: unknown): v is AgentSummaryItemVM['statusType'] {
  return v === 'done' || v === 'in_progress' || v === 'pending';
}

function adaptAgentSummaryItem(raw: Record<string, unknown>, index: number): AgentSummaryItemVM | null {
  const id = typeof raw.id === 'string' && raw.id.trim() ? raw.id.trim() : `agent-summary-${index}`;
  const agentRole = typeof raw.agentRole === 'string' ? raw.agentRole.trim() : '';
  const agentLabel = typeof raw.agentLabel === 'string' ? raw.agentLabel.trim() : '';
  const statusText = typeof raw.statusText === 'string' ? raw.statusText.trim() : '';

  if (!agentLabel || !statusText) return null;

  return {
    id,
    agentRole,
    agentLabel,
    statusText,
    statusType: isValidStatusType(raw.statusType) ? raw.statusType : 'done',
    timestamp: typeof raw.timestamp === 'string' && raw.timestamp.trim() ? raw.timestamp.trim() : null,
  };
}

function createEmptySummary(): AgentSummaryVM {
  return { foldedSummary: '系统运转正常，暂无进行中任务', items: [] };
}

async function fetchAgentSummary(signal: AbortSignal, role: string) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const abortCurrent = () => controller.abort();
  signal.addEventListener('abort', abortCurrent, { once: true });

  try {
    const response = await fetch(`${API_BASE}/agent-summary?role=${encodeURIComponent(role)}`, {
      cache: 'no-store',
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`跟进状态接口返回 ${response.status}`);
    }

    const payload = (await response.json()) as AgentSummaryResponse;

    if (payload.code !== 0) {
      throw new Error(payload.message?.trim() || '跟进状态接口返回异常');
    }

    const data = payload.data;
    if (!data) return createEmptySummary();

    const items = Array.isArray(data.items)
      ? data.items
          .map((raw, i) => adaptAgentSummaryItem(raw as Record<string, unknown>, i))
          .filter((item): item is AgentSummaryItemVM => item !== null)
          .slice(0, 5)
      : [];

    const foldedSummary =
      typeof data.foldedSummary === 'string' && data.foldedSummary.trim()
        ? data.foldedSummary.trim()
        : '系统运转正常，暂无进行中任务';

    return { foldedSummary, items };
  } finally {
    signal.removeEventListener('abort', abortCurrent);
    window.clearTimeout(timeoutId);
  }
}

export function useAgentSummary(role: string = 'procurement') {
  const [data, setData] = useState<AgentSummaryVM>(createEmptySummary());
  const [state, setState] = useState<AgentSummaryState>('loading');
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    setState('loading');

    fetchAgentSummary(controller.signal, role)
      .then((result) => {
        setData(result);
        setState('ready');
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setState('error');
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

  return useMemo(() => ({ ...data, state, reload }), [data, state, reload]);
}
