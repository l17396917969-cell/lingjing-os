import { X } from 'lucide-react';

export interface LightConclusionData {
  title: string;
  lines: string[];
  actions?: { label: string; onClick: () => void }[];
}

interface LightConclusionProps {
  data: LightConclusionData;
  onClose: () => void;
}

export default function LightConclusion({ data, onClose }: LightConclusionProps) {
  return (
    <div className="pj-hv3-light-conclusion" role="region" aria-label="秘书结论">
      <div className="pj-hv3-lc-header">
        <span className="pj-hv3-lc-title">{data.title}</span>
        <button type="button" className="pj-hv3-lc-close" onClick={onClose} aria-label="关闭">
          <X size={13} />
        </button>
      </div>
      <ul className="pj-hv3-lc-lines">
        {data.lines.map((line, i) => (
          <li key={i} className="pj-hv3-lc-line">{line}</li>
        ))}
      </ul>
      {data.actions && data.actions.length > 0 && (
        <div className="pj-hv3-lc-actions">
          {data.actions.map((a, i) => (
            <button key={i} type="button" className="pj-hv3-lc-action-btn" onClick={a.onClick}>
              {a.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
