/**
 * EditableFlowNode — editable ReactFlow node for the flow editor.
 *
 * Compact large-icon-chip style (variant C). All colors via var() tokens.
 * 6 node types: start, end, action, connector, sub_flow, set_variable.
 */
import { memo } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { Play, Flag, Zap, Box, Layers, Variable } from 'lucide-react'

type EditableNodeData = {
  label?: string
  nodeType?: string
  name?: string
  type?: string
}

const ICON_MAP: Record<string, typeof Play> = {
  start: Play, end: Flag, action: Zap, connector: Box, sub_flow: Layers, set_variable: Variable,
}

const TYPE_LABEL: Record<string, string> = {
  start: '开始', end: '完成', action: '动作', connector: '连接器', sub_flow: '子流程', set_variable: '赋值',
}

const NODE_COLORS: Record<string, string> = {
  start:        'var(--success-base)',
  end:          'var(--success-base)',
  action:       'var(--theme-primary)',
  connector:    'var(--theme-secondary)',
  sub_flow:     'var(--warning-base)',
  set_variable: 'var(--theme-secondary)',
}

function EditableFlowNode({ data, selected }: NodeProps) {
  const d = data as unknown as EditableNodeData
  const nodeType = d.type || d.nodeType || 'action'
  const label = d.name || d.label || nodeType
  const Icon = ICON_MAP[nodeType] || Box
  const accent = NODE_COLORS[nodeType] || 'var(--theme-primary)'

  return (
    <div
      className="relative flex items-center gap-3 min-w-[160px] px-3 py-2.5 rounded-lg transition-all duration-200"
      style={{
        background: 'var(--bg-card)',
        border: `1px solid ${selected ? accent : 'var(--theme-border-base)'}`,
        boxShadow: selected
          ? `0 0 0 3px color-mix(in srgb, ${accent} 25%, transparent), var(--shadow-md)`
          : 'var(--shadow-sm)',
      }}
    >
      <Handle
        type="target"
        position={Position.Left}
        style={{ width: 9, height: 9, background: accent, border: '2px solid var(--bg-card)' }}
      />
      <div
        className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0"
        style={{ background: accent }}
      >
        <Icon className="w-4.5 h-4.5" style={{ color: 'var(--bg-card-solid)' }} />
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-xs font-semibold truncate" style={{ color: 'var(--theme-text-primary)' }}>
          {label}
        </div>
        <div className="text-[10px] mt-0.5" style={{ color: 'var(--theme-text-secondary)' }}>
          {TYPE_LABEL[nodeType] || nodeType}
        </div>
      </div>
      <Handle
        type="source"
        position={Position.Right}
        style={{ width: 9, height: 9, background: accent, border: '2px solid var(--bg-card)' }}
      />
    </div>
  )
}

export default memo(EditableFlowNode)
