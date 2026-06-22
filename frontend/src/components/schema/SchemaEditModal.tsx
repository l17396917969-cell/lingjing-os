import { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { Loader2 } from 'lucide-react';
import type { ObjectTypeDef, LinkTypeDef } from '@/hooks/useOntologySchema';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

export type SchemaKind = 'object' | 'link';
export type SchemaMode = 'create' | 'edit';

interface Props {
  kind: SchemaKind;
  mode: SchemaMode;
  initialObject?: ObjectTypeDef;
  initialLink?: LinkTypeDef;
  onClose: () => void;
  onSaved: () => void;
}

function splitList(raw: string): string[] {
  return raw
    .split(/[\n,，]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

async function postJson(url: string, method: string, body?: unknown): Promise<void> {
  const resp = await fetch(url, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!resp.ok) {
    let detail = `${resp.status}`;
    try {
      const j = await resp.json();
      if (j?.detail) detail = j.detail;
    } catch {
      /* 非 JSON 错误体，沿用状态码 */
    }
    throw new Error(detail);
  }
}

export default function SchemaEditModal({
  kind, mode, initialObject, initialLink, onClose, onSaved,
}: Props) {
  const isEdit = mode === 'edit';

  // ── Object 表单态 ──
  const [apiName, setApiName] = useState(
    initialObject?.api_name ?? initialLink?.api_name ?? '',
  );
  const [displayName, setDisplayName] = useState(
    initialObject?.display_name ?? initialLink?.display_name ?? '',
  );
  const [description, setDescription] = useState(
    initialObject?.description ?? initialLink?.description ?? '',
  );
  const [primaryKey, setPrimaryKey] = useState(initialObject?.primary_key ?? '');
  const [requiredFields, setRequiredFields] = useState(
    (initialObject?.properties ?? []).filter((p) => p.required).map((p) => p.api_name).join('\n'),
  );
  const [optionalFields, setOptionalFields] = useState(
    (initialObject?.properties ?? []).filter((p) => !p.required).map((p) => p.api_name).join('\n'),
  );

  // ── Link 表单态 ──
  const [sourceType, setSourceType] = useState(initialLink?.source ?? '');
  const [targetType, setTargetType] = useState(initialLink?.target ?? '');
  const [cardinality, setCardinality] = useState(initialLink?.cardinality ?? '');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const title = `${isEdit ? '编辑' : '新增'}${kind === 'object' ? '对象类型' : '关系类型'}`;

  // 填表弹窗只允许 Esc / 取消 / 提交三种退出,不允许点遮罩关闭(防误点丢失已填内容)
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape' && !submitting) onClose();
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [submitting, onClose]);

  async function handleSubmit() {
    setError(null);

    if (!apiName.trim()) { setError('API 名称不能为空'); return; }
    if (kind === 'object') {
      if (!primaryKey.trim()) { setError('主键不能为空'); return; }
      if (splitList(requiredFields).length === 0) { setError('必填字段至少填一个'); return; }
    } else {
      if (!sourceType.trim()) { setError('源对象不能为空'); return; }
      if (!targetType.trim()) { setError('目标对象不能为空'); return; }
    }

    setSubmitting(true);
    try {
      if (kind === 'object') {
        const payload = {
          api_name: apiName.trim(),
          primary_key: primaryKey.trim(),
          display_name: displayName.trim() || apiName.trim(),
          description: description.trim(),
          required_fields: splitList(requiredFields),
          optional_fields: splitList(optionalFields),
          field_meta: {},
          domain: 'default',
          implements: [],
        };
        if (isEdit) {
          await postJson(`${ONTOLOGY_API}/schema/object/${encodeURIComponent(apiName.trim())}`, 'PUT', payload);
        } else {
          await postJson(`${ONTOLOGY_API}/schema/object`, 'POST', payload);
        }
      } else {
        const payload = {
          api_name: apiName.trim(),
          source_type: sourceType.trim(),
          target_type: targetType.trim(),
          display_name: displayName.trim() || apiName.trim(),
          semantic: description.trim(),
          cardinality: cardinality.trim(),
        };
        if (isEdit) {
          await postJson(`${ONTOLOGY_API}/schema/link/${encodeURIComponent(apiName.trim())}`, 'PUT', payload);
        } else {
          await postJson(`${ONTOLOGY_API}/schema/link`, 'POST', payload);
        }
      }
      onSaved();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  }

  return createPortal(
    <div className="pj-hv3-card-modal-mask">
      <div
        className="pj-hv3-card-modal pj-schema-modal"
      >
        <h3 className="pj-hv3-card-modal-title">{title}</h3>

        <div className="pj-schema-form">
          <label className="pj-schema-field">
            <span className="pj-schema-field-label">API 名称{isEdit && '（不可改）'}</span>
            <input
              className="pj-schema-field-input"
              value={apiName}
              disabled={isEdit}
              onChange={(e) => setApiName(e.target.value)}
              placeholder="如 WorkOrder"
            />
          </label>

          <label className="pj-schema-field">
            <span className="pj-schema-field-label">显示名称</span>
            <input
              className="pj-schema-field-input"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="留空则用 API 名称"
            />
          </label>

          {kind === 'object' ? (
            <>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">主键</span>
                <input
                  className="pj-schema-field-input"
                  value={primaryKey}
                  onChange={(e) => setPrimaryKey(e.target.value)}
                  placeholder="如 work_order_id"
                />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">必填字段（每行一个或逗号分隔）</span>
                <textarea
                  className="pj-schema-field-textarea"
                  rows={3}
                  value={requiredFields}
                  onChange={(e) => setRequiredFields(e.target.value)}
                  placeholder={'work_order_id\nproduct_ref'}
                />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">可选字段（每行一个或逗号分隔）</span>
                <textarea
                  className="pj-schema-field-textarea"
                  rows={2}
                  value={optionalFields}
                  onChange={(e) => setOptionalFields(e.target.value)}
                  placeholder="status\nremark"
                />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">描述</span>
                <textarea
                  className="pj-schema-field-textarea"
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </label>
            </>
          ) : (
            <>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">源对象</span>
                <input
                  className="pj-schema-field-input"
                  value={sourceType}
                  onChange={(e) => setSourceType(e.target.value)}
                  placeholder="如 WorkOrder"
                />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">目标对象</span>
                <input
                  className="pj-schema-field-input"
                  value={targetType}
                  onChange={(e) => setTargetType(e.target.value)}
                  placeholder="如 Product"
                />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">基数</span>
                <input
                  className="pj-schema-field-input"
                  value={cardinality}
                  onChange={(e) => setCardinality(e.target.value)}
                  placeholder="如 MANY_TO_ONE"
                />
              </label>
              <label className="pj-schema-field">
                <span className="pj-schema-field-label">语义描述</span>
                <textarea
                  className="pj-schema-field-textarea"
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </label>
            </>
          )}
        </div>

        {error && <p className="pj-schema-form-error">{error}</p>}

        <div className="pj-hv3-card-modal-actions">
          <button type="button" className="pj-hv3-card-modal-cancel" onClick={onClose} disabled={submitting}>
            取消
          </button>
          <button
            type="button"
            className="pj-schema-modal-confirm"
            onClick={handleSubmit}
            disabled={submitting}
          >
            {submitting && <Loader2 size={13} className="pj-agent-thinking-icon" />}
            {isEdit ? '保存' : '创建'}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
