import {
  useCallback,
  useEffect,
  useMemo,
  type Dispatch,
  type DragEvent,
  type SetStateAction,
} from 'react'
import {
  addEdge,
  Background,
  Controls,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
  type OnEdgesChange,
  type OnNodesChange,
  type ReactFlowInstance,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  useReactFlow,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { nodeGroupColors } from '@/styles/tokens'

export type ForgeNodeData = Record<string, unknown> & {
  label: string
  ontologyId: string
  group: string
}

interface ForgeCanvasProps {
  nodes: Node<ForgeNodeData>[]
  edges: Edge[]
  setNodes: Dispatch<SetStateAction<Node<ForgeNodeData>[]>>
  setEdges: Dispatch<SetStateAction<Edge[]>>
  onNodesChange: OnNodesChange<Node<ForgeNodeData>>
  onEdgesChange: OnEdgesChange
}

function OntologyNodeComponent({ data }: NodeProps<Node<ForgeNodeData>>) {
  const color = nodeGroupColors[data.group] || '#6b7280'

  return (
    <div className="glass-popup px-4 py-2 min-w-[140px] text-center" style={{ borderColor: `${color}40` }}>
      <Handle type="target" position={Position.Left} style={{ background: color }} />
      <div className="flex items-center gap-2">
        <div className="w-3 h-3 rounded-full" style={{ backgroundColor: color }} />
        <div className="text-left">
          <div className="text-sm font-medium text-slate-800">{data.label}</div>
          <div className="text-xs text-slate-500">{data.ontologyId}</div>
        </div>
      </div>
      <Handle type="source" position={Position.Right} style={{ background: color }} />
    </div>
  )
}

export default function ForgeCanvas({
  nodes,
  edges,
  setNodes,
  setEdges,
  onNodesChange,
  onEdgesChange,
}: ForgeCanvasProps) {
  const { screenToFlowPosition, fitView } = useReactFlow<Node<ForgeNodeData>>()

  // Fit view after nodes change (covers both initial load and drops)
  // Use a small delay so custom HTML nodes get measured first
  const nodeCount = nodes.length
  useEffect(() => {
    if (nodeCount === 0) return
    const raf = requestAnimationFrame(() => {
      fitView({ padding: 0.3, duration: 300 })
    })
    return () => cancelAnimationFrame(raf)
  }, [nodeCount, fitView])

  const handleInit = useCallback(
    (_instance: ReactFlowInstance<Node<ForgeNodeData>, Edge>) => {
      // Defer fitView until after the first paint so custom nodes are measured
      setTimeout(() => {
        fitView({ padding: 0.3, duration: 300 })
      }, 100)
    },
    [fitView],
  )

  const onDrop = useCallback(
    (event: DragEvent) => {
      event.preventDefault()

      const raw = event.dataTransfer.getData('application/reactflow')
      if (!raw) {
        return
      }

      const data = JSON.parse(raw) as ForgeNodeData
      if (!data) {
        return
      }

      const position = screenToFlowPosition({ x: event.clientX, y: event.clientY })
      const newNode: Node<ForgeNodeData> = {
        id: `${data.ontologyId}_${Date.now()}`,
        type: 'ontologyNode',
        position,
        data: {
          label: data.label,
          ontologyId: data.ontologyId,
          group: data.group,
        },
      }

      setNodes((nds) => [...nds, newNode])
    },
    [screenToFlowPosition, setNodes],
  )

  const onDragOver = useCallback((event: DragEvent) => {
    event.preventDefault()
    event.dataTransfer.dropEffect = 'move'
  }, [])

  const onConnect = useCallback(
    (params: Connection) => {
      setEdges((eds) =>
        addEdge(
          {
            ...params,
            type: 'smoothstep',
            animated: true,
            style: { stroke: '#0066CC' },
          },
          eds,
        ),
      )
    },
    [setEdges],
  )

  const nodeTypes = useMemo(() => ({ ontologyNode: OntologyNodeComponent }), [])

  return (
    <div className="glass-panel h-full">
      <ReactFlow<Node<ForgeNodeData>, Edge>
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onInit={handleInit}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.3 }}
        proOptions={{ hideAttribution: true }}
        style={{ background: 'transparent' }}
      >
        <Background color="rgba(28,102,196,0.06)" gap={20} size={1} />
        <Controls className="!bg-white/90 !border-[rgba(28,102,196,0.15)] !shadow-sm !rounded-xl" />
        <MiniMap
          nodeColor={(node) => nodeGroupColors[(node.data as Partial<ForgeNodeData> | undefined)?.group ?? ''] || '#6b7280'}
          style={{ background: 'rgba(255, 255, 255, 0.9)' }}
        />
      </ReactFlow>
    </div>
  )
}
