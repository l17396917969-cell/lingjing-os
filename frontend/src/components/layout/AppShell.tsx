import { type ComponentType, type ReactNode, type SVGProps, useEffect, useMemo, useState } from 'react';
import {
  Bell,
  ChevronsLeft,
  FileSliders,
  FileText,
  Globe,
  Home,
  LayoutGrid,
  Library,
  Menu,
  Network,
  Settings,
  Users,
  Waypoints,
  Workflow,
} from 'lucide-react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import brandLogo from '@/assets/brand/logo-lingyunzhi-flat.png';
import { useAppContext } from '@/context/AppContext';
import { useRole } from '@/context/RoleContext';
import RoleSwitcher from '@/components/layout/RoleSwitcher';
import AIGradientBackdrop from '@/components/shell/AIGradientBackdrop';
import ThemeToggle from '@/components/shell/ThemeToggle';

interface AppShellProps {
  children: ReactNode;
}

type NavItem = {
  key: string;
  label: string;
  path: string;
  icon: ComponentType<SVGProps<SVGSVGElement>>;
  match?: (pathname: string) => boolean;
};

// 所有角色均可见的主导航（管理员模式下显示）
const PRIMARY_NAV: NavItem[] = [
  {
    key: 'home',
    label: '首页',
    path: '/',
    icon: Home,
    match: (pathname) => pathname === '/',
  },
  {
    key: 'apps',
    label: '应用中心',
    path: '/apps',
    icon: LayoutGrid,
    match: (pathname) => pathname === '/apps',
  },
  {
    key: 'library',
    label: '事件库',
    path: '/library',
    icon: Library,
    match: (pathname) => pathname === '/library',
  },
  {
    key: 'messages',
    label: '消息中心',
    path: '/messages',
    icon: Bell,
    match: (pathname) => pathname === '/messages',
  },
  {
    key: 'hr',
    label: '数字员工',
    path: '/hr',
    icon: Users,
    match: (pathname) => pathname === '/hr',
  },
  {
    key: 'cosmos',
    label: '本体图谱',
    path: '/cosmos',
    icon: Globe,
    match: (pathname) => pathname === '/cosmos',
  },
];

// 仅管理员可见的工具导航
const ADMIN_NAV: NavItem[] = [
  {
    key: 'graph',
    label: '本体管理',
    path: '/graph',
    icon: Network,
    match: (pathname) => pathname === '/graph',
  },
  {
    key: 'define',
    label: '事件定义',
    path: '/define',
    icon: Workflow,
    match: (pathname) => pathname === '/define' || pathname.startsWith('/define/'),
  },
  {
    key: 'flow-orchestration',
    label: '流程编排',
    path: '/admin/flow-list',
    icon: Waypoints,
    match: (pathname) => pathname === '/admin/flow-list' || pathname.startsWith('/admin/flow-editor'),
  },
  {
    key: 'admin-rules',
    label: '规则管理',
    path: '/admin/rules',
    icon: FileSliders,
    match: (pathname) => pathname === '/admin/rules',
  },
  {
    key: 'audit-log',
    label: '审计记录',
    path: '/admin/audit-log',
    icon: FileText,
    match: (pathname) => pathname === '/admin/audit-log',
  },
  {
    key: 'settings',
    label: '管理配置',
    path: '/settings',
    icon: Settings,
    match: (pathname) => pathname === '/settings',
  },
];

const SECONDARY_NAV: NavItem[] = [];

const PAGE_META = [...PRIMARY_NAV, ...ADMIN_NAV, ...SECONDARY_NAV];

function isItemActive(pathname: string, item: NavItem, fromPath?: string) {
  if (pathname.startsWith('/app/') && fromPath) {
    return item.path === fromPath;
  }

  if (item.match) {
    return item.match(pathname);
  }

  if (item.path === '/') {
    return pathname === '/';
  }

  return pathname === item.path || pathname.startsWith(`${item.path}/`);
}

const WORKBENCH_LABELS: Record<string, string> = {
  '/workbench/material-shortage': '缺料处置',
  '/workbench/substitution-review': '替代件审批',
  '/intent/graph': '关联追溯',
  '/intent/impact': '影响预测',
  '/intent/history': '历史归因',
  '/intent/shortage-snapshot': '物料快照',
  '/intent/answer': '系统解答',
};

function resolvePageMeta(pathname: string) {
  const matchedItem = PAGE_META.find((item) => isItemActive(pathname, item));

  if (matchedItem) {
    return matchedItem;
  }

  if (WORKBENCH_LABELS[pathname]) {
    return {
      key: 'workbench',
      label: WORKBENCH_LABELS[pathname],
      path: pathname,
      icon: LayoutGrid,
    } satisfies NavItem;
  }

  if (pathname.startsWith('/app/')) {
    return {
      key: 'app-detail',
      label: '应用处理',
      path: pathname,
      icon: LayoutGrid,
    } satisfies NavItem;
  }

  return {
    key: 'system',
    label: '系统页面',
    path: pathname,
    icon: LayoutGrid,
  } satisfies NavItem;
}

