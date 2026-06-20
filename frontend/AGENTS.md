# 灵云智前端 AI 开发指南

> 给 GitHub Copilot / Cursor / Claude Code 等 AI 工具看的 onboarding。先读完再动代码。

## 一句话

灵云智前端是航空工业 AI Native 操作系统的 web 端,React + Vite + reagraph + recharts。**视觉 token 系统强约束**,**三层产品边界严格区分**,**对话不嵌系统主流**。

## 启动

```bash
cd lingjing-os-frontend-main
npm install
npm run dev    # vite 默认 5173
```

需要后端 4 服务全起(`lingjing-os-backend-main/AGENTS.md`)否则会看到 skeleton / error 状态。

### 关键命令

- **Dev**: `npm run dev`
- **Build**: `npm run build`(运行 `tsc -b && vite build`)
- **Unit tests**: `npm run test`(Vitest)
- **Type check**: `npx tsc --noEmit`(**不要用 `tsc -b --noEmit`**,会因 tsconfig project references 报错)
- **E2E**: `npx playwright test`(先 `npx playwright install`)

### 注意

- Vitest 会捡到 `e2e/*.spec.ts` Playwright 文件报"Failed Suites",**可忽略**;`src/__tests__/` 的 21 个单测全过
- 没配 ESLint
- reagraph **锁 4.22.0**(4.23+ 需 React 19,本项目 React 18)

## 路由 / 页面架构

| 路径 | 组件 | 职责 |
|---|---|---|
| `/` | `HomePageV2.tsx` | **首页**:决策卡 + 意图区 + 时间轴 + 智能结论卡 |
| `/workbench/material-shortage` | `MaterialShortageWorkbenchPage` | **缺料工作面**:决策卡下钻处置(三列) |
| `/cosmos` | `CosmosPage` | **本体图谱页**:全谱可视化 + 风险档筛选 + 节点详情抽屉 |
| `/intent/answer` | `IntentAnswerPage` | **LLM 兜底答问页(深度分析模式)**:对话流 + 思考过程 + 富块 + 图谱抽屉 |
| `/intent/impact` `/intent/graph` `/intent/history` `/intent/shortage-snapshot` | 4 个意图规则承接页 | 用户主动深问的精致呈现 |

**vite proxy 配置(vite.config.ts)**:
- `/api`, `/ontology` → 8082 (ontology/api.py)
- `/orchestrator` → 8083
- `/agents` → 8084

## 三层产品边界

| 层 | 触发方 | 承接形态 |
|---|---|---|
| **决策卡** | 系统主动推 | DecisionCards.tsx + 工作面 |
| **规则承接** | 用户主动 | 5 类专项页(impact/graph/history/snapshot/answer) |
| **LLM 兜底** | 用户主动长尾 | IntentAnswerPage + 富块 + 思考过程 + 图谱抽屉 |

**反模式**:
- ❌ 加"问 AI"独立入口页(AI Native 不做独立查询入口)
- ❌ 把规则承接页(shortage-snapshot 等)塞进 LLM 兜底页(破坏规则承接的业务确定性)
- ❌ 决策卡里插对话框(决策是单次拍板,不要切到对话语义)

## 视觉 token 系统(强约束)

**所有颜色必须走 var() token,不准硬编码。** 主 token 体系定义在 lingjing-ui-core,核心如下:

### 主品牌色 / 语义色

```css
--theme-primary: #0066CC;        /* 蓝, 主交互 */
--theme-secondary: #0099AA;      /* 青, 次主 */
--theme-accent: #00A383;         /* 绿, 强调 */
--success-base: #00A383;         /* 成功 */
--warning-base: #D97706;         /* 警告 / 黄琥珀 */
--error-base / --danger-base: #DC2626;  /* 错误 / 红 */
--info-base: #4338CA;            /* 信息 / 靛 */
```

### 文字 / 背景 / 边框

```css
--theme-text-primary: #0F172A;
--theme-text-secondary: #475569;
--bg-card: rgba(255,255,255,0.9);
--theme-border-base: rgba(28,102,196,0.4);
```

### 图表 6 色调色板(B 端可视化)

```ts
const CHART_COLORS = [
  'var(--theme-primary, #0066CC)',
  'var(--color-signal-green, #00A383)',
  'var(--color-warning-amber, #D97706)',
  'var(--color-pulse-cyan, #0099AA)',
  'var(--color-info-indigo, #4338CA)',
  'var(--color-error-red, #DC2626)',
];
```

超 6 series 合并"其他"。

**反模式**:
- ❌ `bg-white text-slate-700 border-blue-100`(Tailwind 硬编码)
- ❌ `style={{ background: '#0066CC' }}`(硬编码十六进制)
- ❌ `color: #ef4444`(直接 hex)
- ✅ `style={{ background: 'var(--theme-primary)' }}` 或 `className="pj-xxx"` 走 css var()

