import { useCallback, useEffect, useMemo, useState } from 'react';
import type { RejectionPatternVM } from '@/types/homepage';

const API_URL = '/api/v1/home/rejection-pattern';
const POLL_INTERVAL_MS = 60000;

function createEmpty(): RejectionPatternVM {
  return { overall: { total: 0, rejected: 0, rate_pct: 0, trend: '' }, top_rejected_parts: [] };
}

async function fetchRejectionPattern(signal: AbortSignal, role: string): Promise<RejectionPatternVM> {
  const resp = await fetch(`${API_URL}?role=${encodeURIComponent(role)}`, {
    cache: 'no-store',
    signal,
  });
  if (!resp.ok) throw new Error(`rejection-pattern ${resp.status}`);
  const payload = await resp.json() as { code: number; data: RejectionPatternVM | null };
  if (payload.code !== 0 || !payload.data) return createEmpty();
  return payload.data;
}

export function useRejectionPattern(role: string = 'engineer') {
  const [data, setData] = useState<RejectionPatternVM>(createEmpty());
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchRejectionPattern(controller.signal, role)
      .then((d) => { setData(d); })
      .catch((e) => { console.warn('[rejection-pattern] 加载失败:', e); });
    return () => controller.abort();
  }, [reloadToken, role]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => setReloadToken((v) => v + 1), []);

  return useMemo(() => ({ ...data, reload }), [data, reload]);
}
