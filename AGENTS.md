# 灵云智 mono repo · AI 工具入口

> 本仓为活跃主线（2026-06-20 单仓化合并自原 -main 双仓）。
> Cursor / Claude Code / GitHub Copilot / 通义灵码 各家 AI 工具进入这个项目时,先读完这份再动代码。

## 项目是什么

灵云智是航空工业 AI Native 操作系统的产品形态。三层产品边界:
- 决策卡(系统主动推)
- 规则承接(用户主动高频)
- LLM 兜底(用户主动长尾)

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

### 2. 真值源 = mock_data + 真接口合一

**真值源策略**: 后端 helper 函数应该先尝试调真接口(APS / InvenTree / Dolibarr / MES / WMS),失败 / 未配置 → 回退 `data_helpers._load_all_objects()` 读 mock_data。

未来真接口逐个对接,helper 内部切换,**调用方零感知**。

### 3. 飞轮三层真相

| 层 | 状态 |
|---|---|
| L1 records (决策行为持久化) | ✅ 真 |
| L2 patterns (聚合归纳) | ✅ 真 |
| L3a 本地处置态写回(overlay 去重) | 🟡 部分跑通(PO 催单已实测闭环,其余 category 待接) |
| L3b 真写回外部业务系统 | 🔒 未做(完全没做,思路见 PRD 第 6 章 P0) |

L3a:approve 后把 PO 标 `expedite_status: expedited` 写进 overlay,巡检读它去重 → 同一 PO 不重复弹(2026-06-22 实测跑通)。L3b:决策仍只到本地 overlay,**未写回 APS / InvenTree** 等真系统。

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
- [`docs/架构蓝图.html`](./docs/架构蓝图.html) 愿景架构 + 实现状态
- [`docs/PRD_详细设计.md`](./docs/PRD_详细设计.md) 产品详细设计正本
- [`docs/specs/declarative_scope.md`](./docs/specs/declarative_scope.md) 声明化范围边界（P0-P3 产出）
- [`backend/AGENTS.md`](./backend/AGENTS.md) 后端开发指南
- [`frontend/AGENTS.md`](./frontend/AGENTS.md) 前端开发指南
