# 灵云智 mono repo · 标准产品

> 当前阶段：**产品规划 V1 已定稿（06-30）**。旧环节一~四全部收口。新路线图按阶段 0→1→2→3→4 推进。
> 总纲：**`docs/产品规划_标准产品路线图.md`** ← 每次进项目第一份要读的文档。
> 蓝图：**`docs/架构蓝图_V4.html`** ← 产品边界视角（能力层→适配层→部署层）。
> 旧总任务书（环节一~四）已归档：`docs/总任务书_灵云智从原型到终态.md`。

## Claude 启动流程（每次进项目第一步）

```
① 读本文件（CLAUDE.md）
② 读总纲（docs/产品规划_标准产品路线图.md）—— 确认当前阶段 + 能力全景
③ 读协作约束（docs/协作协议_v1.md）—— 三方分工 + 四道闸 + 分档铁律 + 停点节奏。
    每轮任务在相同约束下执行，靠的是这份文档，不靠某个人记得。
④ 读当前阶段的任务书—— 按任务书里的引用去找规格文档
⑤ 执行。TDD 走分档铁律（后端硬 / 前端降级 / 复用测缝），见协作协议 §二·补。
```

## 项目 Skills（`.claude/skills/`）

以下 skill 按触发词加载。写 Spec 前必须过 grill-me，中断时用 handoff，提交时用 git-commit。

| 说 | skill | 干什么 |
|----|-------|--------|
| "grill me" / "自我推敲" | grill-me | 出 Spec 前自审根因。每条结论必须 grep 代码/文档。CSS token 先查 `lingjing-core/index.css`。 |
| "handoff" / "交接" | handoff | 中断时压缩当前进度，新对话接续。不重复 Spec/commit 已有内容，只写引用路径。 |
| "commit" / "提交" | git-commit | 分析 diff 生成 Conventional Commits 中文 message + 提交。不 push、不 force。 |
| "写Spec" / "出任务书" | lingjing-spec-writer | 产出规划段+执行段合一的 Spec。流程含必做的 grill-me 自审步。 |
| "沉淀今日进度" / "写进度文档" | daily-progress | 三段式进度文档（产出/用户可感知变化/待办）。固定格式，60 行以内。 |
| "后台页面" / "列表页" / "灵境规范" | b-system | 灵境 B 端 UI 规范。框架壳、组件、类名注册、审计。 |
| "基于灵境UI规范" / "大屏" / "数据可视化" | lingjing-ui-core | 灵境全场景 UI skill（v3.3.1）。场景识别→组件选配→审计。含 data_viz 大屏、ue5_overlay 浮层、b-system 后台等六场景。 |

## 项目是什么

灵云智是航空工业 AI Native 操作系统的产品形态。三层产品边界:
- 决策卡（系统主动推）
- 规则承接（用户主动高频）
- LLM 兜底（用户主动长尾）

## 三层数据架构

> 与三层产品边界是不同维度，别混。（踩过坑：把 schema 和 instance 当一回事）

| 层 | 是什么 | 落在哪 | 谁能写 |
|---|---|---|---|
| **Schema** | ObjectType/LinkType/属性/ActionType的**类型定义**（32 ObjectType + 41 LinkType + 7 ActionType，v2.0） | `backend/mock_data/_schema.json`（唯一真值源） | `/graph` 本体管理页直写 |
| **Instance** | 具体物料/供应商/工单等**实例数据** | `backend/mock_data/objects/*.json` + `links/*.json` | **只读铁律**：运行时写 overlay，不写基线 |
| **Derived** | 实例+规则**实时算出**的态 | 不落盘，`ontology/derived/` 现算 | 不写 |

**Schema 层可以写、Instance 层不能写、Derived 层不用写。** 别再把"零写"套到 Schema 层。

## 子项目分工

| 子目录 | 指南 |
|---|---|
| `backend/` | `backend/AGENTS.md` |
| `frontend/` | `frontend/AGENTS.md` |

## 启动与端口

| 脚本 | 什么时候用 |
|---|---|
| `start-dev.cmd` | **日常开发**（默认） |
| `start.cmd` | 部署/演示 |

| 端口 | 服务 |
|---|---|
| 8082 | ontology |
| 8083 | orchestrator |
| 5173 | 前端 vite |

探测端口用 `netstat -ano | findstr ":808"`，**不要用 curl**（Windows 代理会拦）。

## 核心原则

