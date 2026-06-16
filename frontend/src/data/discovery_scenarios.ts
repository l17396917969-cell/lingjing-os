import type { AIDiscovery } from '@/types/discovery'
import type { SubwayNode } from '@/types/app'

function makeNodes(
  templates: SubwayNode[],
  completedCount: number,
  inProgressIndex?: number,
): SubwayNode[] {
  return templates.map((t, i) => ({
    ...t,
    status:
      i < completedCount
        ? 'completed' as const
        : i === (inProgressIndex ?? completedCount)
          ? 'in-progress' as const
          : 'pending' as const,
  }));
}

const shortageTemplate: SubwayNode[] = [
  { id: 'scan', label: '库存扫描', system: 'WMS', status: 'pending' },
  { id: 'cross-check', label: 'BOM交叉检查', system: 'MES', status: 'pending' },
  { id: 'alert', label: '触发预警', system: 'WMS', status: 'pending' },
  { id: 'restock', label: '补货执行', system: 'WMS', status: 'pending' },
  { id: 'verify', label: '到货验证', system: 'WMS', status: 'pending' },
];

const bomTemplate: SubwayNode[] = [
  { id: 'list-mo', label: '工单查询', system: 'MES', status: 'pending' },
  { id: 'expand-bom', label: 'BOM展开', system: 'MES', status: 'pending' },
  { id: 'check-stock', label: '库存核对', system: 'WMS', status: 'pending' },
  { id: 'gap-analysis', label: '缺口分析', system: 'MES', status: 'pending' },
  { id: 'action', label: '执行补货', system: 'WMS', status: 'pending' },
];

export interface DiscoveryScenario {
  id: string
  keywords: string[]
  discovery: AIDiscovery
}

