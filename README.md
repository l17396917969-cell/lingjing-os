# lingjing-os 灵云智操作系统

> 航空工业 AI Native 操作系统 · 单一 mono repo,前后端共仓

## 子目录

| 目录 | 内容 |
|---|---|
| [`backend/`](./backend/) | Python FastAPI 后端(4 个端口服务) |
| [`frontend/`](./frontend/) | React + Vite + reagraph + recharts 前端 |
| [`docs/`](./docs/) | 项目级文档(架构蓝图 / PRD) |

## AI 工具入口

任何 AI 工具(Cursor / Claude Code / GitHub Copilot / 通义灵码)请先读:
- [`AGENTS.md`](./AGENTS.md) — 项目级 AI 指引
- [`backend/AGENTS.md`](./backend/AGENTS.md) — 后端开发规范
- [`frontend/AGENTS.md`](./frontend/AGENTS.md) — 前端开发规范

不读直接动代码会反复踩已经踩过的坑。

## 文档

- [`docs/架构蓝图_V2_20260616.html`](./docs/架构蓝图_V2_20260616.html) 浏览器打开看,愿景架构 + 实现状态
- [`docs/PRD_V1_现有功能_20260616.md`](./docs/PRD_V1_现有功能_20260616.md) 现有功能详细设计

## 启动

### 后端
```bash
cd backend
python -m venv .venv
.venv/Scripts/activate    # Windows
pip install -r requirements.txt
cp .env.example .env       # 填 DEEPSEEK_API_KEY
cp seed/* .                # 飞轮初始数据(只做一次)
cp -r seed/.data .         # 同上
# 启 4 个后端: 见 backend/AGENTS.md "启动姿势"
```

### 前端
```bash
cd frontend
npm install
npm run dev                # vite 5173
```

## 三层产品边界(核心)

| 层 | 触发方 | 承接形态 |
|---|---|---|
| **决策卡** | 系统主动推 | DecisionCards + 工作面 |
| **规则承接** | 用户主动高频 | 5 类专项页 |
| **LLM 兜底** | 用户主动长尾 | 深度分析模式 |

详细见 `docs/PRD_V1_现有功能_20260616.md`。
