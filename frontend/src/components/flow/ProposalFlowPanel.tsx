/**
 * ProposalFlowPanel — fetches flow JSON and maps tracking steps to engine statuses,
 * then renders FlowExecutionView.
 */
import { useEffect, useState } from 'react'
import FlowExecutionView from './FlowExecutionView'
import type { FlowDefinition, EngineStep, StepStatus, ExecutionReport } from './types'

// 模块级缓存：防止组件重新挂载时重复 loading 闪烁
const flowCache = new Map<string, FlowDefinition>()

interface ProposalFlowPanelProps {
  workflowId: string
  trackingSteps?: { key: string; label: string; completed_at: string | null }[]
  currentStep?: string
  /** 引擎执行报告（来自 proposal.execution_receipt）— 使 hover 节点可看到实际入参/出参。 */
  receipt?: ExecutionReport | null
}

export default function ProposalFlowPanel({
  workflowId,
  trackingSteps = [],
  currentStep,
  receipt,
}: ProposalFlowPanelProps) {
  const [flow, setFlow] = useState<FlowDefinition | null>(() => flowCache.get(workflowId) || null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const orch = (import.meta as any).env?.VITE_ORCHESTRATOR_URL || ''
    fetch(`${orch}/orchestrator/workflow/${workflowId}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((data: FlowDefinition) => {
        flowCache.set(workflowId, data)
        if (!cancelled) setFlow(data)
      })
      .catch((e) => {
        if (!cancelled) setError(e.message)
      })
    return () => { cancelled = true }
  }, [workflowId])

  const steps: EngineStep[] = trackingSteps
    .filter((s) => s.key !== 'mock_executed')
    .map((s) => {
      let status: StepStatus = 'pending'
      if (s.completed_at) {
        status = 'completed'
      } else if (currentStep && s.key === currentStep) {
        status = 'running'
      }
      return { node_id: s.key, node_type: '', status }
    })

  if (error) {
    return (
      <div className="text-xs text-white/30 px-4 py-2">
        流程加载失败: {error}
      </div>
    )
  }

  if (!flow) {
    return (
      <div className="flex items-center gap-2 px-4 py-4 text-xs text-white/30">
        <div className="w-3 h-3 border border-white/20 border-t-white/60 rounded-full animate-spin" />
        加载流程…
      </div>
    )
  }

  return <FlowExecutionView flow={flow} steps={steps} report={receipt || undefined} />
}
