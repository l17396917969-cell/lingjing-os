import type { CosmosResponse } from '@/hooks/useCosmos';
import { findEdgesFromCenter, findNodeById } from './cosmos-shared';

interface Props {
  data: CosmosResponse | null;
  centerId: string | null;
  onNodeHighlight?: (id: string) => void;
}

/** 工艺路线归属卡：沿 USED_IN 出边找该物料挂载的工艺路线 */
export default function ProcessRoutesCard({ data, centerId, onNodeHighlight }: Props) {
  const edges = findEdgesFromCenter(data, centerId, 'USED_IN');
  if (edges.length === 0) return null;

  const items = edges
    .map((e) => {
      const route = findNodeById(data, e.target);
      if (!route) return null;
      const rd = route.data;
      return {
        id: route.id,
        name: (rd.route_name as string) ?? route.label,
        routeId: (rd.route_id as string) ?? '',
        version: (rd.version as string) ?? '',
        validFrom: (rd.valid_from as string) ?? '',
        governingDoc: (rd.governing_doc as string) ?? '',
      };
    })
    .filter(Boolean) as Array<{
      id: string;
      name: string;
      routeId: string;
      version: string;
      validFrom: string;
      governingDoc: string;
    }>;

  return (
    <section className="pj-insight-card pj-insight-card--routes">
      <header className="pj-insight-card-header">
        <h3 className="pj-insight-card-title">工艺路线归属</h3>
        <span className="pj-insight-card-meta">{items.length} 条</span>
      </header>
      <ul className="pj-insight-list">
        {items.map((it) => (
          <li
            key={it.id}
            className="pj-insight-list-item pj-insight-route"
            onClick={() => onNodeHighlight?.(it.id)}
          >
            <div className="pj-insight-row">
              <span className="pj-insight-name" title={it.name}>{it.name}</span>
              {it.version && <span className="pj-insight-tag">v{it.version.replace(/^v/i, '')}</span>}
            </div>
            <div className="pj-insight-meta-row">
              {it.routeId && <span>{it.routeId}</span>}
              {it.validFrom && <span>· 生效 {it.validFrom}</span>}
            </div>
            {it.governingDoc && (
              <div className="pj-insight-sub">管控文档：{it.governingDoc}</div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
