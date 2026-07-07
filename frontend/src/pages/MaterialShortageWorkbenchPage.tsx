import { useEffect, useState, useCallback, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, RefreshCw, PackageOpen, History, TrendingUp, Zap, Info, AlertTriangle, CheckCircle2, ChevronDown } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import ImpactCascadeChain from '@/components/workbench/material-shortage/ImpactCascadeChain';
import DraftPOCard, { type DraftPO } from '@/components/workbench/material-shortage/DraftPOCard';
import { proposalToDraftPO } from '@/components/workbench/material-shortage/draftPoAdapter';
import CandidatesCompareCard, { type Candidate } from '@/components/workbench/material-shortage/CandidatesCompareCard';
import AgentWorkPanel from '@/components/workbench/AgentWorkPanel';
import { useAgentTimeline } from '@/hooks/useAgentTimeline';
import type { ImpactChainData } from '@/components/workbench/material-shortage/ImpactCascadeChain';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

interface ShortageEvent {
  eventId: string;
  title: string;
  priority: string;
  status: string;
  affectedEntity: string;
  affectedScope: string;
  businessSummary: string;
  businessImpactLevel: string;
  appId?: string;
}

/** appId → { worker, label } 映射
 *  worker 对应 agents_service/ 目录的真数字员工（agent.yaml），
 *  label 对应 role_registry 的 agentLabel，用于面板标题。
 *  当前仅 procurement 有真数字员工，其余场景优雅降级。 */
const APP_AGENT_MAP: Record<string, { worker: string; label: string }> = {
  'material-shortage':       { worker: 'procurement-agent', label: '采购助手' },
  'equipment-calibration':   { worker: 'inspector-agent',    label: '设备助手' },
  'facility-access':         { worker: 'workshop-agent',     label: '车间主任' },
  'evt_6566e8':             { worker: 'engineer-agent',     label: '工艺助手' },
};

interface PoContext {
  poId?: string;
  poReference?: string;
  supplierId?: string;
  supplierName?: string;
  supplierOnTimeRate?: number | null;
  supplierRiskFlag?: string | null;
  qtyOrdered?: number;
  qtyReceived?: number;
  expectedArrival?: string;
  daysOverdue?: number;
  creationDate?: string;
  status?: string;
}

interface EventDetail {
  affectedScope?: string;
  impactSummary?: string;
  recommendedAction?: string;
  actionDescription?: string;
  priority?: string;
  sourceSystem?: string;
  data?: { shortage?: number; stock?: number; safety?: number };
  poContext?: PoContext | null;
}

function urgencyClass(evt: ShortageEvent): string {
  const lvl = (evt.businessImpactLevel || '').toLowerCase();
  const pri = (evt.priority || '').toLowerCase();
  if (lvl === 'critical' || pri === 'p1') return 'critical';
  if (lvl === 'high' || pri === 'p2') return 'high';
  return 'normal';
}

function SkeletonLine({ w = '80%', h = 13 }: { w?: string; h?: number }) {
  return <div className="pj-wb2-skeleton" style={{ width: w, height: h, borderRadius: 6 }} />;
}

function EventListSkeleton() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4, padding: '8px 10px' }}>
      {[1, 2, 3, 4, 5].map(i => (
        <div key={i} style={{ padding: '9px 12px', display: 'flex', flexDirection: 'column', gap: 6 }}>
          <SkeletonLine w="65%" />
          <SkeletonLine w="85%" h={11} />
        </div>
      ))}
    </div>
  );
}

function CascadeSkeleton() {
  return (
    <div className="pj-cascade-root">
      <div className="pj-indicator-col">
        {[1,2,3,4,5].map(i => <SkeletonLine key={i} w="90%" h={26} />)}
      </div>
      <div className="pj-cascade-chain" style={{ gap: 8 }}>
        {[1,2,3,4].map(i => <SkeletonLine key={i} w="100%" h={56} />)}
      </div>
    </div>
  );
}

/** 将 orchestrator proposal 转为 DraftPO——由 draftPoAdapter 提供单一真相源 */

export default function MaterialShortageWorkbenchPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const initialEventId = searchParams.get('eventId') ?? '';
  const initialProposalId = searchParams.get('proposalId') ?? '';

  const [events, setEvents]               = useState<ShortageEvent[]>([]);
  const [selectedId, setSelectedId]       = useState(initialEventId);
  const [loadingEvents, setLoadingEvents] = useState(true);
  const [eventsError, setEventsError]     = useState(false);

  const [impactChain, setImpactChain]     = useState<ImpactChainData | null>(null);
  const [loadingChain, setLoadingChain]   = useState(false);
  const [chainError, setChainError]       = useState(false);

  const [eventDetail, setEventDetail]     = useState<EventDetail | null>(null);
  const [candidates, setCandidates]       = useState<Candidate[]>([]);
  const [panelInfo, setPanelInfo]         = useState(true);
  const [panelImpact, setPanelImpact]     = useState(true);

  // 从 orchestrator proposal 预加载 PO 数据（时间轴 proposalId 跳转路径）
  const [preloadedPOData, setPreloadedPOData] = useState<DraftPO[] | null>(null);
  const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';
  const [panelAction, setPanelAction]     = useState(true);

  const selectedItemRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (selectedItemRef.current) {
      selectedItemRef.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }, [selectedId]);

  const { prepend: prependTimeline } = useAgentTimeline();

  // proposalId 存在时从 orchestrator 预加载 PO 数据，跳过 ontology draft-po
  useEffect(() => {
    if (!initialProposalId) return;
    let cancelled = false;
    fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals/${initialProposalId}`)
      .then(r => r.ok ? r.json() : null)
      .then((prop: any) => {
        if (!cancelled && prop) {
          setPreloadedPOData([proposalToDraftPO(prop, initialProposalId) as DraftPO]);
          // 同步选中 proposal 对应的 eventId，让左侧事件列表高亮正确条目
          if (prop.eventId) setSelectedId(prop.eventId);
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [initialProposalId]);

  const handleApproved = useCallback((_partName: string, proposalId: string, _category: string | null, eventId: string) => {
    // 从 sessionStorage 读 POST /action 返回的真实 receipt（含正确 agentRole）
    const raw = sessionStorage.getItem('wb_pending_receipt');
    const receipt: Record<string, string> = raw ? JSON.parse(raw) : {};
    prependTimeline({
      id: `wb-approve-${proposalId}-${Date.now()}`,
      time: new Date().toISOString(),
      agentRole: receipt.agentRole || 'procurement',
      agentLabel: receipt.agentLabel || '采购助手',
      action: receipt.action || '已确认',
      trigger: receipt.trigger || `你确认了处理建议 ${proposalId}`,
      evidenceLabel: null,
      evidenceUrl: null,
      status: 'in_progress',
      source: 'system',
      eventId,
      proposalId,
    });
  }, [prependTimeline]);

  const loadEvents = useCallback(() => {
    setLoadingEvents(true);
    setEventsError(false);
    fetch(`${ONTOLOGY_API}/events?limit=30`)
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(d => {
        const items: ShortageEvent[] = d.items ?? [];
        setEvents(items);
        if (!selectedId && items.length > 0) setSelectedId(items[0].eventId);
      })
      .catch(() => setEventsError(true))
      .finally(() => setLoadingEvents(false));
  }, [selectedId]);

  useEffect(() => { loadEvents(); }, []);

  const loadChain = useCallback((eid: string) => {
    setLoadingChain(true);
    setChainError(false);
    setImpactChain(null);
    fetch(`${ONTOLOGY_API}/events/${eid}/impact-chain`)
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(setImpactChain)
      .catch(() => setChainError(true))
      .finally(() => setLoadingChain(false));
  }, []);

  const loadEventDetail = useCallback((eid: string) => {
    setEventDetail(null);
    fetch(`${ONTOLOGY_API}/events/${eid}`)
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(d => setEventDetail(d as EventDetail))
      .catch(() => {});
  }, []);

  const loadCandidates = useCallback((eid: string) => {
    setCandidates([]);
    fetch(`${ONTOLOGY_API}/events/${eid}/draft-po`)
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(d => setCandidates(Array.isArray(d.candidates) ? d.candidates : []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    loadChain(selectedId);
    loadEventDetail(selectedId);
    loadCandidates(selectedId);
  }, [selectedId]);

  const selected = events.find(e => e.eventId === selectedId);
  const isShortage = selected?.appId === 'material-shortage';
  const agentInfo = selected?.appId ? APP_AGENT_MAP[selected.appId] : null;
  const agentWorkerName = agentInfo?.worker || 'procurement-agent';
  const agentTitle = agentInfo?.label;

  return (
    <PageTransition>
      <div className="pj-msw-root">

        {/* Header */}
        <div className="pj-msw-header">
          <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
            <ArrowLeft size={13} /> 返回
          </button>
          <h1 className="pj-msw-title">{selected?.affectedEntity || selected?.title || '处置工作台'}</h1>
          <div className="pj-msw-ai-badge">
            <span className="pj-msw-ai-dot" />
            系统持续监控中
          </div>
        </div>

        {/* Body */}
        <div className="pj-msw-body">

          {/* 列1：事件列表 */}
          <div className="pj-msw-col">
            <div className="pj-msw-col-head">
              <span className="pj-msw-col-label">待处置事件</span>
              {!loadingEvents && !eventsError && (
                <span className="pj-msw-col-cnt">{events.length}</span>
              )}
            </div>
            <div className="pj-msw-event-list">
              {loadingEvents && <EventListSkeleton />}
              {eventsError && (
                <div className="pj-wb2-error-block" style={{ margin: '8px' }}>
                  <span className="pj-wb2-error-msg">加载失败</span>
                  <button type="button" className="pj-wb2-retry-btn" onClick={loadEvents}>
                    <RefreshCw size={11} /> 重试
                  </button>
                </div>
              )}
              {!loadingEvents && !eventsError && events.length === 0 && (
                <div className="pj-msw-empty">
                  <PackageOpen size={28} opacity={0.35} />
                  <span>暂无待处置事件</span>
                </div>
              )}
              {!loadingEvents && events.map(evt => {
                const urg = urgencyClass(evt);
                return (
                  <button
                    key={evt.eventId}
                    ref={evt.eventId === selectedId ? selectedItemRef : null}
                    type="button"
                    className={`pj-msw-event-item pj-msw-event-item--${urg}${evt.eventId === selectedId ? ' is-selected' : ''}`}
                    onClick={() => setSelectedId(evt.eventId)}
                  >
                    <div className="pj-msw-event-row">
                      <span className="pj-msw-event-dot" />
                      <span className="pj-msw-event-name">{evt.affectedEntity || evt.title}</span>
                      <span className="pj-msw-event-pri">{evt.priority}</span>
                    </div>
                    {evt.affectedScope && (
                      <span className="pj-msw-event-scope">{evt.affectedScope}</span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* 中间 + 右侧 grid 容器 */}
          <div className="pj-msw-content">
          {/* 列2：主内容 */}
          <div className="pj-msw-main">
            {!selectedId && (
              <div className="pj-msw-empty">
                <PackageOpen size={32} opacity={0.25} />
                <span>从左侧选择一条事件</span>
              </div>
            )}

            {selectedId && (
              <>
                {/* 面板1：事件概况 */}
                <div className="pj-msw-panel">
                  <button
                    type="button"
                    className={`pj-msw-panel-trigger${panelInfo ? ' open' : ''}`}
                    onClick={() => setPanelInfo(v => !v)}
                  >
                    <span className="pj-msw-panel-icon pj-msw-panel-icon--info"><Info size={13} /></span>
                    <span className="pj-msw-panel-label">事件概况</span>
                    {selected && <span className="pj-msw-panel-meta">{selected.affectedEntity}</span>}
                    <ChevronDown size={14} className={`pj-msw-panel-chevron${panelInfo ? ' open' : ''}`} />
                  </button>
                  {panelInfo && (
                    <div className="pj-msw-panel-body">
                      {/* 指标 + 进度条同一行 */}
                      <div className="pj-msw-ov-stats">
                        <div className="pj-msw-ov-metrics">
                          {isShortage && (<>
                          <div className="pj-msw-ov-stat">
                            <span className="pj-msw-ov-stat-val pj-msw-ov-stat-val--critical">
                              {eventDetail?.data?.shortage != null ? eventDetail.data.shortage : '—'}
                            </span>
                            <span className="pj-msw-ov-stat-label">件缺口</span>
                          </div>
                          <div className="pj-msw-ov-vsep" />
                          <div className="pj-msw-ov-stat">
                            <span className="pj-msw-ov-stat-val">
                              {eventDetail?.data?.stock != null ? eventDetail.data.stock : '—'}
                              {eventDetail?.data?.safety != null && (
                                <small className="pj-msw-ov-stat-val-suffix">/{eventDetail.data.safety}</small>
                              )}
                            </span>
                            <span className="pj-msw-ov-stat-label">件库存</span>
                          </div>
                          <div className="pj-msw-ov-vsep" />
                          </>)}
                          <div className="pj-msw-ov-stat">
                            <span className={`pj-msw-ov-stat-val pj-msw-ov-stat-val--pri pj-msw-ov-stat-val--${(selected?.priority ?? '').toLowerCase()}`}>
                              {selected?.priority ?? '—'}
                            </span>
                            <span className="pj-msw-ov-stat-label">优先级</span>
                          </div>
                          <div className="pj-msw-ov-vsep" />
                          <div className="pj-msw-ov-stat">
                            <span className="pj-msw-ov-stat-val pj-msw-ov-stat-val--sys">
                              {eventDetail?.sourceSystem ?? '—'}
                            </span>
                            <span className="pj-msw-ov-stat-label">来源</span>
                          </div>
                        </div>
                        {isShortage && eventDetail?.data?.stock != null && eventDetail?.data?.shortage != null && (() => {
                          const total = eventDetail.data.stock + eventDetail.data.shortage;
                          const pct = total > 0 ? Math.round((eventDetail.data.stock / total) * 100) : 0;
                          const tier = pct < 30 ? 'critical' : pct < 70 ? 'warn' : 'ok';
                          return (
                            <>
                              <div className="pj-msw-ov-hsep" />
                              <div className="pj-msw-ov-bar-col">
                                <div className="pj-msw-ov-bar">
                                  <div className={`pj-msw-ov-bar-fill pj-msw-ov-bar-fill--${tier}`} style={{ width: `${pct}%` }} />
                                </div>
                                <div className="pj-msw-ov-bar-foot">
                                  <span>库存 {pct}%</span>
                                  <span>缺口 {100 - pct}%</span>
                                </div>
                              </div>
                            </>
                          );
                        })()}
                      </div>
                      {/* PO 段（采购订单逾期专属，非 PO 场景无 poContext 不渲染） */}
                      {eventDetail?.poContext && (() => {
                        const po = eventDetail.poContext!;
                        const overdue = po.daysOverdue ?? 0;
                        const tier = overdue >= 5 ? 'critical' : overdue >= 3 ? 'high' : 'normal';
                        const otRate = po.supplierOnTimeRate != null
                          ? `${Math.round(po.supplierOnTimeRate * 100)}%`
                          : '—';
                        return (
                          <div className={`pj-msw-po-block pj-msw-po-block--${tier}`}>
                            <div className="pj-msw-po-head">
                              <span className="pj-msw-po-tag">采购订单</span>
                              <span className="pj-msw-po-ref">{po.poReference || po.poId}</span>
                              <span className={`pj-msw-po-overdue pj-msw-po-overdue--${tier}`}>
                                已逾 {overdue} 天
                              </span>
                              <span className="pj-msw-po-status">在途</span>
                            </div>
                            <div className="pj-msw-po-grid">
                              <div className="pj-msw-po-cell">
                                <span className="pj-msw-po-cell-label">供应商</span>
                                <span className="pj-msw-po-cell-val">{po.supplierName || '—'}</span>
                              </div>
                              <div className="pj-msw-po-cell">
                                <span className="pj-msw-po-cell-label">应到日</span>
                                <span className="pj-msw-po-cell-val">{po.expectedArrival || '—'}</span>
                              </div>
                              <div className="pj-msw-po-cell">
                                <span className="pj-msw-po-cell-label">数量</span>
                                <span className="pj-msw-po-cell-val">
                                  {po.qtyReceived ?? 0}<small>/{po.qtyOrdered ?? '—'}</small>
                                </span>
                              </div>
                              <div className="pj-msw-po-cell">
                                <span className="pj-msw-po-cell-label">履约率</span>
                                <span className="pj-msw-po-cell-val">{otRate}</span>
                              </div>
                            </div>
                            {po.supplierRiskFlag && (
                              <div className="pj-msw-po-risk">
                                <AlertTriangle size={11} />
                                <span>供应商风险：{po.supplierRiskFlag === 'lead_time_risk' ? '交期不稳定' : po.supplierRiskFlag}</span>
                              </div>
                            )}
                          </div>
                        );
                      })()}
                      {/* 影响范围 */}
                      {(eventDetail?.affectedScope || selected?.affectedScope) && (
                        <div className="pj-msw-ov-section">
                          <span className="pj-msw-ov-section-label">影响范围</span>
                          <span className="pj-msw-ov-section-text">
                            {eventDetail?.affectedScope ?? selected?.affectedScope}
                          </span>
                        </div>
                      )}
                      {/* 系统建议 */}
                      {(eventDetail?.recommendedAction || eventDetail?.actionDescription) && (
                        <div className="pj-msw-recommend">
                          <span className="pj-msw-recommend-tag">系统建议</span>
                          <span>{eventDetail.recommendedAction ?? eventDetail.actionDescription}</span>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* 面板2：根因分析（仅物料短缺场景） */}
                {isShortage && (
                <div className="pj-msw-panel">
                  <button
                    type="button"
                    className={`pj-msw-panel-trigger${panelImpact ? ' open' : ''}`}
                    onClick={() => setPanelImpact(v => !v)}
                  >
                    <span className="pj-msw-panel-icon pj-msw-panel-icon--impact"><AlertTriangle size={13} /></span>
                    <span className="pj-msw-panel-label">根因分析 · 受影响生产任务</span>
                    <span className="pj-msw-ai-tag"><Zap size={10} /> 系统分析</span>
                    <ChevronDown size={14} className={`pj-msw-panel-chevron${panelImpact ? ' open' : ''}`} />
                  </button>
                  {panelImpact && (
                    <div className="pj-msw-panel-body">
                      {loadingChain && <CascadeSkeleton />}
                      {chainError && (
                        <div className="pj-wb2-error-block">
                          <span className="pj-wb2-error-msg">影响链数据加载失败</span>
                          <button type="button" className="pj-wb2-retry-btn" onClick={() => loadChain(selectedId)}>
                            <RefreshCw size={11} /> 重试
                          </button>
                        </div>
                      )}
                      {!loadingChain && !chainError && impactChain && (
                        <ImpactCascadeChain data={impactChain} />
                      )}
                    </div>
                  )}
                </div>
                )}

                {/* 面板3：落地行动建议 */}
                <div className="pj-msw-panel">
                  <button
                    type="button"
                    className={`pj-msw-panel-trigger${panelAction ? ' open' : ''}`}
                    onClick={() => setPanelAction(v => !v)}
                  >
                    <span className="pj-msw-panel-icon pj-msw-panel-icon--action"><CheckCircle2 size={13} /></span>
                    <span className="pj-msw-panel-label">落地行动建议</span>
                    <span className="pj-msw-ai-tag"><Zap size={10} /> 系统推荐</span>
                    <ChevronDown size={14} className={`pj-msw-panel-chevron${panelAction ? ' open' : ''}`} />
                  </button>
                  {panelAction && (
                    <div className="pj-msw-panel-body">
                      {isShortage && candidates.length > 0 && (
                        <CandidatesCompareCard candidates={candidates} />
                      )}
                      <DraftPOCard eventId={selectedId} preloadedPOData={preloadedPOData} appId={selected?.appId} onApproved={handleApproved} />
                    </div>
                  )}
                </div>
              </>
            )}
          </div>

          {/* 列3：右侧面板 */}
          <div className="pj-msw-side">
            <AgentWorkPanel agentName={agentWorkerName} title={agentTitle} />

            {selected && (
              <div className="pj-msw-side-card">
                <span className="pj-msw-side-label">当前查看</span>
                <p className="pj-msw-side-entity">{selected.affectedEntity || selected.title}</p>
                {selected.affectedScope && (
                  <p className="pj-msw-side-scope">{selected.affectedScope}</p>
                )}
                {selected.businessSummary && (
                  <p className="pj-msw-side-summary">{selected.businessSummary}</p>
                )}
                {selected.affectedEntity && (
                  <>
                    <div className="pj-msw-side-divider" />
                    <button
                      type="button"
                      className="pj-msw-side-link"
                      onClick={() => navigate(`/intent/history?part=${encodeURIComponent(selected.affectedEntity)}`)}
                    >
                      <History size={13} /> 历史处置记录
                    </button>
                    <button
                      type="button"
                      className="pj-msw-side-link"
                      onClick={() => navigate(`/intent/impact?part=${encodeURIComponent(selected.affectedEntity)}&days=3`)}
                    >
                      <TrendingUp size={13} /> 影响预测
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
          </div>

        </div>
      </div>
    </PageTransition>
  );
}
