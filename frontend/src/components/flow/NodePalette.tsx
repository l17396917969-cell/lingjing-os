/**
 * NodePalette — draggable node type sidebar for the flow editor.
 * 6 node types: start, end, action, connector, sub_flow, set_variable.
 */
import { Play, Flag, Zap, Box, Layers } from 'lucide-react'
import type { DragEvent } from 'react'

const NODE_TYPES = [
  { key: 'start',       label: '开始',   icon: Play,   color: 'var(--success-base)' },
  { key: 'end',         label: '完成',   icon: Flag,   color: 'var(--success-base)' },
  { key: 'action',      label: '动作',   icon: Zap,    color: 'var(--theme-primary)' },
  { key: 'connector',   label: '连接器', icon: Box,    color: 'var(--color-info-indigo, #4338CA)' },
  { key: 'sub_flow',    label: '子流程', icon: Layers, color: 'var(--warning-base)' },
  { key: 'set_variable',label: '赋值',   icon: Box,    color: 'var(--theme-secondary)' },
]

export default function NodePalette() {
  const onDragStart = (e: DragEvent, nodeType: string) => {
    e.dataTransfer.setData('application/reactflow-type', nodeType)
    e.dataTransfer.effectAllowed = 'move'
  }

  return (
    <div
      className="flex flex-col gap-1 p-3 rounded-xl border"
      style={{
        background: 'color-mix(in srgb, var(--bg-card) 90%, transparent)',
        borderColor: 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
      }}
    >
      <h4
        className="text-xs font-semibold mb-2 px-1"
        style={{ color: 'var(--theme-text-secondary)' }}
      >
        节点类型
      </h4>
      {NODE_TYPES.map((t) => (
        <div
          key={t.key}
          draggable
          onDragStart={(e) => onDragStart(e, t.key)}
          className="flex items-center gap-2 px-3 py-2 rounded-lg cursor-grab active:cursor-grabbing hover:brightness-110 transition-all text-xs select-none"
          style={{
            background: 'color-mix(in srgb, var(--theme-primary) 8%, transparent)',
            border: '1px solid transparent',
          }}
        >
          <t.icon className="w-3.5 h-3.5" style={{ color: t.color }} />
          <span style={{ color: 'var(--theme-text-primary)' }}>{t.label}</span>
        </div>
      ))}
    </div>
  )
}
