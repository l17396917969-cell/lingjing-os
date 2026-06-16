import { useMemo, useState, type ReactNode } from 'react'
import type { Edge, Node } from '@xyflow/react'
import type { ForgeNodeData } from './ForgeCanvas'

interface CypherPreviewProps {
  nodes: Node<ForgeNodeData>[]
  edges: Edge[]
}

function generateCypher(nodes: Node<ForgeNodeData>[], edges: Edge[]): string {
  if (nodes.length === 0) {
    return '// 拖拽本体节点到画布开始构建'
  }

  const lines: string[] = []

  nodes.forEach((node, i) => {
    const d = node.data
    lines.push(`CREATE (n${i}:${d.ontologyId} {name: '${d.label}'})`)
  })

  edges.forEach((edge) => {
    const srcIdx = nodes.findIndex((n) => n.id === edge.source)
    const tgtIdx = nodes.findIndex((n) => n.id === edge.target)

    if (srcIdx >= 0 && tgtIdx >= 0) {
      lines.push(`CREATE (n${srcIdx})-[:RELATES_TO]->(n${tgtIdx})`)
    }
  })

  return lines.join('\n')
}

function highlightLine(line: string): ReactNode[] {
  const tokens = line.match(/'[^']*'|CREATE|MATCH|WHERE|RETURN|:[A-Za-z_][A-Za-z0-9_]*|[()\[\]]|\s+|[^\s()\[\]]+/g) ?? []

  return tokens.map((token, index) => {
    if (/^(CREATE|MATCH|WHERE|RETURN)$/.test(token)) {
      return (
        <span key={`${token}-${index}`} className="text-[#0066CC] font-bold">
          {token}
        </span>
      )
    }

    if (/^:[A-Za-z_][A-Za-z0-9_]*$/.test(token)) {
      return (
        <span key={`${token}-${index}`} className="text-[#0099AA]">
          {token}
        </span>
      )
    }

    if (/^'[^']*'$/.test(token)) {
      return (
        <span key={`${token}-${index}`} className="text-[#00A383]">
          {token}
        </span>
      )
    }

    if (/^[()\[\]]$/.test(token)) {
      return (
        <span key={`${token}-${index}`} className="text-slate-400">
          {token}
        </span>
      )
    }

    return <span key={`${token}-${index}`}>{token}</span>
  })
}

export default function CypherPreview({ nodes, edges }: CypherPreviewProps) {
  const [copied, setCopied] = useState(false)

  const cypher = useMemo(() => generateCypher(nodes, edges), [nodes, edges])
  const lines = useMemo(() => cypher.split('\n'), [cypher])

  const handleCopy = async () => {
    await navigator.clipboard.writeText(cypher)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1200)
  }

  return (
    <div className="glass-panel p-4 h-full flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-800">Cypher 查询预览</h3>
        <button
          type="button"
          onClick={() => {
            void handleCopy()
          }}
          className="rounded-lg border border-[rgba(28,102,196,0.15)] bg-[rgba(0,102,204,0.05)] px-3 py-1.5 text-xs text-slate-700 transition hover:bg-[rgba(0,102,204,0.08)]"
        >
          {copied ? '已复制' : 'Copy'}
        </button>
      </div>

      <pre className="font-mono text-sm bg-[rgba(28,102,196,0.04)] p-4 rounded-xl overflow-auto max-h-96 text-slate-700 whitespace-pre-wrap break-words">
        {lines.map((line, idx) => (
          <div key={`line-${idx}`}>{highlightLine(line)}</div>
        ))}
      </pre>
    </div>
  )
}
