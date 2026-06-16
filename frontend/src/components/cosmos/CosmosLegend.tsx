export interface CosmosEntityOption {
  apiName: string;
  label: string;
  color: string;
}

interface Props {
  entityOptions?: CosmosEntityOption[];
}

export default function CosmosLegend({ entityOptions = [] }: Props) {
  return (
    <div className="pj-cosmos-legend" aria-label="图谱图例">
      <div className="pj-cosmos-legend-section">
        <span className="pj-cosmos-legend-section-title">风险等级</span>
        <div className="pj-cosmos-legend-row">
          <span className="pj-cosmos-legend-dot" style={{ background: '#ef4444' }} />
          <span className="pj-cosmos-legend-label">高危</span>
        </div>
        <div className="pj-cosmos-legend-row">
          <span className="pj-cosmos-legend-dot" style={{ background: '#f59e0b' }} />
          <span className="pj-cosmos-legend-label">关注</span>
        </div>
      </div>
      {entityOptions.length > 0 && (
        <div className="pj-cosmos-legend-section">
          <span className="pj-cosmos-legend-section-title">实体类型</span>
          {entityOptions.map((opt) => (
            <div className="pj-cosmos-legend-row" key={opt.apiName}>
              <span className="pj-cosmos-legend-dot" style={{ background: opt.color }} />
              <span className="pj-cosmos-legend-label">{opt.label}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
