import { useState, useMemo, useEffect } from 'react';
import type { CosmosNode } from '@/hooks/useCosmos';

interface Props {
  nodes: CosmosNode[];
  onSelect: (nodeId: string) => void;
}

export default function CosmosSearchBox({ nodes, onSelect }: Props) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return nodes
      .filter((n) =>
        String(n.label).toLowerCase().includes(q) ||
        String(n.id).toLowerCase().includes(q),
      )
      .slice(0, 8);
  }, [query, nodes]);

  useEffect(() => {
    setOpen(query.trim().length > 0);
  }, [query]);

  const handleClear = () => {
    setQuery('');
    setOpen(false);
  };

  return (
    <div className="pj-cosmos-search">
      <div className="pj-cosmos-search-box">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && matches.length > 0) {
              onSelect(matches[0].id);
              handleClear();
            }
          }}
          placeholder="搜索物料 / 订单 / 工单 / 设备…"
          className="pj-cosmos-search-input"
          aria-label="搜索节点"
        />
        <button
          type="button"
          className="pj-cosmos-search-btn"
          onClick={() => {
            if (!query.trim()) return;
            if (matches.length > 0) {
              onSelect(matches[0].id);
              handleClear();
            }
          }}
          disabled={!query.trim()}
        >
          搜索
        </button>
      </div>
      {open && matches.length > 0 && (
        <ul className="pj-cosmos-search-results" role="listbox">
          {matches.map((m) => (
            <li key={m.id} role="option">
              <button
                type="button"
                className="pj-cosmos-search-result-item"
                onClick={() => {
                  onSelect(m.id);
                  setQuery('');
                  setOpen(false);
                }}
              >
                <span className="pj-cosmos-search-result-type">
                  {String(m.data?.api_name ?? '')}
                </span>
                <span className="pj-cosmos-search-result-label">{m.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {open && matches.length === 0 && query.trim() && (
        <div className="pj-cosmos-search-empty">无匹配节点</div>
      )}
    </div>
  );
}
