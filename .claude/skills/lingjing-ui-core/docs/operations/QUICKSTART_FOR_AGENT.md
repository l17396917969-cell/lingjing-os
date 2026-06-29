# ⚡ QUICKSTART_FOR_AGENT — 给 AI 的 5 分钟起步卡

> 适用对象：Claude Code / GPT / 其他支持文件访问的 AI 开发助手。
> 目标：在 **5 分钟内**，让你在 `lingjing-ui-core` 仓库里走上正确主线，而不是自己猜规则或随便翻 examples。

---

## 1. 当前阶段的“正确问题”

在这个仓库里，你**默认应该优先回答的问题**是：

- 如何先用 `SKILL.md + data/fast_path_router.json` 判断当前需求能否走 Fast Path，
- 若命中首轮双试点，则稳定命中：
  - `ai_assistant / assistant_workspace`（稳定快链样板）
  - `presentation / presentation_product_story`（仅 `product_presentation` / `business_report` 的受控快链样板）
- 若未命中或触发升级，再进入 `scene_coverage_matrix.yml + playbook + guard + audit` 的 Deep Path，
- 最终仍保持模板、壳层、类名与审计闭环正确。

> **Phase 1 优先场景**：`b_system`、`ue5_overlay` 与首轮双试点 `ai_assistant + presentation`。
> `website` 继续兼容维护；`presentation` 仅开放 `presentation_product_story`，其余分支仍默认走 Deep Path。

---

## 2. 必读文件与推荐顺序

在输出任何 HTML / 代码前，先完成**入口必读**，再按命中结果进入 Fast Path 或 Deep Path：

### 2.1 入口必读（所有任务都要先读）

1. **`SKILL.md`**
   - 重点：`§0.0 核心执行规约`、`§0.1 按任务阅读顺序`、`§1.1 场景最小命中矩阵`、`§3.0 三级策略`、`§5.0 质量检查清单`。
2. **`data/fast_path_router.json`**
   - 重点：当前是否命中首轮双试点、允许范围、最低红线、升级触发器。
3. **调用方项目结构文件**
   - 如 `package.json`、`index.html`、路由 / 页面目录；先确认产物真正应该落在哪里。
4. **`TRUTH_SOURCES.md`**
   - 重点：哪些文件是版本、规则、模板、类名的真值源；哪些只是解释层。
5. **若未命中 Fast Path 或已触发升级**：再读 **`scene_coverage_matrix.yml`**
   - 重点：
     - `decision_matrix`（Level 1/2/3 机器规则）
     - `shell_consistency.*`
     - `scene_coverage.*`

### 2.2 按场景继续深读（不要默认全量通读）

- **`b_system`**：
  - `scene_coverage_matrix.yml`
  - `docs/operations/b-system-layout-playbook.md`
  - `docs/reference/system-template-map.md`
  - 涉及侧边栏 / 主题 / 图表 / 表格时再读 `docs/reference/b-system-composition-recipes.md`
- **`ue5_overlay`**：
  - `scene_coverage_matrix.yml`
  - `docs/operations/ue5-overlay-layout-playbook.md`
  - `docs/reference/ue5-template-map.md`
  - 再按 `layout_mode` 读取对应 `examples/ue5-overlay/*.html`
- **`ai_assistant` / `presentation`（首轮双试点）**：
  - 先读 `data/fast_path_router.json`
  - 再读 `data/task_router.json` / `data/template_router.json` 与命中的模板
  - `ai_assistant` 仅放行 `assistant_workspace`
  - `presentation` 仅放行 `presentation_product_story → product_presentation / business_report`
  - 若进入验证 / 回归 / 边界不清 / candidate 晋级判断，再补读 `scene_coverage_matrix.yml`、`docs/operations/EXTENSION_GUARD.md`
- **`website`**：
  - 默认先读 `scene_coverage_matrix.yml` 与对应模板；仅在场景混合、验证、资产归位问题时再读 guard / validation。

### 2.3 真值与索引补读

- `data/class_registry.json`
- `data/task_router.json`
- `data/template_router.json`

> 若时间有限：至少完成入口必读 1~3 步，再开始任何代码输出；若已命中双试点 Fast Path，可暂不默认通读 `scene_coverage_matrix.yml`，但一旦触发升级条件，必须补读。

---

## 3. Phase 1 标准工作流（必须遵循）

以“生成/改造一个页面”为例，你应该按照下面的**原子步骤**执行：

1. **识别场景与类型**
   - 从用户指令 / PRD 抽取：
     - 是 B 端系统后台、UE5 Overlay / 数字孪生大屏、AI-first 工作台，还是演示汇报页？
     - 若是 `presentation`，是否明确落在 `product_presentation` / `business_report` 这条受控快链内？
   - 若不确定，先在回复中给出 1–2 个候选场景与类型，请求用户澄清；不要自行假设。

