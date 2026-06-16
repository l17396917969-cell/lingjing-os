import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, AlertTriangle, ChevronRight, Send } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';

const API_SNAPSHOT = '/api/v1/intent/shortage-snapshot';

interface PartInfo {
  id: string;
  name: string;
  category: string | null;
  spec: string | null;
  unit: string;
  description: string | null;
  risk_level: string;
}
interface StockInfo {
  current_stock: number;
  safety_stock: number;
  gap: number;
  lead_time_days: number;
  tier: 'out_of_stock' | 'critical' | 'low' | 'normal';
  tier_label: string;
}
interface SupplierInfo {
  supplier_id: string;
  name: string;
  tier: string;
  on_time_rate: number | null;
  risk_flag: string;
  contact: string | null;
}
interface MoInfo {
  mo_ref: string;
  product_label: string;
  status: string;
  qty_required: number;
  qty_in_stock: number;
  shortage: number;
  due_date: string;
}
interface AttachedEvent {
  event_id: string;
  event_code: string;
  title: string;
  priority: string;
  status: string;
  business_impact_level: string;
}
interface SnapshotData {
  found: boolean;
  query: string;
  message?: string;
  part?: PartInfo;
  stock?: StockInfo;
  suppliers?: SupplierInfo[];
  active_mos?: MoInfo[];
  attached_events?: AttachedEvent[];
  last_arrival?: { date: string | null; qty: number | null; note: string };
  conclusion?: string;
  snapshot_at?: string;
}

const MO_STATUS_LABEL: Record<string, string> = {
  in_progress: '生产中',
  scheduled: '已排程',
  blocked: '阻塞',
  draft: '草稿',
};

function urgencyOfStock(tier: StockInfo['tier']): 'critical' | 'high' | 'normal' {
  if (tier === 'out_of_stock' || tier === 'critical') return 'critical';
  if (tier === 'low') return 'high';
  return 'normal';
}

