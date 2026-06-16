# 灵云智前端 (lingjing-os-frontend)

> 航空工业 AI Native 操作系统的 web 端,React + Vite + reagraph + recharts。

## 给 AI 工具的入口

**任何 AI 工具(Cursor/Claude Code/GitHub Copilot/通义灵码)请先读 [`AGENTS.md`](./AGENTS.md)**。
项目有视觉 token 强约束 + 三层产品边界,不读 AGENTS.md 改出来的 UI 一定不对。

## 启动

```bash
npm install
npm run dev   # vite 默认 5173
```

需要后端 4 服务全起(`lingjing-os-backend` 的 README.md / AGENTS.md),否则会看到 skeleton / error 状态。

## 路由 / 页面

| 路径 | 职责 |
|---|---|
| `/` | 首页(决策卡 + 意图区 + 时间轴 + 智能结论卡) |
| `/workbench/material-shortage` | 缺料工作面(决策卡下钻) |
| `/cosmos` | 本体图谱页 |
| `/intent/answer` | LLM 答问页(深度分析模式) |
| `/intent/impact` `/intent/graph` `/intent/history` `/intent/shortage-snapshot` | 4 个意图规则承接页 |

## 文档

| 文件 | 作用 |
|---|---|
| [`AGENTS.md`](./AGENTS.md) | AI 开发指南(也复制成 `CLAUDE.md` 和 `.github/copilot-instructions.md`) |
| [`docs/架构蓝图_V2_20260616.html`](./docs/架构蓝图_V2_20260616.html) | 愿景架构图 + 实现状态(浏览器打开看) |
| [`docs/PRD_V1_现有功能_20260616.md`](./docs/PRD_V1_现有功能_20260616.md) | 现有功能详细 PRD(同事手动读) |

## 反模式速查

不读 AGENTS.md 直接动代码常踩的坑:

1. ❌ Tailwind 硬编码色 `bg-blue-500 text-white` → 走 var() token `className="pj-xxx"`
2. ❌ `style={{ color: '#0066CC' }}` 硬十六进制 → 用 `var(--theme-primary)`
3. ❌ MOCK_ITEMS 假数据当 fallback → 用 skeleton / error 状态
4. ❌ `Math.random()` 在 useMemo 里 → 用 sentinel + click 时拦截
5. ❌ 在 lingjing-frontend-old/ 写新代码 → 老前端只作参考

详见 `AGENTS.md`。
