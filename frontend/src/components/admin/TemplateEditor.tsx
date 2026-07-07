/**
 * TemplateEditor — 场景模板配置
 *
 * 加载 event_template + disposition_meta，编辑后保存，刷新生效无需重启。
 * 若传入 saveRef，保存按钮由父级抽屉统一控制，组件内部不渲染保存按钮。
 */
import { useState, useEffect, useCallback } from 'react';
import { Loader2, Save, RefreshCw } from 'lucide-react';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || 'http://localhost:8082';

interface Props {
  categoryKey: string;
  categoryLabel: string;
  saveRef?: React.MutableRefObject<{ saveTemplate: () => Promise<boolean>; saveDisposition: () => Promise<boolean> } | null>;
}

const inputStyle: React.CSSProperties = {
  display: 'block', width: '100%', marginTop: 4,
  padding: '6px 8px', borderRadius: 6,
  border: '1px solid var(--theme-border-light)',
  background: 'var(--bg-card)',
  color: 'var(--theme-text-primary)',
  fontSize: 13,
  outline: 'none',
};

const labelStyle: React.CSSProperties = {
  fontSize: 13, color: 'var(--theme-text-secondary)',
};

export default function TemplateEditor({ categoryKey, categoryLabel, saveRef }: Props) {
  const [template, setTemplate] = useState<Record<string, any> | null>(null);
  const [disposition, setDisposition] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState('');

  const saveTemplateFn = useCallback(async () => {
    if (!template) return false;
    const r = await fetch(`${ONTOLOGY_API}/api/v1/admin/event-templates/${categoryKey}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(template),
    });
    if (r.ok) {
      setMessage('卡片文案已保存，刷新首页生效');
      setTimeout(() => setMessage(''), 3000);
      return true;
    }
    setMessage('保存失败');
    return false;
  }, [template, categoryKey]);

  const saveDispositionFn = useCallback(async () => {
    if (!disposition) return false;
    const r = await fetch(`${ONTOLOGY_API}/api/v1/admin/disposition-meta/${categoryKey}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(disposition),
    });
    if (r.ok) {
      setMessage('按钮文案已保存');
      setTimeout(() => setMessage(''), 3000);
      return true;
    }
    return false;
  }, [disposition, categoryKey]);

  // 暴露保存函数给父级抽屉
  if (saveRef) {
    saveRef.current = { saveTemplate: saveTemplateFn, saveDisposition: saveDispositionFn };
  }

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([
      fetch(`${ONTOLOGY_API}/api/v1/admin/event-templates/${categoryKey}`).then(r => r.json()),
      fetch(`${ONTOLOGY_API}/api/v1/admin/disposition-meta/${categoryKey}`).then(r => r.json()),
    ]).then(([tplRes, dispRes]) => {
      // P4 C4: 新 category 无模板/处置时生成默认骨架，让用户可以直接填写保存
      setTemplate(tplRes.code === 0 ? tplRes.data : {
        event_id_tpl: `EVT-{id}`,
        category_B_constants: { appId: "", appName: "", priority: "P1", businessImpactLevel: "high" },
        category_C_templates: { title: "", subtitle: "", businessSummary: "" },
        thresholds: [],
        category_D_data: { data_keys: [], data_const: {} },
      });
      setDisposition(dispRes.code === 0 ? dispRes.data : {
        agent_label: "", agent_role: "procurement", confirm_label: "", reject_label: "",
        confidence: "中",
      });
    }).catch(() => {}).finally(() => setLoading(false));
  }, [categoryKey]);

  useEffect(() => { load(); }, [load]);

  const updateTemplate = (path: string, value: any) => {
    setTemplate(prev => {
      if (!prev) return prev;
      const next = JSON.parse(JSON.stringify(prev));
      const keys = path.split('.');
      let obj = next;
      for (let i = 0; i < keys.length - 1; i++) obj = obj[keys[i]] ??= {};
      obj[keys[keys.length - 1]] = value;
      return next;
    });
  };

  const updateDisposition = (key: string, value: any) => {
    setDisposition(prev => prev ? { ...prev, [key]: value } : prev);
  };

  if (loading) return <div style={{ padding: 20, color: 'var(--theme-text-secondary)' }}><Loader2 size={14} className="pj-spin" /> 加载模板…</div>;

  const tpl = template?.category_C_templates || {};
  const disp = disposition || {};

  return (
    <div onClick={e => e.stopPropagation()} onKeyDown={e => e.stopPropagation()}
      style={{ padding: '0 0 16px 0', display: 'flex', flexDirection: 'column', gap: 16 }}>

      {/* ── 卡片文案 ── */}
      <div style={{ border: '1px solid var(--theme-border-light)', borderRadius: 8 }}>
        <div style={{ padding: '14px 16px 16px' }}>
          <h3 style={{ margin: '0 0 12px 0', fontSize: 14, fontWeight: 600, color: 'var(--theme-text-primary)' }}>
            {categoryLabel} · 卡片文案
          </h3>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <label style={labelStyle}>
              卡片标题
              <input style={inputStyle} placeholder="{name} 校准超期 {days_overdue} 天"
                value={tpl.title || ''}
                onChange={e => updateTemplate('category_C_templates.title', e.target.value)} />
            </label>
            <label style={labelStyle}>
              卡片副标题
              <input style={inputStyle} placeholder="原定校准日 {calibration_due}，当前位置 {location}"
                value={tpl.subtitle || ''}
                onChange={e => updateTemplate('category_C_templates.subtitle', e.target.value)} />
            </label>
            <label style={labelStyle}>
              卡片摘要
              <textarea rows={2} placeholder="{name} 校准已超期 {days_overdue} 天…"
                style={{ ...inputStyle, resize: 'vertical', fontFamily: 'inherit' }}
                value={tpl.businessSummary || ''}
                onChange={e => updateTemplate('category_C_templates.businessSummary', e.target.value)} />
            </label>
          </div>

          {!saveRef && (
          <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
            <button className="pj-dpo-btn pj-dpo-btn--confirm" style={{ fontSize: 12, padding: '6px 14px' }}
              onClick={saveTemplateFn}>
              <Save size={12} /> 保存
            </button>
            <button className="pj-dpo-btn" style={{ fontSize: 12, padding: '6px 14px',
              background: 'var(--bg-hover)', border: '1px solid var(--theme-border-light)', color: 'var(--theme-text-primary)' }}
              onClick={load}>
              <RefreshCw size={12} /> 重置
            </button>
          </div>
          )}
        </div>
      </div>

      {/* ── 处置按钮 ── */}
      <div style={{ border: '1px solid var(--theme-border-light)', borderRadius: 8 }}>
        <div style={{ padding: '14px 16px 16px' }}>
          <h3 style={{ margin: '0 0 12px 0', fontSize: 14, fontWeight: 600, color: 'var(--theme-text-primary)' }}>
            处置按钮
          </h3>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <label style={labelStyle}>
                确认按钮
                <input style={inputStyle} placeholder="安排送检"
                  value={disp.confirm_label || ''}
                  onChange={e => updateDisposition('confirm_label', e.target.value)} />
              </label>
              <label style={labelStyle}>
                否决按钮
                <input style={inputStyle} placeholder="暂缓送检"
                  value={disp.reject_label || ''}
                  onChange={e => updateDisposition('reject_label', e.target.value)} />
              </label>
            </div>
            <div style={{ display: 'flex', gap: 20 }}>
              <label style={{ ...labelStyle, display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="checkbox" checked={!!disp.show_alternatives}
                  onChange={e => updateDisposition('show_alternatives', e.target.checked)} />
                显示替代件入口
              </label>
              <label style={{ ...labelStyle, display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
                <input type="checkbox" checked={!!disp.show_po_details}
                  onChange={e => updateDisposition('show_po_details', e.target.checked)} />
                显示采购订单明细
              </label>
            </div>
          </div>

          {!saveRef && (
          <div style={{ marginTop: 12 }}>
            <button className="pj-dpo-btn pj-dpo-btn--confirm" style={{ fontSize: 12, padding: '6px 14px' }}
              onClick={saveDispositionFn}>
              <Save size={12} /> 保存
            </button>
          </div>
          )}
        </div>
      </div>

      {message && (
        <div style={{ padding: '8px 14px', borderRadius: 6, fontSize: 13,
          background: message.includes('失败') ? 'color-mix(in srgb, var(--error-base) 12%, transparent)' : 'color-mix(in srgb, var(--color-signal-green) 12%, transparent)',
          color: message.includes('失败') ? 'var(--error-base)' : 'var(--color-signal-green)' }}>
          {message}
        </div>
      )}
    </div>
  );
}
