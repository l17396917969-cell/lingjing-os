import { useCallback, useEffect, useMemo, useState } from 'react';
import type { GraphNode as ReagraphNode, GraphEdge as ReagraphEdge } from 'reagraph';

export interface GraphData {
  nodes: ReagraphNode[];
  edges: ReagraphEdge[];
}

export interface QueryTraceStep {
  step: number;
  action: string;
  description: string;
  mcp_tool?: string;
  timestamp?: number;
}

export interface OntologyQueryResult {
  object_type: {
    api_name: string;
    display_name: string;
    mcp_tool: string;
    mcp_detail_tool: string;
    source_system: string;
    description: string;
  };
  instances: Record<string, unknown>[];
  query_trace: QueryTraceStep[];
  error?: string;
}

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

// TODO: 删除 — 仅用于无后端时本地预览
const MOCK_GRAPH_DATA: GraphData = {
  nodes: [
    { id: 'obj:WorkOrder',    label: '生产工单' },
    { id: 'obj:Material',     label: '物料' },
    { id: 'obj:Equipment',    label: '设备' },
    { id: 'obj:Supplier',     label: 'supplier' },
    { id: 'obj:Event',        label: '事件' },
    { id: 'obj:Employee',     label: '员工' },
    { id: 'obj:Product',      label: '成品' },
    { id: 'obj:BOM',          label: 'BOM清单' },
    { id: 'obj:Warehouse',    label: '仓库' },
    { id: 'obj:QualityCheck', label: '质检单' },
  ],
  edges: [
    { id: 'e1',  source: 'obj:WorkOrder',    target: 'obj:Material',     label: '消耗' },
    { id: 'e2',  source: 'obj:WorkOrder',    target: 'obj:Equipment',    label: '使用' },
    { id: 'e3',  source: 'obj:WorkOrder',    target: 'obj:Employee',     label: '负责人' },
    { id: 'e4',  source: 'obj:WorkOrder',    target: 'obj:Product',      label: '产出' },
    { id: 'e5',  source: 'obj:WorkOrder',    target: 'obj:QualityCheck', label: '触发' },
    { id: 'e6',  source: 'obj:Material',     target: 'obj:Supplier',     label: '来自' },
    { id: 'e7',  source: 'obj:Material',     target: 'obj:Warehouse',    label: '存放' },
    { id: 'e8',  source: 'obj:BOM',          target: 'obj:Material',     label: '包含' },
    { id: 'e9',  source: 'obj:BOM',          target: 'obj:Product',      label: '对应' },
    { id: 'e10', source: 'obj:Event',        target: 'obj:WorkOrder',    label: '关联' },
    { id: 'e11', source: 'obj:Event',        target: 'obj:Equipment',    label: '涉及' },
    { id: 'e12', source: 'obj:QualityCheck', target: 'obj:Product',      label: '检验' },
  ],
};

