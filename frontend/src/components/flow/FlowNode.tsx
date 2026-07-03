/**
 * FlowNode — read-only execution node. Visually matches EditableFlowNode layout
 * (chip style: accent icon + label), overlaid with execution status coloring.
 */
import { memo } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { Play, Flag, Zap, Box, Layers, Variable, CheckCircle, Loader2, AlertCircle } from 'lucide-react'
import type { StepStatus } from './types'

type FlowNodeData = {
  label: string
  nodeType: string
  status: StepStatus
}

const ICON_MAP: Record<string, typeof Play> = {
  start: Play, end: Flag, action: Zap, connector: Box, sub_flow: Layers, set_variable: Variable,
}

const TYPE_LABEL: Record<string, string> = {
  start: '开始', end: '完成', action: '动作', connector: '连接器', sub_flow: '子流程', set_variable: '赋值',
}

const NODE_ACCENT: Record<string, string> = {
  start:        'var(--success-base)',
  end:          'var(--success-base)',
  action:       'var(--theme-primary)',
  connector:    'var(--theme-secondary)',
  sub_flow:     'var(--warning-base)',
  set_variable: 'var(--theme-secondary)',
}

function statusOverlay(status: StepStatus, accent: string): { bg: string; border: string; shadow: string; opacity: number } {
  switch (status) {
    case 'completed':
      return { bg: 'color-mix(in srgb, var(--success-base) 8%, var(--bg-card))', border: accent, shadow: `0 0 0 1px color-mix(in srgb, var(--success-base) 30%, transparent)` , opacity: 1 }
    case 'running':
      return { bg: `color-mix(in srgb, ${accent} 12%, var(--bg-card))`, border: accent, shadow: `0 0 0 3px color-mix(in srgb, ${accent} 25%, transparent)` , opacity: 1 }
    case 'failed':
      return { bg: 'color-mix(in srgb, var(--error-base) 8%, var(--bg-card))', border: 'var(--error-base)', shadow: 'none' , opacity: 1 }
    default:
      return { bg: 'var(--bg-card)', border: 'var(--theme-border-base)', shadow: 'var(--shadow-sm)' , opacity: 0.55 }
  }
}

function StatusIcon({ status }: { status: StepStatus }) {
  switch (status) {
    case 'completed': return <CheckCircle size={14} style={{ color: 'var(--success-base)' }} />
    case 'running':   return <Loader2 size={14} className="animate-spin" style={{ color: 'var(--theme-primary)' }} />
    case 'failed':    return <AlertCircle size={14} style={{ color: 'var(--error-base)' }} />
    default:          return null
  }
}

function FlowNodeComponent({ data }: NodeProps) {
  const d = data as unknown as FlowNodeData
  const nodeType = d.nodeType || 'action'
  const label = d.label || nodeType
  const status = d.status || 'pending'
  const accent = NODE_ACCENT[nodeType] || 'var(--theme-primary)'
  const Icon = ICON_MAP[nodeType] || Box
  const ov = statusOverlay(status, accent)

  return (
    <div
      className="relative flex items-center gap-3 min-w-[160px] px-3 py-2.5 rounded-lg transition-all duration-500"
      style={{
        background: ov.bg,
        border: `1px solid ${ov.border}`,
        boxShadow: ov.shadow,
        opacity: ov.opacity,
      }}
    >
      <Handle
        type="target"
        position={Position.Left}
        style={{ width: 9, height: 9, background: accent, border: '2px solid var(--bg-card)', opacity: status === 'pending' ? 0.4 : 1 }}
      />
      <div
        className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0"
        style={{ background: status === 'pending' ? `color-mix(in srgb, ${accent} 35%, transparent)` : accent }}
      >
        <Icon size={18} style={{ color: status === 'pending' ? accent : 'var(--bg-card-solid)' }} />
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-xs font-semibold truncate" style={{ color: 'var(--theme-text-primary)' }}>
          {label}
        </div>
        <div className="text-[10px] mt-0.5" style={{ color: 'var(--theme-text-secondary)' }}>
          {TYPE_LABEL[nodeType] || nodeType}
        </div>
      </div>
      <StatusIcon status={status} />
      <Handle
        type="source"
        position={Position.Right}
        style={{ width: 9, height: 9, background: accent, border: '2px solid var(--bg-card)', opacity: status === 'pending' ? 0.4 : 1 }}
      />
    </div>
  )
}

export default memo(FlowNodeComponent)
