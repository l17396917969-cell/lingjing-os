import type { CosmosCriticalPath } from '@/hooks/useCosmos';

interface Props {
  paths: CosmosCriticalPath[];
  /** 当前焦点节点 id；只展示包含此节点的关键路径，未传则展示全部 */
  centerId?: string | null;
  /** 标题，默认"关联关键路径" */
  title?: string;
  onPathClick?: (path: CosmosCriticalPath) => void;
}

const REASON_LABEL: Record<string, string> = {
  critical_stock: '缺料链路',
  equipment_maintenance: '设备维护链路',
  blocked_progress: '工单阻塞链路',
};

export default function CriticalPathsCard({ paths, centerId, title = '关联关键路径', onPathClick }: Props) {
  const visible = centerId
    ? paths.filter((p) => p.node_ids.includes(centerId))
    : paths;
  if (visible.length === 0) return null;

  return (
    <section className="pj-insight-card pj-insight-card--paths">
      <header className="pj-insight-card-header">
        <h3 className="pj-insight-card-title">{title}</h3>
        <span className="pj-insight-card-meta">{visible.length} 条</span>
      </header>
      <ul className="pj-insight-list">
        {visible.map((p) => (
          <li
            key={p.anchor + p.reason}
            className="pj-insight-list-item pj-insight-path"
            onClick={() => onPathClick?.(p)}
          >
            <div className="pj-insight-row">
              <span className="pj-insight-name" title={p.label}>{p.label}</span>
              <span className="pj-insight-tag pj-insight-tag--critical">
                {REASON_LABEL[p.reason] ?? p.reason}
              </span>
            </div>
            <div className="pj-insight-meta-row">
              <span>{p.node_ids.length} 节点</span>
              <span>· {p.edge_ids.length} 关联</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
