/**
 * FlowExecutionView — read-only DAG flow visualization.
 * Renders a ReactFlow canvas. No custom chrome — matches FlowEditorPage preview.
 */
import { useMemo, useState, useCallback, memo } from 'react'
import {
  ReactFlow,
  Background,
  Controls,
  ReactFlowProvider,
  type Node,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import FlowNodeComponent from './FlowNode'
import { layoutFlow } from './layout'
import type { FlowDefinition, EngineStep, StepStatus, ExecutionReport, NodeDetail } from './types'

interface FlowExecutionViewProps {
  flow: FlowDefinition
  steps?: EngineStep[]
  report?: ExecutionReport
}

const STATUS_LABEL: Record<string, string> = {
  completed: '已完成', failed: '失败', running: '执行中', skipped: '未走到', pending: '待命',
}

const FIELD_LABEL: Record<string, string> = {
  proposal_id: '处置单号', po_id: '采购订单', po_reference: '订单编号',
  supplier_name: '供应商', supplier_on_time_rate: '供应商准时率',
  part_name: '物料名称', days_overdue: '逾期天数',
  quantity: '数量', unit_price: '单价', total_amount: '总金额',
  estimated_delivery: '预计到货', status: '状态',
  mo_count: '在制工单数', completeness: '齐套率',
  route_id: '工艺路线', route_name: '路线名称', new_version: '新版本号',
  recommendation: '处置建议', reason: '原因',
  equipment_id: '设备编号', name: '设备名称', calibration_due: '校准到期日',
  person_name: '人员', remaining_days: '剩余天数', permission_id: '权限编号',
}

function fmtFields(obj: Record<string, unknown>): [string, string][] {
  if (!obj) return []
  const pairs: [string, string][] = []
  for (const [k, v] of Object.entries(obj)) {
    if (k.startsWith('_')) continue
    const label = FIELD_LABEL[k] || k
    const val = typeof v === 'object' ? JSON.stringify(v) : String(v ?? '—')
    pairs.push([label, val])
  }
  return pairs
}

function NodeDetailCard({ detail, x, y }: { detail: NodeDetail; x: number; y: number }) {
  const statusColor =
    detail.status === 'completed' ? 'var(--success-base)'
    : detail.status === 'failed' ? 'var(--error-base)'
    : detail.status === 'running' ? 'var(--theme-primary)'
    : 'var(--theme-text-tertiary, #94a3b8)'

  const inputFields = fmtFields(detail.input)
  const outputFields = fmtFields(detail.output)

  return (
    <div
      className="fixed z-50 pointer-events-none rounded-lg border p-3 text-[11px] shadow-xl max-w-xs"
      style={{
        left: Math.min(x + 12, window.innerWidth - 300),
        top: Math.min(y + 12, window.innerHeight - 300),
        background: 'var(--bg-card-solid, #fff)',
        borderColor: 'color-mix(in srgb, var(--theme-primary) 30%, transparent)',
        color: 'var(--theme-text-primary)',
      }}
    >
      <div className="flex items-center gap-2 mb-1.5">
        <span className="font-semibold">{detail.node_name || detail.node_id}</span>
        <span className="ml-auto px-1.5 py-0.5 rounded text-[10px]" style={{ background: `color-mix(in srgb, ${statusColor} 18%, transparent)`, color: statusColor }}>
          {STATUS_LABEL[detail.status] || detail.status}
        </span>
      </div>
      <div className="text-[10px] mb-2" style={{ color: 'var(--theme-text-tertiary, #94a3b8)' }}>
        {detail.node_type} · {detail.duration_ms}ms
      </div>
      {detail.error && (
        <div className="mb-1.5 px-1.5 py-1 rounded text-[10px]" style={{ background: 'color-mix(in srgb, var(--error-base) 15%, transparent)', color: 'var(--error-base)' }}>
          {detail.error}
        </div>
      )}
      {inputFields.length > 0 && (
        <div className="mb-1.5">
          <div className="text-[10px] mb-1" style={{ color: 'var(--theme-text-tertiary, #94a3b8)' }}>输入</div>
          <div className="space-y-0.5">
            {inputFields.map(([k, v]) => (
              <div key={k} className="flex gap-2">
                <span className="shrink-0 text-[10px]" style={{ color: 'var(--theme-text-tertiary, #94a3b8)' }}>{k}</span>
                <span className="text-[10px] break-all" style={{ color: 'var(--theme-text-secondary)' }}>{v}</span>
              </div>
            ))}
          </div>
        </div>
      )}
      {outputFields.length > 0 && (
        <div>
          <div className="text-[10px] mb-1" style={{ color: 'var(--theme-text-tertiary, #94a3b8)' }}>输出</div>
          <div className="space-y-0.5">
            {outputFields.map(([k, v]) => (
              <div key={k} className="flex gap-2">
                <span className="shrink-0 text-[10px]" style={{ color: 'var(--theme-text-tertiary, #94a3b8)' }}>{k}</span>
                <span className="text-[10px] break-all" style={{ color: 'var(--theme-text-secondary)' }}>{v}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

const FlowExecutionViewInner = memo(function FlowExecutionViewInner({ flow, steps = [], report }: FlowExecutionViewProps) {
  const [hovered, setHovered] = useState<{ detail: NodeDetail; x: number; y: number } | null>(null)

  const detailMap = useMemo<Record<string, NodeDetail>>(() => {
    const map: Record<string, NodeDetail> = {}
    for (const d of report?.node_details ?? []) map[d.node_id] = d
    return map
  }, [report])

  const statusMap = useMemo<Record<string, StepStatus>>(() => {
    const map: Record<string, StepStatus> = {}
    // start nodes are always completed (event already triggered)
    for (const n of flow.nodes) {
      if (n.type === 'start') map[n.id] = 'completed'
    }
    if (steps.length > 0) {
      for (const s of steps) map[s.node_id] = s.status as StepStatus
    } else if (report) {
      for (const d of report.node_details) {
        if (d.status === 'completed' || d.status === 'failed' || d.status === 'running') {
          map[d.node_id] = d.status
        }
      }
    }
    return map
  }, [flow, steps, report])

  const { nodes, edges } = useMemo(
    () => layoutFlow(flow.nodes, flow.edges, statusMap),
    [flow, statusMap],
  )

  const nodeTypes = useMemo(() => ({ flowNode: FlowNodeComponent }), [])

  const onNodeMouseEnter = useCallback((e: React.MouseEvent, node: Node) => {
    const detail = detailMap[node.id]
    if (detail) setHovered({ detail, x: e.clientX, y: e.clientY })
  }, [detailMap])
  const onNodeMouseMove = useCallback((e: React.MouseEvent, node: Node) => {
    const detail = detailMap[node.id]
    if (detail) setHovered({ detail, x: e.clientX, y: e.clientY })
  }, [detailMap])
  const onNodeMouseLeave = useCallback(() => setHovered(null), [])

  return (
    <div className="w-full rounded-xl overflow-hidden"
      style={{ background: 'var(--bg-card-solid, #fff)', border: '1px solid var(--theme-border-light, #E2E8F0)', height: '300px' }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodeMouseEnter={report ? onNodeMouseEnter : undefined}
        onNodeMouseMove={report ? onNodeMouseMove : undefined}
        onNodeMouseLeave={report ? onNodeMouseLeave : undefined}
        fitView
        fitViewOptions={{ padding: 0.3 }}
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={true}
        style={{ background: 'var(--theme-bg-base, #F8FAFC)' }}
      >
        <Background color="var(--theme-border-light, #CBD5E1)" gap={24} size={1} />
        <Controls
          style={{ background: 'var(--bg-card-solid, #fff)', borderRadius: '8px', border: '1px solid var(--theme-border-light, #E2E8F0)', boxShadow: 'var(--shadow-sm)' } as React.CSSProperties}
        />
      </ReactFlow>

      {hovered && <NodeDetailCard detail={hovered.detail} x={hovered.x} y={hovered.y} />}
    </div>
  )
})

export default function FlowExecutionView(props: FlowExecutionViewProps) {
  return (
    <ReactFlowProvider>
      <FlowExecutionViewInner {...props} />
    </ReactFlowProvider>
  )
}
