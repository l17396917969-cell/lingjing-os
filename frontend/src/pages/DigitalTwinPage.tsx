import { useState, useCallback, useMemo } from 'react';
import { createPortal } from 'react-dom';
import {
  Activity, ArrowRightLeft, ChevronDown, ChevronRight, GitBranch,
  LayoutList, Loader2, Network, Pencil, Plus, RefreshCw, RotateCcw, Search, Sparkles, Trash2, X,
} from 'lucide-react';
import '@/styles/admin-rules.css';
import CosmosCanvas from '@/components/cosmos/CosmosCanvas';
import PageTransition from '@/components/layout/PageTransition';
import SchemaEditModal from '@/components/schema/SchemaEditModal';
import type { SchemaKind, SchemaMode } from '@/components/schema/SchemaEditModal';
import { useOntologyGraph } from '@/hooks/useOntologyGraph';
import { useOntologySchema } from '@/hooks/useOntologySchema';
import type { ObjectTypeDef, LinkTypeDef, ToolBinding } from '@/hooks/useOntologySchema';
import type { CosmosNode, CosmosEdge } from '@/hooks/useCosmos';
import { useRole } from '@/context/RoleContext';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

type ViewMode = 'table' | 'graph';
type SchemaTab = 'object' | 'link';

const ROLE_CLASS: Record<string, string> = {
  GET:    'pj-schema-tag pj-schema-tag--get',
  LIST:   'pj-schema-tag pj-schema-tag--list',
  CREATE: 'pj-schema-tag pj-schema-tag--create',
  UPDATE: 'pj-schema-tag pj-schema-tag--update',
  DELETE: 'pj-schema-tag pj-schema-tag--delete',
};

const SOURCE_CLASS: Record<string, string> = {
  MES:  'pj-schema-source--mes',
  ERP:  'pj-schema-source--erp',
  PLM:  'pj-schema-source--plm',
  WMS:  'pj-schema-source--wms',
  HR:   'pj-schema-source--hr',
  SRM:  'pj-schema-source--srm',
  CMMS: 'pj-schema-source--cmms',
  QMS:  'pj-schema-source--qms',
  CRM:  'pj-schema-source--crm',
};

function dtClass(dt: string): string {
  if (dt.includes('STRING'))              return 'pj-schema-type-tag--string';
  if (dt.includes('INTEGER'))             return 'pj-schema-type-tag--integer';
  if (dt.includes('DOUBLE') || dt.includes('FLOAT')) return 'pj-schema-type-tag--double';
  if (dt.includes('DATETIME') || dt.includes('DATE')) return 'pj-schema-type-tag--datetime';
  if (dt.includes('BOOLEAN'))             return 'pj-schema-type-tag--boolean';
  if (dt.includes('ARRAY'))               return 'pj-schema-type-tag--array';
  return '';
}

function SourceBadge({ system }: { system?: string }) {
  if (!system) return null;
  const cls = SOURCE_CLASS[system] ?? '';
  return <span className={`pj-schema-source ${cls}`}>{system}</span>;
}