export default function IntentShortageSnapshotPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialPart = searchParams.get('part') ?? '';
  const [data, setData] = useState<SnapshotData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [followUp, setFollowUp] = useState('');

  const loadSnapshot = useCallback((part: string) => {
    if (!part.trim()) return;
    setLoading(true);
    setError(null);
    fetch(`${API_SNAPSHOT}?part=${encodeURIComponent(part)}`)
      .then(r => r.json())
      .then((res: { code: number; message: string; data: SnapshotData | null }) => {
        if (res.code !== 0 || !res.data) {
          setError(res.message || '查询失败');
          setData(null);
        } else {
          setData(res.data);
        }
      })
      .catch(e => setError(`请求失败：${(e as Error).message}`))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (initialPart) loadSnapshot(initialPart);
  }, [initialPart, loadSnapshot]);

  const handleFollowUp = useCallback(async () => {
    const text = followUp.trim();
    if (!text) return;
    try {
      const r = await fetch('/api/v1/intent/route', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, role: 'procurement' }),
        signal: AbortSignal.timeout(5000),
      });
      const payload = await r.json();
      const route = payload?.data;
      if (route?.redirect) {
        setFollowUp('');
        navigate(route.redirect);
        return;
      }
    } catch {
      /* 路由层不可用 → 退回主页让 chat 接 */
    }
    navigate(`/?q=${encodeURIComponent(text)}`);
  }, [followUp, navigate]);

  const part = data?.part;
  const stock = data?.stock;
  const suppliers = data?.suppliers ?? [];
  const mos = data?.active_mos ?? [];
  const events = data?.attached_events ?? [];
  const stockUrg = stock ? urgencyOfStock(stock.tier) : 'normal';
  const stockPct = stock && stock.safety_stock > 0
    ? Math.min(100, Math.round((stock.current_stock / stock.safety_stock) * 100))
    : 0;
  return (
    <PageTransition>
      <div className="pj-msw-root pj-snap-root">
        {/* 顶部 header — 完全对齐缺料工作面 */}
        <div className="pj-msw-header">
          <button type="button" className="pj-msw-back" onClick={() => navigate(-1)}>
            <ArrowLeft size={13} /> 返回
          </button>
          <h1 className="pj-msw-title">{part?.name || '物料快照'}</h1>
          <div className="pj-msw-ai-badge">
            <span className="pj-msw-ai-dot" />
            {loading ? '系统正在检索' : '系统已识别为物料事实快照'}
          </div>
        </div>

        {/* 主体内容区：可滚动 */}
        <div className="pj-snap-body">
          {error ? (
            <div className="pj-snap-error-block">
              <AlertTriangle size={14} />
              <span>{error}</span>
            </div>
          ) : null}

          {data && !data.found ? (
            <div className="pj-snap-error-block">
              <AlertTriangle size={14} />
              <span>{data.message || '未找到该物料'}</span>
            </div>
          ) : null}

          {/* 加载骨架 */}
          {loading && !data ? (
            <>
              <div className="pj-snap-skel-grid">
                <div className="pj-snap-skeleton pj-snap-skel-hero" />
                <div className="pj-snap-skeleton pj-snap-skel-conclusion" />
              </div>
              <div className="pj-snap-skel-cols">
                <div className="pj-snap-skeleton pj-snap-skel-col" />
                <div className="pj-snap-skeleton pj-snap-skel-col" />
                <div className="pj-snap-skeleton pj-snap-skel-col" />
              </div>
            </>
          ) : null}

          {data?.found && part && stock ? (
            <>
              {/* Hero 双卡：库存事实 + 系统结论 */}
              <div className="pj-snap-hero-grid">
                <section className={`pj-snap-card pj-snap-card--${stockUrg}`}>
                  <div className="pj-snap-card-head">
                    <span className="pj-snap-card-label">库存事实</span>
                    <span className={`pj-snap-tier pj-snap-tier--${stockUrg}`}>{stock.tier_label}</span>
                  </div>
                  <div className="pj-snap-stock-row">
                    <div className="pj-snap-stock-cell pj-snap-stock-cell--main">
                      <span className="pj-snap-stock-num">{stock.current_stock.toLocaleString()}</span>
                      <span className="pj-snap-stock-unit">{part.unit}</span>
                      <span className="pj-snap-stock-cap">当前库存</span>
                    </div>
                    <div className="pj-snap-stock-cell">
                      <span className="pj-snap-stock-val">{stock.safety_stock.toLocaleString()}</span>
                      <span className="pj-snap-stock-cap">安全库存</span>
                    </div>
                    <div className="pj-snap-stock-cell">
                      <span className={`pj-snap-stock-val${stock.gap > 0 ? ' pj-snap-stock-val--warn' : ''}`}>
                        {stock.gap > 0 ? stock.gap.toLocaleString() : '—'}
                      </span>
                      <span className="pj-snap-stock-cap">缺口</span>
                    </div>
                    <div className="pj-snap-stock-cell">
                      <span className="pj-snap-stock-val">{stock.lead_time_days}</span>
                      <span className="pj-snap-stock-cap">交期 (天)</span>
                    </div>
                  </div>
                  <div className="pj-snap-bar">
                    <div className="pj-snap-bar-track">
                      <div
                        className={`pj-snap-bar-fill pj-snap-bar-fill--${stockUrg}`}
                        style={{ width: `${stockPct}%` }}
                      />
                    </div>
                    <div className="pj-snap-bar-meta">
                      <span>0</span>
                      <span>安全线 {stock.safety_stock.toLocaleString()}</span>
                    </div>
                  </div>
                  {(part.spec || part.description) ? (
                    <div className="pj-snap-card-foot">
                      {part.spec ? <span className="pj-snap-spec">{part.spec}</span> : null}
                      {part.description ? <span className="pj-snap-desc">{part.description}</span> : null}
                    </div>
                  ) : null}
                </section>

                {data.conclusion ? (
                  <section className="pj-snap-card pj-snap-card--conclusion">
                    <div className="pj-snap-card-head">
                      <span className="pj-snap-card-label">系统结论</span>
                    </div>
                    <p className="pj-snap-conclusion-body">{data.conclusion}</p>
                    {events.length > 0 ? (
                      <button
                        type="button"
                        className="pj-snap-conclusion-link"
                        onClick={() => navigate('/')}
                      >
                        回首页处置 <ChevronRight size={12} />
                      </button>
                    ) : null}
                  </section>
                ) : null}
              </div>

              {/* 三栏并排：供应商 / 在产工单 / 已挂事件 */}
              <div className="pj-snap-cols">
                <section className="pj-snap-card">
                  <div className="pj-snap-card-head">
                    <span className="pj-snap-card-label">在册供应商</span>
                    <span className="pj-snap-card-cnt">{suppliers.length}</span>
                  </div>
                  {suppliers.length === 0 ? (
                    <p className="pj-snap-empty">
                      <AlertTriangle size={13} /> 无在册供应商，无法直接走采购流程
                    </p>
                  ) : (
                    <ul className="pj-snap-list">
                      {suppliers.map(s => (
                        <li key={s.supplier_id} className="pj-snap-row">
                          <div className="pj-snap-row-head">
                            <span className="pj-snap-row-name">{s.name}</span>
                            <span className={`pj-snap-tag pj-snap-tag--${s.tier}`}>
                              {s.tier === 'tier_1' ? 'A 级' : s.tier === 'tier_2' ? 'B 级' : s.tier}
                            </span>
                            {s.risk_flag && s.risk_flag !== 'none' ? (
                              <span className="pj-snap-tag pj-snap-tag--risk">{s.risk_flag}</span>
                            ) : null}
                          </div>
                          <div className="pj-snap-row-meta">
                            履约率 {s.on_time_rate != null ? `${(s.on_time_rate * 100).toFixed(0)}%` : '—'}
                            {s.contact ? ` · ${s.contact}` : ''}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="pj-snap-card">
                  <div className="pj-snap-card-head">
                    <span className="pj-snap-card-label">在产工单</span>
                    <span className="pj-snap-card-cnt">{mos.length}</span>
                  </div>
                  {mos.length === 0 ? (
                    <p className="pj-snap-empty">当前无消耗该物料的在产工单</p>
                  ) : (
                    <ul className="pj-snap-list">
                      {mos.map(m => (
                        <li key={m.mo_ref} className="pj-snap-row">
                          <div className="pj-snap-row-head">
                            <span className="pj-snap-row-ref">{m.mo_ref}</span>
                            <span className={`pj-snap-tag pj-snap-tag--${m.status}`}>
                              {MO_STATUS_LABEL[m.status] || m.status}
                            </span>
                            {m.shortage > 0 ? (
                              <span className="pj-snap-tag pj-snap-tag--shortage">缺 {m.shortage}</span>
                            ) : null}
                          </div>
                          {m.due_date ? (
                            <div className="pj-snap-row-meta">交期 {m.due_date}</div>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="pj-snap-card">
                  <div className="pj-snap-card-head">
                    <span className="pj-snap-card-label">已挂事件</span>
                    <span className="pj-snap-card-cnt">{events.length}</span>
                  </div>
                  {events.length === 0 ? (
                    <p className="pj-snap-empty">无待处置事件</p>
                  ) : (
                    <ul className="pj-snap-list">
                      {events.slice(0, 6).map(ev => (
                        <li key={ev.event_id} className="pj-snap-row pj-snap-row--event">
                          <span className={`pj-snap-event-pri pj-snap-event-pri--${ev.priority.toLowerCase()}`}>{ev.priority}</span>
                          <span className="pj-snap-event-title">{ev.title}</span>
                          <button
                            type="button"
                            className="pj-snap-event-go"
                            onClick={() => navigate(`/library?eventId=${ev.event_id}`)}
                            title="跳事件库"
                          >
                            <ChevronRight size={12} />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>

              {/* 最近到货块已删除：mock 估算无价值，真接入 PO 历史后再加 */}
            </>
          ) : null}
        </div>

        {/* 底部追问栏 */}
        {data?.found && part ? (
          <div className="pj-snap-footer">
            <input
              type="text"
              className="pj-snap-followup-input"
              value={followUp}
              onChange={e => setFollowUp(e.target.value)}
              placeholder="继续追问：对这个物料还有什么想了解的"
              onKeyDown={e => { if (e.key === 'Enter') handleFollowUp(); }}
            />
            <button type="button" className="pj-snap-followup-go" onClick={handleFollowUp}>
              <Send size={14} />
              追问
            </button>
          </div>
        ) : null}
      </div>
    </PageTransition>
  );
}
