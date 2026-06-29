# CLAUDE.md

> 本文件是 Claude Code 进入本项目时的首要读取文件。  
> **最后更新**: 2026-06-24  
> 每次 session 的第一件事：读完本文件 → 读上次每日进度文档。  
> 每次 session 的最后一件事：写每日进度文档 → 如有新踩坑则更新本文件的铁律列表。

---

## 一、真值源声明（发生冲突时的裁判优先级）

| 优先级 | 文件 | 说明 |
|-------|------|------|
| 1 | `SKILL.md` §0.0 核心执行规约 | 所有场景通用的执行协议 |
| 2 | `scene_coverage_matrix.yml` | 各场景的机器判定矩阵 |
| 3 | `components/src/styles/01-foundation/variables.css` | **唯一 token 真值源** |
| 4 | 场景 playbook + template map | 特定场景的展开解释 |
| 5 | `examples/` | 参考文件，不是模板答案 |

**规则**：
- SKILL.md + scene_coverage_matrix.yml 冲突时 → 以 SKILL.md 为准
- **严禁在 variables.css 之外另造任何 token 体系**（包括 --dv-* 或任何自创前缀）
- examples/ 是参考物，不是默认答案。不建 template_grade 分级标签

---

## 二、铁律（每踩一次坑加一条，每日 session 必读）

### 令牌与样式

1. **禁止另造 token 体系**。唯一 token 来源 = `variables.css`。深色主题通过 `data-theme="dark"` 激活。  
   > ⚠️ `--dv-*` 是 data-viz-screen.css 内置的场景专属 CSS 变量（已构建进 dist），不是另造的全局 token 体系。Claude 在 HTML 中可以引用 `var(--dv-*)`，但严禁在 `<style>` 中重新定义或创建新的 `--dv-xxx`。
2. **禁止在 HTML 中硬编码颜色/间距/字号**。内联 style 必须全部引用 CSS 变量。
3. **CSS 文件只能通过构建链产出**。手工写的源文件在 `components/src/styles/`，构建后产物在 `components/dist/`。不要直接改 dist。

### 文件与版本

4. **读多版本目录前先 git log 比时间线**。磁盘上可能存在同名项目的多个版本，必须用 git 历史确认哪个是当前版本。
5. **外部参考项目路径**：
   - FOC 正版（React + git 历史 + 后端接入）: `E:/work2026/民机试飞FOC/foc-system/`
   - FOC 旧版（Vue + 单 commit，禁止参照）: `E:/work2026/民机试飞FOC/FOC/screen/`

### 组件与资源

6. **60 个 apng 图标是指标卡大图标**（参考 FOC .screen-metrics__item 的 80×80 底座 + 32×32 图标），不是卡片标题栏的小装饰图标。
7. **切图资源从 FOC 正版目录复制**，不从旧版复制。
8. **类名遵循 skill 内部规律**（场景缩写当前缀，如 dv-*），不对齐外部项目的裸命名（如 FOC 的 screen-*）。

### 工作方式

9. **注释写给下一个 Claude session**。解释"为什么这样做"和"踩过什么坑"，不写检讨、不写"本次修复了xxx"。
10. **改 CSS 滚动/定位/裁切/动效前，先在浏览器验证**。不要凭"编译进 dist"就报完成。
11. **改完文件必须跑 audit**：`node scripts/skill-audit.js <html文件> --scene <场景id>`，ERROR 必须清零。

### 架构纪律

12. **data_viz_screen 永久禁止引入以下规则**：template-map、page_type_boundaries、section_rhythm_contract、required_dom_chains、layout_mode。
13. **所有场景的约束不得超过框架层**。内容区内组件的排列组合不设规则限制。
14. **不建 anti_pattern / disallowed / limited 等标签体系**。不适合的模板直接删除或移到 archive/，不给 Claude 留"错误答案"。
15. **examples/ 下的 .html 是"成品参考"，不是生成起点**。Claude 不复制、不克隆、不基于它们改写。生成时从框架壳 + 组件池独立组装，不从任何 .html 文件出发。参考页只在需要确认组件视觉效果（拐角、描边等）时查阅。

