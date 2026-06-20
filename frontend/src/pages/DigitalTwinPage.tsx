import { useState, useCallback, useMemo } from 'react';
import {
  Activity, ArrowRightLeft, ChevronDown, ChevronRight, GitBranch,
  LayoutList, Loader2, Network, RefreshCw, RotateCcw, Search, Sparkles,
} from 'lucide-react';
import KnowledgeGraph from '@/components/graph/KnowledgeGraph';
import GraphToggle, { VIEW_CONFIGS } from '@/components/graph/GraphToggle';
import PageTransition from '@/components/layout/PageTransition';
import { useAppContext } from '@/context/AppContext';
import { useOntologyGraph } from '@/hooks/useOntologyGraph';
import { useOntologySchema } from '@/hooks/useOntologySchema';
import type { ObjectTypeDef, ToolBinding } from '@/hooks/useOntologySchema';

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

function ObjectTypeRow({ obj }: { obj: ObjectTypeDef }) {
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
      </tr>
      {expanded && (
        <tr className="pj-schema-expand-row">
          <td colSpan={8} className="pj-schema-expand-cell">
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

  const { schema, loading: schemaLoading, error: schemaError } = useOntologySchema();
  const { graphViewId, setGraphViewId } = useAppContext();
  const viewConfig = VIEW_CONFIGS[graphViewId];

  const {
    graphData, loading: graphLoading, graphError,
    selections, actives,
    highlightNodeWithNeighbors, clearHighlight, queryInstances,
  } = useOntologyGraph();

  const [, setSelectedNodeId] = useState<string | null>(null);

  const handleNodeClick = useCallback((nodeId: string) => {
    if (selections.includes(nodeId)) {
      clearHighlight();
      setSelectedNodeId(null);
    } else {
      highlightNodeWithNeighbors(nodeId);
      setSelectedNodeId(nodeId);
      queryInstances(nodeId);
    }
  }, [selections, clearHighlight, highlightNodeWithNeighbors, queryInstances]);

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
                <GraphToggle viewId={graphViewId} onToggle={setGraphViewId} />
                <button
                  type="button"
                  onClick={() => { clearHighlight(); setSelectedNodeId(null); }}
                  className="pj-dt-clear-btn"
                  disabled={selections.length === 0}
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
            <button type="button" className="pj-dt-clear-btn">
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
              <div className="pj-schema-search">
                <Search size={13} className="pj-schema-search-icon" />
                <input
                  type="text"
                  className="pj-schema-search-input"
                  placeholder="搜索 API 名称、显示名称、来源系统…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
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
                    </tr>
                  </thead>
                  <tbody>
                    {filteredObjects.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="pj-schema-empty-cell">无匹配结果</td>
                      </tr>
                    ) : (
                      filteredObjects.map((obj) => (
                        <ObjectTypeRow key={obj.api_name} obj={obj} />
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
                    </tr>
                  </thead>
                  <tbody>
                    {filteredLinks.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="pj-schema-empty-cell">无匹配结果</td>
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
              <KnowledgeGraph
                nodes={graphData.nodes}
                edges={graphData.edges}
                selections={selections}
                actives={actives}
                layoutType={viewConfig.layout}
                enableClustering={viewConfig.clustering}
                onNodeClick={handleNodeClick}
              />
            )}
          </div>
        )}

      </div>
    </PageTransition>
  );
}
