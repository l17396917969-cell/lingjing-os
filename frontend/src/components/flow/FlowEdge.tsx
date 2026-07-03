/**
 * FlowEdge — custom ReactFlow edge for flow execution visualization.
 *
 * - Active edges: solid, animated glow particles, show label
 * - Inactive edges: dashed, dimmed
 * - Label from edge data (human-readable, from flow JSON)
 * - Condition shown as subscript if present
 */
import { BaseEdge, getSmoothStepPath, type EdgeProps } from '@xyflow/react'

type FlowEdgeData = {
  condition?: string
  label?: string
  active: boolean
}

export default function FlowEdgeComponent({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
}: EdgeProps) {
  const { condition, label, active } = (data ?? { active: false }) as FlowEdgeData
  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  })

  return (
    <>
      {/* Base edge */}
      <BaseEdge
        id={id}
        path={edgePath}
        style={{
          stroke: active
            ? 'color-mix(in srgb, var(--theme-primary) 60%, white)'
            : 'color-mix(in srgb, var(--theme-text-secondary) 30%, transparent)',
          strokeWidth: active ? 2 : 1,
          strokeDasharray: active ? 'none' : '4 4',
        }}
      />

      {/* Animated glow particle on active edges */}
      {active && (
        <circle r="4" fill="var(--theme-primary)" opacity="0.8">
          <animateMotion dur="1.5s" repeatCount="indefinite" path={edgePath} />
        </circle>
      )}

      {/* Edge label + condition */}
      {(label || condition) && (
        <foreignObject
          x={labelX - 60}
          y={labelY - 14}
          width={120}
          height={28}
          className="overflow-visible"
        >
          <div className="flex flex-col items-center">
            {label && (
              <span
                className={`text-[10px] px-2 py-0.5 rounded-full leading-tight whitespace-nowrap ${
                  active
                    ? 'bg-[color-mix(in_srgb,var(--theme-primary)_20%,transparent)] text-[var(--theme-primary)]'
                    : ''
                }`}
                style={active ? undefined : { background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-tertiary, #94a3b8)' }}
              >
                {label}
              </span>
            )}
            {condition && (
              <span className="text-[9px] font-mono mt-0.5"
                style={{ color: 'var(--theme-text-tertiary, #94a3b8)' }}>
                {condition}
              </span>
            )}
          </div>
        </foreignObject>
      )}
    </>
  )
}
