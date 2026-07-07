import { useEffect, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ExternalLink, RefreshCw } from 'lucide-react';

const AGENT_API = '/agents';

interface WorkerInfo {
  name: string;
  display_name: string;
  icon: string;
  state: string;
  last_run: string | null;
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
  const d = new Date(iso);
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

const STATE_LABEL: Record<string, string> = {
  idle:    '空闲',
  working: '工作中',
  error:   '异常',
};
const STATE_CLS: Record<string, string> = {
  idle:    'pj-awp-state--idle',
  working: 'pj-awp-state--working',
  error:   'pj-awp-state--error',
};

const ACTION_LABEL: Record<string, string> = {
  wake_up:         '唤醒',
  action:          '执行',
  report:          '报告',
  check:           '检查',
  error:           '异常',
  task_received:   '接收任务',
};

interface Props {
  agentName?: string;
  /** 面板标题，默认从 agentName 派生 */
  title?: string;
}

export default function AgentWorkPanel({ agentName = 'procurement-agent', title }: Props) {
  const navigate = useNavigate();
  const location = useLocation();
  const [worker, setWorker] = useState<WorkerInfo | null>(null);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(false);

  const panelTitle = title || (agentName.endsWith('-agent') ? agentName.slice(0, -6) : agentName);

  const loadAgent = () => {
    setLoading(true);
    setFetchError(false);

    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 8000);

    Promise.all([
      fetch(`${AGENT_API}/status`, { signal: controller.signal }).then(r => r.json()),
      fetch(`${AGENT_API}/${agentName}/logs`, { signal: controller.signal }).then(r => r.json()),
    ])
      .then(([statusData, logData]) => {
        const workers: WorkerInfo[] = statusData.workers ?? [];
        const found = workers.find(w => w.name === agentName) ?? null;
        setWorker(found);
        const allLogs: LogEntry[] = logData.logs ?? [];
        const meaningful = allLogs.filter(l => l.action !== 'wake_up' || allLogs.filter(x => x.action !== 'wake_up').length === 0);
        setLogs(meaningful.slice(0, 5));
      })
      .catch(() => setFetchError(true))
      .finally(() => {
        clearTimeout(timeout);
        setLoading(false);
      });
  };

  useEffect(() => { loadAgent(); }, [agentName]);

  const shortName = agentName.replace('-agent', '');

  return (
    <div className="pj-awp-root">
      <div className="pj-awp-header">
        <span className="pj-awp-title">{panelTitle} 状态</span>
        <button
          type="button"
          className="pj-awp-link"
          onClick={() => navigate(`/hr?agent=${shortName}&fromPath=${encodeURIComponent(location.pathname + location.search)}`)}
        >
          完整日志 <ExternalLink size={11} />
        </button>
      </div>

      {loading ? (
        <div className="pj-awp-loading">加载中…</div>
      ) : fetchError ? (
        <div className="pj-awp-error">
          <span className="pj-awp-error-msg">Agent 状态获取超时</span>
          <button type="button" className="pj-awp-retry-btn" onClick={loadAgent}>
            <RefreshCw size={11} /> 重试
          </button>
        </div>
      ) : (
        <>
          {/* 状态行 */}
          {worker ? (
            <>
              <div className="pj-awp-status-row">
                <span className={`pj-awp-state ${STATE_CLS[worker.state] ?? ''}`}>
                  {STATE_LABEL[worker.state] ?? worker.state}
                </span>
                <span className="pj-awp-run-count">今日运行 {worker.run_count} 次</span>
              </div>
              {worker.last_run && (
                <p className="pj-awp-last-run">上次唤醒：{formatTime(worker.last_run)}</p>
              )}
            </>
          ) : (
            <p className="pj-awp-logs-empty">暂无运行记录</p>
          )}

          {/* 最近日志 */}
          <div className="pj-awp-logs">
            <p className="pj-awp-logs-label">最近动作</p>
            {logs.length === 0 ? (
              <p className="pj-awp-logs-empty">暂无日志</p>
            ) : (
              logs.map((log, i) => (
                <div key={i} className={`pj-awp-log-item pj-awp-log-item--${log.action}`}>
                  <div className="pj-awp-log-header">
                    <span className="pj-awp-log-action">
                      {ACTION_LABEL[log.action] ?? log.action}
                    </span>
                    <span className="pj-awp-log-time">{formatTime(log.timestamp)}</span>
                  </div>
                  <p className="pj-awp-log-detail">{log.detail.slice(0, 60)}</p>
                </div>
              ))
            )}
          </div>
        </>
      )}
    </div>
  );
}
