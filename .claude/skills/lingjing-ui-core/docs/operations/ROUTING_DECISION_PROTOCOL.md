## 🧩 ROUTING_DECISION_PROTOCOL — Phase 1 Deep Path 路由与升级决策协议（b_system + ue5_overlay + ai_assistant + presentation）

> **目的**：把当前 Phase 1 在 **未命中 Fast Path** 或 **已触发升级条件** 时需要执行的 `Scene → Task → Type/Mode → Template → Level → Guard` 深链决策写成一份可执行协议，供 Claude Code / AI 稳定收口。
> **范围**：Phase 1 主线先走 `SKILL.md + data/fast_path_router.json`；只有 `b_system`、`ue5_overlay`、`ai_assistant`、`presentation` 未命中快链，或双试点命中后触发升级，才进入本协议。

---

## 1. 升级后主链步骤（仅在未命中 Fast Path 或触发升级时执行）

> 默认顺序：先读 `SKILL.md` 与 `data/fast_path_router.json`。只有 Fast Path 未命中、越界、进入验证/回归、或需要 matrix/guard authority 时，才继续执行下面这条 Deep Path 主链。

1. **Step 1：判定 scene**
   - 依据：
     - 用户需求语义（后台系统 / UE5 叠加层 / 官网 / 幻灯片 / AI 工作台）；
     - `SKILL.md` 与 `TRUTH_SOURCES.md` 中的场景定义；
     - `scene_coverage_matrix.yml.scene_coverage` 中可用场景列表。
  - Phase 1 中，若需求同时满足以下任一条件，应优先判为：
    - `b_system`：后台管理系统 / 运营驾驶舱 / 工单 / 配置类场景；
    - `ue5_overlay`：UE5 Web Overlay / 数字孪生叠加层 + 三维视口 + world-marker + HUD；
    - `ai_assistant`：页面主任务是**围绕当前异常 / 对象持续与 AI 协作**，通过 AI 快速形成判断，再结合右侧业务证据完成下钻与处置；或需求明确出现“AI 工作台首页 / AI 协作首页 / 异常分析首页 / 对话驱动首页 / 左侧固定 AI 助手区 / AI-first dashboard / conversation-first workspace”等语义。
    - `presentation`：页面主任务是单页叙事型演示汇报，且语义明确落在产品介绍 / 方案汇报 / 商业汇报，不涉及复杂导航、多页面流程或规划提案扩面。
  - **AI-first 判错句**：如果去掉左侧 AI 区后，页面仍完整成立为普通后台首页 / dashboard / operations workspace，则**不应**判为 `ai_assistant`。
  - **Presentation 判错句**：如果页面核心需求已超出单页叙事型汇报，或需要承载 `planning_proposal`、复杂导航、多页流转、反例模板替代，则**不应**停留在 Fast Path presentation。

2. **Step 2：命中 task_router（任务 → 场景）**
   - 读取 `data/task_router.json`：
     - 按 `scene` 过滤出 `b_system`、`ue5_overlay`、`ai_assistant` 或 `presentation` 的任务条目；
     - 使用 `keywords_zh` / `keywords_en` 与需求语义匹配，选出最接近的 `id`。
   - Phase 1 重点任务示例：
     - `b_system_dashboard_overview`、`b_system_list`、`b_system_advanced_list`、`b_system_detail`、`b_system_operations_workspace`；
     - `ue5_overlay_mode_1_single_hud`、`ue5_overlay_minimal_no_hud`、`ue5_overlay_mode_2_hud_sidepanel`、`ue5_overlay_mode_3_hud_alert_center`、`ue5_overlay_digital_twin_cockpit`；
     - `ai_assistant_workspace`；
     - `presentation_product_story`。
   - **默认优先级**：
     - 当需求同时含有“首页 / 总览 / 监控 / 趋势 / 告警”与“AI 主入口 / 持续协作 / 左侧固定 AI 助手区”时，必须优先命中 `ai_assistant_workspace`，不得因为出现 KPI / 图表 / 列表 就默认回退到 `b_system_dashboard_overview`。
     - 当需求明确是产品介绍 / 商业汇报型单页演示时，优先命中 `presentation_product_story`；但若同时出现规划提案、多页面流程、复杂导航或模板晋级判断，则直接升级到 Deep Path 继续核查。

