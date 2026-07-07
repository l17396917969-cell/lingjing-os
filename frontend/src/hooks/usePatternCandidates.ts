import { useCallback, useEffect, useMemo, useState } from 'react';
import type { PatternCandidateVM } from '@/types/homepage';

const API_URL = '/api/v1/home/pattern-candidates';
const POLL_INTERVAL_MS = 60000;

async function fetchPatternCandidates(signal: AbortSignal, role: string): Promise<PatternCandidateVM[]> {
  const resp = await fetch(`${API_URL}?role=${encodeURIComponent(role)}`, {
    cache: 'no-store',
    signal,
  });
  if (!resp.ok) throw new Error(`pattern-candidates ${resp.status}`);
  const payload = await resp.json() as { code: number; data: { candidates: PatternCandidateVM[] } | null };
  if (payload.code !== 0 || !payload.data) return [];
  return Array.isArray(payload.data.candidates) ? payload.data.candidates : [];
}

export function usePatternCandidates(role: string = 'engineer') {
  const [candidates, setCandidates] = useState<PatternCandidateVM[]>([]);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchPatternCandidates(controller.signal, role)
      .then((d) => { setCandidates(d); })
      .catch((e) => { console.warn('[pattern-candidates] 加载失败:', e); });
    return () => controller.abort();
  }, [reloadToken, role]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => setReloadToken((v) => v + 1), []);

  return useMemo(() => ({ candidates, reload }), [candidates, reload]);
}
