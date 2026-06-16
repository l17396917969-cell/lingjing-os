import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { ShoppingCart, Loader2, CheckCircle, AlertCircle } from 'lucide-react';
import { EventInstance } from '@/types/app';
import { SubwayMap } from '@/components/subway/SubwayMap';
import { nodeGroupColors } from '@/styles/tokens';

const ONTOLOGY_API = import.meta.env.VITE_ONTOLOGY_API || '/ontology';

const priorityConfig = {
  high: { label: '高优先级', className: 'bg-red-100 text-red-600' },
  medium: { label: '中优先级', className: 'bg-amber-100 text-amber-600' },
  low: { label: '低优先级', className: 'bg-green-100 text-green-600' },
};

function formatTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
}

const GROUP_COLORS: Record<string, string> = {
  Part: nodeGroupColors.supply_chain ?? '#22c55e',
  Supplier: nodeGroupColors.supply_chain ?? '#22c55e',
  WorkOrder: nodeGroupColors.production ?? '#3b82f6',
  Product: nodeGroupColors.production ?? '#3b82f6',
  BOM: nodeGroupColors.production ?? '#3b82f6',
  BOMLine: nodeGroupColors.production ?? '#3b82f6',
};

interface EventDetailPanelProps {
  event: EventInstance;
}

export const EventDetailPanel: React.FC<EventDetailPanelProps> = ({ event }) => {
  const p = priorityConfig[event.priority];
  const completed = event.subwayMap.nodes.filter((n) => n.status === 'completed').length;
  const total = event.subwayMap.nodes.length;

  const [poStatus, setPoStatus] = useState<'idle' | 'loading' | 'success' | 'error'>('idle');
  const [poResult, setPoResult] = useState<string>('');

  const canCreatePO = event.appId === 'supplier-mgmt';
  const canIssuePO = event.appId === 'supplier-mgmt';

  const handleCreatePO = async () => {
    const data = (event as unknown as { fields: Record<string, { api_name: string; value: unknown }[]> }).fields;
    const fields = Object.values(data).flat();
    const partId = fields.find((f) => f.api_name === 'id')?.value;
    const shortage = fields.find((f) => f.api_name === 'shortage')?.value;

    if (!partId) { setPoResult('无法获取零件ID'); setPoStatus('error'); return; }

    setPoStatus('loading');
    try {
      const resp = await fetch(`${ONTOLOGY_API}/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action_rid: 'action:CreatePurchaseOrder',
          params: { supplier_id: 1, part_id: Number(partId), quantity: Number(shortage) || 10, notes: `紧急补货 - ${event.title}` },
        }),
      });
      const result = await resp.json();
      if (result.error) {
        setPoStatus('error');
        setPoResult(result.error);
      } else {
        const poId = result.result?.purchase_order_id;
        setPoStatus('success');
        setPoResult(`采购单 #${poId} 已创建`);

        if (poId) {
          setTimeout(async () => {
            try {
              const issueResp = await fetch(`${ONTOLOGY_API}/execute`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                  action_rid: 'action:IssuePurchaseOrder',
                  params: { purchase_order_id: poId },
                }),
              });
              const issueResult = await issueResp.json();
              if (issueResult.result?.status === 'Issued successfully') {
                setPoResult(`采购单 #${poId} 已下达给供应商`);
              }
            } catch { /* ignore */ }
          }, 1000);
        }
      }
    } catch (err) {
      setPoStatus('error');
      setPoResult(`请求失败: ${String(err)}`);
    }
  };

  return (
    <motion.div
      key={event.id}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="flex flex-col gap-4 h-full overflow-y-auto"
    >
      {/* Header */}
      <div className="glass-panel p-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-slate-800">{event.title}</h2>
            <p className="text-xs text-slate-400 mt-1">
              {event.id} &middot; {formatTime(event.timestamp)}
            </p>
          </div>
          <span className={`text-xs px-2 py-1 rounded-full font-medium ${p.className}`}>
            {p.label}
          </span>
        </div>
        <div className="mt-2 text-sm text-[#0066CC]">
          {completed}/{total} 步骤已完成
        </div>
      </div>

      {/* Action buttons */}
      {(canCreatePO || canIssuePO) && (
        <div className="glass-panel p-4">
          <h3 className="text-sm font-semibold text-slate-700 mb-3">操作</h3>
          <button
            onClick={() => void handleCreatePO()}
            disabled={poStatus === 'loading' || poStatus === 'success'}
            className={`w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium transition-all ${
              poStatus === 'success'
                ? 'bg-green-50 text-green-700 border border-green-200'
                : poStatus === 'error'
                  ? 'bg-red-50 text-red-700 border border-red-200'
                  : 'bg-[rgba(0,102,204,0.08)] text-[#0066CC] border border-[rgba(0,102,204,0.2)] hover:bg-[rgba(0,102,204,0.15)]'
            } disabled:opacity-50 disabled:cursor-not-allowed`}
          >
            {poStatus === 'loading' && <Loader2 className="w-4 h-4 animate-spin" />}
            {poStatus === 'success' && <CheckCircle className="w-4 h-4" />}
            {poStatus === 'error' && <AlertCircle className="w-4 h-4" />}
            {poStatus === 'idle' && <ShoppingCart className="w-4 h-4" />}
            {poStatus === 'idle' && '下达采购订单'}
            {poStatus === 'loading' && '创建中...'}
            {poStatus === 'success' && poResult}
            {poStatus === 'error' && '重试'}
          </button>
          {poStatus === 'error' && poResult && (
            <p className="text-xs text-red-500 mt-2">{poResult}</p>
          )}
        </div>
      )}

      {/* Ontology fields */}
      <div className="glass-panel p-4 flex flex-col gap-3">
        <h3 className="text-sm font-semibold text-slate-700">数据字段</h3>
        {Object.entries(event.fields).map(([nodeId, fields]) => {
          const color = GROUP_COLORS[nodeId] ?? '#3b82f6';
          return (
            <div key={nodeId}>
              <div className="flex items-center gap-2 mb-1.5">
                <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ backgroundColor: color }} />
                <span className="text-xs font-medium text-slate-600">{nodeId}</span>
              </div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-1 pl-4">
                {fields.map((f) => (
                  <div key={f.api_name} className="flex justify-between text-xs py-0.5">
                    <span className="text-slate-400">{f.display_name}</span>
                    <span className="text-slate-700 font-medium">{String(f.value)}</span>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {/* Subway map */}
      <div className="glass-panel p-4">
        <h3 className="text-sm font-semibold text-slate-700 mb-2">事件进度</h3>
        <SubwayMap nodes={event.subwayMap.nodes} />
      </div>
    </motion.div>
  );
};
