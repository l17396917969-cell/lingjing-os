import type { CosmosRole } from '@/hooks/useCosmos';

interface Props {
  value: CosmosRole;
  onChange: (role: CosmosRole) => void;
}

const ROLES: { id: CosmosRole; label: string; desc: string }[] = [
  { id: 'admin', label: '全局视角', desc: '所有实体' },
  { id: 'procurement', label: '采购员', desc: '物料 · 供应商 · 订单' },
  { id: 'engineer', label: '工艺员', desc: '工艺路线 · 工序 · 设备 · 物料' },
  { id: 'planner', label: '调度员', desc: '订单 · 工单 · 工序 · 设备' },
];

export default function CosmosRoleSwitcher({ value, onChange }: Props) {
  return (
    <div className="pj-cosmos-role-switcher" role="tablist" aria-label="角色切换">
      {ROLES.map((role) => (
        <button
          key={role.id}
          type="button"
          role="tab"
          aria-selected={value === role.id}
          className={`pj-cosmos-role-chip ${value === role.id ? 'is-active' : ''}`}
          onClick={() => onChange(role.id)}
          title={role.desc}
        >
          {role.label}
        </button>
      ))}
    </div>
  );
}
