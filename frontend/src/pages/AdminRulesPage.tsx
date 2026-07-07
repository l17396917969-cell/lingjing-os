import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { createPortal } from 'react-dom';
import { ChevronDown, ChevronRight, Loader2, Plus, Pencil, RefreshCw, Search, Trash2, X, Settings, LayoutTemplate } from 'lucide-react';
import PageTransition from '@/components/layout/PageTransition';
import { useRole } from '@/context/RoleContext';
import TemplateEditor from '@/components/admin/TemplateEditor';
import '@/styles/admin-rules.css';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || 'http://localhost:8082';
const ORCHESTRATOR_URL = import.meta.env.VITE_ORCHESTRATOR_URL || 'http://127.0.0.1:8083';

const DRIVERS = ['mock_objects', 'inventree_api', 'mysql'] as const;
const OPERATORS = ['lt_today', 'near_days', 'le_days_threshold', 'lt', 'le', 'gt', 'ge'] as const;
const THRESHOLD_KINDS = ['const', 'self_field', 'linked_object'] as const;

const CATEGORY_LABELS: Record<string, string> = {
  po_expedite: '催单',
  po_at_risk: '风险预警',
  early_purchase: '补货预警',
  permission_expire: '权限续期',
  equipment_calibration: '校准安排',
  substitution_request: '替代件审批',
};

const REC_PATH_LABELS: Record<string, string> = {
  po_expedite: '发催单函',
  po_at_risk: '确认发货状态',
  early_purchase: '提前采购',
  equipment_calibration_schedule: '校准计划',
  permission_renew: '权限续期',
  po_confirm_shipment: '确认发货状态',
  substitution_request: '替代件申请',
};

const DRIVER_LABELS: Record<string, string> = {
  mock_objects: '模拟数据',
  inventree_api: 'InvenTree API',
  mysql: 'MySQL',
};

const DISPOSITION_LABELS: Record<string, string> = {
  decision: '决策卡',
  notify: '知会',
  log_only: '仅记录',
};

const DISPOSITION_COLORS: Record<string, string> = {
  decision: 'var(--color-signal-amber, #f59e0b)',
  notify: 'var(--color-signal-blue, #3b82f6)',
  log_only: 'var(--color-text-muted, #94a3b8)',
};

function dispositionBadge(disposition?: string) {
  const key = disposition ?? 'decision';
  const color = DISPOSITION_COLORS[key] ?? DISPOSITION_COLORS.decision;
  return (
    <span className="pj-rule-driver-tag" style={{
      background: `color-mix(in srgb, ${color} 12%, transparent)`,
      color,
    }}>
      {DISPOSITION_LABELS[key] ?? key}
    </span>
  );
}

const OPERATOR_LABELS: Record<string, string> = {
  lt_today: '早于今天',
  near_days: '未来N天内',
  le_days_threshold: '距阈值≤N天',
  lt: '小于阈值',
  le: '小于等于阈值',
  gt: '大于阈值',
  ge: '大于等于阈值',
};

const FIELD_LABELS: Record<string, string> = {
  'data.expected_arrival': '预计到货日',
  'data.end_date': '权限到期日',
  'data.calibration_due': '校准到期日',
  'data.in_stock': '当前库存',
  'data.status': '状态',
  'data.state': '状态',
  'data.qty_received': '已收货数量',
  'data.actual_arrival': '实际到货日',
};

function describeRule(form: RuleDict): string {
  const trg2 = form.trigger as Record<string, unknown> ?? {};
  const field = String(trg2.field ?? '');
  const fieldLabel = FIELD_LABELS[field] ?? field.replace(/^data\./, '');
  const op = String(trg2.operator ?? '');
  const opLabel = OPERATOR_LABELS[op] ?? op;
  if (!field && !op) return '请填写触发条件';
  if (op === 'lt_today') return `当「${fieldLabel}」早于今天时触发`;
  const thr2 = trg2.threshold as Record<string, unknown> ?? {};
  const thrVal = String(thr2.value ?? '?');
  return `当「${fieldLabel}」${opLabel}（${thrVal}）时触发`;
}

const THRESHOLD_LABELS: Record<string, string> = {
  const: '常量',
  self_field: '对象自身字段',
  linked_object: '关联对象属性',
};

type RuleDict = Record<string, unknown>;

interface RuleOptionItem {
  value: string;
  agent_role: string;
  agent_label: string;
}

