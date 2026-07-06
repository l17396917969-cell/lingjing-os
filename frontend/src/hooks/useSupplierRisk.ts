import { useCallback, useEffect, useMemo, useState } from 'react';
import type { SupplierRiskItemVM } from '@/types/homepage';

const API_URL = '/api/v1/home/supplier-risk';
const POLL_INTERVAL_MS = 60000;

async function fetchSupplierRisk(signal: AbortSignal, role: string): Promise<SupplierRiskItemVM[]> {
  const resp = await fetch(`${API_URL}?role=${encodeURIComponent(role)}`, {
    cache: 'no-store',
    signal,
  });
  if (!resp.ok) throw new Error(`supplier-risk ${resp.status}`);
  const payload = await resp.json() as { code: number; data: { suppliers: SupplierRiskItemVM[] } | null };
  if (payload.code !== 0 || !payload.data) return [];
  return Array.isArray(payload.data.suppliers) ? payload.data.suppliers : [];
}

export function useSupplierRisk(role: string = 'procurement') {
  const [suppliers, setSuppliers] = useState<SupplierRiskItemVM[]>([]);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchSupplierRisk(controller.signal, role)
      .then((d) => { setSuppliers(d); })
      .catch((e) => { if ((e as Error).name !== 'AbortError') console.warn('[supplier-risk] 加载失败:', e); });
    return () => controller.abort();
  }, [reloadToken, role]);

  useEffect(() => {
    const id = window.setInterval(() => setReloadToken((v) => v + 1), POLL_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, []);

  const reload = useCallback(() => setReloadToken((v) => v + 1), []);

  return useMemo(() => ({ suppliers, reload }), [suppliers, reload]);
}
