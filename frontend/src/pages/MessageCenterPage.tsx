import { useState, useMemo, useEffect, useCallback } from 'react';
import { Bell, CheckCheck } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import { useRole } from '@/context/RoleContext';

interface Notification {
  id: string;
  eventId: string;
  partName: string;
  category: string;
  agentRole: string;
  scanned_at: string;
  recommendation: string;
  read: boolean;
}

const AGENT_LABELS: Record<string, string> = {
  procurement: '采购助手',
  inspector: '设备助手',
  engineer: '工艺助手',
  workshop_supervisor: '车间主任',
  security: '安全助手',
};

function relativeTime(iso: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '';
  const diff = Date.now() - d.getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return '刚刚';
  if (mins < 60) return `${mins} 分钟前`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} 小时前`;
  return d.toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function dayKey(iso: string): string {
  if (!iso) return '未知日期';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '未知日期';
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return '今天';
  if (d.toDateString() === yesterday.toDateString()) return '昨天';
  return d.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric' });
}

// 角色头像色 — 全部使用项目既有 CSS token，明暗主题自动跟随
const AGENT_COLORS: Record<string, string> = {
  procurement: 'var(--color-warning-amber)',
  inspector: 'var(--color-aero-blue)',
  engineer: 'var(--color-aero-blue)',
  workshop_supervisor: 'var(--color-signal-green)',
  security: 'var(--color-error-red)',
};

export default function MessageCenterPage() {
  const { role } = useRole();
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  const fetchNotifications = useCallback(async () => {
    try {
      const resp = await fetch(`/orchestrator/notifications?role=${encodeURIComponent(role)}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setNotifications(data.notifications || []);
      setError(false);
    } catch { setError(true); }
    finally { setLoading(false); }
  }, [role]);

  useEffect(() => { fetchNotifications(); }, [fetchNotifications]);

  const sorted = useMemo(
    () => [...notifications].sort((a, b) => {
      const ta = new Date(a.scanned_at).getTime();
      const tb = new Date(b.scanned_at).getTime();
      if (isNaN(ta) && isNaN(tb)) return 0;
      if (isNaN(ta)) return 1;
      if (isNaN(tb)) return -1;
      return tb - ta;
    }),
    [notifications],
  );

  const grouped = useMemo(() => {
    const map = new Map<string, typeof sorted>();
    for (const n of sorted) {
      const key = dayKey(n.scanned_at);
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(n);
    }
    return [...map.entries()];
  }, [sorted]);

  const unreadCount = sorted.filter((n) => !n.read).length;

  const postMarkRead = (id: string) =>
    fetch('/orchestrator/notifications/mark-read', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id }),
    }).catch(() => { /* best-effort */ });

  const markRead = (id: string) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
    postMarkRead(id);
  };

  const markAllRead = () => {
    const unread = sorted.filter((n) => !n.read);
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
    unread.forEach((n) => postMarkRead(n.id));
  };

  return (
    <PageTransition>
      <div className="pj-msg2-page">

        <header className="pj-msg2-header">
          <div className="pj-msg2-header-left">
            <div className="pj-msg2-header-icon">
              <Bell size={16} />
              {unreadCount > 0 && (
                <span className="pj-msg2-header-badge">{unreadCount}</span>
              )}
            </div>
            <div>
              <h1 className="pj-msg2-header-title">消息中心</h1>
              <p className="pj-msg2-header-sub">
                {loading ? '加载中...' :
                  unreadCount > 0 ? `${unreadCount} 条未读` : '全部已读'}
                {!loading && `，共 ${sorted.length} 条知会`}
              </p>
            </div>
          </div>
          <button
            type="button"
            className="pj-msg2-markread-btn"
            onClick={markAllRead}
            disabled={unreadCount === 0}
          >
            <CheckCheck size={13} />
            全部标为已读
          </button>
        </header>

        <div className="pj-msg2-body">
          {loading ? (
            <div className="pj-msg2-empty"><Bell size={24} /><span>加载中...</span></div>
          ) : error ? (
            <div className="pj-msg2-empty">
              <Bell size={24} />
              <span>加载失败</span>
              <button type="button" onClick={fetchNotifications}
                style={{ marginTop: 12, cursor: 'pointer', color: 'var(--theme-primary)' }}>重试</button>
            </div>
          ) : sorted.length === 0 ? (
            <div className="pj-msg2-empty">
              <Bell size={24} />
              <span>暂无消息通知</span>
              <p style={{ fontSize: 12, color: 'var(--theme-text-secondary)', marginTop: 8 }}>
                系统巡检命中知会档规则后，通知会出现在这里
              </p>
            </div>
          ) : (
            grouped.map(([day, items]) => (
              <div key={day} className="pj-msg2-group">
                <div className="pj-msg2-day-label">{day}</div>
                <div className="pj-msg2-group-list">
                  {items.map((n) => {
                    const agent = n.agentRole || 'procurement';
                    const color = AGENT_COLORS[agent] || 'var(--theme-primary, #3b82f6)';
                    const isRead = n.read;
                    return (
                      <div
                        key={n.id}
                        className={`pj-msg2-item${isRead ? ' is-read' : ''}`}
                        onClick={() => markRead(n.id)}
                      >
                        {!isRead && <div className="pj-msg2-unread-dot" />}
                        <div
                          className="pj-msg2-avatar"
                          style={{ background: `${color}18`, color }}
                        >
                          {(AGENT_LABELS[agent] || agent)[0]}
                        </div>
                        <div className="pj-msg2-content">
                          <div className="pj-msg2-content-top">
                            <span className="pj-msg2-app-name">
                              {AGENT_LABELS[agent] || agent}
                            </span>
                          </div>
                          <p className="pj-msg2-title">
                            {n.partName || n.category || '系统通知'}
                          </p>
                          <p className="pj-msg2-sub">
                            {n.recommendation || n.category || '知会'}
                          </p>
                        </div>
                        <span className="pj-msg2-time">{relativeTime(n.scanned_at)}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>

      </div>
    </PageTransition>
  );
}
