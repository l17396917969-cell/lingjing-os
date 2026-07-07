import { useCallback, useEffect, useMemo, useState } from 'react';
import { useRole } from '@/context/RoleContext';

const API_BASE = '/api/v1/home/agent-timeline';
const REQUEST_TIMEOUT_MS = 8000;
const POLL_INTERVAL_MS = 30000;

export interface AgentTimelineItemVM {
  id: string;
  time: string;
  agentRole: string;
  agentLabel: string;
  action: string;
  trigger: string;
  evidenceLabel: string | null;
  evidenceUrl: string | null;
  status: 'done' | 'in_progress' | 'failed';
  source?: 'system' | 'user';
  eventId?: string | null;
  proposalId?: string | null;
  partName?: string | null;
  stage?: string | null;
  stageStatus?: 'done' | 'rejected' | 'redecision';
  category?: string;
}

export interface TimelineStageVM {
  id: string;
  time: string;
  stage: string;
  stageStatus: 'done' | 'rejected' | 'redecision';
  agentLabel: string;
  action: string;
  evidenceLabel: string | null;
  evidenceUrl: string | null;
}

export interface TimelineGroupVM {
  eventId: string;
  proposalId?: string | null;
  partName: string;
  severity: 'critical' | 'high' | 'medium' | 'normal' | string;
  title: string;
  stages: TimelineStageVM[];
  startTime: string;
  lastUpdate: string;
  currentStatus: 'in_progress' | 'resolved' | 'rejected' | 'needs_redecision';
  hasRejection: boolean;
  hasRedecision: boolean;
  agentRole?: string;
}

type AgentTimelineState = 'loading' | 'ready' | 'error' | 'empty';

function isValidStatus(v: unknown): v is AgentTimelineItemVM['status'] {
  return v === 'done' || v === 'in_progress' || v === 'failed';
}

function adaptItem(raw: Record<string, unknown>, index: number): AgentTimelineItemVM | null {
  const id = typeof raw.id === 'string' && raw.id.trim() ? raw.id.trim() : `timeline-${index}`;
  const agentLabel = typeof raw.agentLabel === 'string' ? raw.agentLabel.trim() : '';
  const action = typeof raw.action === 'string' ? raw.action.trim() : '';
  if (!agentLabel || !action) return null;

  return {
    id,
    time: typeof raw.time === 'string' ? raw.time : new Date().toISOString(),
    agentRole: typeof raw.agentRole === 'string' ? raw.agentRole.trim() : '',
    agentLabel,
    action,
    trigger: typeof raw.trigger === 'string' ? raw.trigger.trim() : '',
    evidenceLabel: typeof raw.evidenceLabel === 'string' && raw.evidenceLabel.trim() ? raw.evidenceLabel.trim() : null,
    evidenceUrl: typeof raw.evidenceUrl === 'string' && raw.evidenceUrl.trim() ? raw.evidenceUrl.trim() : null,
    status: isValidStatus(raw.status) ? raw.status : 'done',
    eventId: typeof raw.eventId === 'string' && raw.eventId.trim() ? raw.eventId.trim() : null,
    proposalId: typeof raw.proposalId === 'string' && raw.proposalId.trim() ? raw.proposalId.trim() : null,
    partName: typeof raw.partName === 'string' && raw.partName.trim() ? raw.partName.trim() : null,
    stage: typeof raw.stage === 'string' && raw.stage.trim() ? raw.stage.trim() : null,
    stageStatus: (raw.stageStatus === 'rejected' || raw.stageStatus === 'redecision' || raw.stageStatus === 'done') ? raw.stageStatus : 'done',
  };
}

