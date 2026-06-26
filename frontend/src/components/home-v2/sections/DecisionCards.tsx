import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { createPortal } from 'react-dom';
import { Lightbulb, AlertTriangle, CheckCircle, XCircle, Eye } from 'lucide-react';
import type { DecisionItemVM, CompatibilityCheck } from '@/hooks/useDecisionItems';

interface DecisionCardsProps {
  loading: boolean;
  errorMessage?: string;
  items: DecisionItemVM[];
  totalCount: number;
  emptyStateText: string | null;
  onRetry: () => void;
  onAction: (itemId: string, action: 'confirm' | 'delegate' | 'review') => void;
  onViewDetail: (itemId: string) => void;
  submittingId: string | null;
  onEngineerDecision?: (item: DecisionItemVM, decision: 'approve' | 'reject', rationale: string, rejectionCode?: string) => Promise<void>;
  onProcessRevisionDecision?: (item: DecisionItemVM, decision: 'approve' | 'reject', rationale: string) => Promise<void>;
  currentRole?: string;
}

const ENGINEER_REJECT_REASONS = [
  { code: 'compatibility_insufficient', label: '兼容性不足（电气/机械/工艺）' },
  { code: 'process_risk',               label: '工艺风险高，需重新评估' },
  { code: 'cost_exceeds_budget',        label: '替代件成本超预算' },
  { code: 'supplier_quality',           label: '替代件供应商质量风险' },
  { code: 'other',                      label: '其他原因（请填写说明）' },
];

function isEngineerSubstitutionCard(item: DecisionItemVM): boolean {
  return item.agentRole === 'engineer' && item.proposalCategory === 'substitution_request' && !!item.proposalId;
}

function isProcessRevisionCard(item: DecisionItemVM): boolean {
  return item.agentRole === 'engineer' && item.proposalCategory === 'process_revision' && !!item.proposalId;
}

function CompatDot({ label, check }: { label: string; check: CompatibilityCheck }) {
  const symbol = check.status === 'ok' ? '✓' : check.status === 'warning' ? '⚠' : '✗';
  return (
    <span className={`pj-hv3-card-compat-dot pj-hv3-card-compat-dot--${check.status}`} title={check.note}>
      {label} {symbol}
    </span>
  );
}

function urgencyDotClass(level: DecisionItemVM['urgency']['level']) {
  if (level === 'critical') return 'pj-hv3-card-dot--critical';
  if (level === 'high') return 'pj-hv3-card-dot--high';
  if (level === 'medium') return 'pj-hv3-card-dot--medium';
  return 'pj-hv3-card-dot--low';
}

function urgencyLabel(level: DecisionItemVM['urgency']['level']) {
  if (level === 'critical') return '今日必拍';
  if (level === 'high') return '本周关注';
  if (level === 'medium') return '持续监控';
  return '待处理';
}

