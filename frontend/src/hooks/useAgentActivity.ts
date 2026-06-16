import { useCallback, useEffect, useState } from 'react';

const AGENT_API = '/agents';
const POLL_INTERVAL_MS = 30000;

export interface AgentLogEntry {
  timestamp: string;
  action: string;
  detail: string;
  tools_used: string[];
}

export interface AgentActivityItem {
  name: string;
  displayName: string;
  icon: string;
  color: string;
  state: 'idle' | 'working' | 'unknown';
  lastLog: AgentLogEntry | null;
}

async function fetchAgentStatus(): Promise<AgentActivityItem[]> {
  const res = await fetch(`${AGENT_API}/status`, { signal: AbortSignal.timeout(10000) });
  if (!res.ok) throw new Error(`status ${res.status}`);
  const data = await res.json();
  const workers: Array<Record<string, unknown>> = data.workers ?? [];

  const items = await Promise.all(
    workers.map(async (w) => {
      let lastLog: AgentLogEntry | null = null;
      try {
        const logRes = await fetch(`${AGENT_API}/${w.name}/logs`, { signal: AbortSignal.timeout(8000) });
        if (logRes.ok) {
          const logData = await logRes.json();
          const logs: AgentLogEntry[] = logData.logs ?? [];
          lastLog = logs[0] ?? null;
        }
      } catch {
        // log fetch failure is non-critical
      }
      return {
        name: String(w.name ?? ''),
        displayName: String(w.display_name ?? w.name ?? ''),
        icon: String(w.icon ?? 'bot'),
        color: String(w.color ?? 'gray'),
        state: (w.state as AgentActivityItem['state']) ?? 'unknown',
        lastLog,
      };
    }),
  );

  // only return agents that have at least one log entry
  return items.filter((item) => item.lastLog !== null);
}

export function useAgentActivity() {
  const [items, setItems] = useState<AgentActivityItem[]>([]);
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');

  const load = useCallback(async () => {
    try {
      const data = await fetchAgentStatus();
      setItems(data);
      setState('ready');
    } catch {
      setState('error');
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [load]);

  return { items, state };
}
