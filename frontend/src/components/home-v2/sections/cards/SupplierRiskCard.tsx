import { Truck, AlertTriangle } from 'lucide-react';
import type { SupplierRiskItemVM } from '@/types/homepage';

// risk_flag 内部标识符 → 中文业务标签（禁止暴露内部标识符在 UI 上）
const RISK_FLAG_LABELS: Record<string, string> = {
  lead_time_risk: '交期风险',
  shipment_delay: '发货延迟',
  none: '',
};

interface Props {
  title: string;
  data: unknown;
}

export default function SupplierRiskCard({ title, data }: Props) {
  const suppliers = (Array.isArray(data) ? data : []) as SupplierRiskItemVM[];
  // 只显示有真实风险的供应商（risk_flag != "none"）
  const risky = suppliers.filter((s) => s.risk_flag !== 'none');

  if (risky.length === 0) {
    return (
      <div className="pj-hv3-dashboard-card">
        <div className="pj-hv3-dashboard-card-header">
          <span className="pj-hv3-dashboard-card-title">{title}</span>
        </div>
        <div className="pj-hv3-dashboard-card-body pj-hv3-dashboard-empty">
          <Truck size={20} className="pj-hv3-dashboard-empty-icon" />
          <span>暂无异常供应商</span>
        </div>
      </div>
    );
  }

  const flagLabel = (flag: string) => RISK_FLAG_LABELS[flag] || flag;

  return (
    <div className="pj-hv3-dashboard-card">
      <div className="pj-hv3-dashboard-card-header">
        <span className="pj-hv3-dashboard-card-title">{title}</span>
        {risky.length > 0 && (
          <span className="pj-hv3-dashboard-card-badge pj-hv3-dashboard-card-badge--warn">{risky.length}</span>
        )}
      </div>
      <div className="pj-hv3-dashboard-card-body">
        <div className="pj-hv3-dashboard-list">
          {risky.map((s) => (
            <div key={s.supplier_id} className="pj-hv3-dashboard-supplier-row">
              <div className="pj-hv3-dashboard-supplier-info">
                <Truck size={14} className="pj-hv3-dashboard-supplier-icon" />
                <span className="pj-hv3-dashboard-supplier-name">{s.supplier_name}</span>
                {s.risk_flag && s.risk_flag !== 'none' && (
                  <span className="pj-hv3-dashboard-risk-flag">
                    <AlertTriangle size={10} />
                    {flagLabel(s.risk_flag)}
                  </span>
                )}
              </div>
              <div className="pj-hv3-dashboard-supplier-bar-wrap">
                <div className="pj-hv3-dashboard-supplier-bar">
                  <div
                    className="pj-hv3-dashboard-supplier-bar-fill"
                    style={{ width: `${Math.min(100, Math.max(0, s.on_time_rate * 100))}%` }}
                  />
                </div>
                <span className="pj-hv3-dashboard-supplier-pct">{Math.round(s.on_time_rate * 100)}%</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
