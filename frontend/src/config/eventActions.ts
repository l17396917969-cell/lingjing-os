import type { EventInstance } from '@/types/app';

export type ActionVariant = 'primary' | 'secondary' | 'danger';

export interface ActionResult {
  ok: boolean;
  message?: string;
}

export interface EventAction {
  id: string;
  label: string;
  appIds: string[];
  variant: ActionVariant;
  iconName?: string;
  handler: (event: EventInstance) => Promise<ActionResult>;
}

export const ACTION_REGISTRY: EventAction[] = [];

const ONTOLOGY_API = (import.meta as unknown as { env: { VITE_ONTOLOGY_API?: string } }).env.VITE_ONTOLOGY_API || '/ontology';

ACTION_REGISTRY.push({
  id: 'create-po',
  label: '下达采购订单',
  appIds: ['supplier-mgmt'],
  variant: 'primary',
  iconName: 'ShoppingCart',
  handler: async (event: EventInstance): Promise<ActionResult> => {
    const fields = Object.values(event.fields).flat();
    const partId = fields.find((f) => f.api_name === 'id')?.value;
    const shortage = fields.find((f) => f.api_name === 'shortage')?.value;

    if (!partId) return { ok: false, message: '无法获取零件ID' };

    try {
      const resp = await fetch(`${ONTOLOGY_API}/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action_rid: 'action:CreatePurchaseOrder',
          params: {
            supplier_id: 1,
            part_id: Number(partId),
            quantity: Number(shortage) || 10,
            notes: `紧急补货 - ${event.title}`,
          },
        }),
      });
      const result = await resp.json() as { error?: string; result?: { purchase_order_id?: number } };
      if (result.error) return { ok: false, message: result.error };

      const poId = result.result?.purchase_order_id;
      if (poId) {
        void fetch(`${ONTOLOGY_API}/execute`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            action_rid: 'action:IssuePurchaseOrder',
            params: { purchase_order_id: poId },
          }),
        });
        return { ok: true, message: `采购单 #${poId} 已创建并下达` };
      }
      return { ok: true, message: '采购单已创建' };
    } catch (err) {
      return { ok: false, message: `请求失败: ${String(err)}` };
    }
  },
});

ACTION_REGISTRY.push({
  id: 'mark-handled',
  label: '标记已处理',
  appIds: [],
  variant: 'secondary',
  iconName: 'CheckCircle',
  handler: async (_event: EventInstance): Promise<ActionResult> => {
    return { ok: true, message: '已标记为处理完成' };
  },
});

ACTION_REGISTRY.push({
  id: 'ignore',
  label: '忽略',
  appIds: [],
  variant: 'secondary',
  iconName: 'XCircle',
  handler: async (_event: EventInstance): Promise<ActionResult> => {
    return { ok: true, message: '已忽略此事件' };
  },
});

export function getActionsForApp(appId: string): EventAction[] {
  return ACTION_REGISTRY.filter(
    (a) => a.appIds.length === 0 || a.appIds.includes(appId),
  );
}

export function registerAction(action: EventAction): void {
  ACTION_REGISTRY.push(action);
}
