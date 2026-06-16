import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams, Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { useAgentTimeline } from '@/hooks/useAgentTimeline';

const API_PREDICT = '/api/v1/intent/impact-prediction';
const API_FEEDBACK = '/api/v1/intent/impact-prediction/feedback';

interface Prediction {
  mo_ref: string;
  mo_status: string;
  completeness_pct: number;
  current_step: string;
  due_date: string;
  so_ref: string;
  customer_name: string;
  qty_required: number;
  qty_in_stock: number;
  shortage: number;
  eta_date: string;
  days_late: number | null;
  severity: 'critical' | 'high' | 'medium' | 'low';
  narrative: string;
}

interface Feedback {
  user_response: 'accepted' | 'rejected_specific' | 'full_rejected';
  rejected_mo_refs: string[];
  rationale: string | null;
  predicted_at: string | null;
}

interface PatternsInsight {
  summary: string | null;
  risk_warning: string | null;
  sample_level: 'rich' | 'moderate' | 'sparse' | null;
  history_count: number;
  primary_path: string | null;
  avg_duration_normal_minutes: number | null;
  avg_duration_rejected_minutes: number | null;
  rejection_rate_pct: number;
  rejection_time_cost_pct: number | null;
}

interface PredictionResponse {
  predictions: Prediction[];
  rules_fired: string[];
  narrative: string;
  confidence: 'high' | 'medium' | 'unknown';
  predicted_at: string;
  unaffected_count: number;
  feedbacks?: Feedback[];
  patterns_insight?: PatternsInsight | null;
}

const REJECTION_OPTIONS = [
  { code: 'have_buffer_stock', label: '库存有暂存件未计入' },
  { code: 'process_workaround', label: '工艺可绕开此件' },
  { code: 'customer_negotiated', label: '客户已沟通延期' },
  { code: 'mo_reschedulable', label: '工单可改排程' },
  { code: 'other', label: '其他（自由文本）' },
];

const SEVERITY_LABEL: Record<Prediction['severity'], string> = {
  critical: '严重逾期',
  high: '高风险',
  medium: '中风险',
  low: '不受影响',
};

function formatTimeAgo(iso: string): string {
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 60) return '刚刚';
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
  return `${Math.floor(diff / 3600)} 小时前`;
}

