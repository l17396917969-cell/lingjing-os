# 灵云智 mono repo · AI 工具入口

> 本仓为活跃主线（2026-06-20 单仓化合并自原 -main 双仓）。
> Cursor / Claude Code / GitHub Copilot / 通义灵码 各家 AI 工具进入这个项目时,先读完这份再动代码。

## 项目是什么

灵云智是航空工业 AI Native 操作系统的产品形态。三层产品边界:
- 决策卡(系统主动推)
- 规则承接(用户主动高频)
- LLM 兜底(用户主动长尾)

## 三层数据架构(与三层产品边界是不同维度,别混)

产品边界讲"功能怎么分",数据架构讲"数据怎么分层"。**三层数据严格分开,不要混为一谈**(踩过坑:把 schema 和 instance 当一回事,误判"已统一"):

| 层 | 是什么 | 落在哪 | 谁能写 |
|---|---|---|---|
| **Schema 定义** | ObjectType/LinkType/属性的**类型定义**(本体的"源头") | `backend/mock_data/_schema.json`(**唯一 schema 真值源**) | 本体管理页 `/graph`(当前只读展示,增删改是后续阶段) |
| **Instance 实例** | 具体的物料/供应商/工单/PO 等**实例数据** | `backend/mock_data/objects/*.json` + `links/*.json` | 只读基线 + `data/overlay/` 派生态写回 |
| **Derived 派生** | 由实例 + 规则**实时算出**的态(risk_tier/status_stock/available_actions 等) | 不落盘,`ontology/derived/` 现算 | 不写,纯派生 |

**关键规则**:
- `_schema.json` 是**唯一** schema 真值源。后端 `GET /ontology/schema` 和 `/ontology/graph` 都从它派生,前端本体页(`/graph`)消费这俩接口。**前端不准再硬编码假 schema 兜底**(踩过:前端 MOCK_SCHEMA 与后端 _schema.json 是两套,本体页一直架空)。
- 决策卡/事件/cosmos 的**内容来自 Instance + Derived**,不存进 Schema。Schema 只在展示时用于字段定义和染色。
- `/graph` 是**本体 schema 管理页**(管类型定义),不管 event/决策卡。别往这里塞业务内容。

## 子项目分工

| 子目录 | AGENTS.md |
|---|---|
| `backend/` | [`backend/AGENTS.md`](./backend/AGENTS.md) Python 后端 4 服务 + 飞轮 / mock_data 真值源 |
| `frontend/` | [`frontend/AGENTS.md`](./frontend/AGENTS.md) React + 视觉 token 强约束 |

**改后端就读 `backend/AGENTS.md`。改前端就读 `frontend/AGENTS.md`。** 这份是项目级总览。

## 跨前后端的共同原则

### 1. 三层产品边界严格区分

不要因为开发方便就混合。例如:
- ❌ 把规则承接页(shortage-snapshot)塞进 LLM 兜底页 → 破坏规则承接的业务确定性
- ❌ 决策卡里加对话框 → 决策是单次拍板,不是对话
- ❌ 在意图区加"问 AI"独立入口 → 违反 [[AI Native 不做独立查询入口]]

### 2. 真值源 = 显式开关切换,不做隐式回退

数据源由 `config.DATA_SOURCE` 开关**显式决定**,不由网络可达性隐式切换。
- `mock`(当前默认,现场无外网): 走 `data_helpers._load_all_objects()` + `mock_*` 适配器
- 接真系统时 `.env` 设 `DATA_SOURCE=inventree` 等: 走对应 client

mock 路径经 `mock_low_stock/mock_work_orders/mock_parts/mock_suppliers` reshape 成与真接口一致的契约,下游零改;接真系统时 helper 内部切换,**调用方零感知**。

❌ **不做"网络通就用真、断了落 mock"的隐式回退**——否则首页与 cosmos/工作面会按网络可达性分叉成两套源。真接口返空/失败按错误处理(记 errors / 抛出 / 返空),不静默回退 mock。详见 `backend/AGENTS.md`。

### 3. 飞轮三层真相

| 层 | 状态 |
|---|---|
| L1 records (决策行为持久化) | ✅ 真 |
| L2 patterns (聚合归纳) | ✅ 真 |
| L3 写回真业务系统 | 🔒 未做(plan 在 `backend/plans/cheeky-seeking-lantern.md`) |

L3 没做意味着:决策只到本地 proposals.json,**未写回 APS / InvenTree**。

### 4. 视觉 token 强约束

前端**所有颜色必须走 var() token**,禁止硬编码 `#0066CC` / `bg-blue-500` / Tailwind 硬色。深色主题切换不准爆。

详细 token 表见 `frontend/AGENTS.md`。

### 5. 不写"AI"用"系统"

工业用户语境不接受"AI 助手"等炒作词。一律 "系统建议" / "系统结论" / "系统正在为你查证业务数据"。

## 反模式速查清单

| 不要 | 应该 |
|---|---|
| 后端绕过 `_normalize_proposal` 直接给 proposal 加新字段 | 加白名单透传一行,否则接口静默吞 |
| 后端 cache 函数 lock 内查 cache,lock 外 fetch | 双检模式包整段 fetch |
| 前端硬编码颜色 | var() token |
| MOCK_ITEMS 假数据当 fallback | skeleton / error 状态 |
| 加新决策卡触发规则不按 5 段骨架填 | 严格 5 段(时间锚 / banner / summary / 上下文 / 行动) |
| 在 `frontend/lingjing-frontend-old`(如果有)写新代码 | 老前端只作参考,新功能写在 `frontend/src/` |
| 直接写 mock_data JSON 文件 | 走 override 字典 + JSON 持久化 |
| `python -m ontology.api` 启 8082 | 直接 `python ontology/api.py` |
| 用 curl 探测端口(Windows) | netstat 看 LISTENING |

## 关键文档

- [`README.md`](./README.md) 项目总入口
- [`docs/架构蓝图_V2_20260616.html`](./docs/架构蓝图_V2_20260616.html) 愿景架构 + 实现状态
- [`docs/PRD_V1_现有功能_20260616.md`](./docs/PRD_V1_现有功能_20260616.md) 现有功能详细设计
- [`backend/AGENTS.md`](./backend/AGENTS.md) 后端开发指南
- [`frontend/AGENTS.md`](./frontend/AGENTS.md) 前端开发指南
- [`backend/plans/cheeky-seeking-lantern.md`](./backend/plans/cheeky-seeking-lantern.md) L3 写回 plan
