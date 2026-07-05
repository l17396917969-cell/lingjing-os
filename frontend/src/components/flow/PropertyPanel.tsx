/**
 * PropertyPanel — right-side property editor for selected nodes/edges.
 *
 * Node modes: action, connector (with config tab), sub_flow (with flow picker),
 *             set_variable, start (name only), end (name only).
 * Edge mode: label, condition, order (drag-sortable).
 */
import { useState, useEffect, useCallback } from 'react'
import type { Node, Edge } from '@xyflow/react'
import { Plus, Trash2 } from 'lucide-react'
import type { FlowNodeDef, FlowEdgeDef, FlowConnectorConfig, ParamDef } from './types'

const PARAM_TYPES: NonNullable<ParamDef['type']>[] = ['text', 'number', 'boolean', 'date', 'object_array']

const fieldStyle: React.CSSProperties = {
  background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
  borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
  color: 'var(--theme-text-primary)',
}

/** Normalize inputs (ParamDef[] | Record) to a ParamDef[] for editing. */
function toParamList(inputs: FlowNodeDef['inputs']): ParamDef[] {
  if (Array.isArray(inputs)) return inputs
  if (inputs && typeof inputs === 'object') {
    return Object.entries(inputs).map(([name, source]) => ({ name, source: String(source) }))
  }
  return []
}

interface PropertyPanelProps {
  selectedNode: Node | null
  selectedEdge: Edge | null
  workflows: { workflow_id: string; name: string }[]  // for sub_flow picker
  onNodeUpdate: (nodeId: string, data: Partial<FlowNodeDef>) => void
  onEdgeUpdate: (edgeId: string, data: Partial<FlowEdgeDef>) => void
}

