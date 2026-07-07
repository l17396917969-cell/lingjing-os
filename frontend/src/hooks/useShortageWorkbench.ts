import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ImpactChainData } from '@/components/workbench/material-shortage/ImpactCascadeChain';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';
const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || 'http://127.0.0.1:8083';

export interface ShortageEvent {
  eventId: string;
  title: string;
  priority: string;
  status: string;
  affectedEntity: string;
  affectedScope: string;
  businessSummary: string;
  businessImpactLevel: string;
}

/** 从 affectedScope 解析缺口数量 */
function parseShortageQty(scope: string | null | undefined): number | null {
  if (!scope) return null;
  const m = scope.match(/缺口\s*([\d.]+)/);
  return m ? parseFloat(m[1]) : null;
}

/** 前端统计摘要 */
export interface ShortageSummary {
  p1: number;
  p2: number;
  p3: number;
  withPlan: number;
  withoutPlan: number;
  total: number;
}

function buildSummary(events: ShortageEvent[]): ShortageSummary {
  let p1 = 0, p2 = 0, p3 = 0;
  for (const e of events) {
    const pri = e.priority?.toUpperCase();
    if (pri === 'P1') p1++;
    else if (pri === 'P2') p2++;
    else p3++;
  }
  // "有方案"：businessImpactLevel !== 'critical'（proxy，后续可替换为真实字段）
  const withPlan = events.filter(e => e.businessImpactLevel !== 'critical').length;
  return { p1, p2, p3, withPlan, withoutPlan: events.length - withPlan, total: events.length };
}

export interface UseShortageWorkbenchReturn {
  events: ShortageEvent[];
  selectedId: string;
  setSelectedId: (id: string) => void;
  impactChain: ImpactChainData | null;
  loadingEvents: boolean;
  loadingChain: boolean;
  eventsError: boolean;
  chainError: boolean;
  summary: ShortageSummary;
  retryEvents: () => void;
  retryChain: () => void;
  parseShortageQty: (scope: string) => number | null;
}

interface OrchestratorProposal {
  id: string;
  eventId?: string;
  status?: string;
}

function filterActiveEvents(
  events: ShortageEvent[],
  proposals: OrchestratorProposal[],
): ShortageEvent[] {
  const executedEventIds = new Set(
    proposals
      .filter((proposal) => proposal.status === 'mock_executed' && proposal.eventId)
      .map((proposal) => String(proposal.eventId)),
  );
  if (executedEventIds.size === 0) return events;
  return events.filter((event) => !executedEventIds.has(event.eventId));
}

export function useShortageWorkbench(): UseShortageWorkbenchReturn {
  const [events, setEvents] = useState<ShortageEvent[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [loadingEvents, setLoadingEvents] = useState(false);
  const [eventsError, setEventsError] = useState(false);

  const [impactChain, setImpactChain] = useState<ImpactChainData | null>(null);
  const [loadingChain, setLoadingChain] = useState(false);
  const [chainError, setChainError] = useState(false);

  const loadEvents = useCallback(() => {
    setLoadingEvents(true);
    setEventsError(false);
    Promise.all([
      fetch(`${ONTOLOGY_API}/events?limit=30`)
        .then(r => { if (!r.ok) throw new Error(); return r.json(); }),
      fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals`)
        .then(r => (r.ok ? r.json() : { proposals: [] }))
        .catch(() => ({ proposals: [] })),
    ])
      .then(([eventData, proposalData]) => {
        const items: ShortageEvent[] = eventData.items ?? [];
        const activeItems = filterActiveEvents(items, proposalData.proposals ?? []);
        setEvents(activeItems);
        // 自动选中第一条 P1 事件
        setSelectedId((prev) => {
          if (prev && activeItems.some((event) => event.eventId === prev)) return prev;
          const firstP1 = activeItems.find(e => e.priority?.toUpperCase() === 'P1');
          return firstP1?.eventId ?? activeItems[0]?.eventId ?? '';
        });
      })
      .catch(() => setEventsError(true))
      .finally(() => setLoadingEvents(false));
  }, []);

  const loadChain = useCallback((eid: string) => {
    if (!eid) return;
    setLoadingChain(true);
    setChainError(false);
    setImpactChain(null);
    fetch(`${ONTOLOGY_API}/events/${eid}/impact-chain`)
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(setImpactChain)
      .catch(() => setChainError(true))
      .finally(() => setLoadingChain(false));
  }, []);

  // 初次挂载加载事件列表
  useEffect(() => { loadEvents(); }, [loadEvents]);

  // selectedId 变化时加载级联链
  useEffect(() => { loadChain(selectedId); }, [selectedId]);

  const summary = useMemo(() => buildSummary(events), [events]);

  return {
    events,
    selectedId,
    setSelectedId,
    impactChain,
    loadingEvents,
    loadingChain,
    eventsError,
    chainError,
    summary,
    retryEvents: loadEvents,
    retryChain: () => loadChain(selectedId),
    parseShortageQty,
  };
}
