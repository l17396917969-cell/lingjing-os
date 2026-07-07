/**
 * GlobalVarsPanel — editor for workflow-level global variables.
 *
 * Globals seed ctx.variables as `global.<name>` at run start (engine.py:336).
 * Referenced in conditions / inputs via ${global.name}.
 * Light-theme oriented, all colors via var() tokens.
 */
import { Plus, Trash2, Variable } from 'lucide-react'
import type { GlobalVarDef } from './types'

interface GlobalVarsPanelProps {
  globals: GlobalVarDef[]
  onChange: (globals: GlobalVarDef[]) => void
}

const VAR_TYPES: GlobalVarDef['type'][] = ['text', 'number', 'boolean', 'date', 'object_array']

const inputStyle: React.CSSProperties = {
  background: 'color-mix(in srgb, var(--theme-primary) 5%, transparent)',
  borderColor: 'color-mix(in srgb, var(--theme-primary) 15%, transparent)',
  color: 'var(--theme-text-primary)',
}

export default function GlobalVarsPanel({ globals, onChange }: GlobalVarsPanelProps) {
  const add = () => onChange([...globals, { name: '', type: 'text', default: '' }])
  const remove = (i: number) => onChange(globals.filter((_, idx) => idx !== i))
  const update = (i: number, patch: Partial<GlobalVarDef>) =>
    onChange(globals.map((g, idx) => (idx === i ? { ...g, ...patch } : g)))

  return (
    <div
      className="flex flex-col gap-2 p-3 rounded-xl border"
      style={{
        background: 'color-mix(in srgb, var(--bg-card) 90%, transparent)',
        borderColor: 'color-mix(in srgb, var(--theme-primary) 10%, transparent)',
      }}
    >
      <div className="flex items-center gap-1.5">
        <Variable className="w-3.5 h-3.5" style={{ color: 'var(--theme-secondary)' }} />
        <h4 className="text-xs font-semibold flex-1" style={{ color: 'var(--theme-text-secondary)' }}>
          全局变量
        </h4>
        <button
          onClick={add}
          className="flex items-center justify-center w-5 h-5 rounded"
          style={{ background: 'color-mix(in srgb, var(--theme-primary) 12%, transparent)', color: 'var(--theme-primary)' }}
          title="新增全局变量"
        >
          <Plus className="w-3 h-3" />
        </button>
      </div>

      {globals.length === 0 && (
        <p className="text-[10px]" style={{ color: 'var(--theme-text-secondary)' }}>
          暂无。条件/入参可用 ${'{'}global.名称{'}'} 引用
        </p>
      )}

      {globals.map((g, i) => (
        <div
          key={i}
          className="flex flex-col gap-1 p-2 rounded-lg"
          style={{ background: 'color-mix(in srgb, var(--theme-primary) 4%, transparent)' }}
        >
          <div className="flex items-center gap-1">
            <input
              value={g.name}
              onChange={(e) => update(i, { name: e.target.value })}
              placeholder="变量名"
              className="flex-1 min-w-0 px-1.5 py-1 rounded border text-[11px]"
              style={inputStyle}
            />
            <button
              onClick={() => remove(i)}
              className="shrink-0 flex items-center justify-center w-5 h-5 rounded"
              style={{ color: 'var(--error-base)' }}
              title="删除"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          </div>
          <div className="flex items-center gap-1">
            <select
              value={g.type || 'text'}
              onChange={(e) => update(i, { type: e.target.value as GlobalVarDef['type'] })}
              className="px-1.5 py-1 rounded border text-[11px]"
              style={inputStyle}
            >
              {VAR_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
            <input
              value={g.default == null ? '' : String(g.default)}
              onChange={(e) => update(i, { default: e.target.value })}
              placeholder="默认值"
              className="flex-1 min-w-0 px-1.5 py-1 rounded border text-[11px]"
              style={inputStyle}
            />
          </div>
        </div>
      ))}
    </div>
  )
}