export const discoveryScenarios: DiscoveryScenario[] = [
  {
    id: 'shortage-analysis',
    keywords: ['缺料', '短缺', '库存', '低库存', '零件', '物料', '缺件', 'shortage', 'stock', 'inventory'],
    discovery: {
      lines: [
        { text: '正在扫描 WMS 库存数据...', type: 'info' },
        { text: '检测到 15 个零件低于安全库存阈值', type: 'info', highlightNodes: ['PartDefinition'] },
        { text: 'Crystal 32.768kHz: in_stock=0 → CRITICAL', type: 'analysis', highlightNodes: ['PartDefinition', 'StockLevel'] },
        { text: 'IC nRF52840 Module: in_stock=0 → CRITICAL', type: 'analysis', highlightNodes: ['PartDefinition', 'StockLevel'] },
        { text: '交叉检查 MES 在制工单 BOM 需求...', type: 'analysis', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder'] },
        { text: 'MO-2026-0043 (PCB Board X100 ×100) 需 Crystal ×100', type: 'discovery', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: 'MO-2026-0401 (RF Gateway Board ×15) 需 nRF52840 ×15', type: 'discovery', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: '影响工单: 4 个 | 缺料零件: 7 个 | 风险等级: 高', type: 'analysis', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: '建议: 创建物料短缺预警应用', type: 'discovery', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: 'MATCH (p:Part)-[:hasStock]->(s:StockLevel)', type: 'cypher', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: 'WHERE s.in_stock < p.minimum_stock', type: 'cypher', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: 'MATCH (mo:ManufacturingOrder)-[:usesBOM]->(bom)-[:requiresPart]->(p)', type: 'cypher', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: 'RETURN p.name, s.in_stock, mo.ref, bom.label', type: 'cypher', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
        { text: '✓ 新事件应用已生成: 物料短缺预警', type: 'discovery', highlightNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'] },
      ],
      cypherQuery:
        "MATCH (p:Part)-[:hasStock]->(s:StockLevel)\nWHERE s.in_stock < p.minimum_stock\nMATCH (mo:ManufacturingOrder)-[:usesBOM]->(bom)-[:requiresPart]->(p)\nRETURN p.name, s.in_stock, mo.ref, bom.label",
      generatedApp: {
        id: 'shortage-alert',
        name: '物料短缺预警',
        icon: 'package-search',
        color: 'red',
        badge: 7,
        ontologyNodes: ['PartDefinition', 'StockLevel', 'ManufacturingOrder', 'BillOfMaterials'],
        subwayMap: {
          nodes: [
            { id: 'scan', label: '库存扫描', system: 'WMS', status: 'completed' },
            { id: 'cross-check', label: 'BOM交叉检查', system: 'MES', status: 'completed' },
            { id: 'alert', label: '触发预警', system: 'WMS', status: 'in-progress' },
            { id: 'restock', label: '补货执行', system: 'WMS', status: 'pending' },
            { id: 'verify', label: '到货验证', system: 'WMS', status: 'pending' },
          ],
        },
      },
      presetEvents: [
        {
          id: 'EVT-shortage-discovery-001',
          appId: 'shortage-alert',
          title: 'Crystal 32.768kHz 零库存影响 4 个在制工单',
          timestamp: '2026-03-29T09:00:00+08:00',
          priority: 'high',
          fields: {
            PartDefinition: [
              { api_name: 'name', display_name: '零件', data_type: 'DT_STRING', value: 'Crystal 32.768kHz SMD' },
              { api_name: 'in_stock', display_name: '库存', data_type: 'DT_INT64', value: 0 },
            ],
            ManufacturingOrder: [
              { api_name: 'affected_count', display_name: '受影响工单', data_type: 'DT_INT64', value: 4 },
              { api_name: 'total_demand', display_name: '总需求量', data_type: 'DT_INT64', value: 280 },
            ],
          },
          subwayMap: { nodes: makeNodes(shortageTemplate, 2) },
        },
      ],
    },
  },
  {
    id: 'bom-gap',
    keywords: ['BOM', '物料清单', '工单', '生产', '制造', '产品', '工序', 'production', 'manufacturing', 'order'],
    discovery: {
      lines: [
        { text: '正在扫描 MES 在制工单...', type: 'info' },
        { text: '发现 9 个在制工单 (Validated)，2 个草稿工单 (Draft)', type: 'info', highlightNodes: ['ManufacturingOrder'] },
        { text: '展开 BOM-X100-A: 含 12 种组件', type: 'analysis', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials'] },
        { text: '交叉检查 WMS 库存: 3 种组件库存不足', type: 'analysis', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition'] },
        { text: 'Resistor 10kΩ 0603: 需 500 / 有 0 → 缺口 500', type: 'discovery', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
        { text: 'Capacitor 10μF 0603: 需 200 / 有 80 → 缺口 120', type: 'discovery', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
        { text: '建议: 创建 BOM 缺口分析应用', type: 'discovery', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
        { text: 'MATCH (mo:ManufacturingOrder)-[:usesBOM]->(bom:BOM)-[:hasLine]->(line)', type: 'cypher', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
        { text: 'MATCH (line)-[:requiresPart]->(p:Part)-[:hasStock]->(s)', type: 'cypher', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
        { text: 'WHERE line.qty * mo.qty > s.in_stock', type: 'cypher', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
        { text: 'RETURN mo.ref, p.name, line.qty * mo.qty AS needed, s.in_stock', type: 'cypher', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
        { text: '✓ 新事件应用已生成: BOM 缺口分析', type: 'discovery', highlightNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'] },
      ],
      cypherQuery:
        "MATCH (mo:ManufacturingOrder)-[:usesBOM]->(bom:BOM)-[:hasLine]->(line)\nMATCH (line)-[:requiresPart]->(p:Part)-[:hasStock]->(s)\nWHERE line.qty * mo.qty > s.in_stock\nRETURN mo.ref, p.name, line.qty * mo.qty AS needed, s.in_stock",
      generatedApp: {
        id: 'bom-gap-analysis',
        name: 'BOM 缺口分析',
        icon: 'cpu',
        color: 'cyan',
        badge: 3,
        ontologyNodes: ['ManufacturingOrder', 'BillOfMaterials', 'PartDefinition', 'StockLevel'],
        subwayMap: {
          nodes: [
            { id: 'list-mo', label: '工单查询', system: 'MES', status: 'completed' },
            { id: 'expand-bom', label: 'BOM展开', system: 'MES', status: 'completed' },
            { id: 'check-stock', label: '库存核对', system: 'WMS', status: 'in-progress' },
            { id: 'gap-analysis', label: '缺口分析', system: 'MES', status: 'pending' },
            { id: 'action', label: '执行补货', system: 'WMS', status: 'pending' },
          ],
        },
      },
      presetEvents: [
        {
          id: 'EVT-bom-gap-001',
          appId: 'bom-gap-analysis',
          title: 'MO-2026-0043 BOM 展开发现 3 种组件缺口',
          timestamp: '2026-03-29T10:00:00+08:00',
          priority: 'high',
          fields: {
            ManufacturingOrder: [
              { api_name: 'ref', display_name: '工单号', data_type: 'DT_STRING', value: 'MO-2026-0043' },
              { api_name: 'product', display_name: '产品', data_type: 'DT_STRING', value: 'PCB Board X100 ×100' },
            ],
            BillOfMaterials: [
              { api_name: 'bom_ref', display_name: 'BOM', data_type: 'DT_STRING', value: 'BOM-X100-A' },
              { api_name: 'gap_count', display_name: '缺口组件数', data_type: 'DT_INT64', value: 3 },
            ],
          },
          subwayMap: { nodes: makeNodes(bomTemplate, 3) },
        },
      ],
    },
  },
]

export function matchScenario(input: string): DiscoveryScenario | null {
  const normalizedInput = input.toLowerCase()
  let bestMatch: DiscoveryScenario | null = null
  let bestScore = 0

  for (const scenario of discoveryScenarios) {
    const score = scenario.keywords.filter((kw) =>
      normalizedInput.includes(kw.toLowerCase()),
    ).length
    if (score > bestScore) {
      bestScore = score
      bestMatch = scenario
    }
  }

  return bestMatch
}
