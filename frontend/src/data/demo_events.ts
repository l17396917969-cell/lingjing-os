import type { EventInstance, SubwayNode } from '@/types/app';

function makeNodes(
  templates: SubwayNode[],
  completedCount: number,
  inProgressIndex?: number,
): SubwayNode[] {
  return templates.map((t, i) => ({
    ...t,
    status:
      i < completedCount
        ? 'completed'
        : i === (inProgressIndex ?? completedCount)
          ? 'in-progress'
          : 'pending',
  }));
}

// ── material-shortage ──────────────────────────────────────────────
const msTemplate: SubwayNode[] = [
  { id: 'detect', label: '检测缺料', system: 'WMS', status: 'pending' },
  { id: 'analyze', label: '影响分析', system: 'MES', status: 'pending' },
  { id: 'approve', label: '审批补货', system: 'WMS', status: 'pending' },
  { id: 'order', label: '创建采购单', system: 'WMS', status: 'pending' },
  { id: 'receive', label: '到货入库', system: 'WMS', status: 'pending' },
];

// ── production-orders ─────────────────────────────────────────────
const poTemplate: SubwayNode[] = [
  { id: 'create', label: '工单创建', system: 'MES', status: 'pending' },
  { id: 'bom', label: 'BOM展开', system: 'MES', status: 'pending' },
  { id: 'material', label: '物料准备', system: 'WMS', status: 'pending' },
  { id: 'produce', label: '生产执行', system: 'MES', status: 'pending' },
  { id: 'complete', label: '完工入库', system: 'WMS', status: 'pending' },
];

// ── stock-monitor ─────────────────────────────────────────────────
const smTemplate: SubwayNode[] = [
  { id: 'scan', label: '库存扫描', system: 'WMS', status: 'pending' },
  { id: 'check', label: '阈值检查', system: 'WMS', status: 'pending' },
  { id: 'alert', label: '预警通知', system: 'WMS', status: 'pending' },
  { id: 'plan', label: '补货计划', system: 'WMS', status: 'pending' },
  { id: 'execute', label: '执行补货', system: 'WMS', status: 'pending' },
];

// ── supplier-mgmt ─────────────────────────────────────────────────
const supTemplate: SubwayNode[] = [
  { id: 'list', label: '供应商查询', system: 'WMS', status: 'pending' },
  { id: 'evaluate', label: '供应商评估', system: 'WMS', status: 'pending' },
  { id: 'select', label: '供应商选择', system: 'WMS', status: 'pending' },
  { id: 'contract', label: '合同签订', system: 'WMS', status: 'pending' },
  { id: 'monitor', label: '绩效监控', system: 'WMS', status: 'pending' },
];

// ── purchase-restock ──────────────────────────────────────────────
const prTemplate: SubwayNode[] = [
  { id: 'shortage', label: '短缺确认', system: 'WMS', status: 'pending' },
  { id: 'supplier', label: '供应商匹配', system: 'WMS', status: 'pending' },
  { id: 'create-po', label: '创建采购单', system: 'WMS', status: 'pending' },
  { id: 'approve-po', label: '采购审批', system: 'WMS', status: 'pending' },
  { id: 'receive', label: '到货验收', system: 'WMS', status: 'pending' },
];