3. **Step 3：从 task 读取 Type / Mode 元信息**
   - 对 `b_system`：
     - 从命中的任务条目读取 `target_type`，值与 `docs/system-template-map.md` 中的类型对应：
       - `"dashboard"` → 工作台 / 仪表盘
       - `"list"` → 列表页
       - `"advanced_list"` → 高级筛选列表
       - `"detail"` → 详情页
       - `"operations_workspace"` → 多流并列作业工作台
   - 对 `ue5_overlay`：
     - 从命中的任务条目读取 `layout_mode` 与 `target_mode`：
       - `"minimal"` → minimal overlay（无 HUD 极简骨架）
       - `1` → Mode 1 单 HUD
       - `2` → Mode 2 HUD + 右侧详情面板
       - `3` → Mode 3 HUD + 告警中心
       - `"N/A"` → 数字孪生驾驶舱（基于 Mode 2/3/5 的扩展场景，需结合 `docs/ue5-template-map.md` 与 Guard 协议谨慎处理）。
  - 对 `ai_assistant`：
    - 当前 authority 主链固定为 `page_type = assistant_workspace`；
    - 其判定前提不是“页面里有 AI 模块”，而是“AI 对话区本身就是首页一级结构与主操作框架”；
    - 若需求主线仍是 KPI 总览、趋势浏览、后台看板或多作业流平权并列，应分别回退到 `b_system_dashboard_overview` 或 `b_system_operations_workspace`。
  - 对 `presentation`：
    - 首轮双试点只允许 `page_type = product_presentation | business_report`；
    - 当前唯一受控 task 为 `presentation_product_story`；
    - 若需求落在 `planning_proposal`、工作汇报、极简反例、复杂多页流程或模板晋级判断，则不能停留在 Fast Path，必须继续执行本协议。

4. **Step 4：查模板映射（type/mode/page_type → template 族）**
   - 对 `b_system`：
     - 打开 `docs/system-template-map.md`，找到对应 `type_name` 段落：
       - 读取其中的 `primary_example`、`fallback_examples`；
       - 读取 `recommended_level`、`required_shell`、`key_modules`、`common_misuse`、`human_confirmation_needed`。
   - 对 `ue5_overlay`：
     - 打开 `docs/ue5-template-map.md`，找到对应 `mode_id` 段落：
       - 读取 `primary_example`、`fallback_examples`；
       - 读取 `recommended_level`、`required_shell`、`required_layers`、`common_misuse`、`human_confirmation_needed`。
  - 对 `ai_assistant`：
    - 直接读取 `data/fast_path_router.json`、`scene_coverage_matrix.yml.scene_coverage.ai_assistant` 与 `examples/b-system/b-system-ai-assistant.html`；
    - **框架层起点**：该模板的语义原型（archetype）为 `ai_workspace_home`，框架层主壳是 `ai-workspace`；其物理路径虽在 `examples/b-system/` 下，但语义和框架层均不归属于 `b_system`；
    - **禁止的路由模式**：先选 `b_system 壳（b-layout-sidebar → b-main → b-content）`，再往 `b-content` 里放 `ai-workspace`；这等于把 AI 工作台降级为业务内容块；
    - **正确路由模式**：`ai_assistant scene → ai-workspace 一级壳 → left_ai_dock（assistant-sidebar）+ right_business_context`；
    - 必须保留 **left_ai_dock（左侧 AI 主区）+ right_business_context（右侧业务支撑区）** 的双区骨架，禁止退化为“dashboard + AI 卡片”。
  - 对 `presentation`：
    - 先读取 `data/fast_path_router.json`、`data/task_router.json`、`data/template_router.json` 与 `examples/presentation/presentation-product.html` / `presentation-business.html`；
    - **受控模板范围**：只允许 `presentation-product.html` 与 `presentation-business.html` 作为首轮快链模板；
    - **框架层起点**：必须保留 `presentation-slide + slide-title + presentation-slide-indicators` 的叙事型骨架；
    - **禁止的路由模式**：把 `planning.html`、`work-report.html`、`minimal.html` 直接当作等价模板，或把多页流程硬塞成单页汇报；
    - 若模板范围、page_type、叙事结构任一不稳，立即升级到 matrix / validation / guard。

