import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams, Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';

const API_HISTORY = '/api/v1/intent/history-attribution';

interface DecisionStep {
  role: string;
  action: string;
  timestamp: string;
  rationale?: string;
  rejection_code?: string;
  to_part?: string;
}

interface ScenarioRecord {
  scenario_id: string;
  proposal_id: string;
  event_id: string;
  part_name: string;
  shortage_pattern: { category: string; supplier_count: number | null; lead_time_days: number | null };
  resolution_path: string;
  had_rejection: boolean;
  decision_chain: DecisionStep[];
  outcome: string;
  lesson: string;
  started_at: string;
  resolved_at: string;
}

interface HistorySummary {
  total: number;
  path_distribution: Record<string, number>;
  rejection_count: number;
  rejection_rate_pct: number;
  avg_duration_minutes: number | null;
  common_rejection_reasons: Array<{ code: string; count: number }>;
  // 飞轮第二层归纳字段(patterns 命中时返回)
  sample_level?: 'rich' | 'moderate' | 'sparse';
  primary_path?: string;
  primary_path_pct?: number;
  avg_duration_minutes_rejected?: number | null;
  rejection_time_cost_pct?: number | null;
  category?: string;
  source?: 'patterns' | 'fallback_realtime';
}

interface HistoryResponse {
  part_name: string;
  total: number;
  records: ScenarioRecord[];
  summary: HistorySummary;
  category_lesson?: string | null;
}

const PATH_LABEL: Record<string, string> = {
  purchase_order: '直采补货',
  substitution_request: '替代件',
  cancellation: '取消改排',
  unknown: '其他',
};

const ROLE_LABEL: Record<string, string> = {
  procurement: '采购员',
  engineer: '工艺员',
  system: '系统',
};

const ACTION_LABEL: Record<string, string> = {
  submit: '提交决策',
  request_substitution: '申请替代件',
  switch_to_direct_purchase: '改走直采',
  approve: '批准',
  reject: '驳回',
};

const REJECTION_LABEL: Record<string, string> = {
  process_risk: '工艺风险',
  cost_concern: '成本超预算',
  compatibility_concern: '兼容性顾虑',
  quality_concern: '质量隐患',
  electrical_risk: '电气风险',
  mechanical_risk: '机械风险',
};

function formatDuration(minutes: number | null): string {
  if (minutes == null) return '—';
  if (minutes < 60) return `${minutes} 分钟`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m > 0 ? `${h}h${m}m` : `${h}h`;
}

function formatDate(iso: string): string {
  if (!iso) return '';
  return iso.slice(0, 16).replace('T', ' ');
}