export const demoEvents: EventInstance[] = [
  // ── material-shortage: 基于 InvenTree 真实低库存数据 ──────────────
  {
    id: 'EVT-shortage-crystal',
    appId: 'material-shortage',
    title: 'Crystal 32.768kHz SMD 库存为零 — 紧急缺料',
    timestamp: '2026-03-29T09:15:00+08:00',
    priority: 'high',
    fields: {
      PartDefinition: [
        { api_name: 'name', display_name: '零件名称', data_type: 'DT_STRING', value: 'Crystal 32.768kHz SMD' },
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 0 },
        { api_name: 'minimum_stock', display_name: '最低库存', data_type: 'DT_INT64', value: 50 },
      ],
      MaterialShortageRecord: [
        { api_name: 'shortage', display_name: '短缺数量', data_type: 'DT_INT64', value: 50 },
        { api_name: 'severity', display_name: '严重等级', data_type: 'DT_STRING', value: 'CRITICAL' },
      ],
    },
    subwayMap: { nodes: makeNodes(msTemplate, 1) },
  },
  {
    id: 'EVT-shortage-nrf52840',
    appId: 'material-shortage',
    title: 'IC nRF52840 Module 零库存 — 影响 RF Gateway Board',
    timestamp: '2026-03-29T09:30:00+08:00',
    priority: 'high',
    fields: {
      PartDefinition: [
        { api_name: 'name', display_name: '零件名称', data_type: 'DT_STRING', value: 'IC nRF52840 Module' },
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 0 },
        { api_name: 'minimum_stock', display_name: '最低库存', data_type: 'DT_INT64', value: 20 },
      ],
      ManufacturingOrder: [
        { api_name: 'ref', display_name: '受影响工单', data_type: 'DT_STRING', value: 'MO-2026-0401' },
        { api_name: 'product', display_name: '产品', data_type: 'DT_STRING', value: 'RF Gateway Board' },
      ],
    },
    subwayMap: { nodes: makeNodes(msTemplate, 2) },
  },
  {
    id: 'EVT-shortage-atmega',
    appId: 'material-shortage',
    title: 'IC ATmega328P 库存不足 — 仅剩 8 件',
    timestamp: '2026-03-29T10:00:00+08:00',
    priority: 'medium',
    fields: {
      PartDefinition: [
        { api_name: 'name', display_name: '零件名称', data_type: 'DT_STRING', value: 'IC ATmega328P' },
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 8 },
        { api_name: 'minimum_stock', display_name: '最低库存', data_type: 'DT_INT64', value: 50 },
      ],
      MaterialShortageRecord: [
        { api_name: 'shortage', display_name: '短缺数量', data_type: 'DT_INT64', value: 42 },
        { api_name: 'severity', display_name: '严重等级', data_type: 'DT_STRING', value: 'LOW' },
      ],
    },
    subwayMap: { nodes: makeNodes(msTemplate, 3) },
  },
  {
    id: 'EVT-shortage-esp32',
    appId: 'material-shortage',
    title: 'IC ESP32-WROOM-32 低于安全库存',
    timestamp: '2026-03-29T10:20:00+08:00',
    priority: 'medium',
    fields: {
      PartDefinition: [
        { api_name: 'name', display_name: '零件名称', data_type: 'DT_STRING', value: 'IC ESP32-WROOM-32' },
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 22 },
        { api_name: 'minimum_stock', display_name: '最低库存', data_type: 'DT_INT64', value: 30 },
      ],
      MaterialShortageRecord: [
        { api_name: 'shortage', display_name: '短缺数量', data_type: 'DT_INT64', value: 8 },
        { api_name: 'severity', display_name: '严重等级', data_type: 'DT_STRING', value: 'LOW' },
      ],
    },
    subwayMap: { nodes: makeNodes(msTemplate, 2) },
  },
  {
    id: 'EVT-shortage-cap10uf',
    appId: 'material-shortage',
    title: 'Capacitor 10μF 0603 库存低于阈值',
    timestamp: '2026-03-29T08:45:00+08:00',
    priority: 'medium',
    fields: {
      PartDefinition: [
        { api_name: 'name', display_name: '零件名称', data_type: 'DT_STRING', value: 'Capacitor 10μF 0603' },
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 80 },
        { api_name: 'minimum_stock', display_name: '最低库存', data_type: 'DT_INT64', value: 200 },
      ],
      MaterialShortageRecord: [
        { api_name: 'shortage', display_name: '短缺数量', data_type: 'DT_INT64', value: 120 },
        { api_name: 'severity', display_name: '严重等级', data_type: 'DT_STRING', value: 'LOW' },
      ],
    },
    subwayMap: { nodes: makeNodes(msTemplate, 4) },
  },
  {
    id: 'EVT-shortage-l298n',
    appId: 'material-shortage',
    title: 'IC L298N PowerSO20 短缺 — 影响 Motor Driver Board',
    timestamp: '2026-03-29T11:00:00+08:00',
    priority: 'medium',
    fields: {
      PartDefinition: [
        { api_name: 'name', display_name: '零件名称', data_type: 'DT_STRING', value: 'IC L298N PowerSO20' },
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 12 },
        { api_name: 'minimum_stock', display_name: '最低库存', data_type: 'DT_INT64', value: 20 },
      ],
      ManufacturingOrder: [
        { api_name: 'ref', display_name: '受影响工单', data_type: 'DT_STRING', value: 'MO-2026-0201' },
        { api_name: 'product', display_name: '产品', data_type: 'DT_STRING', value: 'Motor Driver Board' },
      ],
    },
    subwayMap: { nodes: makeNodes(msTemplate, 1) },
  },
  {
    id: 'EVT-shortage-pcbx200',
    appId: 'material-shortage',
    title: 'PCB-X200 零库存 — IoT Sensor Board 生产受阻',
    timestamp: '2026-03-29T08:00:00+08:00',
    priority: 'high',
    fields: {
      PartDefinition: [
        { api_name: 'name', display_name: '零件名称', data_type: 'DT_STRING', value: 'PCB-X200' },
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 0 },
        { api_name: 'minimum_stock', display_name: '最低库存', data_type: 'DT_INT64', value: 10 },
      ],
      ManufacturingOrder: [
        { api_name: 'ref', display_name: '受影响工单', data_type: 'DT_STRING', value: 'MO-2026-0102' },
        { api_name: 'product', display_name: '产品', data_type: 'DT_STRING', value: 'IoT Sensor Board' },
      ],
    },
    subwayMap: { nodes: makeNodes(msTemplate, 1) },
  },

  // ── production-orders: 基于 Dolibarr 真实工单数据 ─────────────────
  {
    id: 'EVT-mo-0043',
    appId: 'production-orders',
    title: 'MO-2026-0043 PCB Board X100 ×100 生产中',
    timestamp: '2026-03-29T08:00:00+08:00',
    priority: 'medium',
    fields: {
      ManufacturingOrder: [
        { api_name: 'ref', display_name: '工单号', data_type: 'DT_STRING', value: 'MO-2026-0043' },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'In Progress' },
        { api_name: 'qty', display_name: '计划数量', data_type: 'DT_INT64', value: 100 },
      ],
      Product: [
        { api_name: 'ref', display_name: '产品编码', data_type: 'DT_STRING', value: 'PCB-X100' },
        { api_name: 'label', display_name: '产品名称', data_type: 'DT_STRING', value: 'PCB Board X100' },
      ],
      BillOfMaterials: [
        { api_name: 'bom_ref', display_name: 'BOM', data_type: 'DT_STRING', value: 'BOM-X100-A' },
      ],
    },
    subwayMap: { nodes: makeNodes(poTemplate, 3) },
  },
  {
    id: 'EVT-mo-0201',
    appId: 'production-orders',
    title: 'MO-2026-0201 Motor Driver Board ×20 物料短缺',
    timestamp: '2026-03-29T09:00:00+08:00',
    priority: 'high',
    fields: {
      ManufacturingOrder: [
        { api_name: 'ref', display_name: '工单号', data_type: 'DT_STRING', value: 'MO-2026-0201' },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'In Progress' },
        { api_name: 'qty', display_name: '计划数量', data_type: 'DT_INT64', value: 20 },
      ],
      Product: [
        { api_name: 'ref', display_name: '产品编码', data_type: 'DT_STRING', value: 'PCB-X300' },
        { api_name: 'label', display_name: '产品名称', data_type: 'DT_STRING', value: 'Motor Driver Board' },
      ],
    },
    subwayMap: { nodes: makeNodes(poTemplate, 2) },
  },
  {
    id: 'EVT-mo-0102',
    appId: 'production-orders',
    title: 'MO-2026-0102 IoT Sensor Board ×30 等待物料',
    timestamp: '2026-03-29T10:30:00+08:00',
    priority: 'high',
    fields: {
      ManufacturingOrder: [
        { api_name: 'ref', display_name: '工单号', data_type: 'DT_STRING', value: 'MO-2026-0102' },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'In Progress' },
        { api_name: 'qty', display_name: '计划数量', data_type: 'DT_INT64', value: 30 },
      ],
      Product: [
        { api_name: 'ref', display_name: '产品编码', data_type: 'DT_STRING', value: 'PCB-X200' },
        { api_name: 'label', display_name: '产品名称', data_type: 'DT_STRING', value: 'IoT Sensor Board' },
      ],
    },
    subwayMap: { nodes: makeNodes(poTemplate, 2) },
  },
  {
    id: 'EVT-mo-0301',
    appId: 'production-orders',
    title: 'MO-2026-0301 Power Module ×40 生产进行中',
    timestamp: '2026-03-29T07:30:00+08:00',
    priority: 'low',
    fields: {
      ManufacturingOrder: [
        { api_name: 'ref', display_name: '工单号', data_type: 'DT_STRING', value: 'MO-2026-0301' },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'In Progress' },
        { api_name: 'qty', display_name: '计划数量', data_type: 'DT_INT64', value: 40 },
      ],
      Product: [
        { api_name: 'ref', display_name: '产品编码', data_type: 'DT_STRING', value: 'PCB-X400' },
        { api_name: 'label', display_name: '产品名称', data_type: 'DT_STRING', value: 'Power Module' },
      ],
    },
    subwayMap: { nodes: makeNodes(poTemplate, 3) },
  },

  // ── stock-monitor: 基于 InvenTree 库存阈值检查 ──────────────────
  {
    id: 'EVT-stock-critical-crystal',
    appId: 'stock-monitor',
    title: 'Crystal 32.768kHz SMD 零库存预警',
    timestamp: '2026-03-29T08:10:00+08:00',
    priority: 'high',
    fields: {
      StockLevel: [
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 0 },
        { api_name: 'minimum_stock', display_name: '安全库存', data_type: 'DT_INT64', value: 50 },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'CRITICAL' },
      ],
    },
    subwayMap: { nodes: makeNodes(smTemplate, 2) },
  },
  {
    id: 'EVT-stock-critical-nrf',
    appId: 'stock-monitor',
    title: 'IC nRF52840 Module 零库存预警',
    timestamp: '2026-03-29T08:12:00+08:00',
    priority: 'high',
    fields: {
      StockLevel: [
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 0 },
        { api_name: 'minimum_stock', display_name: '安全库存', data_type: 'DT_INT64', value: 20 },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'CRITICAL' },
      ],
    },
    subwayMap: { nodes: makeNodes(smTemplate, 2) },
  },
  {
    id: 'EVT-stock-low-esp32',
    appId: 'stock-monitor',
    title: 'IC ESP32-WROOM-32 库存偏低 (22/30)',
    timestamp: '2026-03-29T08:15:00+08:00',
    priority: 'medium',
    fields: {
      StockLevel: [
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 22 },
        { api_name: 'minimum_stock', display_name: '安全库存', data_type: 'DT_INT64', value: 30 },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'LOW' },
      ],
    },
    subwayMap: { nodes: makeNodes(smTemplate, 3) },
  },
  {
    id: 'EVT-stock-ok-cap100nf',
    appId: 'stock-monitor',
    title: 'Capacitor 100nF 0402 库存充足 (5400)',
    timestamp: '2026-03-29T08:20:00+08:00',
    priority: 'low',
    fields: {
      StockLevel: [
        { api_name: 'in_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 5400 },
        { api_name: 'minimum_stock', display_name: '安全库存', data_type: 'DT_INT64', value: 500 },
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'OK' },
      ],
    },
    subwayMap: { nodes: makeNodes(smTemplate, 5) },
  },

  // ── supplier-mgmt: 基于 InvenTree 供应商数据 ────────────────────
  {
    id: 'EVT-supplier-digikey',
    appId: 'supplier-mgmt',
    title: 'DigiKey 供应商评估完成',
    timestamp: '2026-03-28T16:00:00+08:00',
    priority: 'low',
    fields: {
      Supplier: [
        { api_name: 'name', display_name: '供应商', data_type: 'DT_STRING', value: 'DigiKey' },
        { api_name: 'category', display_name: '类别', data_type: 'DT_STRING', value: '电子元器件分销' },
      ],
    },
    subwayMap: { nodes: makeNodes(supTemplate, 5) },
  },
  {
    id: 'EVT-supplier-lcsc',
    appId: 'supplier-mgmt',
    title: 'LCSC Electronics ATmega328P 报价待确认',
    timestamp: '2026-03-29T11:30:00+08:00',
    priority: 'medium',
    fields: {
      Supplier: [
        { api_name: 'name', display_name: '供应商', data_type: 'DT_STRING', value: 'LCSC Electronics' },
      ],
      SupplierPart: [
        { api_name: 'part_name', display_name: '零件', data_type: 'DT_STRING', value: 'IC ATmega328P' },
        { api_name: 'price', display_name: '报价', data_type: 'DT_STRING', value: '¥15.80/件' },
      ],
    },
    subwayMap: { nodes: makeNodes(supTemplate, 2) },
  },
  {
    id: 'EVT-supplier-mouser',
    appId: 'supplier-mgmt',
    title: 'Mouser Electronics 紧急供货能力确认',
    timestamp: '2026-03-29T14:00:00+08:00',
    priority: 'high',
    fields: {
      Supplier: [
        { api_name: 'name', display_name: '供应商', data_type: 'DT_STRING', value: 'Mouser Electronics' },
      ],
      SupplierPart: [
        { api_name: 'part_name', display_name: '零件', data_type: 'DT_STRING', value: 'IC nRF52840 Module' },
        { api_name: 'lead_time', display_name: '交期', data_type: 'DT_STRING', value: '3-5 工作日' },
      ],
    },
    subwayMap: { nodes: makeNodes(supTemplate, 3) },
  },

  // ── purchase-restock: 基于 WMS 采购补货流程 ─────────────────────
  {
    id: 'EVT-po-atmega',
    appId: 'purchase-restock',
    title: 'IC ATmega328P 补货采购单已创建',
    timestamp: '2026-03-29T12:00:00+08:00',
    priority: 'high',
    fields: {
      PurchaseOrder: [
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'Pending' },
        { api_name: 'quantity', display_name: '采购数量', data_type: 'DT_INT64', value: 100 },
      ],
      Supplier: [
        { api_name: 'name', display_name: '供应商', data_type: 'DT_STRING', value: 'LCSC Electronics' },
      ],
      PartDefinition: [
        { api_name: 'name', display_name: '零件', data_type: 'DT_STRING', value: 'IC ATmega328P' },
        { api_name: 'current_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 8 },
      ],
    },
    subwayMap: { nodes: makeNodes(prTemplate, 3) },
  },
  {
    id: 'EVT-po-crystal',
    appId: 'purchase-restock',
    title: 'Crystal 32.768kHz SMD 紧急采购待审批',
    timestamp: '2026-03-29T13:00:00+08:00',
    priority: 'high',
    fields: {
      PurchaseOrder: [
        { api_name: 'status', display_name: '状态', data_type: 'DT_STRING', value: 'Pending Approval' },
        { api_name: 'quantity', display_name: '采购数量', data_type: 'DT_INT64', value: 200 },
      ],
      Supplier: [
        { api_name: 'name', display_name: '供应商', data_type: 'DT_STRING', value: 'DigiKey' },
      ],
      PartDefinition: [
        { api_name: 'name', display_name: '零件', data_type: 'DT_STRING', value: 'Crystal 32.768kHz SMD' },
        { api_name: 'current_stock', display_name: '当前库存', data_type: 'DT_INT64', value: 0 },
      ],
    },
    subwayMap: { nodes: makeNodes(prTemplate, 2) },
  },
];