5. **Step 5：通过 template_router / matrix 校验模板真值**
   - 读取 `data/template_router.json` 与 `scene_coverage_matrix.yml`：
     - 找到 `path` 等于上述 `primary_example` / `fallback_examples` 的条目；
     - 校验：
       - `scene` 是否与当前 scene 一致；
      - `grade` 是否为 `canonical`、允许的 `candidate`，或已登记的 `limited`；
      - `use_scope` 是否为 `default`，或在使用 `limited` 时已满足 Guard 条件；
      - 对 `ue5_overlay`：`layout_mode` 是否与当前 `target_mode` 一致；
      - 对 `ai_assistant`：若模板为 `limited`，则必须已命中 `task_id = ai_assistant_workspace`，且首页结构判据通过；
      - 对 `presentation`：若模板为 `candidate`，则必须已命中 `task_id = presentation_product_story`，且 `page_type ∈ {product_presentation, business_report}`。
  - 如果出现 `grade: demo / anti_pattern` 或 `use_scope: forbidden`，必须放弃该模板并触发 Guard 协议。

6. **Step 6：用 scene_coverage_matrix 判 Level**
   - 依据：
     - `scene_coverage_matrix.yml.decision_matrix` 的 Level 1/2/3 机器规则；
     - `scene_coverage_matrix.yml.scene_coverage.<scene>.candidate_templates` 中的 `preferred_level` 与 `suited_for`；
     - `docs/system-template-map.md` / `docs/ue5-template-map.md` 中的 `recommended_level` 与选中模板对需求的覆盖度。
   - 判定原则（简化版）：
     - 若存在高匹配 canonical 模板，且只需轻调 KPI/文案/字段 → 倾向 `level_1`；
     - 若需在现有组件 / shell 内大幅编排模块（列表 / 详情 / 告警中心 / 复杂面板 / AI 证据链） → 倾向 `level_2`；
     - 若新增多个关键业务模块且信息架构明显超出现有模板 / 组件 → 倾向 `level_3`（但仍需保持 shell 一致）。
   - **`ai_assistant` 特殊规则**：`assistant_workspace` 默认倾向 `level_2`；若只是把普通 dashboard 左上角加一块 AI 卡片，不得通过降级 Level 的方式冒充 AI-first 首页。

7. **Step 7：输出 PRE-GEN 声明**
   - 在写任何 HTML / 结构代码前，输出一段 PRE-GEN，明确：
     - 当前决策的 `scene` / `page_type` / `layout_mode`；
     - 选中的 `template`（具体路径）与 `level`；
     - 拟保留的 `frame_shell`；
     - class 与审计的来源 `class_check`。

8. **Step 8：进入审计 / Guard**
   - 编排或改造页面后：
     - 必须运行 `scripts/skill-audit.js <file> --scene <scene>`；
     - 按 `scene_coverage_matrix.yml.decision_matrix.audit_contract.required_summary_fields` 输出审计摘要；
     - 若触发 `frame_shell_missing` / `unknown_classes` / `demo_modifier_leak` / `broken_resource_refs` 等 ERROR，必须先修复再交付。
   - 对 `ai_assistant` 额外执行 AI-first Guard：
     - 左侧 AI 区必须是首页一级核心区与首屏主入口；
     - 右侧业务区只能作为证据 / 下钻 / 上下文支撑，不得反向成为首页主链；
     - 禁止把 AI 对话区设计为普通内容卡片；
     - 禁止将 AI 区与图表、列表、指标卡以同级卡片方式均分排布；
     - 如果用户第一眼看到的是“后台数据大盘”，而不是“AI 协作工作台”，则结构判错。
   - 若过程中发现涉及 Mode / Level 升级、使用 limited 模板或数字孪生驾驶舱，应按 `docs/EXTENSION_GUARD.md` 的规则停下询问人类或拒绝扩展。

---

## 2. PRE-GEN 字段来源表（b_system + ue5_overlay + ai_assistant + presentation）

> **目标**：明确 PRE-GEN 每个字段从哪一份真值源读取，减少 AI 的自由发挥空间。

- **`scene`**
  - 来源：
    - 用户需求语义 + `SKILL.md` 场景章节 + `TRUTH_SOURCES.md` 场景说明；
    - `scene_coverage_matrix.yml.scene_coverage` 中存在的 scene 列表。
- **`page_type`**（`b_system` / `ai_assistant` / `presentation`）
  - 来源：
    - `data/task_router.json.tasks[*].page_types`；
    - `data/task_router.json.tasks[*].target_type` 与 `docs/system-template-map.md` 的映射（仅 `b_system`）；
    - `ai_assistant` 当前固定为 `assistant_workspace`；
    - `presentation` 双试点当前只允许 `product_presentation`、`business_report`。
