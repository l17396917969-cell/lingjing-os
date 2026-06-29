import { useState, useEffect, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { ChevronDown, ChevronRight, Loader2, Plus, Pencil, Trash2, X } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import { useRole } from '@/context/RoleContext';
import '@/styles/admin-rules.css';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || 'http://localhost:8082';

const DRIVERS = ['mock_objects', 'inventree_api', 'mysql'] as const;
const OPERATORS = ['lt_today', 'near_days', 'le_days_threshold', 'lt', 'le', 'gt', 'ge'] as const;
const THRESHOLD_KINDS = ['const', 'self_field', 'linked_object'] as const;

const DRIVER_LABELS: Record<string, string> = {
  mock_objects: '模拟数据',
  inventree_api: 'InvenTree API',
  mysql: 'MySQL',
};

const OPERATOR_LABELS: Record<string, string> = {
  lt_today: '< 今天（已逾期）',
  near_days: '临近天数窗口',
  le_days_threshold: '≤ 阈值天数',
  lt: '< 阈值',
  le: '≤ 阈值',
  gt: '> 阈值',
  ge: '≥ 阈值',
};

const THRESHOLD_LABELS: Record<string, string> = {
  const: '常量',
  self_field: '对象自身字段',
  linked_object: '关联对象属性',
};

type RuleDict = Record<string, unknown>;

const EMPTY_RULE: RuleDict = {
  rule_id: '',
  description: '',
  source: { driver: 'mock_objects', object_prefix: '' },
  trigger: { field: '', operator: 'lt_today', threshold: { kind: 'const', value: '' } },
  filter: [],
  conditions: [],
  context_fields: [],
  emit: {
    proposal_id_tpl: '',
    event_id_tpl: '',
    category: '',
    recommendation_path: '',
    agent_role: '',
  },
  heal: { dismiss_reason: '' },
};

function safeJson(v: unknown): string {
  try { return JSON.stringify(v, null, 2); } catch { return '[]'; }
}

function parseJson(s: string, fallback: unknown): unknown {
  try { return JSON.parse(s); } catch { return fallback; }
}

// ── RuleDrawer ─────────────────────────────────────────────────────────────

interface DrawerProps {
  rule: RuleDict | null;
  roles: string[];
  onClose: () => void;
  onSave: (rule: RuleDict, isNew: boolean) => Promise<void>;
}

function RuleDrawer({ rule, roles, onClose, onSave }: DrawerProps) {
  const isNew = !rule;
  const [form, setForm] = useState<RuleDict>(rule ?? EMPTY_RULE);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [filterJson, setFilterJson] = useState(() => safeJson(rule?.filter ?? []));
  const [condJson, setCondJson] = useState(() => safeJson(rule?.conditions ?? []));
  const [ctxJson, setCtxJson] = useState(() => safeJson(rule?.context_fields ?? []));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const src = (form.source as Record<string, string>) ?? {};
  const trg = (form.trigger as Record<string, unknown>) ?? {};
  const thr = (trg.threshold as Record<string, unknown>) ?? {};
  const emit = (form.emit as Record<string, string>) ?? {};
  const heal = (form.heal as Record<string, string>) ?? {};

  function set(path: string[], val: unknown) {
    setForm(prev => {
      const copy = structuredClone(prev);
      let cur: Record<string, unknown> = copy as Record<string, unknown>;
      for (let i = 0; i < path.length - 1; i++) {
        cur = cur[path[i]] as Record<string, unknown>;
      }
      cur[path[path.length - 1]] = val;
      return copy;
    });
  }

  async function handleSave() {
    if (!String(form.rule_id).trim()) { setError('rule_id 不能为空'); return; }
    const op = String(trg.operator ?? '');
    if (!OPERATORS.includes(op as typeof OPERATORS[number])) {
      setError(`operator 不合法: ${op}`); return;
    }
    const payload: RuleDict = {
      ...form,
      filter: parseJson(filterJson, []),
      conditions: parseJson(condJson, []),
      context_fields: parseJson(ctxJson, []),
    };
    setSaving(true);
    setError('');
    try {
      await onSave(payload, isNew);
      onClose();
    } catch (e: unknown) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  }

  const showThreshold = String(trg.operator ?? '') !== 'lt_today';

  return createPortal(
    <div className="pj-hv3-card-modal-mask" onClick={onClose}>
      <div className="pj-hv3-card-modal pj-rules-modal" onClick={e => e.stopPropagation()}>

        {/* 标题行 */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
          <h3 className="pj-hv3-card-modal-title" style={{ margin: 0 }}>
            {isNew ? '新建规则' : `编辑规则 · ${form.rule_id}`}
          </h3>
          <button className="pj-icon-btn" onClick={onClose}><X size={16} /></button>
        </div>

        {/* 表单（可滚动） */}
        <div className="pj-schema-form pj-rules-modal-body">

          <label className="pj-schema-field">
            <span className="pj-schema-field-label">规则 ID *</span>
            <input className="pj-schema-field-input" value={String(form.rule_id ?? '')}
              onChange={e => set(['rule_id'], e.target.value)}
              disabled={!isNew} placeholder="如 po_overdue" />
          </label>

          <label className="pj-schema-field">
            <span className="pj-schema-field-label">描述</span>
            <input className="pj-schema-field-input" value={String(form.description ?? '')}
              onChange={e => set(['description'], e.target.value)} />
          </label>

          <div className="pj-rules-field-row">
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">数据驱动 *</span>
              <select className="pj-schema-field-input pj-rules-select" value={src.driver ?? 'mock_objects'}
                onChange={e => set(['source', 'driver'], e.target.value)}>
                {DRIVERS.map(d => <option key={d} value={d}>{DRIVER_LABELS[d] ?? d}</option>)}
              </select>
            </label>
            {src.driver === 'mock_objects' && (
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">对象前缀 *</span>
                <input className="pj-schema-field-input" value={src.object_prefix ?? ''}
                  onChange={e => set(['source', 'object_prefix'], e.target.value)}
                  placeholder="如 po:" />
              </label>
            )}
          </div>

          <div className="pj-rules-field-row">
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">触发字段</span>
              <input className="pj-schema-field-input" value={String(trg.field ?? '')}
                onChange={e => set(['trigger', 'field'], e.target.value)}
                placeholder="如 data.expected_arrival" />
            </label>
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">比较方式 *</span>
              <select className="pj-schema-field-input pj-rules-select" value={String(trg.operator ?? 'lt_today')}
                onChange={e => set(['trigger', 'operator'], e.target.value)}>
                {OPERATORS.map(o => <option key={o} value={o}>{OPERATOR_LABELS[o] ?? o}</option>)}
              </select>
            </label>
          </div>

          {showThreshold && (
            <div className="pj-rules-field-row">
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">阈值来源</span>
                <select className="pj-schema-field-input pj-rules-select" value={String(thr.kind ?? 'const')}
                  onChange={e => set(['trigger', 'threshold', 'kind'], e.target.value)}>
                  {THRESHOLD_KINDS.map(k => <option key={k} value={k}>{THRESHOLD_LABELS[k] ?? k}</option>)}
                </select>
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">阈值</span>
                <input className="pj-schema-field-input" value={String(thr.value ?? '')}
                  onChange={e => set(['trigger', 'threshold', 'value'], e.target.value)}
                  placeholder="数值或字段路径" />
              </label>
            </div>
          )}

          <label className="pj-schema-field">
            <span className="pj-schema-field-label">分配角色</span>
            <select className="pj-schema-field-input pj-rules-select" value={emit.agent_role ?? ''}
              onChange={e => set(['emit', 'agent_role'], e.target.value)}>
              <option value="">（无）</option>
              {roles.map(r => <option key={r} value={r}>{r}</option>)}
            </select>
          </label>

          <div className="pj-rules-field-row">
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">决策分类</span>
              <input className="pj-schema-field-input" value={emit.category ?? ''}
                onChange={e => set(['emit', 'category'], e.target.value)}
                placeholder="如 po_expedite" />
            </label>
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">推荐动作路径</span>
              <input className="pj-schema-field-input" value={emit.recommendation_path ?? ''}
                onChange={e => set(['emit', 'recommendation_path'], e.target.value)}
                placeholder="如 po_expedite" />
            </label>
          </div>

          <div className="pj-rules-field-row">
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">提案 ID 模板</span>
              <input className="pj-schema-field-input" value={emit.proposal_id_tpl ?? ''}
                onChange={e => set(['emit', 'proposal_id_tpl'], e.target.value)}
                placeholder="PROP-PO-EXPEDITE-{po_id}" />
            </label>
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">事件 ID 模板</span>
              <input className="pj-schema-field-input" value={emit.event_id_tpl ?? ''}
                onChange={e => set(['emit', 'event_id_tpl'], e.target.value)}
                placeholder="EVT-PO-OVERDUE-{po_id}" />
            </label>
          </div>

          <label className="pj-schema-field">
            <span className="pj-schema-field-label">解除说明</span>
            <input className="pj-schema-field-input" value={heal.dismiss_reason ?? ''}
              onChange={e => set(['heal', 'dismiss_reason'], e.target.value)} />
          </label>

          {/* 高级字段（折叠） */}
          <button type="button" className="pj-rules-collapse" onClick={() => setAdvancedOpen(v => !v)}>
            {advancedOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            <span>高级字段（前置过滤 / 附加条件 / 上下文字段）</span>
          </button>

          {advancedOpen && (
            <>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">前置过滤（JSON 数组）</span>
                <textarea className="pj-schema-field-textarea" rows={3} value={filterJson}
                  onChange={e => setFilterJson(e.target.value)} />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">附加条件（JSON 数组）</span>
                <textarea className="pj-schema-field-textarea" rows={4} value={condJson}
                  onChange={e => setCondJson(e.target.value)} />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">上下文字段（JSON 数组）</span>
                <textarea className="pj-schema-field-textarea" rows={6} value={ctxJson}
                  onChange={e => setCtxJson(e.target.value)} />
              </label>
            </>
          )}
        </div>

        {error && <div className="pj-schema-form-error">{error}</div>}

        <div className="pj-hv3-card-modal-actions" style={{ marginTop: 16 }}>
          <button type="button" className="pj-hv3-card-modal-cancel" onClick={onClose} disabled={saving}>取消</button>
          <button type="button" className="pj-schema-modal-confirm" onClick={handleSave} disabled={saving}>
            {saving && <Loader2 size={14} className="pj-spin" style={{ marginRight: 4 }} />}
            保存
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}

// ── AdminRulesPage ─────────────────────────────────────────────────────────

export default function AdminRulesPage() {
  const { isAdmin } = useRole();
  const [rules, setRules] = useState<RuleDict[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [drawerRule, setDrawerRule] = useState<RuleDict | null | undefined>(undefined);
  const [toast, setToast] = useState('');
  const [roles, setRoles] = useState<string[]>([]);

  const loadRules = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${ONTOLOGY_API}/api/v1/admin/rules`);
      const json = await res.json();
      setRules(json.data ?? []);
    } catch {
      setError('加载规则失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadRules(); }, [loadRules]);

  useEffect(() => {
    fetch(`${ONTOLOGY_API}/api/roles`)
      .then(r => r.json())
      .then(j => setRoles((j.roles ?? []).map((r: Record<string, string>) => r.id)))
      .catch(() => {});
  }, []);

  function showToast(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(''), 3000);
  }

  async function handleSave(rule: RuleDict, isNew: boolean) {
    const id = String(rule.rule_id);
    const url = isNew
      ? `${ONTOLOGY_API}/api/v1/admin/rules`
      : `${ONTOLOGY_API}/api/v1/admin/rules/${id}`;
    const method = isNew ? 'POST' : 'PUT';
    const res = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rule),
    });
    const json = await res.json();
    if (json.code !== 0) throw new Error(json.message ?? '保存失败');
    showToast('规则已保存，下次巡检生效');
    loadRules();
  }

  async function handleDelete(ruleId: string) {
    if (!confirm(`确认删除规则 "${ruleId}"？`)) return;
    const res = await fetch(`${ONTOLOGY_API}/api/v1/admin/rules/${ruleId}`, { method: 'DELETE' });
    const json = await res.json();
    if (json.code !== 0) { alert(json.message ?? '删除失败'); return; }
    showToast(`规则 "${ruleId}" 已删除`);
    loadRules();
  }

  const srcLabel = (r: RuleDict) => {
    const s = r.source as Record<string, string> | undefined;
    return DRIVER_LABELS[s?.driver ?? ''] ?? s?.driver ?? '—';
  };
  const trgLabel = (r: RuleDict) => {
    const t = r.trigger as Record<string, unknown> | undefined;
    const field = String(t?.field ?? '').replace(/^data\./, '');
    const op = String(t?.operator ?? '');
    return field ? `${field} ${OPERATOR_LABELS[op] ?? op}` : (OPERATOR_LABELS[op] ?? (op || '—'));
  };

  return (
    <PageTransition>
      <div className="pj-admin-rules-page">
        <div className="pj-admin-rules-header">
          <h1 className="pj-admin-rules-title">巡检规则</h1>
          {isAdmin && (
            <button className="pj-sub-btn pj-sub-btn--approve" onClick={() => setDrawerRule(null)}>
              <Plus size={14} /> 新建规则
            </button>
          )}
        </div>

        {loading && (
          <div className="pj-admin-rules-loading">
            <Loader2 size={20} className="pj-spin" /> 加载中…
          </div>
        )}

        {error && <div className="pj-admin-rules-error">{error}</div>}

        {!loading && !error && (
          <div className="pj-admin-rules-table-wrap">
            <table className="pj-admin-rules-table">
              <thead>
                <tr>
                  <th>规则 ID</th>
                  <th>数据驱动</th>
                  <th>触发条件</th>
                  <th>分配角色</th>
                  <th>描述</th>
                  {isAdmin && <th>操作</th>}
                </tr>
              </thead>
              <tbody>
                {rules.length === 0 && (
                  <tr><td colSpan={isAdmin ? 6 : 5} style={{ textAlign: 'center', color: 'var(--color-text-3)' }}>暂无规则</td></tr>
                )}
                {rules.map(r => {
                  const emit = r.emit as Record<string, string> | undefined;
                  return (
                    <tr key={String(r.rule_id)}>
                      <td className="pj-admin-rules-id">{String(r.rule_id)}</td>
                      <td><span className="pj-rule-driver-tag">{srcLabel(r)}</span></td>
                      <td className="pj-admin-rules-trg">{trgLabel(r)}</td>
                      <td>{emit?.agent_role || <span className="pj-rule-empty">—</span>}</td>
                      <td className="pj-admin-rules-desc">{String(r.description ?? '—')}</td>
                      {isAdmin && (
                        <td className="pj-admin-rules-actions">
                          <button className="pj-icon-btn" title="编辑" onClick={() => setDrawerRule(r)}>
                            <Pencil size={14} />
                          </button>
                          <button className="pj-icon-btn pj-icon-btn--danger" title="删除"
                            onClick={() => handleDelete(String(r.rule_id))}>
                            <Trash2 size={14} />
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* drawerRule === undefined → closed; null → new; RuleDict → edit */}
        {drawerRule !== undefined && (
          <RuleDrawer
            rule={drawerRule}
            roles={roles}
            onClose={() => setDrawerRule(undefined)}
            onSave={handleSave}
          />
        )}

        {toast && <div className="pj-toast">{toast}</div>}
      </div>
    </PageTransition>
  );
}
