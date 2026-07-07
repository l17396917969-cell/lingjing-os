import { useEffect, useState } from 'react'
import FlowExecutionView from '@/components/flow/FlowExecutionView'
import type { FlowDefinition, EngineStep } from '@/components/flow/types'

// ORCH_URL kept for future use
// eslint-disable-next-line @typescript-eslint/no-unused-vars
const _ORCH = (import.meta as any).env?.VITE_ORCHESTRATOR_URL || ''
void _ORCH

const MOCK_STEPS: EngineStep[] = [
  { node_id: 'start', node_type: 'start', status: 'completed' },
  { node_id: 'check_po', node_type: 'connector', status: 'completed' },
  { node_id: 'notify_supp', node_type: 'connector', status: 'completed' },
  { node_id: 'build_receipt', node_type: 'action', status: 'completed' },
  { node_id: 'end', node_type: 'end', status: 'completed' },
]

export default function FlowDemoPage() {
  const [flow, setFlow] = useState<FlowDefinition | null>(null)
  const [usingSteps, setUsingSteps] = useState(MOCK_STEPS)

  useEffect(() => {
    fetch(`/orchestrator/workflow/po_expedite_v1`)
      .then((r) => r.json())
      .then(setFlow)
  }, [])

  return (
    <div className="min-h-screen bg-slate-950 p-8">
      <h1 className="text-white text-lg font-bold mb-4">流程执行可视化 Demo</h1>

      <div className="flex gap-2 mb-4">
        {(['all-completed', 'partial', 'all-pending'] as const).map((mode) => (
          <button
            key={mode}
            onClick={() => {
              if (mode === 'all-completed') setUsingSteps(MOCK_STEPS)
              if (mode === 'partial') setUsingSteps(MOCK_STEPS.slice(0, 3))
              if (mode === 'all-pending') setUsingSteps([])
            }}
            className="px-3 py-1 text-xs rounded border border-white/20 text-white/60 hover:bg-white/10"
          >
            {mode === 'all-completed' && '全部完成'}
            {mode === 'partial' && '部分完成'}
            {mode === 'all-pending' && '全部待命'}
          </button>
        ))}
      </div>

      <div className="max-w-3xl" style={{ height: '550px' }}>
        {flow ? (
          <FlowExecutionView flow={flow} steps={usingSteps} />
        ) : (
          <div className="text-white/30 text-sm">加载中…</div>
        )}
      </div>
    </div>
  )
}