- **`layout_mode`**（仅 `ue5_overlay`）
  - 来源：
    - `data/task_router.json.tasks[*].layout_mode`；
    - `data/task_router.json.tasks[*].target_mode` 与 `docs/ue5-template-map.md` 中 `mode_id` 的映射。
- **`template`**
  - 初始候选来源：
    - `data/task_router.json.tasks[*].primary_templates` / `fallback_templates`；
    - 对应类型 / 模式在 `docs/system-template-map.md` / `docs/ue5-template-map.md` 的 `primary_example` / `fallback_examples` 字段；
    - `scene_coverage_matrix.yml.scene_coverage.ai_assistant.candidate_templates[*]`。
  - 最终确认：
    - 用 `data/template_router.json.templates[*]` 与 `scene_coverage_matrix.yml` 校验 `scene` / `grade` / `use_scope` / `layout_mode`（UE5），仅在通过时方可写入 PRE-GEN。
- **`level`**
  - 来源：
    - `scene_coverage_matrix.yml.decision_matrix` 中的 Level 规则；
    - `scene_coverage_matrix.yml.scene_coverage.<scene>.candidate_templates[*].preferred_level`；
    - `docs/system-template-map.md` / `docs/ue5-template-map.md` 中的 `recommended_level` 与当前需求的匹配度。
  - 判定过程：
    - 先根据模板匹配度与模块覆盖度评估 Level 1 是否充分；
    - 若出现多模板编排或新增多个关键模块，再考虑 Level 2/3，并触发 `EXTENSION_GUARD` 中的复审规则。
- **`frame_shell`**
  - 来源：
    - `scene_coverage_matrix.yml.shell_consistency.<scene>.mandatory_classes` 与 `required_dom_chains`；
    - `scene_coverage_matrix.yml.shell_consistency.<scene>.layout_shells`；
    - `docs/system-template-map.md` / `docs/ue5-template-map.md` 中的 `required_shell` 描述；
    - `ai_assistant` 额外参考 `scene_coverage_matrix.yml.scene_coverage.ai_assistant.module_shells`；
    - `presentation` 双试点额外参考 `scene_coverage_matrix.yml.scene_coverage.presentation.module_shells` 与 `data/fast_path_router.json`。
  - PRE-GEN 中应至少列出：
    - `b_system`：`b-layout-sidebar + b-sidebar + b-main + b-header` 等；
    - `ue5_overlay`：`ue5-overlay-root + ue5-overlay-viewport + ue5-overlay-safe-area` 为固定骨架，`topbar-hud / detail-panel / alert-center / world-marker` 按命中的任务路径增减；
    - `ai_assistant`：`ai-workspace + left_ai_dock(assistant-sidebar) + right_business_context`，并明确“左 AI 右业务”的双区骨架不变。**⚠️ 禁止写 `b-layout-sidebar + b-main + b-content` 作为 ai_assistant 的 frame_shell，这是框架母体错位。**
    - `presentation`：`presentation-slide + slide-title + presentation-slide-indicators`，并保持单页叙事型演示骨架，不得擅自扩成多页流程替身。
- **`class_check`**
  - 来源：
    - `TRUTH_SOURCES.md` 中对类名真值源的说明；
    - `skill_version.json.data.class_registry` 条目；
    - `data/class_registry.json` 本身；
    - `scripts/skill-audit.js` 使用说明。
  - PRE-GEN 中建议写为：
    - `data/class_registry.json` + `scripts/skill-audit.js <file> --scene <scene>`，并隐含遵守 `scene_coverage_matrix.yml.shell_consistency.<scene>.machine_enforcement` 中的规则。

---

## 3. 极简示例（system / UE5 / AI 各一条）

> 以下仅演示协议如何被调用，不展示具体 HTML 结构。

### 3.1 示例：b_system — 生产运营总览页（Dashboard）

- **输入需求（摘要）**：
  - “航空制造管理后台的生产运营总览页，包含产线任务 KPI、生产进度趋势、工单分布、异常 / 告警动态、重点待办。”
