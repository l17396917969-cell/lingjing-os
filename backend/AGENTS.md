# 灵云智后端 AI 开发指南

> 给 GitHub Copilot / Cursor / Claude Code 等 AI 工具看的 onboarding。先读完再动代码。

## 一句话

灵云智是航空工业 AI Native 操作系统的后端,提供决策卡 / 规则承接 / LLM 兜底三层产品能力。**真值源是 mock_data + 真接口的合一访问层**,飞轮三层(L1 records / L2 patterns / L3 写回)用来让系统持续变聪明。

## 服务架构(4 个端口)

| 端口 | 文件 | 职责 |
|---|---|---|
| 8080 | `server.py` | 早期 `/chat` SSE 框架 + MCP 工具暴露 |
| 8082 | `ontology/api.py` | **主接口层**:意图分类/意图答问/事件派生/cosmos 全谱/工作面/首页接口 |
| 8083 | `orchestrator.py` | 决策审批 + proposal 状态机 + 飞轮 L1/L2 写入 |
| 8084 | `agents_service/api.py` | 多 Agent 模拟器 + worker_logs |

**前端 vite proxy 把 `/api` 和 `/ontology` 都打到 8082**, `/orchestrator` 打到 8083, `/agents` 打到 8084 (见前端 vite.config.ts)。

## 启动姿势(很重要,踩过坑)

```bash
cd lingjing-os-backend-main
mkdir -p .run-logs

# 4 个后端独立进程(避免互相阻塞):
powershell -NoProfile -Command "Start-Process -FilePath '.venv\Scripts\python.exe' -ArgumentList 'server.py'              -WorkingDirectory '.' -RedirectStandardOutput '.run-logs\server-8080.out.log' -RedirectStandardError '.run-logs\server-8080.err.log' -WindowStyle Hidden"
powershell -NoProfile -Command "Start-Process -FilePath '.venv\Scripts\python.exe' -ArgumentList 'ontology\api.py'        -WorkingDirectory '.' -RedirectStandardOutput '.run-logs\server-8082.out.log' -RedirectStandardError '.run-logs\server-8082.err.log' -WindowStyle Hidden"
powershell -NoProfile -Command "Start-Process -FilePath '.venv\Scripts\python.exe' -ArgumentList 'orchestrator.py'        -WorkingDirectory '.' -RedirectStandardOutput '.run-logs\server-8083.out.log' -RedirectStandardError '.run-logs\server-8083.err.log' -WindowStyle Hidden"
powershell -NoProfile -Command "Start-Process -FilePath '.venv\Scripts\python.exe' -ArgumentList 'agents_service\api.py'  -WorkingDirectory '.' -RedirectStandardOutput '.run-logs\server-8084.out.log' -RedirectStandardError '.run-logs\server-8084.err.log' -WindowStyle Hidden"
```

**坑警告**:
- ❌ `python -m ontology.api` 启 8082 会报 `ModuleNotFoundError: home_intent`(`home_intent` 是平铺在后端根目录的模块,依赖 cwd 而非包路径)。**直接跑 .py**
- ❌ git bash 下 `cmd //c start-backend.cmd` 报 not recognized。用上面的 powershell Start-Process
- ✅ 探测端口用 `netstat -ano -p tcp | grep ":808X "`,**不要用 curl**(Windows 系统代理 7890 会拦本机 curl)
- ✅ 健康检查路径:这 4 个 fastapi 服务**未必都有 `/health`**,用 `/openapi.json` 或直接看 netstat

## 真值源:mock_data + 真接口合一

灵云智设计原则: **数据源经适配层接入,由 `config.DATA_SOURCE` 开关显式切换**。
mock 为当前主源(确定性单一真值源,现场无外网默认 `mock`);接真系统时 `.env` 设 `DATA_SOURCE=inventree`。
**不做"网络通就用真、断了落 mock"的隐式回退——源由开关决定,不由网络状态决定**(否则首页与 cosmos/工作面会按网络可达性分叉成两套源)。
mock 路径经 `data_helpers.mock_low_stock/mock_work_orders/mock_parts/mock_suppliers` reshape 成与真接口一致的契约,下游零改。