// 决策卡 → 深度分析问题构造：带真实实体让 LLM 调对应工具产富块
function buildDeepQuery(item: DecisionItemVM): string {
  const cat = item.proposalCategory;

  // 替代件审批 → 查替代件本身
  if (cat === 'substitution_request' && item.compatibilityHint?.to_part) {
    return `${item.compatibilityHint.to_part} 这件物料的库存水位、供应商表现和最近事件怎么样？`;
  }

  // 工艺规程升级 → 查 pattern 适用范围
  if (cat === 'process_revision') {
    if (item.applicableRouteHint) {
      return `${item.applicableRouteHint} 工艺路线最近有哪些异常工单？这条经验是否适合固化？`;
    }
    return `${item.summary} —— 这条工艺规程升级建议涉及哪些历史工单和物料？`;
  }

  // PO 逾期 → 查 PO 涉及的供应商和物料
  if (cat === 'po_expedite' && item.poReference) {
    const segs: string[] = [];
    if (item.poPartName) segs.push(item.poPartName);
    if (item.poSupplierName) segs.push(`供应商 ${item.poSupplierName}`);
    const tail = segs.length ? `${segs.join(' / ')} 历史履约情况如何，有没有备选方案？` : '历史履约和备选方案如何？';
    return `${item.poReference} 这张采购单逾期了，${tail}`;
  }

  // PO 逾期风险预测(雷达) → 查供应商履约和该料的备选/缓冲
  // proposalCategory 取自 recommendation.path,预测卡是 po_confirm_shipment
  if (cat === 'po_confirm_shipment' && item.poReference) {
    const sup = item.poSupplierName ? `供应商 ${item.poSupplierName}` : '这家供应商';
    return `${item.poReference} 还没逾期但有到货风险，${sup}最近的发货和履约情况如何？该料有没有备选或安全库存可缓冲？`;
  }

  // 901 厂房权限到期 → 查该人员的权限明细和续期影响
  // proposalCategory 取自 recommendation.path = permission_renew
  if (cat === 'permission_renew' && item.permissionPersonName) {
    const building = item.permissionBuildingCode || '901';
    return `${item.permissionPersonName} 在 ${building} 厂房的通行权限状态怎么样？还剩多少天，续期流程是什么，不续期会有什么影响？`;
  }

  // 通用：拿主物料深问（缺料 / 停产警示 / 完整性等）
  if (item.partName) {
    return `${item.partName} 这件物料的库存水位、供应商履约率和最近事件怎么样？`;
  }

  // 兜底
  return `请深入分析这个事项：${item.summary}`;
}

function CardSkeleton() {
  return (
    <div className="pj-hv3-decision-card pj-hv3-decision-card--skeleton" aria-hidden="true">
      <div className="pj-hv3-skeleton" style={{ width: '80%', height: 16, borderRadius: 4 }} />
      <div className="pj-hv3-skeleton" style={{ width: '60%', height: 14, borderRadius: 4, marginTop: 8 }} />
      <div className="pj-hv3-skeleton" style={{ width: 80, height: 32, borderRadius: 8, marginTop: 20 }} />
    </div>
  );
}