function ToolBindingsTable({ bindings }: { bindings: ToolBinding[] }) {
  return (
    <table className="pj-schema-subtable">
      <thead>
        <tr>
          <th>Role</th>
          <th>MCP Server</th>
          <th>Tool</th>
          <th>描述</th>
        </tr>
      </thead>
      <tbody>
        {bindings.map((b, i) => (
          <tr key={i}>
            <td><span className={ROLE_CLASS[b.role] ?? 'pj-schema-tag'}>{b.role}</span></td>
            <td className="pj-schema-mono">{b.mcp_server}</td>
            <td className="pj-schema-mono">{b.tool}</td>
            <td>{b.description ?? '—'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ObjectCombobox({ label, value, options, onChange }: {
  label: string; value: string; options: string[]; onChange: (v: string) => void;
}) {
  const [query, setQuery] = useState(value);
  const [open, setOpen] = useState(false);
  const filtered = query.trim()
    ? options.filter(o => o.toLowerCase().includes(query.toLowerCase())).slice(0, 30)
    : [];

  function select(id: string) { onChange(id); setQuery(id); setOpen(false); }

  return (
    <label className="pj-schema-field" style={{ position: 'relative' }}>
      <span className="pj-schema-field-label">{label}</span>
      <input
        className="pj-schema-field-input"
        value={query}
        placeholder="输入关键词筛选，如 supplier:"
        onChange={e => { setQuery(e.target.value); onChange(e.target.value); setOpen(true); }}
        onFocus={() => query && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
      />
      {open && filtered.length > 0 && (
        <div style={{
          position: 'absolute', top: '100%', left: 0, right: 0, zIndex: 50,
          background: 'var(--bg-card-solid, var(--bg-card))',
          border: '1px solid color-mix(in srgb, var(--theme-text-secondary) 15%, transparent)',
          borderRadius: 6, maxHeight: 200, overflowY: 'auto', boxShadow: '0 4px 12px rgba(0,0,0,0.15)',
        }}>
          {filtered.map(id => (
            <div key={id}
              onMouseDown={() => select(id)}
              style={{
                padding: '6px 12px', fontSize: 12, cursor: 'pointer',
                color: 'var(--theme-text-primary)',
                fontFamily: 'var(--font-mono, monospace)',
              }}
              onMouseEnter={e => (e.currentTarget.style.background = 'color-mix(in srgb, var(--theme-primary) 8%, transparent)')}
              onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
            >{id}</div>
          ))}
        </div>
      )}
    </label>
  );
}

function ObjectTypeRow({ obj, onEdit, onDelete, isAdmin }: {
  obj: ObjectTypeDef;
  onEdit: (obj: ObjectTypeDef) => void;
  onDelete: (obj: ObjectTypeDef) => void;
  isAdmin?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <tr
        className={`pj-schema-row${expanded ? ' pj-schema-row--expanded' : ''}`}
        onClick={() => setExpanded((v) => !v)}
      >
        <td className="pj-schema-col-chevron">
          {expanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
        </td>
        <td className="pj-schema-col-api">{obj.api_name}</td>
        <td className="pj-schema-col-display">{obj.display_name}</td>
        <td className="pj-schema-col-source">
          <SourceBadge system={obj.source_system} />
        </td>
        <td className="pj-schema-col-desc">{obj.description}</td>
        <td className="pj-schema-col-num">{obj.property_count}</td>
        <td className="pj-schema-col-key">{obj.primary_key}</td>
        <td className="pj-schema-col-iface">
          {obj.interfaces.map((iface) => (
            <span key={iface} className="pj-schema-iface-tag">{iface}</span>
          ))}
        </td>
        <td className="pj-schema-col-actions">
          {isAdmin && (
            <>
              <button
                type="button"
                className="pj-schema-row-action"
                title="编辑"
                onClick={(e) => { e.stopPropagation(); onEdit(obj); }}
              >
                <Pencil size={13} />
              </button>
              <button
                type="button"
                className="pj-schema-row-action pj-schema-row-action--danger"
                title="删除"
                onClick={(e) => { e.stopPropagation(); onDelete(obj); }}
              >
                <Trash2 size={13} />
              </button>
            </>
          )}
        </td>
      </tr>
      {expanded && (
        <tr className="pj-schema-expand-row">
          <td colSpan={9} className="pj-schema-expand-cell">
            <div className="pj-schema-expand-card">
              <div className="pj-schema-expand-card-meta">
                <SourceBadge system={obj.source_system} />
                <span className="pj-schema-expand-card-name">{obj.display_name}</span>
                <span className="pj-schema-expand-card-desc">{obj.description}</span>
              </div>

              <div className="pj-schema-section-title">
                <span className="pj-schema-section-bar" />
                属性列表（{obj.properties.length} 个）
              </div>
              <table className="pj-schema-subtable">
                <thead>
                  <tr>
                    <th>API名称</th>
                    <th>显示名称</th>
                    <th>数据类型</th>
                    <th>必填</th>
                    <th>默认值</th>
                    <th>描述</th>
                  </tr>
                </thead>
                <tbody>
                  {obj.properties.map((p) => (
                    <tr key={p.api_name}>
                      <td className="pj-schema-mono">{p.api_name}</td>
                      <td>{p.display_name}</td>
                      <td>
                        <span className={`pj-schema-type-tag ${dtClass(p.data_type)}`}>
                          {p.data_type}
                        </span>
                      </td>
                      <td>{p.required ? <span className="pj-schema-required">●</span> : <span className="pj-schema-dash">—</span>}</td>
                      <td>{p.default_value ?? <span className="pj-schema-dash">—</span>}</td>
                      <td>{p.description ?? <span className="pj-schema-dash">—</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {obj.tool_bindings.length > 0 && (
                <>
                  <div className="pj-schema-section-title" style={{ marginTop: 16 }}>
                    <span className="pj-schema-section-bar pj-schema-section-bar--tool" />
                    Tool Bindings（{obj.tool_bindings.length} 个）
                  </div>
                  <ToolBindingsTable bindings={obj.tool_bindings} />
                </>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

export default function DigitalTwinPage() {
  const [viewMode, setViewMode] = useState<ViewMode>('table');
  const [schemaTab, setSchemaTab] = useState<SchemaTab>('object');
  const [search, setSearch] = useState('');

  const { schema, loading: schemaLoading, error: schemaError, reload: reloadSchema } = useOntologySchema();

  // ── Schema CRUD 模态 + 删除态 ──
  const [modal, setModal] = useState<{
    kind: SchemaKind; mode: SchemaMode; obj?: ObjectTypeDef; link?: LinkTypeDef;
  } | null>(null);
  const [deleting, setDeleting] = useState<{ kind: SchemaKind; api_name: string; label: string } | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const openCreate = useCallback((kind: SchemaKind) => setModal({ kind, mode: 'create' }), []);
  const openEditObject = useCallback((obj: ObjectTypeDef) => setModal({ kind: 'object', mode: 'edit', obj }), []);
  const openEditLink = useCallback((link: LinkTypeDef) => setModal({ kind: 'link', mode: 'edit', link }), []);

  const confirmDelete = useCallback(async () => {
    if (!deleting) return;
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      const resp = await fetch(
        `${ONTOLOGY_API}/schema/${deleting.kind}/${encodeURIComponent(deleting.api_name)}`,
        { method: 'DELETE' },
      );
      if (!resp.ok) {
        let detail = `${resp.status}`;
        try { const j = await resp.json(); if (j?.detail) detail = j.detail; } catch { /* 非 JSON */ }
        throw new Error(detail);
      }
      setDeleting(null);
      reloadSchema();
    } catch (e) {
      setDeleteError(e instanceof Error ? e.message : String(e));
    } finally {
      setDeleteBusy(false);
    }
  }, [deleting, reloadSchema]);

  const { isAdmin } = useRole();

  // ── Link instance creation modal ──
  const [linkModal, setLinkModal] = useState(false);
  const [allObjects, setAllObjects] = useState<string[]>([]);
  const [linkForm, setLinkForm] = useState({ source: '', target: '', link_type: '' });
  const [linkSaving, setLinkSaving] = useState(false);
  const [linkError, setLinkError] = useState('');
  const [linkToast, setLinkToast] = useState('');

  const openLinkModal = useCallback(async () => {
    setLinkForm({ source: '', target: '', link_type: '' });
    setLinkError('');
    setLinkModal(true);
    try {
      const res = await fetch(`${ONTOLOGY_API}/objects`);
      const j = await res.json();
      const ids: string[] = (j.objects ?? j.data ?? []).map((o: Record<string, string>) => o.id ?? o.pk ?? '').filter(Boolean);
      setAllObjects(ids);
    } catch { setAllObjects([]); }
  }, []);

  const submitLinkInstance = useCallback(async () => {
    if (!linkForm.source || !linkForm.target || !linkForm.link_type) {
      setLinkError('请填写所有字段');
      return;
    }
    setLinkSaving(true);
    setLinkError('');
    try {
      const res = await fetch(`${ONTOLOGY_API}/instances/links`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(linkForm),
      });
      const j = await res.json();
      if (j.code !== 0) { setLinkError(j.message ?? '创建失败'); return; }
      setLinkModal(false);
      setLinkToast('关系实例已创建');
      setTimeout(() => setLinkToast(''), 3000);
    } catch (e) {
      setLinkError(String(e));
    } finally {
      setLinkSaving(false);
    }
  }, [linkForm]);

  const {
    graphData, loading: graphLoading, graphError, queryInstances,
  } = useOntologyGraph();

  // CosmosCanvas 自管高亮（focusedNodeId → 内部算 selections/actives），点击 toggle 焦点
  const [focusedNodeId, setFocusedNodeId] = useState<string | null>(null);

  const handleNodeClick = useCallback((nodeId: string | null) => {
    setFocusedNodeId((prev) => {
      const next = prev === nodeId ? null : nodeId;
      if (next) queryInstances(next);
      return next;
    });
  }, [queryInstances]);

  const filteredObjects = useMemo(() => {
    if (!schema) return [];
    const q = search.trim().toLowerCase();
    if (!q) return schema.object_types;
    return schema.object_types.filter(
      (o) =>
        o.api_name.toLowerCase().includes(q) ||
        o.display_name.includes(q) ||
        o.description.includes(q) ||
        (o.source_system ?? '').toLowerCase().includes(q),
    );
  }, [schema, search]);

  const filteredLinks = useMemo(() => {
    if (!schema) return [];
    const q = search.trim().toLowerCase();
    if (!q) return schema.link_types;
    return schema.link_types.filter(
      (l) =>
        l.api_name.toLowerCase().includes(q) ||
        l.display_name.includes(q) ||
        l.source.toLowerCase().includes(q) ||
        l.target.toLowerCase().includes(q),
    );
  }, [schema, search]);

  return (
    <PageTransition>
      <div className="pj-schema-page">

        <header className="pj-schema-header">
          <div className="pj-schema-header-left">
            <h1 className="pj-schema-title">本体 Schema 管理</h1>
            <div className="pj-schema-view-switch">
              <button
                type="button"
                className={`pj-schema-view-btn${viewMode === 'table' ? ' is-active' : ''}`}
                onClick={() => setViewMode('table')}
              >
                <LayoutList size={13} />
                表格
              </button>
              <button
                type="button"
                className={`pj-schema-view-btn${viewMode === 'graph' ? ' is-active' : ''}`}
                onClick={() => setViewMode('graph')}
              >
                <Network size={13} />
                图谱
              </button>
            </div>
          </div>

          <div className="pj-schema-header-right">
            {viewMode === 'graph' && (
              <>
                <div className="pj-dt-stat">
                  <GitBranch size={13} className="pj-dt-stat-icon" />
                  <span className="pj-dt-stat-label">节点</span>
                  <strong className="pj-dt-stat-value">{graphData.nodes.length}</strong>
                </div>
                <div className="pj-dt-stat">
                  <ArrowRightLeft size={13} className="pj-dt-stat-icon" />
                  <span className="pj-dt-stat-label">关系</span>
                  <strong className="pj-dt-stat-value">{graphData.edges.length}</strong>
                </div>
                <button
                  type="button"
                  onClick={() => setFocusedNodeId(null)}
                  className="pj-dt-clear-btn"
                  disabled={!focusedNodeId}
                >
                  <RotateCcw size={13} />
                  清除高亮
                </button>
              </>
            )}
            {viewMode === 'table' && schema && (
              <div className="pj-schema-meta-stats">
                <span>版本: <strong>{schema.version}</strong></span>
                <span>Object Types: <strong>{schema.object_types.length}</strong></span>
                <span>Link Types: <strong>{schema.link_types.length}</strong></span>
                <span>Action Types: <strong>{schema.action_type_count}</strong></span>
                <span>Interfaces: <strong>{schema.interface_count}</strong></span>
                <span>Functions: <strong>{schema.function_count}</strong></span>
                <span>Shared Properties: <strong>{schema.shared_property_count}</strong></span>
              </div>
            )}
            <button type="button" className="pj-dt-clear-btn" onClick={() => reloadSchema()}>
              <RefreshCw size={13} />
              刷新
            </button>
          </div>
        </header>

        {viewMode === 'table' && (
          <div className="pj-schema-body">
            {/* Tab 行 + 搜索框 合并 */}
            <div className="pj-schema-tabbar">
              <div className="pj-schema-tabs">
                <button
                  type="button"
                  className={`pj-schema-tab${schemaTab === 'object' ? ' is-active' : ''}`}
                  onClick={() => setSchemaTab('object')}
                >
                  <Activity size={13} />
                  Object Type 对象类型
                  {schema && <span className="pj-schema-tab-count">{schema.object_types.length}</span>}
                </button>
                <button
                  type="button"
                  className={`pj-schema-tab${schemaTab === 'link' ? ' is-active' : ''}`}
                  onClick={() => setSchemaTab('link')}
                >
                  <ArrowRightLeft size={13} />
                  Link Type 关系类型
                  {schema && <span className="pj-schema-tab-count">{schema.link_types.length}</span>}
                </button>
              </div>
              <div className="pj-schema-tabbar-right">
                <div className="pj-schema-search">
                  <Search size={13} className="pj-schema-search-icon" />
                  <input
                    type="text"
                    className="pj-schema-search-input"
                      placeholder="搜索 API / 名称 / 来源系统"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>
                {isAdmin && schemaTab === 'link' && (
                  <button
                    type="button"
                    className="pj-schema-add-btn"
                    style={{ marginRight: 4 }}
                    onClick={openLinkModal}
                  >
                    <Plus size={13} />
                    新建实例
                  </button>
                )}
                {isAdmin && (
                  <button
                    type="button"
                    className="pj-schema-add-btn"
                    onClick={() => openCreate(schemaTab)}
                  >
                    <Plus size={13} />
                    新增{schemaTab === 'object' ? '对象类型' : '关系类型'}
                  </button>
                )}
              </div>
            </div>

            {schemaLoading ? (
              <div className="pj-dt-state">
                <Loader2 size={20} className="pj-agent-thinking-icon" />
                <span>正在加载 Schema 数据…</span>
              </div>
            ) : schemaError ? (
              <div className="pj-dt-state">
                <Sparkles size={20} style={{ color: 'var(--warning-base)' }} />
                <div className="pj-dt-state-title">Schema 接口暂不可用</div>
                <p className="pj-dt-state-desc">{schemaError}</p>
              </div>
            ) : schemaTab === 'object' ? (
              <div className="pj-schema-table-wrap">
                <table className="pj-schema-table">
                  <thead>
                    <tr>
                      <th className="pj-schema-col-chevron" />
                      <th>API 名称</th>
                      <th>显示名称</th>
                      <th>来源系统</th>
                      <th>描述</th>
                      <th className="pj-schema-col-num">属性数</th>
                      <th>主键</th>
                      <th>实现接口</th>
                      <th className="pj-schema-col-actions">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredObjects.length === 0 ? (
                      <tr>
                        <td colSpan={9} className="pj-schema-empty-cell">无匹配结果</td>
                      </tr>
                    ) : (
                      filteredObjects.map((obj) => (
                        <ObjectTypeRow
                          key={obj.api_name}
                          obj={obj}
                          isAdmin={isAdmin}
                          onEdit={openEditObject}
                          onDelete={(o) => { setDeleteError(null); setDeleting({ kind: 'object', api_name: o.api_name, label: o.display_name || o.api_name }); }}
                        />
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="pj-schema-table-wrap">
                <table className="pj-schema-table">
                  <thead>
                    <tr>
                      <th>API 名称</th>
                      <th>显示名称</th>
                      <th>描述</th>
                      <th>源对象</th>
                      <th>目标对象</th>
                      <th>基数</th>
                      <th className="pj-schema-col-actions">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredLinks.length === 0 ? (
                      <tr>
                        <td colSpan={7} className="pj-schema-empty-cell">无匹配结果</td>
                      </tr>
                    ) : (
                      filteredLinks.map((link) => (
                        <tr key={link.api_name} className="pj-schema-row">
                          <td className="pj-schema-col-api">{link.api_name}</td>
                          <td className="pj-schema-col-display">{link.display_name}</td>
                          <td className="pj-schema-col-desc">{link.description}</td>
                          <td><span className="pj-schema-obj-ref">{link.source}</span></td>
                          <td><span className="pj-schema-obj-ref">{link.target}</span></td>
                          <td><span className="pj-schema-cardinality">{link.cardinality}</span></td>
                          <td className="pj-schema-col-actions">
                            {isAdmin && (
                              <>
                                <button
                                  type="button"
                                  className="pj-schema-row-action"
                                  title="编辑"
                                  onClick={() => openEditLink(link)}
                                >
                                  <Pencil size={13} />
                                </button>
                                <button
                                  type="button"
                                  className="pj-schema-row-action pj-schema-row-action--danger"
                                  title="删除"
                                  onClick={() => { setDeleteError(null); setDeleting({ kind: 'link', api_name: link.api_name, label: link.display_name || link.api_name }); }}
                                >
                                  <Trash2 size={13} />
                                </button>
                              </>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {viewMode === 'graph' && (
          <div className="pj-dt-body">
            {graphLoading ? (
              <div className="pj-dt-state">
                <Loader2 size={20} className="pj-agent-thinking-icon" />
                <span>正在加载图谱数据…</span>
              </div>
            ) : graphError ? (
              <div className="pj-dt-state">
                <Sparkles size={20} style={{ color: 'var(--warning-base)' }} />
                <div className="pj-dt-state-title">图谱接口暂不可用</div>
                <p className="pj-dt-state-desc">{graphError}</p>
              </div>
            ) : (
              <CosmosCanvas
                nodes={graphData.nodes as unknown as CosmosNode[]}
                edges={graphData.edges as unknown as CosmosEdge[]}
                criticalPaths={[]}
                focusedNodeId={focusedNodeId}
                onNodeClick={handleNodeClick}
                showEdgeLabels
              />
            )}
          </div>
        )}

        {modal && (
          <SchemaEditModal
            kind={modal.kind}
            mode={modal.mode}
            initialObject={modal.obj}
            initialLink={modal.link}
            onClose={() => setModal(null)}
            onSaved={() => reloadSchema()}
          />
        )}

        {deleting && (
          <div className="pj-hv3-card-modal-mask" onClick={() => !deleteBusy && setDeleting(null)}>
            <div className="pj-hv3-card-modal pj-schema-modal" onClick={(e) => e.stopPropagation()}>
              <h3 className="pj-hv3-card-modal-title">删除确认</h3>
              <p className="pj-hv3-card-modal-prompt">
                确定删除{deleting.kind === 'object' ? '对象类型' : '关系类型'}
                <strong>「{deleting.label}」</strong>？
                {deleting.kind === 'object' && '若该类型下仍有实例，将被拒绝。'}
                此操作为软删除，可恢复（不改动基线 schema）。
              </p>
              {deleteError && <p className="pj-schema-form-error">{deleteError}</p>}
              <div className="pj-hv3-card-modal-actions">
                <button type="button" className="pj-hv3-card-modal-cancel" onClick={() => setDeleting(null)} disabled={deleteBusy}>
                  取消
                </button>
                <button type="button" className="pj-hv3-card-modal-confirm" onClick={confirmDelete} disabled={deleteBusy}>
                  {deleteBusy && <Loader2 size={13} className="pj-agent-thinking-icon" />}
                  确认删除
                </button>
              </div>
            </div>
          </div>
        )}

      </div>

      {/* Link instance creation modal */}
      {linkModal && createPortal(
        <div className="pj-hv3-card-modal-mask" onClick={() => setLinkModal(false)}>
          <div className="pj-hv3-card-modal pj-rules-modal" onClick={e => e.stopPropagation()}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
              <h3 className="pj-hv3-card-modal-title" style={{ margin: 0 }}>新建关系实例</h3>
              <button className="pj-icon-btn" onClick={() => setLinkModal(false)}><X size={16} /></button>
            </div>
            <div className="pj-schema-form">
              {(['source', 'target'] as const).map(field => (
                <ObjectCombobox
                  key={field}
                  label={field === 'source' ? '源对象' : '目标对象'}
                  value={linkForm[field]}
                  options={allObjects}
                  onChange={v => setLinkForm(f => ({ ...f, [field]: v }))}
                />
              ))}
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">关系类型</span>
                <select className="pj-schema-field-input pj-rules-select" value={linkForm.link_type}
                  onChange={e => setLinkForm(f => ({ ...f, link_type: e.target.value }))}>
                  <option value="">— 选择关系类型 —</option>
                  {(schema?.link_types ?? []).map(lt => (
                    <option key={lt.api_name} value={lt.api_name}>{lt.api_name} · {lt.display_name}</option>
                  ))}
                </select>
              </label>
              {linkError && <div className="pj-schema-form-error">{linkError}</div>}
            </div>
            <div className="pj-hv3-card-modal-actions" style={{ marginTop: 16 }}>
              <button type="button" className="pj-hv3-card-modal-cancel" onClick={() => setLinkModal(false)} disabled={linkSaving}>取消</button>
              <button type="button" className="pj-schema-modal-confirm" onClick={submitLinkInstance} disabled={linkSaving}>
                {linkSaving && <Loader2 size={13} className="pj-spin" style={{ marginRight: 4 }} />}
                创建
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}

      {linkToast && <div className="pj-toast">{linkToast}</div>}
    </PageTransition>
  );
}