export default function AppShell({ children }: AppShellProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const pathname = location.pathname;
  const fromPath = (location.state as { from?: string } | null)?.from;
  const pageMeta = useMemo(() => resolvePageMeta(pathname), [pathname]);
  // 来路链：URL 携带 ?fromPath=/workbench/material-shortage 时，面包屑渲染中间节点
  const fromPathQuery = useMemo(() => {
    const params = new URLSearchParams(location.search);
    const raw = params.get('fromPath');
    if (!raw) return null;
    const path = decodeURIComponent(raw);
    const meta = resolvePageMeta(path.split('?')[0]);
    return { path, label: meta.label };
  }, [location.search]);
  const isAgentPage = pathname === '/agent';
  const isGraphPage = pathname === '/graph';
  const isCosmosPage = pathname === '/cosmos';
  const isMessagesPage = pathname === '/messages';
  const isDefinePage = pathname === '/define' || pathname.startsWith('/define/');
  const isAppDetailPage = pathname.startsWith('/app/');
  const isWorkbenchPage = pathname.startsWith('/workbench/');
  const isIntentPage = pathname.startsWith('/intent/');
  const isAdminRulesPage = pathname === '/admin/rules';
  const isFlowEditorPage = pathname.startsWith('/admin/flow-editor') || pathname === '/admin/flow-list';
  useAppContext();
  const { isAdmin, profile } = useRole();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [sidebarActive, setSidebarActive] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  // 消息中心未读角标：拉 /notifications，筛掉 localStorage 已读
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const resp = await fetch('/orchestrator/notifications');
        if (!resp.ok) return;
        const data = await resp.json();
        const readIds: string[] = (() => {
          try { return JSON.parse(localStorage.getItem('msg_read_ids') || '[]'); }
          catch { return []; }
        })();
        const readSet = new Set(readIds);
        const count = (data.notifications || []).filter((n: any) => !readSet.has(n.id)).length;
        if (!cancelled) setUnreadCount(count);
      } catch { /* best-effort */ }
    })();
    return () => { cancelled = true; };
  }, [pathname]);  // 路由变化时刷新

  useEffect(() => {
    setSidebarActive(false);
  }, [pathname]);

  // 普通业务用户：无侧边栏的精简 shell
  if (!isAdmin) {
    return (
      <div className="pj-system-shell pj-shell--operator" data-role="operator">
        <AIGradientBackdrop intensity="soft" />
        <div className="b-main pj-system-main">
          <header className="b-header pj-system-topbar pj-topbar--operator">
            <div className="b-header-left pj-system-header-left">
              <button
                type="button"
                className="pj-operator-logo-btn"
                onClick={() => navigate('/')}
                aria-label="返回首页"
              >
                <img src={brandLogo} alt="灵云智" className="pj-operator-logo-img" />
                <span className="pj-operator-logo-text">灵云智工业操作系统</span>
              </button>
              {pathname !== '/' && (
                <nav className="b-breadcrumb" aria-label="页面路径">
                  <div className="b-breadcrumb-item">
                    <NavLink to="/" className="b-breadcrumb-link">灵云智</NavLink>
                    <span className="b-breadcrumb-separator">/</span>
                  </div>
                  {fromPathQuery && (
                    <div className="b-breadcrumb-item">
                      <NavLink to={fromPathQuery.path} className="b-breadcrumb-link">{fromPathQuery.label}</NavLink>
                      <span className="b-breadcrumb-separator">/</span>
                    </div>
                  )}
                  <div className="b-breadcrumb-item">
                    <span className="b-breadcrumb-current">{pageMeta.label}</span>
                  </div>
                </nav>
              )}
              {profile.navItems.length > 0 && (
                <nav className="pj-role-nav" aria-label={`${profile.name} 工作面入口`}>
                  {profile.navItems.map(item => (
                    <button
                      key={item.key}
                      type="button"
                      className={`pj-role-nav-item ${pathname === item.path ? 'active' : ''}`}
                      onClick={() => navigate(item.path)}
                    >
                      {item.label}
                    </button>
                  ))}
                </nav>
              )}
            </div>
            <div className="b-header-right pj-system-topbar__actions">
              <RoleSwitcher />
              <ThemeToggle />
            </div>
          </header>
          <main className={`b-content${(isAgentPage || isGraphPage || isCosmosPage || isMessagesPage || isDefinePage || isAppDetailPage || isWorkbenchPage || isIntentPage || isAdminRulesPage || isFlowEditorPage) ? ' pj-system-content--agent' : ' pj-system-content'}`}>
            {children}
          </main>
        </div>
      </div>
    );
  }

  // 管理员：完整侧边栏 shell

  return (
    <div className="b-layout-sidebar pj-system-shell" data-role="admin">
      <AIGradientBackdrop intensity="soft" />
      <aside
        id="sidebar"
        className={`b-sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${sidebarActive ? 'active' : ''}`}
        aria-label="主导航"
      >
        <div className="b-sidebar-header">
          <div className="b-sidebar-logo">
            <img src={brandLogo} alt="灵云智操作系统" className="pj-system-brand-logo" />
          </div>
          <span className="b-sidebar-brand">灵云智工业操作系统</span>
        </div>

        <nav className="b-sidebar-nav b-scrollable">
          <ul className="b-sidebar-nav-list">
            {PRIMARY_NAV.map((item) => {
              const Icon = item.icon;
              const active = isItemActive(pathname, item, fromPath);
              return (
                <li key={item.key} className="b-sidebar-nav-item">
                  <NavLink to={item.path} className={`b-sidebar-nav-link ${active ? 'active' : ''}`}>
                    <span className="b-sidebar-nav-icon"><Icon /></span>
                    <span className="b-sidebar-nav-text">{item.label}</span>
                    {item.key === 'messages' && unreadCount > 0 && (
                      <span style={{
                        marginLeft: 'auto', background: 'var(--color-error-red)',
                        color: '#fff', fontSize: 11, borderRadius: 10,
                        minWidth: 18, height: 18, display: 'inline-flex',
                        alignItems: 'center', justifyContent: 'center', padding: '0 5px',
                      }}>{unreadCount}</span>
                    )}
                  </NavLink>
                </li>
              );
            })}

            <li className="pj-system-nav-divider" aria-hidden="true" />

            {ADMIN_NAV.map((item) => {
              const Icon = item.icon;
              const active = isItemActive(pathname, item, fromPath);
              return (
                <li key={item.key} className="b-sidebar-nav-item">
                  <NavLink to={item.path} className={`b-sidebar-nav-link ${active ? 'active' : ''}`}>
                    <span className="b-sidebar-nav-icon"><Icon /></span>
                    <span className="b-sidebar-nav-text">{item.label}</span>
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="b-sidebar-footer">
          <button
            type="button"
            className="b-sidebar-toggle"
            onClick={() => setSidebarCollapsed((value) => !value)}
            title={sidebarCollapsed ? '展开侧边栏' : '收起侧边栏'}
          >
            <span className="b-sidebar-toggle-icon"><ChevronsLeft /></span>
            <span className="b-sidebar-toggle-text">{sidebarCollapsed ? '展开' : '收起'}</span>
          </button>
        </div>
      </aside>

      <div
        className={`b-sidebar-overlay ${sidebarActive ? 'active' : ''}`}
        onClick={() => setSidebarActive(false)}
        aria-hidden="true"
      />

      <div className="b-main pj-system-main">
        <header className="b-header pj-system-topbar">
          <div className="b-header-left pj-system-header-left">
            <button
              type="button"
              className="btn-icon b-mobile-menu-btn"
              aria-label="打开导航"
              onClick={() => setSidebarActive(true)}
            >
              <Menu />
            </button>
            <div className="pj-system-header-context">
              {pathname !== '/' && (
                <nav className="b-breadcrumb" aria-label="页面路径">
                  <div className="b-breadcrumb-item">
                    <NavLink to="/" className="b-breadcrumb-link">灵云智</NavLink>
                    <span className="b-breadcrumb-separator">/</span>
                  </div>
                  {fromPathQuery && (
                    <div className="b-breadcrumb-item">
                      <NavLink to={fromPathQuery.path} className="b-breadcrumb-link">{fromPathQuery.label}</NavLink>
                      <span className="b-breadcrumb-separator">/</span>
                    </div>
                  )}
                  <div className="b-breadcrumb-item">
                    <span className="b-breadcrumb-current">{pageMeta.label}</span>
                  </div>
                </nav>
              )}
            </div>
          </div>

          <div className="b-header-right pj-system-topbar__actions">
            <RoleSwitcher />
            <ThemeToggle />
          </div>
        </header>

        <main className={`b-content${(isAgentPage || isGraphPage || isCosmosPage || isMessagesPage || isDefinePage || isAppDetailPage || isWorkbenchPage || isIntentPage || isAdminRulesPage || isFlowEditorPage) ? ' pj-system-content--agent' : ' pj-system-content'}`}>{children}</main>
      </div>
    </div>
  );
}