16. **面向弱模型：不能有隐式步骤和概念 recipe**。
      > 起因：2026-06-24 Trae 调 data_viz 生成供应商大屏，资产没复制（SKILL.md 把 cp 写成"约定"）、地图脚本没引入（写成"配方"），导致 CSS 404 + 地图空白。
      > 规则：SKILL 里每一个"必须做"的动作，要么是**可复制的命令**（cp/mkdir），要么是**可粘贴的代码**（script 标签/init 片段）。
      > 反面：SKILL.md 给骨架 + 命令，**不给示例数据 + 具体业务值**。假坐标、裸 hex、mock 数据行属于 examples/ 和 recipes.md。规约里塞示例数据 = 弱模型连假数据一起抄，且抄进 audit 查不到的坏样板（如 script 内的硬编码颜色）。
      > 反面 2：弱模型会自作主张在 HTML 里加 `<style>` 覆写 `:root` 变量——即使 CSS dist 已内置正确路径。必须在 SKILL.md 显式禁止。两次验证（供应商画像 + 航空物流监控）均复现此 bug。
17. **CSS url() 只能用相对路径（相对 CSS 文件位置），不能用根相对路径（`/assets/...`）**。
      > 根相对路径在 HTTP server 下正确，但 `file:///` 协议解析到磁盘根目录 `C:\` 导致 404。
      > 正确做法：CSS 位于 `assets/lingjing/lingjing-core-data-viz.css`，切图位于 `assets/lingjing/data-viz/*.png` → `url('data-viz/top-bar.png')`。
      > 任何路径/协议相关改动必须 HTTP server + file:// 双通道验证。
18. **加载本地 JSON 禁止用 `fetch()`**。`file:///` 协议下浏览器 CORS 拦截 fetch/XHR。
      > 正确做法：GeoJSON 包装为 JS 文件 `<script src="...geojson.js">` 挂载到 `window` 全局变量。
19. **大屏每个图表初始化各自包 try-catch**。一个图表崩（如弱模型写了非法 echarts option）不应拖死全屏。
      > gauge 上 `markLine: { yAxis }` 在 gauge（无笛卡尔坐标系）上抛 `getAxis of undefined`，一次崩连崩后续所有图表。
      > 铁律：`try { var c = LingJingChart.init(...); c.setOption({...}); } catch(e) { console.error(...); }` 写进 §七 配方模板。
20. **交付物禁止 `Math.random()`**。mock 数据写死常量，避免每次刷新跳数。

---

## 三、工作流约定

### 每次 session 启动（Claude 自主执行）

```
① 读本文件（CLAUDE.md）
② 读每日进度：目录在 C:\Users\houyn\Desktop\UI规范skill迭代\06-每日进度\
   取日期最新的 .md 文件
③ 在回复中概述：上次做到了哪里、本次计划做什么
④ 如果计划涉及新增模板/规则/分类 → 先过 §六 自检清单，并在回复中声明自检结果
⑤ 等待用户确认后动手
```

### 每次 session 收工（Claude 自主执行）

```
① 写当日进度文档到 C:\Users\houyn\Desktop\UI规范skill迭代\06-每日进度\
   - 文件名格式: YYYY-MM-DD_主题简述.md
   - 内容: 当日成果 + 踩坑复盘 + 待办
② 如果今天踩了新的"规则级"坑 → 更新本文件的 §二 铁律列表
③ 如果今天有架构级讨论 → 更新本文件的 §四 架构背景
④ 本地 git 快照:
   git add -A && git commit -m "YYYY-MM-DD: 主题简述"
   仅本地 commit，不经确认不 push 远程
   
   版本号规则:
   - 新增场景/组件/模板不改造已有的 → 小版本 +1（3.2→3.3）
   - 改造已有场景行为 → 小版本 +1（3.3→3.4）
   - 多场景同时架构级改动 → 大版本 +1（3.x→4.0）
   - 版本号只改 SKILL.md frontmatter metadata.version 一处
   - 本次 session 如有版本号变动，commit message 注明版本号
```

### 代码修改前后

```
改前: 说明要改哪个文件、为什么改、预期效果
改中: 大步骤完成时给一句进度
改后: 
  ① 跑 audit，确认 PASS
  ② 汇总改动清单（哪些文件改了、audit 结果、版本号是否变动）
  ③ 列出你已验证的事项（如：浏览器验证了XX、audit PASS）
  ④ 列出你没验证的事项（如：未在浏览器验证、未跑全量回归）
  ⑤ 明确说："以上改动已完成，请验证后确认。"
  ⑥ 未获确认前不继续下一步
```

### 审查模式（当收到 Hermes 的方案/计划文档时）

> 触发条件：收到的是 markdown 方案文档（文件名含 "plan" 或 "方案"），不是 PRD/需求。

进入审查模式后，你的角色是**评审员，不是执行者**：

```
① 逐条对方案做出判断：同意 / 不同意 / 需补充
② "不同意"必须附理由和替代建议
③ 列出显式放行条件（不是模糊的"通过"，是"满足 X 后可执行"）
④ 列出方案遗漏的风险点
⑤ 给出最终裁定：✅ 可执行 / ⚠️ 修改后执行 / ❌ 回滚重做
⑥ 审查期间不改代码、不改 SKILL.md、不改 CLAUDE.md
```

**你跟 Hermes 的分工**：

| 角色 | 职责 | 禁止 |
|------|------|------|
| Hermes | 写方案、写任务书、执行、git commit | 跳过审查直接改代码 |
| Claude（你） | 审方案、审任务书、执行代码落地 | 篡改架构文档、审查期间改代码 |
| 用户 | 裁决分歧、确认方案、发起审查 | — |

---

## 四、架构背景（从方案讨论中沉淀的共识）

### 约束分层模型

```
🔒 强约束(审计必检):
  ① Token 体系 — 全部来自 variables.css
  ② 框架壳 — 每个场景的最外层骨架
  ③ 组件结构 — 每个组件自身结构固定，但排列自由

💡 参考值(默认推荐，不强制):
  屏边距、卡片间距、字号梯度 — 可微调到已有 token 级别

🚫 永久不收的维度:
  ① 内部布局(几栏、怎么排)
  ② 页面类型分类
  ③ DOM 嵌套链(不存在 required_dom_chains)
  ④ 模板对标(不存在 template-map/模板分级)
  ⑤ 布局模式编号(不存在 layout_mode 1/2/3/4/5)
```

### data_viz_screen 设计哲学

- **组件驱动，不是模板驱动**。Claude 收到需求后选组件→组合→产出，不查 template-map。
- **一句话触发**："基于灵境规范，实现一个飞行态势大屏" → 不需要补充 router/level/layout_mode 等指令。
- **图标通过语义映射自动匹配**：icon-semantic-map.json，匹配指标卡标签文字 → 图标文件名。
- **资产落地约定**：复制到调用方项目 `assets/lingjing/data-viz/`，路径一致不因项目变化。

### data_viz_screen 生成路径（Claude 每次生成时严格遵循）

```
收到需求（如"实现一个飞行态势大屏"）
  │
  ├─ ① 确认场景 → data_viz_screen（触发词：大屏/驾驶舱/态势/监控）
  │
  ├─ ② 读 scenes/data-viz/SKILL.md
  │     获取：框架壳 dv-screen-root
  │          组件池 dv-topbar / dv-card / dv-metric / dv-panel / ...
  │          Token 引用规则（全部来自 variables.css dark token）
  │          布局配方（参考，不强制）
  │
  ├─ ③ 分析需求 → 拆出功能模块清单
  │     "飞行态势"可能含：KPI指标、地图、趋势图、告警列表、跑道占用...
  │
  ├─ ④ 从组件池直接组装
  │     dv-screen-root > dv-topbar + (dv-panel×N + dv-card×M)
  │     图标从 icon-semantic-map 按指标标签自动匹配
  │     图表用 LingJingChart.init(el, 'data_viz')
  │     全部颜色/间距引用 variables.css 的 dark token
  │     ⚠️ 不从 scenes/data-viz/examples/ 下的任何 .html 出发
  │
  ├─ ⑤ （可选）看一眼 scenes/data-viz/examples/ 看组件视觉效果
  │     确认 dv-card 拐角效果、描边粗细、间距感受
  │     ⚠️ 不看结构、不复制排列、不克隆内容
  │
  └─ ⑥ 跑 audit
       不检查：布局 / 页面类型 / DOM链 / 模板对齐
       只检查：类名合规 / Token引用 / 框架壳存在 / 资源可达
```

### 当前 scene 状态

| 场景 | 状态 | 架构 |
|------|------|------|
| `b_system` | 稳定但僵硬 | 模板驱动（不改动，待后续改造） |
| `ue5_overlay` | 待改造 | 半模板驱动（下次改造：删 layout_mode，改模块选配） |
| `ai_assistant` | 受控稳定 | 框架约束 |
| `website` | 兼容维护 | 不改 |
| `presentation` | 兼容维护 | 不改 |
| `data_viz_screen` | **正在新建** | 组件驱动+轻约束（当前主线任务） |

---

## 五、项目结构速览

```
lingjing-ui-core/
├── SKILL.md                       ← 当前版本主执行协议
├── scene_coverage_matrix.yml      ← 场景/Level 机器真值源
├── README.md / TRUTH_SOURCES.md
├── data/                          ← JSON 真值与索引（fast_path_router / class_registry / task_router）
├── components/
│   ├── src/styles/                ← CSS 源文件（手工编写）
│   │   ├── 01-foundation/variables.css   ← ★ 唯一 token 真值源
│   │   ├── 02-components/         ← 组件样式
│   │   └── 03-layouts/scenes/     ← 场景样式
│   └── dist/                      ← CSS 构建产物（不手工修改）
├── scenes/                         ← 场景独立目录（逐步迁移中）
│   └── data-viz/                   ← data_viz 场景（已独立）
│       ├── SKILL.md                ← data_viz 场景主文档
│       ├── spec.md                 ← 执行规格
│       ├── design-rationale.md     ← 设计背景
│       ├── assets/                 ← 图标/切图/GeoJSON
│       ├── examples/               ← 参考页
│       └── css/                    ← 场景样式源文件
├── examples/                      ← 未迁场景的参考文件
├── assets/                        ← 未迁场景的品牌资源
├── scripts/                       ← audit 脚本 + 浏览器运行时依赖
├── docs/                          ← playbook / template map / validation
├── CLAUDE.md                      ← ★ 本文件
└── ue5-overlay-reform-plan.md     ← UE5 改造方案

## 所有路径已更新为绝对路径，不再使用相对路径（避免 Claude 找不到文件）

每日进度目录：C:\Users\houyn\Desktop\UI规范skill迭代\06-每日进度\
FOC 正版项目：E:\work2026\民机试飞FOC\foc-system\
本仓库根目录：C:\Users\houyn\Desktop\UI规范skill迭代\lingjing-ui-core\
```

---

## 六、扩展纪律（每次加新东西前必须自检）

> 防止 data_viz 走上 b_system 老路的护栏。
> Claude 在提议新增任何模板/规则/分类/路由前，必须逐条过。

### 6.1 新增模板时

```
问自己:
  ① 新模板展示了"组件的新组合方式"，
     还是在定义"一种新的合法页面类型"？
     → 前者放 examples/，不加标签
     → 后者 STOP，不建 page_type

  ② 新模板与已有模板是否有独立人格（内容不同，不只是排列不同）？
     → 如果只是换排列但内容一样 → 不建

  ③ 新模板是否会被写入 fast_path_router？
     → 绝不。router 只到 scene，不到具体模板
```

### 6.2 想加规则时

```
问自己:
  ① 这条规则属于哪个维度？
     Token层 → 可以加
     组件层 → 可以加（如 dv-card 最小 280×200）
     框架壳层 → 可以加
     布局层 → STOP。永不在此维度加规则

  ② 这条规则如果将来需要收紧，会影响已有实现吗？
     → 会影响 → 可能在"不能收"的维度，谨慎

  ③ 能不能通过 Token 或组件补丁解决？
     → 优先，不动规则层
```

### 6.3 想加页面分类时

```
STOP。data_viz_screen 不设 page_type_boundaries。
不存在 dashboard/cockpit/monitor/overview 等分类。
```

### 6.4 发现"模板不够用"时

```
正确: 从组件池选配不同组合
错误: 建新模板 → 加 page_type → 加 router → 加 boundary
```

### 6.5 "某组件放在某布局不好看"时

```
正确: 给组件加自身约束或修饰符（如 dv-card--wide）
错误: 禁止 dv-card 放在某个 panel 里
```