```
mock_data/objects/*.json   ← Instance 实例: 物料/供应商/工单/PO 等实例数据
mock_data/links/*.json     ← Instance 关系: SUPPLIES/CONSUMES/PLACED_WITH 等
mock_data/_schema.json     ← Schema 定义: ObjectType/LinkType/属性的**唯一 schema 真值源**
                             GET /ontology/schema(表格) + /ontology/graph(图谱蓝图) 都从它派生
                             前端本体页 /graph 消费,禁前端硬编码假 schema 兜底
       ↓
data_helpers._load_all_objects()  ← 进程级永久 cache(首次读取后常驻)
data_helpers._load_all_links()
       ↓
所有业务接口 (events / cosmos / intent_answer / scan_*) 走同一份内存对象
```

**新写 helper 函数时**: 数据源由 `config.DATA_SOURCE` 开关显式决定,不做隐式回退(与第 41 行一致)。`mock` 时走 `data_helpers._load_all_objects()` / `mock_*` 适配器;接真系统时(`inventree`/未来分源)走对应 client(`aps_client` / `inventree_client` / `dolibarr_client`)。真接口若返空/失败,按错误处理(记 `errors`、抛出或返空),**不要静默回退到 mock** —— 否则首页与 cosmos/工作面会按网络可达性分叉成两套源。

**关键事实(精确边界)**: "mock_data 只读"约束 = **Layer 2 业务实例 `objects/*.json` + `links/*.json`** 全项目零写,所有 helper 都是 `_load_xxx()` 只读;决策行为写到 `proposals.json` / `patterns.json` / `scenario_knowledge.json` 这些**运行时状态文件**(本地 dirty 是正常的,不要 commit 进 push 的 commit)。**例外:Layer 1 Schema 定义 `_schema.json` 由本体管理页 `/graph` 直写**(结构定义动作,非业务实例,编辑即生效、git 跟踪),见 `ontology/api.py` 的 `_save_full_schema`。别把"零写"套到 schema 层。

## 三层产品边界(请遵守)

| 层 | 触发方 | 适用场景 | 承接形态 |
|---|---|---|---|
| **决策卡** | 系统主动推 | 系统判定"需用户拍板" | 决策卡 + 工作面 |
| **规则承接** | 用户主动 | 高频/迫切/规则能稳定承接 | impact / graph / history / shortage-snapshot 5 类专项页 |
| **LLM 兜底** | 用户主动 | 长尾/弱诉求/不适合规则化 | /intent/answer + 富块 + 思考过程 + 图谱抽屉 |

**反模式**:
- ❌ 加新决策卡 → 系统主动语义,需用户拍板,不要塞进意图区
- ❌ 改路由让 shortage 含实体也走 LLM(破坏规则承接边界)
- ❌ 在意图区加"问 AI"独立入口(违反 AI Native 原则:AI 主动出现,不做独立查询入口)

## 飞轮三层真相(评审硬版本)

- **L1 records**: 真。每次决策行为写入 `proposals.json` + `scenario_knowledge.json`
- **L2 patterns**: 真。`_consolidate_patterns()` 在 startup 一次性抽 rejection_rate / lesson_text 等聚合,后续增量更新
- **L3a 本地处置态写回**: **PO 催单已跑通(部分)**。approve 后 `set_object_overlay` 把 PO 标 `expedite_status: expedited` 写进 `data/overlay/object_state.json`,`_scan_po_overdue_proposals` 读它去重 → 同一 PO 不再重复弹卡(2026-06-22 实测:删运行时 proposal 记录后仍不弹,确证靠 PO 处置态而非脆弱的 proposal 状态)。overlay 整套代码 6-20 单仓化就在,06-22 补了 scan 读 overlay 这一环并实测跑通。其余 category 的 scan 尚未接 overlay 去重(同类缺口,可顺势扩)
- **L3b 真写回业务系统**: **完全没做**。决策仍只到本地 overlay,**未写回 APS / InvenTree / Dolibarr / WMS / MES**
  - 后果: 接外部系统后决策才真正作用到业务系统;当前只是本地闭环

## 决策卡设计规则

每张决策卡严格按 5 段骨架(`lingjing-decision-card-anatomy`):
1. 时间锚 (5 分钟前 / 1 小时前)
2. 优先级 banner (红/橙/绿)
3. summary 一句话(≤15 字, 如 "PO-2026-0418 已逾 10 天")
4. 上下文段(2 项 ≤25 字, 如 "供应商履约率 96%, 物料 × 28 件")
5. AI 建议 + 行动按钮(主操作 + 看详情)