1. **三层产品边界不混**：决策卡不加对话框，规则承接不塞 LLM 兜底
2. **真值源显式切换**：`DATA_SOURCE` 开关决定走 mock 还是真系统，不隐式回退
3. **视觉 token 强约束**：所有颜色走 `var()`，禁止硬编码
4. **工业语境用"系统"不用"AI"**
5. **不同决策卡不套同一承接页**：每种卡有自己的业务心智——缺料看物料清单、权限看人员状态、预测看时间线、替代件看对比。**建新工作面时先定义该场景的心智，再定交互，不复制已有页面布局。**
6. **TDD 铁律**：`NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST`。代码先于测试落地 → 删除重来。详见产品规划 §四。
7. **页面驱动，零代码上线**：新业务场景通过用户在页面中操作而诞生——选对象→配规则→搭流程→发布。开发者不出现在"加场景"这个环节。代码负责提供页面和引擎，场景由用户造出来。**不是写配置的 demo，是运营出来的产品。**

## 反模式速查

| 不要 | 应该 |
|---|---|
| 绕过 `_ensure_proposal` 给 proposal 加字段 | 加白名单透传一行 |
| 前端硬编码颜色 | `var()` token |
| 加规则不按 5 段骨架 | 严格 5 段（时间锚/banner/summary/上下文/行动） |
| 直接写 mock_data JSON | 走 overlay 派生态 |
| `python -m ontology.api` 启 8082 | `python ontology/api.py` |
| 用 curl 探测端口（Windows） | netstat |
| **新工作面复制已有页面布局** | **先定义该场景的业务心智，再定交互（缺料≠权限≠预测≠替代件）** |
| **加新决策卡场景手接 `api.py` elif/排除链** | **`backend/ontology/card_scenarios.py` 追加一条 `CardScenario`**（见下「描述符注册表」） |\n| **新决策卡场景写 Python event_factory** | **填写 `event_templates.json` + `disposition_meta.json` 即可，render_event 通用解释器生成事件**。只有需要条件分支/扇出/内联构建器的场景才保留 Python factory |
| **新引擎流程在 `proposal_action.py` 写 `if cat_now ==`** | **`category_meta.py` 加一行含 `workflow_id` 的条目 + `flows/<id>.json`。引擎调用是通用的 `eng.run(workflow_id, {"proposal_id": pid, **_ctx})`** |
| 加角色改多处文件 | `backend/role_registry.py` 是唯一真值源；`_APP_TO_AGENT`/`_AGENT_ROLES` 由注册表自动派生，加角色 = 改 `role_registry.py` 一个文件 |

## 决策卡描述符注册表（card_scenarios.py）+ 声明化模板

> 06-26 环节三验收沉淀。新增"走 `_build_decision_items` 渲染路径"的业务场景，**只在
> `backend/ontology/card_scenarios.py` 的 `CARD_SCENARIOS` 追加一条 `CardScenario`**，消费函数零改动。
>
> **P1-P3 声明化（2026-07-06）**：5 个 event_factory 已迁至 `event_templates.json` + 通用解释器
> `backend/event_renderer.py.render_event()`。加新场景 = 填写 JSON 模板（标题/摘要/阈值/数据字段），无需写 Python。
> 仅条件分支/扇出/内联构建器保留 Python factory。模板 key 对齐 `scn.key`（非 `proposal_category`）。

一条描述符声明九件套，消费侧全部"查表 + 兜底"：

| 字段 | 喂给哪个消费点 |
|---|---|
| `summary` / `urgency` / `primary_action` / `impact_meta` | `_build_decision_items` / `_build_urgency` / `_build_primary_action` |
| `meta_chips` / `deep_query` / `detail_route` | 前端渲染承接（chips / 深度分析问句 / 详情路由），后端算好下发 |
| `event_factory` | `_build_scenario_events` 从 proposal context 派生事件（替代旧 `_build_X_events`） |
| `receipt` | `_merge_orchestrator_receipts` 时间轴回执文案（action/trigger/stage/evidence） |

- 匹配：默认按 `event_prefix` 前缀；需结合 data 标识用 `matcher`；回执按 `scenario_by_category(category)`。
- **守卫**：`receipt` / `event_factory` 为 `None` 的场景（如 po_expedite 回执走采购默认线）**不被接管**，
  消费点走原兜底——改描述符时务必保留 `is not None` 守卫，否则 byte 漂移。
