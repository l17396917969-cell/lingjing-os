# dual_pack_fast_path — UI / UX 双包 Fast Path 协同协议

> **适用范围**：同一任务中同时调用 `lingjing-ui-core`（UI 包）和 `lingjing-ux-core`（UX 包）时，且任务已命中 Fast Path 路由。
> **目标**：避免双包各自走完整取证链串行执行，缩短从需求到代码产出的链路。
> **不替代**：本协议不替代 `fast_path_router.json`、`scene_coverage_matrix.yml`、`skill-audit.js`；仅约定双包协同节奏。

---

## 1. 适用条件（两条都要满足才启用本协议）

1. 当前任务已命中 `fast_path_router.json` 中的某条路由（`ai_assistant_workspace` / `ai_first_exception_prototype` / `presentation_product_story`）
2. 当前任务同时需要 UX 包产出 `ux_spec` 并交由 UI 包落地

若仅使用 UI 包单包，本协议不适用，按 `SKILL.md §0.0.1` 正常执行即可。

---

## 2. 双包最小读取集合

### 2.1 UX 包最小读取集合（原型类 / Fast Path 任务）

| 步骤 | 读取内容 | 说明 |
|---|---|---|
| 必读 | PRD / 需求文档 | 任务输入 |
| 必读 | `lingjing-ux-core/SKILL.md §0.0.1` 步骤说明 | 获取输出结构 |
| Fast Path 推荐 | `scenes/ai_assistant_workspace.yml` | `ai_assistant_workspace` / `ai_first_exception_prototype` 的最小 scene 真值源 |
| Fast Path 推荐 | `examples/ux_spec_ai_assistant_workspace.yml` | `ai_assistant_workspace` 的 minimal `ux_spec` 参考样例；在该场景下属于合理最小取证，不视为偏离 Fast Path |
| **可跳过** | `modes/` 全量目录读取 | Fast Path 场景已知，无需枚举所有模式 |
| **可跳过** | `scenes/` 全量目录读取 | Fast Path 场景已知，ai_assistant 或 presentation 已稳定；但上述 `ai_assistant_workspace` 场景文件仍可作为最小读取集合的一部分 |
| 按需 | `patterns/exception_handling.yml` 或已知模式文件 | 仅在 PRD 包含未见过的交互模式时读取 |
| 必须产出 | minimal ux_spec（见 §3） | 骨架级别即可，不追求完整 canonical ux_spec |
| 必须执行 | `ux-spec-lint.js`（类名校验） | 但不阻塞 UI 包并行启动 |

### 2.2 UI 包最小读取集合（收到 minimal ux_spec 后）

| 步骤 | 读取内容 | 说明 |
|---|---|---|
| 必读 | `lingjing-ui-core/SKILL.md §0.0.1` | 取证规约入口 |
| 必读 | `data/fast_path_router.json` | 确认命中路由 + Stop Rule 条件 |
| 必读 | minimal ux_spec 文件 | UI 消费 `pages / component_roles / dev_handoff` |
| 必读 | 调用方项目结构文件 | 确认产物落点 |
| 必读 | 命中的模板文件（如 `examples/b-system/b-system-ai-assistant.html`） | 框架层参考 |
| Fast Path 推荐 | `examples/b-system/pj-b-system-ai.css` | 对 `ai_assistant_workspace` 而言属于模板 companion 资源；若目标是快速复用 AI-first 首页骨架，首轮应与主模板一起确认 |
| **可跳过** | `scene_coverage_matrix.yml` | Fast Path Stop Rule 满足时不读 |
| **可跳过** | `data/class_registry.json`（首轮） | 后置到 skill-audit.js 阶段 |
| **可跳过** | `b-system-layout-playbook.md` / `ue5-overlay-layout-playbook.md` | ai_assistant Fast Path 不需要 |

---

## 3. minimal ux_spec 定义（Fast Path 场景专用）

**minimal ux_spec** 是 Fast Path 场景下 UX 包允许产出的最简形态，UI 包可据此立即启动。

