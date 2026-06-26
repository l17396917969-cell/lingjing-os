import { useState, useEffect, useCallback } from 'react';
import { ChevronDown, ChevronRight, Loader2, Plus, Pencil, Trash2, X } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import { useRole } from '@/context/RoleContext';
import '@/styles/admin-rules.css';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || 'http://localhost:8082';

const DRIVERS = ['mock_objects', 'inventree_api', 'mysql'] as const;
const OPERATORS = ['lt_today', 'near_days', 'le_days_threshold', 'lt', 'le', 'gt', 'ge'] as const;
const THRESHOLD_KINDS = ['const', 'self_field', 'linked_object'] as const;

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

  return (
    <div className="pj-drawer-overlay" onClick={onClose}>
      <div className="pj-drawer" onClick={e => e.stopPropagation()}>
        <div className="pj-drawer-header">
          <span className="pj-drawer-title">{isNew ? '新建规则' : `编辑规则 · ${form.rule_id}`}</span>
          <button className="pj-drawer-close" onClick={onClose}><X size={16} /></button>
        </div>

        <div className="pj-drawer-body">
          {/* 基础字段 */}
          <div className="pj-form-section">
            <label className="pj-form-label">rule_id *</label>
            <input className="pj-form-input" value={String(form.rule_id ?? '')}
              onChange={e => set(['rule_id'], e.target.value)}
              disabled={!isNew} placeholder="e.g. po_overdue" />
          </div>

          <div className="pj-form-section">
            <label className="pj-form-label">描述</label>
            <input className="pj-form-input" value={String(form.description ?? '')}
              onChange={e => set(['description'], e.target.value)} />
          </div>

          <div className="pj-form-row">
            <div className="pj-form-section">
              <label className="pj-form-label">数据源 driver *</label>
              <select className="pj-form-select" value={src.driver ?? 'mock_objects'}
                onChange={e => set(['source', 'driver'], e.target.value)}>
                {DRIVERS.map(d => <option key={d} value={d}>{d}</option>)}
              </select>
            </div>
            {src.driver === 'mock_objects' && (
              <div className="pj-form-section">
                <label className="pj-form-label">object_prefix *</label>
                <input className="pj-form-input" value={src.object_prefix ?? ''}
                  onChange={e => set(['source', 'object_prefix'], e.target.value)}
                  placeholder="e.g. po:" />
              </div>
            )}
          </div>

          <div className="pj-form-row">
            <div className="pj-form-section">
              <label className="pj-form-label">触发字段</label>
              <input className="pj-form-input" value={String(trg.field ?? '')}
                onChange={e => set(['trigger', 'field'], e.target.value)}
                placeholder="e.g. data.expected_arrival" />
            </div>
            <div className="pj-form-section">
              <label className="pj-form-label">算子 *</label>
              <select className="pj-form-select" value={String(trg.operator ?? 'lt_today')}
                onChange={e => set(['trigger', 'operator'], e.target.value)}>
                {OPERATORS.map(o => <option key={o} value={o}>{o}</option>)}
              </select>
            </div>
          </div>

          {showThreshold && (
            <div className="pj-form-row">
              <div className="pj-form-section">
                <label className="pj-form-label">threshold.kind</label>
                <select className="pj-form-select" value={String(thr.kind ?? 'const')}
                  onChange={e => set(['trigger', 'threshold', 'kind'], e.target.value)}>
                  {THRESHOLD_KINDS.map(k => <option key={k} value={k}>{k}</option>)}
                </select>
              </div>
              <div className="pj-form-section">
                <label className="pj-form-label">threshold.value</label>
                <input className="pj-form-input" value={String(thr.value ?? '')}
                  onChange={e => set(['trigger', 'threshold', 'value'], e.target.value)}
                  placeholder="数值或字段路径" />
              </div>
            </div>
          )}

          <div className="pj-form-section">
            <label className="pj-form-label">分配角色 (agent_role)</label>
            <select className="pj-form-select" value={emit.agent_role ?? ''}
              onChange={e => set(['emit', 'agent_role'], e.target.value)}>
              <option value="">（无）</option>
              {roles.map(r => <option key={r} value={r}>{r}</option>)}
            </select>
          </div>

          <div className="pj-form-row">
            <div className="pj-form-section">
              <label className="pj-form-label">category</label>
              <input className="pj-form-input" value={emit.category ?? ''}
                onChange={e => set(['emit', 'category'], e.target.value)}
                placeholder="e.g. po_expedite" />
            </div>
            <div className="pj-form-section">
              <label className="pj-form-label">recommendation_path</label>
              <input className="pj-form-input" value={emit.recommendation_path ?? ''}
                onChange={e => set(['emit', 'recommendation_path'], e.target.value)}
                placeholder="e.g. po_expedite" />
            </div>
          </div>

          <div className="pj-form-row">
            <div className="pj-form-section">
              <label className="pj-form-label">proposal_id_tpl</label>
              <input className="pj-form-input" value={emit.proposal_id_tpl ?? ''}
                onChange={e => set(['emit', 'proposal_id_tpl'], e.target.value)}
                placeholder="PROP-PO-EXPEDITE-{po_id}" />
            </div>
            <div className="pj-form-section">
              <label className="pj-form-label">event_id_tpl</label>
              <input className="pj-form-input" value={emit.event_id_tpl ?? ''}
                onChange={e => set(['emit', 'event_id_tpl'], e.target.value)}
                placeholder="EVT-PO-OVERDUE-{po_id}" />
            </div>
          </div>

          <div className="pj-form-section">
            <label className="pj-form-label">heal.dismiss_reason</label>
            <input className="pj-form-input" value={heal.dismiss_reason ?? ''}
              onChange={e => set(['heal', 'dismiss_reason'], e.target.value)} />
          </div>

          {/* 高级字段（折叠） */}
          <button className="pj-drawer-collapse" onClick={() => setAdvancedOpen(v => !v)}>
            {advancedOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            <span>高级字段（filter / conditions / context_fields）</span>
          </button>

          {advancedOpen && (
            <div className="pj-form-advanced">
              <div className="pj-form-section">
                <label className="pj-form-label">filter（JSON 数组）</label>
                <textarea className="pj-form-textarea" rows={4} value={filterJson}
                  onChange={e => setFilterJson(e.target.value)} />
              </div>
              <div className="pj-form-section">
                <label className="pj-form-label">conditions（JSON 数组）</label>
                <textarea className="pj-form-textarea" rows={6} value={condJson}
                  onChange={e => setCondJson(e.target.value)} />
              </div>
              <div className="pj-form-section">
                <label className="pj-form-label">context_fields（JSON 数组）</label>
                <textarea className="pj-form-textarea" rows={8} value={ctxJson}
                  onChange={e => setCtxJson(e.target.value)} />
              </div>
            </div>
          )}
        </div>

        {error && <div className="pj-drawer-error">{error}</div>}

        <div className="pj-drawer-footer">
          <button className="pj-sub-btn pj-sub-btn--ghost" onClick={onClose} disabled={saving}>取消</button>
          <button className="pj-sub-btn pj-sub-btn--approve" onClick={handleSave} disabled={saving}>
            {saving ? <Loader2 size={14} className="pj-spin" /> : null}
            保存
          </button>
        </div>
      </div>
    </div>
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

  const src = (r: RuleDict) => {
    const s = r.source as Record<string, string> | undefined;
    return s?.driver ?? '—';
  };
  const trg = (r: RuleDict) => {
    const t = r.trigger as Record<string, unknown> | undefined;
    return `${t?.field ?? '—'} · ${t?.operator ?? '—'}`;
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
                  <th>rule_id</th>
                  <th>数据源</th>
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
                      <td><span className="pj-rule-driver-tag">{src(r)}</span></td>
                      <td className="pj-admin-rules-trg">{trg(r)}</td>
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
