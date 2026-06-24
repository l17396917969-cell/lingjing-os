import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Clock, CheckCircle, AlertTriangle, RefreshCw, Search, Loader2 } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';

const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || '';

interface Metric { label: string; value: string; }
interface BoardAction { type: string; label: string; }
interface Entity {
  id: string;
  title: string;
  subtitle: string;
  statusLevel: 'urgent' | 'warning' | 'expired' | 'normal' | 'renewed';
  metrics: Metric[];
  progress: number | null;
  actions: BoardAction[];
}
interface Summary { total: number; urgent: number; expired: number; renewed: number; windowDays: number | null; }
interface BoardData { summary: Summary; entities: Entity[]; }

// statusLevel → 视觉 token（颜色只走 var()，业务含义由后端给的 level 字符串决定）
const STATUS_META: Record<Entity['statusLevel'], { label: string; color: string }> = {
  urgent:  { label: '紧急',   color: 'var(--color-error-red)' },
  warning: { label: '预警',   color: 'var(--color-warning-amber)' },
  expired: { label: '已过期', color: 'var(--color-error-red)' },
  normal:  { label: '正常',   color: 'var(--color-text-tertiary)' },
  renewed: { label: '已续期', color: 'var(--success-base)' },
};

// 渲染分层：大卡（需关注）/ 紧凑行（正常）/ 紧凑行（已处理）。只看 statusLevel，不认业务。
const PRIORITY_LEVELS = new Set(['urgent', 'warning', 'expired']);

const FILTERS = [
  { key: 'all', label: '全部' },
  { key: 'pending', label: '待处理' },
  { key: 'priority', label: '预警/过期' },
  { key: 'renewed', label: '已续期' },
  { key: 'normal', label: '正常' },
] as const;
type FilterKey = (typeof FILTERS)[number]['key'];

export default function FacilityAccessWorkbenchPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const highlight = searchParams.get('highlight') || searchParams.get('personName') || '';

  const [data, setData] = useState<BoardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<FilterKey>('all');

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

  const runAction = useCallback(async (entity: Entity, action: BoardAction) => {
    if (action.type === 'reject') {
      const ok = window.confirm(`确定不续期？${entity.title} 将无法进入 901 厂房。`);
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

  const filtered = useMemo(() => {
    const all = data?.entities ?? [];
    const q = query.trim().toLowerCase();
    return all.filter(e => {
      if (q && !e.title.toLowerCase().includes(q) && !e.subtitle.toLowerCase().includes(q)) return false;
      if (filter === 'all') return true;
      if (filter === 'pending') return e.actions.length > 0;
      if (filter === 'priority') return PRIORITY_LEVELS.has(e.statusLevel);
      if (filter === 'renewed') return e.statusLevel === 'renewed';
      if (filter === 'normal') return e.statusLevel === 'normal';
      return true;
    });
  }, [data, query, filter]);

  const priority = filtered.filter(e => PRIORITY_LEVELS.has(e.statusLevel));
  const normal = filtered.filter(e => e.statusLevel === 'normal');
  const renewed = filtered.filter(e => e.statusLevel === 'renewed');

  return (
    <PageTransition>
      <div className="min-h-screen" style={{ background: 'var(--color-bg-base)' }}>
        {/* 顶部栏 */}
        <div className="flex items-center gap-3 px-6 py-4 border-b" style={{ borderColor: 'var(--color-border-subtle)' }}>
          <button onClick={() => navigate(-1)} className="flex items-center gap-1.5 text-sm" style={{ color: 'var(--color-text-secondary)' }}>
            <ArrowLeft size={16} /> 返回
          </button>
          <span style={{ color: 'var(--color-border-subtle)' }}>/</span>
          <span className="text-sm font-medium" style={{ color: 'var(--color-text-primary)' }}>901 厂房 · 权限到期预警</span>
        </div>

        <div className="p-6 max-w-4xl mx-auto">
          {error && !data ? (
            <div className="rounded-xl p-8 flex flex-col items-center gap-3" style={{ background: 'var(--color-bg-card)', border: '1px solid var(--color-border-subtle)' }}>
              <span className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>数据加载失败，请检查网络后重试</span>
              <button onClick={load} className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg" style={{ color: 'var(--color-accent)', border: '1px solid var(--color-accent)' }}>
                <RefreshCw size={13} /> 重试
              </button>
            </div>
          ) : (
            <>
              {/* 统计栏 */}
              <div className="grid grid-cols-4 gap-3 mb-6">
                <StatCard label="在册人员" value={loading ? '—' : `${data?.summary.total ?? 0} 人`} />
                <StatCard label="即将到期" value={loading ? '—' : `${data?.summary.urgent ?? 0} 人`} accent="var(--color-warning-amber)" icon={<AlertTriangle size={14} />} />
                <StatCard label="已过期" value={loading ? '—' : `${data?.summary.expired ?? 0} 人`} accent="var(--color-error-red)" />
                <StatCard label="预警窗口" value={loading ? '—' : `${data?.summary.windowDays ?? '—'} 天`} />
              </div>

              {loading ? (
                <div className="space-y-3">
                  {[0, 1].map(i => <div key={i} className="rounded-xl h-32 animate-pulse" style={{ background: 'var(--color-bg-card)' }} />)}
                </div>
              ) : (data?.entities.length ?? 0) === 0 ? (
                <EmptyState />
              ) : (
                <>
                  {/* 即将到期 / 已过期：大卡 */}
                  <Section title={`需关注（${priority.length} 人）`}>
                    {priority.length === 0 ? (
                      <div className="rounded-xl px-4 py-6 text-sm text-center" style={{ background: 'var(--color-bg-card)', color: 'var(--color-text-secondary)', border: '1px solid var(--color-border-subtle)' }}>
                        <CheckCircle size={16} className="inline mr-1.5" style={{ color: 'var(--success-base)', verticalAlign: 'text-bottom' }} />
                        未来 {data?.summary.windowDays ?? 7} 天内无到期人员
                      </div>
                    ) : (
                      <div className="space-y-3">
                        {priority.map(e => (
                          <BigCard key={e.id} entity={e} busy={busyId === e.id} highlight={highlight} onAction={runAction} />
                        ))}
                      </div>
                    )}
                  </Section>

                  {/* 正常：紧凑行 */}
                  {normal.length > 0 && (
                    <Section title={`正常（${normal.length} 人）`}>
                      <div className="rounded-xl overflow-hidden" style={{ border: '1px solid var(--color-border-subtle)' }}>
                        {normal.map(e => <CompactRow key={e.id} entity={e} />)}
                      </div>
                    </Section>
                  )}

                  {/* 已续期：紧凑行 */}
                  {renewed.length > 0 && (
                    <Section title={`已处理（${renewed.length} 人）`}>
                      <div className="rounded-xl overflow-hidden" style={{ border: '1px solid var(--color-border-subtle)' }}>
                        {renewed.map(e => <CompactRow key={e.id} entity={e} />)}
                      </div>
                    </Section>
                  )}
                </>
              )}

              {/* 搜索 / 筛选 */}
              {!loading && (data?.entities.length ?? 0) > 0 && (
                <div className="flex items-center gap-3 mt-6 px-4 py-3 rounded-xl" style={{ background: 'var(--color-bg-card)', border: '1px solid var(--color-border-subtle)' }}>
                  <Search size={15} style={{ color: 'var(--color-text-tertiary)' }} />
                  <input
                    value={query}
                    onChange={e => setQuery(e.target.value)}
                    placeholder="姓名 / 工号..."
                    className="flex-1 bg-transparent text-sm outline-none"
                    style={{ color: 'var(--color-text-primary)' }}
                  />
                  <select
                    value={filter}
                    onChange={e => setFilter(e.target.value as FilterKey)}
                    className="text-sm bg-transparent outline-none cursor-pointer"
                    style={{ color: 'var(--color-text-secondary)' }}
                  >
                    {FILTERS.map(f => <option key={f.key} value={f.key} style={{ background: 'var(--color-bg-card)' }}>{f.label}</option>)}
                  </select>
                </div>
              )}
            </>
          )}
        </div>

        {/* 顶部反馈 */}
        {toast && (
          <div className="fixed top-5 left-1/2 -translate-x-1/2 px-4 py-2.5 rounded-lg text-sm shadow-lg z-50 flex items-center gap-2"
               style={{ background: 'var(--color-bg-card)', border: '1px solid var(--color-border-subtle)', color: 'var(--color-text-primary)' }}>
            <CheckCircle size={15} style={{ color: 'var(--success-base)' }} /> {toast}
          </div>
        )}
      </div>
    </PageTransition>
  );
}

function StatCard({ label, value, accent, icon }: { label: string; value: string; accent?: string; icon?: React.ReactNode }) {
  return (
    <div className="rounded-xl px-4 py-3" style={{ background: 'var(--color-bg-card)', border: '1px solid var(--color-border-subtle)' }}>
      <div className="text-xs mb-1 flex items-center gap-1" style={{ color: 'var(--color-text-tertiary)' }}>{label}{icon && <span style={{ color: accent }}>{icon}</span>}</div>
      <div className="text-xl font-semibold" style={{ color: accent || 'var(--color-text-primary)' }}>{value}</div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-6">
      <div className="text-sm font-medium mb-2.5" style={{ color: 'var(--color-text-secondary)' }}>{title}</div>
      {children}
    </div>
  );
}

function BigCard({ entity, busy, highlight, onAction }: { entity: Entity; busy: boolean; highlight: string; onAction: (e: Entity, a: BoardAction) => void }) {
  const meta = STATUS_META[entity.statusLevel];
  const isHighlight = highlight && (entity.title.includes(highlight) || entity.subtitle.includes(highlight));
  return (
    <div className="rounded-xl p-4" style={{
      background: 'var(--color-bg-card)',
      borderLeft: `3px solid ${meta.color}`,
      border: '1px solid var(--color-border-subtle)',
      borderLeftWidth: 3,
      borderLeftColor: meta.color,
      boxShadow: isHighlight ? `0 0 0 2px ${meta.color}` : undefined,
    }}>
      <div className="flex items-start justify-between mb-3">
        <div>
          <span className="text-base font-semibold mr-2" style={{ color: 'var(--color-text-primary)' }}>{entity.title}</span>
          <span className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>{entity.subtitle}</span>
        </div>
        <span className="text-xs px-2 py-0.5 rounded-full" style={{ color: meta.color, background: `color-mix(in srgb, ${meta.color} 12%, transparent)` }}>{meta.label}</span>
      </div>

      {entity.progress != null && (
        <div className="flex items-center gap-2 mb-3">
          <Clock size={13} style={{ color: meta.color }} />
          <div className="flex-1 h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--color-bg-base)' }}>
            <div className="h-full rounded-full" style={{ width: `${entity.progress}%`, background: meta.color }} />
          </div>
          <span className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>{entity.progress}% 已过</span>
        </div>
      )}

      <div className="flex flex-wrap gap-x-5 gap-y-1 mb-3">
        {entity.metrics.map((m, i) => (
          <span key={i} className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>
            {m.label}：<span style={{ color: 'var(--color-text-primary)' }}>{m.value}</span>
          </span>
        ))}
      </div>

      <div className="flex items-center gap-2">
        {entity.actions.length > 0 ? entity.actions.map(a => (
          <button
            key={a.type}
            disabled={busy}
            onClick={() => onAction(entity, a)}
            className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg disabled:opacity-50"
            style={a.type === 'approve'
              ? { background: 'var(--color-accent)', color: '#fff' }
              : { color: 'var(--color-text-secondary)', border: '1px solid var(--color-border-subtle)' }}
          >
            {busy && a.type === 'approve' ? <Loader2 size={13} className="animate-spin" /> : null}
            {a.label}
          </button>
        )) : (
          <span className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>暂无可执行动作</span>
        )}
      </div>
    </div>
  );
}

function CompactRow({ entity }: { entity: Entity }) {
  const meta = STATUS_META[entity.statusLevel];
  const tail = entity.metrics.map(m => m.value).join(' · ');
  return (
    <div className="flex items-center justify-between px-4 py-2.5 text-sm" style={{ borderBottom: '1px solid var(--color-border-subtle)', background: 'var(--color-bg-card)' }}>
      <div className="flex items-center gap-2">
        <span style={{ color: 'var(--color-text-primary)' }}>{entity.title}</span>
        <span className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>{entity.subtitle} · {tail}</span>
      </div>
      <span className="flex items-center gap-1 text-xs" style={{ color: meta.color }}>
        <CheckCircle size={12} /> {meta.label}
      </span>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="rounded-xl p-10 flex flex-col items-center gap-3" style={{ background: 'var(--color-bg-card)', border: '1px solid var(--color-border-subtle)' }}>
      <AlertTriangle size={28} style={{ color: 'var(--color-text-tertiary)' }} />
      <span className="text-sm" style={{ color: 'var(--color-text-secondary)' }}>暂无权限记录，请联系系统管理员导入数据</span>
    </div>
  );
}
