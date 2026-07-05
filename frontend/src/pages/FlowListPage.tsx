/**
 * FlowListPage — card-grid list of orchestration flows.
 *
 * Each flow = one card (name / category / version / id / counts / updated).
 * Whole card clickable → editor. Hover → delete (confirm). Last cell = new card.
 * All colors via var() tokens. Edge-to-edge (AppShell --agent whitelist).
 * Route: /admin/flow-list
 */
import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus, Trash2, AlertTriangle, Upload, Download } from 'lucide-react'

interface FlowSummary {
  workflow_id: string
  name: string
  version: number
  category: string
  status: string
  node_count: number
  edge_count: number
  updated_at: string | null
}

const CATEGORY_LABEL: Record<string, string> = {
  po_expedite: '采购催单',
  process_revision: '工艺升版',
  po_overdue: 'PO 逾期',
  po_at_risk: 'PO 风险',
  low_completeness: '齐套不足',
  permission_expire: '权限到期',
  equipment_calibration: '设备校准',
  no_supplier_substitution: '无供应商替代',
}

function categoryLabel(cat: string): string {
  return CATEGORY_LABEL[cat] || cat || '未分类'
}

export default function FlowListPage() {
  const navigate = useNavigate()
  const [flows, setFlows] = useState<FlowSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [confirmId, setConfirmId] = useState<string | null>(null)
  const [errMsg, setErrMsg] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    fetch('/orchestrator/workflow')
      .then((r) => r.json())
      .then((data: FlowSummary[]) => { setFlows(Array.isArray(data) ? data : []); setLoading(false) })
      .catch(() => { setErrMsg('加载流程列表失败'); setLoading(false) })
  }, [])

  useEffect(() => { load() }, [load])

  const handleToggleStatus = useCallback(async (wid: string, current: string) => {
    const action = current === 'published' ? 'unpublish' : 'publish'
    try {
      const resp = await fetch(`/orchestrator/workflow/${wid}/${action}`, { method: 'POST' })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        setErrMsg('✗ ' + (body.detail || '操作失败'))
        setTimeout(() => setErrMsg(''), 4000)
        return
      }
      load()
    } catch {
      setErrMsg('✗ 请求失败')
      setTimeout(() => setErrMsg(''), 4000)
    }
  }, [load])

  const handleDelete = useCallback(async (wid: string) => {
    try {
      const resp = await fetch(`/orchestrator/workflow/${wid}`, { method: 'DELETE' })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        setErrMsg('✗ ' + (body.detail || '删除失败'))
        setTimeout(() => setErrMsg(''), 4000)
        return
      }
      setConfirmId(null)
      load()
    } catch {
      setErrMsg('✗ 删除请求失败')
      setTimeout(() => setErrMsg(''), 4000)
    }
  }, [load])

  return (
    <div className="flex flex-col h-full" style={{ background: 'var(--bg-base)' }}>
      {/* Error toast (floating, no layout shift) */}
      {errMsg && (
        <div className="absolute top-3 right-4 z-40 text-xs px-3 py-1.5 rounded-lg"
          style={{ color: 'var(--error-base)', background: 'color-mix(in srgb, var(--error-base) 12%, transparent)', border: '1px solid color-mix(in srgb, var(--error-base) 25%, transparent)' }}>
          {errMsg}
        </div>
      )}

      {/* Card grid */}
      <div className="flex-1 min-h-0 overflow-y-auto p-6">
        {loading ? (
          <div className="flex items-center justify-center h-40 text-sm" style={{ color: 'var(--theme-text-secondary)' }}>
            加载中…
          </div>
        ) : (
          <div className="grid gap-4" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))' }}>
            {flows.map((f) => (
              <FlowCard
                key={f.workflow_id}
                flow={f}
                onEdit={() => navigate(`/admin/flow-editor/${f.workflow_id}`)}
                onAskDelete={() => setConfirmId(f.workflow_id)}
                onToggleStatus={() => handleToggleStatus(f.workflow_id, f.status)}
              />
            ))}

            {/* New card */}
            <button
              onClick={() => navigate('/admin/flow-editor')}
              className="flex flex-col items-center justify-center gap-2 rounded-xl transition-all duration-200 min-h-[148px]"
              style={{
                background: 'transparent',
                border: '1.5px dashed var(--theme-border-light)',
                color: 'var(--theme-text-secondary)',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = 'var(--theme-primary)'
                e.currentTarget.style.color = 'var(--theme-primary)'
                e.currentTarget.style.background = 'color-mix(in srgb, var(--theme-primary) 5%, transparent)'
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = 'var(--theme-border-light)'
                e.currentTarget.style.color = 'var(--theme-text-secondary)'
                e.currentTarget.style.background = 'transparent'
              }}
            >
              <Plus className="w-6 h-6" />
              <span className="text-sm font-medium">新建流程</span>
            </button>
          </div>
        )}

        {/* Empty state (no flows, not loading) */}
        {!loading && flows.length === 0 && (
          <div className="flex flex-col items-center justify-center gap-2 mt-8 text-center" style={{ color: 'var(--theme-text-secondary)' }}>
            <p className="text-sm">还没有任何流程</p>
            <p className="text-xs">点击上方「新建流程」卡片开始编排</p>
          </div>
        )}
      </div>

      {/* Delete confirm */}
      {confirmId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center"
          style={{ background: 'color-mix(in srgb, var(--theme-text-primary) 30%, transparent)' }}
          onClick={() => setConfirmId(null)}>
          <div className="rounded-xl p-5 max-w-xs w-full mx-4"
            style={{ background: 'var(--bg-card-solid)', border: '1px solid var(--theme-border-light)', boxShadow: 'var(--shadow-lg)' }}
            onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center gap-2 mb-2">
              <AlertTriangle className="w-4 h-4" style={{ color: 'var(--warning-base)' }} />
              <h3 className="text-sm font-semibold" style={{ color: 'var(--theme-text-primary)' }}>确认删除</h3>
            </div>
            <p className="text-xs mb-4" style={{ color: 'var(--theme-text-secondary)' }}>
              删除流程「{confirmId}」后不可恢复。被其他流程作为子流程引用时将拒绝删除。
            </p>
            <div className="flex justify-end gap-2">
              <button onClick={() => setConfirmId(null)}
                className="px-3 py-1.5 rounded-md text-xs font-medium"
                style={{ background: 'var(--bg-hover)', color: 'var(--theme-text-secondary)' }}>
                取消
              </button>
              <button onClick={() => handleDelete(confirmId)}
                className="px-3 py-1.5 rounded-md text-xs font-semibold"
                style={{ background: 'var(--error-base)', color: 'var(--bg-card-solid)' }}>
                删除
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Single flow card ──

function FlowCard({
  flow,
  onEdit,
  onAskDelete,
  onToggleStatus,
}: {
  flow: FlowSummary
  onEdit: () => void
  onAskDelete: () => void
  onToggleStatus: () => void
}) {
  const [hover, setHover] = useState(false)
  const isPublished = flow.status === 'published'
  return (
    <div
      onClick={onEdit}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      className="relative flex flex-col gap-3 rounded-xl p-4 cursor-pointer transition-all duration-200 min-h-[148px]"
      style={{
        background: 'var(--bg-card)',
        border: `1px solid ${hover ? 'var(--theme-primary)' : 'var(--theme-border-light)'}`,
        boxShadow: hover ? 'var(--shadow-md)' : 'var(--shadow-sm)',
      }}
    >
      {/* Top: category tag + status badge */}
      <div className="flex items-center gap-2">
        <span className="text-[10px] px-2 py-0.5 rounded-full"
          style={{ background: 'color-mix(in srgb, var(--theme-secondary) 15%, transparent)', color: 'var(--theme-secondary)' }}>
          {categoryLabel(flow.category)}
        </span>
        <span className="flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full"
          style={{
            background: isPublished
              ? 'color-mix(in srgb, var(--success-base) 14%, transparent)'
              : 'color-mix(in srgb, var(--theme-text-secondary) 12%, transparent)',
            color: isPublished ? 'var(--success-base)' : 'var(--theme-text-secondary)',
          }}>
          <span className="w-1.5 h-1.5 rounded-full" style={{ background: 'currentColor' }} />
          {isPublished ? '已发布' : '草稿'}
        </span>
        {/* Actions on hover */}
        {hover && (
          <div className="ml-auto flex items-center gap-1">
            <button
              onClick={(e) => { e.stopPropagation(); onToggleStatus() }}
              className="flex items-center justify-center w-6 h-6 rounded-md transition-colors"
              style={
                isPublished
                  ? { color: 'var(--theme-text-secondary)', background: 'var(--bg-hover)' }
                  : { color: 'var(--success-base)', background: 'color-mix(in srgb, var(--success-base) 12%, transparent)' }
              }
              title={isPublished ? '下线（转草稿）' : '发布'}
            >
              {isPublished ? <Download className="w-3.5 h-3.5" /> : <Upload className="w-3.5 h-3.5" />}
            </button>
            <button
              onClick={(e) => { e.stopPropagation(); onAskDelete() }}
              className="flex items-center justify-center w-6 h-6 rounded-md transition-colors"
              style={{ color: 'var(--error-base)', background: 'color-mix(in srgb, var(--error-base) 10%, transparent)' }}
              title="删除流程"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* Name */}
      <div className="flex-1 min-w-0">
        <div className="text-sm font-semibold truncate" style={{ color: 'var(--theme-text-primary)' }}>
          {flow.name || flow.workflow_id}
        </div>
        <div className="text-[11px] font-mono truncate mt-0.5" style={{ color: 'var(--theme-text-secondary)' }}>
          {flow.workflow_id}
        </div>
      </div>

      {/* Footer: counts + version + updated */}
      <div className="flex items-center gap-2 text-[10px]" style={{ color: 'var(--theme-text-secondary)' }}>
        <span>{flow.node_count} 节点 · {flow.edge_count} 连线</span>
        <span className="ml-auto">v{flow.version}</span>
        {flow.updated_at && <span>· {flow.updated_at}</span>}
      </div>
    </div>
  )
}
