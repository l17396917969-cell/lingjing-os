import { createContext, useContext, useState, useEffect, type ReactNode } from 'react';

// 真实 RBAC 路径：role → permissions → 可访问菜单
// 接入 SSO 后 role 由 token 提取，permissions 由后端 user_role 表查询
// 角色定义由 backend/role_registry.py 提供，前端从 GET /api/roles 拉取
// ROLE_PROFILES_FALLBACK 仅作离线 / API 失败兜底

export type UserRole = string;

export interface RoleChip {
  id: string;
  label: string;
  query: string; // 可含 {part} / {id} 占位符，前端渲染时替换
}

export interface RoleNavItem {
  key: string;
  label: string;
  path: string;
}

export interface RoleProfile {
  role: UserRole;
  name: string;
  label: string;
  description: string;
  shell: 'admin' | 'operator';
  agentLabel: string;
  agentName: string;
  chips: RoleChip[];
  openQaPool: string[];
  navItems: RoleNavItem[];
}

const ROLE_PROFILES_FALLBACK: RoleProfile[] = [
  {
    role: 'procurement', name: '采购员', label: '采购岗',
    description: '缺料处置、采购草案审批与跟单',
    shell: 'operator', agentLabel: '采购助手', agentName: 'procurement-agent',
    chips: [], openQaPool: [], navItems: [],
  },
  {
    role: 'engineer', name: '工艺员', label: '工艺岗',
    description: '工艺路线、替代件审批与兼容性确认',
    shell: 'operator', agentLabel: '工程助手', agentName: 'engineer-agent',
    chips: [], openQaPool: [], navItems: [],
  },
  {
    role: 'workshop_supervisor', name: '车间主任', label: '车间岗',
    description: '厂房权限、人员到岗与现场异常处置',
    shell: 'operator', agentLabel: '车间主任', agentName: 'workshop-agent',
    chips: [], openQaPool: [], navItems: [],
  },
  {
    role: 'inspector', name: '质检员', label: '质检岗',
    description: '设备校准、测量系统完整性与质量预警处置',
    shell: 'operator', agentLabel: '设备助手', agentName: 'inspector-agent',
    chips: [], openQaPool: [], navItems: [],
  },
  {
    role: 'admin', name: '系统管理员', label: '管理员',
    description: '完整权限，可访问本体管理与配置',
    shell: 'admin', agentLabel: '管理助手', agentName: 'admin-agent',
    chips: [], openQaPool: [], navItems: [],
  },
];

function apiToProfile(raw: Record<string, unknown>): RoleProfile {
  return {
    role: raw.id as string,
    name: raw.name as string,
    label: raw.label as string,
    description: raw.description as string,
    shell: (raw.shell === 'admin' ? 'admin' : 'operator') as 'admin' | 'operator',
    agentLabel: (raw.agentLabel as string) || '',
    agentName: (raw.agentName as string) || '',
    chips: (raw.chips as RoleChip[]) || [],
    openQaPool: (raw.openQaPool as string[]) || [],
    navItems: [],
  };
}

interface RoleContextType {
  role: UserRole;
  profile: RoleProfile;
  profiles: RoleProfile[];
  setRole: (role: UserRole) => void;
  isAdmin: boolean;
  isOperator: boolean;
}

const RoleContext = createContext<RoleContextType | undefined>(undefined);

const STORAGE_KEY = 'lyz_user_role';

function loadRole(): UserRole {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === 'operator' || stored === 'planner') return 'procurement';
    if (stored) return stored;
  } catch {}
  return 'procurement';
}

export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<UserRole>(loadRole);
  const [profiles, setProfiles] = useState<RoleProfile[]>(ROLE_PROFILES_FALLBACK);

  useEffect(() => {
    fetch('/api/roles')
      .then(r => r.json())
      .then(json => {
        if (json?.code === 0 && Array.isArray(json.data)) {
          setProfiles(json.data.map(apiToProfile));
        }
      })
      .catch(() => { /* 保持 fallback */ });
  }, []);

  const setRole = (next: UserRole) => {
    setRoleState(next);
    try { localStorage.setItem(STORAGE_KEY, next); } catch {}
  };

  const profile = profiles.find(p => p.role === role) ?? profiles[0];

  return (
    <RoleContext.Provider value={{
      role,
      profile,
      profiles,
      setRole,
      isAdmin: profile.shell === 'admin',
      isOperator: profile.shell === 'operator',
    }}>
      {children}
    </RoleContext.Provider>
  );
}

export function useRole() {
  const ctx = useContext(RoleContext);
  if (!ctx) throw new Error('useRole must be used within RoleProvider');
  return ctx;
}

// 向后兼容：ROLE_PROFILES 导出供 RoleSwitcher 等使用
// 注意：此导出是初始 fallback 列表，运行时从 useRole().profiles 取最新数据
export { ROLE_PROFILES_FALLBACK as ROLE_PROFILES };