interface RuleOptionsData {
  categories: RuleOptionItem[];
  recommendation_paths: string[];
  pairings: Record<string, string>;
  field_labels: Record<string, Record<string, string>>;
  dispositions?: { value: string; label: string; hint: string }[];
}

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
    disposition: 'decision',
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
  roles: { id: string; name: string }[];
  ruleOptions: RuleOptionsData | null;
  onClose: () => void;
  onSave: (rule: RuleDict, isNew: boolean) => Promise<void>;
}

function RuleDrawer({ rule, roles, ruleOptions, onClose, onSave }: DrawerProps) {
  const isNew = !rule;
  const [form, setForm] = useState<RuleDict>(rule ?? EMPTY_RULE);
  const [tab, setTab] = useState<'trigger' | 'template'>('trigger');
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [filterJson, setFilterJson] = useState(() => safeJson(rule?.filter ?? []));
  const [condJson, setCondJson] = useState(() => safeJson(rule?.conditions ?? []));
  const [ctxJson, setCtxJson] = useState(() => safeJson(rule?.context_fields ?? []));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [templateSaving, setTemplateSaving] = useState(false);
  const templateSaveRef = useRef<{ saveTemplate: () => Promise<boolean>; saveDisposition: () => Promise<boolean> } | null>(null);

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
  const categoryKey = emit.category;

  return createPortal(
    <div className="pj-hv3-card-modal-mask" onClick={onClose}>
      <aside className="pj-rules-drawer" onClick={e => e.stopPropagation()}>

        {/* 标题行 */}
        <div className="pj-rules-drawer-header">
          <h3 className="pj-hv3-card-modal-title" style={{ margin: 0 }}>
            {isNew ? '新建规则' : `编辑规则 · ${form.rule_id}`}
          </h3>
          <button className="pj-icon-btn" onClick={onClose}><X size={16} /></button>
        </div>

        {/* define 来源覆盖警告 */}
        {!isNew && rule?.origin === 'define' && (
          <div className="pj-schema-form-error" style={{ background: 'color-mix(in srgb, var(--color-signal-amber, #f59e0b) 8%, transparent)', color: 'var(--color-signal-amber, #f59e0b)', border: 'none' }}>
            此规则由「事件定义」同步生成，手动修改将在下次 /define 同步时被覆盖。
          </div>
        )}

        {/* Tab 切换 */}
        <div className="pj-rules-drawer-tabs">
          <button className={`pj-schema-view-btn${tab === 'trigger' ? ' is-active' : ''}`} onClick={() => setTab('trigger')}>
            <Settings size={13} /> 触发规则
          </button>
          <button className={`pj-schema-view-btn${tab === 'template' ? ' is-active' : ''}`} onClick={() => setTab('template')}>
            <LayoutTemplate size={13} /> 卡片内容
          </button>
        </div>

        {/* 触发规则 Tab */}
        {tab === 'trigger' && (
        <div className="pj-schema-form pj-rules-drawer-body">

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
            <span className="pj-schema-field-label">处置档位</span>
            <select className="pj-schema-field-input pj-rules-select" value={emit.disposition ?? 'decision'}
              onChange={e => set(['emit', 'disposition'], e.target.value)}>
              {(ruleOptions?.dispositions ?? [
                { value: 'decision', label: '决策卡', hint: '' },
                { value: 'notify', label: '知会', hint: '' },
                { value: 'log_only', label: '仅记录', hint: '' },
              ]).map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
            </select>
            <span className="pj-schema-field-hint">
              {ruleOptions?.dispositions?.find(d => d.value === (emit.disposition ?? 'decision'))?.hint
                ?? '决策=推给用户审批；知会=只通知不需决策；仅记录=只留审计日志不打扰'}
            </span>
          </label>

          <label className="pj-schema-field">
            <span className="pj-schema-field-label">分配角色</span>
            <select className="pj-schema-field-input pj-rules-select" value={emit.agent_role ?? ''}
              onChange={e => set(['emit', 'agent_role'], e.target.value)}>
              <option value="">（无）</option>
              {roles.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </label>

          <div className="pj-rules-field-row">
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">决策分类</span>
              <input
                className="pj-schema-field-input pj-rules-select"
                list="pj-category-list"
                value={emit.category ?? ''}
                placeholder="输入或选择分类名"
                onChange={e => {
                  const cat = e.target.value;
                  set(['emit', 'category'], cat);
                  if (ruleOptions?.pairings && ruleOptions.categories) {
                    const paired = ruleOptions.pairings[cat] ?? cat;
                    set(['emit', 'recommendation_path'], paired);
                    const meta = ruleOptions.categories.find(c => c.value === cat);
                    if (meta) set(['emit', 'agent_role'], meta.agent_role);
                    else set(['emit', 'agent_role'], 'procurement');
                  }
                }}
              />
              <datalist id="pj-category-list">
                {ruleOptions?.categories?.map(c => (
                  <option key={c.value} value={c.value}>{CATEGORY_LABELS[c.value] ?? c.value}</option>
                ))}
              </datalist>
            </label>
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">推荐动作路径</span>
              <select className="pj-schema-field-input pj-rules-select" value={emit.recommendation_path ?? ''}
                onChange={e => set(['emit', 'recommendation_path'], e.target.value)}>
                <option value="">（选择动作路径）</option>
                {ruleOptions?.recommendation_paths?.map(p => (
                  <option key={p} value={p}>{REC_PATH_LABELS[p] ?? p}</option>
                ))}
                {emit.recommendation_path && ruleOptions?.recommendation_paths && !ruleOptions.recommendation_paths.includes(emit.recommendation_path) && (
                  <option value={emit.recommendation_path}>{emit.recommendation_path}（未注册）</option>
                )}
              </select>
            </label>
          </div>

          <div className="pj-rules-field-row">
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">提案 ID 模板</span>
              <input className="pj-schema-field-input" value={emit.proposal_id_tpl ?? ''}
                onChange={e => set(['emit', 'proposal_id_tpl'], e.target.value)}
                placeholder="PROP-PO-EXPEDITE-{po_id}" />
              <span className="pj-schema-field-hint">可用变量：{'{{object_prefix 去冒号}_id}'}，如前缀 po: → {'{po_id}'}</span>
            </label>
            <label className="pj-schema-field">
              <span className="pj-schema-field-label">事件 ID 模板</span>
              <input className="pj-schema-field-input" value={emit.event_id_tpl ?? ''}
                onChange={e => set(['emit', 'event_id_tpl'], e.target.value)}
                placeholder="EVT-PO-OVERDUE-{po_id}" />
              <span className="pj-schema-field-hint">可用变量：{'{{object_prefix 去冒号}_id}'}，如前缀 po: → {'{po_id}'}</span>
            </label>
          </div>

          <label className="pj-schema-field">
            <span className="pj-schema-field-label">解除说明</span>
            <input className="pj-schema-field-input" value={heal.dismiss_reason ?? ''}
              onChange={e => set(['heal', 'dismiss_reason'], e.target.value)} />
          </label>

          {/* 实时预览 */}
          <div className="pj-rules-preview">
            <div className="pj-rules-preview-label">规则效果预览</div>
            <div className="pj-rules-preview-text">{describeRule(form)}</div>
            {emit.agent_role && (
              <div className="pj-rules-preview-meta">
                面向角色：{roles.find(x => x.id === emit.agent_role)?.name ?? emit.agent_role}
                {emit.category && ` · 卡片类型：${CATEGORY_LABELS[emit.category] ?? emit.category}`}
              </div>
            )}
          </div>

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
        )}

        {/* 卡片外观 Tab */}
        {tab === 'template' && (
          categoryKey
            ? <div className="pj-rules-drawer-body">
                <TemplateEditor categoryKey={categoryKey} categoryLabel={CATEGORY_LABELS[categoryKey] || categoryKey} saveRef={templateSaveRef} />
              </div>
            : <div className="pj-rules-drawer-body" style={{ padding: 20, color: 'var(--theme-text-secondary)', fontSize: 13 }}>
                请先在「触发规则」中填写「决策分类」字段（当前：{categoryKey || '未选择'}）。
              </div>
        )}

        {error && <div className="pj-schema-form-error">{error}</div>}

        <div className="pj-hv3-card-modal-actions">
          <button type="button" className="pj-hv3-card-modal-cancel" onClick={onClose} disabled={saving}>取消</button>
          {tab === 'trigger' && (
            <button type="button" className="pj-schema-modal-confirm" onClick={handleSave} disabled={saving}>
              {saving && <Loader2 size={14} className="pj-spin" style={{ marginRight: 4 }} />}
              保存规则
            </button>
          )}
          {tab === 'template' && (
            <button type="button" className="pj-schema-modal-confirm" disabled={templateSaving}
              onClick={async () => {
                setTemplateSaving(true);
                const ref = templateSaveRef.current;
                if (ref) {
                  await ref.saveTemplate();
                  await ref.saveDisposition();
                }
                setTemplateSaving(false);
              }}>
              {templateSaving && <Loader2 size={14} className="pj-spin" style={{ marginRight: 4 }} />}
              保存卡片内容
            </button>
          )}
        </div>
      </aside>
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
  const [roles, setRoles] = useState<{ id: string; name: string }[]>([]);
  const [search, setSearch] = useState('');
  const [ruleOptions, setRuleOptions] = useState<RuleOptionsData | null>(null);

  const filteredRules = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return rules;
    return rules.filter(r => {
      const emit = r.emit as Record<string, string> | undefined;
      return (
        String(r.rule_id).toLowerCase().includes(q) ||
        String(r.description ?? '').toLowerCase().includes(q) ||
        (CATEGORY_LABELS[emit?.category ?? ''] ?? emit?.category ?? '').toLowerCase().includes(q)
      );
    });
  }, [rules, search]);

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
      .then(j => setRoles((j.data ?? []).map((r: Record<string, string>) => ({ id: r.id, name: r.name || r.id }))))
      .catch(() => {});
  }, []);

  useEffect(() => {
    fetch(`${ONTOLOGY_API}/api/v1/admin/rule-options`)
      .then(r => r.json())
      .then(j => { if (j.code === 0) setRuleOptions(j.data); })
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
    // 规则保存后通知 orchestrator 热重扫，无需重启
    fetch(`${ORCHESTRATOR_URL}/orchestrator/rescan`, { method: 'POST' }).catch(() => {});
    showToast('规则已保存，orchestrator 已重新扫描');
    loadRules();
  }

  async function handleDelete(ruleId: string) {
    if (!confirm(`确认删除规则 "${ruleId}"？`)) return;
    const res = await fetch(`${ONTOLOGY_API}/api/v1/admin/rules/${ruleId}`, { method: 'DELETE' });
    const json = await res.json();
    if (json.code !== 0) { alert(json.message ?? '删除失败'); return; }
    // 删规则后通知 orchestrator 清理孤儿提案
    fetch(`${ORCHESTRATOR_URL}/orchestrator/rescan`, { method: 'POST' }).catch(() => {});
    showToast(`规则 "${ruleId}" 已删除`);
    loadRules();
  }

  async function handleToggle(ruleId: string) {
    const res = await fetch(`${ONTOLOGY_API}/api/v1/admin/rules/${ruleId}/toggle`, { method: 'PUT' });
    const json = await res.json();
    if (json.code !== 0) { alert(json.message ?? '操作失败'); return; }
    showToast(json.message);
    loadRules();
  }

  const catLabel = (r: RuleDict) => {
    const e = r.emit as Record<string, string> | undefined;
    const cat = e?.category ?? '';
    if (cat && CATEGORY_LABELS[cat]) return CATEGORY_LABELS[cat];
    // define 类规则：无 CATEGORY_LABELS 条目时用 description
    if (r.origin === 'define') {
      const desc = typeof r.description === 'string' ? r.description.trim() : '';
      if (desc) return desc;
    }
    return cat || '—';
  };
  const srcLabel = (r: RuleDict) => {
    const s = r.source as Record<string, string> | undefined;
    return DRIVER_LABELS[s?.driver ?? ''] ?? s?.driver ?? '—';
  };
  const roleLabel = (roleId: string) => roles.find(x => x.id === roleId)?.name ?? roleId;
  const trgLabel = (r: RuleDict) => {
    const t = r.trigger as Record<string, unknown> | undefined;
    const rawField = String(t?.field ?? '').replace(/^data\./, '');
    const op = String(t?.operator ?? '');
    if (!rawField) return (OPERATOR_LABELS[op] ?? op) || '—';
    // object-scoped lookup: prefix → field → label
    const prefix = (r.source as Record<string, string> | undefined)?.object_prefix ?? '';
    const labels = ruleOptions?.field_labels;
    const label = (labels?.[prefix]?.[rawField]
      ?? labels?.['']?.[rawField]
      ?? rawField);
    return `${label} ${OPERATOR_LABELS[op] ?? op}`;
  };

  return (
    <PageTransition>
      <div className="pj-schema-page">

        <header className="pj-schema-header">
          <div className="pj-schema-header-left">
            <h1 className="pj-schema-title">巡检规则</h1>
          </div>
          <div className="pj-schema-header-right">
            {!loading && !error && (
              <div className="pj-dt-stat">
                <span className="pj-dt-stat-label">规则数</span>
                <strong className="pj-dt-stat-value">{rules.length}</strong>
              </div>
            )}
            <button type="button" className="pj-dt-clear-btn" onClick={loadRules}>
              <RefreshCw size={13} />
              刷新
            </button>
          </div>
        </header>

        <div className="pj-schema-body">
          <div className="pj-schema-tabbar">
            <div className="pj-schema-search">
              <Search size={13} className="pj-schema-search-icon" />
              <input
                type="text"
                className="pj-schema-search-input"
                placeholder="搜索规则 ID / 决策卡类型 / 描述"
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
            </div>
            <div className="pj-schema-tabbar-right">
              {isAdmin && (
                <button type="button" className="pj-schema-add-btn" onClick={() => setDrawerRule(null)}>
                  <Plus size={13} /> 新建规则
                </button>
              )}
            </div>
          </div>

          {loading && (
            <div className="pj-dt-state">
              <Loader2 size={20} className="pj-spin" />
              <span>加载中…</span>
            </div>
          )}

          {error && (
            <div className="pj-dt-state">
              <span style={{ color: 'var(--color-error-red, #ef4444)' }}>{error}</span>
            </div>
          )}

          {!loading && !error && (
            <div className="pj-schema-table-wrap pj-rules-table-wrap">
              <table className="pj-schema-table pj-rules-table">
                <thead>
                  <tr>
                    <th className="pj-rule-col-fixed-left">决策卡类型</th>
                    <th className="pj-rule-col-mono">规则 ID</th>
                    <th>数据驱动</th>
                    <th>触发条件</th>
                    <th className="pj-rule-col-badge">处置</th>
                    <th>分配角色</th>
                    <th>来源</th>
                    <th>描述</th>
                    <th>状态</th>
                    {isAdmin && <th className="pj-schema-col-actions pj-rule-col-fixed-right">操作</th>}
                  </tr>
                </thead>
                <tbody>
                  {filteredRules.length === 0 && (
                    <tr><td colSpan={isAdmin ? 10 : 9} className="pj-schema-empty-cell">
                      {search ? '无匹配规则' : '暂无规则'}
                    </td></tr>
                  )}
                  {filteredRules.map(r => {
                    const emit = r.emit as Record<string, string> | undefined;
                    const isFromDefine = r.origin === 'define';
                    return (
                      <tr key={String(r.rule_id)} className="pj-schema-row">
                        <td className="pj-rule-col-fixed-left">
                          <span className="pj-rule-driver-tag">{catLabel(r)}</span>
                        </td>
                        <td className="pj-admin-rules-id pj-rule-col-mono">{String(r.rule_id)}</td>
                        <td className="pj-rule-col-text">{srcLabel(r)}</td>
                        <td className="pj-admin-rules-trg">{trgLabel(r)}</td>
                        <td className="pj-rule-col-badge">{dispositionBadge(emit?.disposition)}</td>
                        <td className="pj-rule-col-text">
                          {emit?.agent_role ? roleLabel(emit.agent_role) : <span className="pj-rule-empty">—</span>}
                        </td>
                        <td className="pj-rule-col-source">
                          {isFromDefine
                            ? <span className="pj-rule-source-label pj-rule-source-label--define">事件定义</span>
                            : <span className="pj-rule-source-label pj-rule-source-label--manual">手动</span>}
                        </td>
                        <td className="pj-admin-rules-desc">{String(r.description ?? '—')}</td>
                        <td>
                          <button
                            className={r.enabled !== false ? 'pj-rule-status-on' : 'pj-rule-status-off'}
                            onClick={() => handleToggle(String(r.rule_id))}
                            title={r.enabled !== false ? '点击停用' : '点击启用'}
                          >
                            <span className="pj-rule-status-dot" />
                            {r.enabled !== false ? '启用' : '停用'}
                          </button>
                        </td>
                        {isAdmin && (
                          <td className="pj-schema-col-actions pj-rule-col-fixed-right">
                            <button className="pj-schema-row-action" title="编辑" onClick={() => setDrawerRule(r)}>
                              <Pencil size={13} />
                            </button>
                            <button className="pj-schema-row-action pj-schema-row-action--danger" title="删除"
                              onClick={() => handleDelete(String(r.rule_id))}>
                              <Trash2 size={13} />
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
        </div>

        {drawerRule !== undefined && (
          <RuleDrawer
            rule={drawerRule}
            roles={roles}
            ruleOptions={ruleOptions}
            onClose={() => setDrawerRule(undefined)}
            onSave={handleSave}
          />
        )}

        {toast && <div className="pj-toast">{toast}</div>}
      </div>
    </PageTransition>
  );
}