2. **先判 Fast Path，再决定是否升级**
   - 读取：`SKILL.md` → `data/fast_path_router.json` → 调用方项目结构文件。
   - 若命中首轮双试点：
     - `ai_assistant`：允许 `assistant_workspace` 或 `ai_first_exception_prototype`（多页原型组）
     - `presentation`：仅允许 `presentation_product_story → product_presentation / business_report`
   - **⚡ Fast Path Stop Rule**：命中路由后，若以下 6 条全部满足，**立即停止深读，进入步骤 3 产出 PRE-GEN**，禁止继续读取 `scene_coverage_matrix.yml` / `class_registry.json` / playbook / validation：
     1. scene 已命中 2. task_id 已命中 3. frame_shell 已明确 4. style_entry 已明确 5. 落点已确认 6. 无 deep_path_triggers 触发
     - `class_registry` 类名校验**后置**到步骤 6 `skill-audit.js` 阶段。
     - 完整定义见 `data/fast_path_router.json#stop_rule_zh`。
   - 若未命中、触发升级条件、或进入验证/回归/边界不清：
     - 再读 `scene_coverage_matrix.yml`、对应场景 playbook / guard / validation。
   - **UI / UX 双包任务**：UX 产出 minimal ux_spec 后，UI 可**并行**启动框架层，不等 ux-spec-lint 全量通过。详见 `docs/operations/dual_pack_fast_path.md`。
   - `data/task_router.json` 和 `data/template_router.json` 用于**验证**你的判断，而不是推翻真值源。

3. **声明 PRE-GEN 信息（不得跳过）**

在写 HTML / JSX 前，先在回复里显式给出：

```text
[PRE-GEN]
scene       = <b_system|ue5_overlay|presentation|ai_assistant>
page_type   = <dashboard|list|detail|planning|overlay_dashboard|quality_tracking|product_presentation|business_report|assistant_workspace...>
layout_mode = <1|2|3|4|5 或 n/a>
level       = <level_1|level_2|level_3>
template    = <参考模板路径或 "none"，必须与 fast_path/router/matrix 一致>
frame_shell = <必须保留的骨架类组合>
class_check = <Fast Path 命中时：后置到 skill-audit.js 阶段；Deep Path 时：已在 data/class_registry.json 中校验所有计划输出的类名>
style_check = 本次 HTML 不含任何 <style> 块；图表若有，已规划使用 LingJingChart.init() 而非裸 echarts.init()
```

> 如果你无法填完整上面任意一项，禁止继续写 HTML，而应先补充取证步骤（多读文件 / 多问问题）。  
> `style_check` 必须为肯定句；若计划使用 `<style>` 块，必须在此说明具体原因并引用允许例外的规则条款，否则视为违规。

4. **框架层先行 + 资源落地**
   - 先输出命中场景的框架层骨架：
     - B 端：`b-layout-sidebar > b-sidebar + b-main > b-header + b-content`
     - UE5：`ue5-overlay-root > ue5-overlay-viewport > ue5-overlay-safe-area` + 对应 HUD / 面板类
     - AI：`ai-workspace + left_ai_dock(assistant-sidebar) + right_business_context`
     - Presentation：`presentation-slide + slide-title + presentation-slide-indicators`
   - 确保引用了正确的样式入口和脚本（在目标项目中可达）：
     - `components/dist/lingjing-core-b-system.css` / `lingjing-core-ue5-overlay.css` / `lingjing-core-presentation.css`
     - `scripts/lucide-umd-500.js`（图标）
     - `scripts/echarts.min.js` + `scripts/echarts-theme-lingjing.js`（如有图表）

5. **根据 Level 选择生成策略**
   - **Level 1**：高匹配模板轻调
     - 复制模板框架，仅调整文案、字段、顺序、显隐；禁止改动框架层骨架。
   - **Level 2**：组件与规则编排
     - 以 `module_shells` + canonical 组件类为基座，按 PRD 的模块组合页面；
     - 允许重排主内容区，但不得推翻 shell 与关键组件组合方式。
   - **Level 3**：规范指导下的场景扩展
     - 在保留场景框架层的前提下，说明哪些信息架构/模块是对规范的扩展。

6. **运行审计并输出摘要（硬卡点）**
   - 必须运行：
     - `node scripts/skill-audit.js <html-file> --scene <b_system|ue5_overlay|presentation|ai_assistant>`
   - **audit FAIL（exit=2）时，禁止在回复中出现任何“已完成”“已生成”“可以使用”等交付性结论；必须先修复所有 ERROR 后再重跑。**
   - **audit WARN（exit=1）时，可给出谨慎摘要，但必须原样保留 WARN；不得把 `delivery_gate: PASS` 改写成“硬交付门已全部通过”，也不得直接写成 `full` / “官方来源已确认”。**
   - 验证 / 验收任务里，不能只口头说“跑过 audit”；必须在回复里带出：
     - `audit_command`
     - `audit-report.json` 路径
     - `delivery_gate`
     - `audit_exit_code`
     - `blocking_error_checks`（若为空写 `[]`）
   - `delivery_gate` 仅表示“当前无 ERROR、可继续处理”，不等于 `delivery_scope` 已进入 `partial/full`；交付深度仍以 `audit-report.json.summary.delivery_scope` 的机器下界 + 人工范围说明为准。
   - 在回复末尾给出 3–5 行结构化摘要，至少包含：
     - `scene_id`
     - `chosen_level`
     - `template_match_score`（如未实际对比模板，可给出估计并说明依据）
     - `missing_key_modules_count`
     - `retained_frame_shell`
     - `resource_closure_ok`
   - 上述 3–5 行仅是最小提示，不替代 `scene_coverage_matrix.yml.decision_matrix.audit_contract.required_summary_fields` 的完整字段要求；运行态字段与框架 / 导航 / 交付边界字段仍需按主协议补齐。