export default function PropertyPanel({
  selectedNode,
  selectedEdge,
  workflows,
  onNodeUpdate,
  onEdgeUpdate,
}: PropertyPanelProps) {
  const [nodeData, setNodeData] = useState<FlowNodeDef | null>(null)
  const [edgeData, setEdgeData] = useState<FlowEdgeDef | null>(null)
  const [activeTab, setActiveTab] = useState<'general' | 'connector'>('general')
  const [validationMsg, setValidationMsg] = useState<string>('')

  useEffect(() => {
    if (selectedNode) {
      setNodeData(selectedNode.data as unknown as FlowNodeDef)
      setEdgeData(null)
      setActiveTab('general')
    } else if (selectedEdge) {
      setEdgeData(selectedEdge.data as unknown as FlowEdgeDef)
      setNodeData(null)
    }
  }, [selectedNode, selectedEdge])

  const commitNode = useCallback(
    (patch: Partial<FlowNodeDef>) => {
      if (!selectedNode || !nodeData) return
      const updated = { ...nodeData, ...patch }
      setNodeData(updated)
      onNodeUpdate(selectedNode.id, updated)
    },
    [selectedNode, nodeData, onNodeUpdate],
  )

  const commitEdge = useCallback(
    (patch: Partial<FlowEdgeDef>) => {
      if (!selectedEdge || !edgeData) return
      const updated = { ...edgeData, ...patch }
      setEdgeData(updated)
      onEdgeUpdate(selectedEdge.id, updated)
    },
    [selectedEdge, edgeData, onEdgeUpdate],
  )

  const handleConnectorValidate = async () => {
    if (!nodeData?.connector_config) return
    try {
      const resp = await fetch('/orchestrator/connector/validate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(nodeData.connector_config),
      })
      const result = await resp.json()
      if (resp.ok) {
        setValidationMsg('✓ ' + result.message)
      } else {
        setValidationMsg('✗ ' + (result.detail?.errors || []).join('; '))
      }
    } catch {
      setValidationMsg('✗ 请求失败')
    }
    setTimeout(() => setValidationMsg(''), 4000)
  }

  // ── Node editing ──
  if (nodeData && selectedNode) {
    const nt = nodeData.type
    const isSpecial = nt === 'start' || nt === 'end'

    return (
      <div
        className="flex flex-col gap-3 p-4 rounded-xl border text-xs"
        style={{
          background: 'color-mix(in srgb, var(--bg-card) 90%, transparent)',
          borderColor: 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
          color: 'var(--theme-text-primary)',
        }}
      >
        <h4
          className="font-semibold text-sm"
          style={{ color: 'var(--theme-text-primary)' }}
        >
          节点属性
        </h4>

        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--theme-text-secondary)' }}>名称</span>
          <input
            value={nodeData.name}
            onChange={(e) => commitNode({ name: e.target.value })}
            className="property-panel-input px-2 py-1 rounded border text-xs"
            style={{
              background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
              borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
              color: 'var(--theme-text-primary)',
            }}
          />
        </label>

        {!isSpecial && (
          <label className="flex flex-col gap-1">
            <span style={{ color: 'var(--theme-text-secondary)' }}>类型</span>
            <select
              value={nt}
              onChange={(e) => commitNode({ type: e.target.value as FlowNodeDef['type'] })}
              className="property-panel-input px-2 py-1 rounded border text-xs"
              style={{
                background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
                borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
                color: 'var(--theme-text-primary)',
              }}
            >
              <option value="action">动作</option>
              <option value="connector">连接器</option>
              <option value="sub_flow">子流程</option>
              <option value="set_variable">赋值</option>
            </select>
          </label>
        )}

        {nt === 'action' && (
          <label className="flex flex-col gap-1">
            <span style={{ color: 'var(--theme-text-secondary)' }}>动作</span>
            <input
              value={nodeData.action || ''}
              onChange={(e) => commitNode({ action: e.target.value })}
              className="property-panel-input px-2 py-1 rounded border text-xs"
              style={{
                background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
                borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
                color: 'var(--theme-text-primary)',
              }}
              placeholder="build_receipt / eval_condition"
            />
          </label>
        )}

        {nt === 'connector' && (
          <>
            <div className="flex gap-1 mb-1">
              <button
                onClick={() => setActiveTab('general')}
                className="px-2 py-0.5 rounded text-xs"
                style={{
                  background: activeTab === 'general'
                    ? 'var(--theme-primary)'
                    : 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
                  color: activeTab === 'general' ? 'var(--color-text-on-primary, #fff)' : 'var(--theme-text-primary)',
                }}
              >
                基本
              </button>
              <button
                onClick={() => setActiveTab('connector')}
                className="px-2 py-0.5 rounded text-xs"
                style={{
                  background: activeTab === 'connector'
                    ? 'var(--theme-primary)'
                    : 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
                  color: activeTab === 'connector' ? 'var(--color-text-on-primary, #fff)' : 'var(--theme-text-primary)',
                }}
              >
                连接器配置
              </button>
            </div>

            {activeTab === 'general' && (
              <label className="flex flex-col gap-1">
                <span style={{ color: 'var(--theme-text-secondary)' }}>连接器 (ref)</span>
                <input
                  value={nodeData.ref || ''}
                  onChange={(e) => commitNode({ ref: e.target.value })}
                  className="property-panel-input px-2 py-1 rounded border text-xs"
                  style={{
                    background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
                    borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
                    color: 'var(--theme-text-primary)',
                  }}
                  placeholder="oracle_po_query"
                />
              </label>
            )}

            {activeTab === 'connector' && (
              <ConnectorConfigForm
                config={nodeData.connector_config}
                onChange={(c) => commitNode({ connector_config: c })}
                onValidate={handleConnectorValidate}
                validationMsg={validationMsg}
              />
            )}
          </>
        )}

        {nt === 'sub_flow' && (
          <label className="flex flex-col gap-1">
            <span style={{ color: 'var(--theme-text-secondary)' }}>目标流程</span>
            <select
              value={nodeData.target_workflow_id || ''}
              onChange={(e) => commitNode({ target_workflow_id: e.target.value })}
              className="property-panel-input px-2 py-1 rounded border text-xs"
              style={{
                background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
                borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
                color: 'var(--theme-text-primary)',
              }}
            >
              <option value="">-- 选择流程 --</option>
              {workflows.map((w) => (
                <option key={w.workflow_id} value={w.workflow_id}>
                  {w.name} ({w.workflow_id})
                </option>
              ))}
            </select>
          </label>
        )}

        {!isSpecial && (
          <ParamListEditor
            params={toParamList(nodeData.inputs)}
            onChange={(list) => commitNode({ inputs: list })}
          />
        )}
      </div>
    )
  }

  // ── Edge editing ──
  if (edgeData && selectedEdge) {
    return (
      <div
        className="flex flex-col gap-3 p-4 rounded-xl border text-xs"
        style={{
          background: 'color-mix(in srgb, var(--bg-card) 90%, transparent)',
          borderColor: 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
          color: 'var(--theme-text-primary)',
        }}
      >
        <h4
          className="font-semibold text-sm"
          style={{ color: 'var(--theme-text-primary)' }}
        >
          连线属性
        </h4>

        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--theme-text-secondary)' }}>标签</span>
          <input
            value={edgeData.label || ''}
            onChange={(e) => commitEdge({ label: e.target.value })}
            className="property-panel-input px-2 py-1 rounded border text-xs"
            style={{
              background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
              borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
              color: 'var(--theme-text-primary)',
            }}
          />
        </label>

        <div className="flex flex-col gap-1">
          <span style={{ color: 'var(--theme-text-secondary)' }}>分支条件</span>
          <ConditionBuilder
            value={edgeData.condition}
            onChange={(cond) => commitEdge({ condition: cond })}
          />
        </div>

        <div className="flex items-center gap-2">
          <span style={{ color: 'var(--theme-text-secondary)' }}>
            顺序: {edgeData.order}
          </span>
          <button
            onClick={() => commitEdge({ order: Math.max(0, (edgeData.order || 0) - 1) })}
            className="px-2 py-0.5 rounded text-xs"
            style={{
              background: 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
              color: 'var(--theme-text-primary)',
            }}
          >
            ▲
          </button>
          <button
            onClick={() => commitEdge({ order: (edgeData.order || 0) + 1 })}
            className="px-2 py-0.5 rounded text-xs"
            style={{
              background: 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
              color: 'var(--theme-text-primary)',
            }}
          >
            ▼
          </button>
        </div>
        <p style={{ color: 'var(--theme-text-secondary)', fontSize: '10px' }}>
          按顺序匹配，首个为真即执行
        </p>
      </div>
    )
  }

  // ── Nothing selected ──
  return (
    <div
      className="flex items-center justify-center p-4 rounded-xl border text-xs"
      style={{
        background: 'color-mix(in srgb, var(--bg-card) 80%, transparent)',
        borderColor: 'color-mix(in srgb, var(--theme-primary) 8%, transparent)',
        color: 'var(--theme-text-secondary)',
      }}
    >
      点击节点或连线编辑属性
    </div>
  )
}

