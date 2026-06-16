import { useEffect, useState } from 'react';

export type CosmosRole = 'all' | 'admin' | 'procurement' | 'engineer' | 'planner';

export interface CosmosDerived {
  status_stock?: 'critical' | 'low' | 'ok';
  status_supply?: 'no_supplier' | 'single_source' | 'multi_source';
  status_reliability?: 'preferred' | 'normal' | 'risky';
  status_progress?: string;
  status_delivery?: 'overdue' | 'at_risk' | 'tight' | 'safe';
  status_health?: 'active' | 'idle' | 'maintenance' | 'offline';
  lifecycle_status?: string;
  calibration_overdue?: boolean;
  risk_tier?: 'safe' | 'watch' | 'critical';
  available_actions?: AvailableAction[];
  [key: string]: unknown;
}

export interface AvailableAction {
  action_type_id: string;
  label: string;
  preconditions_met: boolean;
  navigates_to: string | null;
  mcp_tool_name: string | null;
  permission_scope: string | null;
  disabled_reason: string | null;
}

export interface CosmosNodeData {
  api_name: string;
  group?: string;
  derived?: CosmosDerived;
  [key: string]: unknown;
}

export interface CosmosNode {
  id: string;
  label: string;
  fill: string;
  size: number;
  data: CosmosNodeData;
}

export interface CosmosEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  qty_required?: number;
  qty_in_stock?: number;
  primary?: boolean;
  [key: string]: unknown;
}

export interface CosmosCriticalPath {
  reason: string;
  anchor: string;
  label: string;
  node_ids: string[];
  edge_ids: string[];
}

export interface CosmosActionTypeSpec {
  label: string;
  semantic: string;
  applies_to: string[];
  navigates_to?: string;
  mcp_tool_name?: string;
  permission_scope?: string;
}

export interface CosmosResponse {
  nodes: CosmosNode[];
  edges: CosmosEdge[];
  critical_paths: CosmosCriticalPath[];
  action_registry: Record<string, CosmosActionTypeSpec>;
  _meta: {
    role: string;
    focus: string | null;
    depth: number | null;
    scope: 'full' | 'focus';
    node_count?: number;
    edge_count?: number;
  };
}

const COSMOS_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

interface UseCosmosOptions {
  role: CosmosRole;
  focus?: string;
  depth?: number;
}

export function useCosmos({ role, focus, depth }: UseCosmosOptions) {
  const [data, setData] = useState<CosmosResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    const params = new URLSearchParams({ role });
    if (focus) params.set('focus', focus);
    if (depth) params.set('depth', String(depth));

    fetch(`${COSMOS_API}/cosmos?${params.toString()}`)
      .then(async (resp) => {
        if (!resp.ok) {
          const detail = await resp.json().catch(() => null);
          throw new Error(detail?.detail ?? `cosmos ${resp.status}`);
        }
        return resp.json() as Promise<CosmosResponse>;
      })
      .then((payload) => {
        if (cancelled) return;
        setData(payload);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : '加载失败');
        setData(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [role, focus, depth]);

  return { data, loading, error };
}
