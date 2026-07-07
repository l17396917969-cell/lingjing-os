/**
 * FlowEditorPage — visual flow editor.
 *
 * Light-theme oriented. Drag nodes from left palette → connect on canvas →
 * edit properties on right panel → save.
 *
 * Routes: /admin/flow-editor (new) and /admin/flow-editor/:workflowId (edit).
 */
import { useState, useCallback, useRef, useEffect, useMemo } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  Controls,
  ControlButton,
  MiniMap,
  type Node,
  type Edge,
  type Connection,
  type OnNodesChange,
  type OnEdgesChange,
  type NodeChange,
  type EdgeChange,
  applyNodeChanges,
  applyEdgeChanges,
  addEdge,
  MarkerType,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import '@/styles/flow-editor.css'
import EditableFlowNode from '@/components/flow/EditableFlowNode'
import FlowNodeComponent from '@/components/flow/FlowNode'
import FlowEdgeComponent from '@/components/flow/FlowEdge'
import { layoutFlow } from '@/components/flow/layout'
import NodePalette from '@/components/flow/NodePalette'
import PropertyPanel from '@/components/flow/PropertyPanel'
import GlobalVarsPanel from '@/components/flow/GlobalVarsPanel'
import type { FlowDefinition, FlowNodeDef, FlowEdgeDef } from '@/components/flow/types'
import { Save, Undo2, Redo2, Layout, Eye, EyeOff, HelpCircle, ArrowLeft, Maximize, Link } from 'lucide-react'

let _nodeCounter = 0
function nextId(prefix = 'node') { return `${prefix}_${++_nodeCounter}` }

const TYPE_LABELS: Record<string, string> = {
  start: '开始', end: '完成', action: '动作', connector: '连接器', sub_flow: '子流程', set_variable: '赋值',
}

function emptyFlow(): FlowDefinition {
  return {
    workflow_id: '', version: 1, name: '新建流程', category: '',
    nodes: [], edges: [], globals: [],
  }
}

/**
 * Build editor graph from a flow definition.
 * Uses dagre (via layoutFlow) for positions, then remaps to editableFlowNode
 * nodes carrying the FULL FlowNodeDef data (so PropertyPanel can edit every
 * field and handleSave round-trips losslessly). label/nodeType mirror
 * name/type for the canvas renderer.
 */
function buildEditorGraph(flow: FlowDefinition): { nodes: Node[]; edges: Edge[] } {
  const { nodes: laid, edges: laidEdges } = layoutFlow(flow.nodes, flow.edges, {})
  const defById = new Map(flow.nodes.map((n) => [n.id, n]))
  const nodes: Node[] = laid.map((ln) => {
    const def = defById.get(ln.id)!
    return {
      id: ln.id,
      type: 'editableFlowNode',
      position: ln.position,
      data: {
        ...def,
        label: def.name || def.id,
        nodeType: def.type,
      },
    }
  })
  // Match layoutFlow edge order so edge.data (order/condition/label) aligns
  const edges: Edge[] = laidEdges.map((le, i) => {
    const def = flow.edges[i]
    return {
      id: le.id,
      source: le.source,
      target: le.target,
      type: 'smoothstep',
      markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--theme-primary)' },
      style: { stroke: 'var(--theme-primary)', strokeWidth: 2 },
      data: {
        order: def?.order ?? i,
        condition: def?.condition,
        label: def?.label ?? '',
      },
    }
  })
  return { nodes, edges }
}

const MAX_HISTORY = 50
function useHistory(initial: { nodes: Node[]; edges: Edge[] }) {
  const [history, setHistory] = useState([initial])
  const [index, setIndex] = useState(0)
  const push = useCallback((state: { nodes: Node[]; edges: Edge[] }) => {
    setHistory((prev) => {
      const next = prev.slice(0, index + 1)
      next.push(state)
      if (next.length > MAX_HISTORY) next.shift()
      return next
    })
    setIndex((i) => Math.min(i + 1, MAX_HISTORY - 1))
  }, [index])
  const undo = useCallback(() => setIndex((i) => Math.max(0, i - 1)), [])
  const redo = useCallback(() => setIndex((i) => Math.min(history.length - 1, i + 1)), [history.length])
  return { state: history[index] || initial, push, undo, redo, canUndo: index > 0, canRedo: index < history.length - 1 }
}

