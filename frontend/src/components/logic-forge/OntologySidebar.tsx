import { useMemo, useState, useEffect, type DragEvent } from 'react';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

interface OntologyNode {
  id: string;
  label: string;
  data: {
    nodeType: string;
    group: string;
    api_name: string;
    description: string;
    source_system: string;
  };
  fill: string;
}

const GROUP_LABELS: Record<string, string> = {
  supply_chain: '供应链',
  production: '生产制造',
  default: '通用',
};

const SOURCE_STYLE: Record<string, { bg: string; color: string }> = {
  WMS: { bg: 'rgba(0,163,131,0.10)', color: 'var(--color-signal-green)' },
  MES: { bg: 'rgba(0,102,204,0.08)', color: 'var(--theme-primary)' },
};

export default function OntologySidebar() {
  const [search, setSearch] = useState('');
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [nodes, setNodes] = useState<OntologyNode[]>([]);

  useEffect(() => {
    fetch(`${ONTOLOGY_API}/graph`)
      .then((r) => r.json())
      .then((data) => {
        const objectNodes = (data.nodes || []).filter(
          (n: OntologyNode) => n.data?.nodeType === 'ObjectType'
        );
        setNodes(objectNodes);
      })
      .catch(() => {});
  }, []);

  const filteredNodes = useMemo(() => {
    const keyword = search.trim().toLowerCase();
    if (!keyword) return nodes;
    return nodes.filter(
      (n) => n.label.toLowerCase().includes(keyword) || n.id.toLowerCase().includes(keyword)
    );
  }, [search, nodes]);

  const grouped = useMemo(() => {
    const map: Record<string, OntologyNode[]> = {};
    for (const n of filteredNodes) {
      const g = n.data?.group || 'default';
      if (!map[g]) map[g] = [];
      map[g].push(n);
    }
    return map;
  }, [filteredNodes]);

  const handleDragStart = (event: DragEvent<HTMLDivElement>, node: OntologyNode) => {
    event.dataTransfer.setData(
      'application/reactflow',
      JSON.stringify({ ontologyId: node.id, label: node.label, group: node.data?.group })
    );
    event.dataTransfer.effectAllowed = 'move';
  };

  const groupOrder = ['supply_chain', 'production', 'default'];

  return (
    <div className="glass-panel" style={{ height: '100%', display: 'flex', flexDirection: 'column', gap: 12, overflow: 'hidden', padding: 16 }}>
      {/* Search */}
      <div style={{ flexShrink: 0 }}>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="搜索本体节点..."
          style={{
            width: '100%',
            height: 36,
            padding: '0 12px',
            borderRadius: 8,
            border: '1px solid rgba(28,102,196,0.15)',
            background: '#fff',
            fontSize: 13,
            color: 'var(--neutral-700)',
            outline: 'none',
            boxSizing: 'border-box',
          }}
          onFocus={(e) => {
            e.currentTarget.style.borderColor = 'var(--theme-primary)';
            e.currentTarget.style.boxShadow = '0 0 0 3px rgba(0,102,204,0.10)';
          }}
          onBlur={(e) => {
            e.currentTarget.style.borderColor = 'rgba(28,102,196,0.15)';
            e.currentTarget.style.boxShadow = 'none';
          }}
        />
      </div>

      {/* Node list */}
      <div style={{ flex: 1, minHeight: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
        {groupOrder.map((group) => {
          const items = grouped[group];
          if (!items || items.length === 0) return null;
          const isCollapsed = Boolean(collapsed[group]);

          return (
            <section
              key={group}
              style={{
                borderRadius: 12,
                border: '1px solid rgba(28,102,196,0.10)',
                background: 'rgba(0,102,204,0.02)',
                overflow: 'hidden',
              }}
            >
              <button
                type="button"
                onClick={() => setCollapsed((prev) => ({ ...prev, [group]: !prev[group] }))}
                style={{
                  display: 'flex',
                  width: '100%',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '8px 12px',
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  textAlign: 'left',
                }}
              >
                <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 500, color: 'var(--neutral-700)' }}>
                  <span style={{ width: 8, height: 8, borderRadius: '50%', backgroundColor: items[0]?.fill || '#6b7280', flexShrink: 0 }} />
                  {GROUP_LABELS[group] || group}
                  <span style={{ fontSize: 11, color: 'var(--neutral-400)' }}>({items.length})</span>
                </span>
                <span style={{ fontSize: 13, color: 'var(--neutral-400)', lineHeight: 1 }}>{isCollapsed ? '+' : '−'}</span>
              </button>

              {!isCollapsed && (
                <div style={{ padding: '0 8px 8px', display: 'flex', flexDirection: 'column', gap: 2 }}>
                  {items.map((node) => (
                    <div
                      key={node.id}
                      draggable
                      onDragStart={(e) => handleDragStart(e, node)}
                      style={{
                        cursor: 'grab',
                        padding: '7px 10px',
                        borderRadius: 8,
                        transition: 'background 0.12s',
                      }}
                      onMouseEnter={(e) => (e.currentTarget.style.background = 'rgba(0,102,204,0.05)')}
                      onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}
                    >
                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
                        <span style={{ marginTop: 3, width: 8, height: 8, borderRadius: '50%', backgroundColor: node.fill, flexShrink: 0 }} />
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: 13, color: 'var(--neutral-800)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {node.label}
                          </div>
                          <div style={{ fontSize: 11, color: 'var(--neutral-400)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {node.id}
                          </div>
                          {node.data?.source_system && (() => {
                            const s = SOURCE_STYLE[node.data.source_system] ?? { bg: 'rgba(100,116,139,0.08)', color: 'var(--neutral-500)' };
                            return (
                              <span style={{ fontSize: 10, padding: '1px 6px', borderRadius: 4, background: s.bg, color: s.color, marginTop: 2, display: 'inline-block' }}>
                                {node.data.source_system}
                              </span>
                            );
                          })()}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          );
        })}

        {filteredNodes.length === 0 && (
          <div style={{ padding: '24px 12px', textAlign: 'center', fontSize: 13, color: 'var(--neutral-400)' }}>
            {nodes.length === 0 ? '本体节点加载中...' : '无匹配节点'}
          </div>
        )}
      </div>
    </div>
  );
}