**必须包含的字段**：

```yaml
ux_spec:
  design_request:
    product_scene: "ai-assistant"        # 或其他命中场景
    target_scene_id: "ai_assistant_workspace"
  scene:
    id: <场景 id>
    summary_zh: <一句话说明>
  flows:
    - id: <主流程 id>
      steps: [<步骤列表>]
  pages:
    - id: <页面 id>
      route_path: <路由路径>
      priority: high|medium|low
      component_roles:
        - role: <角色名>
          lingjing_core_class: <canonical 类名>
  navigation:
    entry_page_id: <首页 id>
    page_links: []
  dev_handoff:
    implemented_pages: [<页面 id 列表>]
    future_pages: []
    planned_page_count: <N>
    delivered_page_count: <N>
```

**可以暂缺、后续补充的字段**（不阻塞 UI 启动）：
- `ux_goals_zh` 详细描述
- `interaction_modes` 详细说明
- `dev_handoff.edge_cases_zh` 边界说明
- `dev_handoff.api_expectations_zh`

---

## 4. 双包并行协同节奏

```
UX 包                           UI 包
  │                               │
  ├─ 读 PRD                       │
  ├─ 读 SKILL.md §0.0.1           │
  ├─ 产出 minimal ux_spec ───────►├─ 读 fast_path_router.json
  │                               ├─ 命中 → Stop Rule 满足
  ├─ 跑 ux-spec-lint.js (并行)    ├─ 读 minimal ux_spec
  │                               ├─ 读命中模板
  │                               ├─ 产出 PRE-GEN + 框架层代码
  │                               │
  ├─ lint 结果回传（有 ERROR 时）──►├─ 若有 lingjing_core_class ERROR：暂停当前页，修复后继续
  │                               │
  │                               ├─ 各页生成完成后跑 skill-audit.js
  │                               └─ 输出交付摘要
```

**关键原则**：
- UX 产出 minimal ux_spec 后，**UI 立即并行启动框架层**，不等 ux-spec-lint 全量通过
- 对于 `ai_assistant_workspace`，`examples/b-system/pj-b-system-ai.css` 属于模板 companion 资源，不是普通可选项目级样式；若目标是快速复用 AI-first 首页骨架，UI 首轮应与主模板一起确认该文件
- 读取 `scenes/ai_assistant_workspace.yml` 与 `examples/ux_spec_ai_assistant_workspace.yml`，在该场景下属于合理的最小取证，不应简单视为偏离 Fast Path
- ux-spec-lint 结果只影响对应的 `lingjing_core_class` 修正，不重启整条 UI 链路
- class_registry 类名校验由 UI 包的 `skill-audit.js` 统一收口，UX 包的 lint 只校验 UX handoff 字段合法性

---

## 5. 何时退出本协议、进入 Deep Path

以下任意一条触发，双包均回到各自完整取证链：

- 需求含**验证 / 回归 / 对标 / 审计取证**
- UX 包 lint 结果含 **ERROR 级别类名**，且无法快速修复
- UI 包判断 `fast_path_router.json` 中任意 `deep_path_triggers` 被触发
- 框架层出现争议（如页面结构无法稳定共享 `ai-workspace` 壳）
- PRD 页数 > 5 页，或出现 UE5 / B 端完整导航需求

---

## 6. 本协议与现有文档的关系

| 文档 | 关系 |
|---|---|
| `fast_path_router.json` | 本协议是其 `stop_condition` 在双包场景下的执行细则 |
| `lingjing-ui-core/SKILL.md §0.0.1` | Fast Path Stop Rule 已同步写入，本协议是其双包扩展说明 |
| `lingjing-ux-core/SKILL.md §0.0.1` | 本协议补充了 UX 包在 Fast Path 下的最小读取策略，不修改 UX 包原有流程 |
| `scene_coverage_matrix.yml` | Deep Path 权威来源，本协议不替代 |
| `skill-audit.js` | class_registry 校验仍由 audit 统一收口，本协议不绕过 |
