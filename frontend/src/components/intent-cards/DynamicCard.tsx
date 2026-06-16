import { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';

export interface CardConfig {
  type: string;
  title: string;
  api: string;
}

interface DynamicCardProps {
  config: CardConfig;
  onNodeHighlight?: (nodeId: string) => void;
}

interface MaterialOverviewField {
  label: string;
  value: string;
  unit?: string;
  status?: 'normal' | 'warning' | 'danger' | 'info';
  note?: string;
}

interface AffectedOrderItem {
  ref: string;
  customer_order: string;
  customer?: string;
  due_date: string;
  days_to_due: number | string;
  shortage_qty: number;
  urgency: 'high' | 'medium' | 'low';
}

interface CriticalPartItem {
  part_name: string;
  qty_required: number;
  qty_in_stock: number;
  shortage: number;
  risk: 'high' | 'medium' | 'low';
  note?: string;
}

export default function DynamicCard({ config, onNodeHighlight }: DynamicCardProps) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetch(config.api)
      .then(r => r.json())
      .then(d => {
        if (d.code !== 0) throw new Error(d.message || '加载失败');
        setData(d.data);
      })
      .catch(e => setError((e as Error).message))
      .finally(() => setLoading(false));
  }, [config.api]);

  return (
    <article className="pj-card pj-card--dynamic">
      <header className="pj-card-header">
        <h3 className="pj-card-title">{config.title}</h3>
      </header>
      <div className="pj-card-body">
        {loading && (
          <div className="pj-card-loading">
            <Loader2 size={14} className="pj-card-spin" /> 加载中…
          </div>
        )}
        {error && <div className="pj-card-error">{error}</div>}
        {!loading && !error && data && renderCardBody(data, onNodeHighlight)}
      </div>
    </article>
  );
}

function renderCardBody(data: any, onNodeHighlight?: (nodeId: string) => void) {
  switch (data.type) {
    case 'material_overview':
      return <MaterialOverviewBody fields={data.fields} />;
    case 'affected_orders':
      return <AffectedOrdersBody items={data.items} total={data.total} onClick={onNodeHighlight} />;
    case 'mo_detail':
      return <MaterialOverviewBody fields={data.fields} />;  // 同样的字段列表布局
    case 'critical_parts':
      return <CriticalPartsBody items={data.items} total={data.total} onClick={onNodeHighlight} />;
    default:
      return <pre className="pj-card-debug">{JSON.stringify(data, null, 2)}</pre>;
  }
}

function MaterialOverviewBody({ fields }: { fields: MaterialOverviewField[] }) {
  return (
    <ul className="pj-card-fields">
      {fields.map((f, i) => (
        <li key={i} className="pj-card-field">
          <span className="pj-card-field-label">{f.label}</span>
          <span className={`pj-card-field-value pj-card-field-value--${f.status || 'normal'}`}>
            {f.value}
            {f.unit && <span className="pj-card-field-unit">{f.unit}</span>}
          </span>
          {f.note && <span className="pj-card-field-note">{f.note}</span>}
        </li>
      ))}
    </ul>
  );
}

function AffectedOrdersBody({ items, total, onClick }: {
  items: AffectedOrderItem[];
  total: number;
  onClick?: (nodeId: string) => void;
}) {
  return (
    <>
      <div className="pj-card-summary">
        共 <strong>{total}</strong> 张工单受影响
      </div>
      <ul className="pj-card-list">
        {items.map((o) => (
          <li
            key={o.ref}
            className={`pj-card-list-item pj-card-urgency-${o.urgency}`}
            onClick={() => onClick?.(`mo:${o.ref}`)}
          >
            <div className="pj-card-list-head">
              <span className="pj-card-list-title">{o.customer || o.customer_order}</span>
              <span className="pj-card-list-badge">{o.ref}</span>
            </div>
            <div className="pj-card-list-meta">
              {o.customer_order && o.customer_order !== '—' && (
                <>
                  <span>{o.customer_order}</span>
                  <span className="pj-card-meta-sep">·</span>
                </>
              )}
              <span>缺口 <strong>{o.shortage_qty}</strong> 件</span>
              <span className="pj-card-meta-sep">·</span>
              <span>{o.days_to_due} 天后到期</span>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

function CriticalPartsBody({ items, total, onClick }: {
  items: CriticalPartItem[];
  total: number;
  onClick?: (nodeId: string) => void;
}) {
  return (
    <>
      <div className="pj-card-summary">
        共 <strong>{total}</strong> 种关键物料
      </div>
      <ul className="pj-card-list">
        {items.map((p, i) => (
          <li
            key={i}
            className={`pj-card-list-item pj-card-urgency-${p.risk}`}
            onClick={() => onClick?.(`part:${p.part_name}`)}
          >
            <div className="pj-card-list-head">
              <span className="pj-card-list-title">{p.part_name}</span>
              <span className={`pj-card-list-badge pj-card-list-badge--${p.risk}`}>
                {p.risk === 'high' ? '高风险' : p.risk === 'medium' ? '中风险' : '齐套'}
              </span>
            </div>
            <div className="pj-card-list-meta">
              {p.shortage > 0 ? (
                <span>缺 <strong>{p.shortage}</strong> / {p.qty_required} 件</span>
              ) : (
                <span>齐套 {p.qty_required} 件</span>
              )}
              {p.note && (
                <>
                  <span className="pj-card-meta-sep">·</span>
                  <span className="pj-card-list-note">{p.note}</span>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