export default function IntentImpactPredictPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialPart = searchParams.get('part') ?? '';
  const initialDays = parseInt(searchParams.get('days') ?? '2', 10);
  const { prepend: prependTimeline } = useAgentTimeline();

  const [partInput, setPartInput] = useState(initialPart);
  const [daysInput, setDaysInput] = useState(initialDays);
  const [data, setData] = useState<PredictionResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showUnaffected, setShowUnaffected] = useState(false);
  const [rejectModal, setRejectModal] = useState<{ scope: 'specific' | 'full'; mo_ref?: string } | null>(null);
  const [rejectChoice, setRejectChoice] = useState<string>('');
  const [rejectText, setRejectText] = useState('');
  const [feedbackDone, setFeedbackDone] = useState<string | null>(null);

  const loadPrediction = useCallback((part: string, days: number) => {
    if (!part.trim()) return;
    setLoading(true);
    setError(null);
    setFeedbackDone(null);
    fetch(`${API_PREDICT}?part=${encodeURIComponent(part)}&days=${days}`)
      .then(r => r.json())
      .then((res: { code: number; message: string; data: PredictionResponse | null }) => {
        if (res.code !== 0 || !res.data) {
          setError(res.message || '预测失败');
          setData(null);
        } else {
          setData(res.data);
        }
      })
      .catch(e => setError(`预测请求失败：${(e as Error).message}`))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (initialPart) loadPrediction(initialPart, initialDays);
  }, [initialPart, initialDays, loadPrediction]);

  const submitFeedback = (scope: 'accepted' | 'rejected_specific' | 'full_rejected', mo_refs: string[] = [], rationale = '') => {
    if (!data) return;
    fetch(API_FEEDBACK, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        part: partInput,
        days: daysInput,
        user_response: scope,
        rejected_mo_refs: mo_refs,
        rationale,
      }),
    }).then(r => r.json()).then(res => {
      if (res.code === 0) {
        setFeedbackDone(scope === 'accepted' ? '已记录采纳，系统会用这反馈优化下次推荐' : '已记录驳回理由，系统会用这反馈优化下次推荐');
        // 写入首页时间轴 — 让反馈在首页/换角色后仍可追溯（Layer 2 找得回）
        const action = scope === 'rejected_specific'
          ? `驳回了 ${partInput} 影响预测中 ${mo_refs.length} 张工单的判断`
          : (scope === 'full_rejected'
              ? `标记 ${partInput} 整体影响预测不准确`
              : `采纳了 ${partInput} 影响预测`);
        prependTimeline({
          id: `impact-feedback-${Date.now()}`,
          time: new Date().toISOString(),
          agentRole: 'user',
          agentLabel: '你',
          action,
          trigger: rationale || (scope === 'accepted' ? '判断系统推理合理' : ''),
          evidenceLabel: '查看完整预测',
          evidenceUrl: `/intent/impact?part=${encodeURIComponent(partInput)}&days=${daysInput}`,
          status: 'done',
          source: 'user',
        });
        // 重新拉数据让 feedbacks 立刻可见
        loadPrediction(partInput, daysInput);
      }
    }).catch(() => {});
  };

  const handleAccept = () => submitFeedback('accepted');
  const handleRejectFull = () => setRejectModal({ scope: 'full' });
  const handleRejectSpecific = (mo_ref: string) => setRejectModal({ scope: 'specific', mo_ref });

  const submitRejectModal = () => {
    if (!rejectModal) return;
    const rationale = rejectChoice === 'other' ? rejectText : (REJECTION_OPTIONS.find(o => o.code === rejectChoice)?.label || '');
    if (!rationale) return;
    if (rejectModal.scope === 'full') {
      submitFeedback('full_rejected', [], rationale);
    } else if (rejectModal.mo_ref) {
      submitFeedback('rejected_specific', [rejectModal.mo_ref], rationale);
    }
    setRejectModal(null);
    setRejectChoice('');
    setRejectText('');
  };

  const visiblePredictions = showUnaffected
    ? (data?.predictions ?? [])
    : (data?.predictions ?? []).filter(p => p.severity !== 'low');

  // 历史反馈：被驳回的 mo_refs 集合 + 整体反馈状态
  const feedbacks = data?.feedbacks ?? [];
  const rejectedMoRefs = new Set<string>();
  let lastFullFeedback: Feedback | null = null;
  for (const fb of feedbacks) {
    if (fb.user_response === 'rejected_specific') {
      fb.rejected_mo_refs.forEach(r => rejectedMoRefs.add(r));
    } else if (!lastFullFeedback && (fb.user_response === 'accepted' || fb.user_response === 'full_rejected')) {
      lastFullFeedback = fb;
    }
  }
  const rejectionRationale = (mo_ref: string): string | null => {
    for (const fb of feedbacks) {
      if (fb.user_response === 'rejected_specific' && fb.rejected_mo_refs.includes(mo_ref)) {
        return fb.rationale ?? null;
      }
    }
    return null;
  };

  return (
    <div className="pj-impact-page">
      <div className="pj-impact-topbar">
        <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
          <ArrowLeft size={13} /> 返回
        </button>
        <h1 className="pj-impact-title">影响预测</h1>
      </div>

      <div className="pj-impact-controls">
        <input
          type="text"
          className="pj-impact-input"
          value={partInput}
          onChange={e => setPartInput(e.target.value)}
          placeholder="物料名（如 Polyfuse 1A 1812）"
        />
        <span className="pj-impact-controls-label">假设延期</span>
        <input
          type="number"
          className="pj-impact-days"
          value={daysInput}
          onChange={e => setDaysInput(parseInt(e.target.value || '2', 10))}
          min={1}
          max={30}
        />
        <span className="pj-impact-controls-label">天</span>
        <button
          type="button"
          className="pj-impact-go"
          onClick={() => loadPrediction(partInput, daysInput)}
          disabled={loading}
        >
          {loading ? '推理中...' : '重新预测'}
        </button>
      </div>

      {error ? <p className="pj-impact-error">{error}</p> : null}

      {data ? (
        <>
          <div className="pj-impact-summary">
            <div className="pj-impact-summary-narrative">{data.narrative}</div>
            <div className="pj-impact-summary-meta">
              基于 {formatTimeAgo(data.predicted_at)} 库存与供应商交期判断 · 置信度 {data.confidence === 'high' ? '高' : data.confidence === 'medium' ? '中' : '未知'}
            </div>
            <details className="pj-impact-summary-rules">
              <summary>查看推理依据</summary>
              <ul>
                {data.rules_fired.map(r => <li key={r}><code>{r}</code></li>)}
              </ul>
            </details>
          </div>

          {data.patterns_insight && (data.patterns_insight.summary || data.patterns_insight.risk_warning) ? (
            <div className="pj-history-category-lesson" title="系统从历史处置中归纳的同类件经验">
              <span className="pj-history-category-lesson-label">系统归纳的处置经验</span>
              {data.patterns_insight.summary ? (
                <p className="pj-history-category-lesson-body">{data.patterns_insight.summary}</p>
              ) : null}
              {data.patterns_insight.risk_warning ? (
                <p className="pj-history-category-lesson-body pj-history-cost-warn">{data.patterns_insight.risk_warning}</p>
              ) : null}
              <span className="pj-history-category-lesson-meta">
                来自飞轮第二层归纳 · 样本 {data.patterns_insight.history_count} 条 · 可信度 {data.patterns_insight.sample_level === 'rich' ? '高' : data.patterns_insight.sample_level === 'moderate' ? '中' : '低'}
              </span>
            </div>
          ) : null}

          {(rejectedMoRefs.size > 0 || lastFullFeedback) ? (
            <div className="pj-impact-history-bar">
              {lastFullFeedback ? (
                <span className={`pj-impact-history-tag pj-impact-history-tag--${lastFullFeedback.user_response === 'accepted' ? 'accept' : 'reject'}`}>
                  {lastFullFeedback.user_response === 'accepted' ? '你已采纳本次预测' : '你已标记整体不准确'}
                  {lastFullFeedback.rationale ? ` · ${lastFullFeedback.rationale}` : ''}
                </span>
              ) : null}
              {rejectedMoRefs.size > 0 ? (
                <span className="pj-impact-history-tag pj-impact-history-tag--reject">
                  你驳回了 {rejectedMoRefs.size} 张工单的预测，系统将用这反馈优化下次推荐
                </span>
              ) : null}
            </div>
          ) : null}

          {feedbackDone ? <p className="pj-impact-feedback-done">{feedbackDone}</p> : null}

          {visiblePredictions.length === 0 ? (
            <p className="pj-impact-empty">当前条件下无受影响工单</p>
          ) : (
            <ul className="pj-impact-list">
              {visiblePredictions.map(p => {
                const isRejected = rejectedMoRefs.has(p.mo_ref);
                const rejReason = isRejected ? rejectionRationale(p.mo_ref) : null;
                return (
                  <li
                    key={p.mo_ref}
                    className={`pj-impact-card pj-impact-card--${p.severity}${isRejected ? ' pj-impact-card--rejected-by-user' : ''}`}
                  >
                    <div className="pj-impact-card-head">
                      <span className={`pj-impact-card-sev pj-impact-card-sev--${p.severity}`}>{SEVERITY_LABEL[p.severity]}</span>
                      <Link
                        to={`/intent/graph?entity=${encodeURIComponent(p.mo_ref)}&fromPath=${encodeURIComponent('/intent/impact')}`}
                        className="pj-impact-card-mo pj-entity-link"
                      >{p.mo_ref}</Link>
                      {p.customer_name || p.so_ref ? (
                        <span className="pj-impact-card-customer">{p.customer_name || ''} {p.so_ref ? `· ${p.so_ref}` : ''}</span>
                      ) : null}
                      <time className="pj-impact-card-due">交期 {p.due_date}</time>
                      {isRejected ? <span className="pj-impact-card-rejected-badge">已驳回</span> : null}
                    </div>
                    <p className="pj-impact-card-narr">{p.narrative}</p>
                    <div className="pj-impact-card-meta">
                      缺 {p.shortage} 件 · 当前 {p.current_step || '未开工'} · 完成度 {p.completeness_pct}%
                    </div>
                    {isRejected ? (
                      <p className="pj-impact-card-rejected-note">
                        你驳回了这条预测{rejReason ? `（${rejReason}）` : ''}
                      </p>
                    ) : (
                      p.severity !== 'low' ? (
                        <button
                          type="button"
                          className="pj-impact-card-reject"
                          onClick={() => handleRejectSpecific(p.mo_ref)}
                        >
                          我不同意，这条不会发生 →
                        </button>
                      ) : null
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          {data.unaffected_count > 0 || data.predictions.some(p => p.severity === 'low') ? (
            <button
              type="button"
              className="pj-impact-toggle-unaffected"
              onClick={() => setShowUnaffected(s => !s)}
            >
              {showUnaffected ? '隐藏不受影响工单' : `展开查看 ${data.predictions.filter(p => p.severity === 'low').length} 张不受影响工单`}
            </button>
          ) : null}

          {data.predictions.length > 0 && !feedbackDone ? (
            <div className="pj-impact-feedback-bar">
              <span className="pj-impact-feedback-prompt">这份预测对你有帮助吗？</span>
              <button type="button" className="pj-impact-feedback-accept" onClick={handleAccept}>采纳预测</button>
              <button type="button" className="pj-impact-feedback-reject" onClick={handleRejectFull}>整体不准确</button>
            </div>
          ) : null}
        </>
      ) : null}

      {rejectModal ? (
        <div className="pj-impact-modal-mask" onClick={() => setRejectModal(null)}>
          <div className="pj-impact-modal" onClick={e => e.stopPropagation()}>
            <h3>{rejectModal.scope === 'full' ? '整体预测不准确' : `驳回 ${rejectModal.mo_ref} 这条预测`}</h3>
            <p className="pj-impact-modal-prompt">请告诉系统为什么，帮助下次更准：</p>
            <ul className="pj-impact-modal-options">
              {REJECTION_OPTIONS.map(opt => (
                <li key={opt.code}>
                  <label>
                    <input
                      type="radio"
                      name="rejection"
                      checked={rejectChoice === opt.code}
                      onChange={() => setRejectChoice(opt.code)}
                    />
                    {opt.label}
                  </label>
                </li>
              ))}
            </ul>
            {rejectChoice === 'other' ? (
              <textarea
                className="pj-impact-modal-text"
                value={rejectText}
                onChange={e => setRejectText(e.target.value)}
                placeholder="请说明..."
                rows={3}
              />
            ) : null}
            <div className="pj-impact-modal-actions">
              <button type="button" className="pj-impact-modal-cancel" onClick={() => setRejectModal(null)}>取消</button>
              <button type="button" className="pj-impact-modal-confirm" onClick={submitRejectModal} disabled={!rejectChoice}>提交</button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
