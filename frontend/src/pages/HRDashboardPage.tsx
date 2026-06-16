import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  HardHat, ClipboardList, Cog, Truck, ShoppingBag,
  CalendarRange, Wrench, ShieldCheck,
  RefreshCw, Loader2,
  ChevronDown, ChevronRight, Users, type LucideIcon,
} from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';

const AGENT_API = '/agents';

const ICON_MAP: Record<string, LucideIcon> = {
  'hard-hat': HardHat, 'clipboard-list': ClipboardList, 'cog': Cog,
  'truck': Truck, 'shopping-bag': ShoppingBag,
  'calendar-range': CalendarRange, 'wrench': Wrench, 'shield-check': ShieldCheck,
};

const COLOR_DATA: Record<string, { color: string }> = {
  amber:  { color: 'amber'  },
  blue:   { color: 'blue'   },
  purple: { color: 'purple' },
  cyan:   { color: 'cyan'   },
  green:  { color: 'green'  },
  indigo: { color: 'blue'   },
  orange: { color: 'orange' },
  red:    { color: 'red'    },
};

const LOG_PAGE = 5;

interface WorkerInfo {
  name: string;
  display_name: string;
  icon: string;
  color: string;
  description: string;
  state: string;
  last_run: string | null;
  next_run: string | null;
  run_count: number;
  log_count: number;
}

interface LogEntry {
  timestamp: string;
  action: string;
  detail: string;
  tools_used: string[];
}

function formatTime(iso: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('zh-CN', {
    hour: '2-digit', minute: '2-digit', second: '2-digit',
  });
}