function DecisionCard({
  item,
  onAction,
  onViewDetail,
  isSubmitting,
  onEngineerDecision,
  onProcessRevisionDecision,
  currentRole,
}: {
  item: DecisionItemVM;
  onAction: (itemId: string, action: 'confirm' | 'delegate' | 'review') => void;
  onViewDetail: (itemId: string) => void;
  isSubmitting: boolean;
  onEngineerDecision?: (item: DecisionItemVM, decision: 'approve' | 'reject', rationale: string, rejectionCode?: string) => Promise<void>;
  onProcessRevisionDecision?: (item: DecisionItemVM, decision: 'approve' | 'reject', rationale: string) => Promise<void>;
  currentRole?: string;
}) {
  const navigate = useNavigate();
  const isEngineerCard = isEngineerSubstitutionCard(item) && !!onEngineerDecision;
  const isProcessCard = isProcessRevisionCard(item) && !!onProcessRevisionDecision;
  const isCrossRole = !!(currentRole && item.agentRole && item.agentRole !== currentRole && item.agentRole !== 'system');
  const showAgentLabel = isCrossRole; // 自己角色的卡不显示 agentLabel（噪声），跨角色保留
  const [rejectModalOpen, setRejectModalOpen] = useState(false);
  const [rejectCode, setRejectCode] = useState<string>('compatibility_insufficient');
  const [rejectText, setRejectText] = useState('');
  const [processRejectModalOpen, setProcessRejectModalOpen] = useState(false);
  const [processRejectText, setProcessRejectText] = useState('');

  const handleApprove = async () => {
    if (!onEngineerDecision) return;
    await onEngineerDecision(item, 'approve', '兼容性分析通过，批准启用替代件');
  };

  const submitReject = async () => {
    if (!onEngineerDecision) return;
    const codeLabel = ENGINEER_REJECT_REASONS.find(r => r.code === rejectCode)?.label ?? '';
    const text = rejectText.trim();
    let rationale: string;
    if (rejectCode === 'other') {
      if (!text) { window.alert('请填写其他原因说明'); return; }
      rationale = text;
    } else {
      rationale = text ? `${codeLabel}（${text}）` : codeLabel;
    }
    await onEngineerDecision(item, 'reject', rationale, rejectCode);
    setRejectModalOpen(false);
    setRejectCode('compatibility_insufficient');
    setRejectText('');
  };

  const handleProcessRevisionApprove = async () => {
    if (!onProcessRevisionDecision) return;
    await onProcessRevisionDecision(item, 'approve', '同意将该经验固化进规程');
  };

  const handleProcessRevisionReject = () => {
    setProcessRejectModalOpen(true);
  };

  const submitProcessRevisionReject = async () => {
    if (!onProcessRevisionDecision) return;
    const reason = processRejectText.trim();
    if (!reason) {
      window.alert('请简述该经验为何不适合规程化');
      return;
    }
    await onProcessRevisionDecision(item, 'reject', reason);
    setProcessRejectModalOpen(false);
    setProcessRejectText('');
  };

  return (
    <article className={`pj-hv3-decision-card urgency-${item.urgency.level}${item.recommendation?.rejected ? ' pj-hv3-decision-card--rejected' : ''}`}>
      <div className="pj-hv3-card-agent-row">
        {showAgentLabel ? (
          <span className="pj-hv3-card-agent">{item.agentLabel}</span>
        ) : null}
        <span className="pj-hv3-card-urgency">
          <span className={`pj-hv3-card-dot ${urgencyDotClass(item.urgency.level)}`} aria-hidden="true" />
          {urgencyLabel(item.urgency.level)}
        </span>
        {item.attentionSignal && item.attentionSignal.days >= 2 ? (
          <span
            className="pj-hv3-card-attention"
            title={`你近 ${item.attentionSignal.days} 天在意图区共问询这件物料 ${item.attentionSignal.queryCount} 次${item.attentionSignal.lastAskedAt ? `（最近 ${item.attentionSignal.lastAskedAt.slice(0, 10)}）` : ''}`}
          >
            <Eye size={11} aria-hidden="true" />
            你近 {item.attentionSignal.days} 天关注
          </span>
        ) : null}
      </div>

      {item.recommendation?.rejected && (
        <div className="pj-hv3-card-rejected-banner">
          <AlertTriangle size={12} />
          工艺员驳回：{item.recommendation.rejection_reason || '需重新决策'}
        </div>
      )}

      <p className="pj-hv3-card-summary">{item.summary}</p>

      {(() => {
        // 关键数据段：每个事实只在这里出现一次（天数/履约率/数量等不再散落到 summary/urgency/reason）
        // 始终渲染，空时显示 "-" 占位，保证卡间该段固定行高、段落对齐
        const metas: string[] = [];
        if (item.poDaysOverdue && item.poDaysOverdue > 0) metas.push(`已逾 ${item.poDaysOverdue} 天`);
        if (item.riskyPartsCount && item.riskyPartsCount > 0) metas.push(`${item.riskyPartsCount} 件物料未达交付量`);
        if (item.affectedOrdersCount && item.affectedOrdersCount > 0) metas.push(`影响 ${item.affectedOrdersCount} 张工单`);
        if (item.earliestDueDate) metas.push(`最早交期 ${item.earliestDueDate}`);
        if (item.patternTotalSamples && item.patternTotalSamples > 0) metas.push(`${item.patternTotalSamples} 次提案 / 主因 ${item.patternPrimaryCode}`);
        if (item.applicableRouteHint) metas.push(`适用 ${item.applicableRouteHint}`);
        if (item.poSupplierName && typeof item.poSupplierOnTimePct === 'number') metas.push(`${item.poSupplierName} 履约率 ${item.poSupplierOnTimePct}%`);
        if (item.poPartName && item.poQtyOrdered) metas.push(`${item.poPartName} × ${item.poQtyOrdered} 件`);
        // 预测卡(雷达):临近天数 + 长周期料标记(诚实字段,不写延误天数)
        if (typeof item.poDaysUntilDue === 'number' && item.poDaysUntilDue >= 0) metas.push(`还有 ${item.poDaysUntilDue} 天到货`);
        if (item.poLongLead && item.poLeadTimeDays) metas.push(`计划交期 ${item.poLeadTimeDays} 天、缺了补不回来`);
        // 901 厂房权限到期:剩余天数 + 监督员(车间主任视角)
        if (typeof item.permissionRemainingDays === 'number' && item.permissionRemainingDays >= 0) metas.push(`权限剩 ${item.permissionRemainingDays} 天到期`);
        if (item.permissionExpireDate) metas.push(`到期日 ${item.permissionExpireDate}`);
        if (item.permissionSupervisorName) metas.push(`监督员 ${item.permissionSupervisorName}`);
        // 后端描述符注册表命中即下发 metaChips,优先消费;否则用上面前端兜底逻辑。[[card_scenarios]]
        const chips = item.metaChips ?? metas;
        return (
          <div className="pj-hv3-card-impact-meta">
            {chips.length > 0 ? chips.map((m, i) => <span key={i}>{m}</span>) : <span className="pj-hv3-card-meta-empty">-</span>}
          </div>
        );
      })()}

      {item.compatibilityHint || item.rejectionRateHint ? (
        <div className="pj-hv3-card-engineer-hint">
          {item.compatibilityHint ? (
            <div className="pj-hv3-card-compat-row">
              <span className="pj-hv3-card-compat-target">→ {item.compatibilityHint.to_part}</span>
              <CompatDot label="电气" check={item.compatibilityHint.electrical} />
              <CompatDot label="机械" check={item.compatibilityHint.mechanical} />
              <CompatDot label="工艺" check={item.compatibilityHint.process} />
              {typeof item.compatibilityHint.cost_diff_pct === 'number' ? (
                <span className={`pj-hv3-card-cost-badge${item.compatibilityHint.cost_diff_pct > 0 ? ' pj-hv3-card-cost-badge--up' : ''}`}>
                  成本 {item.compatibilityHint.cost_diff_pct > 0 ? '+' : ''}{item.compatibilityHint.cost_diff_pct}%
                </span>
              ) : null}
            </div>
          ) : null}
          {item.rejectionRateHint && item.rejectionRateHint.total > 0 ? (
            <div className={`pj-hv3-card-rejection-rate${item.rejectionRateHint.percent >= 30 ? ' pj-hv3-card-rejection-rate--warn' : ''}`}>
              历史 {item.rejectionRateHint.percent}% 驳回率（{item.rejectionRateHint.rejected}/{item.rejectionRateHint.total}）
            </div>
          ) : null}
        </div>
      ) : null}

      {item.recommendation && (
        <div className="pj-hv3-card-rec">
          <Lightbulb size={12} aria-hidden="true" />
          <span className="pj-hv3-card-rec-label">系统建议：{item.recommendation.path_label}</span>
          <span className={`pj-hv3-card-rec-conf pj-hv3-card-rec-conf--${item.recommendation.confidence === '高' ? 'high' : 'mid'}`}>
            置信度{item.recommendation.confidence}
          </span>
          <span className="pj-hv3-card-rec-reason">{item.recommendation.reason}</span>
        </div>
      )}

      <div className="pj-hv3-card-actions">
        {isEngineerCard ? (
          <>
            <button
              type="button"
              className="pj-hv3-card-primary-btn"
              disabled={isSubmitting}
              onClick={handleApprove}
              title="批准并启用替代件"
            >
              <CheckCircle size={12} /> {isSubmitting ? '提交中…' : '批准启用'}
            </button>
            <button
              type="button"
              className="pj-hv3-card-reject-btn"
              disabled={isSubmitting}
              onClick={() => setRejectModalOpen(true)}
            >
              <XCircle size={12} /> 驳回
            </button>
          </>
        ) : isProcessCard ? (
          <>
            <button
              type="button"
              className="pj-hv3-card-primary-btn"
              disabled={isSubmitting}
              onClick={handleProcessRevisionApprove}
              title="将该经验固化进工艺规程 v2"
            >
              <CheckCircle size={12} /> {isSubmitting ? '提交中…' : '固化规程'}
            </button>
            <button
              type="button"
              className="pj-hv3-card-reject-btn"
              disabled={isSubmitting}
              onClick={handleProcessRevisionReject}
              title="本期不固化进规程,记录原因供下一轮归纳参考"
            >
              <XCircle size={12} /> 暂不固化
            </button>
          </>
        ) : (
          <button
            type="button"
            className="pj-hv3-card-primary-btn"
            disabled={isSubmitting}
            onClick={() => onAction(item.id, item.primaryAction.type)}
          >
            {isSubmitting ? '提交中…' : (item.recommendation ? item.recommendation.path_label : item.primaryAction.label)}
          </button>
        )}
        {item.hasDetail ? (
          <button
            type="button"
            className="pj-hv3-card-detail-link"
            onClick={() => onViewDetail(item.id)}
          >
            查看详情
          </button>
        ) : null}
        <button
          type="button"
          className="pj-hv3-card-deep-link"
          onClick={() => navigate(`/intent/answer?q=${encodeURIComponent(item.deepQuery ?? buildDeepQuery(item))}`)}
          title="基于该决策上下文深入查证业务数据"
        >
          深度分析
        </button>
      </div>

      {rejectModalOpen ? createPortal(
        <div className="pj-hv3-card-modal-mask" onClick={() => setRejectModalOpen(false)}>
          <div className="pj-hv3-card-modal" onClick={e => e.stopPropagation()}>
            <h3 className="pj-hv3-card-modal-title">驳回原因</h3>
            <p className="pj-hv3-card-modal-prompt">请告诉系统为什么驳回，将推回采购员重新决策：</p>
            <ul className="pj-hv3-card-modal-options">
              {ENGINEER_REJECT_REASONS.map(r => (
                <li key={r.code}>
                  <label className={`pj-hv3-card-modal-option${rejectCode === r.code ? ' selected' : ''}`}>
                    <input
                      type="radio"
                      name={`reject-${item.id}`}
                      value={r.code}
                      checked={rejectCode === r.code}
                      onChange={() => setRejectCode(r.code)}
                    />
                    <span>{r.label}</span>
                  </label>
                </li>
              ))}
            </ul>
            <textarea
              className="pj-hv3-card-modal-text"
              placeholder={rejectCode === 'other' ? '请填写其他原因（必填）' : '可补充说明（可选）'}
              value={rejectText}
              onChange={e => setRejectText(e.target.value)}
              rows={3}
            />
            <div className="pj-hv3-card-modal-actions">
              <button type="button" className="pj-hv3-card-modal-cancel" onClick={() => setRejectModalOpen(false)}>取消</button>
              <button type="button" className="pj-hv3-card-modal-confirm" onClick={submitReject} disabled={isSubmitting}>提交驳回</button>
            </div>
          </div>
        </div>,
        document.body
      ) : null}

      {processRejectModalOpen ? createPortal(
        <div className="pj-hv3-card-modal-mask" onClick={() => setProcessRejectModalOpen(false)}>
          <div className="pj-hv3-card-modal" onClick={e => e.stopPropagation()}>
            <h3 className="pj-hv3-card-modal-title">本期不固化的原因</h3>
            <p className="pj-hv3-card-modal-prompt">请告诉系统为什么这条经验不适合现在固化进规程，下一轮归纳会参考你的判断：</p>
            <textarea
              className="pj-hv3-card-modal-text"
              placeholder="例：客户特殊要求 / 仅为个案 / 等下批次再观察"
              value={processRejectText}
              onChange={e => setProcessRejectText(e.target.value)}
              rows={4}
              autoFocus
            />
            <div className="pj-hv3-card-modal-actions">
              <button type="button" className="pj-hv3-card-modal-cancel" onClick={() => setProcessRejectModalOpen(false)}>取消</button>
              <button type="button" className="pj-hv3-card-modal-confirm" onClick={submitProcessRevisionReject} disabled={isSubmitting}>提交</button>
            </div>
          </div>
        </div>,
        document.body
      ) : null}
    </article>
  );
}

