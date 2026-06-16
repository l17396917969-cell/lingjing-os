import { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck } from 'lucide-react';
import { useAppContext } from '@/context/AppContext';
import PageTransition from '@/components/layout/PageTransition';

const COLOR_MAP: Record<string, string> = {
  cyan:   '#06b6d4',
  red:    '#ef4444',
  green:  '#22c55e',
  purple: '#8b5cf6',
  amber:  '#f59e0b',
  yellow: '#eab308',
  blue:   '#3b82f6',
};

const PRIORITY_LABEL: Record<string, string> = {
  high: '高优先级', medium: '中优先级', low: '低优先级',
};

function relativeTime(iso: string): string {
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
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '未知日期';
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return '今天';
  if (d.toDateString() === yesterday.toDateString()) return '昨天';
  return d.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric' });
}

function AppAvatar({ name, color }: { name: string; color: string }) {
  const char = (name ?? '?')[0];
  return (
    <div className="pj-msg2-avatar" style={{ background: `${color}18`, color }}>
      {char}
    </div>
  );
}

export default function MessageCenterPage() {
  const { events, apps } = useAppContext();
  const navigate = useNavigate();

  const [readIds, setReadIds] = useState<Set<string>>(new Set());

  const appMap = new Map(apps.map((a) => [a.id, a]));

  const sorted = useMemo(
    () => [...events].sort((a, b) => {
      const ta = new Date(a.timestamp).getTime();
      const tb = new Date(b.timestamp).getTime();
      if (isNaN(ta) && isNaN(tb)) return 0;
      if (isNaN(ta)) return 1;
      if (isNaN(tb)) return -1;
      return tb - ta;
    }),
    [events],
  );

  const grouped = useMemo(() => {
    const map = new Map<string, typeof sorted>();
    for (const evt of sorted) {
      const key = dayKey(evt.timestamp);
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(evt);
    }
    return [...map.entries()];
  }, [sorted]);

  const unreadCount = sorted.filter((e) => !readIds.has(e.id)).length;

  const markAllRead = () => setReadIds(new Set(sorted.map((e) => e.id)));

  const handleClick = (appId: string, evtId: string) => {
    setReadIds((prev) => new Set([...prev, evtId]));
    navigate(`/app/${appId}?eventId=${evtId}`, { state: { from: '/messages' } });
  };

  return (
    <PageTransition>
      <div className="pj-msg2-page">

        {/* ── 顶部 header ── */}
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
                {unreadCount > 0 ? `${unreadCount} 条未读` : '全部已读'}
                ，共 {sorted.length} 条通知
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

        {/* ── 消息流 ── */}
        <div className="pj-msg2-body">
          {sorted.length === 0 ? (
            <div className="pj-msg2-empty">
              <Bell size={24} />
              <span>暂无消息通知</span>
            </div>
          ) : (
            grouped.map(([day, items]) => (
              <div key={day} className="pj-msg2-group">
                <div className="pj-msg2-day-label">{day}</div>
                <div className="pj-msg2-group-list">
                  {items.map((evt) => {
                    const app = appMap.get(evt.appId);
                    const color = COLOR_MAP[app?.color ?? 'blue'] ?? '#3b82f6';
                    const isRead = readIds.has(evt.id);
                    const nodes = evt.subwayMap?.nodes ?? [];
                    const completedSteps = nodes.filter((n) => n.status === 'completed').length;

                    return (
                      <div
                        key={evt.id}
                        className={`pj-msg2-item${isRead ? ' is-read' : ''}`}
                        onClick={() => handleClick(evt.appId, evt.id)}
                      >
                        {!isRead && <div className="pj-msg2-unread-dot" />}

                        <AppAvatar name={app?.name ?? evt.appId} color={color} />

                        <div className="pj-msg2-content">
                          <div className="pj-msg2-content-top">
                            <span className="pj-msg2-app-name">{app?.name ?? evt.appId}</span>
                            {evt.priority === 'high' && (
                              <span className="pj-msg2-urgent-tag">紧急</span>
                            )}
                          </div>
                          <p className="pj-msg2-title">{evt.title}</p>
                          {nodes.length > 0 && (
                            <p className="pj-msg2-sub">
                              {PRIORITY_LABEL[evt.priority] ?? '通知'}
                              {' · '}
                              已处理 {completedSteps}/{nodes.length} 步
                            </p>
                          )}
                        </div>

                        <span className="pj-msg2-time">{relativeTime(evt.timestamp)}</span>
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
