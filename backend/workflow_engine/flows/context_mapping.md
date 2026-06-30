# proposal context ↔ workflow input 字段对照表

> 来源：`backend/seed/proposals.json` 真实 po_overdue_context + `backend/category_meta.py` ctx_key 定义
> 用途：Step 4 proposal_action 接线时逐字段验证

## po_expedite（逾期催单）

ctx_key = `po_overdue_context`

| po_overdue_context 字段 | workflow `${start.xxx}` | 类型 | 用途 |
|------------------------|------------------------|------|------|
| `po_id` | `${start.po_id}` | str | 查 PO 状态（connector） |
| `supplier_id` | `${start.supplier_id}` | str | 通知供应商（connector） |
| `supplier_name` | `${start.supplier_name}` | str | 回执文案插值 |
| `part_name` | `${start.part_name}` | str | 回执物料名 |
| `days_overdue` | `${start.days_overdue}` | int | 条件分支路由（>0 走 notify） |
| `po_reference` | — | str | 回执可选（po_id 替代） |
| `supplier_on_time_rate` | — | float | 本期不用 |
| `supplier_risk_flag` | — | str | 本期不用 |
| `qty_ordered` | — | int | 本期不用 |
| `qty_received` | — | int | 本期不用 |
| `expected_arrival` | — | str | 本期不用 |

## ⚠️ 分支条件说明

当前 v1 分支条件 `${start.days_overdue}` 来自 proposal context（卡上下文里算好的逾期天数），不是 check_po connector 的 ERP 实时查询结果。原因是 connector 暂为 echo（mock executor）。接真实 connector 后，分支条件应改为 `${check_po.days_overdue}`——从 ERP 实时查询结果路由。

## proposal_action 接线参数

```python
# 从 proposal entry 提取 context 传给 engine.run()
ctx = entry.get("po_overdue_context") or {}
result = engine.run("po_expedite_v1", {
    "proposal_id": pid,
    "po_id": ctx.get("po_id"),
    "supplier_id": ctx.get("supplier_id"),
    "supplier_name": ctx.get("supplier_name"),
    "part_name": ctx.get("part_name"),
    "days_overdue": ctx.get("days_overdue", 0),
})
```