**反模式**:
- ❌ summary 超过 15 字写成 banner 的二级
- ❌ 上下文段堆 5+ 项变成数据表
- ❌ 决策卡写"AI 建议",改写"系统建议"(`lingjing-no-ai-word`)

## proposal 写入新 context 字段必须加白名单

`orchestrator.py` 的 `_normalize_proposal` 函数用白名单透传 `*_context` 子对象。**新增任何 PROP-XXX 类别新增 `xxx_context` 时**,必须同步在 `_normalize_proposal` 加一行:

```python
if entry.get("xxx_context"):
    normalized["xxx_context"] = entry["xxx_context"]
```

**坑**: 不加这行接口静默吞掉,下游 ontology / 前端拿到空字段就 continue → 决策卡神秘消失。已踩过两次。

## 缓存双检模式

`ontology/api.py` 任何 `*_cached` 函数必须 lock 包整段 fetch + 双检,否则 4 路并发首屏击穿:

```python
def _xxx_cached() -> X:
    cached = _xxx_cache["data"]
    if cached is not None and now < _xxx_cache["expires_at"]:
        return cached
    with _xxx_cache_lock:
        # 双检
        cached2 = _xxx_cache["data"]
        if cached2 is not None and now2 < _xxx_cache["expires_at"]:
            return cached2
        result = _xxx_fetch()
        _xxx_cache["data"] = result
        _xxx_cache["expires_at"] = time.monotonic() + TTL
        return result
```

## 性能踩坑速查

- chat 500 → 看 debug-point 7777 是否还在(已清掉,残留要删)
- chat 慢 30s → `_fetch_source_data` cache 没命中,看 lock 写法
- 首屏骨架屏 12s → 缓存击穿,`_fetch_source_data_cached` + `_get_proposals_cached` 必须双检
- 8082 events 接口 5s → cold 第一次正常,warm 后 0.5s 内

## 真实业务系统接入清单(待对接)

| 系统 | 接口模式 | 当前状态 |
|---|---|---|
| APS (排产) | `aps_client.py` HTTP | 真,只读(工艺路线/工序/设备) |
| Dolibarr ERP | `dolibarr_client.py` | 未做 |
| InvenTree (库存) | `inventree_client.py` | 未做 |
| MES | MCP tool `mes_*` | 部分 mock |
| WMS | MCP tool `wms_*` | 部分 mock |

新接入时按"真接口 / mock 合一"原则,在 helper 函数内 try 真接口失败回退 mock。

## 不复踩的反模式(从已发生的坑提炼)

1. **不要直接写 mock_data 文件**(暴力且失去审计)。L3 写回走 override 字典 + JSON 持久化(方案待补,尚无独立文档)
2. **不要在 dependencies 是函数变化时直接 Math.random()**(useMemo 重算时跳)。用 sentinel + click 时拦截
3. **不要直接绕过 trust_env=False**(Windows 代理 7890 会拦本机调用,导致 502)
4. **不要做"AI 独立查询入口"页面**。AI 主动出现在决策卡 / 意图区,不做侧边栏 chat 类
5. **不要堆 chip**(意图区 chip 不是功能清单,是高频问题快捷入口,触发条件: ≥30 条真实问句样本再设计)
6. **不要让 LLM 直接生成图表配置**。LLM 调工具,工具返结构化数据,前端按 type 渲染富块。LLM 不可控生成图表 spec 极不靠谱

## 关键文件路径速查

```
ontology/api.py        # 主接口层
orchestrator.py        # 决策审批 + 飞轮 L1/L2 写入
data_helpers.py        # mock_data 真值源访问
aps_client.py          # APS 真接口
mock_data/             # 真值源
seed/                  # 飞轮初始 seed (proposals/patterns 等)
.env.example           # 环境变量模板
```

## 不能动的边界

- `_proposal_store` 数据结构: 改要 `_normalize_proposal` 同步白名单
- `_load_all_objects()` 永久 cache: 任何 patch 必须返回新 dict 不污染原 cache
- mock_data 的 `objects/*.json` + `links/*.json`(Layer 2 实例): 零写,所有写操作走 override 字典 / overlay。**例外**: `_schema.json`(Layer 1 Schema)由本体管理页 `/graph` 直写,见 `_save_full_schema`
- `lingjing-frontend-old/` 目录: 仅作参考代码源,不要在这里写新功能
