import { useEffect, useState, useCallback, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle, XCircle, RefreshCw, AlertTriangle, FileSearch, History, Layers, Info, ChevronDown, CheckCircle2, Zap, PackageOpen } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import AgentWorkPanel from '@/components/workbench/AgentWorkPanel';

const ORCHESTRATOR = '/orchestrator';

interface DecisionContextFact { label: string; value: string; }

interface UpstreamDecision {
  decided_by_role: string;
  decided_by_label: string;
  decided_at: string;
  observed_data: string[];
  rationale: string;
  next_action: string;
}

interface CandidateCompatibility {
  electrical?: string;
  mechanical?: string;
  process?: string;
}

interface SubstitutionCandidate {
  to_part_name: string;
  compatibility: CandidateCompatibility;
  source_note?: string;
}

interface DecisionContext {
  facts: DecisionContextFact[];
  upstream_decisions: UpstreamDecision[];
  substitution_candidates: SubstitutionCandidate[];
}

interface ApprovalContext {
  approved_at: string;
  approved_by_role: string;
  approved_by_label: string;
  rationale: string;
  compatibility_verified?: CandidateCompatibility | null;
  to_part_name?: string | null;
  source_note?: string | null;
}

interface SubstitutionApplication {
  application_id: string;
  partName: string;
  eventId: string;
  status: string;
  approved_at: string | null;
  category: string;
  tracking?: { current_step?: string; steps?: Array<{ key: string; label: string; completed_at: string | null }> } | null;
  decision_context?: DecisionContext;
  approval_context?: ApprovalContext;
}

const STEP_DONE = (app: SubstitutionApplication, key: string) => {
  return Boolean(app.tracking?.steps?.find(s => s.key === key)?.completed_at);
};

function isPendingEngineering(app: SubstitutionApplication): boolean {
  if (app.status !== 'mock_executed') return false;
  return !STEP_DONE(app, 'engineering_approved');
}

function formatTime(iso: string | null): string {
  if (!iso) return '—';
  try { return new Date(iso).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }); }
  catch { return iso; }
}

