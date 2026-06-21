import { useEffect, useMemo, useState } from 'react';

const API_URL = '/api/v1/home/global-summary';
const POLL_INTERVAL_MS = 60000;

export interface GlobalSummaryVM {
  eventsToday: number;
  agentsRunning: number;
  appsPending: number;
  configPending: number;
  cosmosNodes?: number;
}

function createEmpty(): GlobalSummaryVM {
  return { eventsToday: 0, agentsRunning: 0, appsPending: 0, configPending: 0 };
}

async function fetchGlobalSummary(): Promise<GlobalSummaryVM> {
  const resp = await fetch(API_URL, { cache: 'no-store' });
  if (!resp.ok) throw new Error(`global-summary ${resp.status}`);
  const payload = await resp.json() as { code: number; data: GlobalSummaryVM | null };
  if (payload.code !== 0 || !payload.data) return createEmpty();
  return payload.data;
}

export function useGlobalSummary() {
  const [data, setData] = useState<GlobalSummaryVM>(createEmpty());
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchGlobalSummary()
      .then((d) => { if (!cancelled) setData(d); })
      .catch((e) => { console.warn('[global-summary] 加载失败，保留上次值:', e); });
    return () => { cancelled = true; };
  }, [reloadToken]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  return useMemo(() => data, [data]);
}
