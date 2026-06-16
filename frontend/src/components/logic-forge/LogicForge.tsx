import { useMemo, type Dispatch, type SetStateAction } from 'react'
import {
  type Edge,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  type Node,
  type OnEdgesChange,
  type OnNodesChange,
} from '@xyflow/react'
import OntologySidebar from './OntologySidebar'
import ForgeCanvas, { type ForgeNodeData } from './ForgeCanvas'
import CypherPreview from './CypherPreview'

interface LogicForgeInitialNode {
  id: string
  position: { x: number; y: number }
  data: { label: string; ontologyId: string; group: string }
}

interface LogicForgeInitialEdge {
  id: string
  source: string
  target: string
  label?: string
}

interface LogicForgeProps {
  initialNodes?: LogicForgeInitialNode[]
  initialEdges?: LogicForgeInitialEdge[]
}

function LogicForgeInner({
  nodes,
  edges,
  setNodes,
  setEdges,
  onNodesChange,
  onEdgesChange,
}: {
  nodes: Node<ForgeNodeData>[]
  edges: Edge[]
  setNodes: Dispatch<SetStateAction<Node<ForgeNodeData>[]>>
  setEdges: Dispatch<SetStateAction<Edge[]>>
  onNodesChange: OnNodesChange<Node<ForgeNodeData>>
  onEdgesChange: OnEdgesChange
}) {
  return (
    <div className="flex h-full">
      <aside className="w-64 border-r border-[rgba(28,102,196,0.15)] p-3">
        <OntologySidebar />
      </aside>

      <main className="flex-1 p-3">
        <ForgeCanvas
          nodes={nodes}
          edges={edges}
          setNodes={setNodes}
          setEdges={setEdges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
        />
      </main>

      <aside className="w-80 border-l border-[rgba(28,102,196,0.15)] p-3">
        <CypherPreview nodes={nodes} edges={edges} />
      </aside>
    </div>
  )
}

export default function LogicForge({ initialNodes, initialEdges }: LogicForgeProps) {
  const normalizedInitialNodes = useMemo<Node<ForgeNodeData>[]>(
    () =>
      (initialNodes ?? []).map((node) => ({
        ...node,
        type: 'ontologyNode',
      })),
    [initialNodes],
  )

  const normalizedInitialEdges = useMemo<Edge[]>(
    () =>
      (initialEdges ?? []).map((edge) => ({
        ...edge,
        type: 'smoothstep',
        animated: true,
        style: { stroke: '#0066CC' },
      })),
    [initialEdges],
  )

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<ForgeNodeData>>(normalizedInitialNodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState(normalizedInitialEdges)

  return (
    <ReactFlowProvider>
      <LogicForgeInner
        nodes={nodes}
        edges={edges}
        setNodes={setNodes}
        setEdges={setEdges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
      />
    </ReactFlowProvider>
  )
}