## 关键反模式 / 已踩过的坑

### 1. AppShell 早 return 必读
topbar 不见 / 页面脱壳类 bug **必须先读 AppShell 完整路径**。AppShell 有早 return 分支,CSS 改之前先看是不是被早 return 跳过去了。

### 2. CSS overflow auto + 负 margin 触发横向滚动条
弱入口 hover 走变色不改盒模型。

### 3. RichBlock 富块设计原则
- **后端硬编码 if-else 决定一个工具产什么富块**(LLM 不可控生成图表 spec)
- **没数据零渲染**(不出空表格 / 空进度条)
- 5 类: table / chart / progress / cards / action_buttons

### 4. 决策卡 5 段骨架
不要加第 6 段。每段字数硬规则:
1. 时间锚 (≤8 字)
2. 优先级 banner
3. summary 一句话 (≤15 字)
4. 上下文段 (2 项 ≤25 字)
5. AI 建议 + 行动按钮

### 5. 时间轴文案规范
- agentLabel 用 "你" 不用 "我"
- trigger 系统起加 "因:" 用户起加 "你交办:"

### 6. 不写 "AI" 用 "系统"
工业用户语境不接受炒作词。"系统建议" / "系统结论" / "系统正在为你查证业务数据"。

### 7. 状态降级不出假数据
API 失败 / 未启动时显示 skeleton / error,**不出 MOCK_ITEMS 假数据**(客户打开看到"采购助手生成草稿 28 张"是真事故)。

### 8. open-question chip 随机抽
"开放问答" chip 用 sentinel `__OPEN_QA__:role` 占位,onQueryChange 拦截识别后 `pickOpenQuery(role)` 当场随机抽。**不要在 useMemo 里 Math.random()**(依赖变化时跳)。

### 9. 大文件改写用 Edit 不用 Write
200+ 行 / 改动 100+ 行禁止 Write 整体替换(13000 字符限制会静默截断)。必须分段 Edit。

## 真值源 / 数据 hook

前端不直接管真值源,从后端接口拉。但要知道:
- mock_data 是后端单一真相源
- cosmos 全谱通过 `/ontology/cosmos?role=admin` 拉
- 决策卡通过 `/api/v1/home/decision-items?role=xxx` 拉
- 意图答问通过 `/api/v1/intent/answer` POST

**两个 ontology hook 区别**(避免错用):
- `useOntologyGraph` (`/ontology/graph`) + `useOntologySchema` (`/ontology/schema`): **本体管理页 `/graph` 专用**,两接口都从后端唯一 schema 真值源 `_schema.json` 派生(graph 给图谱视图的类型蓝图 8 节点,schema 给表格视图的类型定义)。**渲染 Schema 层(类型定义),不是 Instance 实例。** 接口失败显式报错,**不准 fallback 假数据**(已删除历史 MOCK_SCHEMA/MOCK_GRAPH_DATA)
- `useCosmos` (`/ontology/cosmos`): **业务全景图谱用**,渲染 Instance + Derived(节点带 risk_tier / status_stock / available_actions),按角色裁剪

业务实例页用 `useCosmos`;本体管理页(看 schema 类型定义)用 `useOntologyGraph`/`useOntologySchema`。两者数据层不同(Schema vs Instance),见根 `CLAUDE.md` 三层数据架构。

## 主题切换

支持 light / dark / auto 三态。CSS 必须用 `var()` 不能硬编码,否则深色主题会爆。
深色主题 hook: 看 `[data-theme="dark"]` 选择器是否覆盖了你写的样式。

## 老前端 lingjing-frontend-old/

之前的版本,**仅供参考**(查 RichBlock 等老组件实现可借鉴)。**不要在 lingjing-frontend-old 写新代码**。新功能写在 `lingjing-os-frontend-main/`。

## 反模式速查清单

| 不要 | 应该 |
|---|---|
| `bg-blue-500 text-white` Tailwind 硬色 | `className="pj-xxx"` 走 var() token |
| `style={{ color: '#0066CC' }}` | `style={{ color: 'var(--theme-primary)' }}` |
| MOCK_ITEMS 数组当 fallback | skeleton / error 状态 |
| 在 IntentAnswerPage 里加新查询 chip | 加到 `HomePageV2.buildSuggestions` 里 |
| `Math.random()` 在 useMemo 里 | sentinel + click 时拦截 |
| 在意图区加"AI 助手"独立入口 | AI 主动出现在决策卡 / 意图答问页 |
| 决策卡塞对话框 | 决策卡按 5 段骨架,深问跳到意图答问页 |
| 在 lingjing-frontend-old 写新代码 | 写在 lingjing-os-frontend-main |
