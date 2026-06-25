import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft, CheckCircle, AlertTriangle, RefreshCw, Loader2,
  Clock, Bell, Lightbulb, Link2,
} from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';

const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';

interface Metric { label: string; value: string; }
interface BoardAction { type: string; label: string; }
interface SectionField { label: string; value: string; }
interface Section {
  kind: string;
  title: string;
  body: {
    fields?: SectionField[];
    text?: string;
    confidence?: string;
    workOrderLink?: string | null;
  };
}
interface TimelineStep { step: string; action: string; at: string; }
interface EntityDetail { sections: Section[]; timeline: TimelineStep[]; }
interface Entity {
  id: string;
  title: string;
  subtitle: string;
  statusLevel: 'urgent' | 'warning' | 'expired' | 'normal' | 'renewed';
  metrics: Metric[];
  progress: number | null;
  actions: BoardAction[];
  detail?: EntityDetail;
}
interface Summary { total: number; urgent: number; expired: number; renewed: number; windowDays: number | null; }
interface Layout { mode: string; }
interface BoardData { layout: Layout; buildingCode: string; buildingName: string; summary: Summary; entities: Entity[]; }

const STATUS_META: Record<Entity['statusLevel'], { label: string; color: string; tint: string }> = {
  urgent:  { label: '紧急',   color: 'var(--color-error-red)',     tint: 'rgba(220,38,38,0.10)' },
  warning: { label: '预警',   color: 'var(--color-warning-amber)', tint: 'rgba(217,119,6,0.10)' },
  expired: { label: '已过期', color: 'var(--color-error-red)',     tint: 'rgba(220,38,38,0.10)' },
  normal:  { label: '正常',   color: 'var(--theme-text-secondary)', tint: 'var(--theme-bg-base)' },
  renewed: { label: '已续期', color: 'var(--color-signal-green)',  tint: 'rgba(0,163,131,0.10)' },
};

const STATUS_ORDER: Entity['statusLevel'][] = ['urgent', 'warning', 'expired', 'normal', 'renewed'];

export default function FacilityAccessWorkbenchPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const highlight = searchParams.get('highlight') || searchParams.get('personName') || '';

  const [data, setData]         = useState<BoardData | null>(null);
  const [loading, setLoading]   = useState(true);
  const [error, setError]       = useState(false);
  const [busyId, setBusyId]     = useState<string | null>(null);
  const [toast, setToast]       = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(false);
    fetch(`${ORCHESTRATOR_URL}/orchestrator/facility/access-board`)
      .then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then((d: BoardData) => setData(d))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const entities = useMemo(() => {
    const all = data?.entities ?? [];
    return [...all].sort((a, b) =>
      STATUS_ORDER.indexOf(a.statusLevel) - STATUS_ORDER.indexOf(b.statusLevel));
  }, [data]);

  // 默认选中：优先 highlight 命中 → 首个可处置 → 首个
  useEffect(() => {
    if (selectedId || entities.length === 0) return;
    const byHighlight = highlight
      ? entities.find(e => e.title.includes(highlight) || e.subtitle.includes(highlight))
      : undefined;
    const actionable = entities.find(e => e.actions.length > 0);
    setSelectedId((byHighlight || actionable || entities[0]).id);
  }, [entities, highlight, selectedId]);

  const selected = entities.find(e => e.id === selectedId) || null;

  const runAction = useCallback(async (entity: Entity, action: BoardAction) => {
    if (action.type === 'reject') {
      const ok = window.confirm(`确定不续期？${entity.title} 将无法进入 ${data?.buildingName ?? '该厂房'}。`);
      if (!ok) return;
    }
    setBusyId(entity.id);
    try {
      const resp = await fetch(`${ORCHESTRATOR_URL}/orchestrator/proposals/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ proposal_id: entity.id, action: action.type }),
      });
      const body = await resp.json().catch(() => ({})) as { message?: string };
      setToast(body.message || (action.type === 'approve'
        ? `已为 ${entity.title} 确认续期，等待园区系统同步`
        : `已标记 ${entity.title} 为不续期`));
      load();
    } catch {
      setToast('操作失败，请重试');
    } finally {
      setBusyId(null);
    }
  }, [load]);

  useEffect(() => {
    if (!toast) return undefined;
    const t = window.setTimeout(() => setToast(null), 4000);
    return () => window.clearTimeout(t);
  }, [toast]);

  return (
    <PageTransition>
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', background: 'var(--theme-bg-base)', color: 'var(--theme-text-primary)', overflowY: 'auto' }}>

        {/* 顶部栏 */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: 12,
          padding: '14px 24px',
          borderBottom: '1px solid var(--theme-border-light)',
          background: 'var(--bg-card)',
        }}>
          <button
            onClick={() => navigate(-1)}
            style={{
              display: 'flex', alignItems: 'center', gap: 6,
              fontSize: 13, color: 'var(--theme-text-secondary)',
              background: 'none', border: 'none', cursor: 'pointer', padding: 0,
            }}
          >
            <ArrowLeft size={15} /> 返回
          </button>
          <span style={{ color: 'var(--theme-border-base)', fontSize: 14 }}>/</span>
          <span style={{ fontSize: 14, fontWeight: 500 }}>{data?.buildingName ?? '厂房'} · 权限到期预警</span>
          <div style={{ flex: 1 }} />
          <button
            onClick={load}
            style={{
              display: 'flex', alignItems: 'center', gap: 5,
              fontSize: 12, color: 'var(--theme-text-secondary)',
              background: 'none', border: 'none', cursor: 'pointer', padding: '4px 8px',
              borderRadius: 6,
            }}
          >
            <RefreshCw size={13} /> 刷新
          </button>
        </div>

        <div style={{ padding: '24px', maxWidth: 1100, margin: '0 auto' }}>
          {error && !data ? (
            <ErrorState onRetry={load} />
          ) : loading ? (
            <LoadingSkeleton />
          ) : entities.length === 0 ? (
            <EmptyState />
          ) : (
            renderLayout(data?.layout.mode, {
              entities, selected, selectedId, onSelect: setSelectedId,
              busyId, onAction: runAction,
            })
          )}
        </div>

        {/* Toast */}
        {toast && (
          <div style={{
            position: 'fixed', top: 20, left: '50%', transform: 'translateX(-50%)',
            padding: '10px 16px', borderRadius: 8, fontSize: 13,
            background: 'var(--bg-card-heavy)', border: '1px solid var(--theme-border-base)',
            color: 'var(--theme-text-primary)',
            boxShadow: '0 4px 16px rgba(0,0,0,0.15)',
            display: 'flex', alignItems: 'center', gap: 8, zIndex: 50,
          }}>
            <CheckCircle size={14} style={{ color: 'var(--color-signal-green)' }} />
            {toast}
          </div>
        )}
      </div>
    </PageTransition>
  );
}

/* ─── 布局分发：由后端 layout.mode 驱动，映射表查表，无散落硬编码判断 ──────── */

interface LayoutProps {
  entities: Entity[];
  selected: Entity | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  busyId: string | null;
  onAction: (e: Entity, a: BoardAction) => void;
}

const LAYOUT_RENDERERS: Record<string, (p: LayoutProps) => JSX.Element> = {
  'list-detail': ListDetailLayout,
  'detail-only': DetailOnlyLayout,
};

function renderLayout(mode: string | undefined, props: LayoutProps): JSX.Element {
  const renderer = LAYOUT_RENDERERS[mode || ''] || ListDetailLayout;
  return renderer(props);
}

function ListDetailLayout({ entities, selected, selectedId, onSelect, busyId, onAction }: LayoutProps) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '300px 1fr', gap: 20, alignItems: 'start' }}>
      <div style={{
        display: 'flex', flexDirection: 'column', gap: 6,
        maxHeight: 'calc(100vh - 120px)', overflowY: 'auto',
        paddingRight: 2,
      }}>
        {entities.map(e => (
          <ListRow key={e.id} entity={e} active={e.id === selectedId} onSelect={onSelect} />
        ))}
      </div>
      {selected
        ? <div style={{ position: 'sticky', top: 24 }}><DetailPanel entity={selected} busy={busyId === selected.id} onAction={onAction} /></div>
        : <EmptyDetail />}
    </div>
  );
}

function DetailOnlyLayout({ selected, busyId, onAction }: LayoutProps) {
  return (
    <div style={{ maxWidth: 720, margin: '0 auto' }}>
      {selected
        ? <DetailPanel entity={selected} busy={busyId === selected.id} onAction={onAction} />
        : <EmptyDetail />}
    </div>
  );
}

/* ─── 列表行 ─────────────────────────────────────────── */

function ListRow({ entity, active, onSelect }: { entity: Entity; active: boolean; onSelect: (id: string) => void }) {
  const meta = STATUS_META[entity.statusLevel];
  return (
    <button
      onClick={() => onSelect(entity.id)}
      style={{
        display: 'flex', alignItems: 'center', gap: 11, width: '100%', textAlign: 'left',
        padding: '12px 14px', borderRadius: 10, cursor: 'pointer',
        background: active ? 'var(--bg-card-heavy)' : 'var(--bg-card)',
        border: '1px solid transparent',
        borderColor: active ? 'var(--color-aero-blue)' : 'transparent',
        transition: 'background 0.12s, border-color 0.12s',
      }}
    >
      <span style={{
        width: 8, height: 8, borderRadius: '50%', flexShrink: 0,
        background: meta.color,
      }} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--theme-text-primary)' }}>{entity.title}</div>
        <div style={{ fontSize: 12, color: 'var(--theme-text-secondary)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{entity.subtitle}</div>
      </div>
      <span style={{ fontSize: 11, color: meta.color, flexShrink: 0 }}>{meta.label}</span>
    </button>
  );
}

/* ─── 详情面板：sections 驱动，按 kind 查渲染表 ─────────── */

function DetailPanel({ entity, busy, onAction }: { entity: Entity; busy: boolean; onAction: (e: Entity, a: BoardAction) => void }) {
  const meta = STATUS_META[entity.statusLevel];
  const sections = entity.detail?.sections ?? [];
  const timeline = entity.detail?.timeline ?? [];

  // 扫读层：从 metrics 提取关键指标
  const remaining = entity.metrics.find(m => m.label === '剩余');
  const expireDate = entity.metrics.find(m => m.label === '到期日');
  // 部门从 cause section fields 取
  const causeFields = sections.find(s => s.kind === 'cause')?.body.fields ?? [];
  const dept = causeFields.find(f => f.label === '部门');
  const scanItems = [remaining, expireDate, dept ? { label: '部门', value: dept.value } : null].filter(Boolean) as { label: string; value: string }[];

  return (
    <div style={{
      borderRadius: 14,
      background: 'var(--bg-card)', border: '1px solid var(--theme-border-light)',
    }}>
      {/* 头部：人名 + 状态 */}
      <div style={{ padding: '22px 24px 0' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 14 }}>
          <span style={{ fontSize: 20, fontWeight: 700, letterSpacing: '0.01em' }}>{entity.title}</span>
          <span style={{
            fontSize: 12, padding: '3px 11px', borderRadius: 6, fontWeight: 500,
            color: meta.color, background: meta.tint,
          }}>
            {meta.label}
          </span>
          <span style={{ fontSize: 13, color: 'var(--theme-text-secondary)' }}>{entity.subtitle}</span>
        </div>

        {/* 扫读层：大字数值 + 弱标签 */}
        {scanItems.length > 0 && (
          <div style={{
            display: 'flex', gap: 24, paddingBottom: 16,
            borderBottom: '1px solid var(--theme-border-light)',
            marginBottom: 4,
          }}>
            {scanItems.map((it, i) => (
              <div key={i} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                <span style={{
                  fontSize: i === 0 ? 22 : 16, fontWeight: 700,
                  color: i === 0 ? meta.color : 'var(--theme-text-primary)',
                  letterSpacing: '0.01em',
                }}>{it.value}</span>
                <span style={{ fontSize: 11, color: 'var(--theme-text-secondary)' }}>{it.label}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 叙事区块（靠留白与底色区分，不画线） */}
      <div style={{ padding: '18px 24px 8px', display: 'flex', flexDirection: 'column', gap: 22 }}>
        {sections.map((s, i) => {
          const renderer = SECTION_RENDERERS[s.kind] || renderUnknownSection;
          return <div key={i}>{renderer(s)}</div>;
        })}
        {timeline.length > 0 && <TimelineBlock steps={timeline} />}
      </div>

      {/* 操作（右对齐，靠留白与详情区分，不画线） */}
      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, padding: '12px 24px 20px' }}>
        {entity.actions.length > 0 ? entity.actions.map(a => (
          <button
            key={a.type}
            disabled={busy}
            onClick={() => onAction(entity, a)}
            style={{
              display: 'flex', alignItems: 'center', gap: 6,
              fontSize: 13, padding: '8px 20px', borderRadius: 8, cursor: busy ? 'not-allowed' : 'pointer',
              opacity: busy ? 0.5 : 1, fontWeight: 500,
              ...(a.type === 'approve'
                ? { background: 'var(--color-aero-blue)', color: '#fff', border: 'none' }
                : { background: 'none', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light)' }),
            }}
          >
            {busy && a.type === 'approve' && <Loader2 size={12} style={{ animation: 'spin 1s linear infinite' }} />}
            {a.label}
          </button>
        )) : (
          <span style={{ fontSize: 12, color: 'var(--theme-text-secondary)' }}>暂无可执行动作</span>
        )}
      </div>
    </div>
  );
}

const SECTION_RENDERERS: Record<string, (s: Section) => JSX.Element> = {
  cause: renderCauseSection,
  impact: renderImpactSection,
  advice: renderAdviceSection,
};

function SectionShell({ icon, title, accent, warning, children }: { icon: React.ReactNode; title: string; accent?: boolean; warning?: boolean; children: React.ReactNode }) {
  const bg = accent ? 'rgba(0,122,204,0.06)' : warning ? 'rgba(220,38,38,0.04)' : 'transparent';
  const titleColor = accent ? 'var(--color-aero-blue)' : warning ? 'var(--color-error-red)' : 'var(--theme-text-secondary)';
  return (
    <div style={{
      borderRadius: 10, padding: (accent || warning) ? '14px 16px' : '4px 0',
      background: bg,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 10, fontSize: 12, fontWeight: 600, letterSpacing: '0.02em', color: titleColor }}>
        {icon}{title}
      </div>
      {children}
    </div>
  );
}

function renderCauseSection(s: Section) {
  const fields = s.body.fields ?? [];
  return (
    <SectionShell icon={<Clock size={13} />} title={s.title}>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '10px 24px' }}>
        {fields.map((f, i) => (
          <div key={i} style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            <span style={{ fontSize: 11, color: 'var(--theme-text-secondary)' }}>{f.label}</span>
            <span style={{ fontSize: 14, color: 'var(--theme-text-primary)', fontWeight: 500 }}>{f.value}</span>
          </div>
        ))}
      </div>
    </SectionShell>
  );
}

function renderImpactSection(s: Section) {
  const link = s.body.workOrderLink;
  return (
    <SectionShell icon={<AlertTriangle size={13} />} title={s.title} warning>
      <div style={{ fontSize: 13, color: 'var(--theme-text-primary)', lineHeight: 1.6 }}>{s.body.text}</div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 5, marginTop: 8, fontSize: 12, color: 'var(--theme-text-secondary)' }}>
        <Link2 size={12} />
        工单关联：{link ? link : '暂无（事件3 本体未建模工单实体）'}
      </div>
    </SectionShell>
  );
}

function renderAdviceSection(s: Section) {
  return (
    <SectionShell icon={<Lightbulb size={13} />} title={s.title} accent>
      <div style={{ fontSize: 14, color: 'var(--theme-text-primary)', lineHeight: 1.7 }}>
        {s.body.text}
      </div>
      {s.body.confidence && (
        <div style={{ marginTop: 8, fontSize: 11, color: 'var(--color-aero-blue)' }}>系统置信度 {s.body.confidence}</div>
      )}
    </SectionShell>
  );
}

function renderUnknownSection(s: Section) {
  return (
    <SectionShell icon={<AlertTriangle size={13} />} title={s.title}>
      <div style={{ fontSize: 13, color: 'var(--theme-text-secondary)' }}>{s.body.text ?? '—'}</div>
    </SectionShell>
  );
}

function TimelineBlock({ steps }: { steps: TimelineStep[] }) {
  return (
    <SectionShell icon={<Bell size={13} />} title="处理时间线">
      <div style={{ display: 'flex', flexDirection: 'column' }}>
        {steps.map((t, i) => {
          const diffMin = i > 0 && t.at && steps[i - 1].at
            ? Math.round((new Date(t.at).getTime() - new Date(steps[i - 1].at).getTime()) / 60000)
            : null;
          return (
            <div key={i} style={{ display: 'flex', gap: 12 }}>
              {/* 竖线 + 圆点 */}
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', width: 16, flexShrink: 0 }}>
                <div style={{ width: 8, height: 8, borderRadius: '50%', background: 'var(--color-aero-blue)', flexShrink: 0, marginTop: 3 }} />
                {i < steps.length - 1 && (
                  <div style={{ flex: 1, width: 2, background: 'var(--theme-border-light)', margin: '3px 0' }} />
                )}
              </div>
              {/* 内容 */}
              <div style={{ paddingBottom: i < steps.length - 1 ? 14 : 0, flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, fontSize: 12 }}>
                  <span style={{ color: 'var(--color-aero-blue)', fontWeight: 600, flexShrink: 0 }}>{t.step}</span>
                  <span style={{ color: 'var(--theme-text-primary)', flex: 1 }}>{t.action}</span>
                  <span style={{ color: 'var(--theme-text-secondary)', flexShrink: 0 }}>{formatAt(t.at)}</span>
                </div>
                {diffMin != null && (
                  <div style={{ fontSize: 11, color: 'var(--theme-text-secondary)', marginTop: 2, opacity: 0.7 }}>
                    距上一步 {diffMin < 60 ? `${diffMin} 分钟` : `${Math.round(diffMin / 60)} 小时`}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </SectionShell>
  );
}

function formatAt(at: string) {
  if (!at) return '';
  return at.replace('T', ' ').replace('Z', '').slice(0, 16);
}

/* ─── 占位/状态组件 ─────────────────────────────────── */

function EmptyDetail() {
  return (
    <div style={{
      borderRadius: 14, padding: '40px 16px', textAlign: 'center',
      background: 'var(--bg-card)', border: '1px solid var(--theme-border-base)',
      fontSize: 13, color: 'var(--theme-text-secondary)',
    }}>
      请选择左侧人员查看详情
    </div>
  );
}

function LoadingSkeleton() {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '300px 1fr', gap: 20 }}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {[0, 1, 2].map(i => (
          <div key={i} style={{ borderRadius: 10, height: 56, background: 'var(--bg-card)', border: '1px solid var(--theme-border-base)', animation: 'pulse 1.5s ease-in-out infinite' }} />
        ))}
      </div>
      <div style={{ borderRadius: 14, height: 280, background: 'var(--bg-card)', border: '1px solid var(--theme-border-base)', animation: 'pulse 1.5s ease-in-out infinite' }} />
    </div>
  );
}

function EmptyState() {
  return (
    <div style={{
      borderRadius: 12, padding: '40px 16px',
      display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12,
      background: 'var(--bg-card)', border: '1px solid var(--theme-border-base)',
    }}>
      <AlertTriangle size={28} style={{ color: 'var(--theme-text-secondary)' }} />
      <span style={{ fontSize: 13, color: 'var(--theme-text-secondary)' }}>暂无权限记录，请联系系统管理员导入数据</span>
    </div>
  );
}

function ErrorState({ onRetry }: { onRetry: () => void }) {
  return (
    <div style={{
      borderRadius: 12, padding: '40px 16px',
      display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12,
      background: 'var(--bg-card)', border: '1px solid var(--theme-border-base)',
    }}>
      <span style={{ fontSize: 13, color: 'var(--theme-text-secondary)' }}>数据加载失败，请检查网络后重试</span>
      <button
        onClick={onRetry}
        style={{
          display: 'flex', alignItems: 'center', gap: 5,
          fontSize: 12, padding: '5px 12px', borderRadius: 6, cursor: 'pointer',
          color: 'var(--color-aero-blue)', border: '1px solid var(--color-aero-blue)', background: 'none',
        }}
      >
        <RefreshCw size={12} /> 重试
      </button>
    </div>
  );
}
