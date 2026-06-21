import { useCallback, useEffect, useState } from 'react';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

export interface PropertyDef {
  api_name: string;
  display_name: string;
  data_type: string;
  required?: boolean;
  default_value?: string;
  description?: string;
}

export interface ToolBinding {
  role: 'GET' | 'LIST' | 'CREATE' | 'UPDATE' | 'DELETE' | string;
  mcp_server: string;
  tool: string;
  description?: string;
}

export interface ObjectTypeDef {
  api_name: string;
  display_name: string;
  description: string;
  property_count: number;
  primary_key: string;
  interfaces: string[];
  source_system?: string;
  properties: PropertyDef[];
  tool_bindings: ToolBinding[];
}

export interface LinkTypeDef {
  api_name: string;
  display_name: string;
  description: string;
  source: string;
  target: string;
  cardinality: string;
}

export interface OntologySchemaData {
  version: string;
  object_types: ObjectTypeDef[];
  link_types: LinkTypeDef[];
  action_type_count: number;
  interface_count: number;
  function_count: number;
  shared_property_count: number;
}

export function useOntologySchema() {
  const [schema, setSchema] = useState<OntologySchemaData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetch(`${ONTOLOGY_API}/schema`)
      .then((r) => {
        if (!r.ok) throw new Error(`${r.status}`);
        return r.json() as Promise<OntologySchemaData>;
      })
      .then((data) => { if (!cancelled) { setSchema(data); setLoading(false); } })
      .catch((e) => {
        // 不 fallback 假数据：接口失败显式报错，由页面显示错误态（守"不出假数据"铁律）
        if (!cancelled) {
          setSchema(null);
          setError(`本体 schema 加载失败: ${e instanceof Error ? e.message : String(e)}`);
          setLoading(false);
        }
      });

    return () => { cancelled = true; };
  }, []);

  useEffect(() => reload(), [reload]);

  return { schema, loading, error, reload };
}