// ── Connector config sub-form ──

function ConnectorConfigForm({
  config,
  onChange,
  onValidate,
  validationMsg,
}: {
  config?: FlowConnectorConfig
  onChange: (c: FlowConnectorConfig) => void
  onValidate: () => void
  validationMsg: string
}) {
  const c = config || { connector_type: 'sql' as const, timeout_ms: 5000, retry_count: 0, method_id: '' }

  const update = (patch: Partial<FlowConnectorConfig>) => onChange({ ...c, ...patch })

  return (
    <div className="flex flex-col gap-2">
      <label className="flex flex-col gap-1">
        <span style={{ color: 'var(--theme-text-secondary)' }}>连接类型</span>
        <select
          value={c.connector_type}
          onChange={(e) => update({ connector_type: e.target.value as 'sql' | 'rest_api' })}
          className="property-panel-input px-2 py-1 rounded border text-xs"
          style={{
            background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
            borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
            color: 'var(--theme-text-primary)',
          }}
        >
          <option value="sql">SQL</option>
          <option value="rest_api">REST API</option>
        </select>
      </label>

      <label className="flex flex-col gap-1">
        <span style={{ color: 'var(--theme-text-secondary)' }}>超时 (ms)</span>
        <input
          type="number"
          value={c.timeout_ms}
          onChange={(e) => update({ timeout_ms: Number(e.target.value) })}
          className="property-panel-input px-2 py-1 rounded border text-xs"
          style={{
            background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
            borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
            color: 'var(--theme-text-primary)',
          }}
        />
      </label>

      <label className="flex flex-col gap-1">
        <span style={{ color: 'var(--theme-text-secondary)' }}>重试次数</span>
        <input
          type="number"
          value={c.retry_count}
          onChange={(e) => update({ retry_count: Number(e.target.value) })}
          className="property-panel-input px-2 py-1 rounded border text-xs"
          style={{
            background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
            borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
            color: 'var(--theme-text-primary)',
          }}
        />
      </label>

      <label className="flex flex-col gap-1">
        <span style={{ color: 'var(--theme-text-secondary)' }}>方法 ID</span>
        <input
          value={c.method_id || ''}
          onChange={(e) => update({ method_id: e.target.value })}
          className="property-panel-input px-2 py-1 rounded border text-xs"
          style={{
            background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
            borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
            color: 'var(--theme-text-primary)',
          }}
          placeholder="query_po_status"
        />
      </label>

      <button
        onClick={onValidate}
        className="px-3 py-1.5 rounded text-xs font-medium mt-1"
        style={{
          background: 'var(--theme-primary)',
          color: 'var(--color-text-on-primary, #fff)',
        }}
      >
        配置校验
      </button>

      {validationMsg && (
        <p
          className="text-[11px] mt-1"
          style={{
            color: validationMsg.startsWith('✓') ? 'var(--success-base)' : 'var(--error-base)',
          }}
        >
          {validationMsg}
        </p>
      )}
    </div>
  )
}