function adaptGroup(raw: Record<string, unknown>): TimelineGroupVM | null {
  const eventId = typeof raw.eventId === 'string' ? raw.eventId.trim() : '';
  if (!eventId) return null;
  const stagesRaw = Array.isArray(raw.stages) ? (raw.stages as Record<string, unknown>[]) : [];
  const stages: TimelineStageVM[] = stagesRaw.map((s) => ({
    id: typeof s.id === 'string' ? s.id : '',
    time: typeof s.time === 'string' ? s.time : '',
    stage: typeof s.stage === 'string' ? s.stage : '',
    stageStatus: (s.stageStatus === 'rejected' || s.stageStatus === 'redecision' || s.stageStatus === 'done') ? s.stageStatus : 'done',
    agentLabel: typeof s.agentLabel === 'string' ? s.agentLabel : '',
    action: typeof s.action === 'string' ? s.action : '',
    evidenceLabel: typeof s.evidenceLabel === 'string' && s.evidenceLabel ? s.evidenceLabel : null,
    evidenceUrl: typeof s.evidenceUrl === 'string' && s.evidenceUrl ? s.evidenceUrl : null,
  }));
  const currentStatus = (raw.currentStatus === 'resolved' || raw.currentStatus === 'rejected' || raw.currentStatus === 'needs_redecision') ? raw.currentStatus : 'in_progress';
  return {
    eventId,
    proposalId: typeof raw.proposalId === 'string' && raw.proposalId.trim() ? raw.proposalId.trim() : null,
    partName: typeof raw.partName === 'string' ? raw.partName : '',
    severity: typeof raw.severity === 'string' ? raw.severity : 'normal',
    title: typeof raw.title === 'string' ? raw.title : '',
    stages,
    startTime: typeof raw.startTime === 'string' ? raw.startTime : '',
    lastUpdate: typeof raw.lastUpdate === 'string' ? raw.lastUpdate : '',
    currentStatus,
    hasRejection: Boolean(raw.hasRejection),
    hasRedecision: Boolean(raw.hasRedecision),
  };
}

interface FetchResult {
  items: AgentTimelineItemVM[];
  groups: TimelineGroupVM[];
}

async function fetchTimeline(signal: AbortSignal, role: string): Promise<FetchResult> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  const abortCurrent = () => controller.abort();
  signal.addEventListener('abort', abortCurrent, { once: true });

  const url = role ? `${API_BASE}?role=${encodeURIComponent(role)}` : API_BASE;
  try {
    const response = await fetch(url, { cache: 'no-store', signal: controller.signal });
    if (!response.ok) throw new Error(`agent-timeline 接口返回 ${response.status}`);

    const payload = (await response.json()) as { code: number; message: string; data: { items: unknown[]; groups?: unknown[] } | null };
    if (payload.code !== 0) throw new Error(payload.message?.trim() || 'agent-timeline 接口异常');

    const rawItems = payload.data?.items;
    const rawGroups = payload.data?.groups;
    const items = Array.isArray(rawItems)
      ? rawItems
        .map((item, i) => adaptItem(item as unknown as Record<string, unknown>, i))
        .filter((item): item is AgentTimelineItemVM => item !== null)
      : [];
    const groups = Array.isArray(rawGroups)
      ? rawGroups
        .map((g) => adaptGroup(g as unknown as Record<string, unknown>))
        .filter((g): g is TimelineGroupVM => g !== null)
      : [];
    return { items, groups };
  } finally {
    signal.removeEventListener('abort', abortCurrent);
    window.clearTimeout(timeoutId);
  }
}

export function useAgentTimeline() {
  const { role } = useRole();
  const [items, setItems] = useState<AgentTimelineItemVM[]>([]);
  const [groups, setGroups] = useState<TimelineGroupVM[]>([]);
  const [state, setState] = useState<AgentTimelineState>('loading');
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState('loading');

    fetchTimeline(controller.signal, role)
      .then((result) => {
        if (result.items.length === 0) {
          setItems([]);
          setGroups([]);
          setState('empty');
        } else {
          setItems(result.items);
          setGroups(result.groups);
          setState('ready');
        }
      })
      .catch((err: unknown) => {
        if ((err as Error).name === 'AbortError') return;
        setItems([]);
        setGroups([]);
        setState('error');
      });

    return () => controller.abort();
  }, [reloadToken, role]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => setReloadToken((v) => v + 1), []);

  const prepend = useCallback((item: AgentTimelineItemVM) => {
    setItems((prev) => [item, ...prev]);
    fetch('/api/v1/home/agent-timeline', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(item),
      signal: AbortSignal.timeout(3000),
    }).catch(() => { /* 静默：后端不可用时不影响本地展示 */ });
  }, []);

  return useMemo(() => ({ items, groups, state, reload, prepend }), [items, groups, state, reload, prepend]);
}