- **按协议走主链**：
  1. 判定 `scene = b_system`；
  2. 在 `task_router.json` 命中 `id = b_system_dashboard_overview`；
  3. 读取 `target_type = "dashboard"`；
  4. 在 `docs/system-template-map.md` 中找到“工作台 / 仪表盘”段落，读取 `primary_example = examples/b-system/b-system-complete.html` 等；
  5. 在 `template_router.json` 中校验该模板 `scene = b_system` 且 `grade = canonical`、`use_scope = default`；
  6. 结合 `scene_coverage_matrix.yml` 与模板映射，判定本次可采用 `level_1`；
  7. 输出 PRE-GEN：
     - `scene = b_system`
     - `page_type = dashboard`
     - `layout_mode = n/a`
     - `level = level_1`
     - `template = examples/b-system/b-system-complete.html`
     - `frame_shell = b-layout-sidebar + b-sidebar + b-main + b-header + b-content`
     - `class_check = data/class_registry.json + skill-audit.js --scene b_system`
  8. 之后才进入页面编排与审计。

### 3.2 示例：ue5_overlay — 设备质量追踪 Overlay（Mode 2）

- **输入需求（摘要）**：
  - “数字孪生设备质量追踪场景，需要顶部质量 KPI、右侧设备详情 / 质检 / 异常、三维场景与 world-marker、HUD 快速定位异常设备。”
- **按协议走主链**：
  1. 判定 `scene = ue5_overlay`；
  2. 在 `task_router.json` 命中 `id = ue5_overlay_mode_2_hud_sidepanel`；
  3. 读取 `layout_mode = 2` 与 `target_mode = 2`；
  4. 在 `docs/ue5-template-map.md` 中找到 `mode_id = 2` 段落，读取 `primary_example = examples/ue5-overlay/ue5_overlay_quality_tracking.html`；
  5. 在 `template_router.json` 中校验该模板 `scene = ue5_overlay`、`layout_mode = 2`、`grade = canonical`、`use_scope = default`；
  6. 结合 `scene_coverage_matrix.yml` 与模板映射，判定本次可采用 `level_1`；
  7. 输出 PRE-GEN：
     - `scene = ue5_overlay`
     - `page_type = overlay_dashboard`
     - `layout_mode = 2`
     - `level = level_1`
     - `template = examples/ue5-overlay/ue5_overlay_quality_tracking.html`
     - `frame_shell = ue5-overlay-root + ue5-overlay-viewport + ue5-overlay-safe-area + topbar-hud topbar-hud--with-sidepanel + detail-panel`
     - `class_check = data/class_registry.json + skill-audit.js --scene ue5_overlay`
  8. 如有升级为双侧面板 + Dock 的诉求，应先参考 `docs/EXTENSION_GUARD.md` 再决定是否切换 Mode 5 / Level 2/3。

### 3.3 示例：ai_assistant — 异常分析首页（AI-first）

- **输入需求（摘要）**：
  - “异常分析首页，左侧固定 AI 助手区承接当前异常上下文与多轮协作，右侧展示关键指标、重点异常对象、趋势图、风险分布与下钻入口。”
- **按协议走主链**：
  1. 判定 `scene = ai_assistant`；
  2. 在 `task_router.json` 命中 `id = ai_assistant_workspace`；
  3. 读取 `page_type = assistant_workspace`；
  4. 在 `scene_coverage_matrix.yml.scene_coverage.ai_assistant` 与 `examples/b-system/b-system-ai-assistant.html` 中确认双区骨架与风险边界；
  5. 在 `template_router.json` / matrix 中校验该模板 `scene = ai_assistant`、`grade = limited`、`task_id = ai_assistant_workspace`；
  6. 结合 `scene_coverage_matrix.yml`，判定本次通常采用 `level_2`；
  7. 输出 PRE-GEN：
     - `scene = ai_assistant`
     - `page_type = assistant_workspace`
     - `layout_mode = n/a`
     - `level = level_2`
     - `template = examples/b-system/b-system-ai-assistant.html`（语义原型 ai_workspace_home；物理路径在 b-system/ 不代表框架层归属）
     - `frame_shell = ai-workspace + left_ai_dock(assistant-sidebar) + right_business_context`（⚠️ 不是 b-layout-sidebar + b-main + b-content）
     - `class_check = data/class_registry.json + skill-audit.js --scene ai_assistant --task ai_assistant_workspace`
  8. 若首屏变成”先看统计卡 / 图表 / 表格，再去找 AI”，则触发 AI-first Guard，必须改判或返工。
  9. 若 ai-workspace 被实现为 b-content 的直接子节点（框架母体错位），则触发 ai_workspace_as_b_content_child Guard，必须返工。