// ── ParamDef list editor ──
// Edits node.inputs as ParamDef rows: name / type / source / default.

function ParamListEditor({
  params,
  onChange,
}: {
  params: ParamDef[]
  onChange: (list: ParamDef[]) => void
}) {
  const add = () => onChange([...params, { name: '', type: 'text', source: '', default: '' }])
  const remove = (i: number) => onChange(params.filter((_, idx) => idx !== i))
  const update = (i: number, patch: Partial<ParamDef>) =>
    onChange(params.map((p, idx) => (idx === i ? { ...p, ...patch } : p)))

  return (
    <div className="flex flex-col gap-2 pt-2 mt-1 border-t" style={{ borderColor: 'color-mix(in srgb, var(--theme-primary) 10%, transparent)' }}>
      <div className="flex items-center gap-1">
        <span className="flex-1" style={{ color: 'var(--theme-text-secondary)' }}>入参 (inputs)</span>
        <button
          onClick={add}
          className="flex items-center justify-center w-5 h-5 rounded"
          style={{ background: 'color-mix(in srgb, var(--theme-primary) 12%, transparent)', color: 'var(--theme-primary)' }}
          title="新增入参"
        >
          <Plus className="w-3 h-3" />
        </button>
      </div>

      {params.length === 0 && (
        <p className="text-[10px]" style={{ color: 'var(--theme-text-secondary)' }}>
          暂无入参。source 用 {'${节点.字段}'} 引用上游输出
        </p>
      )}

      {params.map((p, i) => (
        <div
          key={i}
          className="flex flex-col gap-1 p-2 rounded-lg"
          style={{ background: 'color-mix(in srgb, var(--theme-primary) 4%, transparent)' }}
        >
          <div className="flex items-center gap-1">
            <input
              value={p.name}
              onChange={(e) => update(i, { name: e.target.value })}
              placeholder="参数名"
              className="property-panel-input flex-1 min-w-0 px-1.5 py-1 rounded border text-[11px]"
              style={fieldStyle}
            />
            <select
              value={p.type || 'text'}
              onChange={(e) => update(i, { type: e.target.value as ParamDef['type'] })}
              className="px-1 py-1 rounded border text-[11px]"
              style={fieldStyle}
            >
              {PARAM_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
            <button
              onClick={() => remove(i)}
              className="shrink-0 flex items-center justify-center w-5 h-5 rounded"
              style={{ color: 'var(--error-base)' }}
              title="删除"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          </div>
          <input
            value={p.source || ''}
            onChange={(e) => update(i, { source: e.target.value })}
            placeholder="来源 ${start.po_id}"
            className="property-panel-input px-1.5 py-1 rounded border text-[11px] font-mono"
            style={fieldStyle}
          />
          <input
            value={p.default == null ? '' : String(p.default)}
            onChange={(e) => update(i, { default: e.target.value })}
            placeholder="默认值（source 为空时用）"
            className="px-1.5 py-1 rounded border text-[11px]"
            style={fieldStyle}
          />
        </div>
      ))}
    </div>
  )
}

// ── Condition builder (and / or combinator) ──
// Produces engine-compatible strings: rows joined by && (AND) or || (OR).
// Engine (engine.py _eval_condition) executes both operators for real.
// Complex expressions fall back to a raw text field.

type CondRow = { variable: string; op: string; value: string }
const COND_OPS = ['>', '<', '>=', '<=', '==', '!=']

function parseCondition(cond?: string): { logic: '&&' | '||'; rows: CondRow[]; raw: string | null } {
  if (!cond || !cond.trim()) return { logic: '&&', rows: [{ variable: '', op: '>', value: '' }], raw: null }
  const logic: '&&' | '||' = cond.includes('||') ? '||' : '&&'
  // Mixed && and || can't be represented by a single logic toggle → raw mode
  if (cond.includes('&&') && cond.includes('||')) return { logic, rows: [], raw: cond }
  const segs = cond.split(logic).map((s) => s.trim()).filter(Boolean)
  const rows: CondRow[] = []
  for (const seg of segs) {
    const m = seg.match(/^(\S+)\s*(>=|<=|!=|==|>|<)\s*(.+)$/)
    if (!m) return { logic, rows: [], raw: cond } // unparseable → raw mode
    rows.push({ variable: m[1], op: m[2], value: m[3].trim() })
  }
  return { logic, rows, raw: null }
}

function buildCondition(logic: '&&' | '||', rows: CondRow[]): string | undefined {
  const parts = rows
    .filter((r) => r.variable.trim() && r.value.trim())
    .map((r) => `${r.variable.trim()} ${r.op} ${r.value.trim()}`)
  if (parts.length === 0) return undefined
  return parts.join(` ${logic} `)
}

function ConditionBuilder({
  value,
  onChange,
}: {
  value?: string
  onChange: (cond: string | undefined) => void
}) {
  const parsed = parseCondition(value)
  const [rawMode, setRawMode] = useState(parsed.raw !== null)
  const [logic, setLogic] = useState<'&&' | '||'>(parsed.logic)
  const [rows, setRows] = useState<CondRow[]>(parsed.raw !== null ? [] : parsed.rows)

  // Re-sync when a different edge is selected
  useEffect(() => {
    const p = parseCondition(value)
    setRawMode(p.raw !== null)
    setLogic(p.logic)
    setRows(p.raw !== null ? [] : p.rows)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value])

  const commit = (nextLogic: '&&' | '||', nextRows: CondRow[]) => {
    setLogic(nextLogic)
    setRows(nextRows)
    onChange(buildCondition(nextLogic, nextRows))
  }

  if (rawMode) {
    return (
      <div className="flex flex-col gap-1">
        <input
          value={value || ''}
          onChange={(e) => onChange(e.target.value || undefined)}
          placeholder="days_overdue > 0 && status == open"
          className="property-panel-input px-2 py-1 rounded border text-[11px] font-mono"
          style={fieldStyle}
        />
        <button
          onClick={() => { const p = parseCondition(value); setRawMode(false); setLogic(p.logic); setRows(p.rows.length ? p.rows : [{ variable: '', op: '>', value: '' }]) }}
          className="self-start text-[10px] underline"
          style={{ color: 'var(--theme-primary)' }}
        >
          切换可视化编辑
        </button>
      </div>
    )
  }

  const add = () => commit(logic, [...rows, { variable: '', op: '>', value: '' }])
  const remove = (i: number) => commit(logic, rows.filter((_, idx) => idx !== i))
  const update = (i: number, patch: Partial<CondRow>) =>
    commit(logic, rows.map((r, idx) => (idx === i ? { ...r, ...patch } : r)))

  return (
    <div className="flex flex-col gap-1.5">
      {rows.length > 1 && (
        <div className="flex items-center gap-1">
          <span className="text-[10px]" style={{ color: 'var(--theme-text-secondary)' }}>组合逻辑</span>
          <div className="flex rounded overflow-hidden border" style={{ borderColor: 'color-mix(in srgb, var(--theme-primary) 20%, transparent)' }}>
            {(['&&', '||'] as const).map((lg) => (
              <button
                key={lg}
                onClick={() => commit(lg, rows)}
                className="px-2 py-0.5 text-[10px] font-medium"
                style={{
                  background: logic === lg ? 'var(--theme-primary)' : 'transparent',
                  color: logic === lg ? 'var(--color-text-on-primary, #fff)' : 'var(--theme-text-secondary)',
                }}
              >
                {lg === '&&' ? '且 AND' : '或 OR'}
              </button>
            ))}
          </div>
        </div>
      )}

      {rows.map((r, i) => (
        <div key={i} className="flex items-center gap-1">
          <input
            value={r.variable}
            onChange={(e) => update(i, { variable: e.target.value })}
            placeholder="变量"
            className="property-panel-input flex-1 min-w-0 px-1.5 py-1 rounded border text-[11px] font-mono"
            style={fieldStyle}
          />
          <select
            value={r.op}
            onChange={(e) => update(i, { op: e.target.value })}
            className="px-1 py-1 rounded border text-[11px]"
            style={fieldStyle}
          >
            {COND_OPS.map((op) => (
              <option key={op} value={op}>{op}</option>
            ))}
          </select>
          <input
            value={r.value}
            onChange={(e) => update(i, { value: e.target.value })}
            placeholder="值"
            className="property-panel-input w-14 min-w-0 px-1.5 py-1 rounded border text-[11px] font-mono"
            style={fieldStyle}
          />
          {rows.length > 1 && (
            <button
              onClick={() => remove(i)}
              className="shrink-0 flex items-center justify-center w-5 h-5 rounded"
              style={{ color: 'var(--error-base)' }}
              title="删除条件"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          )}
        </div>
      ))}

      <div className="flex items-center gap-2">
        <button
          onClick={add}
          className="flex items-center gap-0.5 text-[10px]"
          style={{ color: 'var(--theme-primary)' }}
        >
          <Plus className="w-3 h-3" />加条件
        </button>
        <button
          onClick={() => setRawMode(true)}
          className="text-[10px] underline ml-auto"
          style={{ color: 'var(--theme-text-secondary)' }}
        >
          手写表达式
        </button>
      </div>
      <p className="text-[10px]" style={{ color: 'var(--theme-text-secondary)' }}>
        留空 = 无条件边（默认走向）
      </p>
    </div>
  )
}
