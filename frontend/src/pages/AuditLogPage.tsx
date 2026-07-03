import { useState, useEffect, useCallback } from 'react';
import { Clock, FileText, Search } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';

interface RuleHit {
  rule_id: string;
  proposal_id: string;
  event_id: string;
  part_name: string;
  category: string;
  scanned_at: string;
  logged_at: string;
}

function fmtTime(iso: string): string {
  if (!iso) return '';
  try { return new Date(iso).toLocaleString('zh-CN'); }
  catch { return iso; }
}

export default function AuditLogPage() {
  const [hits, setHits] = useState<RuleHit[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('');

  const fetchHits = useCallback(async () => {
    try {
      const url = filter
        ? `/ontology/api/v1/admin/rule-hits?rule_id=${encodeURIComponent(filter)}`
        : '/ontology/api/v1/admin/rule-hits';
      const resp = await fetch(url);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setHits(data.hits || []);
    } catch { /* best-effort */ }
    finally { setLoading(false); }
  }, [filter]);

  useEffect(() => { fetchHits(); }, [fetchHits]);

  return (
    <PageTransition>
      <div style={{ padding: 24, maxWidth: 1100, margin: '0 auto' }}>
        <header style={{ marginBottom: 24 }}>
          <h1 style={{ fontSize: 20, fontWeight: 600, color: 'var(--theme-text-primary)', margin: 0 }}>
            审计记录
          </h1>
          <p style={{ fontSize: 13, color: 'var(--theme-text-secondary)', margin: '4px 0 0' }}>
            仅记录档规则命中日志 — 系统默默记录、不打扰用户的巡检事项
          </p>
        </header>

        <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
          <div style={{
            display: 'flex', alignItems: 'center', gap: 6, flex: 1,
            background: 'var(--bg-card, #fff)', border: '1px solid var(--theme-border-base)',
            borderRadius: 8, padding: '6px 12px',
          }}>
            <Search size={14} color="var(--theme-text-secondary)" />
            <input
              type="text"
              placeholder="按规则 ID 过滤..."
              value={filter}
              onChange={(e) => { setFilter(e.target.value); setLoading(true); }}
              onKeyDown={(e) => { if (e.key === 'Enter') fetchHits(); }}
              style={{
                flex: 1, border: 'none', outline: 'none', fontSize: 13,
                background: 'transparent', color: 'var(--theme-text-primary)',
              }}
            />
          </div>
        </div>

        {loading ? (
          <div style={{ textAlign: 'center', padding: 48, color: 'var(--theme-text-secondary)' }}>
            加载中...
          </div>
        ) : hits.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 48 }}>
            <FileText size={32} color="var(--theme-text-secondary)" style={{ opacity: 0.4 }} />
            <p style={{ color: 'var(--theme-text-secondary)', marginTop: 12 }}>
              {filter ? '无匹配记录' : '暂无审计记录'}
            </p>
            <p style={{ fontSize: 12, color: 'var(--theme-text-secondary)', marginTop: 4 }}>
              系统巡检命中仅记录档规则后，记录会出现在这里
            </p>
          </div>
        ) : (
          <div style={{
            background: 'var(--bg-card, #fff)', borderRadius: 10,
            border: '1px solid var(--theme-border-base)', overflow: 'hidden',
          }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--theme-border-base)' }}>
                  <th style={th}>规则</th>
                  <th style={th}>物料/对象</th>
                  <th style={th}>类别</th>
                  <th style={{ ...th, textAlign: 'right' }}>时间</th>
                </tr>
              </thead>
              <tbody>
                {hits.map((h, i) => (
                  <tr key={i} style={{ borderBottom: '1px solid var(--theme-border-base)' }}>
                    <td style={td}>{h.rule_id}</td>
                    <td style={td}>{h.part_name || '-'}</td>
                    <td style={td}>{h.category || '-'}</td>
                    <td style={{ ...td, textAlign: 'right', display: 'flex', alignItems: 'center', gap: 4, justifyContent: 'flex-end' }}>
                      <Clock size={12} color="var(--theme-text-secondary)" />
                      {fmtTime(h.scanned_at || h.logged_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </PageTransition>
  );
}

const th: React.CSSProperties = {
  padding: '10px 14px', textAlign: 'left', fontWeight: 600,
  color: 'var(--theme-text-secondary)', fontSize: 12, whiteSpace: 'nowrap',
};
const td: React.CSSProperties = {
  padding: '10px 14px', color: 'var(--theme-text-primary)', verticalAlign: 'middle',
};
