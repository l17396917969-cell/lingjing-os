import { Filter, Layers } from 'lucide-react';

export type RiskTier = 'critical' | 'watch';

interface EntityTypeOption {
  apiName: string;
  label: string;
  color: string;
}

interface Props {
  selectedTiers: Set<RiskTier>;
  onToggleTier: (tier: RiskTier) => void;
  entityTypeOptions: EntityTypeOption[];
  selectedEntityTypes: Set<string>;
  onToggleEntityType: (apiName: string) => void;
}

const TIERS: { id: RiskTier; label: string; color: string }[] = [
  { id: 'critical', label: '高危', color: 'var(--color-error-red, #ef4444)' },
  { id: 'watch',    label: '关注', color: 'var(--color-warning-amber, #f59e0b)' },
];

export default function CosmosFilterPanel({
  selectedTiers,
  onToggleTier,
  entityTypeOptions,
  selectedEntityTypes,
  onToggleEntityType,
}: Props) {
  return (
    <aside className="pj-cosmos-filter-panel" aria-label="筛选面板">
      <div className="pj-cosmos-filter-section">
        <div className="pj-cosmos-filter-section-header">
          <Filter size={12} aria-hidden="true" />
          <span>风险等级</span>
        </div>
        <div className="pj-cosmos-filter-tier-list">
          {TIERS.map((t) => {
            const active = selectedTiers.has(t.id);
            return (
              <button
                key={t.id}
                type="button"
                className={`pj-cosmos-filter-tier ${active ? 'is-active' : ''}`}
                onClick={() => onToggleTier(t.id)}
                aria-pressed={active}
              >
                <span className="pj-cosmos-filter-tier-dot" style={{ background: t.color }} />
                <span className="pj-cosmos-filter-tier-label">{t.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {entityTypeOptions.length > 0 && (
        <div className="pj-cosmos-filter-section">
          <div className="pj-cosmos-filter-section-header">
            <Layers size={12} aria-hidden="true" />
            <span>对象类型</span>
          </div>
          <div className="pj-cosmos-filter-tier-list">
            {entityTypeOptions.map((t) => {
              const active = selectedEntityTypes.has(t.apiName);
              return (
                <button
                  key={t.apiName}
                  type="button"
                  className={`pj-cosmos-filter-tier ${active ? 'is-active' : ''}`}
                  onClick={() => onToggleEntityType(t.apiName)}
                  aria-pressed={active}
                >
                  <span className="pj-cosmos-filter-tier-dot" style={{ background: t.color }} />
                  <span className="pj-cosmos-filter-tier-label">{t.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </aside>
  );
}