export default function HRDashboardPage() {
  const [searchParams] = useSearchParams();
  const targetAgent = searchParams.get('agent');
  const [workers, setWorkers] = useState<WorkerInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedWorker, setExpandedWorker] = useState<string | null>(null);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [logsLoading, setLogsLoading] = useState(false);
  const [showAllLogs, setShowAllLogs] = useState(false);
  const autoExpandedRef = useRef(false);
  const expandedRowRef = useRef<HTMLDivElement>(null);

  const fetchStatus = useCallback(async () => {
    try {
      const resp = await fetch(`${AGENT_API}/status`);
      if (resp.ok) {
        const data = await resp.json();
        setWorkers(data.workers || []);
      }
    } catch { /* ignore */ }
    setLoading(false);
  }, []);

  useEffect(() => {
    fetchStatus();
    const interval = setInterval(fetchStatus, 10000);
    return () => clearInterval(interval);
  }, [fetchStatus]);

  const handleExpand = useCallback(async (name: string) => {
    if (expandedWorker === name) { setExpandedWorker(null); return; }
    setExpandedWorker(name);
    setShowAllLogs(false);
    setLogsLoading(true);
    try {
      const resp = await fetch(`${AGENT_API}/${name}/logs`);
      if (resp.ok) {
        const data = await resp.json();
        setLogs(data.logs || []);
      }
    } catch { setLogs([]); }
    setLogsLoading(false);
  }, [expandedWorker]);

  // URL ?agent=procurement → 自动展开 procurement-agent，且只在首次加载触发
  useEffect(() => {
    if (autoExpandedRef.current || !targetAgent || workers.length === 0) return;
    const fullName = targetAgent.endsWith('-agent') ? targetAgent : `${targetAgent}-agent`;
    const hit = workers.find(w => w.name === fullName);
    if (hit && expandedWorker !== fullName) {
      autoExpandedRef.current = true;
      handleExpand(fullName);
      // 等下一帧滚动入视
      requestAnimationFrame(() => {
        expandedRowRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      });
    }
  }, [targetAgent, workers, expandedWorker, handleExpand]);

  const workingCount = workers.filter((w) => w.state === 'working').length;
  const totalRuns = workers.reduce((s, w) => s + w.run_count, 0);

  return (
    <PageTransition>
      <div className="pj-page-shell">

        {/* ── 页头行 ── */}
        <div className="pj-hr-page-head">
          <h1 className="pj-settings-hero-title">数字员工</h1>
          <button onClick={() => void fetchStatus()} className="pj-hr-refresh-btn">
            <RefreshCw size={13} />
            刷新状态
          </button>
        </div>

        {/* ── 指标卡 ── */}
        <div className="pj-settings-metrics" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
          <div className="pj-metric-card" data-color="blue">
            <div className="pj-metric-card__icon pj-hr-metric-icon pj-hr-metric-icon--blue">
              <Users size={18} />
            </div>
            <div>
              <div className="pj-metric-card__label">在岗员工</div>
              <div className="pj-metric-card__value">{loading ? '—' : workers.length}</div>
              <div className="pj-metric-card__sub">数字化岗位</div>
            </div>
          </div>
          <div className="pj-metric-card" data-color="green">
            <div className="pj-metric-card__icon pj-hr-metric-icon pj-hr-metric-icon--green">
              <Loader2 size={18} />
            </div>
            <div>
              <div className="pj-metric-card__label">工作中</div>
              <div className="pj-metric-card__value">{loading ? '—' : workingCount}</div>
              <div className="pj-metric-card__sub">正在执行任务</div>
            </div>
          </div>
          <div className="pj-metric-card" data-color="purple">
            <div className="pj-metric-card__icon pj-hr-metric-icon pj-hr-metric-icon--purple">
              <ClipboardList size={18} />
            </div>
            <div>
              <div className="pj-metric-card__label">总执行次数</div>
              <div className="pj-metric-card__value">{loading ? '—' : totalRuns}</div>
              <div className="pj-metric-card__sub">历史累计</div>
            </div>
          </div>
        </div>

        {/* ── 员工列表 ── */}
        {loading ? (
          <div className="pj-hr-loading">
            <Loader2 size={16} className="pj-hr-loading-spin" />
            <span>加载中…</span>
          </div>
        ) : (
          <div className="pj-hr-list">
            {workers.map((w) => {
              const Icon = ICON_MAP[w.icon] || HardHat;
              const colorKey = COLOR_DATA[w.color]?.color ?? 'blue';
              const isExpanded = expandedWorker === w.name;
              const isWorking = w.state === 'working';
              const isOffline = w.state === 'unknown';

              const visibleLogs = showAllLogs ? logs : logs.slice(0, LOG_PAGE);
              const hasMore = logs.length > LOG_PAGE && !showAllLogs;

              return (
                <div key={w.name} ref={isExpanded ? expandedRowRef : null} className={`pj-page-card pj-page-card--main pj-hr-worker ${isExpanded ? 'pj-hr-worker--expanded' : ''}`}>
                  <button className="pj-hr-worker-row" onClick={() => void handleExpand(w.name)}>
                    <div className={`pj-hr-avatar pj-hr-avatar--${colorKey}`}>
                      <Icon size={20} />
                    </div>
                    <div className="pj-hr-worker-info">
                      <div className="pj-hr-worker-head">
                        <span className="pj-hr-worker-name">{w.display_name}</span>
                        <span className={`pj-hr-state-badge ${isWorking ? 'pj-hr-state-badge--working' : isOffline ? 'pj-hr-state-badge--offline' : 'pj-hr-state-badge--idle'}`}>
                          {isWorking ? '工作中' : isOffline ? '离线' : '待命'}
                        </span>
                      </div>
                      <p className="pj-hr-worker-desc">{w.description}</p>
                      <div className="pj-hr-worker-meta">
                        <span>执行 {w.run_count} 次</span>
                        <span className="pj-hr-meta-sep" />
                        <span>上次 {formatTime(w.last_run)}</span>
                        <span className="pj-hr-meta-sep" />
                        <span>日志 {w.log_count} 条</span>
                      </div>
                    </div>
                    <span className="pj-hr-chevron">
                      {isExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                    </span>
                  </button>

                  <AnimatePresence>
                    {isExpanded && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: 'auto', opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        transition={{ duration: 0.18 }}
                        className="pj-hr-logs-wrap"
                      >
                        <div className="pj-hr-logs">
                          <div className="pj-hr-logs-title">工作日志</div>
                          {logsLoading ? (
                            <div className="pj-hr-loading pj-hr-loading--sm">
                              <Loader2 size={13} className="pj-hr-loading-spin" />
                              <span>加载中…</span>
                            </div>
                          ) : logs.length === 0 ? (
                            <p className="pj-hr-logs-empty">暂无日志，等待首次唤醒…</p>
                          ) : (
                            <>
                              <div className="pj-hr-timeline">
                                {visibleLogs.map((log, i) => {
                                  const variant = log.action === 'error' ? 'err' : log.action === 'report' ? 'ok' : 'info';
                                  const isLast = i === visibleLogs.length - 1 && !hasMore;
                                  return (
                                    <div key={i} className={`pj-hr-tl-entry pj-hr-tl-entry--${variant}`}>
                                      <div className="pj-hr-tl-rail">
                                        <div className="pj-hr-tl-dot" />
                                        {!isLast && <div className="pj-hr-tl-line" />}
                                      </div>
                                      <div className="pj-hr-tl-content">
                                        <span className="pj-hr-tl-time">
                                          {new Date(log.timestamp).toLocaleTimeString('zh-CN', {
                                            hour: '2-digit', minute: '2-digit',
                                          })}
                                        </span>
                                        <span className="pj-hr-tl-action">
                                          {log.action === 'report' ? '完成' : log.action === 'error' ? '异常' : '唤醒'}
                                        </span>
                                        <span className="pj-hr-tl-detail">{log.detail}</span>
                                        {log.tools_used.map((t) => (
                                          <span key={t} className="pj-hr-tool-tag">{t}</span>
                                        ))}
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                              {hasMore && (
                                <button
                                  className="pj-hr-logs-more"
                                  onClick={() => setShowAllLogs(true)}
                                >
                                  查看更多（还有 {logs.length - LOG_PAGE} 条）
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              );
            })}
          </div>
        )}

      </div>
    </PageTransition>
  );
}
