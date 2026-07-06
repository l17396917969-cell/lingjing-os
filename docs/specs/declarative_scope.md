# 声明化范围边界

> P0 交付物，Claude + Codex 双重审查后定稿。

## 覆盖范围（in scope）

**event_factory 族** — `card_scenarios.py` 中 5 个 `event_factory` 函数：

| factory | key | 行号 | 
|---------|-----|------|
| `_equipment_event` | equipment_calibration | :589-631 |
| `_permission_event` | permission_expire | :539-588 |
| `_po_overdue_event` | po_expedite | :421-475 |
| `_po_at_risk_event` | po_at_risk | :478-536 |
| `_early_event` | early_purchase | :372-418 |

特征：1 ctx → 1 event dict，全量 f-string 拼接，唯一分支逻辑是 `businessImpactLevel` 阈值。

## 明确排除（non-goal）

### process_revision
- 位置：`api.py:2100` `_build_process_revision_events`，不在 `CARD_SCENARIOS` 循环内
- 理由：多分支路由（`completeness ≥ 50 → notify_switch / < 50 → notify_wait`），非 `field ≥ const → value` 阈值。硬塞进模板 = 触犯反 DSL 红线。**单列下一轮。**

### 内联基础构建器（4 个）
- 位置：`api.py:1900-2077` 
- 事件类型：库存预警（EVT-WARN）、工单（EVT-WO）、缺件（EVT-MISS）、补货（EVT-URG）
- 理由：形状不同——源列表 → 过滤 → 条件文案 → 扇出多类事件。含选择/分支/扇出逻辑，`{ctx.field}` + `thresholds` DSL 无法表达。
- 这些事件在 golden fixtures 之外，不进入 `render_event`。

## 模板语法表达力边界

当前 `{ctx.field}` 插值语法可覆盖 f-string 场景，但不支持：

| 构造 | 示例 | 方案 |
|------|------|------|
| 字段回退 | `part_name or po_ref` | `{field_a\|field_b}` fallback |
| 内联条件 | `{'('+customer+')' if customer else ''}` | `{?field:…}` 条件块 |
| 整段分支 | affectedScope 整体二选一 | 暂不泛化，该条保留 factory |
| 反向阈值 | `remaining <= 2` | `lte` 算子 |

模板语法不在本轮做成通用表达式引擎——只加必要的最小扩展（`\|` 回退、`lte`），条件块和整段分支保留 factory 不做抽象。

## 验收策略

P1 采用 **deep-equal**（`json.loads` 后递归比对），而非字节级 diff。
- key 顺序：schema 按 A/B/C/D 分组输出 → 与旧 factory 的 A/B/C 交错顺序不同。JSON 语义相同但字符串不同。
- 对齐 [[lingjing_test_philosophy]]："测会被悄悄改坏的东西"，key 顺序不是行为。
