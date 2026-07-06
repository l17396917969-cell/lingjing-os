import { useCallback, useEffect, useMemo, useState } from 'react';
import type { MaterialGapItemVM } from '@/types/homepage';

const API_URL = '/api/v1/home/material-gaps';
const POLL_INTERVAL_MS = 60000;

async function fetchMaterialGaps(signal: AbortSignal, role: string): Promise<MaterialGapItemVM[]> {
  const resp = await fetch(`${API_URL}?role=${encodeURIComponent(role)}`, {
    cache: 'no-store',
    signal,
  });
  if (!resp.ok) throw new Error(`material-gaps ${resp.status}`);
  const payload = await resp.json() as { code: number; data: { gaps: MaterialGapItemVM[] } | null };
  if (payload.code !== 0 || !payload.data) return [];
  return Array.isArray(payload.data.gaps) ? payload.data.gaps : [];
}

export function useMaterialGaps(role: string = 'procurement') {
  const [gaps, setGaps] = useState<MaterialGapItemVM[]>([]);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchMaterialGaps(controller.signal, role)
      .then((d) => { setGaps(d); })
      .catch((e) => { console.warn('[material-gaps] 加载失败:', e); });
    return () => controller.abort();
  }, [reloadToken, role]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => setReloadToken((v) => v + 1), []);

  return useMemo(() => ({ gaps, reload }), [gaps, reload]);
}
