import type {
  CosmosNode,
  CosmosEdge,
  CosmosResponse,
  CosmosActionTypeSpec,
  AvailableAction,
  CosmosRole,
} from '@/hooks/useCosmos';

export const RISK_LABEL: Record<string, string> = {
  critical: '高危',
  watch: '关注',
  safe: '正常',
};

export const STATUS_STOCK_LABEL: Record<string, string> = {
  critical: '严重缺料',
  low: '低于安全线',
  ok: '充足',
};

export const STATUS_SUPPLY_LABEL: Record<string, string> = {
  no_supplier: '无在册供应商',
  single_source: '单一供应商',
  multi_source: '多供应商',
};

export const STATUS_RELIABILITY_LABEL: Record<string, string> = {
  preferred: '优选',
  normal: '常规',
  risky: '风险供应商',
};

export const STATUS_DELIVERY_LABEL: Record<string, string> = {
  overdue: '已逾期',
  at_risk: '高风险',
  tight: '交期紧张',
  safe: '正常',
};

export const STATUS_HEALTH_LABEL: Record<string, string> = {
  active: '运行中',
  idle: '空闲',
  maintenance: '保养中',
  offline: '已停机',
};

export const STATUS_PROGRESS_LABEL: Record<string, string> = {
  active: '进行中',
  blocked: '阻塞',
  pending: '待启',
  scheduled: '已排程',
  done: '完成',
};

export const ENTITY_TYPE_LABEL: Record<string, string> = {
  Material: '物料',
  Supplier: '供应商',
  ManufacturingOrder: '工单',
  SalesOrder: '销售订单',
  ProcessStep: '工序',
  ProcessRoute: '工艺路线',
  Equipment: '设备',
  PurchaseOrder: '采购单',
};

export const FIELD_LABEL: Record<string, string> = {
  spec: '规格',
  unit: '单位',
  category: '类目',
  safety_stock: '安全库存',
  current_stock: '当前库存',
  lead_time_days: '前置期(天)',
  description: '说明',
  tier: '等级',
  on_time_rate: '准时率',
  contact: '联系方式',
  registered_since: '在册起始',
  ref: '编号',
  customer: '客户',
  due_date: '交期',
  amount: '金额',
  priority: '优先级',
  product_family: '产品系列',
  status: '状态',
  qty_planned: '计划量',
  completeness_pct: '完成度',
  current_step: '当前工序',
  step_name: '工序名',
  duration_min: '工时(分)',
  skill_required: '技能要求',
  equipment: '所用设备',
  route_id: '路线编号',
  route_name: '工艺路线',
  governing_doc: '管控文档',
  version: '版本',
  valid_from: '生效时间',
  equipment_id: '设备编号',
  name: '名称',
  model: '型号',
  purchased_at: '采购时间',
  calibration_due: '下次校准',
  location: '位置',
  domain: '领域',
};

export const SKIPPED_KEYS = new Set([
  'api_name', 'group', 'derived', 'isCenter', 'nodeType',
  'risk_level', 'part_name', 'supplier_id',
]);

export const WORKBENCH_AVAILABLE_PATHS = new Set<string>([
  '/workbench/material-shortage',
  '/workbench/substitution-review',
]);

export const ACTION_NAVIGATE_HINT: Record<string, string> = {
  DispatchPurchase: '去下单',
  ApproveSubstitution: '去审批',
  ReplenishStock: '去拟订',
  RescheduleProduction: '去调整',
};

export const ROLE_VISIBLE_SCOPES: Record<string, Set<string>> = {
  procurement: new Set(['procurement']),
  engineer: new Set(['engineer']),
  planner: new Set(['planner']),
};

const FIELD_REASON_ZH: Record<string, string> = {
  'derived.status_stock': '当前库存状态不符合',
  'derived.status_supply': '该物料未挂在册供应商，无法直接下单',
  'derived.status_reliability': '供应商可靠性档位不符',
  'derived.status_progress': '工单当前状态不符',
  'derived.status_health': '设备状态不符',
  'derived.status_delivery': '交付状态不符',
  'has_link': '缺少必需关联（如供应商/替代件）',
  'data.api_name': '类型不匹配',
  'compound': '不满足综合条件',
};

export function buildDisabledHint(a: { disabled_reason: string | null }): string {
  const raw = a.disabled_reason || '';
  const m = raw.match(/前置条件不满足:\s*(.+)/);
  const fieldKey = m ? m[1].trim() : '';
  const zh = FIELD_REASON_ZH[fieldKey];
  if (zh) return zh;
  return raw || '前置条件不满足';
}