export default function IntentHistoryAttributionPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialPart = searchParams.get('part') ?? '';

  const [partInput, setPartInput] = useState(initialPart);
  const [data, setData] = useState<HistoryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback((part: string) => {
    if (!part.trim()) return;
    setLoading(true);
    setError(null);
    fetch(`${API_HISTORY}?part=${encodeURIComponent(part)}`)
      .then(r => r.json())
      .then((res: { code: number; message: string; data: HistoryResponse | null }) => {
        if (res.code !== 0 || !res.data) {
          setError(res.message || '查询失败');
          setData(null);
        } else {
          setData(res.data);
        }
      })
      .catch(e => setError(`查询失败：${(e as Error).message}`))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (initialPart) loadHistory(initialPart);
  }, [initialPart, loadHistory]);

  const summary = data?.summary;
  const records = data?.records ?? [];

  return (
    <div className="pj-impact-page">
      <div className="pj-impact-topbar">
        <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
          <ArrowLeft size={13} /> 返回
        </button>
        <h1 className="pj-impact-title">历史归因</h1>
      </div>

      <div className="pj-impact-controls">
        <input
          type="text"
          className="pj-impact-input"
          value={partInput}
          onChange={e => setPartInput(e.target.value)}
          placeholder="物料名（如 Polyfuse 1A 1812）"
        />
        <button
          type="button"
          className="pj-impact-go"
          onClick={() => loadHistory(partInput)}
          disabled={loading}
        >
          {loading ? '查询中...' : '查询历史'}
        </button>
      </div>

      {error ? <p className="pj-impact-error">{error}</p> : null}

      {data && summary ? (
        <>
          {summary.total === 0 ? (
            <div className="pj-impact-summary">
              <div className="pj-impact-summary-narrative">
                <Link to={`/intent/graph?entity=${encodeURIComponent(data.part_name)}&fromPath=${encodeURIComponent('/intent/history')}`} className="pj-entity-link">{data.part_name}</Link> 暂无历史处置记录，系统刚开始为该件累积经验。
              </div>
              <div className="pj-impact-summary-meta">
                数据来自系统飞轮第一层（scenario_knowledge），随每次处置完结自动沉淀
              </div>
            </div>
          ) : (
            <div className="pj-impact-summary">
              <div className="pj-impact-summary-narrative">
                <Link to={`/intent/graph?entity=${encodeURIComponent(data.part_name)}&fromPath=${encodeURIComponent('/intent/history')}`} className="pj-entity-link">{data.part_name}</Link> 历史共处置 {summary.total} 次，
                {Object.entries(summary.path_distribution).map(([p, c], i, arr) => (
                  <span key={p}>
                    {PATH_LABEL[p] || p} {c} 次{i < arr.length - 1 ? ' / ' : ''}
                  </span>
                ))}
                {summary.rejection_count > 0 ? (
                  <>
                    {'，'}其中 {summary.rejection_count} 次曾被驳回（驳回率 {summary.rejection_rate_pct}%）
                  </>
                ) : '，无驳回记录'}
                {summary.avg_duration_minutes != null ? `。平均处置时长 ${formatDuration(summary.avg_duration_minutes)}` : ''}
                {summary.avg_duration_minutes_rejected != null && summary.rejection_time_cost_pct != null ? (
                  <>
                    {'，'}<span className="pj-history-cost-warn">驳回链路平均 {formatDuration(summary.avg_duration_minutes_rejected)}（多耗 {summary.rejection_time_cost_pct}%）</span>
                  </>
                ) : null}
                {summary.total < 5 ? '。当前样本较少，规律性结论置信度有限。' : ''}
              </div>
              {summary.common_rejection_reasons.length > 0 ? (
                <div className="pj-impact-summary-meta">
                  常见驳回理由：{summary.common_rejection_reasons.map(r => `${REJECTION_LABEL[r.code] || r.code} × ${r.count}`).join('、')}
                </div>
              ) : null}
            </div>
          )}

          {data.category_lesson ? (
            <div className="pj-history-category-lesson">
              <span className="pj-history-category-lesson-label">系统归纳的同类件经验</span>
              <p className="pj-history-category-lesson-body">{data.category_lesson}</p>
              {summary.category ? (
                <span className="pj-history-category-lesson-meta">
                  归纳范围:{summary.category} 类件 · 来自 {summary.source === 'patterns' ? '飞轮第二层归纳' : '实时聚合'}
                </span>
              ) : null}
            </div>
          ) : null}

          {records.length > 0 ? (
            <ul className="pj-impact-list">
              {records.map(r => (
                <li
                  key={r.scenario_id}
                  className={`pj-impact-card pj-impact-card--${r.had_rejection ? 'high' : 'low'}`}
                >
                  <div className="pj-impact-card-head">
                    <span className={`pj-impact-card-sev pj-impact-card-sev--${r.had_rejection ? 'high' : 'low'}`}>
                      {r.had_rejection ? '有驳回' : '一次通过'}
                    </span>
                    <span className="pj-impact-card-mo">
                      <Link to={`/intent/graph?entity=${encodeURIComponent(r.event_id)}&fromPath=${encodeURIComponent('/intent/history')}`} className="pj-entity-link">{r.event_id}</Link>
                    </span>
                    <span className="pj-impact-card-customer">最终路径：{PATH_LABEL[r.resolution_path] || r.resolution_path}</span>
                    <time className="pj-impact-card-due">{formatDate(r.started_at)}</time>
                  </div>
                  <p className="pj-impact-card-narr">{r.lesson}</p>
                  <div className="pj-impact-card-meta">
                    {r.decision_chain.map((step, i) => (
                      <span key={i}>
                        {ROLE_LABEL[step.role] || step.role}
                        {' '}
                        {ACTION_LABEL[step.action] || step.action}
                        {step.rejection_code ? `（${REJECTION_LABEL[step.rejection_code] || step.rejection_code}）` : ''}
                        {step.to_part ? `（→ ${step.to_part}）` : ''}
                        {i < r.decision_chain.length - 1 ? ' → ' : ''}
                      </span>
                    ))}
                  </div>
                  {r.resolved_at ? (
                    <p className="pj-impact-card-rejected-note">
                      处置时长：{(() => {
                        try {
                          const t1 = new Date(r.started_at).getTime();
                          const t2 = new Date(r.resolved_at).getTime();
                          return formatDuration(Math.round((t2 - t1) / 60000));
                        } catch { return '—'; }
                      })()} · 完成于 {formatDate(r.resolved_at)}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