export default function SubstitutionReviewPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [apps, setApps]               = useState<SubstitutionApplication[]>([]);
  const [selectedId, setSelectedId]   = useState(searchParams.get('id') ?? '');
  const [detail, setDetail]           = useState<SubstitutionApplication | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [busy, setBusy]               = useState(false);
  const [error, setError]             = useState<string | null>(null);
  // 三折叠面板状态（默认全开）
  const [panelInfo, setPanelInfo]     = useState(true);
  const [panelCompat, setPanelCompat] = useState(true);
  const [panelAction, setPanelAction] = useState(true);
  // 驳回原因 modal 状态
  const [rejectModalOpen, setRejectModalOpen] = useState(false);
  const [rejectReasonCode, setRejectReasonCode] = useState<string>('compatibility_insufficient');
  const [rejectReasonText, setRejectReasonText] = useState('');

  const selectedItemRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (selectedItemRef.current) {
      selectedItemRef.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }, [selectedId]);

  const loadList = useCallback(() => {
    setLoadingList(true);
    setError(null);
    fetch(`${ORCHESTRATOR}/substitution/applications`)
      .then(r => { if (!r.ok) throw new Error(`${r.status}`); return r.json(); })
      .then(d => {
        const list: SubstitutionApplication[] = d.applications ?? [];
        setApps(list);
        if (!selectedId && list.length > 0) setSelectedId(list[0].application_id);
      })
      .catch(e => setError(`列表加载失败：${(e as Error).message}`))
      .finally(() => setLoadingList(false));
  }, [selectedId]);

  const loadDetail = useCallback((id: string) => {
    if (!id) return;
    setLoadingDetail(true);
    fetch(`${ORCHESTRATOR}/substitution/applications/${id}`)
      .then(r => { if (!r.ok) throw new Error(`${r.status}`); return r.json(); })
      .then(d => setDetail(d as SubstitutionApplication))
      .catch(() => setDetail(null))
      .finally(() => setLoadingDetail(false));
  }, []);

  useEffect(() => { loadList(); }, []);
  useEffect(() => { if (selectedId) loadDetail(selectedId); }, [selectedId, loadDetail]);

  // 批准后轮询：系统自动推进 wms_substitution_active / event_resolved，5s 刷一次直到完成
  useEffect(() => {
    if (!selectedId) return;
    if (!detail) return;
    if (detail.status === 'rejected') return;
    if (detail.tracking?.current_step === 'event_resolved') return;
    if (isPendingEngineering(detail)) return; // 还没批准，不轮询
    const timer = setInterval(() => {
      fetch(`${ORCHESTRATOR}/substitution/applications/${selectedId}`)
        .then(r => r.ok ? r.json() : null)
        .then(d => { if (d) setDetail(d as SubstitutionApplication); })
        .catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [selectedId, detail]);

  const REJECT_REASONS = [
    { code: 'compatibility_insufficient', label: '兼容性不足（电气/机械参数偏差超阈值）' },
    { code: 'cost_exceeds_budget',         label: '替代件成本超预算' },
    { code: 'process_route_conflict',      label: '工艺路线冲突，需调整 SMT/装配参数' },
    { code: 'alternative_out_of_stock',    label: '替代件库存不足，无法即时启用' },
    { code: 'information_incomplete',      label: '申请信息不全，无法判定' },
    { code: 'other',                       label: '其他原因（请填写说明）' },
  ];

  const handleDecision = async (decision: 'approve' | 'reject', toPart?: string) => {
    if (!detail || busy) return;
    if (decision === 'reject') {
      setRejectReasonCode('compatibility_insufficient');
      setRejectReasonText('');
      setRejectModalOpen(true);
      return;
    }

    const rationale = '兼容性分析通过，批准启用替代件';
    setBusy(true);
    try {
      await fetch(`${ORCHESTRATOR}/substitution/applications/${detail.application_id}/decision`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision,
          decided_by: { role: 'engineer', user_id: 'mock-engineer-01' },
          rationale,
          to_part: toPart ? { name: toPart } : undefined,
        }),
      });
      loadList();
      loadDetail(detail.application_id);
    } catch {
      // ignore
    } finally {
      setBusy(false);
    }
  };

  const submitRejection = async () => {
    if (!detail || busy) return;
    const codeLabel = REJECT_REASONS.find(r => r.code === rejectReasonCode)?.label ?? '';
    const text = rejectReasonText.trim();
    let rationale: string;
    if (rejectReasonCode === 'other') {
      if (!text) { window.alert('请填写其他原因说明'); return; }
      rationale = text;
    } else {
      rationale = text ? `${codeLabel}：${text}` : codeLabel;
    }

    setRejectModalOpen(false);
    setBusy(true);
    try {
      await fetch(`${ORCHESTRATOR}/substitution/applications/${detail.application_id}/decision`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          decision: 'reject',
          decided_by: { role: 'engineer', user_id: 'mock-engineer-01' },
          rationale,
          rejection_code: rejectReasonCode,
        }),
      });
      loadList();
      loadDetail(detail.application_id);
    } catch {
      // ignore
    } finally {
      setBusy(false);
    }
  };

  const pendingCount = apps.filter(isPendingEngineering).length;

  // ── 列1：申请清单 ─────────────────────────────────────────────────────────
  const eventListColumn = (
    <div className="pj-msw-col">
      <div className="pj-msw-col-head">
        <span className="pj-msw-col-label">替代件申请</span>
        {!loadingList && !error && (
          <span className="pj-msw-col-cnt">{apps.length}</span>
        )}
      </div>
      <div className="pj-msw-event-list">
        {loadingList && <div className="pj-sub-empty">加载中…</div>}
        {error && (
          <div className="pj-wb2-error-block" style={{ margin: '8px' }}>
            <span className="pj-wb2-error-msg">{error}</span>
            <button type="button" className="pj-wb2-retry-btn" onClick={loadList}>
              <RefreshCw size={11} /> 重试
            </button>
          </div>
        )}
        {!loadingList && !error && apps.length === 0 && (
          <div className="pj-msw-empty">
            <PackageOpen size={28} opacity={0.35} />
            <span>暂无替代件审批申请</span>
          </div>
        )}
        {!loadingList && apps.map(app => {
          const pending = isPendingEngineering(app);
          const urg = pending ? 'high' : 'normal';
          return (
            <button
              key={app.application_id}
              ref={app.application_id === selectedId ? selectedItemRef : null}
              type="button"
              className={`pj-msw-event-item pj-msw-event-item--${urg}${app.application_id === selectedId ? ' is-selected' : ''}`}
              onClick={() => setSelectedId(app.application_id)}
            >
              <div className="pj-msw-event-row">
                <span className="pj-msw-event-dot" />
                <span className="pj-msw-event-name">{app.partName}</span>
                <span className="pj-msw-event-pri">{pending ? '待审' : '已决'}</span>
              </div>
              <span className="pj-msw-event-scope">{app.application_id}</span>
            </button>
          );
        })}
      </div>
    </div>
  );

  // ── 列2：主内容 三折叠面板 ────────────────────────────────────────────────
  const mainColumn = (
    <div className="pj-msw-main">
      {!detail && loadingDetail && <div className="pj-msw-empty">加载详情…</div>}
      {!detail && !loadingDetail && (
        <div className="pj-msw-empty">
          <PackageOpen size={32} opacity={0.25} />
          <span>从左侧选择一个替代件申请</span>
        </div>
      )}

      {detail && (
        <>
          {/* 面板1：事件概况（缺料事实 + 上游决策依据） */}
          <div className="pj-msw-panel">
            <button
              type="button"
              className={`pj-msw-panel-trigger${panelInfo ? ' open' : ''}`}
              onClick={() => setPanelInfo(v => !v)}
            >
              <span className="pj-msw-panel-icon pj-msw-panel-icon--info"><Info size={13} /></span>
              <span className="pj-msw-panel-label">事件概况 · 上游决策依据</span>
              <span className="pj-msw-panel-meta">{detail.partName}</span>
              <ChevronDown size={14} className={`pj-msw-panel-chevron${panelInfo ? ' open' : ''}`} />
            </button>
            {panelInfo && (
              <div className="pj-msw-panel-body">
                {/* 四列指标 */}
                <div className="pj-msw-ov-stats">
                  <div className="pj-msw-ov-metrics">
                    <div className="pj-msw-ov-stat">
                      <span className="pj-msw-ov-stat-val pj-msw-ov-stat-val--critical">
                        {detail.partName}
                      </span>
                      <span className="pj-msw-ov-stat-label">缺料对象</span>
                    </div>
                    <div className="pj-msw-ov-vsep" />
                    <div className="pj-msw-ov-stat">
                      <span className="pj-msw-ov-stat-val pj-msw-ov-stat-val--pri pj-msw-ov-stat-val--p1">
                        {isPendingEngineering(detail) ? '待审批' : '已决策'}
                      </span>
                      <span className="pj-msw-ov-stat-label">当前状态</span>
                    </div>
                    <div className="pj-msw-ov-vsep" />
                    <div className="pj-msw-ov-stat">
                      <span className="pj-msw-ov-stat-val pj-msw-ov-stat-val--sys">{detail.eventId}</span>
                      <span className="pj-msw-ov-stat-label">关联事件</span>
                    </div>
                  </div>
                </div>

                {detail.decision_context?.facts && detail.decision_context.facts.length > 0 && (
                  <div className="pj-sub-facts-block">
                    <span className="pj-msw-ov-section-label"><FileSearch size={11} style={{verticalAlign:'middle'}} /> 缺料事实</span>
                    <ul className="pj-sub-facts">
                      {detail.decision_context.facts.map((f, i) => (
                        <li key={i}>
                          <span className="pj-sub-fact-label">{f.label}：</span>
                          <span className="pj-sub-fact-value">{f.value}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {detail.decision_context?.upstream_decisions && detail.decision_context.upstream_decisions.length > 0 && (
                  <div className="pj-sub-upstream-block">
                    <span className="pj-msw-ov-section-label"><History size={11} style={{verticalAlign:'middle'}} /> 上游决策依据</span>
                    <ul className="pj-sub-upstream">
                      {detail.decision_context.upstream_decisions.map((u, i) => (
                        <li key={i} className="pj-sub-upstream-item">
                          <div className="pj-sub-upstream-head">
                            <span className="pj-sub-upstream-role">{u.decided_by_label}</span>
                            <span className="pj-sub-upstream-time">{formatTime(u.decided_at)}</span>
                          </div>
                          <p className="pj-sub-upstream-rationale">{u.rationale}</p>
                          {u.observed_data.length > 0 && (
                            <ul className="pj-sub-upstream-data">
                              {u.observed_data.map((d, j) => <li key={j}>· {d}</li>)}
                            </ul>
                          )}
                          <p className="pj-sub-upstream-next">→ {u.next_action}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* 面板2：替代件兼容性分析 */}
          {detail.decision_context?.substitution_candidates && detail.decision_context.substitution_candidates.length > 0 && (
            <div className="pj-msw-panel">
              <button
                type="button"
                className={`pj-msw-panel-trigger${panelCompat ? ' open' : ''}`}
                onClick={() => setPanelCompat(v => !v)}
              >
                <span className="pj-msw-panel-icon pj-msw-panel-icon--impact"><Layers size={13} /></span>
                <span className="pj-msw-panel-label">替代件兼容性分析</span>
                <span className="pj-msw-ai-tag"><Zap size={10} /> 系统分析</span>
                <ChevronDown size={14} className={`pj-msw-panel-chevron${panelCompat ? ' open' : ''}`} />
              </button>
              {panelCompat && (
                <div className="pj-msw-panel-body">
                  <ul className="pj-sub-candidates">
                    {detail.decision_context.substitution_candidates.map((c, i) => (
                      <li key={i} className="pj-sub-candidate">
                        <div className="pj-sub-candidate-head">
                          <span className="pj-sub-candidate-from">{detail.partName}</span>
                          <span className="pj-sub-candidate-arrow">→</span>
                          <span className="pj-sub-candidate-name">{c.to_part_name}</span>
                        </div>
                        <ul className="pj-sub-candidate-compat">
                          {c.compatibility.electrical && (
                            <li><span className="pj-sub-compat-tag pj-sub-compat-tag--ok">电气</span><span>{c.compatibility.electrical}</span></li>
                          )}
                          {c.compatibility.mechanical && (
                            <li><span className="pj-sub-compat-tag pj-sub-compat-tag--ok">机械</span><span>{c.compatibility.mechanical}</span></li>
                          )}
                          {c.compatibility.process && (
                            <li><span className="pj-sub-compat-tag pj-sub-compat-tag--ok">工艺</span><span>{c.compatibility.process}</span></li>
                          )}
                        </ul>
                        {c.source_note && <p className="pj-sub-candidate-note">{c.source_note}</p>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* 面板3：审批决策 / 执行进度 */}
          <div className="pj-msw-panel">
            <button
              type="button"
              className={`pj-msw-panel-trigger${panelAction ? ' open' : ''}`}
              onClick={() => setPanelAction(v => !v)}
            >
              <span className="pj-msw-panel-icon pj-msw-panel-icon--action"><CheckCircle2 size={13} /></span>
              <span className="pj-msw-panel-label">{isPendingEngineering(detail) ? '审批决策' : '执行进度'}</span>
              <ChevronDown size={14} className={`pj-msw-panel-chevron${panelAction ? ' open' : ''}`} />
            </button>
            {panelAction && (
              <div className="pj-msw-panel-body">
                {isPendingEngineering(detail) && (
                  <div className="pj-sub-actions-row">
                    <button
                      type="button"
                      className="pj-sub-btn pj-sub-btn--approve"
                      disabled={busy}
                      onClick={() => handleDecision('approve', detail.decision_context?.substitution_candidates?.[0]?.to_part_name)}
                    >
                      <CheckCircle size={13} /> 批准并启用替代
                    </button>
                    <button
                      type="button"
                      className="pj-sub-btn pj-sub-btn--reject"
                      disabled={busy}
                      onClick={() => handleDecision('reject')}
                    >
                      <XCircle size={13} /> 驳回申请
                    </button>
                  </div>
                )}

                {!isPendingEngineering(detail) && detail.status !== 'rejected' && detail.tracking?.steps && (
                  <>
                    {detail.approval_context && (
                      <div className="pj-sub-approval-ctx">
                        <div className="pj-sub-approval-ctx-head">
                          <CheckCircle size={13} />
                          <span>{detail.approval_context.approved_by_label} 已确认 · {formatTime(detail.approval_context.approved_at)}</span>
                        </div>
                        {detail.approval_context.to_part_name && (
                          <p className="pj-sub-approval-ctx-target">采用替代件：<strong>{detail.approval_context.to_part_name}</strong></p>
                        )}
                        {detail.approval_context.compatibility_verified && (
                          <ul className="pj-sub-approval-ctx-compat">
                            {detail.approval_context.compatibility_verified.electrical && (
                              <li><span className="pj-sub-compat-tag pj-sub-compat-tag--ok">电气</span><span>{detail.approval_context.compatibility_verified.electrical}</span></li>
                            )}
                            {detail.approval_context.compatibility_verified.mechanical && (
                              <li><span className="pj-sub-compat-tag pj-sub-compat-tag--ok">机械</span><span>{detail.approval_context.compatibility_verified.mechanical}</span></li>
                            )}
                            {detail.approval_context.compatibility_verified.process && (
                              <li><span className="pj-sub-compat-tag pj-sub-compat-tag--ok">工艺</span><span>{detail.approval_context.compatibility_verified.process}</span></li>
                            )}
                          </ul>
                        )}
                        {detail.approval_context.rationale && (
                          <p className="pj-sub-approval-ctx-rationale">{detail.approval_context.rationale}</p>
                        )}
                      </div>
                    )}
                    <ul className="pj-sub-tracking-steps">
                      {detail.tracking.steps.map(step => (
                        <li key={step.key} className={`pj-sub-tracking-step ${step.completed_at ? 'done' : 'pending'}`}>
                          <span className="pj-sub-tracking-dot" />
                          <span className="pj-sub-tracking-label">{step.label}</span>
                          <span className="pj-sub-tracking-time">{step.completed_at ? formatTime(step.completed_at) : '等待系统推进…'}</span>
                        </li>
                      ))}
                    </ul>
                    {detail.tracking.current_step !== 'event_resolved' && (
                      <p className="pj-sub-decided-hint"><AlertTriangle size={13} /> 系统正在自动推进后续步骤，采购员侧可实时查看进度</p>
                    )}
                    {detail.tracking.current_step === 'event_resolved' && (
                      <p className="pj-sub-resolved-hint"><CheckCircle size={13} /> 替代件流程已完成，缺口已解决</p>
                    )}
                  </>
                )}

                {!isPendingEngineering(detail) && detail.status === 'rejected' && (
                  <p className="pj-sub-decided-hint"><AlertTriangle size={13} /> 申请已驳回</p>
                )}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );

  // ── 列3：右侧栏 ──────────────────────────────────────────────────────────
  const sideColumn = (
    <div className="pj-msw-side">
      <AgentWorkPanel agentName="engineer-agent" />
      {detail && (
        <div className="pj-msw-side-card">
          <span className="pj-msw-side-label">当前查看</span>
          <p className="pj-msw-side-entity">{detail.partName}</p>
          <p className="pj-msw-side-summary">{detail.application_id}</p>
          <p className="pj-msw-side-scope">关联事件：{detail.eventId}</p>
        </div>
      )}
    </div>
  );

  return (
    <PageTransition>
      <div className="pj-msw-root">
        {/* Header */}
        <div className="pj-msw-header">
          <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
            <ArrowLeft size={13} /> 返回
          </button>
          <h1 className="pj-msw-title">{detail?.partName ? `${detail.partName} 替代件审批` : '工艺员替代件审批'}</h1>
          <div className="pj-msw-ai-badge">
            <span className="pj-msw-ai-dot" />
            待审批 {pendingCount} 件
          </div>
        </div>

        {/* Body：三列 */}
        <div className="pj-msw-body">
          {eventListColumn}
          <div className="pj-msw-content">
            {mainColumn}
            {sideColumn}
          </div>
        </div>

        {rejectModalOpen && (
          <div className="pj-sub-modal-mask" onClick={() => setRejectModalOpen(false)}>
            <div className="pj-sub-modal" onClick={e => e.stopPropagation()}>
              <h3 className="pj-sub-modal-title">驳回原因</h3>
              <p className="pj-sub-modal-desc">驳回原因将传给采购员侧，作为重新决策的依据，并写入飞轮知识库</p>
              <ul className="pj-sub-modal-options">
                {REJECT_REASONS.map(r => (
                  <li key={r.code}>
                    <label className={`pj-sub-modal-option ${rejectReasonCode === r.code ? 'selected' : ''}`}>
                      <input
                        type="radio"
                        name="reject-reason"
                        value={r.code}
                        checked={rejectReasonCode === r.code}
                        onChange={() => setRejectReasonCode(r.code)}
                      />
                      <span>{r.label}</span>
                    </label>
                  </li>
                ))}
              </ul>
              <textarea
                className="pj-sub-modal-textarea"
                placeholder={rejectReasonCode === 'other' ? '请填写其他原因（必填）' : '可补充说明（可选）'}
                value={rejectReasonText}
                onChange={e => setRejectReasonText(e.target.value)}
                rows={3}
              />
              <div className="pj-sub-modal-actions">
                <button type="button" className="pj-sub-modal-btn pj-sub-modal-btn--cancel" onClick={() => setRejectModalOpen(false)}>取消</button>
                <button type="button" className="pj-sub-modal-btn pj-sub-modal-btn--confirm" onClick={submitRejection}>确认驳回</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </PageTransition>
  );
}