export function collectFields(data: Record<string, unknown>) {
  const out: { key: string; label: string; value: string }[] = [];
  for (const [k, v] of Object.entries(data)) {
    if (SKIPPED_KEYS.has(k)) continue;
    if (v === null || v === undefined || v === '') continue;
    if (typeof v === 'object') continue;
    const label = FIELD_LABEL[k] ?? k;
    out.push({ key: k, label, value: String(v) });
  }
  return out;
}

export interface StatusBadge {
  key: string;
  label: string;
  value: string;
  tone: 'critical' | 'watch' | 'safe';
}

export function collectStatusBadges(derived: CosmosNode['data']['derived']): StatusBadge[] {
  if (!derived) return [];
  const out: StatusBadge[] = [];
  if (derived.status_stock) {
    out.push({
      key: 'stock', label: '库存',
      value: STATUS_STOCK_LABEL[derived.status_stock] ?? derived.status_stock,
      tone: derived.status_stock === 'critical' ? 'critical'
        : derived.status_stock === 'low' ? 'watch' : 'safe',
    });
  }
  if (derived.status_supply) {
    out.push({
      key: 'supply', label: '供应',
      value: STATUS_SUPPLY_LABEL[derived.status_supply] ?? derived.status_supply,
      tone: derived.status_supply === 'no_supplier' ? 'critical'
        : derived.status_supply === 'single_source' ? 'watch' : 'safe',
    });
  }
  if (derived.status_reliability) {
    out.push({
      key: 'reliability', label: '可靠性',
      value: STATUS_RELIABILITY_LABEL[derived.status_reliability] ?? derived.status_reliability,
      tone: derived.status_reliability === 'risky' ? 'critical'
        : derived.status_reliability === 'normal' ? 'watch' : 'safe',
    });
  }
  if (derived.status_delivery) {
    out.push({
      key: 'delivery', label: '交付',
      value: STATUS_DELIVERY_LABEL[derived.status_delivery] ?? derived.status_delivery,
      tone: derived.status_delivery === 'overdue' || derived.status_delivery === 'at_risk' ? 'critical'
        : derived.status_delivery === 'tight' ? 'watch' : 'safe',
    });
  }
  if (derived.status_progress) {
    out.push({
      key: 'progress', label: '进度',
      value: STATUS_PROGRESS_LABEL[derived.status_progress] ?? derived.status_progress,
      tone: derived.status_progress === 'blocked' ? 'critical'
        : derived.status_progress === 'pending' ? 'watch' : 'safe',
    });
  }
  if (derived.status_health) {
    out.push({
      key: 'health', label: '设备',
      value: STATUS_HEALTH_LABEL[derived.status_health] ?? derived.status_health,
      tone: derived.status_health === 'maintenance' || derived.status_health === 'offline' ? 'critical'
        : derived.status_health === 'idle' ? 'watch' : 'safe',
    });
  }
  if (derived.calibration_overdue) {
    out.push({ key: 'cal', label: '校准', value: '已过期', tone: 'critical' });
  }
  return out;
}

// 工具：找中心节点
export function findCenterNode(data: CosmosResponse | null, centerId: string | null): CosmosNode | null {
  if (!data || !centerId) return null;
  return data.nodes.find((n) => n.id === centerId) ?? null;
}

// 工具：找指向中心的某类边（incoming）
export function findEdgesTargetingCenter(
  data: CosmosResponse | null,
  centerId: string | null,
  linkType: string,
): CosmosEdge[] {
  if (!data || !centerId) return [];
  return data.edges.filter((e) => e.target === centerId && e.label === linkType);
}

// 工具：找从中心出去的某类边（outgoing）
export function findEdgesFromCenter(
  data: CosmosResponse | null,
  centerId: string | null,
  linkType: string,
): CosmosEdge[] {
  if (!data || !centerId) return [];
  return data.edges.filter((e) => e.source === centerId && e.label === linkType);
}

// 工具：按 id 找节点
export function findNodeById(data: CosmosResponse | null, id: string): CosmosNode | null {
  if (!data) return null;
  return data.nodes.find((n) => n.id === id) ?? null;
}

// 按角色过滤可用动作
export function filterActionsByRole(
  actions: AvailableAction[],
  actionRegistry: Record<string, CosmosActionTypeSpec>,
  role: CosmosRole,
): AvailableAction[] {
  const visibleScopes = ROLE_VISIBLE_SCOPES[role];
  if (!visibleScopes) return actions;
  return actions.filter((a) => {
    const scope = actionRegistry[a.action_type_id]?.permission_scope;
    return scope ? visibleScopes.has(scope) : false;
  });
}
