import type { CosmosResponse, CosmosNode } from '@/hooks/useCosmos';
import type { CosmosRole } from '@/hooks/useCosmos';

interface Props {
  data: CosmosResponse | null;
  role: CosmosRole;
}

type Tone = 'neutral' | 'warn' | 'critical' | 'safe';

interface StatCard {
  key: string;
  label: string;
  value: number;
  tone: Tone;
  hint: string;
}

function countByApi(nodes: CosmosNode[], apiName: string): CosmosNode[] {
  return nodes.filter((n) => n.data?.api_name === apiName);
}

function buildBuyerCards(nodes: CosmosNode[]): StatCard[] {
  const materials = countByApi(nodes, 'Material');
  const shortageMaterials = materials.filter(
    (n) => n.data?.derived?.status_stock === 'critical' || n.data?.derived?.status_stock === 'low',
  );
  const riskySuppliers = countByApi(nodes, 'Supplier').filter(
    (n) => n.data?.derived?.status_reliability === 'risky',
  );
  return [
    {
      key: 'materials',
      label: '在管物料',
      value: materials.length,
      tone: 'neutral',
      hint: '采购口径',
    },
    {
      key: 'shortage',
      label: '紧急缺料',
      value: shortageMaterials.length,
      tone: shortageMaterials.length > 0 ? 'critical' : 'safe',
      hint: '库存低于安全线',
    },
    {
      key: 'risky-supplier',
      label: '风险供应商',
      value: riskySuppliers.length,
      tone: riskySuppliers.length > 0 ? 'warn' : 'safe',
      hint: '准时率<85% 或风险标记',
    },
  ];
}

function buildEngineerCards(nodes: CosmosNode[]): StatCard[] {
  const routes = countByApi(nodes, 'ProcessRoute');
  const blockedMOIds = new Set(
    countByApi(nodes, 'ManufacturingOrder')
      .filter((n) => n.data?.derived?.status_progress === 'blocked')
      .map((n) => n.id),
  );
  const criticalMaterials = countByApi(nodes, 'Material').filter(
    (n) => n.data?.derived?.risk_tier === 'critical',
  );
  const maintenanceEquip = countByApi(nodes, 'Equipment').filter(
    (n) => n.data?.derived?.status_health === 'maintenance',
  );
  return [
    {
      key: 'routes',
      label: '在管工艺路线',
      value: routes.length,
      tone: 'neutral',
      hint: '工艺口径',
    },
    {
      key: 'critical-materials',
      label: '关键缺料',
      value: criticalMaterials.length,
      tone: criticalMaterials.length > 0 ? 'critical' : 'safe',
      hint: blockedMOIds.size > 0 ? `阻塞工单 ${blockedMOIds.size}` : '影响工艺执行',
    },
    {
      key: 'maintenance-equip',
      label: '保养中设备',
      value: maintenanceEquip.length,
      tone: maintenanceEquip.length > 0 ? 'warn' : 'safe',
      hint: '影响工序排程',
    },
  ];
}

function buildPlannerCards(nodes: CosmosNode[]): StatCard[] {
  const activeMOs = countByApi(nodes, 'ManufacturingOrder').filter(
    (n) => n.data?.derived?.status_progress === 'active',
  );
  const blockedMOs = countByApi(nodes, 'ManufacturingOrder').filter(
    (n) => n.data?.derived?.status_progress === 'blocked',
  );
  const tightSOs = countByApi(nodes, 'SalesOrder').filter((n) => {
    const s = n.data?.derived?.status_delivery;
    return s === 'tight' || s === 'at_risk' || s === 'overdue';
  });
  return [
    {
      key: 'active-mos',
      label: '在制工单',
      value: activeMOs.length,
      tone: 'neutral',
      hint: '调度口径',
    },
    {
      key: 'blocked-mos',
      label: '阻塞工单',
      value: blockedMOs.length,
      tone: blockedMOs.length > 0 ? 'critical' : 'safe',
      hint: '需重排或解阻',
    },
    {
      key: 'tight-sos',
      label: '交付吃紧订单',
      value: tightSOs.length,
      tone: tightSOs.length > 0 ? 'warn' : 'safe',
      hint: '逾期/临期/有阻塞',
    },
  ];
}

function buildAdminCards(nodes: CosmosNode[], data: CosmosResponse): StatCard[] {
  const totalNodes = data._meta.node_count ?? nodes.length;
  const criticalPathCount = data.critical_paths.length;
  const criticalNodes = nodes.filter((n) => n.data?.derived?.risk_tier === 'critical');
  return [
    {
      key: 'total',
      label: '在管对象',
      value: totalNodes,
      tone: 'neutral',
      hint: `关系 ${data._meta.edge_count ?? data.edges.length}`,
    },
    {
      key: 'paths',
      label: '关键路径',
      value: criticalPathCount,
      tone: criticalPathCount > 0 ? 'warn' : 'safe',
      hint: '风险传导链',
    },
    {
      key: 'critical-nodes',
      label: '高危节点',
      value: criticalNodes.length,
      tone: criticalNodes.length > 0 ? 'critical' : 'safe',
      hint: '需立即处置',
    },
  ];
}

function buildCardsForRole(role: CosmosRole, data: CosmosResponse): StatCard[] {
  const nodes = data.nodes;
  switch (role) {
    case 'procurement':
      return buildBuyerCards(nodes);
    case 'engineer':
      return buildEngineerCards(nodes);
    case 'planner':
      return buildPlannerCards(nodes);
    case 'admin':
    case 'all':
    default:
      return buildAdminCards(nodes, data);
  }
}

export default function CosmosStatsCards({ data, role }: Props) {
  if (!data) return null;
  const cards = buildCardsForRole(role, data);

  return (
    <div className="pj-cosmos-stats">
      {cards.map((c) => (
        <div key={c.key} className={`pj-cosmos-stat-card pj-cosmos-stat-${c.tone}`}>
          <div className="pj-cosmos-stat-label">{c.label}</div>
          <div className="pj-cosmos-stat-value">{c.value}</div>
          <div className="pj-cosmos-stat-hint">{c.hint}</div>
        </div>
      ))}
    </div>
  );
}
