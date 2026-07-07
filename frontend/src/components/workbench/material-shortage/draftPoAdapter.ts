/**
 * proposalToDraftPO — orchestrator proposal → DraftPO 归一化适配。
 *
 * 单一真相源。DraftPOCard 和 MaterialShortageWorkbenchPage 共用此函数，
 * 避免两份实现漂移不一致。
 */

export function proposalToDraftPO(
  prop: Record<string, any>,
  proposalId?: string,
): Record<string, any> {
  const ctx: Record<string, any> = {};
  for (const [k, v] of Object.entries(prop)) {
    if (k.endsWith('_context') && v && typeof v === 'object') Object.assign(ctx, v);
  }
  return {
    id: prop.id || proposalId || '',
    part_name: prop.partName || ctx.name || '',
    supplier_name: (ctx.supplier_name || ctx.person_name || null) as string | null,
    quantity: null,
    unit_price: null,
    total_amount: null,
    standard_price: null,
    price_premium_pct: null,
    estimated_delivery: (ctx.expected_arrival || ctx.calibration_due || null) as string | null,
    status: prop.status || 'pending_approval',
    category: prop.category || '',
    days_overdue: (ctx.days_overdue ?? ctx.remaining_days ?? null) as number | null,
    supplier_on_time_rate: (ctx.supplier_on_time_rate ?? null) as number | null,
    po_number: (ctx.po_reference || ctx.route_name || ctx.name || proposalId || prop.id || '') as string,
    workflow_id: (prop.workflow_id as string) || undefined,
    context_facts: (prop.context_facts as Array<{ label: string; value: string }>) || [],
  };
}
