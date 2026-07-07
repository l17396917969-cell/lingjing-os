/**
 * Simple auto-layout for flow DAG — no dagre dependency.
 *
 * Positions nodes in a left-to-right chain based on edge order.
 * Handles single linear flows and simple branches.
 */
import type { Node, Edge } from '@xyflow/react'
import type { FlowNodeDef, FlowEdgeDef, StepStatus } from './types'

const H_GAP = 200
const V_GAP = 80

export interface LayoutResult {
  nodes: Node<{ label: string; nodeType: string; status: StepStatus }>[]
  edges: Edge<{ condition?: string; label?: string; active: boolean }>[]
}

export function layoutFlow(
  flowNodes: FlowNodeDef[],
  flowEdges: FlowEdgeDef[],
  stepStatuses: Record<string, StepStatus>,
): LayoutResult {
  // Build adjacency: node id → column index (topological order)
  const inDegree: Record<string, number> = {}
  const outEdges: Record<string, string[]> = {}
  for (const n of flowNodes) {
    inDegree[n.id] = 0
    outEdges[n.id] = []
  }
  for (const e of flowEdges) {
    inDegree[e.to] = (inDegree[e.to] || 0) + 1
    outEdges[e.from] = outEdges[e.from] || []
    outEdges[e.from].push(e.to)
  }

  // BFS topological sort to assign columns (x position)
  const col: Record<string, number> = {}
  const queue = flowNodes.filter(n => inDegree[n.id] === 0)
  let maxCol = 0
  for (const n of queue) {
    col[n.id] = col[n.id] ?? 0
    for (const to of outEdges[n.id] || []) {
      col[to] = Math.max(col[to] ?? 0, col[n.id] + 1)
      maxCol = Math.max(maxCol, col[to])
      inDegree[to]--
      if (inDegree[to] === 0) queue.push(flowNodes.find(fn => fn.id === to)!)
    }
  }

  // Assign rows (y position) per column
  const colNodes: Record<number, string[]> = {}
  for (const n of flowNodes) {
    const c = col[n.id] ?? 0
    colNodes[c] = colNodes[c] || []
    colNodes[c].push(n.id)
  }

  const yPos: Record<string, number> = {}
  for (const c of Object.keys(colNodes).map(Number).sort((a, b) => a - b)) {
    const ids = colNodes[c]
    const totalH = ids.length * V_GAP
    ids.forEach((id, i) => {
      yPos[id] = i * V_GAP - totalH / 2 + V_GAP / 2
    })
  }

  const nodes: LayoutResult['nodes'] = flowNodes.map((n) => ({
    id: n.id,
    type: 'flowNode',
    position: {
      x: (col[n.id] ?? 0) * H_GAP,
      y: yPos[n.id] ?? 0,
    },
    data: {
      label: n.name || n.id,
      nodeType: n.type,
      status: stepStatuses[n.id] || 'pending',
    },
  }))

  const edges: LayoutResult['edges'] = flowEdges.map((e, i) => {
    const active =
      stepStatuses[e.from] === 'completed' && stepStatuses[e.to] !== 'pending'
    return {
      id: `${e.from}→${e.to}_${i}`,
      source: e.from,
      target: e.to,
      type: 'flowEdge',
      data: {
        condition: e.condition,
        label: e.label,
        active,
      },
      animated: active,
    }
  })

  return { nodes, edges }
}
