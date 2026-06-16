# 灵云智后端 (lingjing-os-backend)

> 航空工业 AI Native 操作系统的后端,提供决策卡 / 规则承接 / LLM 兜底三层产品能力。

## 给 AI 工具的入口

**任何 AI 工具(Cursor/Claude Code/GitHub Copilot/通义灵码)请先读 [`AGENTS.md`](./AGENTS.md)**。
不读会反复踩坑(已发生过的坑都列在里头)。

## 服务架构(4 个端口)

| 端口 | 文件 | 职责 |
|---|---|---|
| 8080 | `server.py` | 早期 `/chat` SSE 框架 + MCP 工具暴露 |
| 8082 | `ontology/api.py` | **主接口层**(意图分类/答问/事件派生/cosmos/工作面/首页) |
| 8083 | `orchestrator.py` | 决策审批 + proposal 状态机 + 飞轮 L1/L2 |
| 8084 | `agents_service/api.py` | 多 Agent 模拟器 + worker_logs |

## 启动

```bash
# 1. 创建/激活 Python venv
python -m venv .venv
.venv/Scripts/activate  # Windows
# source .venv/bin/activate  # Linux/Mac

# 2. 安装依赖
pip install -r requirements.txt  # 如有

# 3. 配 .env(从 .env.example 复制)
cp .env.example .env
# 编辑 .env 填入 DEEPSEEK_API_KEY 等

# 4. 启 4 个后端(Windows powershell):
# 见 AGENTS.md 完整命令
```

详细启动命令见 `AGENTS.md` "启动姿势"段。

## 文档

- [`AGENTS.md`](./AGENTS.md):AI 开发指南(也复制成 `CLAUDE.md` 和 `.github/copilot-instructions.md`)
- [`plans/`](./plans/):未实施的设计 plan(L3 写回等)

## 反模式速查

不读 AGENTS.md 直接动代码常踩的坑:

1. ❌ `python -m ontology.api` 启 8082 → ModuleNotFoundError(home_intent 是平铺模块)
2. ❌ 用 curl 探测端口 → Windows 系统代理 7890 拦截,返 code=000
3. ❌ proposal 加新 `*_context` 字段不补 `_normalize_proposal` 白名单 → 接口静默吞字段
4. ❌ 缓存函数 lock 内只查 cache,lock 外做 fetch → 4 路并发首屏击穿
5. ❌ 直接写 mock_data 文件 → 暴力且失去审计

详见 `AGENTS.md`。
