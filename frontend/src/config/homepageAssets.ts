export const heroBanner = new URL('../assets/homepage/hero-banner-v2.png', import.meta.url).href;
export const heroBannerV3 = new URL('../assets/homepage/hero-banner-v3.png', import.meta.url).href;
export const heroBannerV4 = new URL('../assets/homepage/hero-banner-v4.png', import.meta.url).href;

export type HomepageAppTone = 'red' | 'orange' | 'green' | 'teal' | 'blue' | 'purple';

// 「继续查看全局」四张卡片的插画,按 entry id 映射
export const GLOBAL_ENTRY_ICONS: Record<string, string> = {
  events: new URL('../assets/homepage/continue/事件与风险.png', import.meta.url).href,
  apps: new URL('../assets/homepage/continue/业务应用.png', import.meta.url).href,
  cosmos: new URL('../assets/homepage/continue/本体图谱.png', import.meta.url).href,
  agents: new URL('../assets/homepage/continue/数字员工.png', import.meta.url).href,
};

const APP_ICON_ASSETS: Record<string, string> = {
  '库存预警': new URL('../assets/homepage/app-icons/库存预警.png', import.meta.url).href,
  '工单滞后': new URL('../assets/homepage/app-icons/工单滞后.png', import.meta.url).href,
  '物料缺件': new URL('../assets/homepage/app-icons/物料缺件.png', import.meta.url).href,
  '紧急补货': new URL('../assets/homepage/app-icons/紧急补货.png', import.meta.url).href,
  'BOM异常': new URL('../assets/homepage/app-icons/BOM异常.png', import.meta.url).href,
  'APS排程': new URL('../assets/homepage/app-icons/APS排程.png', import.meta.url).href,
  TMS: new URL('../assets/homepage/app-icons/TMS.png', import.meta.url).href,
  WMS: new URL('../assets/homepage/app-icons/WMS.png', import.meta.url).href,
  '生产过程管理': new URL('../assets/homepage/app-icons/生产过程管理.png', import.meta.url).href,
  '调度管理': new URL('../assets/homepage/app-icons/调度管理.png', import.meta.url).href,
  '立体库数据管理': new URL('../assets/homepage/app-icons/立体库数据管理.png', import.meta.url).href,
  '库存管理': new URL('../assets/homepage/app-icons/库存管理.png', import.meta.url).href,
  '耗能管理': new URL('../assets/homepage/app-icons/耗能管理.png', import.meta.url).href,
  '设备管理': new URL('../assets/homepage/app-icons/设备管理.png', import.meta.url).href,
  '设备保养管理': new URL('../assets/homepage/app-icons/设备保养管理.png', import.meta.url).href,
  '质量管理': new URL('../assets/homepage/app-icons/质量管理.png', import.meta.url).href,
  '接口管理': new URL('../assets/homepage/app-icons/接口管理.png', import.meta.url).href,
  '分析中心': new URL('../assets/homepage/app-icons/分析中心.png', import.meta.url).href,
  '平台能力': new URL('../assets/homepage/app-icons/平台能力.png', import.meta.url).href,
  '任务管理': new URL('../assets/homepage/app-icons/任务管理.png', import.meta.url).href,
  '供应链管理': new URL('../assets/homepage/app-icons/供应链管理.png', import.meta.url).href,
  '更多应用': new URL('../assets/homepage/app-icons/更多应用.png', import.meta.url).href,
  '数据查询': new URL('../assets/homepage/app-icons/数据查询.png', import.meta.url).href,
};

const APP_ICON_CANDIDATES: Record<string, string[]> = {
  'material-shortage': ['库存预警'],
  'production-orders': ['工单滞后'],
  'stock-monitor': ['物料缺件'],
  'supplier-mgmt': ['紧急补货', '供应链管理'],
  'bom-exception': ['BOM异常'],
  aps: ['APS排程'],
  tms: ['TMS'],
  wms: ['WMS'],
  mes: ['任务管理', '生产过程管理'],
  'assist-scheduling': ['APS排程', '调度管理'],
  'production-process': ['生产过程管理'],
  dispatch: ['调度管理'],
  'stereo-warehouse': ['立体库数据管理'],
  inventory: ['库存管理'],
  energy: ['耗能管理'],
  equipment: ['设备管理'],
  tooling: ['设备保养管理', '设备管理'],
  quality: ['质量管理'],
  'interface-mgmt': ['接口管理'],
  'digital-twin': ['分析中心', '平台能力'],
};

const APP_ICON_TONES: Record<string, HomepageAppTone> = {
  '库存预警': 'blue',
  '工单滞后': 'red',
  '物料缺件': 'orange',
  '紧急补货': 'teal',
  'BOM异常': 'purple',
  'APS排程': 'blue',
  TMS: 'orange',
  WMS: 'teal',
  '生产过程管理': 'red',
  '调度管理': 'teal',
  '立体库数据管理': 'orange',
  '库存管理': 'purple',
  '耗能管理': 'red',
  '设备管理': 'purple',
  '设备保养管理': 'teal',
  '质量管理': 'green',
  '接口管理': 'blue',
  '分析中心': 'blue',
  '平台能力': 'blue',
  '任务管理': 'orange',
  '供应链管理': 'teal',
  '更多应用': 'purple',
  '数据查询': 'blue',
};

const FALLBACK_COLOR_TONES: Record<string, HomepageAppTone> = {
  rose: 'red',
  red: 'red',
  pink: 'red',
  amber: 'orange',
  orange: 'orange',
  yellow: 'orange',
  gold: 'orange',
  green: 'green',
  teal: 'teal',
  emerald: 'green',
  blue: 'blue',
  sky: 'blue',
  cyan: 'blue',
  purple: 'purple',
  violet: 'purple',
  indigo: 'purple',
};

function getAppCandidates(app: { id: string; name: string }) {
  return [...(APP_ICON_CANDIDATES[app.id] ?? []), app.name];
}

export function getHomepageAppIcon(app: { id: string; name: string }) {
  for (const candidate of getAppCandidates(app)) {
    const asset = APP_ICON_ASSETS[candidate];
    if (asset) {
      return asset;
    }
  }

  return undefined;
}

export function getHomepageAppTone(app: { id: string; name: string; color?: string }): HomepageAppTone {
  for (const candidate of getAppCandidates(app)) {
    const tone = APP_ICON_TONES[candidate];
    if (tone) {
      return tone;
    }
  }

  return FALLBACK_COLOR_TONES[app.color ?? ''] ?? 'blue';
}