- 不纳入：采购默认线（EVT-MISS/WARN/URG/WO 走 else）、工艺员独立管道（substitution / process_revision
  走 `_build_engineer_decision_items`）。
- 改任一字段后跑 byte-identical 门控（curl decision-items×7 角色 + agent-timeline 回执，逐字段 diff 零差异）。

## 踩坑根因与对策（6 月复盘）

> 不是"别做什么"，是"为什么这些坑反复出现"。

### 根因 1：判断"做完了"的标准是"代码写了"而非"端到端跑通"

踩过：schema 层三套对不上、approve 没持久化、overlay 写了没人读、进度说记了没落盘、工作面路由改了页面不存在、vitest 闸空跑。六次，同一个模式。

**对策**：
- `cd backend && pytest` 红灯 = 没做完
- `harness/verify.cmd` 五道闸全绿 = 算做完
- 任务书验收标准写"浏览器实走"而不是"代码已提交"

### 根因 2：信息源漂移——文件搬了、函数改名了、目录变了，指引没跟

踩过：双仓两套 CLAUDE.md、单仓化丢中文文件、CRLF/LF 行尾、记忆指向 15 天前旧指引、真函数叫 `_ensure_proposal` 文档写 `_normalize_proposal`、docs 散落三处。

**对策**：
- docs/ 统一根目录，不再散落
- 任务书引用文件用完整路径（`docs/specs/xxx`）
- 函数名以代码为准，文档里写错了当场改
- 新建 .cmd 必转 CRLF

### 根因 3：先下结论后验证——说"已统一""已有""已做"之前没查

踩过：说 schema 已统一实际三套对不上、说飞轮 L3 完全没做实际已有 overlay、预测卡基于假数据被证伪。

**对策**：
- conftest 从 _schema.json 派生字段，不读 mock 实例（代码级防假设）
- 任务书每阶段"先出对照表再动代码"（流程级防假设）
- "数据已有必先核实"（纪律级防假设）

## 文档规范

### 两种文档，不同用途

| | 规格文档 | 任务书 |
|---|---|---|
| 是什么 | 业务领域真相（对象/关系/接口/源表） | 一次任务的执行计划 |
| 何时写 | 引入新业务领域时写一次，长期留存 | 每次任务写，做完归档 |
| 源头 | 业务方/PM | Claude/Hermes |

### 判据

- **新业务场景** → 先规格文档，再任务书引用它
- **内部工程** → 单份任务书，引用已有规格
- ❌ 没外部契约硬写"建模文档" → 形式主义
- ❌ 每个任务套两份 → 烧 context

### 存放

```
docs/
├── specs/              ← 规格文档（事件N 本体建模/技术设计）
├── 任务书/             ← 活跃任务书
│   └── archive/        ← 已完成任务书
├── 分析/               ← 架构分析、讨论纪要
├── 每日进度/
├── PRD_详细设计.md
├── 总任务书_灵云智从原型到终态.md
└── 协作指南_用户画像.md
```

`lingjing-os/` 根目录不放 .md（CLAUDE.md/AGENTS.md/README.md 除外）。

## 关键文档

- `docs/产品规划_标准产品路线图.md` — **总纲**。四方定位 + 能力全景 + 路线图 + 工程化标准
- `docs/架构蓝图_V4.html` — 产品边界视角架构蓝图
- `docs/架构蓝图.html` — 旧版蓝图 V3（归档）
- `docs/PRD_详细设计.md` — 旧版产品详细设计（归档）
- `docs/总任务书_灵云智从原型到终态.md` — 旧版总任务书 环节一~四（归档）
- `docs/协作指南_用户画像.md` — 如何与用户配合
- `docs/协作协议_v1.md` — **协作 + 评审 + 工程约束机制的唯一权威家**。三方分工 / 四道闸 / 分档铁律 / 停点节奏 / 机制采纳纪律。机制不进这里就不算采纳。
- `docs/分析/` — 四方分析 + 产品评审
- `docs/任务书/` — 活跃任务书
- `backend/AGENTS.md` — 后端指南
- `frontend/AGENTS.md` — 前端指南
- `docs/specs/外部输入/苗壮本体_对齐表_2026-06-30.md` — 苗壮 35→32 本体对齐表（概念收/绑定丢）
- `docs/specs/外部输入/苗壮本体_解析提取_2026-06-30.json` — 苗壮 35 ObjectType 完整结构化 dump（只读参考）
