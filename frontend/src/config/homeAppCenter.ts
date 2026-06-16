import type { FactoryApp } from '@/types';
import type { HomeAppCategory, HomeAppItem } from '@/types/homepage';

interface StaticHomeAppDefinition {
  id: string;
  name: string;
  icon: string;
  color: string;
}

interface HomeAppCategoryDefinition {
  id: string;
  title: string;
  description: string;
  appIds: string[];
}

export const extraHomeApps: StaticHomeAppDefinition[] = [
  { id: 'assist-scheduling', name: '辅助排程管理', icon: 'gauge', color: 'teal' },
  { id: 'production-process', name: '生产过程管理', icon: 'clipboard-list', color: 'rose' },
  { id: 'dispatch', name: '调度管理', icon: 'git-branch', color: 'emerald' },
  { id: 'stereo-warehouse', name: '立体库数据管理', icon: 'box', color: 'amber' },
  { id: 'inventory', name: '库存管理', icon: 'package', color: 'cyan' },
  { id: 'energy', name: '能源管理', icon: 'zap', color: 'yellow' },
  { id: 'equipment', name: '设备管理', icon: 'hard-drive', color: 'blue' },
  { id: 'tooling', name: '工装管理', icon: 'hammer', color: 'orange' },
  { id: 'quality', name: '质量管理', icon: 'check-circle', color: 'purple' },
  { id: 'interface-mgmt', name: '接口管理', icon: 'network', color: 'sky' },
  { id: 'digital-twin', name: '数字孪生', icon: 'shapes', color: 'violet' },
];

const HOME_APP_DESCRIPTIONS: Record<string, string> = {
  'material-shortage': '查看库存安全线与预警',
  'production-orders': '追踪延迟工单与影响',
  'stock-monitor': '核查缺件与齐套状态',
  'supplier-mgmt': '处理紧急采购与补货',
  'bom-exception': '排查 BOM 差异与影响',
  aps: '查看计划排程结果',
  tms: '进入运输与物流协同',
  wms: '进入仓储作业系统',
  mes: '进入制造执行系统',
  'assist-scheduling': '辅助排程与资源协调',
  'production-process': '跟踪生产过程节点',
  dispatch: '处理任务调度与协调',
  'stereo-warehouse': '查看立库数据与任务',
  inventory: '管理库存台账与状态',
  energy: '监控能耗与现场运行',
  equipment: '管理设备状态与维护',
  tooling: '管理工装台账与使用',
  quality: '跟踪质量过程与问题',
  'interface-mgmt': '查看接口连接与治理',
  'digital-twin': '进入空间化场景视图',
};

const HOME_APP_CATEGORIES: HomeAppCategoryDefinition[] = [
  {
    id: 'alerts',
    title: '异常与告警',
    description: '处理当前高优先级风险与异常事件',
    appIds: ['material-shortage', 'production-orders', 'stock-monitor', 'supplier-mgmt', 'bom-exception'],
  },
  {
    id: 'warehouse-supply',
    title: '仓储与供应',
    description: '管理库存、仓储、物流与供应协同',
    appIds: ['inventory', 'stereo-warehouse', 'wms', 'tms'],
  },
  {
    id: 'production-orders',
    title: '生产与工单',
    description: '跟踪生产执行、工单状态与质量过程',
    appIds: ['production-process', 'mes', 'quality'],
  },
  {
    id: 'scheduling',
    title: '排程与调度',
    description: '查看计划排程、调度与资源协同',
    appIds: ['aps', 'assist-scheduling', 'dispatch'],
  },
  {
    id: 'equipment-field',
    title: '设备与现场',
    description: '管理设备、工装与现场运行资源',
    appIds: ['equipment', 'tooling', 'energy'],
  },
  {
    id: 'platform-integration',
    title: '平台与集成',
    description: '支撑系统连接、接口治理与平台能力',
    appIds: ['interface-mgmt'],
  },
  {
    id: 'digital-twin',
    title: '数字孪生与可视化',
    description: '查看数字孪生场景与空间化展示能力',
    appIds: ['digital-twin'],
  },
];

function toHomeAppItem(app: FactoryApp): HomeAppItem {
  return {
    id: app.id,
    name: app.name,
    icon: app.icon,
    color: app.color,
    badge: app.badge,
    description: HOME_APP_DESCRIPTIONS[app.id] ?? '进入业务应用处理',
    externalUrl: app.externalUrl,
    route: app.externalUrl ? undefined : `/app/${app.id}`,
  };
}

function toStaticHomeAppItem(app: StaticHomeAppDefinition): HomeAppItem {
  return {
    ...app,
    description: HOME_APP_DESCRIPTIONS[app.id] ?? '进入业务应用处理',
    disabled: true,
  };
}

export function buildHomeAppCategories(apps: FactoryApp[]): HomeAppCategory[] {
  const allApps = [...apps.map(toHomeAppItem), ...extraHomeApps.map(toStaticHomeAppItem)];
  const appMap = new Map(allApps.map((app) => [app.id, app]));
  const usedIds = new Set<string>();

  const categories = HOME_APP_CATEGORIES.map((category) => {
    const categoryApps = category.appIds
      .map((appId) => {
        const app = appMap.get(appId);
        if (app) {
          usedIds.add(appId);
        }
        return app;
      })
      .filter((app): app is HomeAppItem => Boolean(app));

    return {
      id: category.id,
      title: category.title,
      description: category.description,
      apps: categoryApps,
    };
  });

  const remainingApps = allApps.filter((app) => !usedIds.has(app.id));

  if (remainingApps.length > 0) {
    categories.push({
      id: 'remaining',
      title: '其他应用',
      description: '补充保留未映射的业务入口',
      apps: remainingApps,
    });
  }

  return categories;
}