### 3.1 React/Vite 打包场景的 WARN + 人工追溯说明

若项目使用 `React` / `Vite` 打包，且审计结果出现 `official_resource_source_unverified = WARN`，可补充一段**轻量人工追溯说明**，用于解释“资源已落地但机器无法直接确认官方来源”的情况。

- 该说明**仅用于 React/Vite 资源来源说明场景**；
- 不扩展为全局资源治理规则；
- 不新增 mandatory 字段、schema 或脚本校验；
- 不把 `WARN` 升级为阻断；
- 该说明只解释 `WARN` 的来源，不等于硬交付门已全部通过；仍不得据此写成 `full` 或“官方来源已确认”；
- 仅要求最小四项人工说明：`构建工具/时间`、`原始资源清单`、`构建后产物映射`、`当前结论措辞`；其余均为可选项。

固定结论措辞如下：

> **资源已落地，但因打包/重命名无法由机器直接确认官方来源，当前仅保留 WARN 与人工追溯说明，不宣称官方来源已自动确认。**

该说明是对现有审计结果的补充解释，不改变原有 `audit_command`、`audit-report.json`、`delivery_gate`、`audit_exit_code` 的交付要求。

### 3.2 full 判定时的人工摘要提示

若交付方准备把当前结果按 `full` 进行**人工摘要表达**，应附带统一的简短摘要模板，说明：当前 `full` 仅表示在既定交付范围内，核心页面 / 核心交互闭环达到人工确认要求。

- 该提示**只用于 full 判定场景下的摘要表达**；
- 不构成新的 `full` 判定规则；
- 不新增硬门槛、真值源、schema 或脚本校验；
- `delivery_gate = PASS` 仅表示当前无 ERROR、可继续处理，不自动等于 `delivery_scope >= partial`；
- 若 `audit_exit_code != 0` 或 `official_resource_source_valid = false`，不得把结果写成 `full`；
- 如仍存在 `WARN`，必须诚实保留，不得在摘要中改写为“已自动通过”；
- 如只能确认“资源已落地”，不得写成“官方来源已确认”；
- 如只确认核心路径可用，不得写成“所有交互都已完整闭环”。

---

## 4. 行为黑名单（只列当前阶段最关键的）



以下行为在 Phase 1 一律视为错误路径：

- **跳过真值源**
  - 未读取 `SKILL.md` / `scene_coverage_matrix.yml` 就开始写 HTML。
  - 完全不参考 `b-system-layout-playbook.md` / `ue5-overlay-layout-playbook.md` 就构建复杂布局。
- **绕过框架层**
  - 在 B 端页面中不用 `b-layout-sidebar` / `b-sidebar` / `b-main` / `b-header`，而自造 `.dashboard-container` 等类。
  - 在 UE5 页面中不用 `ue5-overlay-root` / `ue5-overlay-safe-area` / `topbar-hud`，而自造 `.overlay-root-custom`。
- **类名与样式违规**
  - 使用 `data/class_registry.json` 中不存在的类名（unknown）。
  - 使用 `type=demo_only` 的类或 `*-demo-*` 修饰类。
  - 在 HTML 中写 `<style>` 定义布局/组件样式，或使用带硬编码值的 `style="..."`（token-only 例外除外）。
- **绕过审计与资源闭环**
  - 不运行 `scripts/skill-audit.js` 就声称“已按规范完成”。
  - 引用不存在或 CDN-only 的 CSS/JS 资源，却声称“资源已闭环”。
  - 自建与官方同名但内容不同的 `lingjing-core-*.css` / `lucide-umd-500.js` / `echarts*.js`，再声称“已接入官方资源”。
  - 未接入官方图标 / 图表脚本，却声称“图标能力 / 图表能力已按技能包落地”。

---

## 5. Phase 1 特别提醒

- 在这轮里，**不要把双试点误解成“presentation 全量放开”**：
  - `presentation` 当前只开放 `presentation_product_story → product_presentation / business_report`
  - `planning_proposal`、反例模板、candidate 晋级判断仍然必须走 Deep Path
- `ai_assistant / assistant_workspace` 仍是受控稳定主链：
  - 命中 AI-first 首页时必须按独立 scene 处理，不得再降回普通 `b_system`
- 当你需要更细致的映射关系时：
  - 系统场景 → 参考 `docs/reference/system-template-map.md`
  - UE5 场景 → 参考 `docs/reference/ue5-template-map.md`
  - 双试点路由 → 先看 `data/fast_path_router.json`

只要你按上面的顺序读文件、声明 PRE-GEN 信息、遵守黑名单，并在每次生成后跑审计并写明摘要，就已经在 Phase 1 上走在了“正确主线”上。