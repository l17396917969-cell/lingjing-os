import { useCallback, useEffect, useMemo, useState } from 'react';
import type { DashboardProfileVM } from '@/types/homepage';

const API_URL = '/api/v1/home/dashboard-profile';
const POLL_INTERVAL_MS = 30000;

function createEmpty(): DashboardProfileVM {
  return { role: '', cards: [], briefing_template: '' };
}

async function fetchProfile(signal: AbortSignal, role: string): Promise<DashboardProfileVM> {
  const resp = await fetch(`${API_URL}?role=${encodeURIComponent(role)}`, {
    cache: 'no-store',
    signal,
  });
  if (!resp.ok) throw new Error(`dashboard-profile ${resp.status}`);
  const payload = await resp.json() as { code: number; data: DashboardProfileVM | null };
  if (payload.code !== 0 || !payload.data) return createEmpty();
  return payload.data;
}

export function useDashboardProfile(role: string = 'procurement') {
  const [data, setData] = useState<DashboardProfileVM>(createEmpty());
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchProfile(controller.signal, role)
      .then((d) => { setData(d); })
      .catch((e) => { console.warn('[dashboard-profile] 加载失败:', e); });
    return () => controller.abort();
  }, [reloadToken, role]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => setReloadToken((v) => v + 1), []);

  return useMemo(() => ({ ...data, reload }), [data, reload]);
}
