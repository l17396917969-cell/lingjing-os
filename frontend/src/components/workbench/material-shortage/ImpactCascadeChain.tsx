import { useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';

export interface CascadeLayer {
  layer: string;
  object_type: string;
  name: string;
  status: string;
  problem: string;
  layer_index: number;
  is_root?: boolean;
  relation?: string;
  linked_work_order_ids?: string[];
  schedule_ref?: string;
  capacity_utilization_pct?: number;
  order_number?: string;
  delivery_date?: string;
}

export interface OntologyLayer {
  name: string;
  affected: boolean;
  severity?: string;
  is_root?: boolean;
  is_action_target?: boolean;
}

export interface ImpactChainData {
  event_id: string;
  cascade_chain: CascadeLayer[];
  ontology_layer_indicator: { layers: OntologyLayer[] };
}

const STATUS_LABEL: Record<string, string> = {
  critical:      '严重',
  blocked:       '已阻塞',
  suspended:     '已挂起',
  at_risk:       '存在风险',
  delivery_risk: '交付风险',
};

const CONNECTOR_CLASS: Record<string, string> = {
  critical:      'pj-cascade-flow-connector-line--critical',
  blocked:       'pj-cascade-flow-connector-line--blocked',
  suspended:     'pj-cascade-flow-connector-line--suspended',
  at_risk:       'pj-cascade-flow-connector-line--blocked',
  delivery_risk: 'pj-cascade-flow-connector-line--blocked',
};

interface Props { data: ImpactChainData; }

export default function ImpactCascadeChain({ data }: Props) {
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

  return (
    <div className="pj-cascade-flow">
      {data.cascade_chain.map((node, i) => {
        const isExpanded = expandedIdx === i;
        const sev = node.status || 'default';
        const hasDetail = !!(node.linked_work_order_ids?.length || node.schedule_ref || node.order_number);

        return (
          <div key={i} className="pj-cascade-flow-step">
            <button
              type="button"
              className={`pj-cascade-flow-node pj-cascade-flow-node--${sev}`}
              onClick={() => hasDetail ? setExpandedIdx(isExpanded ? null : i) : undefined}
              aria-expanded={isExpanded}
              style={{ cursor: hasDetail ? 'pointer' : 'default' }}
            >
              <span className={`pj-cascade-flow-accent pj-cascade-flow-accent--${sev}`} />
              <div className="pj-cascade-flow-content">
                <div className="pj-cascade-flow-top">
                  <span className="pj-cascade-flow-layer">{node.layer}</span>
                  <span className={`pj-cascade-flow-badge pj-cascade-flow-badge--${sev}`}>
                    {STATUS_LABEL[sev] ?? sev}
                  </span>
                  {hasDetail && (
                    isExpanded
                      ? <ChevronUp size={11} style={{ color: 'var(--theme-text-tertiary)', marginLeft: 2 }} />
                      : <ChevronDown size={11} style={{ color: 'var(--theme-text-tertiary)', marginLeft: 2 }} />
                  )}
                </div>
                <p className="pj-cascade-flow-name">{node.name}</p>
                <p className="pj-cascade-flow-problem">{node.problem}</p>
              </div>
            </button>

            {isExpanded && (
              <div className="pj-cascade-flow-detail">
                {node.linked_work_order_ids?.length ? (
                  <p>关联工单：{node.linked_work_order_ids.join('、')}</p>
                ) : null}
                {node.schedule_ref && (
                  <p>排程编号：{node.schedule_ref}{node.capacity_utilization_pct != null ? `，产能利用率 ${node.capacity_utilization_pct}%` : ''}</p>
                )}
                {node.order_number && (
                  <p>订单号：{node.order_number}{node.delivery_date ? `，承诺交期 ${node.delivery_date}` : ''}</p>
                )}
              </div>
            )}

            {i < data.cascade_chain.length - 1 && (
              <div className="pj-cascade-flow-connector">
                <div className={`pj-cascade-flow-connector-line ${CONNECTOR_CLASS[sev] ?? ''}`} />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