// TODO: 删除 — 仅用于无后端时本地预览
const MOCK_QUERY_RESULTS: Record<string, OntologyQueryResult> = {
  'obj:WorkOrder': {
    object_type: { api_name: 'WorkOrder', display_name: '生产工单', mcp_tool: 'query_work_orders', mcp_detail_tool: 'get_work_order', source_system: 'MES', description: '生产制造执行系统中的工单记录' },
    instances: [
      { id: 'MO-2026-0101', status: '进行中', product: 'A320发动机舱', qty: 12, due: '2026-05-25' },
      { id: 'MO-2026-0102', status: '待开始', product: 'B737尾翼组件', qty: 6, due: '2026-05-28' },
      { id: 'MO-2026-0098', status: '已完成', product: 'C919机身蒙皮', qty: 24, due: '2026-05-18' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 MES 生产工单表', mcp_tool: 'query_work_orders', timestamp: Date.now() }],
  },
  'obj:Material': {
    object_type: { api_name: 'Material', display_name: '物料', mcp_tool: 'query_materials', mcp_detail_tool: 'get_material', source_system: 'ERP', description: 'ERP 系统物料主数据' },
    instances: [
      { id: 'MAT-3301', name: '铝合金板 2024-T3', stock: 0, unit: 'kg', status: '缺货' },
      { id: 'MAT-3302', name: '钛合金紧固件 M8', stock: 1240, unit: '个', status: '充足' },
      { id: 'MAT-3303', name: '碳纤维预浸料', stock: 85, unit: 'm²', status: '低库存' },
      { id: 'MAT-3304', name: '铝合金型材 6061', stock: 320, unit: 'kg', status: '充足' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 ERP 物料库存', mcp_tool: 'query_materials', timestamp: Date.now() }],
  },
  'obj:Equipment': {
    object_type: { api_name: 'Equipment', display_name: '设备', mcp_tool: 'query_equipment', mcp_detail_tool: 'get_equipment', source_system: 'CMMS', description: '设备维护管理系统资产记录' },
    instances: [
      { id: 'EQ-201', name: '五轴数控铣床', status: '运行中', location: '1号车间', lastMaint: '2026-04-10' },
      { id: 'EQ-202', name: '激光切割机 #3', status: '维修中', location: '2号车间', lastMaint: '2026-05-15' },
      { id: 'EQ-205', name: '自动铆接机', status: '运行中', location: '3号车间', lastMaint: '2026-03-28' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 CMMS 设备台账', mcp_tool: 'query_equipment', timestamp: Date.now() }],
  },
  'obj:Supplier': {
    object_type: { api_name: 'Supplier', display_name: '供应商', mcp_tool: 'query_suppliers', mcp_detail_tool: 'get_supplier', source_system: 'SRM', description: '供应商关系管理系统' },
    instances: [
      { id: 'SUP-001', name: '中铝航空材料', level: 'A', category: '金属材料', contact: '张经理' },
      { id: 'SUP-008', name: '宝钛集团', level: 'A', category: '钛合金', contact: '李总' },
      { id: 'SUP-015', name: '光威复材', level: 'B', category: '碳纤维', contact: '王工' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 SRM 供应商数据', mcp_tool: 'query_suppliers', timestamp: Date.now() }],
  },
  'obj:Event': {
    object_type: { api_name: 'Event', display_name: '事件', mcp_tool: 'query_events', mcp_detail_tool: 'get_event', source_system: 'EventBus', description: '业务事件中心记录' },
    instances: [
      { id: 'EVT-4401', type: '物料缺货', severity: 'P1', status: '处理中', occurred: '2026-05-19 09:12' },
      { id: 'EVT-4402', type: '设备告警', severity: 'P2', status: '待处理', occurred: '2026-05-19 14:30' },
      { id: 'EVT-4398', type: '工单延期', severity: 'P2', status: '已关闭', occurred: '2026-05-18 16:45' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询事件总线记录', mcp_tool: 'query_events', timestamp: Date.now() }],
  },
  'obj:Employee': {
    object_type: { api_name: 'Employee', display_name: '员工', mcp_tool: 'query_employees', mcp_detail_tool: 'get_employee', source_system: 'HR', description: '人力资源系统人员数据' },
    instances: [
      { id: 'EMP-1021', name: '陈志远', role: '工艺工程师', dept: '制造工程部', workOrders: 3 },
      { id: 'EMP-1034', name: '刘晓明', role: '质检员', dept: '品质保证部', workOrders: 5 },
      { id: 'EMP-1056', name: '赵建国', role: '班组长', dept: '总装车间', workOrders: 8 },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 HR 人员档案', mcp_tool: 'query_employees', timestamp: Date.now() }],
  },
  'obj:Product': {
    object_type: { api_name: 'Product', display_name: '成品', mcp_tool: 'query_products', mcp_detail_tool: 'get_product', source_system: 'PLM', description: '产品生命周期管理系统' },
    instances: [
      { id: 'PRD-A320-01', name: 'A320 发动机舱组件', version: 'Rev.C', status: '量产', customer: '空客' },
      { id: 'PRD-B737-03', name: 'B737 尾翼组件', version: 'Rev.A', status: '试制', customer: '波音' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 PLM 产品数据', mcp_tool: 'query_products', timestamp: Date.now() }],
  },
  'obj:BOM': {
    object_type: { api_name: 'BOM', display_name: 'BOM清单', mcp_tool: 'query_bom', mcp_detail_tool: 'get_bom', source_system: 'PLM', description: '物料清单，定义产品组成结构' },
    instances: [
      { id: 'BOM-A320-01', product: 'A320发动机舱', revision: 'Rev.C', items: 47, status: '已发布' },
      { id: 'BOM-B737-03', product: 'B737尾翼组件', revision: 'Rev.A', items: 23, status: '草稿' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 PLM BOM 结构', mcp_tool: 'query_bom', timestamp: Date.now() }],
  },
  'obj:Warehouse': {
    object_type: { api_name: 'Warehouse', display_name: '仓库', mcp_tool: 'query_warehouses', mcp_detail_tool: 'get_warehouse', source_system: 'WMS', description: '仓储管理系统库位数据' },
    instances: [
      { id: 'WH-01', name: '原材料仓', capacity: '1200㎡', utilization: '78%', location: 'A区' },
      { id: 'WH-02', name: '半成品仓', capacity: '800㎡', utilization: '62%', location: 'B区' },
      { id: 'WH-03', name: '成品仓', capacity: '600㎡', utilization: '45%', location: 'C区' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 WMS 仓库信息', mcp_tool: 'query_warehouses', timestamp: Date.now() }],
  },
  'obj:QualityCheck': {
    object_type: { api_name: 'QualityCheck', display_name: '质检单', mcp_tool: 'query_quality_checks', mcp_detail_tool: 'get_quality_check', source_system: 'QMS', description: '质量管理系统检验记录' },
    instances: [
      { id: 'QC-2026-0301', workOrder: 'MO-2026-0098', result: '合格', inspector: '刘晓明', date: '2026-05-18' },
      { id: 'QC-2026-0302', workOrder: 'MO-2026-0101', result: '待检', inspector: '—', date: '—' },
      { id: 'QC-2026-0298', workOrder: 'MO-2026-0097', result: '不合格', inspector: '刘晓明', date: '2026-05-17' },
    ],
    query_trace: [{ step: 1, action: 'query', description: '查询 QMS 检验记录', mcp_tool: 'query_quality_checks', timestamp: Date.now() }],
  },
};

function isGraphData(value: unknown): value is GraphData {
  return Boolean(
    value &&
    typeof value === 'object' &&
    Array.isArray((value as GraphData).nodes) &&
    Array.isArray((value as GraphData).edges),
  );
}

export function useOntologyGraph() {
  const [selectedNodeIds, setSelectedNodeIds] = useState<string[]>([]);
  const [activeNodeIds, setActiveNodeIds] = useState<string[]>([]);
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], edges: [] });
  const [loading, setLoading] = useState(true);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [queryResult, setQueryResult] = useState<OntologyQueryResult | null>(null);
  const [querying, setQuerying] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function loadGraph() {
      setLoading(true);
      try {
        const response = await fetch(`${ONTOLOGY_API}/graph`);
        const payload = await response.json().catch(() => null) as
          | GraphData
          | { detail?: string }
          | null;

        if (!response.ok) {
          throw new Error(
            (payload && typeof payload === 'object' && 'detail' in payload && payload.detail) ||
              `图谱接口请求失败（${response.status}）`,
          );
        }

        const data: GraphData = isGraphData(payload)
          ? payload
          : { nodes: [], edges: [] };

        if (!cancelled) {
          setGraphData(data);
          setGraphError(null);
        }
      } catch (err) {
        console.warn('Failed to fetch ontology graph, using mock data:', err);
        if (!cancelled) {
          setGraphData(MOCK_GRAPH_DATA);
          setGraphError(null);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void loadGraph();

    return () => {
      cancelled = true;
    };
  }, []);

  const neighborMap = useMemo(() => {
    const map = new Map<string, Set<string>>();
    for (const edge of graphData.edges) {
      if (!map.has(edge.source)) map.set(edge.source, new Set());
      if (!map.has(edge.target)) map.set(edge.target, new Set());
      map.get(edge.source)!.add(edge.target);
      map.get(edge.target)!.add(edge.source);
    }
    return map;
  }, [graphData.edges]);

  const expandWithNeighbors = useCallback((nodeIds: string[]) => {
    const expanded = new Set(nodeIds);
    for (const id of nodeIds) {
      const neighbors = neighborMap.get(id);
      if (neighbors) for (const n of neighbors) expanded.add(n);
    }
    return expanded;
  }, [neighborMap]);

  const connectedEdgeIds = useCallback((nodeIdSet: Set<string>) => {
    return graphData.edges
      .filter((e) => nodeIdSet.has(e.source) && nodeIdSet.has(e.target))
      .map((e) => e.id);
  }, [graphData.edges]);

  const highlightNodes = useCallback((nodeIds: string[]) => {
    const expanded = expandWithNeighbors(nodeIds);
    setSelectedNodeIds(nodeIds);
    const neighborOnly = [...expanded].filter((id) => !nodeIds.includes(id));
    const edgeIds = connectedEdgeIds(expanded);
    setActiveNodeIds([...neighborOnly, ...edgeIds]);
  }, [expandWithNeighbors, connectedEdgeIds]);

  const highlightNodeWithNeighbors = useCallback((nodeId: string) => {
    const neighbors = neighborMap.get(nodeId) ?? new Set<string>();
    const allNodes = new Set([nodeId, ...neighbors]);
    setSelectedNodeIds([nodeId]);
    const edgeIds = connectedEdgeIds(allNodes);
    setActiveNodeIds([...neighbors, ...edgeIds]);
  }, [neighborMap, connectedEdgeIds]);

  const clearHighlight = useCallback(() => {
    setSelectedNodeIds([]);
    setActiveNodeIds([]);
    setQueryResult(null);
  }, []);

  const queryInstances = useCallback(async (objectTypeRid: string, params: Record<string, unknown> = {}) => {
    setQuerying(true);
    setQueryResult(null);
    try {
      const resp = await fetch(`${ONTOLOGY_API}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ object_type_rid: objectTypeRid, params }),
      });
      if (!resp.ok) throw new Error(`${resp.status}`);
      const data: OntologyQueryResult = await resp.json();
      setQueryResult(data);
      return data;
    } catch {
      const mock = MOCK_QUERY_RESULTS[objectTypeRid] ?? null;
      setQueryResult(mock);
      return mock;
    } finally {
      setQuerying(false);
    }
  }, []);

  return {
    graphData,
    loading,
    graphError,
    selections: selectedNodeIds,
    actives: activeNodeIds,
    highlightNodes,
    highlightNodeWithNeighbors,
    expandWithNeighbors,
    clearHighlight,
    queryInstances,
    queryResult,
    querying,
  };
}