function useFirstRowCount(gridRef: React.RefObject<HTMLDivElement | null>, itemCount: number) {
  const [firstRowCount, setFirstRowCount] = useState(itemCount);

  useEffect(() => {
    const grid = gridRef.current;
    if (!grid) return;

    const calc = () => {
      // 读真实 grid 列数(对齐 CSS 媒体查询定的 4/5/6 列规则)
      const cs = window.getComputedStyle(grid);
      const cols = cs.gridTemplateColumns.split(/\s+/).filter(Boolean).length;
      if (cols > 0) {
        setFirstRowCount(cols);
      }
    };

    const ro = new ResizeObserver(calc);
    ro.observe(grid);
    calc();
    return () => ro.disconnect();
  }, [gridRef, itemCount]);

  return firstRowCount;
}

export default function DecisionCards({
  loading,
  errorMessage,
  items,
  totalCount,
  emptyStateText,
  onRetry,
  onAction,
  onViewDetail,
  submittingId,
  onEngineerDecision,
  onProcessRevisionDecision,
  currentRole,
}: DecisionCardsProps) {
  const [expanded, setExpanded] = useState(false);
  const allGridRef = useRef<HTMLDivElement>(null);
  const firstRowCount = useFirstRowCount(allGridRef, items.length);

  if (loading) {
    return (
      <div className="pj-hv3-decision-grid">
        <CardSkeleton />
        <CardSkeleton />
        <CardSkeleton />
      </div>
    );
  }

  if (errorMessage) {
    return (
      <div className="pj-hv3-state-panel" role="status">
        <p className="pj-hv3-state-text">决策事项暂时不可用：{errorMessage}</p>
        <button type="button" className="pj-hv3-state-retry" onClick={onRetry}>重新加载</button>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="pj-hv3-state-panel" role="status">
        <p className="pj-hv3-state-text">{emptyStateText || '今天没有需要你拍板的事项，系统运转正常'}</p>
      </div>
    );
  }

  const hiddenCount = items.length - firstRowCount;
  const visibleItems = expanded ? items : items.slice(0, firstRowCount);

  return (
    <div className="pj-hv3-decision-cards-wrap">
      <div ref={allGridRef} className="pj-hv3-decision-grid">
        {visibleItems.map((item) => (
          <DecisionCard
            key={item.id}
            item={item}
            onAction={onAction}
            onViewDetail={onViewDetail}
            isSubmitting={submittingId === item.id}
            onEngineerDecision={onEngineerDecision}
            onProcessRevisionDecision={onProcessRevisionDecision}
            currentRole={currentRole}
          />
        ))}
      </div>

      {!expanded && hiddenCount > 0 && (
        <button
          type="button"
          className="pj-hv3-decision-expand-btn"
          onClick={() => setExpanded(true)}
        >
          查看全部 {totalCount} 项待决策
        </button>
      )}
      {expanded && hiddenCount > 0 && (
        <button
          type="button"
          className="pj-hv3-decision-expand-btn pj-hv3-decision-expand-btn--collapse"
          onClick={() => setExpanded(false)}
        >
          收起,只看前 {firstRowCount} 项
        </button>
      )}
    </div>
  );
}
