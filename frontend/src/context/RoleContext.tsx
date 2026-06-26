import { createContext, useContext, useState, type ReactNode } from 'react';

// 真实 RBAC 路径：role → permissions → 可访问菜单
// 接入 SSO 后 role 由 token 提取，permissions 由后端 user_role 表查询
// 当前角色定义 mock；接入后由 user/role 注册表替换

export type UserRole = 'admin' | 'procurement' | 'engineer' | 'workshop_supervisor' | 'inspector';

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
  shell: 'admin' | 'operator';   // 决定 shell 形态（完整侧边栏 / 极简 shell）
  navItems: RoleNavItem[];        // 该角色专属的 sidebar 菜单项（admin shell 时叠加在系统菜单上；operator shell 时无侧边栏，此字段忽略）
}

export const ROLE_PROFILES: RoleProfile[] = [
  {
    role: 'procurement',
    name: '采购员',
    label: '采购岗',
    description: '缺料处置、采购草案审批与跟单',
    shell: 'operator',
    navItems: [],
  },
  {
    role: 'engineer',
    name: '工艺员',
    label: '工艺岗',
    description: '工艺路线、替代件审批与兼容性确认',
    shell: 'operator',
    navItems: [],
  },
  {
    role: 'workshop_supervisor',
    name: '车间主任',
    label: '车间岗',
    description: '厂房权限、人员到岗与现场异常处置',
    shell: 'operator',
    navItems: [],
  },
  {
    role: 'inspector',
    name: '质检员',
    label: '质检岗',
    description: '设备校准、测量系统完整性与质量预警处置',
    shell: 'operator',
    navItems: [],
  },
  {
    role: 'admin',
    name: '系统管理员',
    label: '管理员',
    description: '完整权限，可访问本体管理与配置',
    shell: 'admin',
    navItems: [],
  },
];

interface RoleContextType {
  role: UserRole;
  profile: RoleProfile;
  setRole: (role: UserRole) => void;
  isAdmin: boolean;
  isOperator: boolean;
}

const RoleContext = createContext<RoleContextType | undefined>(undefined);

const STORAGE_KEY = 'lyz_user_role';

const VALID_ROLES: UserRole[] = ['admin', 'procurement', 'engineer', 'workshop_supervisor', 'inspector'];

function loadRole(): UserRole {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    // 平滑迁移：旧版本里的 'operator' 自动转为 'procurement'（采购员是主业务角色）
    // 'planner' 已撤回（多角色化路线暂缓），存量回退到采购员，避免选中不存在的角色
    if (stored === 'operator' || stored === 'planner') return 'procurement';
    if (stored && (VALID_ROLES as string[]).includes(stored)) return stored as UserRole;
  } catch {}
  return 'procurement';
}

export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<UserRole>(loadRole);

  const setRole = (next: UserRole) => {
    setRoleState(next);
    try { localStorage.setItem(STORAGE_KEY, next); } catch {}
  };

  const profile = ROLE_PROFILES.find(p => p.role === role) ?? ROLE_PROFILES[0];

  return (
    <RoleContext.Provider value={{
      role,
      profile,
      setRole,
      // shell 形态：admin shell 走完整侧边栏，其它走极简 shell
      // 这里保留 isAdmin/isOperator 兼容（旧代码读这两个 flag 决定形态）
      // 但语义改为：isAdmin = shell 是 admin 形态；非 admin 形态都算 operator 形态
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