export default function FlowEditorPage() {
  const { workflowId } = useParams<{ workflowId?: string }>()
  const navigate = useNavigate()

  const [flow, setFlow] = useState<FlowDefinition>(emptyFlow())
  const [nodes, setNodes] = useState<Node[]>([])
  const [edges, setEdges] = useState<Edge[]>([])
  const [selectedNode, setSelectedNode] = useState<Node | null>(null)
  const [selectedEdge, setSelectedEdge] = useState<Edge | null>(null)
  const [isPreview, setIsPreview] = useState(false)
  const [isDirty, setIsDirty] = useState(false)
  const [saveMsg, setSaveMsg] = useState('')
  const [workflows, setWorkflows] = useState<{ workflow_id: string; name: string }[]>([])
  const [showHelp, setShowHelp] = useState(true)
  // ── 绑定场景 ──
  const [showBindingUi, setShowBindingUi] = useState(false)
  const [categories, setCategories] = useState<{ value: string; agent_label: string }[]>([])
  const [bindingCat, setBindingCat] = useState('')
  const [bindingStatus, setBindingStatus] = useState('')
  const reactFlowWrapper = useRef<HTMLDivElement>(null)

  const { state, push, undo, redo, canUndo, canRedo } = useHistory({ nodes, edges })

  useEffect(() => { setNodes(state.nodes); setEdges(state.edges) }, [state])

  // Load flow
  useEffect(() => {
    if (workflowId) {
      fetch(`/orchestrator/workflow/${workflowId}`)
        .then(r => r.json())
        .then((data: FlowDefinition) => {
          setFlow(data)
          const { nodes: ln, edges: le } = buildEditorGraph(data)
          setNodes(ln); setEdges(le)
          setShowHelp(false)
        }).catch(console.error)
    } else {
      const ef = emptyFlow()
      const { nodes: ln, edges: le } = buildEditorGraph(ef)
      setNodes(ln); setEdges(le)
    }
    fetch('/orchestrator/workflow').then(r => r.json()).then(setWorkflows).catch(() => {})
    // 拉取 category 选项（用于绑定场景下拉）
    fetch('/api/v1/admin/rule-options').then(r => r.json()).then(d => {
      setCategories(d.data?.categories || [])
    }).catch(() => {})
  }, [workflowId])

  // ── Handlers ──

  const onNodesChange: OnNodesChange = useCallback((changes: NodeChange[]) => {
    setNodes(nds => { const next = applyNodeChanges(changes, nds); push({ nodes: next, edges }); return next })
    setIsDirty(true)
  }, [edges, push])

  const onEdgesChange: OnEdgesChange = useCallback((changes: EdgeChange[]) => {
    setEdges(eds => { const next = applyEdgeChanges(changes, eds); push({ nodes, edges: next }); return next })
    setIsDirty(true)
  }, [nodes, push])

  const onConnect = useCallback((connection: Connection) => {
    if (!connection.source || !connection.target) return
    const existingOrders = edges.filter(e => e.source === connection.source).map(e => (e.data as any)?.order || 0)
    const nextOrder = existingOrders.length > 0 ? Math.max(...existingOrders) + 1 : 0
    setEdges(eds => {
      const ne = addEdge({
        ...connection, type: 'smoothstep',
        markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--theme-primary)' },
        style: { stroke: 'var(--theme-primary)', strokeWidth: 2 },
        data: { order: nextOrder, label: '', condition: undefined },
      }, eds)
      push({ nodes, edges: ne }); return ne
    })
    setIsDirty(true)
    setShowHelp(false)
  }, [nodes, edges, push])

  const onDragOver = useCallback((e: React.DragEvent) => { e.preventDefault(); e.dataTransfer.dropEffect = 'move' }, [])

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    const type = e.dataTransfer.getData('application/reactflow-type')
    if (!type || !reactFlowWrapper.current) return
    const rect = reactFlowWrapper.current.getBoundingClientRect()
    const position = { x: e.clientX - rect.left - 80, y: e.clientY - rect.top - 30 }
    const id = type === 'start' ? 'start' : type === 'end' ? 'end' : nextId(type)
    const defaultName = TYPE_LABELS[type] || id
    const data: Record<string, unknown> = {
      id, type, nodeType: type, name: defaultName, label: defaultName, inputs: [],
    }
    if (type === 'action') data.action = ''
    if (type === 'connector') { data.ref = ''; data.connector_config = { connector_type: 'sql', timeout_ms: 5000, retry_count: 0, method_id: '' } }
    if (type === 'sub_flow') data.target_workflow_id = ''
    const newNode: Node = { id, type: 'editableFlowNode', position, data }
    setNodes(nds => { const next = [...nds, newNode]; push({ nodes: next, edges }); return next })
    setIsDirty(true)
    setShowHelp(false)
  }, [edges, push])

  const onNodeClick = useCallback((_: React.MouseEvent, node: Node) => { setSelectedNode(node); setSelectedEdge(null) }, [])
  const onEdgeClick = useCallback((_: React.MouseEvent, edge: Edge) => { setSelectedEdge(edge); setSelectedNode(null) }, [])
  const onPaneClick = useCallback(() => { setSelectedNode(null); setSelectedEdge(null) }, [])

  const handleNodeUpdate = useCallback((nodeId: string, data: Partial<FlowNodeDef>) => {
    setNodes(nds => {
      const next = nds.map(n => {
        if (n.id !== nodeId) return n
        const merged: Record<string, unknown> = { ...n.data, ...data }
        // Keep canvas mirrors in sync with the edited FlowNodeDef fields
        if (data.name !== undefined) merged.label = data.name
        if (data.type !== undefined) merged.nodeType = data.type
        return { ...n, data: merged }
      })
      push({ nodes: next, edges }); return next
    })
    setIsDirty(true)
  }, [edges, push])

  const handleEdgeUpdate = useCallback((edgeId: string, data: Partial<FlowEdgeDef>) => {
    setEdges(eds => {
      const next = eds.map(e => e.id === edgeId ? { ...e, data: { ...e.data, ...data } } : e)
      push({ nodes, edges: next }); return next
    })
    setIsDirty(true)
  }, [nodes, push])

  // ── Save ──

  const nodesToDefs = useCallback((): FlowNodeDef[] => nodes.map(n => {
    const d = n.data as any
    const type = d.type || d.nodeType || 'action'
    const def: FlowNodeDef = { id: n.id, type, name: d.name || d.label || n.id }
    if (d.action !== undefined) def.action = d.action
    if (d.ref !== undefined) def.ref = d.ref
    if (d.connector_config !== undefined) def.connector_config = d.connector_config
    if (d.target_workflow_id !== undefined) def.target_workflow_id = d.target_workflow_id
    if (d.inputs !== undefined) def.inputs = d.inputs
    return def
  }), [nodes])

  const edgesToDefs = useCallback((): FlowEdgeDef[] => edges.map(e => ({
    from: e.source, to: e.target, order: (e.data as any)?.order ?? 0,
    condition: (e.data as any)?.condition || undefined,
    label: (e.data as any)?.label || undefined,
  })), [edges])

  const handleSave = useCallback(async () => {
    const payload = { ...flow, nodes: nodesToDefs(), edges: edgesToDefs(), globals: flow.globals || [] }
    const wid = payload.workflow_id || prompt('请输入流程 ID（如 my_flow_v1）：')
    if (!wid) return
    payload.workflow_id = wid
    try {
      const method = workflowId ? 'PUT' : 'POST'
      const resp = await fetch(`/orchestrator/workflow/${wid}`, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
      const result = await resp.json()
      if (!resp.ok) { const errs = result.detail?.errors || [result.detail || '保存失败']; setSaveMsg('✗ ' + (Array.isArray(errs) ? errs.join('; ') : errs)); return }
      setFlow(f => ({ ...f, version: result.version, workflow_id: wid }))
      setIsDirty(false); setSaveMsg(`✓ 已保存 (v${result.version})`)
      if (!workflowId) navigate(`/admin/flow-editor/${wid}`, { replace: true })
    } catch (err: any) { setSaveMsg('✗ ' + (err.message || '保存失败')) }
    setTimeout(() => setSaveMsg(''), 4000)
  }, [nodesToDefs, edgesToDefs, flow, workflowId, navigate])

  // ── 绑定场景 ──
  const handleBindCategory = useCallback(async () => {
    if (!bindingCat || !flow.workflow_id) return
    setBindingStatus('绑定中…')
    try {
      const resp = await fetch('/orchestrator/workflow-binding', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ category: bindingCat, workflow_id: flow.workflow_id }),
      })
      if (!resp.ok) { const err = await resp.json(); setBindingStatus('✗ ' + (err.detail || '绑定失败')); return }
      setBindingStatus(`✓ 已绑定 ${bindingCat} → ${flow.workflow_id}`)
      setShowBindingUi(false)
    } catch (err: any) { setBindingStatus('✗ ' + (err.message || '绑定失败')) }
    setTimeout(() => setBindingStatus(''), 4000)
  }, [bindingCat, flow.workflow_id])

  // ── Fullscreen ──

  const handleFullscreen = useCallback(() => {
    const el = reactFlowWrapper.current
    if (!el) return
    if (!document.fullscreenElement) {
      el.requestFullscreen?.().catch(() => {})
    } else {
      document.exitFullscreen?.()
    }
  }, [])

  // ── Auto layout ──

  const handleAutoLayout = useCallback(() => {
    const { nodes: ln, edges: le } = buildEditorGraph({ ...flow, nodes: nodesToDefs(), edges: edgesToDefs() })
    setNodes(ln); setEdges(le); push({ nodes: ln, edges: le })
  }, [nodesToDefs, edgesToDefs, flow, push])

  // ── Preview ──

  const previewGraph = useMemo(() => {
    if (!isPreview) return { nodes, edges }
    const fns: FlowNodeDef[] = nodes.map(n => {
      const d = n.data as any
      return { id: n.id, type: d.type || d.nodeType || 'action', name: d.name || d.label || n.id }
    })
    const fes: FlowEdgeDef[] = edges.map(e => ({
      from: e.source, to: e.target, order: (e.data as any)?.order ?? 0,
      condition: (e.data as any)?.condition, label: (e.data as any)?.label,
    }))
    return layoutFlow(fns, fes, {})
  }, [isPreview, nodes, edges])
  const previewNodes = previewGraph.nodes
  const previewEdges = previewGraph.edges

  const nodeTypes: any = useMemo(() => isPreview ? { flowNode: FlowNodeComponent } : { editableFlowNode: EditableFlowNode }, [isPreview])
  const edgeTypes: any = useMemo(() => isPreview ? { flowEdge: FlowEdgeComponent } : {}, [isPreview])

  const isCanvasEmpty = nodes.length === 0

  return (
    <ReactFlowProvider>
    <div className="flex flex-col h-full" style={{ background: 'var(--theme-bg-secondary, #F5F7FA)' }}>
      {/* ── Toolbar ── */}
      <div className="flex items-center gap-2 px-4 py-2.5 shrink-0" style={{ background: 'var(--bg-card-solid, #fff)', borderBottom: '1px solid var(--theme-border-light, #E2E8F0)' }}>
        <button onClick={() => navigate(-1)}
          className="flex items-center gap-1 px-2 py-1.5 rounded-md text-xs font-medium transition-all"
          style={{ background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}
          title="返回">
          <ArrowLeft className="w-3.5 h-3.5" />返回
        </button>

        <span className="text-sm font-semibold mr-2" style={{ color: 'var(--theme-text-primary)' }}>
          {flow.name || '新建流程'}
        </span>

        <div className="w-px h-5 mx-1" style={{ background: 'var(--theme-border-light, #E2E8F0)' }} />

        <button onClick={handleSave}
          className="flex items-center gap-1.5 px-4 py-1.5 rounded-md text-xs font-semibold transition-all"
          style={{ background: 'var(--theme-primary)', color: 'var(--color-text-on-primary, #fff)' }}>
          <Save className="w-3.5 h-3.5" />保存
        </button>

        {/* ── 绑定场景 ── */}
        {workflowId && (
          <div className="relative">
            <button onClick={() => setShowBindingUi(v => !v)}
              className="flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium transition-all"
              style={showBindingUi ? { background: 'var(--theme-primary)', color: 'var(--color-text-on-primary, #fff)' } : { background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
              <Link className="w-3.5 h-3.5" />绑定场景
            </button>
            {showBindingUi && (
              <div className="absolute top-full left-0 mt-1 p-3 rounded-lg z-50 shadow-lg min-w-[220px]"
                style={{ background: 'var(--bg-card-solid, #fff)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
                <div className="text-xs font-medium mb-2" style={{ color: 'var(--theme-text-primary)' }}>将此流程绑定到哪个场景？</div>
                <select
                  value={bindingCat}
                  onChange={e => setBindingCat(e.target.value)}
                  className="w-full px-2 py-1.5 rounded text-xs mb-2"
                  style={{ background: 'var(--bg-hover, #F1F5F9)', border: '1px solid var(--theme-border-light, #E2E8F0)', color: 'var(--theme-text-primary)' }}>
                  <option value="">— 选择场景 —</option>
                  {categories.map(c => (
                    <option key={c.value} value={c.value}>{c.agent_label}（{c.value}）</option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <button onClick={handleBindCategory} disabled={!bindingCat}
                    className="flex-1 px-3 py-1.5 rounded text-xs font-medium disabled:opacity-40"
                    style={{ background: 'var(--theme-primary)', color: 'var(--color-text-on-primary, #fff)' }}>
                    确认绑定
                  </button>
                  <button onClick={() => setShowBindingUi(false)}
                    className="px-3 py-1.5 rounded text-xs"
                    style={{ background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
                    取消
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── 全局 Toast ── */}
        {bindingStatus && (
          <div className="fixed top-6 left-1/2 -translate-x-1/2 z-[100] px-5 py-3 rounded-xl shadow-2xl text-sm font-medium animate-[fadeIn_0.2s_ease]"
            style={{
              background: bindingStatus.startsWith('✓') ? 'color-mix(in srgb, var(--success-base) 95%, #fff)' : bindingStatus.startsWith('✗') ? 'color-mix(in srgb, var(--error-base) 95%, #fff)' : 'var(--bg-card-solid, #fff)',
              color: bindingStatus.startsWith('✓') ? '#fff' : bindingStatus.startsWith('✗') ? '#fff' : 'var(--theme-text-primary)',
              border: '1px solid ' + (bindingStatus.startsWith('✓') ? 'var(--success-base)' : bindingStatus.startsWith('✗') ? 'var(--error-base)' : 'var(--theme-border-light)'),
            }}>
            {bindingStatus}
          </div>
        )}

        <button onClick={undo} disabled={!canUndo}
          className="flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium transition-all disabled:opacity-30"
          style={{ background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
          <Undo2 className="w-3.5 h-3.5" />撤销
        </button>

        <button onClick={redo} disabled={!canRedo}
          className="flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium transition-all disabled:opacity-30"
          style={{ background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
          <Redo2 className="w-3.5 h-3.5" />重做
        </button>

        <div className="w-px h-5 mx-1" style={{ background: 'var(--theme-border-light, #E2E8F0)' }} />

        <button onClick={handleAutoLayout}
          className="flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium transition-all"
          style={{ background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
          <Layout className="w-3.5 h-3.5" />自动排版
        </button>

        <button onClick={() => setIsPreview(p => !p)}
          className="flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium transition-all"
          style={isPreview ? { background: 'var(--theme-primary)', color: 'var(--color-text-on-primary, #fff)' } : { background: 'var(--bg-hover, #F1F5F9)', color: 'var(--theme-text-secondary)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
          {isPreview ? <><EyeOff className="w-3.5 h-3.5" />退出预览</> : <><Eye className="w-3.5 h-3.5" />预览效果</>}
        </button>

        <div className="flex-1" />

        <button onClick={() => setShowHelp(h => !h)}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs"
          style={{ color: showHelp ? 'var(--theme-primary)' : 'var(--theme-text-secondary)' }}>
          <HelpCircle className="w-3.5 h-3.5" />{showHelp ? '隐藏提示' : '显示提示'}
        </button>

        {saveMsg && (
          <span className="text-xs px-2 py-1 rounded" style={{ color: saveMsg.startsWith('✓') ? 'var(--success-base)' : 'var(--error-base)', background: saveMsg.startsWith('✓') ? 'color-mix(in srgb, var(--success-base) 12%, transparent)' : 'color-mix(in srgb, var(--error-base) 12%, transparent)' }}>
            {saveMsg}
          </span>
        )}
      </div>

      {/* ── Main ── */}
      <div className="flex flex-1 min-h-0">
        {!isPreview && (
          <div className="w-44 shrink-0 p-3 border-r flex flex-col gap-3 overflow-y-auto" style={{ background: 'var(--bg-card-solid, #fff)', borderColor: 'var(--theme-border-light, #E2E8F0)' }}>
            <NodePalette />
            <GlobalVarsPanel
              globals={flow.globals || []}
              onChange={(g) => { setFlow(f => ({ ...f, globals: g })); setIsDirty(true) }}
            />
          </div>
        )}

        <div ref={reactFlowWrapper} className="flex-1 min-w-0 relative">
          {/* Help overlay */}
          {showHelp && !isPreview && isCanvasEmpty && (
            <div className="absolute inset-0 z-10 flex items-center justify-center pointer-events-none">
              <div className="pointer-events-auto text-center max-w-sm px-6 py-8 rounded-2xl" style={{ background: 'var(--bg-card-solid, #fff)', boxShadow: 'var(--shadow-lg)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}>
                <h3 className="text-sm font-semibold mb-2" style={{ color: 'var(--theme-text-primary)' }}>如何开始</h3>
                <div className="text-xs text-left space-y-2" style={{ color: 'var(--theme-text-secondary)' }}>
                  <p>1. 从<b>左侧面板</b>拖节点到画布（流程需含一个<b>开始</b>和一个<b>完成</b>节点）</p>
                  <p>2. 从一个节点的<b>右侧圆点</b>拖线连到另一个节点</p>
                  <p>3. <b>点击节点</b>或连线，在右侧面板编辑属性</p>
                  <p>4. 编辑完成后点<b>「保存」</b></p>
                  <p className="mt-2" style={{ color: 'var(--theme-text-secondary)' }}>从「开始」出发、以「完成」结束，中间串联动作/连接器节点</p>
                </div>
                <button onClick={() => setShowHelp(false)}
                  className="mt-4 px-4 py-1.5 rounded-md text-xs font-medium"
                  style={{ background: 'var(--theme-primary)', color: 'var(--color-text-on-primary, #fff)' }}>
                  知道了
                </button>
              </div>
            </div>
          )}

          <ReactFlow
            nodes={isPreview ? previewNodes : nodes}
            edges={isPreview ? previewEdges : edges}
            onNodesChange={isPreview ? undefined : onNodesChange}
            onEdgesChange={isPreview ? undefined : onEdgesChange}
            onConnect={isPreview ? undefined : onConnect}
            onDrop={isPreview ? undefined : onDrop}
            onDragOver={onDragOver}
            onNodeClick={onNodeClick}
            onEdgeClick={onEdgeClick}
            onPaneClick={onPaneClick}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            fitView
            fitViewOptions={{ padding: 0.3 }}
            proOptions={{ hideAttribution: true }}
            nodesDraggable={!isPreview}
            nodesConnectable={!isPreview}
            elementsSelectable={true}
            style={{ background: 'var(--theme-bg-base, #F8FAFC)' }}
          >
            <Background color="var(--theme-border-light, #CBD5E1)" gap={24} size={1} />
            <Controls style={{ background: 'var(--bg-card-solid, #fff)', borderRadius: '8px', border: '1px solid var(--theme-border-light, #E2E8F0)', boxShadow: 'var(--shadow-sm)' } as React.CSSProperties}>
              <ControlButton onClick={handleFullscreen} title="全屏">
                <Maximize />
              </ControlButton>
            </Controls>
            <MiniMap
              style={{ width: 150, height: 100, background: 'var(--bg-card)', borderRadius: 'var(--radius-md)', border: '1px solid var(--theme-border-light, #E2E8F0)' }}
              nodeColor="color-mix(in srgb, var(--theme-primary) 40%, transparent)"
              nodeStrokeWidth={0}
              nodeBorderRadius={3}
              maskColor="transparent"
              maskStrokeColor="color-mix(in srgb, var(--theme-primary) 45%, transparent)"
              maskStrokeWidth={2}
              pannable
              zoomable
            />
          </ReactFlow>
        </div>

        {!isPreview && (
          <div className="w-64 shrink-0 p-3 overflow-y-auto border-l" style={{ background: 'var(--bg-card-solid, #fff)', borderColor: 'var(--theme-border-light, #E2E8F0)' }}>
            <PropertyPanel
              selectedNode={selectedNode}
              selectedEdge={selectedEdge}
              workflows={workflows}
              onNodeUpdate={handleNodeUpdate}
              onEdgeUpdate={handleEdgeUpdate}
            />
          </div>
        )}
      </div>

      {/* ── Status bar ── */}
      <div className="flex items-center gap-4 px-4 py-1.5 text-[11px] shrink-0"
        style={{ background: 'var(--bg-card-solid, #fff)', borderTop: '1px solid var(--theme-border-light, #E2E8F0)', color: 'var(--theme-text-secondary)' }}>
        <span style={{ color: 'var(--theme-text-primary)', fontWeight: 500 }}>
          {flow.workflow_id || '未命名'} · v{flow.version}
        </span>
        <span>{nodes.length} 节点 · {edges.length} 连线</span>
        {isDirty && <span style={{ color: 'var(--warning-base)' }}>未保存</span>}
        {!isPreview && <span className="ml-auto">← 左侧拖节点 · 画布连线 · 右侧改属性 →</span>}
      </div>
    </div>
    </ReactFlowProvider>
  )
}
