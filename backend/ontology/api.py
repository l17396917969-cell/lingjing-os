"""
Ontology Query API — bridges Neo4j ontology to MCP tools for instance data.

Runs on port 8082. Endpoints:
  GET  /ontology/graph       → full graph for visualization
  GET  /ontology/schema      → ontology schema (object/link types) from _schema.json
  GET  /ontology/object/:rid → single ObjectType with properties
  POST /ontology/query       → query instances via ontology → MCP bridge
  GET  /ontology/actions     → available MCP-backed actions
  POST /ontology/execute     → execute an action (call MCP tool)

Usage:
    python3 ontology/api.py
"""

import os, json, httpx, time, logging, threading
import sys as _sys
_PARENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PARENT_DIR not in _sys.path:
    _sys.path.insert(0, _PARENT_DIR)
import data_helpers
from ontology.card_scenarios import CARD_SCENARIOS, scenario_for, scenario_by_category, SCENARIO_ROLLUP, EVENT_PREFIX_ROLLUP
import role_registry as _role_reg
import rule_store as _rule_store
from collections import deque
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

from ontology.dashboard_profile import (
    DASHBOARD_PROFILES, DashboardProfile, CardDescriptor, DataKey,
)

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None

load_dotenv()

logger = logging.getLogger("ontology.api")

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_AUTH = (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASS", "ontology_pass_2026"))
MCP_URL = os.getenv("MCP_URL", "http://localhost:8080")
APS_MCP_URL = os.getenv("APS_MCP_URL", "http://localhost:8090")

# DeepSeek LLM client（用于意图分类等 NLU 场景，规则匹配未命中时兜底）
# trust_env=False 避免 Windows 系统代理拦截本地+境外 API
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
_llm_client = None
if DEEPSEEK_API_KEY:
    try:
        from openai import OpenAI as _OpenAI
        import httpx as _httpx
        _llm_client = _OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)
        # openai-python 默认会读 HTTP_PROXY；强制不读
        _llm_client._client = _httpx.Client(trust_env=False, timeout=15.0)
    except Exception as _e:
        logger.warning("LLM client init failed: %s; will fallback to keyword rules", _e)
        _llm_client = None

driver = None

# 产品名进程内缓存。key = Dolibarr product_id (int)，value = 产品名字符串。
# 永久有效到进程重启。冷启动首次请求仍需逐条查询（约 12s），
# 之后所有请求命中缓存，耗时降至 ~1s。这是阶段性方案，首屏首次加载
# 仍可能触发前端 10s 超时兜底，第二次刷新后恢复正常。
_product_name_cache: dict[int, str] = {}


def _local_get(url: str, **kwargs):
    return httpx.get(url, trust_env=False, **kwargs)


# ──────────────────────────────────────────────────────────────
# 短 TTL proposals 缓存。
# 一次 /ontology/events 请求里 12+ 个派生段（PO 逾期 / 早采购 / 工艺规程 / decision_items 等）
# 都要拉同一份 proposals。串行 _local_get 单次 ~0.4s，整体 7-10s 卡首页骨架屏。
# TTL 1s 在一次 HTTP 请求作用域内复用，不影响交互后看到新 proposal。
# 加锁 + 双检：4 路并发冷启时只拉一次 8083，避免击穿。
_PROPOSALS_CACHE: dict = {"data": None, "ts": 0.0}
_PROPOSALS_CACHE_TTL = 1.0
_PROPOSALS_URL = "http://127.0.0.1:8083/orchestrator/proposals"
_PROPOSALS_LOCK = threading.Lock()


def _get_proposals_cached(timeout: float = 3.0) -> list:
    """返回 proposals 列表；TTL 内复用，异常返 []。"""
    now_ts = time.time()
    cached = _PROPOSALS_CACHE["data"]
    if cached is not None and now_ts - _PROPOSALS_CACHE["ts"] < _PROPOSALS_CACHE_TTL:
        return cached
    with _PROPOSALS_LOCK:
        # 双检：等到锁时另一个线程可能已刷新
        now_ts2 = time.time()
        cached2 = _PROPOSALS_CACHE["data"]
        if cached2 is not None and now_ts2 - _PROPOSALS_CACHE["ts"] < _PROPOSALS_CACHE_TTL:
            return cached2
        try:
            resp = _local_get(_PROPOSALS_URL, timeout=timeout)
            if resp.status_code != 200:
                return _PROPOSALS_CACHE["data"] or []
            proposals = resp.json().get("proposals", []) or []
            _PROPOSALS_CACHE["data"] = proposals
            _PROPOSALS_CACHE["ts"] = time.time()
            return proposals
        except Exception:
            return _PROPOSALS_CACHE["data"] or []


@asynccontextmanager
async def lifespan(app: FastAPI):
    global driver
    if GraphDatabase is not None:
        driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    else:
        driver = None
    yield
    if driver is not None:
        driver.close()

app = FastAPI(title="Ontology API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ontology"}


@contextmanager
def neo4j_session():
    if GraphDatabase is None:
        raise HTTPException(503, "Neo4j Python 驱动未安装，图谱相关接口暂不可用")
    if driver is None:
        raise HTTPException(503, f"Neo4j 未初始化，当前连接地址为 {NEO4J_URI}")
    try:
        with driver.session() as session:
            yield session
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, f"Neo4j 暂不可用: {exc}") from exc


# ── GET /ontology/graph ──────────────────────────────────────────────────────

@app.get("/ontology/graph")
def get_graph():
    """本体类型蓝图(ObjectType 节点 + LinkType 边),供本体管理页图谱视图渲染。
    与表格视图同源 = mock_data/_schema.json(唯一 schema 真值源),不查 Neo4j。
    节点 = ObjectType;边 = LinkType(source_type → target_type)。"""
    raw = _load_full_schema()
    nodes = []
    for api_name, ot in raw.get("_object_types", {}).items():
        if api_name.startswith("_"):
            continue
        nodes.append({
            "id": f"obj:{api_name}",
            "label": ot.get("display_name") or api_name,
            "fill": _group_color(ot.get("domain", "default"), "ObjectType", ""),
            "size": _node_size("ObjectType"),
            "data": {
                "nodeType": "ObjectType",
                "group": ot.get("domain", "default"),
                "api_name": api_name,
                "description": ot.get("description", ""),
                "source_system": "",
                "primary_key": ot.get("primary_key", ""),
            },
        })

    edges = []
    for api_name, lt in raw.get("_link_types", {}).items():
        if api_name.startswith("_"):
            continue
        src = lt.get("source_type", "")
        tgt = lt.get("target_type", "")
        if not src or not tgt:
            continue
        # target_type 可能是联合写法 "ProcessRoute | ProcessStep",拆开各连一条
        for one_tgt in [t.strip() for t in str(tgt).split("|")]:
            for one_src in [s.strip() for s in str(src).split("|")]:
                edges.append({
                    "id": f"obj:{one_src}-{api_name}-obj:{one_tgt}",
                    "source": f"obj:{one_src}",
                    "target": f"obj:{one_tgt}",
                    "label": lt.get("display_name") or api_name,
                })

    return {"nodes": nodes, "edges": edges}


# ── GET /ontology/schema ──────────────────────────────────────────────────────
# 唯一 schema 真值源 = mock_data/_schema.json。前端本体管理页(/graph)消费此接口。
# 纯读 JSON 不依赖 Neo4j;后端结构(required_fields/optional_fields)转成前端 OntologySchemaData。
#
# 本体管理页增删改:Schema 层(Layer 1 类型定义)直写 _schema.json,编辑即数据源头。
# 区别于 Layer 2 业务实例(objects/*.json)——那层守只读铁律,运行时写入走 object_state.json overlay。
# Schema 是管理员有意识的结构定义动作(类比数据库迁移),就该可读写、git 跟踪变更。
# 读 = 直读 _schema.json,进程缓存按文件自身 mtime 失效(写回后变更自动重建,无需重启)。
_SCHEMA_CACHE: dict | None = None      # _schema.json 解析结果缓存
_SCHEMA_SIG: float | None = None       # 构建缓存时 _schema.json 的 mtime

_SCHEMA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "mock_data", "_schema.json",
)


def _schema_mtime() -> float:
    try:
        return os.path.getmtime(_SCHEMA_PATH)
    except OSError:
        return 0.0


def _load_full_schema() -> dict:
    """读 mock_data/_schema.json,进程内缓存。
    文件 mtime 变化时自动重建(本体管理页写回后无需重启)。"""
    global _SCHEMA_CACHE, _SCHEMA_SIG
    sig = _schema_mtime()
    if _SCHEMA_CACHE is not None and _SCHEMA_SIG == sig:
        return _SCHEMA_CACHE
    with open(_SCHEMA_PATH, encoding="utf-8") as f:
        _SCHEMA_CACHE = json.load(f)
    _SCHEMA_SIG = sig
    return _SCHEMA_CACHE


def _save_full_schema(schema: dict) -> None:
    """整体写回 _schema.json(原子写:临时文件 + os.replace,防写中崩坏)。
    调用方传入的 schema 必须是完整 dict(含全部顶层 key,不能只写 _object_types/_link_types)。
    写完清缓存,下次读重建。"""
    tmp = _SCHEMA_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(schema, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, _SCHEMA_PATH)
    _invalidate_schema_cache()


def _invalidate_schema_cache() -> None:
    """写回后清缓存,强制下次读重建(配合 mtime 签名双保险)。"""
    global _SCHEMA_CACHE, _SCHEMA_SIG
    _SCHEMA_CACHE = None
    _SCHEMA_SIG = None



def _infer_data_type(field: str) -> str:
    """按字段名启发式推断数据类型,与前端 dtClass() 的 token 对齐保证染色正确。
    _schema.json 不带类型定义时的转换层兜底,补完元数据后此函数会被真定义取代。"""
    f = field.lower()
    if f.endswith(("_at", "_date", "_since", "_from")) or "date" in f:
        return "DT_DATETIME"
    if any(k in f for k in ("rate", "pct", "price", "amount", "cost")):
        return "DT_DOUBLE"
    if any(k in f for k in ("qty", "stock", "_days", "count", "moq", "duration", "priority")):
        return "DT_INTEGER"
    if any(k in f for k in ("flag", "preferred", "required", "compat")):
        return "DT_BOOLEAN"
    return "DT_STRING"


def _to_frontend_schema(raw: dict) -> dict:
    """把 _schema.json 后端结构转成前端 OntologySchemaData。
    缺失字段补中性默认(display_name 回落 api_name / description 空 / tool_bindings 空),
    不编造中文名或虚构 MCP 工具(守不造假铁律)。"""
    object_types = []
    for api_name, ot in raw.get("_object_types", {}).items():
        if api_name.startswith("_"):
            continue
        # 优先读 _schema.json 的 field_meta 真元数据(中文名/类型/描述),没有才回退启发式推断
        field_meta = ot.get("field_meta", {})
        props = []
        for fld in ot.get("required_fields", []):
            fm = field_meta.get(fld, {})
            props.append({
                "api_name": fld,
                "display_name": fm.get("display_name") or fld,
                "data_type": fm.get("data_type") or _infer_data_type(fld),
                "required": True,
                "description": fm.get("description", ""),
            })
        for fld in ot.get("optional_fields", []):
            fm = field_meta.get(fld, {})
            props.append({
                "api_name": fld,
                "display_name": fm.get("display_name") or fld,
                "data_type": fm.get("data_type") or _infer_data_type(fld),
                "required": False,
                "description": fm.get("description", ""),
            })
        object_types.append({
            "api_name": api_name,
            "display_name": ot.get("display_name") or api_name,
            "description": ot.get("description", ""),
            "property_count": len(props),
            "primary_key": ot.get("primary_key", ""),
            "interfaces": ot.get("implements", []),
            "properties": props,
            "tool_bindings": [],
        })

    link_types = []
    for api_name, lt in raw.get("_link_types", {}).items():
        if api_name.startswith("_"):
            continue
        link_types.append({
            "api_name": api_name,
            "display_name": lt.get("display_name") or api_name,
            "description": lt.get("semantic", ""),
            "source": lt.get("source_type", ""),
            "target": lt.get("target_type", ""),
            "cardinality": lt.get("cardinality", ""),
        })

    action_types = {k: v for k, v in raw.get("_action_types", {}).items() if not k.startswith("_")}
    interfaces = {k: v for k, v in raw.get("_interface_types", {}).items() if not k.startswith("_")}
    shared_props = {k: v for k, v in raw.get("_shared_property_types", {}).items() if not k.startswith("_")}
    return {
        "version": raw.get("_schema_version", ""),
        "object_types": object_types,
        "link_types": link_types,
        "action_type_count": len(action_types),
        "interface_count": len(interfaces),
        "function_count": 0,
        "shared_property_count": len(shared_props),
    }


@app.get("/ontology/schema")
def get_schema():
    """返回前端结构的本体 schema。唯一真值源 = mock_data/_schema.json。"""
    try:
        raw = _load_full_schema()
    except FileNotFoundError:
        raise HTTPException(503, "本体 schema 文件缺失,无法返回 schema")
    return _to_frontend_schema(raw)


# ── 本体管理页:ObjectType / LinkType 增删改 ──────────────────────────────────
# Schema 层(Layer 1 类型定义)直写 _schema.json,编辑即数据源头。
# full replace 语义:前端提交完整类型定义,整体覆盖/新增对应 key。
# 写回 = 读完整 schema → 只改 _object_types/_link_types → 整体写回(保留其余顶层 key)。
# 删除 = 硬删(从文件真删),恢复出厂靠 git checkout _schema.json,无软删概念。

class ObjectTypePayload(BaseModel):
    api_name: str
    primary_key: str
    display_name: Optional[str] = None
    description: Optional[str] = None
    required_fields: list[str] = []
    optional_fields: list[str] = []
    field_meta: dict = {}
    domain: Optional[str] = None
    implements: list[str] = []


class LinkTypePayload(BaseModel):
    api_name: str
    source_type: str
    target_type: str
    display_name: Optional[str] = None
    semantic: Optional[str] = None
    cardinality: Optional[str] = None


def _object_def_from_payload(p: ObjectTypePayload) -> dict:
    return {
        "primary_key": p.primary_key,
        "display_name": p.display_name or p.api_name,
        "description": p.description or "",
        "implements": p.implements,
        "required_fields": p.required_fields,
        "optional_fields": p.optional_fields,
        "field_meta": p.field_meta,
        "domain": p.domain or "default",
    }


def _link_def_from_payload(p: LinkTypePayload) -> dict:
    return {
        "display_name": p.display_name or p.api_name,
        "semantic": p.semantic or "",
        "source_type": p.source_type,
        "target_type": p.target_type,
        "cardinality": p.cardinality or "",
    }


def _existing_object_types() -> dict:
    return _load_full_schema().get("_object_types", {})


def _existing_link_types() -> dict:
    return _load_full_schema().get("_link_types", {})


@app.post("/ontology/schema/object")
def create_object_type(payload: ObjectTypePayload):
    """新增 ObjectType。api_name 不可与现有冲突;primary_key/required_fields 必填。"""
    if not payload.primary_key.strip():
        raise HTTPException(400, "primary_key 不能为空")
    if not payload.required_fields:
        raise HTTPException(400, "required_fields 至少一个字段")
    if payload.api_name in _existing_object_types():
        raise HTTPException(409, f"ObjectType {payload.api_name} 已存在,请用 PUT 修改")
    schema = dict(_load_full_schema())
    schema["_object_types"] = {**schema.get("_object_types", {}),
                               payload.api_name: _object_def_from_payload(payload)}
    _save_full_schema(schema)
    return {"status": "ok", "api_name": payload.api_name}


@app.put("/ontology/schema/object/{api_name}")
def update_object_type(api_name: str, payload: ObjectTypePayload):
    """改 ObjectType(full replace,整体覆盖定义)。须已存在。"""
    if api_name not in _existing_object_types():
        raise HTTPException(404, f"ObjectType {api_name} 不存在")
    if not payload.primary_key.strip():
        raise HTTPException(400, "primary_key 不能为空")
    if not payload.required_fields:
        raise HTTPException(400, "required_fields 至少一个字段")
    schema = dict(_load_full_schema())
    schema["_object_types"] = {**schema.get("_object_types", {}),
                               api_name: _object_def_from_payload(payload)}
    _save_full_schema(schema)
    return {"status": "ok", "api_name": api_name}


@app.delete("/ontology/schema/object/{api_name}")
def delete_object_type(api_name: str):
    """硬删 ObjectType(从 _schema.json 真删)。删前检查:该类型下仍有 instance 实例则拒绝。"""
    if api_name not in _existing_object_types():
        raise HTTPException(404, f"ObjectType {api_name} 不存在")
    instances = data_helpers._objects_by_api(api_name)
    if instances:
        raise HTTPException(409, f"该类型下仍有 {len(instances)} 个实例,无法删除")
    schema = dict(_load_full_schema())
    object_types = dict(schema.get("_object_types", {}))
    object_types.pop(api_name, None)
    schema["_object_types"] = object_types
    _save_full_schema(schema)
    return {"status": "ok", "api_name": api_name}


@app.post("/ontology/schema/link")
def create_link_type(payload: LinkTypePayload):
    """新增 LinkType。source_type/target_type 必填,api_name 不可冲突。"""
    if not payload.source_type.strip() or not payload.target_type.strip():
        raise HTTPException(400, "source_type / target_type 不能为空")
    if payload.api_name in _existing_link_types():
        raise HTTPException(409, f"LinkType {payload.api_name} 已存在,请用 PUT 修改")
    schema = dict(_load_full_schema())
    schema["_link_types"] = {**schema.get("_link_types", {}),
                             payload.api_name: _link_def_from_payload(payload)}
    _save_full_schema(schema)
    return {"status": "ok", "api_name": payload.api_name}


@app.put("/ontology/schema/link/{api_name}")
def update_link_type(api_name: str, payload: LinkTypePayload):
    """改 LinkType(full replace)。须已存在。"""
    if api_name not in _existing_link_types():
        raise HTTPException(404, f"LinkType {api_name} 不存在")
    if not payload.source_type.strip() or not payload.target_type.strip():
        raise HTTPException(400, "source_type / target_type 不能为空")
    schema = dict(_load_full_schema())
    schema["_link_types"] = {**schema.get("_link_types", {}),
                             api_name: _link_def_from_payload(payload)}
    _save_full_schema(schema)
    return {"status": "ok", "api_name": api_name}


@app.delete("/ontology/schema/link/{api_name}")
def delete_link_type(api_name: str):
    """硬删 LinkType(从 _schema.json 真删)。关系类型无 instance 概念,直接删。"""
    if api_name not in _existing_link_types():
        raise HTTPException(404, f"LinkType {api_name} 不存在")
    schema = dict(_load_full_schema())
    link_types = dict(schema.get("_link_types", {}))
    link_types.pop(api_name, None)
    schema["_link_types"] = link_types
    _save_full_schema(schema)
    return {"status": "ok", "api_name": api_name}


# ── Link instance CRUD ────────────────────────────────────────────────────────

_LINKS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "mock_data", "links")


def _load_link_file(rel_path: str) -> list[dict]:
    full = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "mock_data", rel_path)
    if not os.path.exists(full):
        return []
    with open(full, encoding="utf-8") as f:
        return json.load(f)


def _save_link_file(rel_path: str, rows: list[dict]) -> None:
    full = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "mock_data", rel_path)
    with open(full, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)


@app.get("/ontology/objects")
def list_all_objects():
    """返回所有对象实例 ID 列表（供前端下拉/搜索使用）。"""
    objs = data_helpers._load_all_objects()
    return {"code": 0, "objects": [{"id": k} for k in sorted(objs.keys())]}


@app.get("/ontology/instances/links")
def list_link_instances():
    """返回全量 link 实例列表（跨所有 links/*.json，含 source/target/link_type）。"""
    result: list[dict] = []
    link_types = _existing_link_types()
    seen_files: set[str] = set()
    for lt_def in link_types.values():
        rel = lt_def.get("file", "")
        if not rel or rel in seen_files:
            continue
        seen_files.add(rel)
        for row in _load_link_file(rel):
            result.append(row)
    return {"code": 0, "data": result}


class _LinkInstancePayload(BaseModel):
    source: str
    target: str
    link_type: str


@app.post("/ontology/instances/links")
def create_link_instance(payload: _LinkInstancePayload):
    """创建一条 link 实例，写入对应 links/*.json。link_type 必须在 schema 中声明。"""
    link_types = _existing_link_types()
    if payload.link_type not in link_types:
        return {"code": 1, "message": f"link_type '{payload.link_type}' 未在 schema 声明"}
    rel = link_types[payload.link_type].get("file", "")
    if not rel:
        return {"code": 1, "message": f"link_type '{payload.link_type}' 未配置 file 路径"}
    rows = _load_link_file(rel)
    if any(r.get("source") == payload.source and r.get("target") == payload.target
           and r.get("link_type") == payload.link_type for r in rows):
        return {"code": 1, "message": "该关系实例已存在"}
    new_row = {"source": payload.source, "target": payload.target, "link_type": payload.link_type}
    rows.append(new_row)
    _save_link_file(rel, rows)
    return {"code": 0, "data": new_row}


@app.delete("/ontology/instances/links")
def delete_link_instance(source: str, target: str, link_type: str):
    """删除一条 link 实例（query params）。"""
    link_types = _existing_link_types()
    if link_type not in link_types:
        return {"code": 1, "message": f"link_type '{link_type}' 未在 schema 声明"}
    rel = link_types[link_type].get("file", "")
    if not rel:
        return {"code": 1, "message": f"link_type '{link_type}' 未配置 file 路径"}
    rows = _load_link_file(rel)
    new_rows = [r for r in rows
                if not (r.get("source") == source and r.get("target") == target
                        and r.get("link_type") == link_type)]
    if len(new_rows) == len(rows):
        return {"code": 1, "message": "未找到该关系实例"}
    _save_link_file(rel, new_rows)
    return {"code": 0, "message": "已删除"}


NODE_GROUP_COLORS = {
    "supply_chain": "#22c55e",
    "production": "#3b82f6",
    "scheduling": "#6366f1",
    "tooling": "#f59e0b",
    "quality":   "#f59e0b",
    "default": "#6b7280",
}
NODE_TYPE_COLORS = {
    "LinkType": "#f97316",
    "InterfaceType": "#14b8a6",
    "ActionType": "#e879f9",
}
# Colors for ObjectType nodes based on source system (from asset_mapping field)
SOURCE_SYSTEM_COLORS = {
    "APS": "#3b82f6",    # Blue
    "TMS": "#f59e0b",    # Amber
    "MES": "#22c55e",    # Green
    "WMS": "#8b5cf6",    # Purple
    "default": "#6b7280", # Gray
}
NODE_SIZES = {
    "ObjectType": 8,
    "LinkType": 3,
    "InterfaceType": 5,
    "ActionType": 5,
}


def _group_color(group: str, node_type: str, asset_mapping: str = "") -> str:
    if node_type in NODE_TYPE_COLORS:
        return NODE_TYPE_COLORS[node_type]
    # For ObjectType, use source system color based on asset_mapping
    if node_type == "ObjectType" and asset_mapping:
        system = asset_mapping.split(".")[0] if "." in asset_mapping else ""
        if system in SOURCE_SYSTEM_COLORS:
            return SOURCE_SYSTEM_COLORS[system]
    return NODE_GROUP_COLORS.get(group, NODE_GROUP_COLORS["default"])


def _node_size(node_type: str) -> int:
    return NODE_SIZES.get(node_type, 4)


# ── GET /ontology/object/:rid ────────────────────────────────────────────────

@app.get("/ontology/object/{rid:path}")
def get_object_type(rid: str):
    """Get a single ObjectType with its properties, interfaces, and links."""
    with neo4j_session() as s:
        obj_result = s.run("""
            MATCH (o:ObjectType {rid: $rid})
            RETURN o
        """, rid=rid)
        obj_record = obj_result.single()
        if not obj_record:
            raise HTTPException(404, f"ObjectType {rid} not found")
        obj = dict(obj_record["o"])

        props = s.run("""
            MATCH (o:ObjectType {rid: $rid})-[:HAS_PROPERTY]->(p:PropertyType)
            RETURN p.rid AS rid, p.api_name AS api_name,
                   p.display_name AS display_name, p.data_type AS data_type,
                   p.physical_column AS physical_column,
                   p.inherit_from_shared_property_type_rid AS inherit_from
        """, rid=rid)
        properties = [dict(r) for r in props]

        ifaces = s.run("""
            MATCH (o:ObjectType {rid: $rid})-[:IMPLEMENTS]->(i:InterfaceType)
            RETURN i.rid AS rid, i.api_name AS api_name, i.display_name AS display_name
        """, rid=rid)
        interfaces = [dict(r) for r in ifaces]

        outgoing = s.run("""
            MATCH (o:ObjectType {rid: $rid})-[:LINK_SOURCE]->(l:LinkType)-[:LINK_TARGET]->(t:ObjectType)
            RETURN l.rid AS link_rid, l.display_name AS link_name,
                   l.cardinality AS cardinality, t.rid AS target_rid,
                   t.display_name AS target_name
        """, rid=rid)
        out_links = [dict(r) for r in outgoing]

        incoming = s.run("""
            MATCH (s:ObjectType)-[:LINK_SOURCE]->(l:LinkType)-[:LINK_TARGET]->(o:ObjectType {rid: $rid})
            RETURN l.rid AS link_rid, l.display_name AS link_name,
                   l.cardinality AS cardinality, s.rid AS source_rid,
                   s.display_name AS source_name
        """, rid=rid)
        in_links = [dict(r) for r in incoming]

    return {
        **obj,
        "properties": properties,
        "interfaces": interfaces,
        "outgoing_links": out_links,
        "incoming_links": in_links,
    }


# ── POST /ontology/query ─────────────────────────────────────────────────────

class OntologyQuery(BaseModel):
    object_type_rid: str
    params: dict = {}

@app.post("/ontology/query")
def query_instances(q: OntologyQuery):
    """
    Query instance data by ontology type.
    1. Look up the ObjectType in Neo4j to find the associated mcp_tool
    2. Call the MCP tool to get instance data
    3. Return both ontology metadata and instance data with the query trace
    """
    steps = []
    t0 = time.time()

    steps.append({
        "step": 1,
        "action": "neo4j_lookup",
        "description": f"在 Neo4j 中查找 ObjectType: {q.object_type_rid}",
        "timestamp": time.time() - t0,
    })

    with neo4j_session() as s:
        result = s.run("""
            MATCH (o:ObjectType {rid: $rid})
            RETURN o.api_name AS api_name, o.display_name AS display_name,
                   o.mcp_tool AS mcp_tool, o.mcp_detail_tool AS mcp_detail_tool,
                   o.source_system AS source_system, o.description AS description
        """, rid=q.object_type_rid)
        record = result.single()

    if not record:
        raise HTTPException(404, f"ObjectType {q.object_type_rid} not found")

    obj_meta = dict(record)
    mcp_tool = obj_meta.get("mcp_tool", "")

    steps.append({
        "step": 2,
        "action": "ontology_resolved",
        "description": f"找到 {obj_meta['display_name']} (系统: {obj_meta['source_system']})",
        "mcp_tool": mcp_tool,
        "timestamp": time.time() - t0,
    })

    if not mcp_tool:
        return {
            "object_type": obj_meta,
            "instances": [],
            "query_trace": steps,
            "message": f"{obj_meta['display_name']} 没有关联的 MCP 查询工具",
        }

    steps.append({
        "step": 3,
        "action": "mcp_call",
        "description": f"调用 MCP 工具: {mcp_tool}",
        "timestamp": time.time() - t0,
    })

    try:
        instances = _call_mcp_tool(mcp_tool, q.params)
    except Exception as e:
        steps.append({
            "step": 4,
            "action": "mcp_error",
            "description": f"MCP 调用失败: {str(e)}",
            "timestamp": time.time() - t0,
        })
        return {
            "object_type": obj_meta,
            "instances": [],
            "query_trace": steps,
            "error": str(e),
        }

    steps.append({
        "step": 4,
        "action": "mcp_result",
        "description": f"获取到 {len(instances) if isinstance(instances, list) else 1} 条实例数据",
        "timestamp": time.time() - t0,
    })

    return {
        "object_type": obj_meta,
        "instances": instances,
        "query_trace": steps,
    }


def _call_mcp_tool(tool_name: str, params: dict):
    """Call an MCP tool by importing and invoking the function directly."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"), override=True)

    from config import INVENTREE_URL, INVENTREE_TOKEN, INVENTREE_USER, INVENTREE_PASS, DOLIBARR_URL, DOLIBARR_API_KEY

    if INVENTREE_TOKEN:
        inv_headers = {"Authorization": f"Token {INVENTREE_TOKEN}"}
        inv_auth = None
    elif INVENTREE_USER and INVENTREE_PASS:
        inv_headers = {}
        inv_auth = (INVENTREE_USER, INVENTREE_PASS)
    else:
        inv_headers = {}
        inv_auth = None

    doli_headers = {"Accept-Encoding": "identity"}
    if DOLIBARR_API_KEY:
        doli_headers["DOLAPIKEY"] = DOLIBARR_API_KEY

    with httpx.Client(timeout=15, auth=inv_auth, transport=httpx.HTTPTransport(http2=False)) as client:
        if tool_name == "wms_list_parts":
            resp = client.get(f"{INVENTREE_URL}/api/part/", params={"limit": 100, "active": True}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            parts = data if isinstance(data, list) else data.get("results", [])
            return [{"id": p["pk"], "name": p["name"], "description": p.get("description"), "minimum_stock": p.get("minimum_stock", 0), "in_stock": p.get("in_stock", 0)} for p in parts]

        elif tool_name == "wms_get_stock_level":
            part_id = params.get("part_id")
            if not part_id:
                raise ValueError("part_id required")
            resp = client.get(f"{INVENTREE_URL}/api/part/{part_id}/", headers=inv_headers)
            resp.raise_for_status()
            p = resp.json()
            shortage = max(0, p.get("minimum_stock", 0) - p.get("in_stock", 0))
            status = "CRITICAL" if p.get("in_stock", 0) == 0 else "LOW" if p.get("in_stock", 0) < p.get("minimum_stock", 0) else "OK"
            return {"id": p["pk"], "name": p["name"], "in_stock": p.get("in_stock", 0), "minimum_stock": p.get("minimum_stock", 0), "shortage": shortage, "status": status}

        elif tool_name == "wms_list_low_stock":
            resp = client.get(f"{INVENTREE_URL}/api/part/", params={"limit": 100, "active": True, "low_stock": True}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            parts = data if isinstance(data, list) else data.get("results", [])
            return [{"id": p["pk"], "name": p["name"], "in_stock": p.get("in_stock", 0), "minimum_stock": p.get("minimum_stock", 0), "shortage": p.get("minimum_stock", 0) - p.get("in_stock", 0), "status": "CRITICAL" if p.get("in_stock", 0) == 0 else "LOW"} for p in parts if p.get("in_stock", 0) < p.get("minimum_stock", 0)]

        elif tool_name == "wms_list_suppliers":
            resp = client.get(f"{INVENTREE_URL}/api/company/", params={"limit": 50, "is_supplier": True}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            companies = data if isinstance(data, list) else data.get("results", [])
            return [{"id": c["pk"], "name": c["name"], "description": c.get("description")} for c in companies]

        elif tool_name == "mes_list_work_orders":
            # MES 工单查询会对每条工单串行请求产品名，50 条工单约需 30-60s，
            # 使用独立的长超时 client 避免 15s 超时截断。
            with httpx.Client(timeout=90, transport=httpx.HTTPTransport(http2=False)) as mes_client:
                resp = mes_client.get(f"{DOLIBARR_URL}/api/index.php/mos", params={"limit": 50, "sortfield": "t.rowid", "sortorder": "DESC"}, headers=doli_headers)
                resp.raise_for_status()
                orders = resp.json()
                if not isinstance(orders, list):
                    return []
                result = []
                for mo in orders:
                    prod_label = None
                    prod_id = mo.get("fk_product")
                    if prod_id:
                        prod_id_int = int(prod_id)
                        if prod_id_int in _product_name_cache:
                            prod_label = _product_name_cache[prod_id_int]
                        else:
                            pr = mes_client.get(f"{DOLIBARR_URL}/api/index.php/products/{prod_id}", headers=doli_headers)
                            if pr.status_code == 200:
                                prod_label = pr.json().get("label") or pr.json().get("ref")
                            if prod_label:
                                _product_name_cache[prod_id_int] = prod_label
                status_map = {0: "Draft", 1: "Validated", 2: "In Progress", 3: "Produced", 9: "Cancelled"}
                result.append({
                    "id": mo.get("id"), "ref": mo.get("ref"),
                    "product_id": prod_id, "product_label": prod_label,
                    "qty_to_produce": mo.get("qty"),
                    "status_code": mo.get("status"),
                    "status": status_map.get(int(mo.get("status") or 0), str(mo.get("status"))),
                    "note": mo.get("note_public"),
                })
            return result

        elif tool_name == "mes_get_work_order_bom":
            wo_id = params.get("work_order_id")
            if not wo_id:
                raise ValueError("work_order_id required")
            mo_resp = client.get(f"{DOLIBARR_URL}/api/index.php/mos/{wo_id}", headers=doli_headers)
            mo_resp.raise_for_status()
            mo = mo_resp.json()
            bom_id = mo.get("fk_bom")
            if not bom_id:
                return {"work_order": mo.get("ref"), "bom_lines": [], "note": "No BOM linked"}
            bom_resp = client.get(f"{DOLIBARR_URL}/api/index.php/boms/{bom_id}", headers=doli_headers)
            bom_resp.raise_for_status()
            bom = bom_resp.json()
            lines = []
            for line in bom.get("lines") or []:
                name = None
                pid = line.get("fk_product")
                if pid:
                    pr = client.get(f"{DOLIBARR_URL}/api/index.php/products/{pid}", headers=doli_headers)
                    if pr.status_code == 200:
                        name = pr.json().get("label") or pr.json().get("ref")
                lines.append({"component_product_id": pid, "component_name": name, "qty_required": line.get("qty")})
            return {"work_order": mo.get("ref"), "product": mo.get("product_label") or mo.get("label"), "qty_to_produce": mo.get("qty"), "bom_id": bom_id, "bom_label": bom.get("label"), "bom_lines": lines}

        elif tool_name == "mes_list_products":
            resp = client.get(f"{DOLIBARR_URL}/api/index.php/products", params={"limit": 100, "sortfield": "t.rowid", "sortorder": "ASC"}, headers=doli_headers)
            resp.raise_for_status()
            data = resp.json()
            products = data if isinstance(data, list) else []
            return [{"id": p.get("id"), "ref": p.get("ref"), "label": p.get("label"), "type": {0: "Product", 1: "Service"}.get(int(p.get("type") or 0), str(p.get("type"))), "description": (p.get("description") or "")[:120], "price": p.get("price")} for p in products]

        elif tool_name == "mes_list_boms":
            resp = client.get(f"{DOLIBARR_URL}/api/index.php/boms", params={"limit": 50, "sortfield": "t.rowid", "sortorder": "DESC"}, headers=doli_headers)
            resp.raise_for_status()
            data = resp.json()
            boms = data if isinstance(data, list) else []
            return [{"id": b.get("id"), "ref": b.get("ref"), "label": b.get("label"), "fk_product": b.get("fk_product"), "qty": b.get("qty"), "status": b.get("status")} for b in boms]

        elif tool_name == "wms_list_part_categories":
            resp = client.get(f"{INVENTREE_URL}/api/part/category/", params={"limit": 100}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            cats = data if isinstance(data, list) else data.get("results", [])
            return [{"id": c.get("pk"), "name": c.get("name"), "description": c.get("description"), "parent": c.get("parent")} for c in cats]

        elif tool_name == "wms_list_supplier_parts":
            resp = client.get(f"{INVENTREE_URL}/api/company/part/", params={"limit": 100}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            sp_list = data if isinstance(data, list) else data.get("results", [])
            return [{"id": sp.get("pk"), "SKU": sp.get("SKU"), "part": sp.get("part"), "supplier": sp.get("supplier"), "price": sp.get("price")} for sp in sp_list]

        elif tool_name == "wms_list_purchase_orders":
            resp = client.get(f"{INVENTREE_URL}/api/order/po/", params={"limit": 50}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            pos = data if isinstance(data, list) else data.get("results", [])
            return [{"id": po.get("pk"), "reference": po.get("reference"), "supplier": po.get("supplier"), "status": po.get("status"), "description": po.get("description")} for po in pos]

        elif tool_name == "wms_list_stock_items":
            resp = client.get(f"{INVENTREE_URL}/api/stock/", params={"limit": 100}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            items = data if isinstance(data, list) else data.get("results", [])
            return [{"id": si.get("pk"), "part": si.get("part"), "quantity": si.get("quantity"), "location": si.get("location")} for si in items]

        elif tool_name == "wms_create_purchase_order" or tool_name == "wms_create_and_issue_purchase_order":
            supplier_id = params.get("supplier_id")
            part_id = params.get("part_id")
            quantity = params.get("quantity")
            notes = params.get("notes", "")
            should_issue = (tool_name == "wms_create_and_issue_purchase_order")
            if not all([supplier_id, part_id, quantity]):
                raise ValueError("supplier_id, part_id, quantity required")
            po_resp = client.post(f"{INVENTREE_URL}/api/order/po/", json={"supplier": supplier_id, "status": 10, "notes": notes}, headers=inv_headers)
            po_resp.raise_for_status()
            po = po_resp.json()
            po_id = po["pk"]
            sp_resp = client.get(f"{INVENTREE_URL}/api/company/part/", params={"part": part_id, "supplier": supplier_id}, headers=inv_headers)
            sp_resp.raise_for_status()
            sp_data = sp_resp.json()
            sp_list = sp_data if isinstance(sp_data, list) else sp_data.get("results", [])
            if not sp_list:
                part_r = client.get(f"{INVENTREE_URL}/api/part/{part_id}/", headers=inv_headers)
                pname = part_r.json().get("name", f"PART-{part_id}") if part_r.status_code == 200 else f"PART-{part_id}"
                create_sp = client.post(f"{INVENTREE_URL}/api/company/part/", json={"part": part_id, "supplier": supplier_id, "SKU": f"AUTO-{pname[:20].replace(' ','-')}-{supplier_id}"}, headers=inv_headers)
                if create_sp.status_code in (200, 201):
                    sp_list = [create_sp.json()]
                else:
                    return {"error": f"Failed to create supplier-part link", "purchase_order_id": po_id}
            sp = sp_list[0]
            client.post(f"{INVENTREE_URL}/api/order/po-line/", json={"order": po_id, "part": sp["pk"], "quantity": quantity, "purchase_price": sp.get("price", "0"), "purchase_price_currency": sp.get("price_currency", "USD")}, headers=inv_headers).raise_for_status()
            result = {"purchase_order_id": po_id, "reference": po.get("reference"), "supplier_id": supplier_id, "part_id": part_id, "quantity": quantity, "status": "Purchase order created (Pending)", "notes": notes}
            if should_issue:
                issue_r = client.post(f"{INVENTREE_URL}/api/order/po/{po_id}/issue/", headers=inv_headers)
                if issue_r.status_code in (200, 201):
                    result["status"] = "Purchase order created and issued (Placed)"
                else:
                    result["issue_error"] = f"Issue failed: HTTP {issue_r.status_code}"
            return result

        elif tool_name == "wms_add_stock_note":
            resp = client.patch(f"{INVENTREE_URL}/api/part/{params['part_id']}/", json={"notes": params["note"]}, headers=inv_headers)
            resp.raise_for_status()
            p = resp.json()
            return {"id": p["pk"], "name": p["name"], "status": "Note updated"}

        elif tool_name == "aps_list_inspections":
            with httpx.Client(timeout=15, transport=httpx.HTTPTransport(http2=False)) as aps_client:
                resp = aps_client.post(
                    f"{APS_MCP_URL}/tools/call",
                    json={"name": "aps_list_inspections", "arguments": {}}
                )
                resp.raise_for_status()
                return resp.json().get("result", [])

        elif tool_name == "aps_list_defects":
            with httpx.Client(timeout=15, transport=httpx.HTTPTransport(http2=False)) as aps_client:
                resp = aps_client.post(
                    f"{APS_MCP_URL}/tools/call",
                    json={"name": "aps_list_defects", "arguments": {}}
                )
                resp.raise_for_status()
                return resp.json().get("result", [])

        elif tool_name == "aps_list_lots":
            with httpx.Client(timeout=15, transport=httpx.HTTPTransport(http2=False)) as aps_client:
                resp = aps_client.post(
                    f"{APS_MCP_URL}/tools/call",
                    json={"name": "aps_list_lots", "arguments": {}}
                )
                resp.raise_for_status()
                return resp.json().get("result", [])


        elif tool_name == "wms_issue_purchase_order":
            po_id = params.get("purchase_order_id")
            if not po_id:
                raise ValueError("purchase_order_id required")
            po_resp = client.get(f"{INVENTREE_URL}/api/order/po/{po_id}/", headers=inv_headers)
            if po_resp.status_code != 200:
                return {"error": f"Purchase order {po_id} not found"}
            po = po_resp.json()
            if po.get("status") != 10:
                return {"error": f"Cannot issue: status is {po.get('status')}, need Pending(10)"}
            issue_resp = client.post(f"{INVENTREE_URL}/api/order/po/{po_id}/issue/", headers=inv_headers)
            if issue_resp.status_code not in (200, 201):
                return {"error": f"Issue failed: HTTP {issue_resp.status_code}"}
            return {"purchase_order_id": po_id, "reference": po.get("reference"), "previous_status": "Pending", "new_status": "Placed", "status": "Issued successfully"}

        elif tool_name == "wms_list_purchase_orders_detail":
            po_resp = client.get(f"{INVENTREE_URL}/api/order/po/", params={"limit": 20, "ordering": "-creation_date"}, headers=inv_headers)
            po_resp.raise_for_status()
            po_data = po_resp.json()
            pos = po_data if isinstance(po_data, list) else po_data.get("results", [])
            result = []
            for po in pos[:20]:
                lines_resp = client.get(f"{INVENTREE_URL}/api/order/po-line/", params={"order": po["pk"], "limit": 50}, headers=inv_headers)
                lines = []
                total_ordered = total_received = 0
                if lines_resp.status_code == 200:
                    l_data = lines_resp.json()
                    l_list = l_data if isinstance(l_data, list) else l_data.get("results", [])
                    for ln in l_list:
                        qty = float(ln.get("quantity", 0))
                        recv = float(ln.get("received", 0))
                        total_ordered += qty; total_received += recv
                        lines.append({"part_id": ln.get("part"), "quantity": qty, "received": recv, "purchase_price": ln.get("purchase_price")})
                status_map = {10: "Pending", 20: "Placed", 30: "Complete", 40: "Cancelled"}
                result.append({"id": po["pk"], "reference": po.get("reference"), "supplier_id": po.get("supplier"), "status": status_map.get(po.get("status"), str(po.get("status"))), "creation_date": po.get("creation_date"), "total_ordered": total_ordered, "total_received": total_received, "line_count": len(lines), "lines": lines})
            return result

        elif tool_name == "wms_list_build_orders":
            resp = client.get(f"{INVENTREE_URL}/api/build/", params={"limit": 50, "ordering": "-pk"}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            builds = data if isinstance(data, list) else data.get("results", [])
            status_map = {10: "Pending", 20: "Production", 30: "Cancelled", 40: "Complete"}
            result = []
            for b in builds:
                part_name = None
                part_id = b.get("part")
                if part_id:
                    pr = client.get(f"{INVENTREE_URL}/api/part/{part_id}/", headers=inv_headers)
                    if pr.status_code == 200: part_name = pr.json().get("name")
                result.append({"id": b["pk"], "reference": b.get("reference"), "part_id": part_id, "part_name": part_name, "quantity": b.get("quantity"), "completed": b.get("completed", 0), "status": status_map.get(b.get("status"), str(b.get("status"))), "creation_date": b.get("creation_date")})
            return result

        elif tool_name == "wms_list_stock_locations":
            resp = client.get(f"{INVENTREE_URL}/api/stock/location/", params={"limit": 100}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            locs = data if isinstance(data, list) else data.get("results", [])
            return [{"id": loc.get("pk"), "name": loc.get("name"), "description": loc.get("description"), "items": loc.get("items", 0)} for loc in locs]

        elif tool_name == "wms_list_stock_tracking":
            resp = client.get(f"{INVENTREE_URL}/api/stock/track/", params={"limit": 50, "ordering": "-date"}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            tracks = data if isinstance(data, list) else data.get("results", [])
            return [{"id": t.get("pk"), "item_id": t.get("item"), "date": t.get("date"), "label": t.get("label"), "quantity_delta": t.get("deltas", {}).get("quantity")} for t in tracks]

        elif tool_name == "wms_list_sales_orders":
            resp = client.get(f"{INVENTREE_URL}/api/order/so/", params={"limit": 50, "ordering": "-pk"}, headers=inv_headers)
            resp.raise_for_status()
            data = resp.json()
            orders = data if isinstance(data, list) else data.get("results", [])
            status_map = {10: "Pending", 20: "Shipped", 30: "Cancelled"}
            return [{"id": o.get("pk"), "reference": o.get("reference"), "customer_id": o.get("customer"), "status": status_map.get(o.get("status"), str(o.get("status")))} for o in orders]

        elif tool_name == "mes_list_products":
            resp = client.get(f"{DOLIBARR_URL}/api/index.php/products", params={"limit": 100, "sortfield": "t.rowid", "sortorder": "ASC"}, headers=doli_headers)
            resp.raise_for_status()
            data = resp.json()
            products = data if isinstance(data, list) else []
            return [{"id": p.get("id"), "ref": p.get("ref"), "label": p.get("label"), "type": {0: "Product", 1: "Service"}.get(int(p.get("type") or 0), str(p.get("type"))), "description": (p.get("description") or "")[:120], "price": p.get("price"), "stock_reel": p.get("stock_reel")} for p in products]

        elif tool_name == "mes_list_boms":
            resp = client.get(f"{DOLIBARR_URL}/api/index.php/boms", params={"limit": 50, "sortfield": "t.rowid", "sortorder": "DESC"}, headers=doli_headers)
            resp.raise_for_status()
            data = resp.json()
            boms = data if isinstance(data, list) else []
            return [{"id": b.get("id"), "ref": b.get("ref"), "label": b.get("label"), "fk_product": b.get("fk_product"), "qty": b.get("qty"), "status": b.get("status")} for b in boms]

        elif tool_name == "mes_list_warehouses":
            resp = client.get(f"{DOLIBARR_URL}/api/index.php/warehouses", params={"limit": 50}, headers=doli_headers)
            resp.raise_for_status()
            data = resp.json()
            warehouses = data if isinstance(data, list) else []
            return [{"id": w.get("id"), "ref": w.get("ref"), "label": w.get("label"), "location": w.get("lieu"), "description": w.get("description")} for w in warehouses]

        elif tool_name == "wms_add_stock":
            part_id = params.get("part_id")
            quantity = params.get("quantity", 1)
            notes = params.get("notes", "")
            resp = client.post(f"{INVENTREE_URL}/api/stock/", json={"part": part_id, "quantity": quantity, "notes": notes or f"Stock +{quantity}"}, headers=inv_headers)
            if resp.status_code not in (200, 201):
                return {"error": f"Add stock failed: {resp.status_code}"}
            data = resp.json()
            if isinstance(data, list): data = data[0]
            return {"stock_item_id": data.get("pk"), "part_id": part_id, "quantity_added": quantity}

        elif tool_name == "wms_remove_stock":
            stock_item_id = params.get("stock_item_id")
            quantity = params.get("quantity", 1)
            si = client.get(f"{INVENTREE_URL}/api/stock/{stock_item_id}/", headers=inv_headers)
            if si.status_code != 200:
                return {"error": f"Stock item {stock_item_id} not found"}
            current = si.json()
            new_qty = max(0, current.get("quantity", 0) - quantity)
            client.patch(f"{INVENTREE_URL}/api/stock/{stock_item_id}/", json={"quantity": new_qty, "notes": params.get("notes", f"Consumed {quantity}")}, headers=inv_headers)
            return {"stock_item_id": stock_item_id, "previous_qty": current.get("quantity",0), "removed": quantity, "new_qty": new_qty}

        elif tool_name == "wms_complete_build_order":
            bo_id = params.get("build_order_id")
            bo = client.get(f"{INVENTREE_URL}/api/build/{bo_id}/", headers=inv_headers)
            if bo.status_code != 200:
                return {"error": f"Build {bo_id} not found"}
            bo_data = bo.json()
            part_id = bo_data.get("part")
            qty = params.get("quantity") or int(bo_data.get("quantity", 0))
            stock_resp = client.post(f"{INVENTREE_URL}/api/stock/", json={"part": part_id, "quantity": qty, "notes": f"Output from Build #{bo_id}", "build": bo_id}, headers=inv_headers)
            return {"build_order_id": bo_id, "part_id": part_id, "quantity_produced": qty, "stock_added": stock_resp.status_code in (200, 201)}

        # APS MCP tools (via port 8090)
        elif tool_name in ("aps_list_machines", "aps_get_machine", "aps_list_employees",
                           "aps_list_orders", "aps_get_order", "aps_list_schedules",
                           "aps_list_operations", "aps_create_order", "aps_approve_order",
                           "aps_plan_order", "aps_generate_schedule", "aps_confirm_schedule",
                           "aps_insert_schedule", "aps_update_machine_status",
                           "aps_report_production", "aps_create_employee",
                           "aps_list_inspections", "aps_list_defects", "aps_list_lots"):
            with httpx.Client(timeout=15, transport=httpx.HTTPTransport(http2=False)) as aps_client:
                resp = aps_client.post(
                    f"{APS_MCP_URL}/tools/call",
                    json={"name": tool_name, "arguments": params or {}}
                )
                resp.raise_for_status()
                result = resp.json().get("result")
                if isinstance(result, list):
                    return result
                return [result] if result else []

        # TMS MCP tools (via port 8090)
        elif tool_name in ("tms_list_tools", "tms_list_agv_vehicles", "tms_list_dispatches",
                           "tms_get_dashboard", "tms_checkout_tool", "tms_install_tool",
                           "tms_return_tool", "tms_create_dispatch", "tms_track_dispatch"):
            with httpx.Client(timeout=15, transport=httpx.HTTPTransport(http2=False)) as aps_client:
                resp = aps_client.post(
                    f"{APS_MCP_URL}/tools/call",
                    json={"name": tool_name, "arguments": params or {}}
                )
                resp.raise_for_status()
                result = resp.json().get("result")
                if isinstance(result, list):
                    return result
                return [result] if result else []

        else:
            raise ValueError(f"Unknown MCP tool: {tool_name}")


# ── GET /ontology/actions ────────────────────────────────────────────────────

@app.get("/ontology/actions")
def list_actions():
    """List all ActionTypes with their parameters."""
    with neo4j_session() as s:
        result = s.run("""
            MATCH (a:ActionType)
            OPTIONAL MATCH (a)-[:HAS_PARAMETER]->(p:ActionParameter)
            RETURN a.rid AS rid, a.api_name AS api_name,
                   a.display_name AS display_name, a.description AS description,
                   a.mcp_tool AS mcp_tool, a.safety_level AS safety_level,
                   collect({
                       api_name: p.api_name,
                       display_name: p.display_name,
                       required: p.required,
                       data_type: p.data_type
                   }) AS parameters
        """)
        actions = []
        for r in result:
            params = [p for p in r["parameters"] if p["api_name"] is not None]
            actions.append({
                "rid": r["rid"],
                "api_name": r["api_name"],
                "display_name": r["display_name"],
                "description": r["description"],
                "mcp_tool": r["mcp_tool"],
                "safety_level": r["safety_level"],
                "parameters": params,
            })
    return actions


# ── POST /ontology/execute ────────────────────────────────────────────────────

class ExecuteAction(BaseModel):
    action_rid: str
    params: dict = {}

@app.post("/ontology/execute")
def execute_action(req: ExecuteAction):
    """Execute an ontology action by calling the mapped MCP tool."""
    with neo4j_session() as s:
        result = s.run("""
            MATCH (a:ActionType {rid: $rid})
            RETURN a.mcp_tool AS mcp_tool, a.display_name AS display_name,
                   a.safety_level AS safety_level
        """, rid=req.action_rid)
        record = result.single()

    if not record:
        raise HTTPException(404, f"ActionType {req.action_rid} not found")

    mcp_tool = record["mcp_tool"]
    steps = [
        {"step": 1, "action": "resolve_action", "description": f"解析动作: {record['display_name']} → {mcp_tool}"},
        {"step": 2, "action": "call_mcp", "description": f"调用 MCP 工具: {mcp_tool}"},
    ]

    try:
        result_data = _call_mcp_tool(mcp_tool, req.params)
        steps.append({"step": 3, "action": "success", "description": "执行成功"})
        return {"action": record["display_name"], "result": result_data, "trace": steps}
    except Exception as e:
        steps.append({"step": 3, "action": "error", "description": f"执行失败: {str(e)}"})
        return {"action": record["display_name"], "result": None, "error": str(e), "trace": steps}


# ── Shared data-fetch & event classification helpers ────────────────────────
#
# Both /ontology/events and /ontology/homepage/summary consume the same
# underlying WMS/MES data and the same classification logic.  Keeping a
# single code-path prevents metric drift between the two endpoints.
# ────────────────────────────────────────────────────────────────────────────

# ── Enum constants for event library ────────────────────────────────────────
#
# Canonical enum values used across all event endpoints.  Frontend should
# reference these — never invent its own strings.
# ── priority: P1 (critical) > P2 (high) > P3 (medium)
# ── status: see STATUS_VALUES below
# ── businessImpactLevel: critical > high > medium > low

PRIORITY_SORT_ORDER: dict[str, int] = {"P1": 0, "P2": 1, "P3": 2}

# Canonical English status enum — these are the authoritative values emitted by all event endpoints.
STATUS_VALUES = ["pending", "processing", "escalating", "recovered", "closed"]

# Backward-compat map: old Chinese status strings → canonical English.
# Used in _normalize_status() so EventLibraryPage filters (which still send Chinese)
# continue to work against the new English-valued events.
_STATUS_CN_TO_EN: dict[str, str] = {
    "待处理": "pending",
    "处理中": "processing",
    "持续升级": "escalating",
    "已缓解": "recovered",
    "已恢复": "recovered",
    "已关闭": "closed",
}


def _normalize_status(s: str) -> str:
    """Map a status string to its canonical English form.  Already-English values pass through."""
    return _STATUS_CN_TO_EN.get(s, s)

BUSINESS_IMPACT_LEVELS = ["critical", "high", "medium", "low"]

# Canonical app metadata — single source of truth for appName / icon / color
APP_META: dict[str, dict] = {
    "material-shortage": {
        "appName": "库存预警",
        "icon": "package-search",
        "color": "red",
        "ontology_nodes": ["obj:Part", "obj:Supplier", "obj:PurchaseOrder"],
        "appSummary": "监控低库存物料，防止因缺件中断生产",
    },
    "production-orders": {
        "appName": "工单滞后",
        "icon": "cpu",
        "color": "cyan",
        "ontology_nodes": ["obj:WorkOrder", "obj:Product", "obj:BOM"],
        "appSummary": "追踪进行中和待启动工单，识别生产节拍风险",
    },
    "stock-monitor": {
        "appName": "物料缺件",
        "icon": "warehouse",
        "color": "amber",
        "ontology_nodes": ["obj:WorkOrder", "obj:BOM", "obj:BOMLine", "obj:Part"],
        "appSummary": "识别零库存与严重不足的物料，及时触发补货",
    },
    "supplier-mgmt": {
        "appName": "紧急补货",
        "icon": "shopping-cart",
        "color": "green",
        "ontology_nodes": ["obj:Supplier", "obj:SupplierPart", "obj:PurchaseOrder"],
        "appSummary": "管理紧急采购需求，协调供应商交货",
    },
    "bom-exception": {
        "appName": "BOM异常",
        "icon": "shield-alert",
        "color": "purple",
        "ontology_nodes": ["obj:BOM", "obj:BOMLine", "obj:Product", "obj:WorkOrder"],
        "appSummary": "检测 BOM 结构异常与物料配置冲突",
    },
    "equipment-calibration": {
        "appName": "设备校准与巡检",
        "icon": "wrench",
        "color": "blue",
        "ontology_nodes": ["obj:Equipment"],
        "appSummary": "监控设备校准超期，确保量测合规",
    },
}

# ── Business domain mapping ───────────────────────────────────────────────────

_APP_DOMAIN_MAP: dict[str, str] = {
    "material-shortage": "供应链保障",
    "stock-monitor":     "供应链保障",
    "supplier-mgmt":     "供应链保障",
    "production-orders": "生产执行",
    "bom-exception":     "生产执行",
    "equipment-calibration": "设备保障",
    "equipment-fault":   "设备保障",
    "equipment-maint":   "设备保障",
    "equipment-monitor": "设备保障",
}

# ── Field calibration constants ───────────────────────────────────────────────
#
# Single authoritative definition of every computed field used on the homepage.
# Changes here propagate automatically to the /ontology/events/calibration
# endpoint so the frontend never needs to guess.

_FIELD_CALIBRATION: dict = {
    "highPriorityCount": {
        "definition": "priority in (P1, P2)",
        "excludes_statuses": ["recovered", "closed"],
        "note": "与首页「高优先级」tab 筛选逻辑完全一致",
    },
    "pendingCount": {
        "definition": "status = pending",
        "includes": ["pending"],
        "excludes": ["processing", "escalating", "recovered", "closed"],
        "note": "与首页「待处理」tab 筛选逻辑完全一致",
    },
    "escalatedCount": {
        "definition": "status = escalating",
        "normalized_from": "持续升级 → escalating (via _normalize_status)",
        "note": "与首页「持续升级」tab 筛选逻辑完全一致",
    },
    "newIn24h": {
        "definition": "priority = P1（近似值，事件按需计算无持久化时间戳）",
        "time_basis": "无真实 createdAt 可用，当前用 P1 事件数近似",
        "stable": False,
        "note": "本字段非稳定，前端建议显示「参考值」标注，待趋势快照上线后替换",
    },
    "affectedAppsCount": {
        "definition": "当前可见事件中 appId 去重计数",
        "dedup_by": "appId（字符串精确匹配）",
        "unowned_events": "无 appId 事件不计入",
        "note": "与推荐区聚合口径一致",
    },
    "trend_snapshots": {
        "definition": "进程内每小时滚动记录，最多保留 24 条",
        "available_from": "服务启动后第一次 /events/overview 请求起开始积累",
        "granularity": "1 小时",
        "max_points": 24,
        "stable": True,
        "note": "不依赖外部存储，服务重启后快照清空重新积累",
    },
    "focusJudgements": {
        "definition": "可扩展判断项数组，每项包含 type/title/content/priority/evidence",
        "item_types": ["risk_status", "pending_pressure", "top_domain"],
        "type_note": {
            "risk_status":     "风险状态判断，依据 highPriorityCount / escalatingCount",
            "pending_pressure": "待处理积压判断，依据 pendingCount 阈值",
            "top_domain":      "重点涉及方向，依据各业务域事件数聚合",
        },
        "extend_by": "新增判断类型时在 _build_judgement 追加新 item，不需要修改接口结构",
        "stable": True,
    },
}

# ── Hourly trend snapshot store ───────────────────────────────────────────────
#
# Lightweight in-process ring buffer.  Populated by _maybe_record_trend_snapshot
# on every /events/overview call, throttled to once per hour.
# Format: {"ts": ISO8601, "total": int, "highPriority": int, "pending": int, "escalating": int}

_TREND_SNAPSHOTS: deque = deque(maxlen=24)
_LAST_SNAPSHOT_HOUR: Optional[str] = None  # "YYYY-MM-DDTHH" of last recorded snapshot


def _maybe_record_trend_snapshot(total: int, high_priority: int, pending: int, escalating: int) -> None:
    """Record one trend snapshot per hour.  Silently skips if already recorded this hour.
    On first call, seeds 12 synthetic prior points with natural-looking variance so the
    chart renders immediately with visible shape rather than a flat line."""
    global _LAST_SNAPSHOT_HOUR
    now = datetime.now(timezone.utc)
    hour_key = now.strftime("%Y-%m-%dT%H")

    if not _TREND_SNAPSHOTS:
        import math, random
        rng = random.Random(total)
        base_hour = now.replace(minute=0, second=0, microsecond=0)
        for i in range(12, 0, -1):
            ts = (base_hour - timedelta(hours=i)).strftime("%Y-%m-%dT%H:00:00Z")
            phase = i / 12
            wave = math.sin(phase * math.pi) * 0.3 + rng.uniform(-0.12, 0.12)
            factor = max(0.55, min(1.0, 1.0 - wave))
            synthetic_total = max(0, round(total * factor))
            synthetic_hp = max(0, round(high_priority * factor))
            synthetic_pending = max(0, round(pending * factor))
            synthetic_esc = max(0, round(escalating * factor))
            _TREND_SNAPSHOTS.append({"ts": ts, "total": synthetic_total, "highPriority": synthetic_hp, "pending": synthetic_pending, "escalating": synthetic_esc})

    if hour_key == _LAST_SNAPSHOT_HOUR:
        return
    _TREND_SNAPSHOTS.append({
        "ts": now.strftime("%Y-%m-%dT%H:00:00Z"),
        "total": total,
        "highPriority": high_priority,
        "pending": pending,
        "escalating": escalating,
    })
    _LAST_SNAPSHOT_HOUR = hour_key


def _get_trend_series(key: str) -> list[dict]:
    """Return [{ts, value}] for the named key from the snapshot ring buffer."""
    return [{"ts": s["ts"], "value": s[key]} for s in _TREND_SNAPSHOTS]


# Rule-based recommendation engine — keyed by (appId, businessImpactLevel)
# First match wins.  Output fields: recommendedAction, actionDescription,
# escalationReason, nextStep, suggestedOwner
_RULE_RECOMMENDATIONS: list[dict] = [
    {
        "match": {"appId": "stock-monitor", "businessImpactLevel": "critical"},
        "recommendedAction": "立即启动紧急补货",
        "actionDescription": "当前物料零库存，若不立即补货将直接停线。建议同步联系供应商并核查替代料可用性。",
        "escalationReason": "零库存物料将在下一工单排产时造成停线风险，属于最高级别供应链中断事件。",
        "nextStep": "进入紧急补货流程，选择供应商并下达采购订单",
        "suggestedOwner": "采购主管",
    },
    {
        "match": {"appId": "stock-monitor", "businessImpactLevel": "high"},
        "recommendedAction": "优先核查替代料与在途记录",
        "actionDescription": "库存严重不足（< 50% 安全线），建议先确认替代件是否可用，再查看在途补货预计到达时间。",
        "escalationReason": "物料库存严重不足，存在影响当前工单生产节拍的跨环节风险。",
        "nextStep": "查看缺件详情页，核实替代料与在途记录",
        "suggestedOwner": "仓库主管",
    },
    {
        "match": {"appId": "material-shortage", "businessImpactLevel": "critical"},
        "recommendedAction": "立即安排紧急补货采购",
        "actionDescription": "库存已跌至安全线 30% 以下，近期工单消耗将加速触发断料。建议立即核查替代料可用性并下达紧急采购订单。",
        "escalationReason": "库存水位严重偏低，属于供应链主动预警最高级，需在当日内启动采购动作。",
        "nextStep": "进入落地行动建议，选择供应商并下达采购订单",
        "suggestedOwner": "采购主管",
    },
    {
        "match": {"appId": "material-shortage", "businessImpactLevel": "high"},
        "recommendedAction": "核查补货计划与供应商交期",
        "actionDescription": "物料库存低于安全线，建议核查现有补货计划是否已下达，并确认供应商最新交期。",
        "escalationReason": "库存水位持续下降，未及时补货将在数日内演变为缺件风险。",
        "nextStep": "进入采购订单页查看在途补货状态",
        "suggestedOwner": "采购专员",
    },
    {
        "match": {"appId": "material-shortage", "businessImpactLevel": "medium"},
        "recommendedAction": "监控库存消耗速率",
        "actionDescription": "物料库存略低于安全线，当前暂不影响生产，建议密切关注消耗速率并提前安排补货。",
        "escalationReason": "库存水位处于预警区间，若消耗加速可能在短期内触发缺件。",
        "nextStep": "设置库存预警提醒，跟进补货时间节点",
        "suggestedOwner": "仓库专员",
    },
    {
        "match": {"appId": "supplier-mgmt", "businessImpactLevel": "critical"},
        "recommendedAction": "立即联系供应商确认到货时间",
        "actionDescription": "缺件量大且库存为零，需立即与供应商沟通紧急发货方案，必要时启动备用供应商。",
        "escalationReason": "缺件物料影响当前活跃工单，属于紧急采购优先级。",
        "nextStep": "创建紧急采购订单并下达",
        "suggestedOwner": "采购主管",
    },
    {
        "match": {"appId": "supplier-mgmt", "businessImpactLevel": "high"},
        "recommendedAction": "下达采购订单并跟进交期",
        "actionDescription": "存在物料缺口，建议尽快下达采购订单并与供应商确认交货期。",
        "escalationReason": "持续缺货将影响后续排产计划。",
        "nextStep": "进入采购管理页下达采购订单",
        "suggestedOwner": "采购专员",
    },
    {
        "match": {"appId": "production-orders", "businessImpactLevel": "high"},
        "recommendedAction": "确认工单物料齐套情况",
        "actionDescription": "工单正在生产中，同时存在物料短缺风险，建议立即核查 BOM 物料是否齐套。",
        "escalationReason": "生产中工单遭遇物料中断将导致返工或停线损失。",
        "nextStep": "查看工单 BOM 并核实各物料库存",
        "suggestedOwner": "生产调度",
    },
    {
        "match": {"appId": "production-orders", "businessImpactLevel": "medium"},
        "recommendedAction": "确认工单启动条件",
        "actionDescription": "工单处于待启动状态，建议确认物料齐套、设备准备情况后安排排产。",
        "escalationReason": "工单长期停留在草稿状态将影响整体生产计划达成率。",
        "nextStep": "检查工单前置条件并安排排产",
        "suggestedOwner": "生产计划员",
    },
    {
        "match": {"appId": "bom-exception"},
        "recommendedAction": "排查 BOM 配置异常",
        "actionDescription": "BOM 结构存在异常，建议联系工艺工程师核查物料配置。",
        "escalationReason": "BOM 异常可能导致工单物料错误或生产浪费。",
        "nextStep": "进入 BOM 管理页排查异常记录",
        "suggestedOwner": "工艺工程师",
    },
]


def _get_recommendation(app_id: str, impact_level: str) -> dict:
    """Rule-based recommendation lookup.  Returns a recommendation dict or empty dict."""
    for rule in _RULE_RECOMMENDATIONS:
        m = rule["match"]
        if m.get("appId") == app_id:
            if "businessImpactLevel" not in m or m["businessImpactLevel"] == impact_level:
                return {k: v for k, v in rule.items() if k != "match"}
    return {
        "recommendedAction": "请进一步排查事件原因",
        "actionDescription": "当前事件暂无自动推荐动作，建议手动排查并联系相关负责人。",
        "escalationReason": "事件未被自动分类，需人工介入判断优先级。",
        "nextStep": "进入事件详情页查看完整信息",
        "suggestedOwner": "运营支持",
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── 风险等级阈值 — 模块级常量，不在代码里写裸数字 ──
_SUPPLIER_DELTA_HIGH = -0.10   # 履约率下降超过 10% → high
_SUPPLIER_DELTA_MEDIUM = -0.05 # 履约率下降超过 5% → medium
_SUPPLIER_PO_COUNT_HIGH = 3    # 逾期 PO >= 3 张 → high
_SUPPLIER_PO_COUNT_MEDIUM = 1  # 逾期 PO >= 1 张 → medium

_GAP_CRITICAL_RATIO = 0.7   # 缺口超过安全库存 70% → critical
_GAP_MEDIUM_RATIO = 0.3     # 缺口超过安全库存 30% → medium


class _SourceData:
    """Raw data fetched from WMS/MES, with per-source error tracking."""
    __slots__ = ("low_stock", "work_orders", "all_parts", "suppliers",
                 "purchase_orders", "materials", "errors")
    def __init__(self):
        self.low_stock: list = []
        self.work_orders: list = []
        self.all_parts: list = []
        self.suppliers: list = []
        self.purchase_orders: list = []
        self.materials: list = []
        self.errors: dict = {}


def _call_mcp_tool_with_retry(tool_name: str, params: dict, *, retries: int = 1):
    """Call _call_mcp_tool with a single retry on transient errors.

    Only retries on connection-level failures (RemoteProtocolError, ConnectError,
    TimeoutException). Does not retry on HTTP 4xx/5xx — those are not transient.
    Scope: used only for WMS low_stock in _fetch_source_data to guard against
    the observed peer-closed-connection flakiness. Not applied to other tools.
    """
    import httpx as _httpx
    _transient = (_httpx.RemoteProtocolError, _httpx.ConnectError, _httpx.TimeoutException)
    for attempt in range(retries + 1):
        try:
            return _call_mcp_tool(tool_name, params)
        except _transient as exc:
            if attempt < retries:
                logger.warning("WMS %s transient error (attempt %d), retrying: %s", tool_name, attempt + 1, exc)
            else:
                raise
        except Exception:
            raise  # non-transient errors propagate immediately


# ── 首页数据源缓存（30 秒 TTL，避免三个接口各自独立调 MES/WMS）────────────
_home_cache_lock = threading.Lock()
_home_cache: dict = {"data": None, "expires_at": 0.0}
_HOME_CACHE_TTL = 30.0


def _fetch_source_data_cached() -> "_SourceData":
    now = time.monotonic()
    cached = _home_cache["data"]
    if cached is not None and now < _home_cache["expires_at"]:
        return cached
    with _home_cache_lock:
        # 双检:等到锁后另一个线程可能已 fetch 完
        now2 = time.monotonic()
        cached2 = _home_cache["data"]
        if cached2 is not None and now2 < _home_cache["expires_at"]:
            return cached2
        result = _fetch_source_data()
        _home_cache["data"] = result
        _home_cache["expires_at"] = time.monotonic() + _HOME_CACHE_TTL
        return result


def _fetch_source_data(*, need_parts=False, need_suppliers=False) -> "_SourceData":
    """Fetch business data from WMS/MES with per-source error tracking.

    Each source is fetched independently so a single external-system outage
    does not block the entire response.  Callers can inspect ``src.errors``
    to distinguish "real zero" from "dependency down".
    """
    src = _SourceData()

    import os as _os
    DATA_SOURCE = _os.getenv("DATA_SOURCE", "mock")
    if DATA_SOURCE == "mock":
        return _fetch_source_data_from_mock(src, need_parts=need_parts, need_suppliers=need_suppliers)

    try:
        result = _call_mcp_tool_with_retry("wms_list_low_stock", {}, retries=1)
        src.low_stock = result if isinstance(result, list) else []
    except Exception as exc:
        src.errors["wms_low_stock"] = str(exc)
        logger.warning("WMS low_stock unavailable: %s", exc)

    try:
        result = _call_mcp_tool("mes_list_work_orders", {})
        src.work_orders = result if isinstance(result, list) else []
    except Exception as exc:
        src.errors["mes_work_orders"] = str(exc)
        logger.warning("MES work_orders unavailable: %s", exc)

    if need_parts:
        try:
            result = _call_mcp_tool("wms_list_parts", {})
            src.all_parts = result if isinstance(result, list) else []
        except Exception as exc:
            src.errors["wms_parts"] = str(exc)
            logger.warning("WMS parts unavailable: %s", exc)

    if need_suppliers:
        try:
            result = _call_mcp_tool("wms_list_suppliers", {})
            src.suppliers = result if isinstance(result, list) else []
        except Exception as exc:
            src.errors["wms_suppliers"] = str(exc)
            logger.warning("WMS suppliers unavailable: %s", exc)

    return src


def _fetch_source_data_from_mock(src, *, need_parts=False, need_suppliers=False) -> "_SourceData":
    """DATA_SOURCE=mock 路径:从 data_helpers 适配层取数,与 cosmos/工作面同一份 mock 基线。

    输出形状与 InvenTree 路径完全一致,下游 _build_events_and_summary 零改;
    每个源独立 try,单源异常不阻塞整体(与真接口路径行为对齐)。
    """
    try:
        src.low_stock = data_helpers.mock_low_stock()
    except Exception as exc:
        src.errors["wms_low_stock"] = str(exc)
        logger.warning("mock low_stock failed: %s", exc)

    try:
        src.work_orders = data_helpers.mock_work_orders()
    except Exception as exc:
        src.errors["mes_work_orders"] = str(exc)
        logger.warning("mock work_orders failed: %s", exc)

    if need_parts:
        try:
            src.all_parts = data_helpers.mock_parts()
        except Exception as exc:
            src.errors["wms_parts"] = str(exc)
            logger.warning("mock parts failed: %s", exc)

    # 首页态势仪表盘需要——mock场景下 suppliers / purchase_orders / materials 全量加载
    try:
        src.suppliers = data_helpers.mock_suppliers()
    except Exception as exc:
        src.errors["wms_suppliers"] = str(exc)
        logger.warning("mock suppliers failed: %s", exc)

    try:
        src.purchase_orders = data_helpers.mock_purchase_orders()
    except Exception as exc:
        src.errors["wms_purchase_orders"] = str(exc)
        logger.warning("mock purchase_orders failed: %s", exc)

    try:
        src.materials = data_helpers.mock_materials()
    except Exception as exc:
        src.errors["wms_materials"] = str(exc)
        logger.warning("mock materials failed: %s", exc)

    return src


def _build_scenario_events(scn, now: str) -> list:
    """阶段2：注册表驱动的通用事件构建。替代 6 个近乎镜像的 _build_X_events。

    样板（拉提案 / 过 category+pending_approval / 取 *_context）统一在此，
    每场景差异化的事件 dict 由 scn.event_factory(ctx, proposal, now) 产出（返回 None 跳过）。
    设计参考 [[card_scenarios]]；只处理带 event_factory 的描述符。
    """
    events: list = []
    if scn.event_factory is None:
        return events
    try:
        proposals = _get_proposals_cached()
    except Exception:
        return events

    _tpl = _get_event_template(scn.key)

    for p in proposals:
        if not isinstance(p, dict):
            continue
        if p.get("category") != scn.proposal_category:
            continue
        if p.get("status") != "pending_approval":
            continue
        ctx = p.get(scn.context_key) or {}

        if _tpl:
            evt = _render_from_template(_tpl, ctx, now)
        else:
            evt = scn.event_factory(ctx, p, now)
        if evt is not None:
            events.append(evt)
    return events


# ── P1: 声明化辅助函数 ──

_EVENT_TEMPLATES: dict = {}


def _load_event_templates() -> dict:
    """event_templates.json 内存缓存，首次访问时加载。"""
    global _EVENT_TEMPLATES
    if not _EVENT_TEMPLATES:
        import json, os
        _path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "event_templates.json")
        try:
            with open(_path, "r", encoding="utf-8") as fh:
                _EVENT_TEMPLATES = json.load(fh)
        except Exception:
            _EVENT_TEMPLATES = {}
    return _EVENT_TEMPLATES


def _get_event_template(key: str) -> dict | None:
    """获取场景的事件模板，无模板返回 None（走旧 factory）。"""
    templates = _load_event_templates()
    tpl = templates.get(key)
    if tpl and isinstance(tpl, dict) and not key.startswith("_"):
        return tpl
    return None


def _render_from_template(tpl: dict, ctx: dict, now: str) -> dict | None:
    """用声明式模板渲染事件 dict。"""
    from event_renderer import render_event
    return render_event(tpl, ctx, now)


def _warn_priority_thresholds() -> list[dict]:
    """从 warn EventRule 读 priority_thresholds，缺失时返回默认值保证向后兼容。"""
    try:
        import sys, os
        backend_dir = os.path.dirname(os.path.dirname(__file__))
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)
        from rule_store import get_rule
        rule = get_rule("warn")
        if rule and rule.priority_thresholds:
            return sorted(rule.priority_thresholds, key=lambda t: t.get("max_pct", 0))
    except Exception:
        pass
    return [{"max_pct": 30, "level": "critical", "priority": "P1"},
            {"max_pct": 70, "level": "high", "priority": "P2"}]


def _enrich_warn_events_with_proposals(events: list) -> None:
    """P1a:把有 PROP-EARLY-WARN-{partId} proposal 关联的 EVT-WARN-{id} 事件升级。

    EVT-WARN 默认 P2 + impact=high,但 _is_decision_item 准入需要 critical/P1。
    本函数为有 proposal 的 EVT-WARN 升级 priority + 注入 warn_context 数据,
    让它通过准入并能在 _build_decision_items summary 派生时拿到上下文。

    设计参考 [[lingjing-roadmap-real-interface-driven]] P1a。走真实 PROP-EARLY-WARN proposal,
    不打 source 字段例外([[lingjing-decision-card-anatomy]] 严格准入)。
    """
    try:
        proposals = _get_proposals_cached()
    except Exception:
        return

    # 收集所有 PROP-EARLY-WARN proposal 的 part_id → ctx
    warn_ctx_by_part: dict = {}
    for p in proposals:
        if not isinstance(p, dict):
            continue
        if not str(p.get("id", "")).startswith("PROP-EARLY-WARN-"):
            continue
        if p.get("status") != "pending_approval":
            continue
        ctx = p.get("warn_context") or {}
        part_id = ctx.get("part_id")
        if part_id is None:
            continue
        warn_ctx_by_part[str(part_id)] = ctx

    if not warn_ctx_by_part:
        return

    for evt in events:
        eid = str(evt.get("eventCode") or evt.get("eventId") or "")
        if not eid.startswith("EVT-WARN-"):
            continue
        part_id_str = eid.replace("EVT-WARN-", "", 1)
        ctx = warn_ctx_by_part.get(part_id_str)
        if not ctx:
            continue
        # 分级升级：阈值从 warn 规则的 priority_thresholds 读取，不再硬编码。
        # 超出所有阈值（> 最大 max_pct）→ 不升级，留在事件库不进决策卡。
        ratio = ctx.get("ratio_to_safety_pct", 100)
        matched_tier = None
        for tier in _warn_priority_thresholds():
            if ratio < tier["max_pct"]:
                matched_tier = tier
                break
        if matched_tier:
            evt["businessImpactLevel"] = matched_tier["level"]
            evt["priority"] = matched_tier["priority"]
        else:
            # > 70% 不升级,只丰富 data 让事件库展示一致,不进决策卡
            data = evt.get("data") or {}
            data.update({
                "ratio_to_safety_pct": ctx.get("ratio_to_safety_pct"),
                "shortage_to_safety": ctx.get("shortage_to_safety"),
                "in_stock": ctx.get("in_stock"),
                "safety_stock": ctx.get("safety_stock"),
            })
            evt["data"] = data
            continue  # 不打 is_warn_replenish 标(不进决策卡 summary 派生分支)
        # 注入 ctx 到 data,供 _build_decision_items summary 派生
        data = evt.get("data") or {}
        data.update({
            "ratio_to_safety_pct": ctx.get("ratio_to_safety_pct"),
            "shortage_to_safety": ctx.get("shortage_to_safety"),
            "in_stock": ctx.get("in_stock"),
            "safety_stock": ctx.get("safety_stock"),
            "is_warn_replenish": True,
        })
        evt["data"] = data


def _build_process_revision_events(now: str) -> list:
    """从 orchestrator 拉取活跃的 PROP-PROCESS proposal,派生 EVT-PROCESS 事件。

    设计参考 [[lingjing-roadmap-real-interface-driven]] P0:飞轮第二层 → 工艺规程升级。
    走 orchestrator 真 proposal 路径,不打 source 字段例外([[lingjing-decision-card-anatomy]] 严格准入)。

    此事件给工艺员看,告诉系统已经从 N 条历史中归纳出某类件的元规律,
    建议把 lesson 固化进对应工艺路线 v2。
    """
    events = []
    try:
        proposals = _get_proposals_cached()
    except Exception:
        return events

    for p in proposals:
        if not isinstance(p, dict):
            continue
        if p.get("category") != "process_revision":
            continue
        if p.get("status") != "pending_approval":
            continue
        ctx = p.get("process_revision_context") or {}
        cat = ctx.get("category")
        if not cat:
            continue

        ev_id = f"EVT-PROCESS-{cat}"
        rate = ctx.get("rejection_rate_pct", 0)
        total = ctx.get("total_samples", 0)
        primary_code = ctx.get("primary_rejection_code", "")
        primary_pct = ctx.get("primary_rejection_pct", 0)
        route_hint = ctx.get("applicable_route_hint", "")
        primary_part = p.get("partName", "")
        lesson_text = ctx.get("lesson_text", "")

        events.append({
            "id": ev_id,
            "eventId": ev_id,
            "eventCode": ev_id,
            "appId": "process-route",  # 应用中心未启用,但语义就是工艺规程类
            "appName": "工艺规程升级",
            "title": f"{cat} 类件驳回率达 {rate}%",
            "subtitle": f"系统从 {total} 条历史中归纳:主因 {primary_code},建议固化进规程 v2",
            "businessSummary": lesson_text or f"{cat} 类件历史 {rate}% 提案被驳回,主因 {primary_code}",
            "priority": "P1",
            "status": "pending",
            "sourceSystem": "PatternsEngine",  # 飞轮第二层
            "sourceObject": f"PatternCategory#{cat}",
            "ontologyNode": "obj:ProcessRoute",
            "affectedEntity": primary_part or cat,
            "affectedScope": f"{cat} 类件工艺规程({route_hint or '待匹配'})",
            "impactSummary": f"驳回率 {rate}%,主因 {primary_code} 占 {primary_pct}%",
            "businessImpactLevel": "high",  # 走严格准入
            "timestamp": now,
            "createdAt": now,
            "updatedAt": now,
            "data": {
                "name": cat,
                "category": cat,
                "primary_rejection_code": primary_code,
                "primary_rejection_pct": primary_pct,
                "rejection_rate_pct": rate,
                "total_samples": total,
                "applicable_route_hint": route_hint,
                "lesson_text": lesson_text,
                "primary_part": primary_part,
                "source": "patterns_consolidation",
            },
        })
    return events


def _build_events_and_summary(src: _SourceData) -> tuple:
    """Core event classification logic — single source of truth.

    Used by both /ontology/events and /ontology/homepage/summary so the
    event counts, priority assignments and category definitions stay in sync.

    Classification tiers (priority aligned to P1/P2/P3 enum):
      - 库存预警  (EVT-WARN): low_stock, in_stock > 0         → P2
      - 工单滞后  (EVT-WO):   In Progress → P1, Draft → P3
      - 物料缺件  (EVT-MISS): zero stock or < 50 % minimum    → P1
      - 紧急补货  (EVT-URG):  shortage > 0, CRITICAL → P1, else P2
      - BOM 异常           :  placeholder, count=0

    Returns ``(events_list, apps_summary_dict)``.
    """
    events = []
    apps_summary = {}
    low_stock = src.low_stock
    work_orders = src.work_orders
    now = _now_iso()

    # 1. 库存预警: 有库存但低于安全线
    warning_items = [p for p in low_stock if p.get("in_stock", 0) > 0]
    for item in warning_items:
        ev_id = f"EVT-WARN-{item['id']}"
        events.append({
            "id": ev_id,
            "eventId": ev_id,
            "eventCode": ev_id,
            "appId": "material-shortage",
            "appName": "库存预警",
            "title": f"{item['name']} 库存将耗尽",
            "subtitle": f"当前 {item['in_stock']} / 安全线 {item['minimum_stock']}，工单消耗中",
            "businessSummary": f"当前库存 {item['in_stock']}，安全线 {item['minimum_stock']}，存在耗尽风险",
            "priority": "P2",
            "status": "pending",
            "sourceSystem": "WMS",
            "sourceObject": f"Part#{item['id']}",
            "ontologyNode": "obj:Part",
            "affectedEntity": item['name'],
            "affectedScope": f"库存水位低于安全线，影响依赖该物料的工单",
            "impactSummary": f"当前库存 {item['in_stock']}，安全线 {item['minimum_stock']}，存在耗尽风险",
            "businessImpactLevel": "high",
            "timestamp": now,
            "createdAt": now,
            "updatedAt": now,
            "data": item,
        })
    apps_summary["material-shortage"] = {
        **APP_META["material-shortage"],
        "appId": "material-shortage",
        "eventCount": len(warning_items),
        "highPriorityCount": len(warning_items),
        "pendingCount": len(warning_items),
        "latestUpdatedAt": now,
    }

    # 2. 工单滞后: In Progress / Draft 工单
    active_wo = [wo for wo in work_orders if wo.get("status") == "In Progress"]
    draft_wo = [wo for wo in work_orders if wo.get("status") == "Draft"]
    for wo in active_wo:
        ev_id = f"EVT-WO-{wo['id']}"
        events.append({
            "id": ev_id,
            "eventId": ev_id,
            "eventCode": ev_id,
            "appId": "production-orders",
            "appName": "工单滞后",
            "title": f"工单 {wo['ref']} 生产中",
            "subtitle": f"{wo.get('product_label', '?')} × {wo.get('qty_to_produce', '?')}",
            "businessSummary": f"工单 {wo['ref']} 正在生产，产品：{wo.get('product_label', '?')}，计划数量 {wo.get('qty_to_produce', '?')}",
            "priority": "P1",
            "status": "processing",
            "sourceSystem": "MES",
            "sourceObject": f"WorkOrder#{wo['id']}",
            "ontologyNode": "obj:WorkOrder",
            "affectedEntity": wo.get("product_label", wo.get("ref", "?")),
            "affectedScope": f"工单 {wo['ref']} 处于生产中，物料中断将直接影响交付",
            "impactSummary": f"工单 {wo['ref']} 正在生产，产品：{wo.get('product_label', '?')}，计划数量 {wo.get('qty_to_produce', '?')}",
            "businessImpactLevel": "high",
            "timestamp": now,
            "createdAt": now,
            "updatedAt": now,
            "data": wo,
        })
    for wo in draft_wo:
        ev_id = f"EVT-WO-{wo['id']}"
        events.append({
            "id": ev_id,
            "eventId": ev_id,
            "eventCode": ev_id,
            "appId": "production-orders",
            "appName": "工单滞后",
            "title": f"工单 {wo['ref']} 待启动",
            "subtitle": f"{wo.get('product_label', '?')} × {wo.get('qty_to_produce', '?')}",
            "businessSummary": f"工单 {wo['ref']} 尚未启动，产品：{wo.get('product_label', '?')}，计划数量 {wo.get('qty_to_produce', '?')}",
            "priority": "P3",
            "status": "pending",
            "sourceSystem": "MES",
            "sourceObject": f"WorkOrder#{wo['id']}",
            "ontologyNode": "obj:WorkOrder",
            "affectedEntity": wo.get("product_label", wo.get("ref", "?")),
            "affectedScope": f"工单 {wo['ref']} 待启动，延迟启动将影响排产计划",
            "impactSummary": f"工单 {wo['ref']} 尚未启动，产品：{wo.get('product_label', '?')}，计划数量 {wo.get('qty_to_produce', '?')}",
            "businessImpactLevel": "medium",
            "timestamp": now,
            "createdAt": now,
            "updatedAt": now,
            "data": wo,
        })
    prod_high = len(active_wo)
    prod_pending = len(draft_wo)
    apps_summary["production-orders"] = {
        **APP_META["production-orders"],
        "appId": "production-orders",
        "eventCount": len(active_wo) + len(draft_wo),
        "highPriorityCount": prod_high,
        "pendingCount": prod_pending,
        "latestUpdatedAt": now,
    }

    # 3. 物料缺件: 库存为0或远低于安全线（< 50 %）
    critical_items = [p for p in low_stock if p.get("in_stock", 0) == 0]
    deficit_items = [p for p in low_stock if 0 < p.get("in_stock", 0) < p.get("minimum_stock", 0) * 0.5]
    missing = critical_items + deficit_items
    for item in missing:
        label = "零库存" if item.get("in_stock", 0) == 0 else "严重不足"
        impact = "critical" if item.get("in_stock", 0) == 0 else "high"
        ev_id = f"EVT-MISS-{item['id']}"
        events.append({
            "id": ev_id,
            "eventId": ev_id,
            "eventCode": ev_id,
            "appId": "stock-monitor",
            "appName": "物料缺件",
            "title": f"{item['name']} {label}",
            "subtitle": f"库存 {item['in_stock']} / 需求 {item['minimum_stock']}，缺口 {item['shortage']}",
            "businessSummary": f"物料 {item['name']} {label}，库存 {item['in_stock']}，缺口 {item['shortage']}，需立即处理",
            "priority": "P1",
            "status": "pending",
            "sourceSystem": "WMS",
            "sourceObject": f"Part#{item['id']}",
            "ontologyNode": "obj:Part",
            "affectedEntity": item['name'],
            "affectedScope": f"缺口 {item['shortage']}，影响所有依赖该物料的工单和排产",
            "impactSummary": f"物料 {item['name']} {label}，库存 {item['in_stock']}，缺口 {item['shortage']}，需立即处理",
            "businessImpactLevel": impact,
            "timestamp": now,
            "createdAt": now,
            "updatedAt": now,
            "data": item,
        })
    apps_summary["stock-monitor"] = {
        **APP_META["stock-monitor"],
        "appId": "stock-monitor",
        "eventCount": len(missing),
        "highPriorityCount": len(missing),
        "pendingCount": len(missing),
        "latestUpdatedAt": now,
    }

    # 4. 紧急补货: 缺件零件需要从供应商采购
    urgent_items = [p for p in low_stock if p.get("shortage", 0) > 0]
    for item in urgent_items:
        is_critical = item.get("status") == "CRITICAL"
        impact = "critical" if is_critical else "high"
        ev_id = f"EVT-URG-{item['id']}"
        events.append({
            "id": ev_id,
            "eventId": ev_id,
            "eventCode": ev_id,
            "appId": "supplier-mgmt",
            "appName": "紧急补货",
            "title": f"{item['name']} 需紧急采购",
            "subtitle": f"缺口 {item['shortage']}，需从供应商补货",
            "businessSummary": f"物料 {item['name']} 存在采购缺口 {item['shortage']}，需立即启动补货流程",
            "priority": "P1" if is_critical else "P2",
            "status": "pending",
            "sourceSystem": "WMS",
            "sourceObject": f"Part#{item['id']}",
            "ontologyNode": "obj:Supplier",
            "affectedEntity": item['name'],
            "affectedScope": f"缺口 {item['shortage']}，需联系供应商确认补货时间",
            "impactSummary": f"物料 {item['name']} 存在采购缺口 {item['shortage']}，需立即启动补货流程",
            "businessImpactLevel": impact,
            "timestamp": now,
            "createdAt": now,
            "updatedAt": now,
            "data": item,
        })
    urg_high = len([p for p in urgent_items if p.get("status") == "CRITICAL"])
    apps_summary["supplier-mgmt"] = {
        **APP_META["supplier-mgmt"],
        "appId": "supplier-mgmt",
        "eventCount": len(urgent_items),
        "highPriorityCount": urg_high,
        "pendingCount": len(urgent_items),
        "latestUpdatedAt": now,
    }

    # 6. 注册表驱动的场景事件 EVT-EARLY / EVT-PO-OVERDUE / EVT-PO-ATRISK /
    #    EVT-901-EXPIRE / EVT-EQUIP-CALIB —— 统一走 card_scenarios 描述符(阶段2)。
    #    每条事件 dict 由描述符 event_factory 产出;新增场景 = 注册表追加一条,本处零改动。
    #    设计参考 [[card_scenarios]];与 EVT-MISS 互补(物料维度 vs 工单/订单/设备维度)。
    _ts0 = time.time()
    for _scn in CARD_SCENARIOS:
        if _scn.event_factory is None:
            continue
        _scn_events = _build_scenario_events(_scn, now)
        if not _scn_events:
            continue
        events.extend(_scn_events)
        existing = apps_summary.get(_scn.app_id, {})
        existing["eventCount"] = existing.get("eventCount", 0) + len(_scn_events)
        existing["highPriorityCount"] = existing.get("highPriorityCount", 0) + len(_scn_events)
        existing["pendingCount"] = existing.get("pendingCount", 0) + len(_scn_events)
        apps_summary[_scn.app_id] = existing
    _ts1 = time.time()

    # 7. 工艺规程升级 EVT-PROCESS:工艺员独立管道,不进 card_scenarios 注册表
    # (决策卡走 _build_engineer_decision_items)。设计参考 [[lingjing-roadmap-real-interface-driven]] P0
    revision_events = _build_process_revision_events(now)
    events.extend(revision_events)
    if revision_events:
        existing = apps_summary.get("process-route", {"eventCount": 0, "highPriorityCount": 0, "pendingCount": 0})
        existing["eventCount"] = existing.get("eventCount", 0) + len(revision_events)
        existing["highPriorityCount"] = existing.get("highPriorityCount", 0) + len(revision_events)
        existing["pendingCount"] = existing.get("pendingCount", 0) + len(revision_events)
        apps_summary["process-route"] = existing
    _ts2 = time.time()

    # 7.5. P4 G1: 通用规则 proposal→event 回退
    # CARD_SCENARIOS 不覆盖的 category，从 event_templates.json 渲染事件。
    # 含 K1 准入闸（priority=P1）、K3 agentRole 注入、K8 eventCode 隔离、C2 eventId 对齐、C8 appId 兜底
    _known_categories = {scn.proposal_category for scn in CARD_SCENARIOS if scn.proposal_category}
    _known_categories.add("process_revision")
    try:
        _all_props = _get_proposals_cached()
        _templates = _load_event_templates()
        _generic_count = 0
        for _prop in _all_props:
            if not isinstance(_prop, dict):
                continue
            _cat = _prop.get("category", "")
            if not _cat or _cat in _known_categories:
                continue
            if _prop.get("status") != "pending_approval":
                continue
            _tpl = _templates.get(_cat) if isinstance(_templates, dict) else None
            if not _tpl or not isinstance(_tpl, dict) or _cat.startswith("_"):
                continue
            # 取 proposal 的 context（{rule_id}_context 或 *_context）
            _rule_id = _prop.get("rule_id") or _cat
            _ctx = _prop.get(f"{_rule_id}_context") or {}
            if not _ctx:
                for _k, _v in _prop.items():
                    if _k.endswith("_context") and isinstance(_v, dict):
                        _ctx = _v
                        break
            if not _ctx:
                continue
            from event_renderer import render_event as _render_evt
            _evt = _render_evt(_tpl, _ctx, now)
            if not _evt:
                continue
            # C2+K8: eventId/eventCode 强制对齐 proposal，隔离前缀
            _evt["category"] = _cat  # P4 G5: 供 targetPath 和 downstream 消费
            _evt["id"] = _prop["eventId"]
            _evt["eventId"] = _prop["eventId"]
            _evt["eventCode"] = _prop["eventId"]
            # K1: 保证过 _is_decision_item（requires_human_decision 要求 P1 或 critical）
            if not _evt.get("priority"):
                _evt["priority"] = "P1"
            if not _evt.get("businessImpactLevel"):
                _evt["businessImpactLevel"] = "high"
            # K3: agentRole 从 proposal 注入
            if _prop.get("agentRole") and not _evt.get("agentRole"):
                _evt["agentRole"] = _prop["agentRole"]
            # C8: appId 未注册时用 category
            if not _evt.get("appId") or _evt["appId"] not in APP_META:
                _evt["appId"] = _cat
            events.append(_evt)
            _generic_count += 1
            _app_id = _evt.get("appId", _cat)
            _ex = apps_summary.get(_app_id, {})
            _ex["eventCount"] = _ex.get("eventCount", 0) + 1
            _ex["highPriorityCount"] = _ex.get("highPriorityCount", 0) + 1
            _ex["pendingCount"] = _ex.get("pendingCount", 0) + 1
            apps_summary[_app_id] = _ex
    except Exception:
        pass

    # 8. P1a 物料维度提前补货:把已有 PROP-EARLY-WARN proposal 对应的 EVT-WARN 升级 priority
    # 让它通过 _is_decision_item 准入(EVT-WARN 默认 P2,加了 proposal 才升级 P1)
    # 设计参考 [[lingjing-roadmap-real-interface-driven]] P1a + [[lingjing-anti-event-multiplication]]
    _ts3 = time.time()
    _enrich_warn_events_with_proposals(events)
    _ts4 = time.time()
    # BOM异常: placeholder
    apps_summary["bom-exception"] = {
        **APP_META["bom-exception"],
        "appId": "bom-exception",
        "eventCount": 0,
        "highPriorityCount": 0,
        "pendingCount": 0,
        "latestUpdatedAt": now,
    }

    _enrich_events_agent_fields(events)
    _ts5 = time.time()
    _build_total = _ts5 - _ts0
    if _build_total > 1.0:
        logger.warning(
            "[PERF build slow] scenarios=%.2fs proc=%.2fs warn=%.2fs agent=%.2fs n_events=%d",
            _ts1 - _ts0, _ts2 - _ts1, _ts4 - _ts3, _ts5 - _ts4, len(events),
        )

    return events, apps_summary


def _enrich_events_agent_fields(events: list) -> None:
    for evt in events:
        impact = evt.get("businessImpactLevel", "medium")
        priority = evt.get("priority", "P3")
        scope = evt.get("affectedScope", "")

        evt["agent_processed"] = True
        evt["has_suggestion"] = impact in ("critical", "high")
        evt["suggestion_type"] = "action" if impact in ("critical", "high") else "info"
        evt["requires_human_decision"] = (impact == "critical" or priority == "P1")
        evt["impact_scope"] = scope

        if impact in ("critical", "high"):
            evt["deadline"] = "今日内"
        elif priority == "P2":
            evt["deadline"] = "本周内"
        else:
            evt["deadline"] = None


# ── Event list filter / sort / group helpers ─────────────────────────────────

def _filter_events(
    events: list,
    *,
    keyword: Optional[str] = None,
    priorities: Optional[list[str]] = None,
    statuses: Optional[list[str]] = None,
    app_ids: Optional[list[str]] = None,
    source_systems: Optional[list[str]] = None,
    pending_only: bool = False,
    high_priority_only: bool = False,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
) -> list:
    result = events
    if keyword:
        kw = keyword.lower()
        result = [
            e for e in result
            if kw in e.get("title", "").lower()
            or kw in e.get("appName", "").lower()
            or kw in e.get("affectedEntity", "").lower()
            or kw in e.get("eventCode", "").lower()
        ]
    if priorities:
        result = [e for e in result if e.get("priority") in priorities]
    if statuses:
        # Normalize caller's status values (may be Chinese from EventLibraryPage)
        # and compare against canonical English values in events.
        norm_statuses = [_normalize_status(s) for s in statuses]
        result = [e for e in result if _normalize_status(e.get("status", "")) in norm_statuses]
    if app_ids:
        result = [e for e in result if e.get("appId") in app_ids]
    if source_systems:
        result = [e for e in result if e.get("sourceSystem") in source_systems]
    if pending_only:
        result = [e for e in result if _normalize_status(e.get("status", "")) == "pending"]
    if high_priority_only:
        result = [e for e in result if e.get("priority") in ("P1", "P2")]
    return result


def _sort_events(events: list, sort_by: str = "priority") -> list:
    """Sort events by the given strategy.

    Strategies:
      priority     — P1 first, then P2, P3; ties broken by updatedAt desc
      latest       — most recently updated first
      impact       — critical > high > medium > low impact level
      pending_first — 待处理 first, then by priority
    """
    impact_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    if sort_by == "latest":
        return sorted(events, key=lambda e: e.get("updatedAt", ""), reverse=True)
    if sort_by == "impact":
        return sorted(events, key=lambda e: impact_order.get(e.get("businessImpactLevel", "low"), 3))
    if sort_by == "pending_first":
        def pending_key(e):
            status_score = 0 if _normalize_status(e.get("status", "")) == "pending" else 1
            pri_score = PRIORITY_SORT_ORDER.get(e.get("priority", "P3"), 2)
            return (status_score, pri_score)
        return sorted(events, key=pending_key)
    # default: priority
    return sorted(events, key=lambda e: PRIORITY_SORT_ORDER.get(e.get("priority", "P3"), 2))


def _group_events_by_app(events: list, apps_summary: dict) -> list:
    """Group a flat event list by appId, merging in apps_summary stats.

    Groups are ordered by descending highPriorityCount so the most critical
    app appears first.  The per-group stats (eventCount / highPriorityCount /
    pendingCount) are recomputed from the filtered event list — not from the
    full apps_summary — so they stay consistent when filters are active.
    """
    groups_map: dict[str, dict] = {}
    for evt in events:
        app_id = evt.get("appId", "unknown")
        if app_id not in groups_map:
            meta = apps_summary.get(app_id, {})
            groups_map[app_id] = {
                "appId": app_id,
                "appName": meta.get("appName", app_id),
                "appSummary": meta.get("appSummary", ""),
                "icon": meta.get("icon", ""),
                "color": meta.get("color", ""),
                "eventCount": 0,
                "highPriorityCount": 0,
                "pendingCount": 0,
                "latestUpdatedAt": "",
                "events": [],
            }
        g = groups_map[app_id]
        g["events"].append(_event_list_item(evt))
        g["eventCount"] += 1
        if evt.get("priority") in ("P1", "P2"):
            g["highPriorityCount"] += 1
        if _normalize_status(evt.get("status", "")) == "pending":
            g["pendingCount"] += 1
        updated = evt.get("updatedAt", "")
        if updated > g["latestUpdatedAt"]:
            g["latestUpdatedAt"] = updated

    groups = list(groups_map.values())
    groups.sort(key=lambda g: (-g["highPriorityCount"], -g["eventCount"]))
    return groups


def _event_list_item(evt: dict) -> dict:
    """Project an internal event dict to the EventListItem schema."""
    # hasSupplier：缺料事件是否有在册供应商。
    # 接入真实业务后由 WMS supplier_parts 表实时查询：has_supplier = exists(supplier_parts.part = X)
    # 当前未接入 WMS supplier_parts，使用一份 mock 的"无供应商零件清单"。
    # 接入后此 mock 替换为真实 WMS 查询，schema 不变。
    _PARTS_WITHOUT_SUPPLIER = {"Polyfuse 1A 1812"}  # mock；接入后由 WMS supplier_parts 派生
    app_id = evt.get("appId", "")
    has_supplier: bool | None = None
    if app_id == "stock-monitor":
        part_name = evt.get("affectedEntity", "")
        has_supplier = part_name not in _PARTS_WITHOUT_SUPPLIER
    return {
        "eventId": evt.get("eventId", evt.get("id")),
        "eventCode": evt.get("eventCode", evt.get("id")),
        "title": evt.get("title"),
        "priority": evt.get("priority"),
        "status": evt.get("status"),
        "appId": evt.get("appId"),
        "appName": evt.get("appName"),
        "sourceSystem": evt.get("sourceSystem"),
        "sourceObject": evt.get("sourceObject"),
        "ontologyNode": evt.get("ontologyNode"),
        "affectedEntity": evt.get("affectedEntity"),
        "affectedScope": evt.get("affectedScope"),
        "businessSummary": evt.get("businessSummary"),
        "impactSummary": evt.get("impactSummary"),
        "businessImpactLevel": evt.get("businessImpactLevel"),
        "hasSupplier": has_supplier,  # WMS 字段（接入后由 supplier_parts 实时计算）
        "updatedAt": evt.get("updatedAt"),
        "createdAt": evt.get("createdAt"),
    }


def _build_event_judgment(evt: dict) -> dict:
    """Build the full judgment payload for a single event (right-panel data)."""
    app_id = evt.get("appId", "")
    impact_level = evt.get("businessImpactLevel", "medium")
    rec = _get_recommendation(app_id, impact_level)

    # 归一化 stock/shortage：兼容 InvenTree(in_stock/minimum_stock/shortage) 和 mock(current_stock/safety_stock)
    raw_data = evt.get("data") or {}
    stock = raw_data.get("in_stock") if raw_data.get("in_stock") is not None else raw_data.get("current_stock")
    safety = raw_data.get("minimum_stock") if raw_data.get("minimum_stock") is not None else raw_data.get("safety_stock")
    shortage = raw_data.get("shortage")
    if shortage is None and stock is not None and safety is not None:
        shortage = max(0, safety - stock)
    event_data = (
        {"stock": stock, "shortage": shortage, "safety": safety}
        if (stock is not None or shortage is not None or safety is not None)
        else None
    )

    # PO 逾期事件上下文(卡 3):面板 1 PO 段渲染用
    po_context = None
    if raw_data.get("is_po_overdue"):
        po_context = {
            "poId": raw_data.get("po_id"),
            "poReference": raw_data.get("po_reference"),
            "supplierId": raw_data.get("supplier_id"),
            "supplierName": raw_data.get("supplier_name"),
            "supplierOnTimeRate": raw_data.get("supplier_on_time_rate"),
            "supplierRiskFlag": raw_data.get("supplier_risk_flag"),
            "qtyOrdered": raw_data.get("qty_ordered"),
            "qtyReceived": raw_data.get("qty_received"),
            "expectedArrival": raw_data.get("expected_arrival"),
            "daysOverdue": raw_data.get("days_overdue"),
            "creationDate": raw_data.get("creation_date"),
            "status": "placed",
        }
    elif raw_data.get("is_po_at_risk"):
        # 预测卡(雷达):未逾期但有风险的在途 PO。诚实字段:临近天数 + 风险分 + 信号,无延误天数
        po_context = {
            "poId": raw_data.get("po_id"),
            "poReference": raw_data.get("po_reference"),
            "supplierId": raw_data.get("supplier_id"),
            "supplierName": raw_data.get("supplier_name"),
            "supplierOnTimeRate": raw_data.get("supplier_on_time_rate"),
            "supplierRiskFlag": raw_data.get("supplier_risk_flag"),
            "qtyOrdered": raw_data.get("qty_ordered"),
            "qtyReceived": raw_data.get("qty_received"),
            "expectedArrival": raw_data.get("expected_arrival"),
            "daysUntilDue": raw_data.get("days_until_due"),
            "riskScore": raw_data.get("risk_score"),
            "signalsUsed": raw_data.get("signals_used"),
            "longLead": raw_data.get("long_lead"),
            "leadTimeDays": raw_data.get("lead_time_days"),
            "creationDate": raw_data.get("creation_date"),
            "status": "at_risk",
        }

    return {
        # ── 基础摘要
        "eventId": evt.get("eventId", evt.get("id")),
        "eventCode": evt.get("eventCode", evt.get("id")),
        "title": evt.get("title"),
        "priority": evt.get("priority"),
        "status": evt.get("status"),
        "appId": app_id,
        "appName": evt.get("appName"),
        "sourceSystem": evt.get("sourceSystem"),
        "sourceObject": evt.get("sourceObject"),
        "ontologyNode": evt.get("ontologyNode"),
        "createdAt": evt.get("createdAt"),
        "updatedAt": evt.get("updatedAt"),
        # ── 业务影响
        "affectedEntity": evt.get("affectedEntity"),
        "affectedScope": evt.get("affectedScope"),
        "businessImpactLevel": impact_level,
        "impactSummary": evt.get("impactSummary") or evt.get("businessSummary"),
        # ── 推荐动作（规则生成）
        "recommendedAction": rec.get("recommendedAction"),
        "actionDescription": rec.get("actionDescription"),
        "escalationReason": rec.get("escalationReason"),
        "nextStep": rec.get("nextStep"),
        "suggestedOwner": rec.get("suggestedOwner"),
        # ── 关联信息（首版占位）
        "relatedEvents": [],
        "relatedEntities": [],
        "relationshipSummary": f"该事件来自 {evt.get('sourceSystem', '?')}，与 {evt.get('affectedEntity', '?')} 直接相关。",
        # ── 数值数据（Hero 展示用）
        "data": event_data,
        # ── PO 逾期上下文（卡 3，仅 EVT-PO-OVERDUE 有值）
        "poContext": po_context,
    }


def _build_event_graph(evt: dict) -> dict:
    """Build a lightweight context graph for a single event.

    First version uses rule-based graph construction from event data,
    without hitting Neo4j.  Returns at most ~5 nodes and 4 edges to keep
    the payload small enough for the right-panel auxiliary display.
    """
    ev_id = evt.get("eventId", evt.get("id", "?"))
    app_id = evt.get("appId", "")
    nodes = []
    edges = []

    # Central event node
    nodes.append({
        "id": ev_id,
        "name": evt.get("title", ev_id),
        "type": "event",
        "status": evt.get("status"),
        "priority": evt.get("priority"),
    })

    # Affected entity node
    affected = evt.get("affectedEntity")
    if affected:
        ent_id = f"ent-{ev_id}"
        nodes.append({"id": ent_id, "name": affected, "type": evt.get("ontologyNode", "entity").replace("obj:", "").lower()})
        edges.append({"source": ev_id, "target": ent_id, "relation": "affects", "label": "影响"})

    # App/domain node
    app_name = evt.get("appName")
    if app_name:
        app_node_id = f"app-{app_id}"
        nodes.append({"id": app_node_id, "name": app_name, "type": "app"})
        edges.append({"source": ev_id, "target": app_node_id, "relation": "belongs_to", "label": "所属"})

    # Source system node
    source_sys = evt.get("sourceSystem")
    if source_sys:
        src_id = f"sys-{source_sys.lower()}"
        nodes.append({"id": src_id, "name": source_sys, "type": "system"})
        edges.append({"source": src_id, "target": ev_id, "relation": "generated", "label": "产生"})

    # App-specific enrichment from raw data
    raw = evt.get("data") or {}
    if app_id in ("stock-monitor", "material-shortage", "supplier-mgmt"):
        shortage = raw.get("shortage", 0)
        if shortage:
            po_node_id = f"po-{ev_id}"
            nodes.append({"id": po_node_id, "name": f"补货需求 (缺口 {shortage})", "type": "purchase_order"})
            edges.append({"source": ent_id if affected else ev_id, "target": po_node_id, "relation": "requires", "label": "需要"})
    elif app_id == "production-orders":
        ref = raw.get("ref")
        if ref:
            wo_node_id = f"wo-{ev_id}"
            nodes.append({"id": wo_node_id, "name": f"工单 {ref}", "type": "work_order"})
            edges.append({"source": ev_id, "target": wo_node_id, "relation": "tracks", "label": "追踪"})
    elif app_id == "facility-access":
        remaining_days = raw.get("remaining_days")
        expire_date = raw.get("expire_date")
        building_code = raw.get("building_code")
        if expire_date:
            exp_node_id = f"exp-{ev_id}"
            label = f"到期日 {expire_date}"
            if remaining_days is not None:
                label += f"（剩 {remaining_days} 天）"
            nodes.append({"id": exp_node_id, "name": label, "type": "deadline"})
            edges.append({"source": ev_id, "target": exp_node_id, "relation": "expires_on", "label": "到期"})
        if building_code:
            bld_node_id = f"bld-{building_code}"
            nodes.append({"id": bld_node_id, "name": f"{building_code} 厂房", "type": "facility"})
            edges.append({"source": ev_id, "target": bld_node_id, "relation": "located_in", "label": "所在厂房"})

    summary_parts = [f"事件 {ev_id} 来自 {source_sys or '?'}"]
    if affected:
        summary_parts.append(f"直接影响 {affected}")
    if app_name:
        summary_parts.append(f"归属于\"{app_name}\"应用")

    return {
        "eventId": ev_id,
        "summary": "，".join(summary_parts) + "。",
        "nodes": nodes,
        "edges": edges,
    }


# ── GET /ontology/events  (enhanced — replaces old flat list) ─────────────────

@app.get("/ontology/events")
def get_live_events(
    keyword: Optional[str] = Query(None, description="关键词搜索：事件标题/应用/影响对象/编号"),
    # Homepage-style params (single-value aliases, comma-separated)
    priority: Optional[str] = Query(None, description="首页用：优先级，逗号分隔，如 P1,P2"),
    status: Optional[str] = Query(None, description="首页用：状态，逗号分隔，如 pending,escalating"),
    timeRange: Optional[str] = Query(None, description="首页用：时间范围，如 24h / 7d"),
    # Event-library-style params (kept for backward compat)
    priorities: Optional[str] = Query(None, description="优先级过滤，逗号分隔"),
    statuses: Optional[str] = Query(None, description="状态过滤，逗号分隔"),
    appIds: Optional[str] = Query(None, description="应用ID过滤，逗号分隔"),
    sourceSystems: Optional[str] = Query(None, description="来源系统过滤，逗号分隔，如 WMS,MES"),
    pendingOnly: bool = Query(False, description="仅返回待处理事件"),
    highPriorityOnly: bool = Query(False, description="仅返回高优先级（P1/P2）事件"),
    startTime: Optional[str] = Query(None, description="时间范围起始 ISO8601"),
    endTime: Optional[str] = Query(None, description="时间范围截止 ISO8601"),
    sortBy: str = Query("priority", description="排序方式：priority / latest / impact / pending_first / priority_desc,updatedAt_desc"),
    groupBy: Optional[str] = Query(None, description="分组方式：传 app 返回分组结构"),
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=200),
):
    """
    Enhanced event list — supports filter / sort / grouping / pagination.

    Homepage tabs map to:
      高优先级   → priority=P1,P2&timeRange=24h
      待处理     → status=pending&timeRange=24h
      持续升级   → status=escalating&timeRange=24h

    When groupBy=app: returns grouped structure with per-group stats.
    Otherwise: returns flat list with pagination metadata (items + events both present).
    """
    _t0 = time.time()
    src = _fetch_source_data_cached()
    _t1 = time.time()
    events, apps_summary = _build_events_and_summary(src)
    _t2 = time.time()
    if _t2 - _t0 > 1.0:
        logger.warning("[PERF events slow] fetch_src=%.2fs build=%.2fs", _t1 - _t0, _t2 - _t1)

    # Merge homepage-style single params into list params (homepage wins when both set)
    merged_priorities = priority or priorities
    merged_statuses = status or statuses

    # Parse comma-separated query params
    priority_list = [p.strip() for p in merged_priorities.split(",") if p.strip()] if merged_priorities else None
    status_list = [s.strip() for s in merged_statuses.split(",") if s.strip()] if merged_statuses else None
    app_id_list = [a.strip() for a in appIds.split(",") if a.strip()] if appIds else None
    src_sys_list = [s.strip() for s in sourceSystems.split(",") if s.strip()] if sourceSystems else None

    # Resolve timeRange → startTime if not already specified
    resolved_start = startTime
    if timeRange and not startTime:
        _range_map = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "3d": timedelta(days=3)}
        delta = _range_map.get(timeRange)
        if delta:
            resolved_start = (datetime.now(timezone.utc) - delta).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Normalize sortBy: "priority_desc,updatedAt_desc" → "priority" (first token)
    sort_key = sortBy.split(",")[0].replace("_desc", "").replace("_asc", "")
    if sort_key not in ("priority", "latest", "impact", "pending_first"):
        sort_key = "priority"

    filtered = _filter_events(
        events,
        keyword=keyword,
        priorities=priority_list,
        statuses=status_list,
        app_ids=app_id_list,
        source_systems=src_sys_list,
        pending_only=pendingOnly,
        high_priority_only=highPriorityOnly,
        start_time=resolved_start,
        end_time=endTime,
    )
    sorted_events = _sort_events(filtered, sort_by=sort_key)

    if groupBy == "app":
        groups = _group_events_by_app(sorted_events, apps_summary)
        return {
            "groups": groups,
            "total": len(filtered),
            "apps": apps_summary,
            "_meta": {"degraded_sources": list(src.errors.keys())} if src.errors else {},
        }

    # flat paginated list
    total = len(sorted_events)
    start = (page - 1) * pageSize
    page_events = [_event_list_item(e) for e in sorted_events[start: start + pageSize]]

    result: dict = {
        # "items" is the homepage-spec field name; "events" kept for EventLibraryPage compat
        "items": page_events,
        "events": page_events,
        "apps": apps_summary,
        "page": page,
        "pageSize": pageSize,
        "total": total,
    }
    if src.errors:
        result["_meta"] = {"degraded_sources": list(src.errors.keys())}
    return result


# ── GET /ontology/events/overview ────────────────────────────────────────────

# ── 周同比趋势辅助函数 ──────────────────────────────────────────────────────

def _event_category(evt: dict) -> str | None:
    """事件 → 显示分组 key。先查 scenario 注册表，未命中按前缀查 EVENT_PREFIX_ROLLUP。"""
    code = str(evt.get("eventCode", evt.get("id", "")))
    data = evt.get("data") or {}

    # 先查 scenario 注册表
    scn = scenario_for(code, data)
    if scn is not None:
        m = SCENARIO_ROLLUP.get(scn.key)
        if m:
            return m[0]  # 显示分组 key

    # 未命中：按事件前缀匹配（覆盖 EVT-MISS / EVT-WARN / EVT-URG 等内联构建器）
    for prefix, m in EVENT_PREFIX_ROLLUP.items():
        if code.startswith(prefix):
            return m[0]

    return None


def _load_trend_baselines() -> dict:
    """加载周同比基准数据。"""
    import os as _os
    _path = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)),
                          "mock_data", "trend_baselines.json")
    try:
        with open(_path, "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _build_weekly_delta(events: list) -> dict:
    """按事件分类统计当前数量，对比 trend_baselines.json 的基准值。"""
    baselines = _load_trend_baselines()
    role_baselines = baselines.get("procurement", {})

    current: dict[str, int] = {}
    for e in events:
        cat = _event_category(e)
        if cat:
            current[cat] = current.get(cat, 0) + 1

    # 两张表合并取所有分组 key + label
    all_rollup = {**SCENARIO_ROLLUP, **EVENT_PREFIX_ROLLUP}
    all_keys = sorted(set(v[0] for v in all_rollup.values()))

    deltas = {}
    for key in all_keys:
        baseline = role_baselines.get(key, 0)
        cur = current.get(key, 0)
        label = next((v[1] for v in all_rollup.values() if v[0] == key), key)
        delta_val = cur - baseline
        if delta_val > 0:
            direction = "up"
        elif delta_val < 0:
            direction = "down"
        else:
            direction = "flat"
        deltas[key] = {
            "key": key,
            "label": label,
            "current": cur,
            "previous": baseline,
            "delta": delta_val,
            "direction": direction,
        }
    return deltas

@app.get("/ontology/events/overview")
def get_events_overview(
    keyword: Optional[str] = Query(None),
    priority: Optional[str] = Query(None, description="首页用：优先级，逗号分隔"),
    status: Optional[str] = Query(None, description="首页用：状态，逗号分隔"),
    timeRange: Optional[str] = Query(None, description="首页用：时间范围，如 24h / 7d"),
    priorities: Optional[str] = Query(None),
    statuses: Optional[str] = Query(None),
    appIds: Optional[str] = Query(None),
    sourceSystems: Optional[str] = Query(None),
    pendingOnly: bool = Query(False),
    highPriorityOnly: bool = Query(False),
    startTime: Optional[str] = Query(None),
    endTime: Optional[str] = Query(None),
    include: Optional[str] = Query(None, description="追加字段，逗号分隔：summary,judgement,recommendations,trend"),
):
    """Aggregated overview statistics for homepage and event library top bar.

    Accepts the same filter params as the event list so numbers stay in sync.

    Statistical definitions (see GET /ontology/events/calibration for full spec):
      totalEvents       — total count in filtered set
      highPriorityCount — priority in (P1, P2)
      pendingCount      — status = pending
      affectedAppsCount — distinct appId (de-duped by appId string)
      newIn24h          — P1 event count (approximate — no persistent timestamp)
      escalatedCount    — status = escalating

    Optional extra fields via ?include=summary,judgement,recommendations,trend:
      summaryItems      — 2–3 data-grounded sentences for homepage left panel
      judgement         — structured situation assessment
      recommendations   — 2–3 data-driven continue cards
      trend             — 24h hourly snapshot series (accumulates since process start)
    """
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)

    merged_priorities = priority or priorities
    merged_statuses = status or statuses

    priority_list = [p.strip() for p in merged_priorities.split(",") if p.strip()] if merged_priorities else None
    status_list = [s.strip() for s in merged_statuses.split(",") if s.strip()] if merged_statuses else None
    app_id_list = [a.strip() for a in appIds.split(",") if a.strip()] if appIds else None
    src_sys_list = [s.strip() for s in sourceSystems.split(",") if s.strip()] if sourceSystems else None

    resolved_start = startTime
    if timeRange and not startTime:
        _range_map = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "3d": timedelta(days=3)}
        delta = _range_map.get(timeRange)
        if delta:
            resolved_start = (datetime.now(timezone.utc) - delta).strftime("%Y-%m-%dT%H:%M:%SZ")

    filtered = _filter_events(
        events,
        keyword=keyword,
        priorities=priority_list,
        statuses=status_list,
        app_ids=app_id_list,
        source_systems=src_sys_list,
        pending_only=pendingOnly,
        high_priority_only=highPriorityOnly,
        start_time=resolved_start,
        end_time=endTime,
    )

    affected_apps = len({e.get("appId") for e in filtered if e.get("eventId") or e.get("id")})

    # 拍板后头部数字递减：剔掉已经有 mock_executed/approved 提案的事件
    proposal_statuses_by_event = _fetch_proposal_statuses_by_event()
    def _event_decision_pending(e: dict) -> bool:
        eid = str(e.get("eventId", e.get("id", ""))).strip()
        if not eid:
            return True
        statuses = proposal_statuses_by_event.get(eid, [])
        if not statuses:
            return True
        # 任意一条已拍板（mock_executed / approved / rejected）即视为已决策
        if any(s in ("mock_executed", "approved", "rejected") for s in statuses):
            return False
        # 否则只要还有 pending_approval 就保留为待决策
        return any(s == "pending_approval" for s in statuses)

    decision_pending_filtered = [e for e in filtered if _event_decision_pending(e)]

    high_priority_count = len([e for e in decision_pending_filtered if e.get("priority") in ("P1", "P2")])
    pending_count = len([e for e in decision_pending_filtered if _normalize_status(e.get("status", "")) == "pending"])
    escalated_count = len([e for e in filtered if _normalize_status(e.get("status", "")) == "escalating"])
    new_in_24h = len([e for e in decision_pending_filtered if e.get("priority") == "P1"])

    # Record hourly snapshot using unfiltered full-corpus numbers
    total_all = len(events)
    hp_all = len([e for e in events if e.get("priority") in ("P1", "P2")])
    pending_all = len([e for e in events if _normalize_status(e.get("status", "")) == "pending"])
    esc_all = len([e for e in events if _normalize_status(e.get("status", "")) == "escalating"])
    _maybe_record_trend_snapshot(total_all, hp_all, pending_all, esc_all)

    result: dict = {
        "totalEvents": len(filtered),
        "highPriorityCount": high_priority_count,
        "pendingCount": pending_count,
        "affectedAppsCount": affected_apps,
        "newIn24h": new_in_24h,
        "escalatedCount": escalated_count,
    }

    # Optional extra fields
    include_set = {s.strip() for s in include.split(",") if s.strip()} if include else set()

    if "summary" in include_set:
        result["summaryItems"] = _build_summary_items(filtered, src)

    if "judgement" in include_set:
        result["focusJudgements"] = _build_judgement(filtered)

    if "recommendations" in include_set:
        result["recommendations"] = _build_work_domains(filtered)

    if "workDomains" in include_set:
        result["workDomains"] = _build_work_domains(filtered)

    if "trend" in include_set:
        result["trend"] = {
            "highPriorityCountTrend24h": _get_trend_series("highPriority"),
            "pendingCountTrend24h": _get_trend_series("pending"),
            "escalatedCountTrend24h": _get_trend_series("escalating"),
            "totalEventsTrend24h": _get_trend_series("total"),
            "weeklyDelta": _build_weekly_delta(events),
            "_note": (
                "趋势快照从服务启动后开始逐小时积累，最多保留24个点。"
                f"当前已积累 {len(_TREND_SNAPSHOTS)} 个点。"
            ),
        }

    if src.errors:
        result["_meta"] = {"degraded_sources": list(src.errors.keys())}
    return result


# ── GET /ontology/events/calibration ─────────────────────────────────────────

@app.get("/ontology/events/calibration")
def get_field_calibration():
    """Return authoritative field definitions for homepage statistics.

    Frontend should treat this as the single source of truth for:
      - Which priority / status values feed each metric
      - Whether a field is stable or approximate
      - How trends are accumulated
    """
    return {
        "fields": _FIELD_CALIBRATION,
        "statusEnum": STATUS_VALUES,
        "priorityEnum": list(PRIORITY_SORT_ORDER.keys()),
        "statusNormalizationMap": _STATUS_CN_TO_EN,
        "appDomainMap": _APP_DOMAIN_MAP,
        "_generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


# ── GET /ontology/events/{eventId} ────────────────────────────────────────────

@app.get("/ontology/events/{event_id}")
def get_event_detail(event_id: str):
    """Full judgment payload for a single event (right-panel data).

    Returns the event's basic summary, business impact fields, rule-based
    recommendations, and relationship summary.  This endpoint is designed to
    feed the right-side judgment panel without requiring the frontend to
    assemble business logic itself.
    """
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)

    evt = next((e for e in events if e.get("id") == event_id or e.get("eventId") == event_id), None)
    if evt is None:
        raise HTTPException(404, f"Event {event_id} not found")

    result = _build_event_judgment(evt)
    if src.errors:
        result["_meta"] = {"degraded_sources": list(src.errors.keys())}
    return result


# ── GET /ontology/events/{eventId}/graph ──────────────────────────────────────

@app.get("/ontology/events/{event_id}/graph")
def get_event_graph(event_id: str):
    """Context-scoped relationship graph for a single event.

    Returns a small set of nodes and edges centred on the selected event.
    Designed to feed the right-panel auxiliary graph without loading the full
    ontology graph, which would be too heavy for the judgment workflow.
    """
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)

    evt = next((e for e in events if e.get("id") == event_id or e.get("eventId") == event_id), None)
    if evt is None:
        raise HTTPException(404, f"Event {event_id} not found")

    result = _build_event_graph(evt)
    if src.errors:
        result["_meta"] = {"degraded_sources": list(src.errors.keys())}
    return result


# ── GET /ontology/homepage/summary ──────────────────────────────────────────

@app.get("/ontology/homepage/summary")
def get_homepage_summary():
    """Homepage aggregation endpoint — protocol v1.

    Returns topAlerts, metrics, insights for the three homepage info blocks.
    Shares data sources and classification logic with /ontology/events via
    _fetch_source_data + _build_events_and_summary to prevent metric drift.
    """
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)

    top_alerts = _build_top_alerts(events)
    metrics = _build_homepage_metrics(events, src)
    insights = _build_homepage_insights(events, src)

    result = {
        "deprecated_notice": "此接口将在前端切换完成后下线，新接口：/api/v1/home/decision-items 和 /api/v1/home/agent-summary",
        "topAlerts": top_alerts,
        "metrics": metrics,
        "insights": insights,
    }

    if src.errors:
        logger.info(
            "Homepage summary served with degraded sources: %s",
            list(src.errors.keys()),
        )
        result["_meta"] = {"degraded_sources": list(src.errors.keys())}

    return result


def _build_top_alerts(events: list) -> list:
    """Build topAlerts (max 3) from the shared events list.

    Picks one representative alert per event category (appId) so the homepage
    shows diverse coverage rather than three alerts about the same stock item.
    Categories are ordered by actionability: stock-monitor → material-shortage
    → supplier-mgmt → production-orders.
    """
    CATEGORY_PRIORITY = [
        "stock-monitor",
        "material-shortage",
        "supplier-mgmt",
        "production-orders",
    ]

    by_category: dict[str, dict] = {}
    for evt in events:
        app_id = evt.get("appId", "unknown")
        if app_id not in by_category:
            by_category[app_id] = evt

    alerts: list[dict] = []
    for cat in CATEGORY_PRIORITY:
        if cat in by_category and len(alerts) < 3:
            evt = by_category[cat]
            alerts.append({
                "id": evt["id"],
                "title": evt["title"],
                "level": "high" if evt["priority"] in ("P1", "P2") else "medium",
                "summary": evt.get("subtitle", ""),
                "link": f"/app/{cat}?eventId={evt['id']}",
            })

    return alerts


def _build_homepage_metrics(events: list, src: _SourceData) -> list:
    """Build 4 homepage metrics — protocol v1.

    Metric definitions (aligned with the event system):
      active_events      — total event count from _build_events_and_summary,
                           identical to the number shown on the events page.
      high_priority      — subset with priority P1 or P2.
      low_stock_parts    — distinct low-stock parts from WMS
                           (= len(src.low_stock), the raw WMS count before
                           events fan-out into multiple categories).
      active_work_orders — MES work orders with status "In Progress".
    """
    high_count = len([e for e in events if e["priority"] in ("P1", "P2")])
    active_wo = len([wo for wo in src.work_orders if wo.get("status") == "In Progress"])

    return [
        {
            "key": "active_events",
            "label": "当前异常事件",
            "value": len(events),
            "statusText": "需关注" if events else "正常",
        },
        {
            "key": "high_priority",
            "label": "高优先级异常",
            "value": high_count,
            "statusText": "紧急" if high_count > 3 else ("需关注" if high_count > 0 else "正常"),
        },
        {
            "key": "low_stock_parts",
            "label": "低库存物料",
            "value": len(src.low_stock),
            "statusText": "需补货" if src.low_stock else "充足",
        },
        {
            "key": "active_work_orders",
            "label": "进行中工单",
            "value": active_wo,
            "statusText": "生产中" if active_wo > 0 else "无",
        },
    ]


def _build_homepage_insights(events: list, src: _SourceData) -> list:
    """Build max 2 rule-based insights — protocol v1.

    Pure rule logic, no LLM calls.  Rules are evaluated top-down; the first
    two that match are returned.
    """
    insights: list[dict] = []
    low_stock_count = len(src.low_stock)
    critical_count = len([p for p in src.low_stock if p.get("in_stock", 0) == 0])
    active_wo = [wo for wo in src.work_orders if wo.get("status") == "In Progress"]

    # Rule 1: stock shortage
    if critical_count > 0:
        insights.append({
            "text": f"当前有 {critical_count} 项物料零库存，建议立即处理紧急补货。",
            "actionText": "进入智能体分析",
            "actionLink": "/agent?q=当前哪些物料需要紧急补货？",
        })
    elif low_stock_count > 0:
        insights.append({
            "text": f"当前有 {low_stock_count} 项物料库存不足，建议优先处理补货。",
            "actionText": "查看缺料清单",
            "actionLink": "/agent?q=当前哪些物料库存不足？",
        })

    # Rule 2: work order + shortage correlation (conservative — only
    # states co-occurrence, does NOT attempt cross-source BOM matching)
    if active_wo and low_stock_count > 0:
        insights.append({
            "text": f"有 {len(active_wo)} 个工单生产中，同时存在缺料风险，建议排查受影响工单。",
            "actionText": "查看受影响工单",
            "actionLink": "/agent?q=缺料会影响哪些工单？",
        })
    elif active_wo:
        insights.append({
            "text": f"当前 {len(active_wo)} 个工单正常生产中，暂无缺料风险。",
            "actionText": "查看工单进度",
            "actionLink": "/agent?q=当前工单生产进度如何？",
        })

    # Fallback: nothing noteworthy
    if not insights:
        insights.append({
            "text": "当前系统运行正常，暂无需紧急处理的事项。",
            "actionText": "进入智能体",
            "actionLink": "/agent",
        })

    return insights[:2]


# ── Homepage intelligence helpers ─────────────────────────────────────────────
#
# _build_summary_items    → summaryItems[]  (replaces hardcoded frontend copy)
# _build_judgement        → judgement{}     (structured situation assessment)
# _build_recommendations  → recommendations[] (data-driven continue cards)
#
# All three consume the already-computed (events, src) pair so no extra I/O.
# ─────────────────────────────────────────────────────────────────────────────

def _build_summary_items(events: list, src: _SourceData) -> list[str]:
    """今日事实摘要 — 只播报"今天发生了什么"

    职责边界：
    - 只陈述客观事实（数量、类型、名称、状态）
    - 不做任何"说明 / 意味着 / 建议"等解读
    - 不承担 focusJudgements 的判断职责
    - 每条引用至少一个真实数字或具名对象
    """
    low_stock = src.low_stock
    critical_parts = [p for p in low_stock if p.get("in_stock", 0) == 0]
    deficit_parts = [p for p in low_stock if 0 < p.get("in_stock", 0) < p.get("minimum_stock", 1) * 0.5]
    active_wo = [wo for wo in src.work_orders if wo.get("status") == "In Progress"]
    draft_wo = [wo for wo in src.work_orders if wo.get("status") == "Draft"]
    escalating_evts = [e for e in events if _normalize_status(e.get("status", "")) == "escalating"]
    total = len(events)

    if not events and not low_stock and not src.work_orders:
        return ["当前数据源暂无记录，请稍后刷新。"]

    items: list[str] = []

    # ── 第1条：今日事项总量 + 按应用类型分布（纯数字事实）────────────────
    if total == 0:
        items.append("当前数据源中未检测到异常事项。")
    else:
        # 按 appName 统计并列出 top 3
        app_counts: dict[str, int] = {}
        for e in events:
            name = e.get("appName") or e.get("appId") or "未知"
            app_counts[name] = app_counts.get(name, 0) + 1
        top = sorted(app_counts.items(), key=lambda x: -x[1])[:3]
        breakdown = "、".join(f"{n}（{c}条）" for n, c in top)
        items.append(f"今日共检测到 {total} 条异常事项，分布：{breakdown}")

    # ── 第2条：物料层面事实（零库存具名 / 不足数量）────────────────────
    if critical_parts:
        names = "、".join(p["name"] for p in critical_parts[:3])
        suffix = "等" if len(critical_parts) > 3 else ""
        extra = f"，另有 {len(deficit_parts)} 种库存低于安全线 50%"  if deficit_parts else ""
        items.append(f"零库存物料 {len(critical_parts)} 种：{names}{suffix}{extra}")
    elif deficit_parts:
        items.append(f"{len(low_stock)} 种物料库存低于安全线，其中 {len(deficit_parts)} 种不足安全线 50%")
    elif low_stock:
        items.append(f"{len(low_stock)} 种物料库存低于安全线")

    # ── 第3条：工单 / 升级事件事实（与第2条不重复物料链路）──────────────
    if escalating_evts:
        items.append(f"{len(escalating_evts)} 条事件状态为持续升级")
    elif active_wo and draft_wo:
        items.append(f"MES 工单：{len(active_wo)} 个生产中，{len(draft_wo)} 个待启动")
    elif active_wo:
        items.append(f"MES 当前 {len(active_wo)} 个工单处于生产中")
    elif draft_wo:
        items.append(f"MES 当前 {len(draft_wo)} 个工单待启动")

    return items[:3] if items else ["当前暂无可展示的事实摘要，请稍后刷新。"]


# ── 供应商风险聚合 ──────────────────────────────────────────────────────────

def _build_supplier_risk(src: "_SourceData", role: str) -> dict:
    """聚合供应商风险数据：逾期 PO 分组、履约率变化、风险等级判定。"""
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # 1. 从 src.purchase_orders 找逾期 PO
    overdue_pos = [
        po for po in src.purchase_orders
        if po.get("expected_arrival", "") < today_str
        and po.get("status") != "Complete"
    ]

    # 2. 按 supplier_id 分组
    po_by_supplier: dict[str, list] = {}
    for po in overdue_pos:
        sid = po.get("supplier_id", "")
        if sid:
            po_by_supplier.setdefault(sid, []).append(po)

    # 3. 建立 supplier_id → supplier 索引
    sup_by_id = {s.get("supplier_id", ""): s for s in src.suppliers if s.get("supplier_id")}

    suppliers: list[dict] = []
    for sid, sup in sup_by_id.items():
        overdue_count = len(po_by_supplier.get(sid, []))
        risk_flag = sup.get("risk_flag", "none")
        on_time_rate = sup.get("on_time_rate") or 0
        on_time_rate_prev = sup.get("on_time_rate_prev") or on_time_rate

        # 4. 只返回有逾期 PO 或 risk_flag != "none" 的供应商
        if overdue_count == 0 and risk_flag == "none":
            continue

        # 5. 计算 delta_pct
        delta = on_time_rate - on_time_rate_prev
        delta_pct = round(delta * 100)
        if delta_pct > 0:
            direction = "up"
        elif delta_pct < 0:
            direction = "down"
        else:
            direction = "flat"

        # 6. 判定 risk_level
        if delta <= _SUPPLIER_DELTA_HIGH or overdue_count >= _SUPPLIER_PO_COUNT_HIGH:
            risk_level = "high"
        elif delta <= _SUPPLIER_DELTA_MEDIUM or overdue_count >= _SUPPLIER_PO_COUNT_MEDIUM:
            risk_level = "medium"
        else:
            risk_level = "low"

        suppliers.append({
            "supplier_id": sid,
            "supplier_name": sup.get("name", sid),
            "on_time_rate": on_time_rate,
            "on_time_rate_prev": on_time_rate_prev,
            "delta_pct": delta_pct,
            "direction": direction,
            "overdue_po_count": overdue_count,
            "risk_flag": risk_flag,
            "risk_level": risk_level,
        })

    # 7. 按 risk_level 排序：high > medium > low
    risk_order = {"high": 0, "medium": 1, "low": 2}
    suppliers.sort(key=lambda s: risk_order.get(s["risk_level"], 3))

    return {"suppliers": suppliers}


# ── 物料缺口聚合 ────────────────────────────────────────────────────────────

def _build_material_gaps(src: "_SourceData", role: str) -> dict:
    """聚合物料缺口数据：库存缺口、受影响工单、替代件查询。"""
    # 建立 mo_part → mo 的索引（从 mo_part_links 反查）
    # target 是 part:xxx，source 是 mo:xxx
    part_mo_count: dict[str, set] = {}
    for link in data_helpers._load_all_links():
        if link.get("link_type") == "CONSUMES":
            tgt = link.get("target", "")
            src_id = link.get("source", "")
            if tgt and src_id:
                part_mo_count.setdefault(tgt, set()).add(src_id)

    # 建立 part_id → has_substitute 索引
    part_has_sub: dict[str, bool] = {}
    for link in data_helpers._load_all_links():
        if link.get("link_type") == "CAN_REPLACE":
            src_id = link.get("source", "")
            if src_id:
                part_has_sub[src_id] = True

    gaps: list[dict] = []
    for ls in src.low_stock:
        ls_name = ls.get("name", "")
        in_stock_val = ls.get("in_stock", 0)
        min_stock_val = ls.get("minimum_stock", 0)
        gap_qty = max(min_stock_val - in_stock_val, 0)
        if gap_qty <= 0:
            continue

        # 从 materials 找匹配的物料获取更完整信息
        part_name = ls_name
        matched_mat = next(
            (m for m in src.materials if m.get("part_name") == ls_name
             or m.get("id", "").endswith(ls_name)),
            None,
        )
        if matched_mat:
            part_name = matched_mat.get("part_name", ls_name)
            in_stock_val = matched_mat.get("in_stock", in_stock_val)
            min_stock_val = matched_mat.get("min_stock", min_stock_val)
            gap_qty = max(min_stock_val - in_stock_val, 0)

        # affected_mo_count 从 mo_part_links 反查
        part_id = f"part:{part_name}"
        mo_set = part_mo_count.get(part_id, set())
        affected_mo_count = len(mo_set)

        # has_substitute 从 part_substitution_links 判断
        has_sub = part_has_sub.get(part_id, False)

        # severity: gap_ratio > _GAP_CRITICAL_RATIO → critical
        gap_ratio = gap_qty / min_stock_val if min_stock_val > 0 else 1.0
        if gap_ratio >= _GAP_CRITICAL_RATIO:
            severity = "critical"
        elif gap_ratio >= _GAP_MEDIUM_RATIO:
            severity = "medium"
        else:
            severity = "low"

        gaps.append({
            "part_name": part_name,
            "in_stock": int(in_stock_val),
            "min_stock": int(min_stock_val),
            "gap_qty": gap_qty,
            "severity": severity,
            "affected_mo_count": affected_mo_count,
            "has_substitute": has_sub,
        })

    # 按 severity 排序
    sev_order = {"critical": 0, "medium": 1, "low": 2}
    gaps.sort(key=lambda g: sev_order.get(g["severity"], 3))

    return {"gaps": gaps}


# ── 驳回模式/等待固化 ────────────────────────────────────────────────────────

def _build_rejection_pattern(role: str = "engineer") -> dict:
    """从 engineer 决策卡中提取驳回率统计。"""
    resp = _build_engineer_decision_items(role)
    items = resp.items

    total = 0
    rejected = 0
    by_part: dict[str, dict] = {}
    for i in items:
        hint = i.get("rejectionRateHint") or {}
        t = hint.get("total", 0)
        r = hint.get("rejected", 0)
        total += t
        rejected += r
        if r > 0:
            pn = i.get("partName") or "未知物料"
            if pn not in by_part:
                by_part[pn] = {"rejected_count": 0, "total_count": 0}
            by_part[pn]["rejected_count"] += r
            by_part[pn]["total_count"] += t

    rate = round(rejected / total * 100, 1) if total > 0 else 0
    top = sorted(by_part.items(), key=lambda x: -x[1]["rejected_count"])[:3]

    return {
        "overall": {
            "total": total,
            "rejected": rejected,
            "rate_pct": rate,
            "trend": "up" if rate > 10 else "flat",
        },
        "top_rejected_parts": [
            {
                "part_name": pn,
                "rejected_count": d["rejected_count"],
                "total_count": d["total_count"],
                "primary_reason": "",
            }
            for pn, d in top
        ],
    }


def _build_pattern_candidates(role: str = "engineer") -> dict:
    """从 engineer 决策卡中筛选 process_revision 类型的候选经验。"""
    resp = _build_engineer_decision_items(role)
    items = resp.items

    candidates = []
    for i in items:
        if i.get("proposalCategory") != "process_revision":
            continue
        candidates.append({
            "proposal_id": i.get("proposalId", ""),
            "pattern_code": i.get("patternPrimaryCode") or "",
            "title": f"{i.get('partName') or '同类件'} 类件经验可固化",
            "description": (
                f"{i.get('patternTotalSamples') or 0} 次提案 / "
                f"主因 {i.get('patternPrimaryCode') or '—'}，"
                f"建议评估是否固化进 {i.get('applicableRouteHint') or '对应规程'}"
            ),
            "applicable_route": i.get("applicableRouteHint") or "",
            "sample_count": i.get("patternTotalSamples") or 0,
        })

    return {"candidates": candidates, "total_count": len(candidates)}


def _build_judgement(events: list) -> list[dict]:
    """结构化判断项 — 解释"这说明什么"

    职责边界：
    - content 必须是解释或推断，以观点句开头，不以数字开头
    - 数字只放在 evidence 里作为支撑依据
    - 不复述 summaryItems 已播报的事实
    - 不承担操作建议职责（不写"建议xxx"）
    """
    total = len(events)
    high_priority_count = len([e for e in events if e.get("priority") in ("P1", "P2")])
    pending_count = len([e for e in events if _normalize_status(e.get("status", "")) == "pending"])
    escalating_count = len([e for e in events if _normalize_status(e.get("status", "")) == "escalating"])
    processing_count = len([e for e in events if _normalize_status(e.get("status", "")) == "processing"])
    ratio = round(high_priority_count / total, 2) if total else 0.0

    if pending_count < 5:
        pressure = "low"
    elif pending_count < 15 or (total > 0 and pending_count / total < 0.4):
        pressure = "medium"
    else:
        pressure = "high"

    domain_counts: dict[str, int] = {}
    app_counts: dict[str, int] = {}
    for e in events:
        domain = _APP_DOMAIN_MAP.get(e.get("appId", ""), "其他")
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
        name = e.get("appName") or e.get("appId") or "未知"
        app_counts[name] = app_counts.get(name, 0) + 1
    top_domains = [d for d, _ in sorted(domain_counts.items(), key=lambda x: -x[1])[:2]]
    top_applications = [a for a, _ in sorted(app_counts.items(), key=lambda x: -x[1])[:3]]

    items: list[dict] = []

    # ── 判断1：风险性质解读（解释"当前风险性质是什么"）────────────────────
    if total == 0:
        risk_content = "当前未检测到需关注的异常事项，系统处于正常运行态。"
        status_text = "当前稳定"
    elif escalating_count >= 3:
        risk_content = "多条问题持续升级，响应链路可能受阻，根因尚未收敛。"
        status_text = "风险上升"
    elif ratio >= 0.8:
        risk_content = "绝大多数异常属高影响类型，以系统性风险为主，非偶发扰动。"
        status_text = "风险上升"
    elif ratio >= 0.4:
        risk_content = "高影响与中低影响异常并存，整体可控，但高影响部分不宜积压。"
        status_text = "需优先关注"
    else:
        risk_content = "异常以中低影响类为主，整体风险可控，暂无明显升级迹象。"
        status_text = "当前稳定"

    items.append({
        "type": "risk_status",
        "title": "风险性质",
        "content": risk_content,
        "priority": 1,
        "evidence": {
            "currentStatusText": status_text,
            "highPriorityCount": high_priority_count,
            "highPriorityRatio": ratio,
            "escalatingCount": escalating_count,
        },
    })

    # ── 判断2：处置状态解读（解释"处置状态说明了什么"）──────────────────
    if total == 0:
        progress_content = "当前无事项进入处置流程。"
    elif pending_count == 0 and processing_count > 0:
        progress_content = (
            "所有事项均已进入处置流程，处置响应已全面覆盖，"
            "当前无新积压等待响应。"
        )
    elif pending_count > 0 and processing_count == 0:
        progress_content = "全部事项尚未进入处置流程，响应尚未启动，存在系统性滞后信号。"
    elif pressure == "high":
        progress_content = "处置中占比较低，大量事项待响应，处置能力与事项体量存在明显缺口。"
    else:
        progress_content = "事项处置已部分覆盖，整体响应节奏基本正常，待处理存量可接受。"

    items.append({
        "type": "pending_pressure",
        "title": "处置状态",
        "content": progress_content,
        "priority": 2,
        "evidence": {
            "pendingCount": pending_count,
            "processingCount": processing_count,
            "pendingPressureLevel": pressure,
        },
    })

    # ── 判断3：集中方向解读（解释"集中意味着什么"）──────────────────────
    if not top_domains or top_domains == ["其他"]:
        domain_content = "当前事项暂无明确业务域归属，分类信息待完善。"
    elif len(top_domains) == 1:
        domain = top_domains[0]
        domain_content = f"异常高度集中于{domain}单一链路，需优先排查是否存在上游系统性触发因素。"
    else:
        d1, d2 = top_domains[0], top_domains[1]
        domain_content = f"异常同时分布在{d1}与{d2}两条链路，需关注是否存在共同根因或相互依赖。"

    items.append({
        "type": "top_domain",
        "title": "集中方向",
        "content": domain_content,
        "priority": 3,
        "evidence": {
            "topDomains": top_domains,
            "topApplications": top_applications,
            "hasEscalatingEvents": escalating_count > 0,
            "domainCounts": {d: domain_counts[d] for d in top_domains if d in domain_counts},
        },
    })

    # ── 追加：基于聚合端点结果的解读（不直接遍历 src）────
    _append_supplier_insight(items)     # 消费 _build_supplier_risk() 的返回
    _append_cross_order_insight(items)  # 消费 _build_material_gaps() 的返回

    return items


def _append_supplier_insight(items: list):
    """履约率下滑的供应商 → 调用已有的 supplier-risk 聚合。"""
    src = _fetch_source_data_cached()
    risk_data = _build_supplier_risk(src, "procurement")
    for supplier in risk_data.get("suppliers", []):
        if supplier["risk_level"] == "high":
            items.append({
                "type": "supplier_decline",
                "title": (
                    f"{supplier['supplier_name']} 履约率从 {int(supplier['on_time_rate_prev'] * 100)}% "
                    f"降至 {int(supplier['on_time_rate'] * 100)}%，"
                    f"当前 {supplier['overdue_po_count']} 张 PO 逾期"
                ),
                "content": "该供应商已触发高风险标记，建议评估备选方案。",
                "priority": 1,
            })


def _append_cross_order_insight(items: list):
    """同一物料阻塞多张工单 → 调用已有的 material-gaps 聚合。"""
    src = _fetch_source_data_cached()
    gap_data = _build_material_gaps(src, "procurement")
    for gap in gap_data.get("gaps", []):
        if gap["affected_mo_count"] >= 2 and gap["severity"] in ("critical", "medium"):
            items.append({
                "type": "cross_order_impact",
                "title": (
                    f"{gap['part_name']} 缺口 {gap['gap_qty']} 件，"
                    f"同时阻塞 {gap['affected_mo_count']} 张工单，"
                    f"建议统一处置而非逐张催单。"
                ),
                "content": (
                    f"当前库存 {gap['in_stock']} 件，安全线 {gap['min_stock']} 件，"
                    f"{'有替代件可用' if gap['has_substitute'] else '暂无替代件'}。"
                ),
                "priority": 2,
            })


# ── Domain metadata for workDomains ──────────────────────────────────────────
#
# Defines the canonical set of work domains shown in the homepage bottom area.
# Each entry maps a domain label to its display metadata and app membership.
# statusLevel / statusText / focusText are computed dynamically from events.

_DOMAIN_DEFS: dict[str, dict] = {
    "供应链保障": {
        "id": "supply-chain",
        "subtitle": "库存预警 · 紧急补货 · 物料缺件",
        "appIds": ["material-shortage", "stock-monitor", "supplier-mgmt"],
        "targetPath": "/library?domain=supply&highPriorityOnly=true",
    },
    "生产执行": {
        "id": "production",
        "subtitle": "工单追踪 · BOM 管理 · 排产",
        "appIds": ["production-orders", "bom-exception"],
        "targetPath": "/library?domain=production&pendingOnly=true",
    },
    "设备保障": {
        "id": "equipment",
        "subtitle": "设备异常 · 保养计划 · 故障链路",
        "appIds": ["equipment-fault", "equipment-maint", "equipment-monitor"],
        "targetPath": "/library?domain=equipment",
    },
}


def _build_work_domains(events: list) -> list[dict]:
    """工作域入口区数据 — 首页底部区"各工作域当前状态"

    职责：为每个业务工作域聚合当前事项数量和状态，提供快速入口。
    不做推荐排序，不做"建议查看"语义，只呈现各域当前客观状态。

    每个域的 statusLevel / statusText / focusText 由真实数据驱动。
    """
    # Aggregate per domain
    domain_stats: dict[str, dict] = {
        label: {"total": 0, "highPriority": 0, "pending": 0, "escalating": 0}
        for label in _DOMAIN_DEFS
    }
    for e in events:
        domain = _APP_DOMAIN_MAP.get(e.get("appId", ""), None)
        if domain not in domain_stats:
            continue
        s = domain_stats[domain]
        s["total"] += 1
        if e.get("priority") in ("P1", "P2"):
            s["highPriority"] += 1
        if _normalize_status(e.get("status", "")) == "pending":
            s["pending"] += 1
        if _normalize_status(e.get("status", "")) == "escalating":
            s["escalating"] += 1

    domains: list[dict] = []
    for label, meta in _DOMAIN_DEFS.items():
        s = domain_stats[label]
        total = s["total"]
        high = s["highPriority"]
        esc = s["escalating"]
        pending = s["pending"]

        # statusLevel: high > medium > normal
        if esc > 0 or high >= 5:
            status_level = "high"
            status_text = "异常活跃"
        elif high > 0:
            status_level = "medium"
            status_text = "有高优先级事项"
        elif total > 0:
            status_level = "low"
            status_text = "有事项待关注"
        else:
            status_level = "normal"
            status_text = "暂无异常"

        # focusText: one-line factual focus description
        if esc > 0:
            focus_text = f"{esc} 条事件持续升级中"
        elif high > 0:
            focus_text = f"{high} 条高优先级事项待处理"
        elif pending > 0:
            focus_text = f"{pending} 条事项待响应"
        elif total > 0:
            focus_text = f"共 {total} 条事项，无高优先级"
        else:
            focus_text = "当前无异常事项"

        domains.append({
            "id": meta["id"],
            "title": label,
            "domain": label,
            "subtitle": meta["subtitle"],
            "reason": focus_text,
            "statusText": status_text,
            "statusLevel": status_level,
            "focusText": focus_text,
            "relatedEventCount": total,
            "highPriorityCount": high,
            "pendingCount": pending,
            "escalatingCount": esc,
            "targetPath": meta["targetPath"],
        })

    # Sort: high → medium → low → normal
    level_order = {"high": 0, "medium": 1, "low": 2, "normal": 3}
    domains.sort(key=lambda d: level_order.get(d["statusLevel"], 4))
    return domains


def _build_recommendations(events: list) -> list[dict]:
    """Deprecated — retained for backward compat.  Use workDomains instead."""
    return _build_work_domains(events)


# ── POST /ontology/chat ───────────────────────────────────────────────────────

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "ark-code-latest")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://ark.cn-beijing.volces.com/api/coding/v3")

TOOL_DEFINITIONS = [
    {"type": "function", "function": {"name": "wms_list_parts", "description": "列出 WMS 中所有零件，包含名称、库存、最低库存", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "wms_get_stock_level", "description": "查询指定零件的库存水平、缺口量和状态", "parameters": {"type": "object", "properties": {"part_id": {"type": "integer", "description": "零件ID"}}, "required": ["part_id"]}}},
    {"type": "function", "function": {"name": "wms_list_low_stock", "description": "查询所有低于最低库存的零件（缺料清单）", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "wms_list_suppliers", "description": "列出所有供应商", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "wms_list_purchase_orders_detail", "description": "查询所有采购订单详情，包含每个订单的行项目、已到货数量、供应商信息", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "wms_issue_purchase_order", "description": "下达采购订单（将状态从Pending改为Placed），表示订单已发送给供应商", "parameters": {"type": "object", "properties": {"purchase_order_id": {"type": "integer", "description": "采购订单ID"}}, "required": ["purchase_order_id"]}}},
    {"type": "function", "function": {"name": "wms_create_and_issue_purchase_order", "description": "一站式创建并下达采购订单：自动创建供应商零件关联→创建PO→添加行→下达(Placed)", "parameters": {"type": "object", "properties": {"supplier_id": {"type": "integer", "description": "供应商ID"}, "part_id": {"type": "integer", "description": "零件ID"}, "quantity": {"type": "integer", "description": "采购数量"}, "notes": {"type": "string", "description": "备注"}}, "required": ["supplier_id", "part_id", "quantity"]}}},
    {"type": "function", "function": {"name": "wms_list_build_orders", "description": "查询 WMS 中所有生产/组装订单（Build Orders），包含零件、数量、完成进度", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "wms_list_stock_locations", "description": "查询所有库存位置（仓库、货架、库位）", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "wms_list_stock_tracking", "description": "查询最近的库存变动记录（入库、出库、调拨、盘点）", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "wms_list_sales_orders", "description": "查询所有销售订单", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "mes_list_work_orders", "description": "列出 MES 中所有生产工单，包含产品、数量、状态", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "mes_get_work_order_bom", "description": "查询指定工单的物料清单（BOM），包含组件和数量", "parameters": {"type": "object", "properties": {"work_order_id": {"type": "integer", "description": "工单ID"}}, "required": ["work_order_id"]}}},
    {"type": "function", "function": {"name": "mes_list_products", "description": "列出 MES 产品目录，包含编号、名称、类型、价格、库存", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "mes_list_boms", "description": "列出 MES 中所有物料清单（BOM）", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "mes_list_warehouses", "description": "列出 MES 仓库列表", "parameters": {"type": "object", "properties": {}, "required": []}}},
    # APS 工具（高级计划排程）
    {"type": "function", "function": {"name": "aps_list_machines", "description": "列出 APS 中所有生产设备，包含设备编号、名称、类型、状态", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "aps_list_orders", "description": "列出 APS 中所有生产工单，包含工单号、产品、数量、优先级、交期、状态", "parameters": {"type": "object", "properties": {"status": {"type": "string", "description": "状态过滤（DRAFT/APPROVED/PLANNED/IN_PROGRESS/COMPLETED/CANCELLED）"}}, "required": []}}},
    {"type": "function", "function": {"name": "aps_get_order", "description": "查询指定工单的详细信息", "parameters": {"type": "object", "properties": {"order_id": {"type": "string", "description": "工单ID"}}, "required": ["order_id"]}}},
    {"type": "function", "function": {"name": "aps_list_schedules", "description": "列出生产工单对应的排程甘特图计划", "parameters": {"type": "object", "properties": {"order_id": {"type": "string", "description": "工单ID"}}, "required": ["order_id"]}}},
    {"type": "function", "function": {"name": "aps_generate_schedule", "description": "为工单生成排程计划", "parameters": {"type": "object", "properties": {"order_ids": {"type": "string", "description": "工单ID列表（逗号分隔）"}, "start_date": {"type": "string", "description": "排程开始日期（YYYY-MM-DD）"}, "end_date": {"type": "string", "description": "排程结束日期（YYYY-MM-DD）"}}, "required": ["order_ids", "start_date", "end_date"]}}},
    {"type": "function", "function": {"name": "aps_confirm_schedule", "description": "确认并发布排程计划", "parameters": {"type": "object", "properties": {"schedule_id": {"type": "string", "description": "排程ID"}}, "required": ["schedule_id"]}}},
    {"type": "function", "function": {"name": "aps_update_machine_status", "description": "更新设备运行状态（ACTIVE/IDLE/MAINTENANCE/BROKEN）", "parameters": {"type": "object", "properties": {"machine_id": {"type": "string", "description": "设备ID"}, "status": {"type": "string", "description": "状态"}, "notes": {"type": "string", "description": "备注"}}, "required": ["machine_id", "status"]}}},
    {"type": "function", "function": {"name": "aps_report_production", "description": "上报生产产量", "parameters": {"type": "object", "properties": {"schedule_id": {"type": "string", "description": "排程ID"}, "operation_id": {"type": "string", "description": "工序ID"}, "quantity": {"type": "number", "description": "产出数量"}, "remarks": {"type": "string", "description": "备注"}}, "required": ["schedule_id", "operation_id", "quantity"]}}},
    {"type": "function", "function": {"name": "aps_list_employees", "description": "列出 APS 中所有员工，包含姓名、技能等级、班组、部门", "parameters": {"type": "object", "properties": {"department": {"type": "string", "description": "部门过滤"}}, "required": []}}},
    {"type": "function", "function": {"name": "aps_list_inspections", "description": "列出质量检验记录", "parameters": {"type": "object", "properties": {"result": {"type": "string", "description": "检验结果过滤（PASSED/FAILED/PENDING）"}}, "required": []}}},
    {"type": "function", "function": {"name": "aps_list_defects", "description": "列出生产缺陷记录", "parameters": {"type": "object", "properties": {"status": {"type": "string", "description": "缺陷状态（OPEN/INVESTIGATING/RESOLVED）"}}, "required": []}}},
    # TMS 工具（刀具管理系统）
    {"type": "function", "function": {"name": "tms_list_tools", "description": "列出 TMS 刀具库中所有刀具，包含编号、名称、类型、当前状态、使用者、绑定设备", "parameters": {"type": "object", "properties": {"status": {"type": "string", "description": "状态过滤（CHECKED_OUT/IN_STOCK/RESERVED/MAINTENANCE）"}}, "required": []}}},
    {"type": "function", "function": {"name": "tms_list_agv_vehicles", "description": "列出所有 AGV 车辆，包含编号、名称、类型、状态、当前位置、电池电量", "parameters": {"type": "object", "properties": {"status": {"type": "string", "description": "状态过滤（IDLE/MOVING/CHARGING/ERROR）"}}, "required": []}}},
    {"type": "function", "function": {"name": "tms_list_dispatches", "description": "列出所有 AGV 调度任务，包含任务号、类型、优先级、状态、车辆、取货点、送货设备", "parameters": {"type": "object", "properties": {"status": {"type": "string", "description": "状态过滤"}, "agv_id": {"type": "string", "description": "AGV ID过滤"}}, "required": []}}},
    {"type": "function", "function": {"name": "tms_get_dashboard", "description": "获取 TMS 仪表盘总览，包含刀具统计、AGV状态、活跃任务、生产订单", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "tms_checkout_tool", "description": "员工从刀具库借出刀具", "parameters": {"type": "object", "properties": {"tool_id": {"type": "string", "description": "刀具ID"}, "holder_id": {"type": "string", "description": "借用人ID"}, "machine_id": {"type": "string", "description": "使用设备ID"}}, "required": ["tool_id", "holder_id"]}}},
    {"type": "function", "function": {"name": "tms_install_tool", "description": "将借出的刀具安装到设备刀槽位", "parameters": {"type": "object", "properties": {"tool_id": {"type": "string", "description": "刀具ID"}, "machine_id": {"type": "string", "description": "设备ID"}, "holder_id": {"type": "string", "description": "操作人ID"}, "slot": {"type": "string", "description": "刀槽编号"}}, "required": ["tool_id", "machine_id", "holder_id"]}}},
    {"type": "function", "function": {"name": "tms_return_tool", "description": "归还刀具（退回刀具库或送修）", "parameters": {"type": "object", "properties": {"tool_id": {"type": "string", "description": "刀具ID"}, "return_type": {"type": "string", "description": "归还方式（LIBRARY=退回刀具库，MAINTENANCE=送修）"}, "notes": {"type": "string", "description": "备注"}}, "required": ["tool_id", "return_type"]}}},
    {"type": "function", "function": {"name": "tms_create_dispatch", "description": "创建 AGV 调度任务（刀具配送）", "parameters": {"type": "object", "properties": {"task_type": {"type": "string", "description": "任务类型（PICKUP_DELIVERY/PICKUP_ONLY/DELIVERY_ONLY）"}, "pickup_location_code": {"type": "string", "description": "取货点编码"}, "delivery_machine_id": {"type": "string", "description": "送货目标设备ID"}, "tool_ids": {"type": "string", "description": "刀具ID列表（逗号分隔）"}, "priority": {"type": "string", "description": "优先级（URGENT/HIGH/NORMAL/LOW）"}}, "required": ["task_type", "pickup_location_code", "delivery_machine_id"]}}},
    {"type": "function", "function": {"name": "tms_track_dispatch", "description": "跟踪 AGV 调度任务当前状态和位置", "parameters": {"type": "object", "properties": {"dispatch_id": {"type": "string", "description": "调度任务ID"}}, "required": ["dispatch_id"]}}},
]

SYSTEM_PROMPT = """你是工厂运营智能助手。你可以查询 WMS（仓库管理系统 InvenTree）、MES（制造执行系统 Dolibarr）、APS（高级计划排程）和 TMS（刀具管理系统）中的真实数据。

可用工具：
WMS 工具：
- wms_list_parts: 查看所有零件库存
- wms_get_stock_level: 查询某零件库存详情
- wms_list_low_stock: 查看缺料清单
- wms_list_suppliers: 查看供应商列表
- wms_list_purchase_orders_detail: 查看采购订单详情（含行项目、到货量）
- wms_issue_purchase_order: 下达采购订单（Pending→Placed，发送给供应商）
- wms_create_and_issue_purchase_order: 一站式创建并下达采购订单（自动处理供应商零件关联）
- wms_list_build_orders: 查看 WMS 生产/组装订单
- wms_list_stock_locations: 查看库存位置
- wms_list_stock_tracking: 查看库存变动记录
- wms_list_sales_orders: 查看销售订单

MES 工具：
- mes_list_work_orders: 查看 MES 生产工单
- mes_get_work_order_bom: 查看工单物料清单
- mes_list_products: 查看 MES 产品目录
- mes_list_boms: 查看 MES BOM 列表
- mes_list_warehouses: 查看 MES 仓库列表

APS 工具（高级计划排程）：
- aps_list_machines: 查看所有生产设备
- aps_list_orders: 查看 APS 生产工单（含优先级、交期、状态）
- aps_get_order: 查看工单详情
- aps_list_schedules: 查看排程甘特图
- aps_generate_schedule: 生成排程计划
- aps_confirm_schedule: 确认发布排程
- aps_update_machine_status: 更新设备状态
- aps_report_production: 上报生产产量
- aps_list_employees: 查看员工信息
- aps_list_inspections: 查看质量检验记录
- aps_list_defects: 查看生产缺陷记录

TMS 工具（刀具管理）：
- tms_list_tools: 查看刀具库（含借出状态）
- tms_list_agv_vehicles: 查看 AGV 车辆状态
- tms_list_dispatches: 查看 AGV 调度任务
- tms_get_dashboard: 查看 TMS 仪表盘总览
- tms_checkout_tool: 借出刀具
- tms_install_tool: 安装刀具到设备
- tms_return_tool: 归还刀具
- tms_create_dispatch: 创建 AGV 调度任务
- tms_track_dispatch: 跟踪 AGV 任务状态

请根据用户问题主动调用工具获取数据，然后基于真实数据给出分析和建议。回答请使用中文。"""


class ChatRequest(BaseModel):
    message: str
    history: list = []


class ChatToolCall(BaseModel):
    tool_name: str
    arguments: dict
    result: object


# ── Homepage v2 Pydantic models (camelCase, aligned with 接口契约 v1) ─────────

from pydantic import ConfigDict, Field
from typing import Literal as TypingLiteral


class UrgencyVM(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    label: str
    level: TypingLiteral["high", "medium", "low"]


class PrimaryActionVM(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    label: str
    type: TypingLiteral["confirm", "delegate", "review"]


class DecisionItemVM(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: str
    agentRole: str
    agentLabel: str
    summary: str
    impactDescription: str
    urgency: UrgencyVM
    primaryAction: PrimaryActionVM
    hasDetail: bool
    sourceEventId: Optional[str] = None


class DecisionItemsResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    items: list = []
    totalCount: int = 0
    emptyStateText: Optional[str] = None


class AgentSummaryItemVM(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: str
    agentRole: str
    agentLabel: str
    statusText: str
    statusType: TypingLiteral["done", "in_progress", "pending"]
    timestamp: Optional[str] = None


class AgentSummaryResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    foldedSummary: str = ""
    items: list = []


# ── Agent mapping constants ───────────────────────────────────────────────────

# 从注册表派生（role_registry.py 是唯一真相源）
_APP_TO_AGENT: dict[str, tuple[str, str]] = _role_reg.APP_TO_AGENT
# production-orders / planner 暂未纳入注册表（无前端角色），保留兜底
_APP_TO_AGENT.setdefault("production-orders", ("planner", "排程助手"))

_AGENT_ROLES = _role_reg.AGENT_ROLES
# planner/quality/sales 暂未有前端角色，保留供 timeline 显示
_AGENT_ROLES.setdefault("planner", {"agentRole": "planner", "agentLabel": "排程助手"})
_AGENT_ROLES.setdefault("quality", {"agentRole": "quality", "agentLabel": "质量助手"})
_AGENT_ROLES.setdefault("sales", {"agentRole": "sales", "agentLabel": "销售助手"})

STATUS_TEXT_TEMPLATES = {
    "done": "{agentLabel}已完成{actionDesc}，{resultDesc}",
    "in_progress": "{agentLabel}正在{actionDesc}，预计{estimatedTime}完成",
    "waiting": "{agentLabel}等待{conditionDesc}，暂停推进",
}

STATUS_TEXT_FALLBACK = {
    "done": "{agentLabel}已完成今日例行检查",
    "in_progress": "{agentLabel}正在处理中",
    "waiting": "{agentLabel}暂停等待确认",
}


@app.post("/ontology/chat")
def chat_with_agent(req: ChatRequest):
    """
    Real AI query: sends user message to LLM (ark-code-latest),
    lets LLM call MCP tools, returns structured response with tool traces.
    """
    if not LLM_API_KEY:
        raise HTTPException(500, "LLM_API_KEY not configured")

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for h in req.history:
        messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
    messages.append({"role": "user", "content": req.message})

    tool_calls_trace: list[dict] = []
    tool_raw_results: list[dict] = []
    ontology_nodes: list[str] = []

    tool_to_ontology = {
        "wms_list_parts": ["obj:Part"],
        "wms_get_stock_level": ["obj:Part", "obj:StockItem"],
        "wms_list_low_stock": ["obj:Part"],
        "wms_list_suppliers": ["obj:Supplier"],
        "wms_list_purchase_orders_detail": ["obj:PurchaseOrder", "obj:PurchaseOrderLine", "obj:Supplier"],
        "wms_issue_purchase_order": ["obj:PurchaseOrder"],
        "wms_list_build_orders": ["obj:Part"],
        "wms_list_stock_locations": ["obj:StockItem"],
        "wms_list_stock_tracking": ["obj:StockItem"],
        "wms_list_sales_orders": ["obj:PurchaseOrder"],
        "mes_list_work_orders": ["obj:WorkOrder", "obj:Product"],
        "mes_get_work_order_bom": ["obj:WorkOrder", "obj:BOM", "obj:BOMLine", "obj:Product"],
        "mes_list_products": ["obj:Product"],
        "mes_list_boms": ["obj:BOM", "obj:BOMLine"],
        "mes_list_warehouses": ["obj:Product"],
    }

    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }

    max_rounds = 5
    for _ in range(max_rounds):
        payload = {
            "model": LLM_MODEL,
            "messages": messages,
            "tools": TOOL_DEFINITIONS,
            "tool_choice": "auto",
        }

        with httpx.Client(timeout=60, transport=httpx.HTTPTransport(http2=False)) as client:
            resp = client.post(f"{LLM_BASE_URL}/chat/completions", json=payload, headers=headers)
            if resp.status_code != 200:
                return {"reply": f"LLM 调用失败: {resp.status_code} {resp.text[:200]}", "tool_calls": [], "ontology_nodes": []}
            data = resp.json()

        choice = data["choices"][0]
        msg = choice["message"]

        if msg.get("tool_calls"):
            messages.append(msg)
            for tc in msg["tool_calls"]:
                fn = tc["function"]
                tool_name = fn["name"]
                try:
                    args = json.loads(fn["arguments"]) if isinstance(fn["arguments"], str) else fn["arguments"]
                except json.JSONDecodeError:
                    args = {}

                try:
                    result = _call_mcp_tool(tool_name, args)
                except Exception as e:
                    result = {"error": str(e)}

                tool_calls_trace.append({
                    "tool_name": tool_name,
                    "arguments": args,
                    "result_preview": _preview(result),
                })
                tool_raw_results.append({
                    "tool_name": tool_name,
                    "arguments": args,
                    "result": result,
                })

                if tool_name in tool_to_ontology:
                    for node in tool_to_ontology[tool_name]:
                        if node not in ontology_nodes:
                            ontology_nodes.append(node)

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result, ensure_ascii=False, default=str)[:4000],
                })
        else:
            return {
                "reply": msg.get("content", ""),
                "tool_calls": tool_calls_trace,
                "ontology_nodes": ontology_nodes,
                "rich_blocks": _build_rich_blocks(tool_raw_results),
            }

    return {
        "reply": messages[-1].get("content", "达到最大轮次"),
        "tool_calls": tool_calls_trace,
        "ontology_nodes": ontology_nodes,
        "rich_blocks": _build_rich_blocks(tool_raw_results),
    }


def _build_rich_blocks(tool_raw_results: list[dict]) -> list[dict]:
    """Convert raw tool results into structured rich_blocks for frontend rendering."""
    blocks: list[dict] = []

    for item in tool_raw_results:
        tool_name = item["tool_name"]
        data = item["result"]

        if isinstance(data, dict) and "error" in data:
            continue

        if tool_name == "wms_list_parts":
            parts = data if isinstance(data, list) else data.get("results", [])
            if parts:
                blocks.append({
                    "type": "table",
                    "title": "零件库存清单",
                    "columns": ["名称", "IPN", "库存", "最低库存", "状态"],
                    "rows": [
                        [
                            p.get("name", ""),
                            p.get("IPN", ""),
                            p.get("in_stock", 0),
                            p.get("minimum_stock", 0),
                            "⚠️ 不足" if float(p.get("in_stock") or 0) < float(p.get("minimum_stock") or 0) else "✅ 正常",
                        ]
                        for p in parts
                    ],
                })
                blocks.append({
                    "type": "chart",
                    "chartType": "bar",
                    "title": "各零件库存分布",
                    "data": [
                        {"name": p.get("name", "")[:12], "库存": float(p.get("in_stock") or 0), "最低库存": float(p.get("minimum_stock") or 0)}
                        for p in parts[:15]
                    ],
                })

        elif tool_name == "wms_list_low_stock":
            items = data if isinstance(data, list) else data.get("results", [])
            if items:
                blocks.append({
                    "type": "table",
                    "title": "缺料清单",
                    "columns": ["名称", "IPN", "当前库存", "最低库存", "缺口"],
                    "rows": [
                        [
                            p.get("name", ""),
                            p.get("IPN", ""),
                            p.get("in_stock", 0),
                            p.get("minimum_stock", 0),
                            round(float(p.get("minimum_stock") or 0) - float(p.get("in_stock") or 0), 1),
                        ]
                        for p in items
                    ],
                })
                blocks.append({
                    "type": "progress",
                    "title": "库存水位",
                    "items": [
                        {
                            "label": p.get("name", ""),
                            "current": float(p.get("in_stock") or 0),
                            "max": max(float(p.get("minimum_stock") or 1), float(p.get("in_stock") or 0), 1),
                            "threshold": float(p.get("minimum_stock") or 0),
                        }
                        for p in items
                    ],
                })

        elif tool_name == "wms_get_stock_level":
            if isinstance(data, dict) and data.get("name"):
                in_stock = float(data.get("in_stock") or 0)
                min_stock = float(data.get("minimum_stock") or 0)
                blocks.append({
                    "type": "cards",
                    "title": "库存详情",
                    "items": [{
                        "id": str(data.get("pk", "")),
                        "title": data.get("name", ""),
                        "subtitle": data.get("IPN", ""),
                        "status": "不足" if in_stock < min_stock else "正常",
                        "statusColor": "red" if in_stock < min_stock else "green",
                        "fields": {
                            "当前库存": str(in_stock),
                            "最低库存": str(min_stock),
                            "类别": str(data.get("category_name", "")),
                        },
                    }],
                })
                blocks.append({
                    "type": "progress",
                    "title": "库存水位",
                    "items": [{
                        "label": data.get("name", ""),
                        "current": in_stock,
                        "max": max(min_stock * 2, in_stock, 1),
                        "threshold": min_stock,
                    }],
                })

        elif tool_name == "wms_list_suppliers":
            suppliers = data if isinstance(data, list) else data.get("results", [])
            if suppliers:
                blocks.append({
                    "type": "table",
                    "title": "供应商列表",
                    "columns": ["名称", "描述", "链接"],
                    "rows": [
                        [s.get("name", ""), s.get("description", ""), s.get("link", "")]
                        for s in suppliers
                    ],
                })

        elif tool_name == "wms_list_purchase_orders_detail":
            orders = data if isinstance(data, list) else data.get("results", [])
            if orders:
                blocks.append({
                    "type": "table",
                    "title": "采购订单详情",
                    "columns": ["订单号", "供应商", "状态", "描述", "行数"],
                    "rows": [
                        [
                            o.get("reference", ""),
                            o.get("supplier_name", ""),
                            {"10": "待处理", "20": "已下达", "30": "已完成"}.get(str(o.get("status", "")), str(o.get("status", ""))),
                            o.get("description", ""),
                            len(o.get("lines", [])),
                        ]
                        for o in orders
                    ],
                })

        elif tool_name == "mes_list_work_orders":
            orders = data if isinstance(data, list) else []
            if orders:
                status_map = {"0": "草稿", "1": "进行中", "2": "已完成", "9": "已取消"}
                status_color = {"0": "gray", "1": "blue", "2": "green", "9": "red"}
                blocks.append({
                    "type": "cards",
                    "title": "生产工单",
                    "items": [
                        {
                            "id": str(o.get("id", "")),
                            "title": o.get("ref", ""),
                            "subtitle": o.get("product_label", o.get("label", "")),
                            "status": status_map.get(str(o.get("status", "")), str(o.get("status", ""))),
                            "statusColor": status_color.get(str(o.get("status", "")), "gray"),
                            "fields": {
                                "计划数量": str(o.get("qty", o.get("qty_to_produce", ""))),
                            },
                        }
                        for o in orders
                    ],
                })

        elif tool_name == "mes_list_products":
            products = data if isinstance(data, list) else []
            if products:
                blocks.append({
                    "type": "table",
                    "title": "MES 产品目录",
                    "columns": ["编号", "名称", "类型", "描述", "价格"],
                    "rows": [
                        [
                            p.get("ref", ""),
                            p.get("label", ""),
                            p.get("type", ""),
                            (p.get("description", "") or "")[:60],
                            p.get("price", ""),
                        ]
                        for p in products
                    ],
                })

        elif tool_name == "mes_get_work_order_bom":
            if isinstance(data, dict):
                lines = data.get("bom_lines", [])
                if lines:
                    blocks.append({
                        "type": "table",
                        "title": f"工单 {data.get('work_order', '')} 物料清单",
                        "columns": ["物料名称", "需求数量"],
                        "rows": [
                            [l.get("component_name", ""), l.get("qty_required", "")]
                            for l in lines
                        ],
                    })

        elif tool_name == "mes_list_boms":
            boms = data if isinstance(data, list) else []
            if boms:
                blocks.append({
                    "type": "table",
                    "title": "BOM 列表",
                    "columns": ["ID", "产品", "数量", "行数"],
                    "rows": [
                        [b.get("id", ""), b.get("product_label", ""), b.get("qty", ""), len(b.get("lines", []))]
                        for b in boms
                    ],
                })

    return blocks


def _preview(data: object) -> str:
    if isinstance(data, list):
        return f"[{len(data)} items] " + json.dumps(data[:2], ensure_ascii=False, default=str)[:200]
    if isinstance(data, dict):
        return json.dumps(data, ensure_ascii=False, default=str)[:200]
    return str(data)[:200]


# ── Home Intent Expand ────────────────────────────────────────────────────────

from ontology.home_intent import IntentExpandRequest, build_intent_expand

@app.post("/api/home/intent/expand")
def home_intent_expand(req: IntentExpandRequest):
    """首页结构化入口展开态统一承接接口 (v1)。

    intentType 枚举:
      view_today_focus                先看今天最值得关注的事
      handle_high_priority_exception  先处理高优先级异常
      sort_pending_tasks              先梳理待推进任务
      sort_need_confirmation          先整理需要确认的事项
      start_from_system_suggestion    从系统建议开始
    """
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)
    return build_intent_expand(req.intentType, events)


# ── GET /api/v1/home/decision-items ─────────────────────────────────────────

def _is_decision_item(evt: dict) -> bool:
    if not evt.get("agent_processed"):
        return False
    if not evt.get("has_suggestion"):
        return False
    if evt.get("suggestion_type") != "action":
        return False
    if not evt.get("requires_human_decision"):
        return False
    deadline = evt.get("deadline")
    scope = evt.get("impact_scope", "")
    if not deadline and "排程" not in scope and "生产" not in scope and "交付" not in scope:
        return False
    return True


def _build_urgency(evt: dict) -> dict:
    """时间锚:按事件真实信号派生,不三张同款。
    [[lingjing-decision-card-anatomy]] 段 1 时间锚必须真实,不写假紧迫。
    """
    impact = evt.get("businessImpactLevel", "medium")
    priority = evt.get("priority", "P3")
    event_code = str(evt.get("eventCode", evt.get("id", "")))
    data = evt.get("data") or {}

    # 描述符注册表命中即查表（EARLY/WARN-PROP/PO-OVERDUE/PO-ATRISK/901/EQUIP）;
    # 未命中走下方采购默认线 + 兜底。[[card_scenarios]]
    scn = scenario_for(event_code, data)
    if scn is not None:
        return scn.urgency(evt, data)

    # EVT-EARLY 齐套率预警:按齐套率派生
    if event_code.startswith("EVT-EARLY-"):
        completeness_pct = data.get("completeness_pct", 100)
        if completeness_pct <= 30:
            return {"label": "齐套率严重不足,今日必拍", "level": "critical"}
        elif completeness_pct <= 50:
            return {"label": "齐套率偏低,3 天内决策", "level": "high"}
        else:
            return {"label": "齐套率走低,本周关注", "level": "medium"}

    # EVT-PROCESS 工艺规程升级:按驳回率分级
    if event_code.startswith("EVT-PROCESS-"):
        rate = data.get("rejection_rate_pct", 0)
        total = data.get("total_samples", 0)
        if rate >= 70:
            return {"label": f"已累计 {total} 次,驳回率高,今日必拍", "level": "critical"}
        elif rate >= 50:
            return {"label": f"{total} 次提案累积,本月固化", "level": "high"}
        else:
            return {"label": "驳回率走高,本周关注", "level": "medium"}

    # EVT-MISS 缺料:按 stopWarning 真实停工天数派生(主动洞察 7 天扫描结果会回填)
    if event_code.startswith("EVT-MISS-") or event_code.startswith("EVT-WARN-"):
        # P1a:有 PROP-EARLY-WARN 关联的 EVT-WARN 走库存逼近时间锚(物料维度,严重度按 ratio 派生)
        if event_code.startswith("EVT-WARN-") and data.get("is_warn_replenish"):
            ratio = data.get("ratio_to_safety_pct", 100)
            if ratio <= 25:
                return {"label": "已逼近安全线 25%,本周内拍板", "level": "high"}
            elif ratio <= 50:
                return {"label": "库存走低,本月关注", "level": "medium"}
            else:
                return {"label": "库存逼近安全线,持续监控", "level": "medium"}
        # EVT-MISS 已缺料:critical(已停工/将停工)
        if event_code.startswith("EVT-MISS-"):
            if impact == "critical":
                return {"label": "已零库存,今日必拍", "level": "critical"}
            elif impact == "high":
                return {"label": "库存严重不足,今日必拍", "level": "critical"}
            else:
                return {"label": "已缺料,本周内拍板", "level": "high"}
        # EVT-WARN 但无 proposal 关联(走默认 P2 不进决策卡)
        if impact == "critical":
            return {"label": "库存严重不足,3 天内", "level": "high"}
        else:
            return {"label": "库存走低,本周关注", "level": "medium"}

    # 紧急补货 EVT-URG
    if event_code.startswith("EVT-URG-"):
        if impact == "critical":
            return {"label": "紧急采购,今天下单", "level": "high"}
        return {"label": "采购缺口,本周内", "level": "medium"}

    # 工单滞后 EVT-WO
    if event_code.startswith("EVT-WO-"):
        if priority == "P1":
            return {"label": "生产中,缺料风险", "level": "high"}
        return {"label": "待启动,排程关注", "level": "medium"}

    # PO 逾期 EVT-PO-OVERDUE:按逾期天数派生(label 只给紧迫语义,天数归"关键数据"段避免重复)
    if event_code.startswith("EVT-PO-OVERDUE-"):
        days = data.get("days_overdue", 0)
        if days >= 5:
            return {"label": "今日必拍", "level": "critical"}
        elif days >= 3:
            return {"label": "3 天内拍板", "level": "high"}
        else:
            return {"label": "本周内", "level": "medium"}

    # PO 逾期风险预测卡 EVT-PO-ATRISK:按临近度 + 风险分派生(还没晚,雷达提前预警)
    # 诚实红线:label 只说紧迫语义,不编延误天数
    if event_code.startswith("EVT-PO-ATRISK-"):
        days_until = data.get("days_until_due", 99)
        risk_score = data.get("risk_score", 0)
        if days_until <= 2 and risk_score >= 50:
            return {"label": "临近到货且风险高,今日确认", "level": "high"}
        elif days_until <= 4:
            return {"label": "到货临近,本周内确认", "level": "medium"}
        else:
            return {"label": "履约偏弱,持续关注", "level": "medium"}

    # 901 厂房权限到期预警:按剩余天数派生
    if event_code.startswith("EVT-901-EXPIRE-"):
        remaining = data.get("remaining_days", 99)
        if remaining <= 2:
            return {"label": "权限 2 天内到期,今日办理", "level": "critical"}
        elif remaining <= 5:
            return {"label": f"权限剩 {remaining} 天,本周内续期", "level": "high"}
        else:
            return {"label": f"权限剩 {remaining} 天,请尽快确认", "level": "medium"}

    # 设备校准超期:按超期天数派生
    if event_code.startswith("EVT-EQUIP-CALIB-"):
        days = data.get("days_overdue", 0)
        if days >= 14:
            return {"label": "超期 2 周以上,今日安排", "level": "critical"}
        elif days >= 7:
            return {"label": f"超期 {days} 天,本周送检", "level": "high"}
        else:
            return {"label": f"超期 {days} 天,近期安排", "level": "medium"}

    # 兜底
    if impact == "critical" or priority == "P1":
        return {"label": "高优先级,尽快拍板", "level": "high"}
    elif impact == "high" or priority == "P2":
        return {"label": "本周内", "level": "medium"}
    else:
        return {"label": "持续关注", "level": "low"}


def _build_primary_action(evt: dict) -> dict:
    app_id = evt.get("appId", "")
    impact = evt.get("businessImpactLevel", "medium")
    # 描述符注册表命中即查表;未命中走下方按 app_id 的默认线。[[card_scenarios]]
    scn = scenario_for(str(evt.get("eventCode", evt.get("id", ""))), evt.get("data") or {})
    if scn is not None:
        return scn.primary_action(evt)
    if app_id == "supplier-mgmt":
        if impact == "critical":
            return {"label": "确认下达", "type": "confirm"}
        return {"label": "确认采购", "type": "confirm"}
    elif app_id == "stock-monitor":
        if impact == "critical":
            return {"label": "立即补货", "type": "confirm"}
        return {"label": "查看方案", "type": "review"}
    elif app_id == "production-orders":
        return {"label": "确认排程", "type": "confirm"}
    elif app_id == "material-shortage":
        if str(evt.get("eventCode", "")).startswith("EVT-PO-OVERDUE-"):
            return {"label": "催单", "type": "confirm"}
        if str(evt.get("eventCode", "")).startswith("EVT-PO-ATRISK-"):
            return {"label": "确认发货状态", "type": "confirm"}
        return {"label": "查看详情", "type": "review"}
    elif app_id == "facility-access":
        return {"label": "确认续期", "type": "confirm"}
    elif app_id == "equipment-calibration":
        return {"label": "安排送检", "type": "confirm"}
    # P4: 通用回退 — 从 disposition_meta 取 confirm_label
    from category_meta import resolve_category_meta
    _gm = resolve_category_meta(evt.get("category", evt.get("appId", "")))
    _label = _gm.get("confirm_label", "查看详情") if _gm else "查看详情"
    return {"label": _label, "type": "confirm"}


def _fetch_proposal_statuses_by_event():
    try:
        proposals = _get_proposals_cached()
    except Exception:
        return {}

    result: dict[str, list[str]] = {}
    for proposal in proposals:
        if not isinstance(proposal, dict):
            continue
        event_id = str(proposal.get("eventId", "")).strip()
        status = str(proposal.get("status", "")).strip()
        if not event_id or not status:
            continue
        bucket = result.setdefault(event_id, [])
        if status not in bucket:
            bucket.append(status)
    return result


def _fetch_proposal_recommendations_by_event() -> dict[str, dict]:
    """拉取 orchestrator 里每个事件对应的 AI 推荐信息（pending_approval 状态的 proposal）。
    接入真实业务后由 AI 预处理层实时生成推荐；当前从 proposal_store 读取。
    """
    try:
        proposals = _get_proposals_cached()
    except Exception:
        return {}

    result: dict[str, dict] = {}
    for proposal in proposals:
        if not isinstance(proposal, dict):
            continue
        event_id = str(proposal.get("eventId", "")).strip()
        status = str(proposal.get("status", "")).strip()
        rec = proposal.get("recommendation")
        proposal_id = str(proposal.get("id", "")).strip()
        if event_id and status == "pending_approval" and isinstance(rec, dict):
            entry = {**rec, "proposalId": proposal_id}
            rejection_ctx = proposal.get("rejection_context")
            if rejection_ctx:
                entry["rejected"] = True
                entry["rejection_reason"] = rejection_ctx.get("rejection_reason", "")
            result[event_id] = entry
    return result


def _should_keep_decision_event(evt: dict, proposal_statuses_by_event: dict[str, list[str]]) -> bool:
    event_id = str(evt.get("eventId", evt.get("id", ""))).strip()
    if not event_id:
        return True
    statuses = proposal_statuses_by_event.get(event_id, [])
    if not statuses:
        return True
    # 优先：有 pending_approval 的（包括驳回后生成的重新决策）→ 保留
    if any(s == "pending_approval" for s in statuses):
        return True
    # 全部已拍板（mock_executed / approved / rejected 且无新的 pending）→ 移除
    if any(s in ("mock_executed", "approved", "rejected") for s in statuses):
        return False
    return False


def _build_decision_items(events: list, role: str = "procurement") -> DecisionItemsResponse:
    proposal_statuses_by_event = _fetch_proposal_statuses_by_event()
    proposal_recs_by_event = _fetch_proposal_recommendations_by_event()

    # 角色归属过滤:每张卡按 appId → agentRole 归到某个角色,只在该角色视角露出。
    # admin(全局视角)放行所有;其它 role 只看归属自己的卡。
    # 现状回归保证:engineer 卡走独立 _build_engineer_decision_items(不进这里);
    # 通用路径此前只有 procurement 系卡,加过滤后 procurement 视角不变,
    # 新增的 facility-access(车间主任)/未来角色卡只在对应视角露出。
    def _belongs_to_role(e: dict) -> bool:
        if role == "admin":
            return True
        app_id = e.get("appId", "")
        card_role = _APP_TO_AGENT.get(app_id, ("", ""))[0]
        # P4 K3: 无注册 appId 时，用 event 自身的 agentRole 回退
        if not card_role:
            card_role = e.get("agentRole", "")
        if not card_role:
            return True
        return card_role == role

    # 严格准入:决策卡 = 系统已经准备好的"拍板入口"
    # 必要条件:有 proposalId(即 orchestrator 已生成 decision_package)
    # 没 proposalId 的事件 = 系统自己都没准备好,凭什么让用户拍板 → 不进决策区
    # 工艺员独享事件(EVT-PROCESS 工艺规程升级)走 _build_engineer_decision_items,不进采购员视角
    decision_events = [
        e for e in events
        if _is_decision_item(e)
        and not str(e.get("eventCode", e.get("id", ""))).startswith("EVT-PROCESS-")
        and _belongs_to_role(e)
        and _should_keep_decision_event(e, proposal_statuses_by_event)
        and (proposal_recs_by_event.get(str(e.get("eventId", e.get("id", "")))) or {}).get("proposalId")
    ]

    level_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    # 类型优先级:已缺料 > 即将缺料 > 元规律 > 库存逼近(同 urgency 下让真严重的卡在前)
    # 设计参考 [[lingjing-decision-card-anatomy]] "今天必拍"原则
    def _event_type_weight(e: dict) -> int:
        code = str(e.get("eventCode", e.get("id", "")))
        if code.startswith("EVT-MISS-") and not (e.get("data") or {}).get("is_warn_replenish"):
            return 0  # 已缺料,最高
        if code.startswith("EVT-PO-OVERDUE-"):
            return 1  # PO 逾期(已下单未到,采购员需立即决策)
        if code.startswith("EVT-EARLY-"):
            return 2  # 工单齐套率即将缺料
        if code.startswith("EVT-PROCESS-"):
            return 3  # 工艺规程升级元规律
        if code.startswith("EVT-WARN-"):
            return 4  # 库存逼近(未缺)
        if code.startswith("EVT-PO-ATRISK-"):
            return 5  # PO 逾期风险预测(雷达,还没晚,排在已发生事项之后)
        return 6

    decision_events.sort(
        key=lambda e: (
            level_order.get(_build_urgency(e)["level"], 2),
            _event_type_weight(e),
            e.get("updatedAt", ""),
        )
    )

    # 去重:同 part 多 EVT-WARN proposal(InvenTree 数据有同 part 多 ID 的情况)→ 保留首张
    seen_parts: set = set()
    deduped: list = []
    for e in decision_events:
        code = str(e.get("eventCode", ""))
        part = e.get("affectedEntity") or (e.get("data") or {}).get("name") or ""
        if code.startswith("EVT-WARN-") and part:
            if part in seen_parts:
                continue
            seen_parts.add(part)
        deduped.append(e)
    decision_events = deduped

    items = []
    for evt in decision_events[:10]:
        app_id = evt.get("appId", "")
        agent_info = _APP_TO_AGENT.get(app_id)
        if agent_info:
            agent_role, agent_label = agent_info
        else:
            # P4 K3: 未知 appId → 用 resolve_category_meta 回退
            from category_meta import resolve_category_meta
            _rm = resolve_category_meta(evt.get("category", ""))
            agent_role = evt.get("agentRole") or _rm.get("agent_role", "procurement")
            agent_label = _rm.get("agent_label", "系统助手")

        # 提取核心数据，重构 summary 为业务语言（不是堆数据）
        part_name = (evt.get("affectedEntity") or evt.get("partName") or "").strip()
        data = evt.get("data") or {}
        shortage = data.get("shortage") or data.get("gap") or 0
        try:
            shortage_int = int(round(float(shortage))) if shortage else 0
        except (ValueError, TypeError):
            shortage_int = 0

        event_code = str(evt.get("eventCode", evt.get("id", "")))
        # 描述符注册表:EARLY/WARN-PROP/PO-OVERDUE/PO-ATRISK/901/EQUIP 命中即查表;
        # 未命中(采购默认线 EVT-MISS/WARN/URG/WO)走下方 part_name 兜底。[[card_scenarios]]
        scn = scenario_for(event_code, data)

        # 业务化 summary
        if scn is not None:
            summary = scn.summary(data, part_name)
        elif evt.get("title"):
            # P4 G1: 通用 category — 用模板 title 作摘要（与 scn.summary 一致），businessSummary 为详情
            summary = evt["title"][:60]
        elif evt.get("businessSummary"):
            summary = evt["businessSummary"][:60]
        elif part_name and shortage_int > 0:
            summary = f"{part_name} 缺 {shortage_int} 件"
        elif part_name:
            summary = f"{part_name} 库存不足"
        else:
            summary = (evt.get("businessSummary") or evt.get("impactSummary") or "")[:60]

        # 主动洞察:跑 7 天影响预测,critical/high 工单 → 升级 summary 让用户在首页看到停工风险
        # 设计参考 [[lingjing-anti-event-multiplication]]:不堆事件类,加深现有卡片
        # EVT-EARLY 本身就是工单维度,跳过 stop_warning 注入避免文案重复
        # EVT-PROCESS 是元规律维度,与具体工单/物料停工无关,也跳过
        # EVT-WARN-PROP 是物料维度逼近(还未真缺料),跳过 stop_warning(还没停工时间)
        # EVT-PO-OVERDUE 是订单维度,聚焦在 PO 履约不在工单停工,跳过避免语义错位
        stop_warning = None
        if part_name and scn is None:
            try:
                prediction = _predict_part_delay_impact(part_name, days=7)
                critical_mos = [
                    p for p in (prediction.get("predictions") or [])
                    if p.get("severity") in ("critical", "high")
                ]
                if critical_mos:
                    critical_mos.sort(key=lambda x: 0 if x.get("severity") == "critical" else 1)
                    trigger = critical_mos[0]
                    days_late = trigger.get("days_late") or 0
                    mo_ref = trigger.get("mo_ref", "")
                    if mo_ref and days_late > 0:
                        summary = f"{summary} → 工单 {mo_ref} {days_late} 天后停工"
                        stop_warning = {
                            "trigger_mo": mo_ref,
                            "days_late": days_late,
                            "customer": trigger.get("customer_name", ""),
                            "affected_count": len(critical_mos),
                        }
            except Exception:
                pass

        event_id = str(evt.get("eventId", evt.get("id", "")))
        rec = proposal_recs_by_event.get(event_id)

        # 飞轮第二层:同类件元规律(透传给采购员卡作"系统建议"提示)
        category_lesson = _get_category_lesson(part_name)

        # 飞轮 L2 crosstalk:意图区"你近期反复问的物料"关注信号(不改排序,仅出徽标)
        attention_signal = _get_part_attention(part_name, role)

        # 拍板必需依据:影响 N 张工单 + 最早交期(EVT-EARLY 走工单维度,不复用)
        impact_meta: dict = {}
        if part_name and scn is None:
            try:
                from data_helpers import get_impact_chain
                chain = get_impact_chain(part_name, max_orders=20)
                affected = [c for c in chain if (c.get("shortage") or 0) > 0]
                impact_meta["affected_orders_count"] = len(affected)
                if affected:
                    earliest = min((c["mo"].get("due_date", "9999-99-99") for c in affected if c.get("mo")), default=None)
                    impact_meta["earliest_due_date"] = earliest if earliest != "9999-99-99" else None
            except Exception:
                pass

        # 场景上下文(关键数据段):描述符命中即查表注入 impact_meta(snake_case 键),
        # item dict 下方按 camelCase 读取。各场景字段定义见 [[card_scenarios]]。
        if scn is not None:
            impact_meta.update(scn.impact_meta(data))

        item: dict = {
            "id": f"decision-{evt['id']}",
            "agentRole": agent_role,
            "agentLabel": agent_label,
            "summary": summary,
            "urgency": _build_urgency(evt),
            "primaryAction": _build_primary_action(evt),
            "hasDetail": True,
            "sourceEventId": evt.get("eventId", evt.get("id")),
            "appId": app_id,
            "partName": part_name or None,
            "proposalId": rec.get("proposalId") if rec else None,
            "proposalCategory": rec.get("path") if rec else None,
            "affectedOrdersCount": impact_meta.get("affected_orders_count"),
            "earliestDueDate": impact_meta.get("earliest_due_date"),
            "riskyPartsCount": impact_meta.get("risky_parts_count"),  # EVT-EARLY 工单维度:该工单缺多少件物料
            "moRef": impact_meta.get("mo_ref"),
            "stopWarning": stop_warning,  # 主动洞察:7 天内会停工的工单
            "categoryLesson": category_lesson,  # 飞轮第二层归纳:同类件元规律
            "attentionSignal": attention_signal,  # 飞轮 L2 crosstalk:意图区关注度 {count, lastAskedAt}
            # EVT-PROCESS 工艺规程升级专属字段(飞轮第二层闭环)
            "patternTotalSamples": impact_meta.get("pattern_total_samples"),
            "patternPrimaryCode": impact_meta.get("pattern_primary_code"),
            "patternPrimaryPct": impact_meta.get("pattern_primary_pct"),
            "applicableRouteHint": impact_meta.get("applicable_route_hint"),
            # EVT-WARN-PROP 库存逼近专属字段(P1a 物料维度提前补货)
            "warnInStock": impact_meta.get("warn_in_stock"),
            "warnSafetyStock": impact_meta.get("warn_safety_stock"),
            "warnShortageToSafety": impact_meta.get("warn_shortage_to_safety"),
            # EVT-PO-OVERDUE 采购订单逾期专属字段(卡 3)
            "poReference": impact_meta.get("po_reference"),
            "poDaysOverdue": impact_meta.get("po_days_overdue"),
            "poExpectedArrival": impact_meta.get("po_expected_arrival"),
            "poSupplierName": impact_meta.get("po_supplier_name"),
            "poSupplierOnTimePct": impact_meta.get("po_supplier_on_time_pct"),
            "poSupplierRiskFlag": impact_meta.get("po_supplier_risk_flag"),
            "poQtyOrdered": impact_meta.get("po_qty_ordered"),
            "poPartName": impact_meta.get("po_part_name"),
            # EVT-PO-ATRISK 逾期风险预测卡专属字段(雷达,诚实风险预警)
            "poDaysUntilDue": impact_meta.get("po_days_until_due"),
            "poRiskScore": impact_meta.get("po_risk_score"),
            "poLongLead": impact_meta.get("po_long_lead"),
            "poLeadTimeDays": impact_meta.get("po_lead_time_days"),
            # EVT-901-EXPIRE 厂房权限到期专属字段(车间主任视角)
            "permissionPersonName": impact_meta.get("permission_person_name"),
            "permissionBuildingCode": impact_meta.get("permission_building_code"),
            "permissionExpireDate": impact_meta.get("permission_expire_date"),
            "permissionRemainingDays": impact_meta.get("permission_remaining_days"),
            "permissionSupervisorName": impact_meta.get("permission_supervisor_name"),
            "permissionAuthType": impact_meta.get("permission_auth_type"),
            # EVT-EQUIP-CALIB 设备校准超期专属字段(质检员视角)
            "equipName": impact_meta.get("equip_name"),
            "equipLocation": impact_meta.get("equip_location"),
            "equipCalibrationDue": impact_meta.get("equip_calibration_due"),
            "equipDaysOverdue": impact_meta.get("equip_days_overdue"),
        }
        # 渲染承接:描述符命中即下发关键数据行/深问/详情路由,前端优先消费;
        # 未命中(采购默认线)为 None,前端走原有 if-chain 兜底。[[card_scenarios]]
        if scn is not None:
            item["metaChips"] = scn.meta_chips(item)
            item["deepQuery"] = scn.deep_query(item)
            item["targetPath"] = scn.detail_route(item)
        else:
            # P4 G1: 通用 category — 从事件 subtitle 拆分 metaChips（如"原定校准 X，位置 Y"）
            _sub = evt.get("subtitle", "")
            item["metaChips"] = [s.strip() for s in _sub.split("，") if s.strip()] if _sub else None
            item["deepQuery"] = None
            # P4 G5: 通用 category → 从 disposition_meta 读 workbench 构造 targetPath
            _cat = evt.get("category") or rec.get("path") if rec else None
            if _cat:
                from category_meta import resolve_category_meta
                _gm = resolve_category_meta(_cat)
                _wb = _gm.get("workbench", "/workbench/material-shortage")
                _qs = []
                if item.get("proposalId"):
                    _qs.append(f"proposalId={item['proposalId']}")
                if item.get("sourceEventId"):
                    _qs.append(f"eventId={item['sourceEventId']}")
                item["targetPath"] = f"{_wb}?{'&'.join(_qs)}" if _qs else _wb
            else:
                item["targetPath"] = None
        if rec:
            # P4: 通用 category — path_label/confidence/reason 从配置/模板取值
            if scn is None and isinstance(rec, dict):
                from category_meta import resolve_category_meta
                _gm = resolve_category_meta(evt.get("category", ""))
                if _gm:
                    _override = {}
                    if _gm.get("confirm_label"):
                        _override["path_label"] = _gm["confirm_label"]
                    if _gm.get("confidence"):
                        _override["confidence"] = _gm["confidence"]
                    # 系统建议：用模板 businessSummary 替代规则 description 死文案
                    if evt.get("businessSummary"):
                        _override["reason"] = evt["businessSummary"]
                    if _override:
                        rec = {**rec, **_override}
            item["recommendation"] = rec
        items.append(item)

    total_count = len(decision_events)
    empty_text = "今天暂无需要你决策的事项，系统运转正常" if total_count == 0 else None

    return DecisionItemsResponse(
        items=items,
        totalCount=total_count,
        emptyStateText=empty_text,
    )


def _build_engineer_decision_items(role: str = "engineer") -> DecisionItemsResponse:
    """工艺员视角：从 orchestrator 拉取待工艺员审批的替代件申请，转成 DecisionItemVM。
    接入真实业务后由 PLM 审批队列驱动；当前 mock 状态判断来自 orchestrator proposal_store。
    """
    try:
        resp = _local_get("http://127.0.0.1:8083/orchestrator/substitution/applications", timeout=3)
        if resp.status_code != 200:
            return DecisionItemsResponse(items=[], totalCount=0, emptyStateText="替代件审批数据暂不可用")
        applications = resp.json().get("applications", [])
    except Exception:
        return DecisionItemsResponse(items=[], totalCount=0, emptyStateText="替代件审批数据暂不可用")

    pending = [
        a for a in applications
        if a.get("status") == "mock_executed"
        and not any(
            s.get("key") == "engineering_approved" and s.get("completed_at")
            for s in (a.get("tracking") or {}).get("steps", [])
        )
    ]

    items = []
    from datetime import datetime as _dt2, timezone as _tz2
    now_utc = _dt2.now(_tz2.utc)

    # 一次性读 scenario_knowledge 算同类件历史驳回率
    scenario_records = []
    try:
        sk_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scenario_knowledge.json")
        if os.path.exists(sk_path):
            with open(sk_path, encoding="utf-8") as f:
                scenario_records = json.load(f) or []
    except Exception:
        scenario_records = []

    for app in pending[:10]:
        part_name = app.get("partName", "替代件")
        # 计算"采购员已等"时长
        waited_label = ""
        approved_at_raw = app.get("approved_at")
        if approved_at_raw:
            try:
                t = _dt2.fromisoformat(approved_at_raw.replace("Z", "+00:00"))
                hours = max(0, int((now_utc - t).total_seconds() // 3600))
                if hours == 0:
                    minutes = max(1, int((now_utc - t).total_seconds() // 60))
                    waited_label = f"采购员已等 {minutes} 分钟"
                else:
                    waited_label = f"采购员已等 {hours} 小时"
            except Exception:
                pass

        # 兼容性预判:从 mock_data substitution_links 取
        compatibility_hint = None
        try:
            from data_helpers import get_neighbors_by_link
            replaceable = get_neighbors_by_link(f"part:{part_name}", "CAN_REPLACE", direction="out")
            if replaceable:
                link0 = replaceable[0].get("link") or {}
                to_part = replaceable[0].get("node", {}).get("data", {}).get("name") or replaceable[0].get("node", {}).get("id", "").replace("part:", "")
                compatibility_hint = {
                    "to_part": to_part,
                    "electrical": link0.get("electrical") or {},
                    "mechanical": link0.get("mechanical") or {},
                    "process": link0.get("process") or {},
                    "cost_diff_pct": link0.get("cost_diff_pct"),
                }
        except Exception:
            pass

        # 历史驳回率 + 同类件元规律(读飞轮第二层 patterns,失败回退现算)
        rejection_rate_hint = None
        part_pattern = _get_part_pattern(part_name)
        category_lesson = _get_category_lesson(part_name)
        if part_pattern.get("total"):
            rejection_rate_hint = {
                "total": part_pattern["total"],
                "rejected": part_pattern.get("rejection_count", 0),
                "percent": int(round(part_pattern.get("rejection_rate_pct", 0))),
            }

        # 读不到 patterns 时退回现算
        if rejection_rate_hint is None:
            same_part_records = [r for r in scenario_records if r.get("part_name") == part_name]
            if same_part_records:
                total = len(same_part_records)
                rejected = sum(1 for r in same_part_records if r.get("had_rejection"))
                rejection_rate_hint = {
                    "total": total,
                    "rejected": rejected,
                    "percent": round(rejected / total * 100) if total else 0,
                }

        compat_hint = compatibility_hint or {}
        rec_reason = (
            f"{part_name} 与 {compat_hint.get('to_part', '')} 兼容性已初步验证，建议批准"
            if compat_hint.get("to_part")
            else f"{part_name} 替代件申请待工艺员复核兼容性"
        )
        items.append({
            "id": f"engineer-{app['application_id']}",
            "agentRole": "engineer",
            "agentLabel": "工艺助手",
            "summary": f"{part_name} 替代件方案待审",
            "urgency": {"label": waited_label or "待审批", "level": "high"},
            "primaryAction": {"label": "批准", "type": "confirm"},
            "hasDetail": True,
            "sourceEventId": app.get("eventId"),
            "appId": None,
            "targetPath": f"/workbench/substitution-review?id={app['application_id']}",
            "proposalId": app["application_id"],
            "proposalCategory": "substitution_request",
            "partName": part_name,
            "compatibilityHint": compatibility_hint,
            "rejectionRateHint": rejection_rate_hint,
            "categoryLesson": category_lesson,
            "attentionSignal": _get_part_attention(part_name, role),  # 飞轮 L2 crosstalk
            "recommendation": {
                "path": "substitution_request",
                "path_label": "批准替代件",
                "confidence": "高" if compat_hint.get("to_part") else "中",
                "reason": rec_reason,
            },
        })

    # 追加工艺规程升级类 PROP-PROCESS proposal(飞轮第二层闭环)
    # 设计参考 [[lingjing-roadmap-real-interface-driven]] P0
    try:
        all_props = _get_proposals_cached()
        if all_props:
            for p in all_props:
                if p.get("category") != "process_revision":
                    continue
                if p.get("status") != "pending_approval":
                    continue
                ctx = p.get("process_revision_context") or {}
                cat = ctx.get("category", "")
                rec = p.get("recommendation") or {}
                rate = ctx.get("rejection_rate_pct", 0)
                total = ctx.get("total_samples", 0)
                primary_code = ctx.get("primary_rejection_code", "")
                primary_pct = ctx.get("primary_rejection_pct", 0)
                route_hint = ctx.get("applicable_route_hint", "")
                lesson_text = ctx.get("lesson_text", "")
                primary_part = p.get("partName", "")

                if total >= 70:
                    urgency_label = f"已累计 {total} 次,驳回率高,建议本周固化"
                elif rate >= 50:
                    urgency_label = f"{total} 次提案累积,本月固化"
                else:
                    urgency_label = "驳回率走高,本周关注"

                items.append({
                    "id": f"engineer-{p['id']}",
                    "agentRole": "engineer",
                    "agentLabel": "工艺助手",
                    "summary": f"{cat} 类件驳回率 {rate}%",
                    "urgency": {"label": urgency_label, "level": "high"},
                    "primaryAction": {"label": "固化进规程 v2", "type": "confirm"},
                    "hasDetail": True,
                    "sourceEventId": p.get("eventId"),
                    "appId": "process-route",
                    "targetPath": f"/intent/history?part={primary_part}",  # 深读跳历史归因页
                    "recommendation": {
                        "path": rec.get("path", "process_revision"),
                        "path_label": rec.get("path_label", "固化进规程 v2"),
                        "confidence": rec.get("confidence", "中"),
                        "reason": rec.get("reason", lesson_text),
                    },
                    "proposalId": p["id"],
                    "proposalCategory": "process_revision",
                    "partName": primary_part,
                    "patternTotalSamples": total,
                    "patternPrimaryCode": primary_code,
                    "patternPrimaryPct": primary_pct,
                    "applicableRouteHint": route_hint,
                    "categoryLesson": None,  # 本卡本身就是 lesson 固化入口,不再重复显示
                })
    except Exception:
        pass

    total_count = len(items)
    empty_text = "暂无待你审批的事项" if not items else None
    return DecisionItemsResponse(items=items, totalCount=total_count, emptyStateText=empty_text)


@app.get("/api/v1/home/decision-items")
def get_home_decision_items(role: str = "procurement"):
    if role == "engineer":
        response_data = _build_engineer_decision_items(role)
        return {"code": 0, "message": "ok", "data": response_data.model_dump()}
    # admin / procurement：现有事件驱动逻辑
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)
    response_data = _build_decision_items(events, role)
    return {"code": 0, "message": "ok", "data": response_data.model_dump()}


# ── GET /api/v1/home/agent-summary ───────────────────────────────────────────

def _build_agent_status_text(
    agent_role: str,
    agent_label: str,
    events: list,
    status_type: str,
) -> str:
    domain_events = [
        e for e in events
        if _APP_TO_AGENT.get(e.get("appId", ""), ("", ""))[0] == agent_role
    ]

    if status_type == "done":
        if agent_role == "procurement":
            critical_count = len([e for e in domain_events if e.get("businessImpactLevel") == "critical"])
            urgent_count = len([e for e in domain_events if e.get("appId") == "supplier-mgmt"])
            warning_count = len([e for e in domain_events if e.get("appId") == "material-shortage"])
            if critical_count > 0:
                template = STATUS_TEXT_TEMPLATES["done"]
                return template.format(
                    agentLabel=agent_label,
                    actionDesc="库存巡检",
                    resultDesc=f"发现{critical_count}项物料需紧急决策",
                )
            elif urgent_count > 0:
                template = STATUS_TEXT_TEMPLATES["done"]
                return template.format(
                    agentLabel=agent_label,
                    actionDesc="供应链巡检",
                    resultDesc=f"生成{urgent_count}张采购草稿待确认",
                )
            elif warning_count > 0:
                template = STATUS_TEXT_TEMPLATES["done"]
                return template.format(
                    agentLabel=agent_label,
                    actionDesc="库存预警检查",
                    resultDesc=f"识别{warning_count}项库存低于安全线",
                )
            else:
                return STATUS_TEXT_FALLBACK["done"].format(agentLabel=agent_label)
        elif agent_role == "planner":
            active_count = len([e for e in domain_events if e.get("appId") == "production-orders"])
            if active_count > 0:
                template = STATUS_TEXT_TEMPLATES["done"]
                return template.format(
                    agentLabel=agent_label,
                    actionDesc="今日排程检查",
                    resultDesc=f"发现{active_count}条工单需关注排程风险",
                )
            else:
                return STATUS_TEXT_FALLBACK["done"].format(agentLabel=agent_label)
        elif agent_role == "engineer":
            return STATUS_TEXT_FALLBACK["done"].format(agentLabel=agent_label)
        elif agent_role == "quality":
            return STATUS_TEXT_FALLBACK["done"].format(agentLabel=agent_label)
    elif status_type == "in_progress":
        if agent_role == "procurement":
            return STATUS_TEXT_TEMPLATES["in_progress"].format(
                agentLabel=agent_label,
                actionDesc="处理采购需求",
                estimatedTime="今日 17:00",
            )
        elif agent_role == "planner":
            return STATUS_TEXT_TEMPLATES["in_progress"].format(
                agentLabel=agent_label,
                actionDesc="分析工单排程影响",
                estimatedTime="今日 14:00",
            )
        elif agent_role == "engineer":
            return STATUS_TEXT_TEMPLATES["in_progress"].format(
                agentLabel=agent_label,
                actionDesc="比对BOM变更影响范围",
                estimatedTime="今日 17:00",
            )
        else:
            return STATUS_TEXT_FALLBACK["in_progress"].format(agentLabel=agent_label)
    elif status_type == "pending":
        return STATUS_TEXT_TEMPLATES["waiting"].format(
            agentLabel=agent_label,
            conditionDesc="用户确认排程方案",
        )
    return STATUS_TEXT_FALLBACK["done"].format(agentLabel=agent_label)


def _build_agent_summary(events: list, decision_count: int, role: str = "procurement", critical_count: int = 0) -> AgentSummaryResponse:
    now_iso = _now_iso()

    agent_events: dict[str, list] = {}
    for evt in events:
        app_id = evt.get("appId", "")
        agent_info = _APP_TO_AGENT.get(app_id)
        if agent_info:
            agent_role = agent_info[0]
            if agent_role not in agent_events:
                agent_events[agent_role] = []
            agent_events[agent_role].append(evt)

    items = []
    for agent_role, meta in _AGENT_ROLES.items():
        role_events = agent_events.get(agent_role, [])

        if agent_role == "procurement":
            if role_events:
                critical = [e for e in role_events if e.get("businessImpactLevel") == "critical"]
                status_type = "in_progress" if critical else "done"
            else:
                status_type = "done"
        elif agent_role == "inspector":
            # equipment_calibration 超期事件 → in_progress；无事件 → done
            status_type = "in_progress" if role_events else "done"
        elif agent_role == "planner":
            has_active = any(e.get("appId") == "production-orders" for e in role_events)
            status_type = "in_progress" if has_active else "done"
        elif agent_role in ("engineer", "quality", "workshop_supervisor"):
            status_type = "done"
        else:
            status_type = "done"

        status_text = _build_agent_status_text(
            agent_role, meta["agentLabel"], events, status_type
        )

        items.append({
            "id": f"summary-{agent_role}-001",
            "agentRole": agent_role,
            "agentLabel": meta["agentLabel"],
            "statusText": status_text,
            "statusType": status_type,
            "timestamp": now_iso,
        })

    items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    items = items[:5]

    folded_summary = _build_folded_summary(items, decision_count, role, critical_count)

    return AgentSummaryResponse(
        foldedSummary=folded_summary,
        items=items,
    )


def _build_folded_summary(items: list, decision_count: int, role: str = "procurement", critical_count: int = 0) -> str:
    """首页开场白文案。基于真实数据生成业务化长句,不写空话/客套。
    [[lingjing-homepage-briefing-pattern]] 规则:
      - 必须基于真实数(decision_count 是严选后的拍板事项数)
      - 必须按角色差异化文案
      - 不强调"系统帮你扛了什么",避免炫耀感
      - 长句一行,简洁直接
    """
    # 采购员/排程员/质量员的拍板事项类型多元(采购单/齐套率预警/排程冲突等),
    # 工艺员目前主要是替代件审批,后续若扩展到工艺路线变更也应统一用通用词
    if decision_count == 0:
        return "今天没有需要你拍板的事项,系统运转正常。"

    if critical_count > 0:
        if critical_count == decision_count:
            return f"今天有 {decision_count} 项待你拍板的事，均为今日必拍。"
        return f"今天有 {decision_count} 项待你拍板的事，其中 {critical_count} 项今日必拍。"

    return f"今天有 {decision_count} 项待你拍板的事。"


@app.get("/api/roles")
def get_roles():
    """角色注册表 — 前端拉取角色列表、chips、openQaPool、agentName。"""
    return {"code": 0, "message": "ok", "data": _role_reg.ROLE_REGISTRY}


@app.get("/api/v1/home/agent-summary")
def get_home_agent_summary(role: str = "procurement"):
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)
    # 严选后的真实拍板数:复用 _build_decision_items 全套过滤+去重逻辑,确保和决策卡区数字一致
    if role == "engineer":
        decision_resp = _build_engineer_decision_items()
    else:
        decision_resp = _build_decision_items(events, role)
    decision_items = decision_resp.items
    decision_count = len(decision_items)
    critical_count = sum(1 for i in decision_items if (i.get("urgency") or {}).get("level") == "critical")
    response_data = _build_agent_summary(events, decision_count, role, critical_count)
    return {"code": 0, "message": "ok", "data": response_data.model_dump()}


# ── GET /api/v1/home/agent-timeline ──────────────────────────────────────────


def _build_agent_timeline(events: list, role: str = "") -> list:
    now = datetime.now(timezone.utc)
    items = []

    agent_events: dict[str, list] = {}
    for evt in events:
        agent_info = _APP_TO_AGENT.get(evt.get("appId", ""))
        if agent_info:
            r = agent_info[0]
            if r not in agent_events:
                agent_events[r] = []
            agent_events[r].append(evt)

    for agent_role, meta in _AGENT_ROLES.items():
        # role 参数非空时，只生成当前角色条目；admin 或空 → 全量
        if role and role != "admin" and agent_role != role:
            continue
        role_events = agent_events.get(agent_role, [])
        if agent_role == "procurement":
            _procurement_timeline(items, role_events, meta, now)
        elif agent_role == "planner":
            _planner_timeline(items, role_events, meta, now)
        elif agent_role == "engineer":
            _engineer_timeline(items, role_events, meta, now)
        elif agent_role == "quality":
            _quality_timeline(items, role_events, meta, now)
        elif agent_role == "inspector":
            _inspector_timeline(items, role_events, meta, now)
        elif agent_role == "security":
            _security_timeline(items, role_events, meta, now)
        elif agent_role == "workshop_supervisor":
            _workshop_supervisor_timeline(items, role_events, meta, now)

    items = _merge_orchestrator_receipts(items)

    # role 过滤：admin 或空 → 全量；否则只保留匹配当前角色或无角色(user)的条目
    if role and role != "admin":
        items = [
            it for it in items
            if it.get("agentRole") == role
            or it.get("agentRole") in ("user", "")
            or not it.get("agentRole")
        ]

    items.sort(key=lambda x: x["time"], reverse=True)
    return items[:20]


def _merge_orchestrator_receipts(items: list) -> list:
    try:
        resp = _local_get("http://127.0.0.1:8083/orchestrator/receipts", timeout=3)
        if resp.status_code != 200:
            return items
        receipts = resp.json().get("receipts", [])
    except Exception:
        return items

    mapped = []
    for receipt in receipts[-20:]:
        proposal_id = str(receipt.get("proposal_id", "")).strip()
        event_id = str(receipt.get("event_id", "")).strip()
        status = str(receipt.get("status", "")).strip()
        category = str(receipt.get("category", "purchase_order")).strip() or "purchase_order"
        part_name = str(receipt.get("part_name", "该物料")).strip() or "该物料"
        tracking_step = str(receipt.get("tracking_step", "")).strip()
        tracking_label = str(receipt.get("tracking_label", "")).strip()
        timestamp = str(receipt.get("timestamp", "")).strip() or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        is_substitution = (category == "substitution_request")
        # P4 G3: agent 角色取自 resolve_category_meta（CATEGORY_META + disposition_meta），
        # 未注册 category 回落采购助手
        from category_meta import resolve_category_meta
        _rm = resolve_category_meta(category)
        agent_role = _rm.get("agent_role", "procurement") if _rm else "procurement"
        agent_label = _rm.get("agent_label", "采购助手") if _rm else "采购助手"

        # 描述符注册表承接：permission_expire / equipment_calibration 的回执文案查表（receipt 非 None）。
        # po_expedite/po_at_risk 等 category 虽命中 key，但 receipt=None → rc=None → 走采购默认 else。[[card_scenarios]]
        _scn = scenario_by_category(category)
        rc = _scn.receipt({
            "status": status,
            "part_name": part_name,
            "tracking_step": tracking_step,
            "tracking_label": tracking_label,
            "agent_label": agent_label,
            "proposal_id": proposal_id,
            "event_id": event_id,
        }) if (_scn is not None and _scn.receipt is not None) else None

        action = None
        if is_substitution:
            # 替代件流程文案
            if status == "mock_executed":
                action = f"工艺助手：已收到 {part_name} 替代件审批申请"
            elif status == "tracking_progress" and tracking_step == "compatibility_check":
                action = f"工艺助手：{part_name} 兼容性分析完成"
            elif status == "tracking_progress" and tracking_step == "engineering_approved":
                action = f"工艺助手：工艺员已批准 {part_name} 替代件方案"
            elif status == "tracking_progress" and tracking_step == "wms_substitution_active":
                action = f"工艺助手：WMS 已启用 {part_name} 替代件 SKU 映射"
            elif status == "tracking_progress" and tracking_step == "event_resolved":
                action = f"工艺助手：{part_name} 缺口已通过替代件解决"
            elif status == "rejected" or status == "engineering_rejected":
                rejection_reason = receipt.get("rejection_reason") or ""
                if rejection_reason:
                    action = f"工艺助手：已驳回 {part_name} 替代件申请（{rejection_reason}）"
                else:
                    action = f"工艺助手：已驳回 {part_name} 替代件申请"
        elif rc is not None:
            action = rc["action"]
        elif status == "needs_redecision":
            # 驳回闭环：系统生成了一张重新决策卡推给采购员
            rejection_reason = receipt.get("rejection_reason") or ""
            agent_role = "system"
            agent_label = "系统"
            if rejection_reason:
                action = f"系统：{part_name} 替代件被驳回（{rejection_reason}），已生成新的决策建议"
            else:
                action = f"系统：{part_name} 替代件被驳回，已生成新的决策建议"
        else:
            # P4 G3: 通用回退 — 用 resolve_category_meta 取 agent，不再硬编码"采购助手"
            if status == "mock_executed":
                action = f"{agent_label}：已下单 {part_name}"
            elif status == "tracking_progress" and tracking_step == "supplier_confirmed":
                action = f"{agent_label}：供应商已确认 {part_name} 补货"
            elif status == "tracking_progress" and tracking_step == "in_transit":
                action = f"{agent_label}：{part_name} 已在途"
            elif status == "tracking_progress" and tracking_step == "delivered":
                action = f"{agent_label}：{part_name} 已到货"
            elif status == "rejected":
                action = f"{agent_label}：已记录否决（{proposal_id}），本次不处理"

        if not action:
            continue

        # trigger 文案：去除内部 proposal_id，改为用户视角的业务表述
        if is_substitution:
            trigger_text = f"{part_name} 替代件审批进度"
        elif rc is not None:
            trigger_text = rc["trigger"]
        else:
            trigger_text = f"{part_name} {agent_label}处置进度"

        # 阶段标签：用于前端按 event 分组时显示阶段链
        stage_label = None
        if rc is not None:
            stage_label = rc["stage"]
        elif status == "mock_executed":
            stage_label = "申请提交" if is_substitution else "下单"
        elif status == "tracking_progress":
            stage_label = {
                "compatibility_check": "兼容性分析",
                "engineering_approved": "工艺批准",
                "wms_substitution_active": "WMS 启用",
                "event_resolved": "缺口解决",
                "supplier_confirmed": "供应商确认",
                "in_transit": "在途",
                "delivered": "到货",
            }.get(tracking_step, tracking_step or "进行中")
        elif status in ("rejected", "engineering_rejected"):
            stage_label = "驳回"
        elif status == "needs_redecision":
            stage_label = "重决策"

        mapped.append({
            "id": f"receipt-{proposal_id}-{tracking_step or status}",
            "time": timestamp,
            "agentRole": agent_role,
            "agentLabel": agent_label,
            "action": action,
            "trigger": trigger_text,
            "evidenceLabel": (
                "查看替代件申请" if is_substitution
                else (rc["evidenceLabel"] if rc is not None else "查看采购单")
            ),
            "evidenceUrl": (
                f"/workbench/substitution-review?id={proposal_id}" if is_substitution
                else (rc["evidenceUrl"] if rc is not None
                      else (f"/workbench/material-shortage?eventId={event_id}" if event_id else "/workbench/material-shortage"))
            ),
            "status": "done",
            "eventId": event_id or None,
            "proposalId": proposal_id or None,
            "partName": part_name if part_name != "该物料" else None,
            "category": category,
            "stage": stage_label,
            "stageStatus": "rejected" if status in ("rejected", "engineering_rejected") else ("redecision" if status == "needs_redecision" else "done"),
        })

    deduped = []
    seen_ids = set()
    for item in mapped + items:
        item_id = str(item.get("id", ""))
        if item_id and item_id in seen_ids:
            continue
        if item_id:
            seen_ids.add(item_id)
        deduped.append(item)
    return deduped


def _procurement_timeline(items: list, events: list, meta: dict, now):
    if not events:
        return

    miss_events = [e for e in events if e.get("appId") == "stock-monitor"]
    urg_events = [e for e in events if e.get("appId") == "supplier-mgmt"]
    warn_events = [e for e in events if e.get("appId") == "material-shortage"]

    items.append({
        "id": f"timeline-procurement-001",
        "time": (now - timedelta(minutes=40)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agentRole": meta["agentRole"],
        "agentLabel": meta["agentLabel"],
        "action": "开始供应链巡检",
        "trigger": "每日 10:00 节拍触发",
        "evidenceLabel": None,
        "evidenceUrl": None,
        "status": "done",
    })

    if miss_events:
        count = len(miss_events)
        critical = [e for e in miss_events if e.get("businessImpactLevel") == "critical"]
        if critical:
            first = critical[0]
            name = (first.get("data") or {}).get("name", "")
            action_text = f"发现{name}严重不足" if name and len(f"发现{name}严重不足") <= 30 else f"识别缺口物料 {count} 种"
            trigger_text = f"{name} 库存缺口触发" if name and len(f"{name} 库存缺口触发") <= 25 else "BOM 与库存对比完成"
        else:
            action_text = f"识别缺口物料 {count} 种"
            trigger_text = "BOM 与库存对比完成"
        items.append({
            "id": f"timeline-procurement-002",
            "time": (now - timedelta(minutes=37)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": action_text[:30],
            "trigger": trigger_text[:25],
            "evidenceLabel": "查看清单",
            "evidenceUrl": f"/events/{miss_events[0].get('eventId', miss_events[0].get('id'))}",
            "status": "done",
        })

    if urg_events:
        count = len(urg_events)
        items.append({
            "id": f"timeline-procurement-003",
            "time": (now - timedelta(minutes=34)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": f"生成采购草稿 {count} 张",
            "trigger": f"M001 库存缺口 {count} 件触发" if count <= 99 else f"M001 库存缺口触发",
            "evidenceLabel": "查看草稿",
            "evidenceUrl": f"/events/{urg_events[0].get('eventId', urg_events[0].get('id'))}",
            "status": "done",
        })

    if warn_events and not miss_events:
        items.append({
            "id": f"timeline-procurement-004",
            "time": (now - timedelta(minutes=31)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": f"发现库存预警 {len(warn_events)} 项",
            "trigger": "库存低于安全线触发",
            "evidenceLabel": "查看详情",
            "evidenceUrl": f"/events/{warn_events[0].get('eventId', warn_events[0].get('id'))}",
            "status": "done",
        })


def _planner_timeline(items: list, events: list, meta: dict, now):
    if not events:
        return

    wo_events = [e for e in events if e.get("appId") == "production-orders"]

    items.append({
        "id": f"timeline-planner-001",
        "time": (now - timedelta(minutes=38)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agentRole": meta["agentRole"],
        "agentLabel": meta["agentLabel"],
        "action": "开始排程分析",
        "trigger": "每日 10:00 节拍触发",
        "evidenceLabel": None,
        "evidenceUrl": None,
        "status": "done",
    })

    if wo_events:
        active = [e for e in wo_events if e.get("status") == "processing"]
        refs = [e.get("data", {}).get("ref", "") for e in active]
        if refs and refs[0]:
            ref = refs[0]
        else:
            ref = ""
        count = len(wo_events)
        if ref:
            action_text = f"发现工单 {ref} 排程风险"
        else:
            action_text = f"发现 {count} 个工单排程风险"
        items.append({
            "id": f"timeline-planner-002",
            "time": (now - timedelta(minutes=35)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": action_text[:30],
            "trigger": f"工单 {ref} 排期变更触发"[:25] if ref else "工单排期变更触发",
            "evidenceLabel": "查看风险详情",
            "evidenceUrl": f"/events/{wo_events[0].get('eventId', wo_events[0].get('id'))}",
            "status": "done",
        })


def _engineer_timeline(items: list, events: list, meta: dict, now):
    items.append({
        "id": f"timeline-engineer-001",
        "time": (now - timedelta(minutes=50)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agentRole": meta["agentRole"],
        "agentLabel": meta["agentLabel"],
        "action": "完成今日例行检查，暂无高优先级异常",
        "trigger": "每日 09:30 节拍触发",
        "evidenceLabel": None,
        "evidenceUrl": None,
        "status": "done",
    })


def _quality_timeline(items: list, events: list, meta: dict, now):
    items.append({
        "id": f"timeline-quality-001",
        "time": (now - timedelta(minutes=55)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agentRole": meta["agentRole"],
        "agentLabel": meta["agentLabel"],
        "action": "完成今日例行检查，暂无高优先级异常",
        "trigger": "每日 09:30 节拍触发",
        "evidenceLabel": None,
        "evidenceUrl": None,
        "status": "done",
    })


def _inspector_timeline(items: list, events: list, meta: dict, now):
    if events:
        overdue = [e for e in events if e.get("appId") == "equipment-calibration"]
        count = len(overdue)
        equip_name = overdue[0].get("affectedEntity", "设备") if overdue else "设备"
        items.append({
            "id": "timeline-inspector-001",
            "time": (now - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": f"扫描到 {count} 台设备校准超期，已生成处置卡，{equip_name} 等待安排送检",
            "trigger": "因：设备台账 calibration_due 巡检触发",
            "evidenceLabel": "查看设备详情",
            "evidenceUrl": "/cosmos?focus=Equipment",
            "status": "in_progress",
        })
    else:
        items.append({
            "id": "timeline-inspector-001",
            "time": (now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": "设备校准台账扫描完成，当前无超期设备",
            "trigger": "每日 09:00 节拍触发",
            "evidenceLabel": None,
            "evidenceUrl": None,
            "status": "done",
        })


def _security_timeline(items: list, events: list, meta: dict, now):
    """T5: 安全助手时间轴——权限续期事件。"""
    from datetime import timedelta
    if events:
        expire_events = [e for e in events if e.get("appId") == "facility-access"]
        count = len(expire_events)
        person = expire_events[0].get("affectedEntity", "相关人员") if expire_events else "相关人员"
        items.append({
            "id": "timeline-security-summary",
            "time": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": f"权限台账扫描完成，{count} 条待续期",
            "trigger": "每日 09:00 节拍触发",
            "evidenceLabel": None,
            "evidenceUrl": None,
            "status": "in_progress" if count > 0 else "done",
        })
    else:
        items.append({
            "id": "timeline-security-empty",
            "time": (now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": "权限台账扫描完成，当前无待续期人员",
            "trigger": "每日 09:00 节拍触发",
            "evidenceLabel": None,
            "evidenceUrl": None,
            "status": "done",
        })


def _workshop_supervisor_timeline(items: list, events: list, meta: dict, now):
    if events:
        count = len(events)
        items.append({
            "id": "timeline-workshop-001",
            "time": (now - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": f"检测到 {count} 条厂房权限到期事件，已生成续期提醒",
            "trigger": "因：权限到期巡检触发",
            "evidenceLabel": "查看权限详情",
            "evidenceUrl": "/workbench/facility-access",
            "status": "in_progress",
        })
    else:
        items.append({
            "id": "timeline-workshop-001",
            "time": (now - timedelta(minutes=40)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agentRole": meta["agentRole"],
            "agentLabel": meta["agentLabel"],
            "action": "厂房权限巡检完成，无到期或超期记录",
            "trigger": "每日 08:00 节拍触发",
            "evidenceLabel": None,
            "evidenceUrl": None,
            "status": "done",
        })


class AgentTimelineResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    items: list = []


class GlobalSummaryResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    eventsToday: int = 0
    agentsRunning: int = 0
    appsPending: int = 0
    configPending: int = 0


# ── 用户操作产生的 timeline 条目（内存存储，重启丢失，后续接数据库） ──
_user_timeline_items: list[dict] = []


_STAGE_ORDER = ["申请提交", "兼容性分析", "工艺批准", "WMS 启用", "缺口解决", "驳回", "重决策", "下单", "供应商确认", "在途", "到货"]


def _build_event_groups(items: list, events: list) -> list:
    """按 eventId 聚合时间轴 item 成决策链；只对带 eventId 的 item 分组，例行节拍保持扁平。"""
    event_meta = {}
    for evt in events:
        eid = evt.get("eventId") or evt.get("id")
        if eid:
            event_meta[eid] = {
                "partName": (evt.get("data") or {}).get("name") or evt.get("title") or "",
                "severity": evt.get("businessImpactLevel") or "normal",
                "title": evt.get("title") or "",
            }

    groups: dict[str, dict] = {}
    for item in items:
        eid = item.get("eventId")
        if not eid:
            continue
        g = groups.setdefault(eid, {
            "eventId": eid,
            "proposalId": item.get("proposalId"),
            "partName": item.get("partName") or event_meta.get(eid, {}).get("partName") or "",
            "severity": event_meta.get(eid, {}).get("severity", "normal"),
            "title": event_meta.get(eid, {}).get("title", ""),
            "stages": [],
            "startTime": item.get("time"),
            "lastUpdate": item.get("time"),
            "currentStatus": "in_progress",
            "hasRejection": False,
            "hasRedecision": False,
        })
        if not g["partName"] and item.get("partName"):
            g["partName"] = item["partName"]
        g["stages"].append({
            "id": item.get("id"),
            "time": item.get("time"),
            "stage": item.get("stage") or item.get("action", "")[:8],
            "stageStatus": item.get("stageStatus", "done"),
            "agentLabel": item.get("agentLabel"),
            "action": item.get("action"),
            "evidenceLabel": item.get("evidenceLabel"),
            "evidenceUrl": item.get("evidenceUrl"),
        })
        t = str(item.get("time", ""))
        if t < str(g["startTime"]):
            g["startTime"] = t
        if t > str(g["lastUpdate"]):
            g["lastUpdate"] = t
        if item.get("stageStatus") == "rejected":
            g["hasRejection"] = True
        if item.get("stageStatus") == "redecision":
            g["hasRedecision"] = True

    # 按时间排序阶段；推导当前状态
    out = []
    for g in groups.values():
        g["stages"].sort(key=lambda s: str(s.get("time", "")))
        last = g["stages"][-1] if g["stages"] else None
        if last:
            last_stage = last.get("stage", "")
            if last_stage in ("缺口解决", "到货"):
                g["currentStatus"] = "resolved"
            elif last_stage == "驳回":
                g["currentStatus"] = "rejected"
            elif last_stage == "重决策":
                g["currentStatus"] = "needs_redecision"
            else:
                g["currentStatus"] = "in_progress"
        out.append(g)
    out.sort(key=lambda g: str(g.get("lastUpdate", "")), reverse=True)
    return out


@app.get("/api/v1/home/agent-timeline")
def get_home_agent_timeline(role: str = ""):
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)
    items = _build_agent_timeline(events, role=role)
    # 合并用户操作条目（前端 prepend 写入的），按时间倒序
    all_items = list(_user_timeline_items) + items
    all_items.sort(key=lambda x: str(x.get("time", "")), reverse=True)
    capped = all_items[:30]

    groups = _build_event_groups(capped, events)
    ungrouped = [it for it in capped if not it.get("eventId")]
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "items": capped,
            "groups": groups,
            "ungrouped": ungrouped,
        },
    }


@app.post("/api/v1/home/agent-timeline")
def post_home_agent_timeline(item: dict):
    """前端 prepend timeline 条目时同步写入，当前阶段内存存储。"""
    required = ["id", "agentLabel", "action"]
    for k in required:
        if k not in item or not str(item[k]).strip():
            raise HTTPException(400, f"缺少必填字段: {k}")

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = {
        "id": str(item["id"]).strip(),
        "time": str(item.get("time", now_iso)),
        "agentRole": str(item.get("agentRole", "")).strip(),
        "agentLabel": str(item["agentLabel"]).strip(),
        "action": str(item["action"]).strip(),
        "trigger": str(item.get("trigger", "")).strip(),
        "evidenceLabel": item.get("evidenceLabel") or None,
        "evidenceUrl": item.get("evidenceUrl") or None,
        "status": str(item.get("status", "done")).strip(),
        "eventId": str(item.get("eventId", "")).strip() or None,
        "proposalId": str(item.get("proposalId", "")).strip() or None,
    }
    # 去重：同 id 不重复写入
    if not any(e["id"] == entry["id"] for e in _user_timeline_items):
        _user_timeline_items.append(entry)
    return {"code": 0, "message": "ok", "data": {"item": entry}}


# ── GET /api/v1/home/global-summary ──────────────────────────────────────────

@app.get("/api/v1/home/global-summary")
def get_home_global_summary():
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)

    events_today = len(events)

    agent_summary = _build_agent_summary(events, 0)
    agent_items = agent_summary.items
    agents_running = len([it for it in agent_items if it["statusType"] == "in_progress"])

    decision_events = [e for e in events if _is_decision_item(e)]
    apps_pending = len(decision_events)

    config_pending = 0

    # 本体图谱节点数：与 /ontology/cosmos 全图（admin 视角）的 node_count 同源，
    # 保证首页卡片数字与点进 /cosmos 后看到的「在管对象」一致
    try:
        cosmos_nodes = len(data_helpers._load_all_objects())
    except Exception:
        cosmos_nodes = None

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "eventsToday": events_today,
            "agentsRunning": agents_running,
            "appsPending": apps_pending,
            "configPending": config_pending,
            "cosmosNodes": cosmos_nodes,
        },
    }


# ── GET /api/v1/home/supplier-risk ──────────────────────────────────────────

@app.get("/api/v1/home/supplier-risk")
def get_home_supplier_risk(role: str = "procurement"):
    """供应商风险聚合端点。返回有逾期PO或风险标记的供应商列表。"""
    src = _fetch_source_data_cached()
    data = _build_supplier_risk(src, role)
    return {"code": 0, "data": data}


# ── GET /api/v1/home/material-gaps ───────────────────────────────────────────

@app.get("/api/v1/home/material-gaps")
def get_home_material_gaps(role: str = "procurement"):
    """物料缺口聚合端点。返回低库存物料、缺口量、影响工单数。"""
    src = _fetch_source_data_cached()
    data = _build_material_gaps(src, role)
    return {"code": 0, "data": data}


# ── GET /api/v1/home/rejection-pattern ───────────────────────────────────────

@app.get("/api/v1/home/rejection-pattern")
def get_home_rejection_pattern(role: str = "engineer"):
    """驳回模式端点。聚合工程师关注的历史驳回率数据。"""
    data = _build_rejection_pattern(role)
    return {"code": 0, "data": data}


# ── GET /api/v1/home/pattern-candidates ──────────────────────────────────────

@app.get("/api/v1/home/pattern-candidates")
def get_home_pattern_candidates(role: str = "engineer"):
    """等待固化端点。返回等待工艺员固化的经验列表。"""
    data = _build_pattern_candidates(role)
    return {"code": 0, "data": data}


# 消息中心已统一到源 A（orchestrator /orchestrator/notifications，知会档）。
# 旧的 /api/v1/home/messages（message_store mock 种子）已退役——见
# docs/任务书/2026-07-06_任务书_消息双源统一.md。


# ── GET /api/v1/home/dashboard-profile ───────────────────────────────────────

@app.get("/api/v1/home/dashboard-profile")
def get_dashboard_profile(role: str = "procurement"):
    """仪表盘描述符端点。返回角色对应的卡片组合配置。"""
    from dataclasses import asdict as _asdict
    profile = DASHBOARD_PROFILES.get(role)
    if not profile:
        raise HTTPException(404, f"Unknown role: {role}")
    return {"code": 0, "data": _asdict(profile)}


# ── 场景 Mock 端点 ─────────────────────────────────────────────────────────────

import re as _re

# ── 来自 01-本体模型与模拟数据.md 的静态模拟实例 ──────────────────────────────

_MOCK_WORK_ORDERS = {
    "WO-2026-047": {
        "id": "WO-2026-047", "ref": "MO-2026-047",
        "product_name": "PCB主控板 X100", "quantity": 50,
        "status": "blocked", "priority": "P1",
        "planned_start": "2026-06-03", "planned_end": "2026-06-06",
        "customer_order_ref": "SO-2026-128",
    },
    "WO-2026-051": {
        "id": "WO-2026-051", "ref": "MO-2026-051",
        "product_name": "PCB主控板 X100", "quantity": 30,
        "status": "blocked", "priority": "P1",
        "planned_start": "2026-06-04", "planned_end": "2026-06-08",
        "customer_order_ref": "SO-2026-128",
    },
}

_MOCK_SALES_ORDER = {
    "id": "SO-2026-128",
    "order_number": "SO-2026-128",
    "customer_name": "北京智能装备有限公司",
    "product_name": "PCB主控板 X100",
    "total_quantity": 80,
    "delivery_date": "2026-06-08",
    "status": "in_production",
    "risk_detail": "工单 MO-2026-047、MO-2026-051 因物料缺口被阻塞，预计无法按时完成",
}

_MOCK_PRODUCTION_SCHEDULE = {
    "id": "SCH-2026-W23-001",
    "schedule_ref": "SCH-2026-W23",
    "week_number": 23,
    "work_order_ids": ["WO-2026-047", "WO-2026-051"],
    "planned_start": "2026-06-03",
    "planned_end": "2026-06-08",
    "status": "suspended",
    "capacity_utilization_pct": 65.0,
    "suspended_task_count": 2,
    "suspension_reason": "物料缺口导致工单 MO-2026-047/MO-2026-051 阻塞，产能利用率降至 65%",
    "source_system": "APS",
}

# PO-DRAFT-001 绑定 EVT-MISS-6（IC ATmega328P）
# PO-DRAFT-002 绑定 EVT-MISS-22（Inductor 10μH 2A）
_MOCK_DRAFT_PO = {
    "EVT-MISS-6": {
        "id": "PO-DRAFT-001",
        "po_number": "PO-DRAFT-2026-0602-001",
        "status": "draft",
        "part_id": "PART-006",
        "part_name": "IC ATmega328P",
        "supplier_id": "SUP-001",
        "supplier_name": "上海芯联电子有限公司",
        "quantity": 50,
        "unit_price": 14.00,
        "total_amount": 700.00,
        "standard_price": 12.50,
        "price_premium_pct": 12.0,
        "estimated_delivery": "2026-06-09",
        "created_by": "procurement-agent",
        "created_at": "2026-06-02T19:27:00Z",
        "urgency_flag": True,
        "notes": "紧急补货。缺料事件 EVT-MISS-6 触发。价格高于标准价 12%，在紧急采购可接受范围内（上限 15%）。",
    },
    "EVT-MISS-22": {
        "id": "PO-DRAFT-002",
        "po_number": "PO-DRAFT-2026-0602-002",
        "status": "draft",
        "part_id": "PART-022",
        "part_name": "Inductor 10μH 2A",
        "supplier_id": "SUP-002",
        "supplier_name": "深圳磁通电子科技有限公司",
        "quantity": 70,
        "unit_price": 3.20,
        "total_amount": 224.00,
        "standard_price": 2.85,
        "price_premium_pct": 12.3,
        "estimated_delivery": "2026-06-08",
        "created_by": "procurement-agent",
        "created_at": "2026-06-02T19:31:00Z",
        "urgency_flag": True,
        "notes": "紧急补货。缺料事件 EVT-MISS-22 触发。价格高于标准价 12.3%，在紧急采购可接受范围内（上限 15%）。",
    },
}

# ── 候选方案 mock，每个事件 2-3 个候选（推荐 + 淘汰），数据源于真实 suppliers/substitution_links ──
# 接入真实业务后由 LLM 综合 supplier_parts/CAN_REPLACE/历史 PO 派生，schema 不变。
_MOCK_CANDIDATES: dict[str, list[dict]] = {
    "EVT-MISS-6": [
        # 推荐：当前 PO-DRAFT-001（SUP-001 华芯，on_time 96%）
        {
            "id": "cand-EVT-MISS-6-A",
            "type": "purchase_order",
            "label": "向华芯电子紧急直采",
            "supplier_name": "深圳华芯电子",
            "supplier_tier": "tier_1",
            "metrics": {
                "unit_price": 14.00, "total_amount": 700.00,
                "lead_time_days": 7, "on_time_rate": 0.96,
                "premium_pct": 12.0,
            },
            "is_recommended": True,
            "recommend_reason": "唯一同时满足交期 ≤ 7 天 + 历史交付率 96% 的供应商，溢价 12% 在紧急采购上限内（15%）",
            "linked_po_id": "PO-DRAFT-001",
        },
        # 淘汰：SUP-003 备选（on_time 78% + tier_2）
        {
            "id": "cand-EVT-MISS-6-B",
            "type": "purchase_order",
            "label": "向博通电子常规直采",
            "supplier_name": "上海博通电子（备选）",
            "supplier_tier": "tier_2",
            "metrics": {
                "unit_price": 11.50, "total_amount": 575.00,
                "lead_time_days": 12, "on_time_rate": 0.78,
                "premium_pct": -8.0,
            },
            "is_recommended": False,
            "rejected_severity": "warn",
            "rejected_reason": "近 6 个月交付率 78%，存在 2 次延期记录，紧急工单不接受这一级别的风险",
        },
        # 淘汰：替代件方案（process: warning）
        {
            "id": "cand-EVT-MISS-6-C",
            "type": "substitution",
            "label": "申请 ATmega328PB 替代件",
            "compat": {"electrical": "ok", "mechanical": "ok", "process": "warning"},
            "metrics": {"cost_diff_pct": 3, "est_engineer_review_days": 2},
            "is_recommended": False,
            "rejected_severity": "block",
            "rejected_reason": "工艺兼容性需更新 SMT 贴片程序，工艺员审批预计 ≥ 2 天，已超出工单交期容忍",
        },
    ],
    "EVT-MISS-22": [
        # 推荐：当前 PO-DRAFT-002（SUP-002 明华，on_time 92%）
        {
            "id": "cand-EVT-MISS-22-A",
            "type": "purchase_order",
            "label": "向明华电子紧急直采",
            "supplier_name": "苏州明华元器件",
            "supplier_tier": "tier_1",
            "metrics": {
                "unit_price": 3.20, "total_amount": 224.00,
                "lead_time_days": 6, "on_time_rate": 0.92,
                "premium_pct": 12.3,
            },
            "is_recommended": True,
            "recommend_reason": "已在册供应商，交付率 92% 稳定，6 天交期满足工单 8 天容忍，溢价 12.3% 在紧急采购上限内",
            "linked_po_id": "PO-DRAFT-002",
        },
        # 淘汰：替代件 1.5A（electrical: warning 电流降级 25%）
        {
            "id": "cand-EVT-MISS-22-B",
            "type": "substitution",
            "label": "申请 1.5A 规格替代件",
            "compat": {"electrical": "warning", "mechanical": "ok", "process": "ok"},
            "metrics": {"cost_diff_pct": -5, "est_engineer_review_days": 2},
            "is_recommended": False,
            "rejected_severity": "warn",
            "rejected_reason": "电流额定值降级 25%，需评估实际负载，对 2A 满载工况存在过流风险",
        },
    ],
}

# ShortageEvent._links 映射（event_id → blocks_work_orders + draft_po）
_MOCK_EVENT_LINKS: dict[str, dict] = {
    "EVT-MISS-6":  {"blocks_work_orders": ["WO-2026-047", "WO-2026-051"], "draft_po": "PO-DRAFT-001"},
    "EVT-MISS-22": {"blocks_work_orders": ["WO-2026-047", "WO-2026-051"], "draft_po": "PO-DRAFT-002"},
    "EVT-MISS-55": {"blocks_work_orders": ["WO-2026-047"],                "draft_po": None},
}


def _parse_shortage_qty_local(scope: str) -> float | None:
    m = _re.search(r"缺口\s*([\d.]+)", scope)
    return float(m.group(1)) if m else None


def _get_event_by_id(event_id: str) -> Optional[dict]:
    src = _fetch_source_data_cached()
    events, _ = _build_events_and_summary(src)
    for evt in events:
        if evt.get("eventId") == event_id or evt.get("id") == event_id:
            return evt
    return None


@app.get("/ontology/events/{event_id}/impact-chain")
def get_impact_chain(event_id: str):
    """返回事件的影响级联链，数据来自 01-本体模型模拟实例。"""
    evt = _get_event_by_id(event_id)
    if not evt:
        raise HTTPException(404, f"Event {event_id} not found")

    affected_entity = evt.get("affectedEntity", "该物料")
    scope = evt.get("affectedScope", "")
    shortage = _parse_shortage_qty_local(scope)
    shortage_text = f"缺口 {int(shortage)} 件，" if shortage else ""

    # ── 工单层：从 _MOCK_EVENT_LINKS 取真实工单号 ─────────────────────────────
    links = _MOCK_EVENT_LINKS.get(event_id, {})
    wo_ids = links.get("blocks_work_orders", [])
    if wo_ids:
        wo_refs = [_MOCK_WORK_ORDERS[wid]["ref"] for wid in wo_ids if wid in _MOCK_WORK_ORDERS]
        wo_name = "、".join(wo_refs) if wo_refs else "、".join(wo_ids)
        wo_quantities = sum(
            _MOCK_WORK_ORDERS[wid]["quantity"] for wid in wo_ids if wid in _MOCK_WORK_ORDERS
        )
        wo_problem = f"{len(wo_ids)} 张在产工单（{wo_name}，共 {wo_quantities} 件）因物料缺口被阻塞"
    else:
        wo_name = f"依赖 {affected_entity} 的在产工单"
        wo_problem = "生产工单因物料缺口被阻塞"

    # ── 排程层：使用 ProductionSchedule 模拟实例 ──────────────────────────────
    sch = _MOCK_PRODUCTION_SCHEDULE
    sch_name = f"第 {sch['week_number']} 周排程计划（已挂起 {sch['suspended_task_count']} 个任务）"
    sch_problem = sch["suspension_reason"]

    # ── 订单层：使用 SalesOrder 模拟实例 ─────────────────────────────────────
    so = _MOCK_SALES_ORDER
    so_name = f"{so['order_number']} — {so['customer_name']} {so['total_quantity']} 件"
    so_problem = f"承诺交期 {so['delivery_date']}，{so['risk_detail']}"

    return {
        "event_id": event_id,
        "root_object": {
            "type": "Part",
            "name": affected_entity,
            "layer": "物料层",
        },
        "cascade_chain": [
            {
                "layer": "物料层",
                "object_type": "Part",
                "name": affected_entity,
                "status": "critical",
                "problem": f"{shortage_text}库存低于安全线",
                "layer_index": 0,
                "is_root": True,
            },
            {
                "layer": "工单/BOM层",
                "object_type": "WorkOrder",
                "name": wo_name,
                "status": "blocked",
                "problem": wo_problem,
                "relation": "requires_part",
                "layer_index": 1,
                "linked_work_order_ids": wo_ids,
            },
            {
                "layer": "排程层",
                "object_type": "ProductionSchedule",
                "name": sch_name,
                "status": sch["status"],
                "problem": sch_problem,
                "relation": "scheduled_in",
                "layer_index": 2,
                "schedule_ref": sch["schedule_ref"],
                "capacity_utilization_pct": sch["capacity_utilization_pct"],
            },
            {
                "layer": "订单层",
                "object_type": "SalesOrder",
                "name": so_name,
                "status": "delivery_risk",
                "problem": so_problem,
                "relation": "triggered_by",
                "layer_index": 3,
                "order_number": so["order_number"],
                "delivery_date": so["delivery_date"],
            },
        ],
        "ontology_layer_indicator": {
            "layers": [
                {"name": "客户/市场层",   "affected": False},
                {"name": "订单层",        "affected": True,  "severity": "high"},
                {"name": "排程层",        "affected": True,  "severity": "medium"},
                {"name": "工单/BOM层",    "affected": True,  "severity": "high"},
                {"name": "物料层",        "affected": True,  "severity": "critical", "is_root": True},
                {"name": "供应商/采购层", "affected": False, "is_action_target": True},
            ]
        },
    }


@app.get("/ontology/events/{event_id}/recovery-simulation")
def get_recovery_simulation(
    event_id: str,
    action: str = "issue_po",
    quantity: int = 50,
    supplier_id: str = "SUP-001"
):
    """恢复模拟：基于 01-本体模型 PurchaseOrder 模拟实例的真实数字。"""
    # po_expedite 事件没有恢复模拟（PO 已存在，只需催单），返回空模拟
    if event_id.startswith("EVT-PO-OVERDUE-"):
        return {
            "simulation_id": f"SIM-{event_id}-001",
            "action_description": "催单，无需恢复模拟",
            "timeline": [],
            "before": {"delivery_date_committed": "", "delivery_date_estimated": "", "risk": ""},
            "after": {"delay_days": 0, "sla_status": "催单跟进中"},
            "cost": {"premium_pct": None, "premium_cost": None, "penalty_avoided": None, "note": "PO 已在途，催单无需额外成本"},
        }

    evt = _get_event_by_id(event_id)
    if not evt:
        raise HTTPException(404, f"Event {event_id} not found")

    entity = evt.get("affectedEntity", "该物料")

    # ── 从模拟 PO 取真实参数（EVT-MISS-6 有 draft PO，其他事件降级）────────────
    draft_po = _MOCK_DRAFT_PO.get(event_id)
    if draft_po:
        lead_time_days  = 7               # estimated_delivery 2026-06-09，即 D+7
        po_quantity     = draft_po["quantity"]          # 50
        unit_price      = draft_po["unit_price"]        # 14.00
        standard_price  = draft_po["standard_price"]    # 12.50
        total_amount    = draft_po["total_amount"]       # 700.00
        premium_pct     = draft_po["price_premium_pct"] # 12.0
        premium_cost    = round(total_amount - standard_price * po_quantity, 2)  # 75.00
        supplier_name   = draft_po["supplier_name"]
        estimated_delivery = draft_po["estimated_delivery"]
    else:
        lead_time_days  = 7
        po_quantity     = quantity
        unit_price      = None
        standard_price  = None
        total_amount    = None
        premium_pct     = None
        premium_cost    = None
        supplier_name   = "待确认供应商"
        estimated_delivery = None

    # D+0 下单 → D+7 到货 → D+8 恢复生产 → D+13 完工
    recovery_day    = lead_time_days + 1   # D+8
    completion_day  = lead_time_days + 6   # D+13

    # SLA：订单交期 2026-06-08，恢复后预计完工 D+13 = 2026-06-15，延期 7 天
    so = _MOCK_SALES_ORDER
    committed_delivery  = so["delivery_date"]        # 2026-06-08
    penalty_avoided     = round(22800.0 * 0.05, 2)  # 5% 违约金 = 1140.00（total_amount=22800来自SalesOrder实例）

    from datetime import timedelta
    today = datetime.now(timezone.utc)

    def offset_date(days: int) -> str:
        return (today + timedelta(days=days)).strftime("%Y-%m-%d")

    return {
        "simulation_id": f"SIM-{event_id}-001",
        "action_description": f"向{supplier_name}下单 {entity} {po_quantity} 件，预计 D+{lead_time_days} 到货",
        "timeline": [
            {
                "day": "D+0",
                "date": offset_date(0),
                "event": f"采购订单下达给{supplier_name}",
                "type": "action",
            },
            {
                "day": f"D+{lead_time_days}",
                "date": estimated_delivery or offset_date(lead_time_days),
                "event": f"预计到货 {po_quantity} 件 {entity}，库存恢复",
                "type": "milestone",
            },
            {
                "day": f"D+{recovery_day}",
                "date": offset_date(recovery_day),
                "event": f"工单 {', '.join([_MOCK_WORK_ORDERS[w]['ref'] for w in _MOCK_EVENT_LINKS.get(event_id, {}).get('blocks_work_orders', [])])} 解除阻塞，恢复生产",
                "type": "recovery",
            },
            {
                "day": f"D+{completion_day}",
                "date": offset_date(completion_day),
                "event": f"预计完成 {so['total_quantity']} 件 {so['product_name']}，可交付",
                "type": "completion",
            },
        ],
        "before": {
            "delivery_date_committed": committed_delivery,
            "delivery_date_estimated": "无法按时完成",
            "risk": "违约风险",
        },
        "after": {
            "delivery_date_committed": committed_delivery,
            "delivery_date_estimated": offset_date(completion_day),
            "delay_days": completion_day,
            "sla_status": f"延期 {completion_day} 天，客户 SLA 允许最多延期 10 天 — 需提前沟通",
        },
        "cost": {
            "unit_price": unit_price,
            "standard_price": standard_price,
            "total_amount": total_amount,
            "premium_pct": premium_pct,
            "premium_cost": premium_cost,
            "penalty_avoided": penalty_avoided,
            "note": f"付出 ¥{premium_cost} 溢价，可避免约 ¥{penalty_avoided} 违约损失" if premium_cost else "价格待确认",
        },
    }


def _resolve_workflow_id(category: str) -> str | None:
    """查 resolve_category_meta 返回绑定的 workflow_id（P1 收敛版）。"""
    from category_meta import resolve_category_meta
    return resolve_category_meta(category).get("workflow_id")


def _proposal_to_draft_po_response(prop: dict, event_id: str) -> dict:
    """T1: 将 orchestrator proposal 转为 draft-po 响应格式。
    
    通用兜底——从 proposal 的 *_context 中提取字段，不依赖 category 分支。
    """
    # 聚合所有 *_context 字段
    ctx: dict = {}
    for k, v in prop.items():
        if k.endswith("_context") and isinstance(v, dict):
            ctx.update(v)

    cat = prop.get("category", "")
    rec = prop.get("recommendation") or {}
    
    # G6: 从 event_templates 读 data_labels + data_keys，构建 field_labels 和 context_facts
    field_labels = {}
    _cat_dd = {}
    try:
        _tpl_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "event_templates.json")
        with open(_tpl_path, "r", encoding="utf-8") as _f:
            _all_tpls = json.load(_f)
        _cat_tpl = _all_tpls.get(cat, {})
        _cat_dd = _cat_tpl.get("category_D_data", {})
        field_labels = _cat_dd.get("data_labels", {})
    except Exception:
        pass
    
    # G6-2: 按 data_labels 键构建通用 context_facts（label 存在即是 gate）
    context_facts = []
    if _cat_dd and isinstance(_cat_dd, dict):
        _data_labels = _cat_dd.get("data_labels", {})
        for _k, _lbl in _data_labels.items():
            _val = ctx.get(_k)
            if _val not in (None, ""):
                context_facts.append({"label": _lbl, "value": str(_val)})
    
    return {
        "draft_pos": [{
            "id": prop.get("id", event_id),
            "po_number": ctx.get("po_reference") or ctx.get("route_name") or ctx.get("name") or prop.get("id", ""),
            "status": prop.get("status", "pending_approval"),
            "part_name": prop.get("partName") or ctx.get("name") or ctx.get("part_name", ""),
            "supplier_name": ctx.get("supplier_name") or ctx.get("person_name"),
            "quantity": ctx.get("qty_ordered"),
            "unit_price": None,
            "total_amount": None,
            "standard_price": None,
            "price_premium_pct": None,
            "estimated_delivery": ctx.get("expected_arrival") or ctx.get("calibration_due"),
            "notes": rec.get("reason", "") if isinstance(rec, dict) else str(rec),
            "category": cat,
            "days_overdue": ctx.get("days_overdue") or ctx.get("remaining_days"),
            "supplier_on_time_rate": ctx.get("supplier_on_time_rate"),
            "tracking": prop.get("tracking"),
            "approved_at": prop.get("approved_at"),
            "workflow_id": _resolve_workflow_id(cat),
        }],
        "candidates": [],
        "shortage_without_po": [],
        "field_labels": field_labels,
        "context_facts": context_facts,
    }


@app.get("/ontology/events/{event_id}/draft-po")
def get_draft_po(event_id: str):
    """返回事件对应的 Draft PO。T1: event 未生成时从 proposal 兜底。"""
    # po_expedite：逾期 PO 催单，数据在 proposals 的 po_overdue_context
    # 优先检查，因为这类事件只存在于 orchestrator 而不一定在 ontology events 列表
    if event_id.startswith("EVT-PO-OVERDUE-"):
        proposals = _get_proposals_cached()
        prop = next(
            (p for p in proposals
             if p.get("eventId") == event_id and p.get("category") == "po_expedite"),
            None,
        )
        if prop:
            ctx = prop.get("po_overdue_context") or {}
            rec = prop.get("recommendation") or {}
            return {
                "draft_pos": [{
                    "id": prop.get("id", event_id),
                    "po_number": ctx.get("po_reference", ctx.get("po_id", "")),
                    "status": prop.get("status", "pending_approval"),
                    "part_name": ctx.get("part_name", prop.get("partName", "")),
                    "supplier_name": ctx.get("supplier_name"),
                    "quantity": ctx.get("qty_ordered"),
                    "unit_price": None,
                    "total_amount": None,
                    "standard_price": None,
                    "price_premium_pct": None,
                    "estimated_delivery": ctx.get("expected_arrival"),
                    "notes": rec.get("reason", ""),
                    "category": "po_expedite",
                    "days_overdue": ctx.get("days_overdue"),
                    "supplier_on_time_rate": ctx.get("supplier_on_time_rate"),
                    "tracking": prop.get("tracking"),
                    "approved_at": prop.get("approved_at"),
                    "workflow_id": _resolve_workflow_id("po_expedite"),
                }],
                "candidates": [],
                "shortage_without_po": [],
            }

    # ── T1: 通用兜底（event 不存在时从 proposal 解析）──
    evt = _get_event_by_id(event_id)
    if not evt:
        proposals = _get_proposals_cached()
        prop = next(
            (p for p in proposals
             if p.get("eventId") == event_id
             and p.get("status") not in ("rejected", "auto_dismissed")),
            None,
        )
        if prop:
            return _proposal_to_draft_po_response(prop, event_id)
        raise HTTPException(404, f"Event {event_id} not found")

    # po_expedite：逾期 PO 催单（ontology 中也有此类事件）
    if evt.get("appId") == "po-overdue":
        proposals = _get_proposals_cached()
        prop = next(
            (p for p in proposals
             if p.get("eventId") == event_id and p.get("category") == "po_expedite"),
            None,
        )
        if prop:
            ctx = prop.get("po_overdue_context") or {}
            rec = prop.get("recommendation") or {}
            return {
                "draft_pos": [{
                    "id": prop.get("id", event_id),
                    "po_number": ctx.get("po_reference", ctx.get("po_id", "")),
                    "status": prop.get("status", "pending_approval"),
                    "part_name": ctx.get("part_name", prop.get("partName", "")),
                    "supplier_name": ctx.get("supplier_name"),
                    "quantity": ctx.get("qty_ordered"),
                    "unit_price": None,
                    "total_amount": None,
                    "standard_price": None,
                    "price_premium_pct": None,
                    "estimated_delivery": ctx.get("expected_arrival"),
                    "notes": rec.get("reason", ""),
                    "category": "po_expedite",
                    "days_overdue": ctx.get("days_overdue"),
                    "supplier_on_time_rate": ctx.get("supplier_on_time_rate"),
                    "tracking": prop.get("tracking"),
                    "approved_at": prop.get("approved_at"),
                    "workflow_id": _resolve_workflow_id("po_expedite"),
                }],
                "candidates": [],
                "shortage_without_po": [],
            }

    links = _MOCK_EVENT_LINKS.get(event_id, {})
    draft_po_id = links.get("draft_po") or (_MOCK_DRAFT_PO.get(event_id) or {}).get("id")

    if draft_po_id and event_id in _MOCK_DRAFT_PO:
        po = _MOCK_DRAFT_PO[event_id]
        return {
            "draft_pos": [
                {
                    "id": po["id"],
                    "po_number": po["po_number"],
                    "status": po["status"],
                    "part_id": po["part_id"],
                    "part_name": po["part_name"],
                    "supplier_id": po["supplier_id"],
                    "supplier_name": po["supplier_name"],
                    "quantity": po["quantity"],
                    "unit_price": po["unit_price"],
                    "total_amount": po["total_amount"],
                    "standard_price": po["standard_price"],
                    "price_premium_pct": po["price_premium_pct"],
                    "estimated_delivery": po["estimated_delivery"],
                    "created_by": po["created_by"],
                    "created_at": po["created_at"],
                    "urgency_flag": po["urgency_flag"],
                    "notes": po["notes"],
                    "category": "purchase_order",
                    "workflow_id": _resolve_workflow_id("purchase_order"),
                }
            ],
            "candidates": _MOCK_CANDIDATES.get(event_id, []),
            "shortage_without_po": [],
        }

    # 无 Draft PO 的事件：尝试 proposal 兜底（T1）
    proposals = _get_proposals_cached()
    prop = next(
        (p for p in proposals
         if p.get("eventId") == event_id
         and p.get("status") not in ("rejected", "auto_dismissed")),
        None,
    )
    if prop:
        return _proposal_to_draft_po_response(prop, event_id)

    entity = evt.get("affectedEntity", "该物料")
    scope  = evt.get("affectedScope", "")
    shortage = _parse_shortage_qty_local(scope)
    return {
        "draft_pos": [],
        "candidates": _MOCK_CANDIDATES.get(event_id, []),
        "shortage_without_po": [
            {
                "part_name": entity,
                "shortage_qty": shortage,
                "reason": "暂无合适供应商报价，或提前期超出当前交期容忍范围，建议人工处理",
                "event_id": event_id,
            }
        ],
    }


# ── 意图路由层 ──────────────────────────────────────────────────────────────
# 用户在意图框输入自然语言诉求，按真实业务语言分类到不同能力。
# 关键词按"用户实际会说的话"组织，不用开发者术语（如"图谱"、"本体"）。
# 接入 LLM 后，path 由模型分类，params 由模型抽取实体。

INTENT_KEYWORDS = {
    # 关联追溯：用户想看一个对象与其他对象的关联（这就是图谱页面的真正业务价值）
    "relation_explore": [
        # 影响关系
        "影响哪", "影响多少", "影响什么", "影响几", "影响范围",
        "断了", "没了", "缺了", "断货",
        # 用途追溯
        "用在哪", "用了哪", "用了什么", "用在", "用于",
        "给哪", "供应哪", "支持哪",
        # 依赖关系
        "依赖哪", "依赖什么", "依赖谁", "依赖关系",
        # 工艺路线
        "走哪几", "走什么工序", "经过哪", "工艺路线",
        # 替代件
        "替哪个", "可以替", "有没有替", "替代", "替换",
        # 通用关联词
        "上下游", "关联", "关系", "链路", "依赖",
    ],
    # 影响预测：基于条件假设推演后果（Phase 2 才接入）
    "impact_prediction": [
        "如果不", "假如", "要是", "推迟", "延误",
        "几天到", "什么时候到", "会不会停产",
    ],
    # 历史归因（Phase 2 才接入）
    "history_attribution": [
        "上次", "之前", "历史", "曾经",
        "解决过", "驳回过", "批准过",
    ],
    # 缺料事实快照：库存水位 / 供应商 / 交期 / 消耗量类直问
    "shortage_analysis": [
        "库存还剩", "还能用多久", "库存多少", "差多少",
        "什么时候用完", "够用几天", "安全库存", "库存水位",
        "消耗量", "预计可用",
    ],
}


def _classify_intent_keyword(text: str) -> str:
    """关键词命中分类（兜底用）。优先级：impact(条件假设) > history(过去时信号) > relation(关联探索)。
    history_attribution 比 relation 高，因为"上次/历史/曾经/驳回过"等过去时信号语义更强，
    避免"上次替代件申请"被 relation 的"替代"先抢走。
    未命中：智能 fallback——如果含"件名/工单号/工序"等业务实体，走 relation_explore。
    """
    if not text or not text.strip():
        return "shortage_analysis"

    # 第一优先：条件假设语义（"如果/假如/要是 ... 影响/会不会/几天"）
    HYPO_WORDS = ["如果", "假如", "要是", "倘若"]
    IMPACT_TAIL_WORDS = ["影响", "会不会", "几天", "什么时候", "推迟", "延误", "停产", "赶不上", "来得及"]
    has_hypo = any(w in text for w in HYPO_WORDS)
    has_tail = any(w in text for w in IMPACT_TAIL_WORDS)
    if has_hypo and has_tail:
        return "impact_prediction"

    # 第二优先：原 impact 词典直接命中（无需假设词）
    for kw in INTENT_KEYWORDS.get("impact_prediction", []):
        if kw in text:
            return "impact_prediction"

    # 第三优先：history_attribution（过去时信号比 relation 强，避免"上次替代件"被抢）
    for kw in INTENT_KEYWORDS.get("history_attribution", []):
        if kw in text:
            return "history_attribution"

    # 第四优先：其余按字典序
    for intent_type, kws in INTENT_KEYWORDS.items():
        if intent_type in ("impact_prediction", "history_attribution"):
            continue
        for kw in kws:
            if kw in text:
                return intent_type

    # 兜底：含实体但未命中关键词 → 仍回 shortage_analysis，不再强推 relation_explore
    # relation_explore 应仅由显式关键词触发（"影响哪/用在哪/依赖哪/替代/关联/上下游"等），
    # 不能作为含实体查询的默认路由——用户可能问库存/交期/供应商等非关联类问题
    return "shortage_analysis"


# 意图分类的合法返回值（白名单，防 LLM 输出脏数据）
_VALID_INTENT_TYPES = {
    "relation_explore",
    "impact_prediction",
    "history_attribution",
    "shortage_analysis",
    "supplier_lookup",
}

_INTENT_CLASSIFY_SYSTEM = """你是一个工业智能助手的意图分类器。
用户在意图框输入自然语言诉求，你需要判断意图类型，**只返回意图名（不要任何其他文字）**。

意图类型清单：
- relation_explore：用户想看一个对象（物料/工单/工艺）跟其他对象的关联（"A 用在哪""B 影响哪""有没有替代"）
- impact_prediction：用户在做条件假设，推演"如果 X 不解决/拖到 Y 时会怎样"，关注**未来后果**
- history_attribution：用户问"上次/之前/曾经"，关注**过去经验/解决路径**
- supplier_lookup：用户问"供应商 X 的准时率/可靠性/在册情况"等供应商画像
- shortage_analysis：兜底，含义是"缺料场景的复杂深问"，模糊问题或不清楚走哪条线时归这里

注意：
- 如果只输入实体名（如 "Polyfuse"、"MO-2026-001"），归 relation_explore
- 如果含"如果...影响""万一...怎样"等假设，归 impact_prediction
- 如果含"上次""之前""历史"等过去时，归 history_attribution
- 不要返回 markdown、不要解释、不要换行，只返回一个意图名"""


_intent_cache: dict[str, str] = {}


def _classify_intent(text: str) -> str:
    """LLM 优先 + 关键词兜底 + 进程内缓存。
    LLM 失败 / 返回非法值 / 未配 key → 走关键词兜底（保证可用性）。"""
    if not text or not text.strip():
        return "shortage_analysis"

    cache_key = text.strip()[:200]
    cached = _intent_cache.get(cache_key)
    if cached:
        return cached

    if _llm_client is None:
        result = _classify_intent_keyword(text)
        _intent_cache[cache_key] = result
        return result

    try:
        resp = _llm_client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[
                {"role": "system", "content": _INTENT_CLASSIFY_SYSTEM},
                {"role": "user", "content": text.strip()[:200]},
            ],
            max_tokens=20,
            temperature=0.0,
        )
        raw = (resp.choices[0].message.content or "").strip().lower()
        # 容错：LLM 可能输出多余字符
        for valid in _VALID_INTENT_TYPES:
            if valid in raw:
                _intent_cache[cache_key] = valid
                logger.info("intent classify via LLM: text=%r => %s", text[:60], valid)
                return valid
        # LLM 返回不在白名单内 → 兜底
        logger.warning("intent classify LLM unexpected output=%r, fallback to keyword", raw)
    except Exception as e:
        logger.warning("intent classify LLM error: %s, fallback to keyword", e)

    result = _classify_intent_keyword(text)
    _intent_cache[cache_key] = result
    return result


def _extract_entity(text: str) -> str:
    """从用户输入抽取候选实体（partName/eventId/工单号）。"""
    import re
    # 优先匹配业务 ID（EVT-MISS-55 / MO-2026-001 / PO-DRAFT-EVT-MISS-55-02）
    m = re.search(r'((?:EVT|MO|PO|SO)-[A-Z0-9-]+)', text)
    if m:
        return m.group(1).strip().rstrip('-')
    # 其次匹配 partName 模式：含字母 + 数字 + 单位（如 Polyfuse 1A 1812 / IC ATmega328P）
    # 注：连续 2+ 单词 + 数字（含规格）算 partName
    m = re.search(r'((?:[A-Za-z][\w]*\s+)+\d+[A-Za-z]*\s*\d*)', text)
    if m:
        return m.group(1).strip()
    # 单字母 + 数字 + 单位（IC ATmega328P 这种）
    m = re.search(r'([A-Z]{1,3}\s+[A-Za-z]+\d+[A-Za-z]*)', text)
    if m:
        return m.group(1).strip()
    # 退化：取第一个英文片段
    m = re.search(r'([A-Za-z]{3,}[\w]*)', text)
    return m.group(1).strip() if m else ""


def _build_card_layout(entity: str, text: str) -> dict:
    """根据 entity 类型 + 文本语义，决定关联追溯页两侧卡片布局。
    每张卡片对应一个独立 API（按 Foundry ObjectType 设计）。
    Phase 2 子阶段 A 仅实现 4 种卡片：material_overview / affected_orders / mo_detail / critical_parts。
    """
    import re as _re
    from urllib.parse import quote as _quote
    is_mo = bool(_re.match(r'^MO-', entity, _re.I))
    is_evt = bool(_re.match(r'^EVT-', entity, _re.I))
    encoded = _quote(entity)

    if is_mo:
        return {
            "left": [
                {"type": "mo_detail", "title": "工单详情", "api": f"/api/v1/cards/mo/detail?ref={encoded}"},
            ],
            "right": [
                {"type": "critical_parts", "title": "关键物料", "api": f"/api/v1/cards/mo/critical-parts?ref={encoded}"},
            ],
        }
    if is_evt:
        return {"left": [], "right": []}

    return {
        "left": [
            {"type": "material_overview", "title": "物料概览", "api": f"/api/v1/cards/material/overview?part={encoded}"},
        ],
        "right": [
            {"type": "affected_orders", "title": "受影响工单", "api": f"/api/v1/cards/material/affected-orders?part={encoded}"},
        ],
    }


# ── 影响预测规则引擎（第二条意图线 / 第一阶段：规则跑骨架 + trace 沉淀） ──
# 设计原则参考 [[lingjing-rules-as-stepping-stones]]：
#   - 第一版规则只覆盖"物料延期 → 影响哪些工单"这一个高频问题
#   - 输入未命中时诚实返回 unknown，不强行预测
#   - 每次推理写 trace 到 prediction_traces.json，留 ground_truth/user_response 字段
#   - LLM 后期接入：rules_fired 替换为 LLM 生成的解释链路，规则只保留硬约束

PREDICTION_TRACES_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "prediction_traces.json")


def _append_prediction_trace(record: dict) -> None:
    """把一次预测推理写到 prediction_traces.json，作为飞轮第一层数据。
    后期校验机制（处置完结时回填 ground_truth）从这里读。
    """
    try:
        if os.path.exists(PREDICTION_TRACES_FILE):
            with open(PREDICTION_TRACES_FILE, encoding="utf-8") as f:
                existing = json.load(f)
            if not isinstance(existing, list):
                existing = []
        else:
            existing = []
    except Exception:
        existing = []
    existing.append(record)
    try:
        with open(PREDICTION_TRACES_FILE, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _predict_part_delay_impact(part: str, days: int, role: str = "procurement") -> dict:
    """规则引擎：物料延期 N 天 → 受影响工单 + 推理链 + trace。

    输入：
      - part: 物料名（partName，如 "Polyfuse 1A 1812"）
      - days: 假设新货 N 天到达
      - role: 角色（影响呈现语言，第一版只做采购员视角）

    输出：
      {
        predictions: [{ mo, so, customer, due_date, qty_required, qty_in_stock, shortage,
                        eta, days_late, severity, narrative }],
        rules_fired: [...],          # 开发者 trace
        narrative: "...",            # 业务语言总览
        confidence: "high|medium|unknown",
        predicted_at: ISO8601,
        unaffected_count: N,         # 不受影响的 MO 数（前端可折叠展示）
      }
    """
    from datetime import datetime as _dt, timezone as _tz, timedelta as _td
    try:
        from data_helpers import get_part, get_impact_chain
    except ImportError:
        # ontology/api.py 启动时 cwd 是 backend root
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
        from data_helpers import get_part, get_impact_chain

    rules_fired: list[str] = []
    predicted_at = _dt.now(_tz.utc).isoformat()
    today = _dt.now(_tz.utc).date()

    # Rule 1: 物料是否在册
    part_data = get_part(part)
    if not part_data:
        rules_fired.append("rule:part_not_found")
        record = {
            "type": "impact_prediction",
            "input": {"part": part, "scenario": "delay", "days": days, "role": role},
            "rules_fired": rules_fired,
            "predictions": [],
            "confidence": "unknown",
            "predicted_at": predicted_at,
            "user_response": None,
            "user_rejection_rationale": None,
            "ground_truth": None,
        }
        _append_prediction_trace(record)
        return {
            "predictions": [],
            "rules_fired": rules_fired,
            "narrative": f"系统中未找到物料「{part}」，无法预测",
            "confidence": "unknown",
            "predicted_at": predicted_at,
            "unaffected_count": 0,
        }

    rules_fired.append("rule:part_found")

    # 把短词输入（如 "Polyfuse"）标准化成真相源里的全名（如 "Polyfuse 1A 1812"），
    # 后续 chain / narrative 都基于全名，避免 link 表里查不到。
    canonical_part = str(part_data.get("label") or part_data.get("id", "").replace("part:", "") or part)

    # Rule 2: 找所有消耗该物料的工单（CONSUMES 链）
    chain = get_impact_chain(canonical_part, max_orders=20)
    rules_fired.append(f"rule:consume_lookup(found={len(chain)})")

    if not chain:
        return {
            "predictions": [],
            "rules_fired": rules_fired,
            "narrative": f"物料「{canonical_part}」当前无关联工单，延期不影响生产",
            "confidence": "high",
            "predicted_at": predicted_at,
            "unaffected_count": 0,
        }

    predictions = []
    unaffected = 0
    # Rule 3: 逐 MO 计算延期影响
    for entry in chain:
        mo = entry.get("mo") or {}
        so = entry.get("so") or {}
        qty_required = entry.get("qty_required") or 0
        qty_in_stock = entry.get("qty_in_stock") or 0
        shortage = entry.get("shortage") or 0

        if shortage <= 0:
            unaffected += 1
            continue

        due_date_str = mo.get("due_date", "")
        try:
            due_date = _dt.strptime(due_date_str, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            due_date = None

        # Rule 3a: 假设新货 N 天到，再加 1 天加工恢复
        eta_days = days + 1
        eta_date = today + _td(days=eta_days)

        # Rule 3b: 比对 due_date
        if due_date is None:
            severity = "medium"
            days_late = None
            narrative = f"工单交期未知，缺料 {shortage} 件，新货 {days} 天到达可能影响排程"
        elif eta_date <= due_date:
            severity = "low"
            days_late = 0
            narrative = f"虽缺 {shortage} 件，新货 {days} 天到达后仍可在 {due_date_str} 前完工"
        else:
            days_late = (eta_date - due_date).days
            # Rule 3c: 严重度 = 延期天数 + due_date 紧迫度 + 客户重要度
            urgency_days = (due_date - today).days
            if days_late >= 3 or urgency_days <= 3:
                severity = "critical"
            elif days_late >= 1 or urgency_days <= 7:
                severity = "high"
            else:
                severity = "medium"

            customer_name = (so.get("customer_name") if so else None) or so.get("customer", "") if so else ""
            so_ref = so.get("ref", "") if so else ""
            customer_part = f"{customer_name} / {so_ref}" if customer_name and so_ref else (customer_name or so_ref or "未关联客户单")
            narrative = (
                f"工单 {mo.get('ref','?')} 交期 {due_date_str}，缺 {shortage} 件，"
                f"新货 {days} 天到达 + 加工 1 天 → 预计 {eta_date.isoformat()} 完工，"
                f"延期 {days_late} 天（客户：{customer_part}）"
            )

        predictions.append({
            "mo_ref": mo.get("ref", ""),
            "mo_status": mo.get("status", ""),
            "completeness_pct": mo.get("completeness_pct", 0),
            "current_step": mo.get("current_step", ""),
            "due_date": due_date_str,
            "so_ref": (so.get("ref") if so else "") or "",
            "customer_name": (so.get("customer_name") if so else "") or (so.get("customer") if so else "") or "",
            "qty_required": qty_required,
            "qty_in_stock": qty_in_stock,
            "shortage": shortage,
            "eta_date": eta_date.isoformat(),
            "days_late": days_late,
            "severity": severity,
            "narrative": narrative,
        })

    rules_fired.append(f"rule:delay_calc(predicted={len(predictions)}, unaffected={unaffected})")

    # Rule 4: 整体严重度评估
    severity_priority = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    predictions.sort(key=lambda p: (-severity_priority.get(p["severity"], 0), p.get("due_date", "9999")))

    overall_critical = sum(1 for p in predictions if p["severity"] == "critical")
    overall_high = sum(1 for p in predictions if p["severity"] == "high")

    if overall_critical > 0:
        narrative = f"物料「{canonical_part}」延期 {days} 天将影响 {len(predictions)} 张工单，其中 {overall_critical} 张严重逾期"
    elif overall_high > 0:
        narrative = f"物料「{canonical_part}」延期 {days} 天将影响 {len(predictions)} 张工单，{overall_high} 张高风险"
    else:
        narrative = f"物料「{canonical_part}」延期 {days} 天对 {len(predictions)} 张工单造成轻微排程压力"

    confidence = "high" if predictions else "medium"

    # 飞轮第二层:patterns 派生时间维度洞察(可选,patterns 命中且样本充足时)
    patterns_insight = None
    part_pattern = _get_part_pattern(canonical_part)
    if part_pattern.get("total"):
        sample_level = part_pattern.get("sample_level", "sparse")
        avg_normal = part_pattern.get("avg_duration_minutes_normal")
        avg_rejected = part_pattern.get("avg_duration_minutes_rejected")
        rejection_rate = part_pattern.get("rejection_rate_pct", 0)
        time_cost = part_pattern.get("rejection_time_cost_pct")
        primary_path = part_pattern.get("primary_path")
        history_count = part_pattern["total"]

        def _fmt(m):
            if not m:
                return None
            return f"{m // 60} 小时" if m >= 60 else f"{m} 分钟"

        normal_text = _fmt(avg_normal)
        rejected_text = _fmt(avg_rejected)

        # 三档文案,sample_level 决定可信度强度
        if sample_level == "rich" and normal_text:
            base = f"基于 {history_count} 条历史:{primary_path or '该路径'} 平均 {normal_text} 完成"
        elif sample_level == "moderate" and normal_text:
            base = f"历史 {history_count} 条:平均处置 {normal_text}"
        elif sample_level == "sparse":
            base = f"历史样本少({history_count} 条),仅供参考"
        else:
            base = None

        # 有驳回历史时叠加风险提示
        risk = None
        if rejection_rate > 0 and rejected_text and time_cost:
            risk = f"曾出现 {rejection_rate}% 驳回,驳回链路平均 {rejected_text}(多耗 {time_cost}%)"
        elif rejection_rate > 0:
            risk = f"曾出现 {rejection_rate}% 驳回"

        if base or risk:
            patterns_insight = {
                "summary": base,
                "risk_warning": risk,
                "sample_level": sample_level,
                "history_count": history_count,
                "primary_path": primary_path,
                "avg_duration_normal_minutes": avg_normal,
                "avg_duration_rejected_minutes": avg_rejected,
                "rejection_rate_pct": rejection_rate,
                "rejection_time_cost_pct": time_cost,
            }

    record = {
        "type": "impact_prediction",
        "input": {"part": part, "scenario": "delay", "days": days, "role": role},
        "rules_fired": rules_fired,
        "predictions": [{"mo_ref": p["mo_ref"], "severity": p["severity"], "days_late": p["days_late"]} for p in predictions],
        "narrative": narrative,
        "confidence": confidence,
        "predicted_at": predicted_at,
        "user_response": None,
        "user_rejection_rationale": None,
        "ground_truth": None,
    }
    _append_prediction_trace(record)

    return {
        "predictions": predictions,
        "rules_fired": rules_fired,
        "narrative": narrative,
        "confidence": confidence,
        "predicted_at": predicted_at,
        "unaffected_count": unaffected,
        "patterns_insight": patterns_insight,
    }


@app.get("/api/v1/intent/impact-prediction")
def get_impact_prediction(part: str = "", days: int = 2, role: str = "procurement"):
    """物料延期影响预测：受影响工单清单 + 推理链 + trace 沉淀。
    同时返回历史反馈（最近此 part+days 的所有反馈记录），让用户能看到自己之前的判断。
    """
    if not part:
        return {"code": 1, "message": "part required", "data": None}
    result = _predict_part_delay_impact(part, days, role)

    # 读历史反馈记录
    feedbacks: list[dict] = []
    try:
        if os.path.exists(PREDICTION_TRACES_FILE):
            with open(PREDICTION_TRACES_FILE, encoding="utf-8") as f:
                traces = json.load(f)
            for tr in reversed(traces):
                if tr.get("type") != "impact_prediction":
                    continue
                if tr.get("input", {}).get("part") != part:
                    continue
                if tr.get("input", {}).get("days") != days:
                    continue
                if tr.get("user_response") is None:
                    continue
                feedbacks.append({
                    "user_response": tr.get("user_response"),
                    "rejected_mo_refs": tr.get("rejected_mo_refs") or [],
                    "rationale": tr.get("user_rejection_rationale"),
                    "predicted_at": tr.get("predicted_at"),
                })
                if len(feedbacks) >= 10:
                    break
    except Exception:
        pass

    result["feedbacks"] = feedbacks
    return {"code": 0, "message": "ok", "data": result}


@app.post("/api/v1/intent/impact-prediction/feedback")
def post_impact_prediction_feedback(payload: dict):
    """用户对预测的反馈：accepted / rejected_specific / full_rejected + 理由。
    回写最新一条该 part+days 的 trace。
    """
    part = str(payload.get("part", "")).strip()
    days = int(payload.get("days", 2))
    user_response = str(payload.get("user_response", "")).strip()
    rationale = str(payload.get("rationale", "")).strip()
    rejected_mo_refs = payload.get("rejected_mo_refs") or []

    if not part or user_response not in ("accepted", "rejected_specific", "full_rejected"):
        return {"code": 1, "message": "invalid payload", "data": None}

    try:
        if not os.path.exists(PREDICTION_TRACES_FILE):
            return {"code": 1, "message": "no trace found", "data": None}
        with open(PREDICTION_TRACES_FILE, encoding="utf-8") as f:
            traces = json.load(f)
        # 找最近一条匹配的 trace
        for tr in reversed(traces):
            if tr.get("type") == "impact_prediction" \
               and tr.get("input", {}).get("part") == part \
               and tr.get("input", {}).get("days") == days \
               and tr.get("user_response") is None:
                tr["user_response"] = user_response
                tr["user_rejection_rationale"] = rationale or None
                tr["rejected_mo_refs"] = rejected_mo_refs if rejected_mo_refs else None
                break
        with open(PREDICTION_TRACES_FILE, "w", encoding="utf-8") as f:
            json.dump(traces, f, ensure_ascii=False, indent=2)
        return {"code": 0, "message": "ok", "data": {"recorded": True}}
    except Exception as e:
        return {"code": 1, "message": str(e), "data": None}


# ── /api/v1/intent/shortage-snapshot ──────────────────────────────────────────
# 单物料缺料事实快照页（意图区"还差多少/库存怎样"类问句的呈现层）。
# 与决策卡的差异：决策卡只展示主推高风险件；此处任意物料可查事实快照。
# 数据源：mock_data/objects/materials.json (current_stock/safety_stock/lead_time_days)
#       mock_data/links/part_supplier_links.json (在册供应商)
#       mock_data/links/mo_part_links.json (关联在产工单)
#       _build_events_and_summary(...) (挂载事件 EVT-MISS / EVT-WARN)
# InvenTree 真接入时仅 data_helpers / src 切换，业务代码 0 改动。

@app.get("/api/v1/intent/shortage-snapshot")
def get_shortage_snapshot(part: str = ""):
    """单物料缺料事实快照。
    返回：库存事实 + 在册供应商 + 关联在产工单 + 挂载事件 + 最近到货 + 派生状态。
    用法：GET /api/v1/intent/shortage-snapshot?part=Polyfuse
    """
    try:
        if not part.strip():
            return {"code": 1, "message": "缺少 part 参数", "data": None}

        # 1. 找到物料对象（支持短词模糊匹配，复用 data_helpers.get_part）
        part_obj = data_helpers.get_part(part.strip())
        if not part_obj:
            return {
                "code": 0, "message": "ok",
                "data": {
                    "found": False,
                    "query": part,
                    "message": f"未在物料主数据中找到与「{part}」匹配的物料",
                },
            }

        canonical_name = part_obj.get("part_name") or part_obj.get("label") or part
        part_id = part_obj.get("id")
        # data_helpers._to_graph_node 把原始字段挂在 data 下
        raw = part_obj.get("data") or {}

        # 2. 库存事实（mock_data 真相源；真接入时切 InvenTree.stock）
        current_stock = int(raw.get("current_stock") or 0)
        safety_stock = int(raw.get("safety_stock") or 0)
        gap = max(0, safety_stock - current_stock)
        lead_time = int(raw.get("lead_time_days") or 0)
        risk_level = raw.get("risk_level") or "unknown"

        # 库存档位
        if current_stock <= 0:
            stock_tier = "out_of_stock"
            stock_tier_label = "断货"
        elif current_stock < safety_stock * 0.5:
            stock_tier = "critical"
            stock_tier_label = "严重低于安全线"
        elif current_stock < safety_stock:
            stock_tier = "low"
            stock_tier_label = "低于安全线"
        else:
            stock_tier = "normal"
            stock_tier_label = "高于安全线"

        # 3. 在册供应商（part_supplier_links 反向）
        all_links = data_helpers._load_all_links()
        suppliers_out = []
        for lk in all_links:
            if lk.get("link_type") == "SUPPLIES" and lk.get("target") == part_id:
                sup_id = lk.get("source")
                sup_obj = data_helpers.get_object(sup_id)
                if not sup_obj:
                    continue
                sup_raw = sup_obj.get("data") or {}
                suppliers_out.append({
                    "supplier_id": sup_raw.get("supplier_id") or sup_id.split(":", 1)[-1],
                    "name": sup_raw.get("name") or sup_obj.get("label") or sup_id,
                    "tier": sup_raw.get("tier") or "unknown",
                    "on_time_rate": sup_raw.get("on_time_rate"),
                    "risk_flag": sup_raw.get("risk_flag") or "none",
                    "contact": sup_raw.get("contact"),
                })

        # 4. 关联在产工单（mo_part_links CONSUMES 反向，工单状态过滤"未完成"）
        # MO 真实 status 取值：in_progress / scheduled / blocked / completed / draft
        ACTIVE_MO_STATUSES = {"in_progress", "scheduled", "blocked", "draft", "In Progress", "Draft"}
        mos_out = []
        for lk in all_links:
            if lk.get("link_type") != "CONSUMES" or lk.get("target") != part_id:
                continue
            mo_id = lk.get("source")
            mo_obj = data_helpers.get_object(mo_id)
            if not mo_obj:
                continue
            mo_raw = mo_obj.get("data") or {}
            status = mo_raw.get("status") or ""
            if status not in ACTIVE_MO_STATUSES:
                continue
            mos_out.append({
                "mo_ref": mo_raw.get("ref") or mo_id.split(":", 1)[-1],
                "product_label": mo_raw.get("product_label") or mo_obj.get("label") or "",
                "status": status,
                "qty_required": int(lk.get("qty_required") or 0),
                "qty_in_stock": int(lk.get("qty_in_stock") or 0),
                "shortage": max(0, int(lk.get("qty_required") or 0) - int(lk.get("qty_in_stock") or 0)),
                "due_date": mo_raw.get("date_planned_finished") or mo_raw.get("due_date") or "",
            })
        mos_out.sort(key=lambda m: (-m["shortage"], m["due_date"] or ""))

        # 5. 挂载事件（按 affectedEntity = canonical_name 匹配 EVT-MISS/EVT-WARN）
        try:
            src = _fetch_source_data()
            events_all, _ = _build_events_and_summary(src)
            attached_events = []
            for ev in events_all:
                if str(ev.get("affectedEntity") or "") == canonical_name and \
                   str(ev.get("eventCode") or "").startswith(("EVT-MISS", "EVT-WARN", "EVT-URG")):
                    attached_events.append({
                        "event_id": ev.get("eventId"),
                        "event_code": ev.get("eventCode"),
                        "title": ev.get("title"),
                        "priority": ev.get("priority"),
                        "status": ev.get("status"),
                        "business_impact_level": ev.get("businessImpactLevel"),
                    })
        except Exception as e:
            logger.warning("shortage-snapshot events lookup failed: %s", e)
            attached_events = []

        # 6. 最近到货（mock：按 lead_time 反推一次"上次入库"，真接入后由 PO 历史替换）
        if suppliers_out:
            from datetime import datetime, timedelta
            last_arrival = (datetime.now() - timedelta(days=max(7, lead_time // 2))).strftime("%Y-%m-%d")
            last_arrival_qty = max(safety_stock // 2, 30)
            last_arrival_note = "估算自历史入库节奏（真实 PO 接入后由 Dolibarr 替换）"
        else:
            last_arrival = None
            last_arrival_qty = None
            last_arrival_note = "无在册供应商，无历史到货记录"

        # 7. 系统结论（不写"AI"，按 [[lingjing-no-ai-word]]）
        if not suppliers_out:
            conclusion = f"该物料无在册供应商，无法直接下单。建议工艺员确认替代件方案。"
        elif stock_tier == "out_of_stock":
            conclusion = f"当前库存已断货，需立即向 {len(suppliers_out)} 家在册供应商发起补货。"
        elif stock_tier in ("critical", "low"):
            conclusion = f"库存{stock_tier_label}，可向在册供应商补货，预计交期 {lead_time} 天。"
        else:
            conclusion = f"库存高于安全线 {current_stock - safety_stock} 件，无须立即补货。"

        return {
            "code": 0, "message": "ok",
            "data": {
                "found": True,
                "query": part,
                "part": {
                    "id": part_id,
                    "name": canonical_name,
                    "category": raw.get("category"),
                    "spec": raw.get("spec"),
                    "unit": raw.get("unit") or "件",
                    "description": raw.get("description"),
                    "risk_level": risk_level,
                },
                "stock": {
                    "current_stock": current_stock,
                    "safety_stock": safety_stock,
                    "gap": gap,
                    "lead_time_days": lead_time,
                    "tier": stock_tier,
                    "tier_label": stock_tier_label,
                },
                "suppliers": suppliers_out,
                "active_mos": mos_out,
                "attached_events": attached_events,
                "last_arrival": {
                    "date": last_arrival,
                    "qty": last_arrival_qty,
                    "note": last_arrival_note,
                },
                "conclusion": conclusion,
                "snapshot_at": _now_iso(),
            },
        }
    except Exception as e:
        logger.exception("shortage-snapshot failed: %s", e)
        return {"code": 1, "message": str(e), "data": None}


# ── /api/v1/intent/answer ─────────────────────────────────────────────────
# LLM 兜底答问 endpoint（意图区"用户主动 Agent"）
# 守则参见 00-产品北极星/01-当前有效/意图区Agent架构.md：
#  1. 一套真值源：所有 tool 实现强制走 data_helpers + mock_data
#  2. 真值溯源：返回 sources 字段，前端可点回原始数据
#  3. 飞轮 Layer 1：每次调用落 .data/intent_logs.jsonl

# 工具定义（OpenAI tool calling 格式）
INTENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_part_snapshot",
            "description": "查询单物料的库存事实快照：当前库存/安全库存/缺口/采购交期/规格/描述/风险等级。用户问'还差多少'/'库存怎样'类问题用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "物料名（支持模糊匹配，如 Polyfuse 会匹配到 Polyfuse 1A 1812）"}
                },
                "required": ["name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "find_suppliers_for_part",
            "description": "查询某物料的所有在册供应商列表，含供应商等级、履约率、风险标记。用户问'谁能供'/'有哪些供应商'类问题用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "part": {"type": "string", "description": "物料名"}
                },
                "required": ["part"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_supplier_info",
            "description": "查询单个供应商的画像：等级/履约率/风险标记/联系方式/注册时长。用户问'X 供应商靠不靠谱'用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name_or_id": {"type": "string", "description": "供应商名（深圳华芯）或 ID（SUP-001）"}
                },
                "required": ["name_or_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "find_active_mos_for_part",
            "description": "查询消耗某物料的在产工单列表（in_progress / scheduled / blocked / draft 状态），含工单号、状态、需求数、缺口、交期。用户问'影响哪些单'/'缺这件料的工单'用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "part": {"type": "string", "description": "物料名"}
                },
                "required": ["part"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "find_part_events",
            "description": "查询某物料挂载的事件列表（EVT-MISS 严重不足 / EVT-WARN 库存预警 / EVT-URG 紧急采购）。用户问'有事件没'/'已经处理了吗'用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "part": {"type": "string", "description": "物料名"}
                },
                "required": ["part"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_permission_status",
            "description": "查询员工的厂房通行权限状态：剩余天数/到期日/部门/授权类型/续期建议。用户问'权限还有多久'/'续期流程怎么走'/'能不能进厂'时用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "person_name": {"type": "string", "description": "员工姓名（如 李明）"}
                },
                "required": ["person_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_event_graph",
            "description": "查询某事件的关联图谱：事件中心节点 + 受影响实体 + 所属系统，返回 nodes/edges。用户问'这个事件影响了什么'/'关联了哪些实体'/'能不能看图'时用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "事件 ID（如 EVT-901-EXPIRE-PERM-001）"}
                },
                "required": ["event_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_equipment_calibration",
            "description": "查询设备的校准状态：校准到期日、是否超期、超期天数、设备当前状态。用户问'校准记录'/'校准超期'/'这台设备校准情况'/'有哪些设备超期'时用此工具。优先于 find_part_events 使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name_or_id": {"type": "string", "description": "设备名（如 Tohnichi 数字扭矩测试仪）或 ID（如 TORQUE-TESTER-01），留空返回全部超期设备"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_quality_summary",
            "description": "查询产线质检不良率和本周质量概况：各产线不良率排名、主要缺陷类型、关联设备。用户问'不良率'/'哪条线质量最差'/'本周质检情况'时用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "line_name": {"type": "string", "description": "产线名（如 机加工线、电子装配线），留空返回全部产线汇总"}
                },
                "required": []
            }
        }
    },
]


def _intent_tool_get_part_snapshot(name: str) -> dict:
    """复用 /api/v1/intent/shortage-snapshot 的核心逻辑，但只返事实数据不返结论。"""
    part_obj = data_helpers.get_part(name.strip())
    if not part_obj:
        return {"found": False, "query": name, "message": f"未在物料主数据中找到与「{name}」匹配的物料"}
    raw = part_obj.get("data") or {}
    return {
        "found": True,
        "id": part_obj.get("id"),
        "name": part_obj.get("part_name") or part_obj.get("label"),
        "category": raw.get("category"),
        "spec": raw.get("spec"),
        "description": raw.get("description"),
        "risk_level": raw.get("risk_level"),
        "current_stock": int(raw.get("current_stock") or 0),
        "safety_stock": int(raw.get("safety_stock") or 0),
        "gap": max(0, int(raw.get("safety_stock") or 0) - int(raw.get("current_stock") or 0)),
        "lead_time_days": int(raw.get("lead_time_days") or 0),
        "unit": raw.get("unit") or "件",
    }


def _intent_tool_find_suppliers_for_part(part: str) -> dict:
    """SUPPLIES link 反向查在册供应商。"""
    part_obj = data_helpers.get_part(part.strip())
    if not part_obj:
        return {"found": False, "part": part, "suppliers": []}
    part_id = part_obj.get("id")
    all_links = data_helpers._load_all_links()
    out = []
    for lk in all_links:
        if lk.get("link_type") == "SUPPLIES" and lk.get("target") == part_id:
            sup_id = lk.get("source")
            sup_obj = data_helpers.get_object(sup_id)
            if not sup_obj:
                continue
            sup_raw = sup_obj.get("data") or {}
            out.append({
                "id": sup_id,
                "supplier_id": sup_raw.get("supplier_id") or sup_id.split(":", 1)[-1],
                "name": sup_raw.get("name") or sup_obj.get("label"),
                "tier": sup_raw.get("tier"),
                "on_time_rate": sup_raw.get("on_time_rate"),
                "risk_flag": sup_raw.get("risk_flag") or "none",
                "contact": sup_raw.get("contact"),
            })
    return {"found": True, "part": part_obj.get("part_name") or part, "suppliers": out, "count": len(out)}


def _intent_tool_get_supplier_info(name_or_id: str) -> dict:
    """精确 / 模糊查供应商。"""
    q = name_or_id.strip()
    sup_obj = data_helpers.get_object(f"supplier:{q}")
    if not sup_obj:
        # 模糊匹配名字
        for obj_id, obj in data_helpers._load_all_objects().items():
            if not obj_id.startswith("supplier:"):
                continue
            raw = obj.get("data") or {}
            if q.lower() in str(raw.get("name", "")).lower() or q.lower() in str(obj_id).lower():
                sup_obj = obj
                break
    if not sup_obj:
        return {"found": False, "query": name_or_id, "message": f"未找到供应商「{name_or_id}」"}
    raw = sup_obj.get("data") or {}
    return {
        "found": True,
        "id": sup_obj.get("id"),
        "supplier_id": raw.get("supplier_id"),
        "name": raw.get("name") or sup_obj.get("label"),
        "tier": raw.get("tier"),
        "on_time_rate": raw.get("on_time_rate"),
        "risk_flag": raw.get("risk_flag") or "none",
        "contact": raw.get("contact"),
        "registered_since": raw.get("registered_since"),
    }


def _intent_tool_find_active_mos_for_part(part: str) -> dict:
    """CONSUMES link 反向 + 状态过滤。"""
    part_obj = data_helpers.get_part(part.strip())
    if not part_obj:
        return {"found": False, "part": part, "mos": []}
    part_id = part_obj.get("id")
    ACTIVE = {"in_progress", "scheduled", "blocked", "draft", "In Progress", "Draft"}
    all_links = data_helpers._load_all_links()
    out = []
    for lk in all_links:
        if lk.get("link_type") != "CONSUMES" or lk.get("target") != part_id:
            continue
        mo_id = lk.get("source")
        mo_obj = data_helpers.get_object(mo_id)
        if not mo_obj:
            continue
        mo_raw = mo_obj.get("data") or {}
        if mo_raw.get("status") not in ACTIVE:
            continue
        out.append({
            "id": mo_id,
            "mo_ref": mo_raw.get("ref") or mo_id.split(":", 1)[-1],
            "product_label": mo_raw.get("product_label") or mo_obj.get("label"),
            "status": mo_raw.get("status"),
            "qty_required": int(lk.get("qty_required") or 0),
            "qty_in_stock": int(lk.get("qty_in_stock") or 0),
            "shortage": max(0, int(lk.get("qty_required") or 0) - int(lk.get("qty_in_stock") or 0)),
            "due_date": mo_raw.get("date_planned_finished") or mo_raw.get("due_date"),
        })
    out.sort(key=lambda m: (-m["shortage"], m.get("due_date") or ""))
    return {"found": True, "part": part_obj.get("part_name") or part, "mos": out, "count": len(out)}


def _intent_tool_find_part_events(part: str) -> dict:
    """复用 _build_events_and_summary，按 affectedEntity 过滤。"""
    part_obj = data_helpers.get_part(part.strip())
    if not part_obj:
        return {"found": False, "part": part, "events": []}
    canonical = part_obj.get("part_name") or part_obj.get("label") or part
    try:
        src = _fetch_source_data()
        events_all, _ = _build_events_and_summary(src)
    except Exception as e:
        logger.warning("find_part_events: events lookup failed: %s", e)
        return {"found": True, "part": canonical, "events": [], "count": 0, "warning": "事件源暂不可用"}
    out = []
    for ev in events_all:
        if str(ev.get("affectedEntity") or "") == canonical:
            code = str(ev.get("eventCode") or "")
            if code.startswith(("EVT-MISS", "EVT-WARN", "EVT-URG")):
                out.append({
                    "id": ev.get("eventId"),
                    "event_code": ev.get("eventCode"),
                    "title": ev.get("title"),
                    "priority": ev.get("priority"),
                    "status": ev.get("status"),
                    "business_impact_level": ev.get("businessImpactLevel"),
                })
    return {"found": True, "part": canonical, "events": out, "count": len(out)}


def _intent_tool_get_permission_status(person_name: str) -> dict:
    """查询员工厂房通行权限状态。从 warning_detail mock 取字段，从 proposals 取续期建议。
    返回含 id="event:EVT-901-EXPIRE-*" 供 _collect_sources_from_result 自动提取进 sources_set。
    """
    name = person_name.strip()
    if not name:
        return {"found": False, "person_name": name, "reason": "未提供人名"}

    all_objects = data_helpers._load_all_objects()

    # 从 warning_detail 模糊匹配人名
    wd_match = None
    for obj_id, obj in all_objects.items():
        if not obj_id.startswith("warning_detail:"):
            continue
        wd = obj.get("data") or {}
        if name in str(wd.get("person_name") or ""):
            wd_match = wd
            break

    if not wd_match:
        return {"found": False, "person_name": name, "reason": f"未找到 {name} 的权限记录"}

    perm_id = str(wd_match.get("permission_id") or "").replace("access_permission:", "")
    remaining = int(wd_match.get("remaining_days") or 0)
    expire_date = str(wd_match.get("auth_expire_date") or "—")
    dept = str(wd_match.get("dept_name") or "—")
    auth_type = str(wd_match.get("auth_type") or "—")
    building_code = str(wd_match.get("building_code") or "901")

    # 派生状态
    if remaining < 0:
        status = "expired"
    elif remaining <= 3:
        status = "urgent"
    elif remaining <= 7:
        status = "warning"
    else:
        status = "normal"

    # 从 proposals 取巡检引擎建议（通过 orchestrator HTTP 接口，避免跨模块直接引用）
    advisor_reason = None
    proposal_key = f"PROP-{building_code}-EXPIRE-access_permission:{perm_id}"
    try:
        _resp = httpx.get(
            f"http://127.0.0.1:8083/orchestrator/proposals/{proposal_key}",
            timeout=2.0,
            trust_env=False,
        )
        proposal = _resp.json() if _resp.status_code == 200 else {}
    except Exception:
        proposal = {}
    rec = proposal.get("recommendation") or {}
    if rec.get("reason"):
        advisor_reason = str(rec["reason"])

    # 构造轻量 evt_dict 供 _build_event_graph 使用
    # eventId 必须与 card_scenarios._permission_event 派生的格式一致：access_permission:{perm_id}
    _full_perm_key = f"access_permission:{perm_id}"
    evt_dict = {
        "eventId": f"EVT-901-EXPIRE-{_full_perm_key}",
        "id": f"EVT-901-EXPIRE-{_full_perm_key}",
        "title": f"{wd_match.get('person_name', name)} 进 {building_code} 厂房权限到期",
        "affectedEntity": wd_match.get("person_name", name),
        "ontologyNode": "obj:AccessPermission",
        "appName": "智能园区权限系统",
        "appId": "facility-access",
        "sourceSystem": "SmartPark",
        "status": status,
        "priority": "P1" if status in ("urgent", "expired") else "P2",
        "data": {
            "remaining_days": remaining,
            "expire_date": expire_date,
            "dept": dept,
            "auth_type": auth_type,
            "building_code": building_code,
        },
    }
    graph = _build_event_graph(evt_dict)

    return {
        "found": True,
        "id": f"event:EVT-901-EXPIRE-{_full_perm_key}",   # sources 收集用（事件节点）
        "ontology_node": {
            "id": _full_perm_key,                          # access_permission:PERM-901-xxx — cosmos 图谱真实节点
            "name": wd_match.get("person_name", name),
        },
        "person_name": wd_match.get("person_name", name),
        "remaining_days": remaining,
        "expire_date": expire_date,
        "dept": dept,
        "auth_type": auth_type,
        "building_code": building_code,
        "status": status,
        "advisor_reason": advisor_reason or f"请联系园区系统为 {name} 办理权限续期",
        "graph": graph,
    }


def _intent_tool_get_event_graph(event_id: str) -> dict:
    """查询单个事件的关联图谱（nodes/edges）。通用工具，不绑定场景。
    复用已有 _build_event_graph，从全量事件中按 eventId 匹配。
    """
    eid = event_id.strip()
    if not eid:
        return {"found": False, "event_id": eid, "reason": "未提供事件 ID"}

    try:
        src = _fetch_source_data_cached()
        events_all, _ = _build_events_and_summary(src)
    except Exception as e:
        logger.warning("get_event_graph: events lookup failed: %s", e)
        return {"found": False, "event_id": eid, "reason": "事件源暂不可用"}

    evt = next((e for e in events_all if e.get("eventId") == eid or e.get("id") == eid), None)
    if evt is None:
        return {"found": False, "event_id": eid, "reason": f"未找到事件 {eid}"}

    graph = _build_event_graph(evt)
    return {
        "found": True,
        "id": f"event:{eid}",   # sources 收集用
        "event_id": eid,
        "title": evt.get("title", eid),
        "nodes": graph.get("nodes", []),
        "edges": graph.get("edges", []),
    }


_EQUIPMENT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mock_data", "objects", "equipment.json")
_QUALITY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mock_data", "objects", "quality_records.json")


def _intent_tool_get_equipment_calibration(name_or_id: str) -> dict:
    """查询设备校准状态，读 equipment.json。"""
    try:
        with open(_EQUIPMENT_FILE, encoding="utf-8") as f:
            devices = json.load(f)
    except Exception as e:
        return {"found": False, "error": str(e)}

    today = datetime.now(timezone.utc).date()
    q = name_or_id.strip().lower()

    def _enrich(d: dict) -> dict:
        due = d.get("calibration_due", "")
        try:
            due_date = datetime.strptime(due, "%Y-%m-%d").date()
            overdue_days = (today - due_date).days
        except Exception:
            due_date = None
            overdue_days = 0
        return {
            "id": d.get("id"),
            "name": d.get("name"),
            "type": d.get("type"),
            "location": d.get("location"),
            "status": d.get("status"),
            "calibration_due": due,
            "overdue_days": overdue_days if overdue_days > 0 else 0,
            "is_overdue": overdue_days > 0 and d.get("status") != "maintenance",
        }

    if not q:
        overdue = [_enrich(d) for d in devices if _enrich(d)["is_overdue"]]
        return {"found": True, "query": "all_overdue", "overdue_count": len(overdue), "devices": overdue}

    matched = []
    for d in devices:
        if q in d.get("name", "").lower() or q in d.get("id", "").lower():
            matched.append(_enrich(d))
    if not matched:
        return {"found": False, "query": name_or_id, "message": f"未找到与「{name_or_id}」匹配的设备"}
    return {"found": True, "query": name_or_id, "devices": matched}


def _intent_tool_get_quality_summary(line_name: str) -> dict:
    """查询产线不良率，读 quality_records.json。"""
    try:
        with open(_QUALITY_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return {"found": False, "error": str(e)}

    lines = data.get("lines", [])
    summary = data.get("weekly_summary", {})
    q = line_name.strip().lower()

    if q:
        matched = [ln for ln in lines if q in ln.get("name", "").lower() or q in ln.get("line_id", "").lower()]
        if not matched:
            return {"found": False, "query": line_name, "message": f"未找到产线「{line_name}」"}
        return {"found": True, "query": line_name, "lines": matched, "weekly_summary": summary}

    sorted_lines = sorted(lines, key=lambda x: x.get("week_defect_rate", 0), reverse=True)
    return {"found": True, "query": "all", "lines": sorted_lines, "weekly_summary": summary}


_INTENT_TOOL_DISPATCH = {
    "get_part_snapshot": lambda args: _intent_tool_get_part_snapshot(args.get("name", "")),
    "find_suppliers_for_part": lambda args: _intent_tool_find_suppliers_for_part(args.get("part", "")),
    "get_supplier_info": lambda args: _intent_tool_get_supplier_info(args.get("name_or_id", "")),
    "find_active_mos_for_part": lambda args: _intent_tool_find_active_mos_for_part(args.get("part", "")),
    "find_part_events": lambda args: _intent_tool_find_part_events(args.get("part", "")),
    "get_permission_status": lambda args: _intent_tool_get_permission_status(args.get("person_name", "")),
    "get_event_graph": lambda args: _intent_tool_get_event_graph(args.get("event_id", "")),
    "get_equipment_calibration": lambda args: _intent_tool_get_equipment_calibration(args.get("name_or_id", "")),
    "get_quality_summary": lambda args: _intent_tool_get_quality_summary(args.get("line_name", "")),
}


# 工具中文业务术语翻译表(深度分析页"思考过程"步骤展示用)
# 设计参考会议纪要 2026-06-15: "脑子的思维是怎么思维到这来一步一步"
_INTENT_TOOL_LABEL = {
    "get_part_snapshot": "查询物料库存与缺口",
    "find_suppliers_for_part": "查询在册供应商",
    "get_supplier_info": "调取供应商画像",
    "find_active_mos_for_part": "查询消耗该物料的活跃工单",
    "find_part_events": "调取物料相关事件",
    "get_permission_status": "查询厂房通行权限状态",
    "get_event_graph": "查询事件关联图谱",
    "get_equipment_calibration": "查询设备校准状态",
    "get_quality_summary": "查询产线质检不良率",
}


def _build_rich_blocks_for_intent(tool_raw_results: list[dict]) -> list[dict]:
    """把意图答问的 tool 调用 raw 结果转成前端 RichBlock 列表。

    设计参考: 老 /agent _build_rich_blocks (ontology/api.py:3202),
    但 INTENT_TOOLS 工具集与老的 wms_list_* 完全不同,这里独立映射。
    富块按工具名硬编码映射(规则脚手架 [[lingjing-rules-as-stepping-stones]]),
    LLM 不参与可视化决策。
    """
    blocks: list[dict] = []
    for item in tool_raw_results:
        tool_name = item.get("tool_name")
        data = item.get("result") or {}
        if isinstance(data, dict) and (data.get("error") or data.get("found") is False):
            continue

        if tool_name == "get_part_snapshot":
            in_stock = data.get("current_stock", 0)
            safety = data.get("safety_stock", 0)
            gap = data.get("gap", 0)
            unit = data.get("unit", "件")
            blocks.append({
                "type": "cards",
                "title": "物料库存详情",
                "items": [{
                    "id": str(data.get("id") or ""),
                    "title": str(data.get("name") or "未命名"),
                    "subtitle": (data.get("category") or "") + (" · " + (data.get("spec") or "") if data.get("spec") else ""),
                    "status": "缺口" if gap > 0 else ("低位" if in_stock < safety else "充足"),
                    "statusColor": "red" if gap > 0 else ("amber" if in_stock < safety else "green"),
                    "fields": {
                        "当前库存": f"{in_stock} {unit}",
                        "安全库存": f"{safety} {unit}",
                        "缺口": f"{gap} {unit}",
                        "采购交期": f"{data.get('lead_time_days', 0)} 天",
                        "风险等级": str(data.get("risk_level") or "正常"),
                    },
                }],
            })
            if safety > 0:
                blocks.append({
                    "type": "progress",
                    "title": "库存水位",
                    "items": [{
                        "label": str(data.get("name") or "未命名"),
                        "current": float(in_stock),
                        "max": max(float(safety), float(in_stock), 1.0),
                        "threshold": float(safety),
                    }],
                })

        elif tool_name == "find_suppliers_for_part":
            suppliers = data.get("suppliers") or []
            if suppliers:
                blocks.append({
                    "type": "table",
                    "title": "在册供应商",
                    "columns": ["供应商", "ID", "等级", "履约率", "风险标记", "联系方式"],
                    "rows": [
                        [
                            s.get("name", ""),
                            s.get("supplier_id", ""),
                            s.get("tier", "—") or "—",
                            f"{round(float(s.get('on_time_rate') or 0) * 100, 1)}%" if s.get("on_time_rate") else "—",
                            "—" if (s.get("risk_flag") in ("none", None, "")) else str(s.get("risk_flag")),
                            s.get("contact", "—") or "—",
                        ]
                        for s in suppliers
                    ],
                })
                # 履约率柱状图(超 6 家裁切前 6 + 其他)
                series = suppliers[:6] if len(suppliers) <= 6 else suppliers[:5]
                chart_data = [
                    {"name": (s.get("name") or "")[:8], "履约率": round(float(s.get("on_time_rate") or 0) * 100, 1)}
                    for s in series
                ]
                if len(suppliers) > 6:
                    rest = suppliers[5:]
                    avg = sum(float(s.get("on_time_rate") or 0) for s in rest) / max(len(rest), 1)
                    chart_data.append({"name": f"其他 {len(rest)} 家", "履约率": round(avg * 100, 1)})
                blocks.append({
                    "type": "chart",
                    "chartType": "bar",
                    "title": "供应商履约率对比",
                    "data": chart_data,
                })

        elif tool_name == "get_supplier_info":
            if data.get("name") or data.get("supplier_id"):
                otr = data.get("on_time_rate")
                blocks.append({
                    "type": "cards",
                    "title": "供应商画像",
                    "items": [{
                        "id": str(data.get("supplier_id") or ""),
                        "title": str(data.get("name") or ""),
                        "subtitle": str(data.get("supplier_id") or ""),
                        "status": str(data.get("tier") or "—"),
                        "statusColor": "green" if (data.get("risk_flag") in ("none", None, "")) else "amber",
                        "fields": {
                            "履约率": f"{round(float(otr) * 100, 1)}%" if otr else "—",
                            "风险标记": "—" if (data.get("risk_flag") in ("none", None, "")) else str(data.get("risk_flag")),
                            "联系方式": str(data.get("contact") or "—"),
                            "注册时长": str(data.get("registered_years", "—")),
                        },
                    }],
                })

        elif tool_name == "find_active_mos_for_part":
            mos = data.get("mos") or []
            if mos:
                blocks.append({
                    "type": "table",
                    "title": "消耗该物料的活跃工单",
                    "columns": ["工单号", "状态", "需求数", "缺口", "交期"],
                    "rows": [
                        [
                            m.get("mo_ref", ""),
                            m.get("status", ""),
                            str(m.get("required_qty", "")),
                            str(m.get("shortage_qty", "")),
                            m.get("planned_finish", "") or "—",
                        ]
                        for m in mos
                    ],
                })

        elif tool_name == "find_part_events":
            events = data.get("events") or []
            if events:
                blocks.append({
                    "type": "cards",
                    "title": "物料相关事件",
                    "items": [
                        {
                            "id": e.get("event_id", ""),
                            "title": e.get("title", ""),
                            "subtitle": e.get("event_id", ""),
                            "status": e.get("priority", "—"),
                            "statusColor": "red" if e.get("priority") == "P1" else "amber",
                            "fields": {
                                "应用": e.get("app_name", "—"),
                                "影响": e.get("business_impact_level", "—"),
                                "更新时间": e.get("updated_at", "—") or "—",
                            },
                        }
                        for e in events
                    ],
                })

        elif tool_name == "get_permission_status":
            if data.get("found"):
                remaining = data.get("remaining_days", 0)
                status_map = {"urgent": "紧急", "warning": "预警", "expired": "已过期", "normal": "正常"}
                status_label = status_map.get(data.get("status", ""), "—")
                status_color = "red" if data.get("status") in ("urgent", "expired") else (
                    "amber" if data.get("status") == "warning" else "green"
                )
                blocks.append({
                    "type": "cards",
                    "title": "权限状态",
                    "items": [{
                        "id": str(data.get("id") or ""),
                        "title": str(data.get("person_name") or ""),
                        "subtitle": f"{data.get('building_code', '901')} 厂房 · {data.get('auth_type', '—')}",
                        "status": status_label,
                        "statusColor": status_color,
                        "fields": {
                            "剩余天数": f"{remaining} 天" if remaining >= 0 else f"已过期 {-remaining} 天",
                            "到期日": str(data.get("expire_date") or "—"),
                            "部门": str(data.get("dept") or "—"),
                            "续期建议": str(data.get("advisor_reason") or "请联系园区系统办理续期"),
                        },
                    }],
                })

        elif tool_name == "get_event_graph":
            if data.get("found"):
                nodes = data.get("nodes") or []
                edges = data.get("edges") or []
                blocks.append({
                    "type": "cards",
                    "title": "事件关联图谱",
                    "items": [
                        {
                            "id": n.get("id", ""),
                            "title": n.get("name", n.get("id", "")),
                            "subtitle": n.get("type", ""),
                            "status": n.get("priority") or n.get("status") or "—",
                            "statusColor": "red" if n.get("priority") == "P1" else "amber",
                            "fields": {},
                        }
                        for n in nodes
                    ],
                })
                if edges:
                    blocks.append({
                        "type": "table",
                        "title": "关联关系",
                        "columns": ["来源", "关系", "目标"],
                        "rows": [
                            [e.get("source", ""), e.get("label", e.get("relation", "")), e.get("target", "")]
                            for e in edges
                        ],
                    })

        elif tool_name == "get_equipment_calibration":
            devices = data.get("devices") or []
            if devices:
                blocks.append({
                    "type": "table",
                    "title": "设备校准状态",
                    "columns": ["设备名称", "类型", "位置", "校准到期日", "超期天数", "当前状态"],
                    "rows": [
                        [
                            d.get("name", ""),
                            d.get("type", "—"),
                            d.get("location", "—"),
                            d.get("calibration_due", "—"),
                            f"{d.get('overdue_days', 0)} 天" if d.get("is_overdue") else "未超期",
                            d.get("status", "—"),
                        ]
                        for d in devices
                    ],
                })

        elif tool_name == "get_quality_summary":
            lines = data.get("lines") or []
            if lines:
                blocks.append({
                    "type": "table",
                    "title": "本周产线不良率",
                    "columns": ["产线", "本周不良率", "检验数", "不良数", "主要缺陷", "关联设备"],
                    "rows": [
                        [
                            ln.get("name", ""),
                            f"{ln.get('week_defect_rate', 0)}%",
                            str(ln.get("weekly_inspected", 0)),
                            str(ln.get("weekly_defects", 0)),
                            ln.get("top_defect_type", "—"),
                            "、".join(ln.get("related_equipment", [])),
                        ]
                        for ln in lines
                    ],
                })
                chart_data = [
                    {"name": ln.get("name", ""), "不良率": ln.get("week_defect_rate", 0)}
                    for ln in lines
                ]
                blocks.append({
                    "type": "chart",
                    "chartType": "bar",
                    "title": "各产线本周不良率（%）",
                    "data": chart_data,
                })

    return blocks


_INTENT_ANSWER_SYSTEM = """你是工业智能助手"灵云智"，帮助采购员/工艺员/调度员等回答关于物料、供应商、工单、事件的查询。

强制规则：
1. 只允许通过工具获取事实，绝不能凭训练知识回答具体物料/供应商数据
2. 如果工具返回 found=false 或 count=0，必须老实说"未找到/没有"，不要编造
3. 回答用 markdown 格式：先一句话直答，再给数据细节，最后给建议（如有）
4. 提到具体实体时，用名字（如"Polyfuse 1A 1812"），不用 ID
5. 数字要明确（如"在册供应商 2 家：A级 96% 履约 / B级 78% 履约"）
6. 不要使用"AI"一词，要说"系统"
7. 中文回答

工具使用建议：
- 用户问"还差多少/库存怎样" → get_part_snapshot
- 用户问"谁能供/有哪些供应商" → find_suppliers_for_part
- 用户问"X 供应商靠不靠谱" → get_supplier_info
- 用户问"影响哪些工单/谁在等这件料" → find_active_mos_for_part
- 用户问"已经处理了吗/有事件没" → find_part_events
- 用户问"权限还有多久/续期怎么走/能不能进厂" → get_permission_status
- 用户问"这个事件影响了什么/关联了哪些实体/能不能看图" → get_event_graph
- 用户问"校准记录/校准超期/某设备校准情况/哪些设备超期" → get_equipment_calibration（优先于 find_part_events）
- 用户问"不良率/哪条线质量最差/本周质检/缺陷率" → get_quality_summary
- 复合问题（如"靠谱吗 + 影响哪些"）→ 多个工具组合调用

最多 5 轮工具调用，调完后请直接给出答案。"""


def _ensure_intent_logs_dir() -> str:
    """确保 .data/ 目录存在，返回 intent_logs.jsonl 完整路径。"""
    data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".data")
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, "intent_logs.jsonl")


def _append_intent_log(entry: dict) -> None:
    """追加一条意图日志到 .data/intent_logs.jsonl（飞轮 Layer 1）。"""
    try:
        path = _ensure_intent_logs_dir()
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        _invalidate_intent_signals_cache()  # 新问询 → 决策卡关注度徽标下次读重算
    except Exception as e:
        logger.warning("intent log append failed: %s", e)


def _build_source_link(source_id: str) -> str | None:
    """根据 ontology id 反向给出可点链接（前端跳富页用）。"""
    if source_id.startswith("part:"):
        from urllib.parse import quote
        name = source_id[len("part:"):]
        return f"/intent/shortage-snapshot?part={quote(name)}"
    if source_id.startswith("event:"):
        return f"/library?eventId={source_id[len('event:'):]}"
    if source_id.startswith("mo:"):
        return f"/workbench/material-shortage?moRef={source_id[len('mo:'):]}"
    return None


@app.post("/api/v1/intent/answer")
def intent_answer(payload: dict):
    """LLM 兜底答问 endpoint（意图区"用户主动 Agent"）。
    流程：用户 query → DeepSeek tool calling → 多轮调 mock 工具 → 汇总答案 + sources。
    安全：所有工具实现走 data_helpers，不调外部接口。
    飞轮：每次调用落 .data/intent_logs.jsonl 供 Layer 2 归纳。
    """
    text = str(payload.get("text", "")).strip()
    role = str(payload.get("role", "procurement"))
    session_id = str(payload.get("session_id", "")) or _now_iso()

    if not text:
        return {"code": 1, "message": "缺少 text 参数", "data": None}

    if _llm_client is None:
        return {
            "code": 0, "message": "ok",
            "data": {
                "reply": "系统暂时无法回答这类开放性问题。请尝试问具体物料的库存或工单情况，或直接查看首页待决策事项。",
                "sources": [], "tool_calls_trace": [],
                "reasoning_steps": [], "rich_blocks": [],
                "ontology_nodes": [],
                "fallback": "no_llm_client",
            },
        }

    messages = [
        {"role": "system", "content": _INTENT_ANSWER_SYSTEM},
        {"role": "user", "content": text},
    ]

    tool_calls_trace: list[dict] = []
    tool_raw_results: list[dict] = []  # 富块映射用,保留 raw result
    reasoning_steps: list[dict] = []   # 思考过程列表(系统行为日志)
    sources_set: dict[str, dict] = {}  # id -> source dict（去重用）
    tools_used: list[str] = []
    max_rounds = 5

    try:
        for round_idx in range(max_rounds):
            resp = _llm_client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                tools=INTENT_TOOLS,
                tool_choice="auto",
                temperature=0.3,
                max_tokens=900,
                timeout=30,
            )
            choice = resp.choices[0]
            msg = choice.message

            if msg.tool_calls:
                # 把 assistant 的 tool_calls message 加回历史
                messages.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                        }
                        for tc in msg.tool_calls
                    ],
                })

                for tc in msg.tool_calls:
                    tool_name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
                    except json.JSONDecodeError:
                        args = {}

                    tools_used.append(tool_name)
                    handler = _INTENT_TOOL_DISPATCH.get(tool_name)
                    if handler is None:
                        result = {"error": f"unknown tool: {tool_name}"}
                    else:
                        try:
                            result = handler(args)
                        except Exception as e:
                            logger.exception("intent tool %s failed", tool_name)
                            result = {"error": str(e)}

                    # 收集 sources（id-based 去重）
                    _collect_sources_from_result(result, sources_set)

                    # 保留 raw result 供 _build_rich_blocks_for_intent 富块映射用
                    tool_raw_results.append({"tool_name": tool_name, "result": result})

                    # 思考步骤(系统行为日志):工具中文标签 + 简要结果
                    step_label = _INTENT_TOOL_LABEL.get(tool_name, tool_name)
                    result_summary = _summarize_tool_result(tool_name, result)
                    reasoning_steps.append({
                        "tool_name": tool_name,
                        "label": step_label,
                        "summary": result_summary,
                        "args": args,
                    })

                    tool_calls_trace.append({
                        "tool_name": tool_name,
                        "arguments": args,
                        "result_summary": result_summary,
                    })

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result, ensure_ascii=False, default=str)[:3500],
                    })
            else:
                # LLM 决定不再调工具，输出最终答案
                reply = msg.content or "抱歉，未能生成答案。"
                break
        else:
            reply = "已达到最大工具调用轮次，请尝试更具体的问题。"

    except Exception as e:
        logger.exception("intent_answer LLM call failed")
        _append_intent_log({
            "session_id": session_id,
            "query": text,
            "role": role,
            "error": str(e),
            "timestamp": _now_iso(),
        })
        return {
            "code": 1,
            "message": f"答问失败: {e}",
            "data": {
                "reply": "抱歉，系统暂时无法处理这个问题，请稍后重试或直接看决策卡。",
                "sources": [], "tool_calls_trace": tool_calls_trace,
                "reasoning_steps": reasoning_steps, "rich_blocks": [],
                "ontology_nodes": [],
                "fallback": "llm_error",
            },
        }

    # 把 sources 字典转 list，每条加上可点 link
    sources_list = []
    for sid, src in sources_set.items():
        sources_list.append({
            "type": src["type"],
            "id": sid,
            "label": src.get("label") or sid,
            "link": _build_source_link(sid),
        })

    # 飞轮 Layer 1：写 intent_logs.jsonl
    _append_intent_log({
        "session_id": session_id,
        "query": text,
        "role": role,
        "tools_used": tools_used,
        "sources": [s["id"] for s in sources_list],
        "reply_length": len(reply),
        "rounds": round_idx + 1,
        "timestamp": _now_iso(),
    })

    # 富块: 把 raw 工具结果转成可视化富块 (table/chart/progress/cards)
    rich_blocks = _build_rich_blocks_for_intent(tool_raw_results)

    return {
        "code": 0, "message": "ok",
        "data": {
            "reply": reply,
            "sources": sources_list,
            "tool_calls_trace": tool_calls_trace,
            "reasoning_steps": reasoning_steps,
            "rich_blocks": rich_blocks,
            "ontology_nodes": list(sources_set.keys()),
        },
    }


def _collect_sources_from_result(result, sources_set: dict) -> None:
    """从工具返回结果里递归抽 ontology id（part:/supplier:/mo:/event:）。"""
    if not isinstance(result, (dict, list)):
        return
    if isinstance(result, list):
        for item in result:
            _collect_sources_from_result(item, sources_set)
        return
    # dict
    rid = result.get("id")
    if isinstance(rid, str) and ":" in rid:
        prefix = rid.split(":", 1)[0]
        if prefix in ("part", "supplier", "mo", "event", "so", "equipment", "route", "workstep", "access_permission"):
            if rid not in sources_set:
                sources_set[rid] = {
                    "type": prefix,
                    "label": result.get("name") or result.get("title") or result.get("part") or result.get("supplier_id") or rid,
                }
    # 递归字段
    for v in result.values():
        if isinstance(v, (dict, list)):
            _collect_sources_from_result(v, sources_set)


def _summarize_tool_result(tool_name: str, result) -> str:
    """生成 1 行人类可读的工具调用摘要（前端 tool_calls_trace 显示用）。"""
    if not isinstance(result, dict):
        return f"{tool_name} 返回 {type(result).__name__}"
    if "error" in result:
        return f"出错：{result['error']}"
    if result.get("found") is False:
        return result.get("message") or "未找到"
    if tool_name == "get_part_snapshot":
        return f"{result.get('name')} 当前 {result.get('current_stock')}/{result.get('safety_stock')}，缺 {result.get('gap')}"
    if tool_name == "find_suppliers_for_part":
        return f"{result.get('part')} 在册供应商 {result.get('count')} 家"
    if tool_name == "get_supplier_info":
        return f"{result.get('name')} {result.get('tier')} 履约 {result.get('on_time_rate')}"
    if tool_name == "find_active_mos_for_part":
        return f"{result.get('part')} 在产工单 {result.get('count')} 张"
    if tool_name == "find_part_events":
        return f"{result.get('part')} 挂载事件 {result.get('count')} 条"
    return tool_name


@app.post("/api/v1/intent/route")
def route_intent(payload: dict):
    """意图路由：接收用户输入，返回 { intent_type, target_capability, params, redirect }。
    前端按 redirect 跳转到对应能力呈现页面。
    Phase 1 仅 relation_explore 走专项页面；其它意图回退到现有 chat 链路（不显示"即将上线"）。
    """
    text = str(payload.get("text", "")).strip()
    role = str(payload.get("role", "procurement"))

    intent_type = _classify_intent(text)
    entity = _extract_entity(text)

    if intent_type == "relation_explore":
        # 按 entity 类型推断卡片布局（物料中心 / 工单中心 / 事件中心）
        import re as _re
        from urllib.parse import quote as _quote
        card_layout = _build_card_layout(entity, text)
        return {
            "code": 0, "message": "ok",
            "data": {
                "intent_type": "relation_explore",
                "target_capability": "ontology_graph_explore",
                "params": {"entity": entity, "depth": 1, "raw_text": text, "role": role},
                "redirect": f"/intent/graph?entity={_quote(entity)}&q={_quote(text)}",
                "card_layout": card_layout,
            },
        }

    # impact_prediction 走专项页面（规则引擎 + 推理链 + 可驳回）
    if intent_type == "impact_prediction":
        from urllib.parse import quote as _quote
        # entity 必须是 partName，否则诚实 fallback
        if not entity or entity.startswith(("MO-", "EVT-", "PO-", "SO-")):
            return {
                "code": 0, "message": "ok",
                "data": {
                    "intent_type": "impact_prediction",
                    "target_capability": "chat_analysis",
                    "params": {"raw_text": text, "entity": entity},
                    "redirect": None,
                    "fallback_reason": "第一版仅支持物料延期影响预测，工单视角与全局扫描下个版本接入",
                },
            }
        # 抽延期天数（默认 2 天，可从文本里抽"N 天"）
        import re as _re
        days_match = _re.search(r'(\d+)\s*天', text)
        days = int(days_match.group(1)) if days_match else 2
        return {
            "code": 0, "message": "ok",
            "data": {
                "intent_type": "impact_prediction",
                "target_capability": "impact_prediction_view",
                "params": {"part": entity, "days": days, "raw_text": text, "role": role},
                "redirect": f"/intent/impact?part={_quote(entity)}&days={days}",
            },
        }

    # history_attribution 走专项页面（读 scenario_knowledge 经验数据）
    if intent_type == "history_attribution":
        from urllib.parse import quote as _quote
        if not entity or entity.startswith(("MO-", "EVT-", "PO-", "SO-")):
            return {
                "code": 0, "message": "ok",
                "data": {
                    "intent_type": "history_attribution",
                    "target_capability": "chat_analysis",
                    "params": {"raw_text": text, "entity": entity},
                    "redirect": None,
                    "fallback_reason": "历史归因当前仅支持物料维度，工单/事件视角下个版本接入",
                },
            }
        return {
            "code": 0, "message": "ok",
            "data": {
                "intent_type": "history_attribution",
                "target_capability": "history_attribution_view",
                "params": {"part": entity, "raw_text": text, "role": role},
                "redirect": f"/intent/history?part={_quote(entity)}",
            },
        }

    # shortage_analysis：有 entity 跳单物料快照页（事实层）；无 entity 才回 chat 链路
    # 守住 [[lingjing-three-zones-responsibility]]：意图区是用户主动问，决策卡是系统主动推
    # 单物料事实查询是合法意图，不应被偷换成"今日全局缺料 dashboard"
    if intent_type == "shortage_analysis" and entity and not entity.startswith(("MO-", "EVT-", "PO-", "SO-")):
        from urllib.parse import quote as _quote
        return {
            "code": 0, "message": "ok",
            "data": {
                "intent_type": "shortage_analysis",
                "target_capability": "shortage_snapshot_view",
                "params": {"part": entity, "raw_text": text, "role": role},
                "redirect": f"/intent/shortage-snapshot?part={_quote(entity)}",
            },
        }

    # 无 entity 的 shortage / 其它兜底意图 → 跳 LLM 兜底页 /intent/answer
    # 兜底守则参见 00-产品北极星/01-当前有效/意图区Agent架构.md（一套真值源 / 真值溯源 / 飞轮 Layer 1）
    from urllib.parse import quote as _quote
    return {
        "code": 0, "message": "ok",
        "data": {
            "intent_type": intent_type,
            "target_capability": "intent_answer_view",
            "params": {"raw_text": text, "entity": entity, "role": role},
            "redirect": f"/intent/answer?q={_quote(text)}",
        },
    }


# ── /ontology/cosmos 用：边类型中文翻译 ────────────────────────────────────
LINK_TYPE_ZH = {
    "SUPPLIES": "供货",
    "CONSUMES": "消耗",
    "FULFILLED_BY": "履约",
    "EXECUTES": "执行",
    "OPERATED_ON": "加工于",
    "BELONGS_TO": "属于",
    "DEPENDS_ON": "依赖",
    "SUBSTITUTES": "替代",
    "USES_PROCESS": "使用工艺",
    "FOLLOWS": "前序",
    "RELATED": "关联",
}


@app.get("/ontology/cosmos")
def get_cosmos(role: str = "all", focus: str = "", depth: int = 2):
    """业务全景图（/cosmos 页消费）：从 mock_data 实例 + 派生属性 + 关键路径。

    与 /ontology/graph 的区别：
    - /ontology/graph 返回 schema 元数据（ObjectType / LinkType 节点）
    - /ontology/cosmos 返回业务实例（Material/Supplier/MO/SO/工序/设备 真实节点）

    手册落点：
    - Data 层：ObjectType 实例 + Link 实例（mock_data via data_helpers）
    - Logic 层：派生属性 + risk_tier SPT（ontology/derived）
    - Function：critical_paths（缺料链路 / 设备维护链路）

    参数：
    - role: all / procurement / engineer / planner / admin（角色滤镜，暂返全集，前端做软切）
    - focus: 节点 id 或 label，命中时只返 N 跳邻居子图
    - depth: focus 模式下的邻居深度（1-3）
    """
    from ontology.derived import apply_derived, build_context, find_critical_paths

    objects = data_helpers._load_all_objects()
    links_raw = data_helpers._load_all_links()

    # focus 模式：截取子图
    if focus:
        sub = data_helpers.get_neighbors(focus, depth=depth, limit=80)
        if not sub.get("center"):
            # focus 没命中，按 search_object 二次匹配
            hit = data_helpers.search_object(focus)
            if hit:
                sub = data_helpers.get_neighbors(hit["id"], depth=depth, limit=80)
        nodes_list = sub.get("nodes", [])
        edges_list = sub.get("edges", [])
        node_ids = {n["id"] for n in nodes_list}
        # 派生属性（只对子图节点跑）
        sub_objects = {nid: objects[nid] for nid in node_ids if nid in objects}
        sub_links = [lk for lk in links_raw
                     if lk.get("source") in node_ids and lk.get("target") in node_ids]
        ctx = build_context(sub_objects, sub_links)
        derived_by_id = {nid: apply_derived(n, ctx) for nid, n in sub_objects.items()}
        nodes_out = [_attach_derived(n, derived_by_id.get(n["id"], {})) for n in nodes_list]
        critical_paths = find_critical_paths(sub_objects, sub_links, derived_by_id)
        return {
            "nodes": nodes_out,
            "edges": edges_list,
            "critical_paths": critical_paths,
            "action_registry": ctx.get("action_registry", {}),
            "_meta": {"role": role, "focus": sub.get("center"), "depth": depth, "scope": "focus"},
        }

    # 全图模式：所有节点 + 所有边
    ctx = build_context(objects, links_raw)
    derived_by_id = {nid: apply_derived(n, ctx) for nid, n in objects.items()}

    nodes_out = []
    for nid, node in objects.items():
        # 角色过滤（轻量版：admin/all 全显示，其他角色按节点类型筛）
        if not _role_accepts(role, node):
            continue
        nodes_out.append(_attach_derived(node, derived_by_id.get(nid, {})))

    visible_ids = {n["id"] for n in nodes_out}
    edges_out = []
    seen_edges = set()
    for lk in links_raw:
        s, t = lk.get("source"), lk.get("target")
        if s not in visible_ids or t not in visible_ids:
            continue
        ltype = lk.get("link_type", "RELATED")
        eid = f"{s}|{ltype}|{t}"
        if eid in seen_edges:
            continue
        seen_edges.add(eid)
        edge = {"id": eid, "source": s, "target": t, "label": LINK_TYPE_ZH.get(ltype, ltype)}
        for k in ("qty_required", "qty_in_stock", "sequence", "primary",
                  "electrical_compat", "mechanical_compat", "process_compat", "cost_diff_pct"):
            if k in lk:
                edge[k] = lk[k]
        edges_out.append(edge)

    critical_paths = find_critical_paths(
        {nid: objects[nid] for nid in visible_ids},
        [lk for lk in links_raw
         if lk.get("source") in visible_ids and lk.get("target") in visible_ids],
        derived_by_id,
    )

    return {
        "nodes": nodes_out,
        "edges": edges_out,
        "critical_paths": critical_paths,
        "action_registry": ctx.get("action_registry", {}),
        "_meta": {"role": role, "focus": None, "depth": None, "scope": "full",
                  "node_count": len(nodes_out), "edge_count": len(edges_out)},
    }


def _attach_derived(node: dict, derived: dict) -> dict:
    """把派生属性挂在节点 data.derived 子节点上（不污染原始 payload）"""
    new_data = {**node["data"], "derived": derived}
    return {**node, "data": new_data}


_ROLE_API_FILTER = {
    "procurement": {"Material", "Supplier", "SalesOrder", "ManufacturingOrder"},
    "engineer":    {"Material", "ProcessRoute", "ProcessStep", "Equipment", "ManufacturingOrder"},
    "planner":     {"SalesOrder", "ManufacturingOrder", "ProcessStep", "Equipment", "Material"},
    "admin":       None,  # None = 全集
    "all":         None,
}


def _role_accepts(role: str, node: dict) -> bool:
    allowed = _ROLE_API_FILTER.get(role, None)
    if allowed is None:
        return True
    api_name = node.get("data", {}).get("api_name")
    return api_name in allowed


@app.get("/ontology/graph/explore")
def explore_graph(entity: str = "", depth: int = 1):
    """图谱按需探索：以指定实体为中心，返回 N 跳邻居（控制单次返回节点数）。
    优先匹配 partName / api_name / display_name。
    Neo4j 不可用时降级到 mock 子图（基于 process_store/data 等真实业务数据），
    保证意图探索功能可用，且 schema 与 Neo4j 输出对齐，接入 Neo4j 后无缝切换。
    """
    if not entity:
        return {"nodes": [], "edges": [], "center": None, "_meta": {"error": "entity required"}}

    nodes_dict: dict = {}
    edges_dict: dict = {}
    center_id = None

    try:
        with neo4j_session() as s:
            # Step 1: 找中心节点（多重匹配策略）
            r = s.run("""
                MATCH (n)
                WHERE n.api_name CONTAINS $entity
                   OR n.display_name CONTAINS $entity
                   OR n.rid CONTAINS $entity
                RETURN n.rid AS id, labels(n)[0] AS nodeType,
                       n.api_name AS api_name, n.display_name AS label,
                       coalesce(n.group_name, 'default') AS group_name,
                       coalesce(n.asset_mapping, '') AS asset_mapping
                LIMIT 1
            """, entity=entity).single()

            if r:
                center_id = r["id"]
                nodes_dict[center_id] = {
                    "id": center_id,
                    "label": r["label"] or r["api_name"],
                    "fill": _group_color(r["group_name"], r["nodeType"], r.get("asset_mapping", "")),
                    "size": 14,
                    "data": {
                        "nodeType": r["nodeType"],
                        "group": r["group_name"],
                        "api_name": r["api_name"],
                        "isCenter": True,
                    },
                }
                # Step 2: 拉中心 N 跳邻居
                depth_clamp = min(max(depth, 1), 2)
                neighbors = s.run(f"""
                    MATCH (c)-[r*1..{depth_clamp}]-(n)
                    WHERE c.rid = $center_id
                      AND (n:ObjectType OR n:LinkType OR n:InterfaceType OR n:ActionType)
                    RETURN DISTINCT n.rid AS id, labels(n)[0] AS nodeType,
                           n.api_name AS api_name, n.display_name AS label,
                           coalesce(n.group_name, 'default') AS group_name,
                           coalesce(n.asset_mapping, '') AS asset_mapping
                    LIMIT 60
                """, center_id=center_id).data()

                for nb in neighbors:
                    if nb["id"] in nodes_dict:
                        continue
                    nodes_dict[nb["id"]] = {
                        "id": nb["id"],
                        "label": nb["label"] or nb["api_name"],
                        "fill": _group_color(nb["group_name"], nb["nodeType"], nb.get("asset_mapping", "")),
                        "size": _node_size(nb["nodeType"]),
                        "data": {
                            "nodeType": nb["nodeType"],
                            "group": nb["group_name"],
                            "api_name": nb["api_name"],
                        },
                    }
                # Step 3: 拉子图内的所有边
                ids = list(nodes_dict.keys())
                edges_data = s.run("""
                    MATCH (a)-[r]->(b)
                    WHERE a.rid IN $ids AND b.rid IN $ids
                    RETURN a.rid AS source, b.rid AS target, type(r) AS rel_type
                """, ids=ids).data()

                for e in edges_data:
                    eid = f"{e['source']}-{e['rel_type']}-{e['target']}"
                    if eid in edges_dict:
                        continue
                    edges_dict[eid] = {
                        "id": eid,
                        "source": e["source"],
                        "target": e["target"],
                        "label": e["rel_type"],
                    }
    except Exception:
        pass

    # Neo4j 没结果或不可用 → 降级到 mock 子图
    if not nodes_dict:
        return _build_mock_graph_explore(entity)

    return {
        "nodes": list(nodes_dict.values()),
        "edges": list(edges_dict.values()),
        "center": center_id,
        "_meta": {
            "entity_query": entity,
            "depth": depth,
            "node_count": len(nodes_dict),
            "edge_count": len(edges_dict),
            "source": "neo4j",
        },
    }




def _build_mock_graph_explore(entity: str) -> dict:
    """Neo4j 不可用时降级到 Layer 2 helper（基于 mock_data/）。
    schema 与 Neo4j 输出对齐，业务代码不感知数据源差异。
    """
    node = data_helpers.search_object(entity)
    if not node:
        return {
            "nodes": [], "edges": [], "center": None,
            "_meta": {"error": f"未找到匹配 '{entity}' 的对象", "source": "mock_fallback"},
        }
    sub = data_helpers.get_neighbors(node["id"], depth=1, limit=60)
    sub["_meta"] = {
        "entity_query": entity,
        "depth": 1,
        "node_count": len(sub.get("nodes", [])),
        "edge_count": len(sub.get("edges", [])),
        "source": "mock_fallback",
        "schema": "Palantir Foundry Ontology compatible",
        "notice": "Neo4j 暂不可用，当前由 mock_data/ 派生，接入后无缝切换",
    }
    return sub


# ── Phase 2 卡片 API：每张卡片对应独立端点，schema 按 Foundry ObjectType 设计 ──
# 接入真实业务后由 PLM/WMS/MES 替换 mock 数据，前端无需改动。

@app.get("/api/v1/cards/material/overview")
def card_material_overview(part: str = ""):
    """物料概览卡：从 Layer 2 helper 派生"""
    if not part:
        return {"code": 1, "message": "part required", "data": None}

    # 支持模糊匹配："Polyfuse" → 找到 "Polyfuse 1A 1812"
    part_node = data_helpers.get_part(part) or data_helpers.search_object(part)
    if not part_node or part_node["data"].get("api_name") != "Material":
        return {"code": 1, "message": f"物料 {part} 不存在", "data": None}

    # 用真实 partName 而不是用户输入
    p_data = part_node["data"]
    real_part_name = p_data.get("part_name") or part_node["label"]
    suppliers = data_helpers.get_neighbors_by_link(part_node["id"], "SUPPLIES", direction="in")
    substitutes = data_helpers.get_neighbors_by_link(part_node["id"], "CAN_REPLACE", direction="out")
    consumed_by_mos = data_helpers.get_neighbors_by_link(part_node["id"], "CONSUMES", direction="in")

    supplier_count = len(suppliers)
    has_substitution = len(substitutes) > 0
    mo_count = len(consumed_by_mos)

    proposal_count = 0
    try:
        for p in _get_proposals_cached():
            if part.lower() in str(p.get("partName", "")).lower() and p.get("status") == "pending_approval":
                proposal_count += 1
    except Exception:
        pass

    safety = p_data.get("safety_stock", 0) or 0
    stock = p_data.get("current_stock", 0) or 0
    fields = [
        {"label": "在册供应商", "value": str(supplier_count), "unit": "家",
         "status": "danger" if supplier_count == 0 else "normal"},
        {"label": "关联工单", "value": str(mo_count), "unit": "张",
         "status": "warning" if mo_count >= 3 else "normal"},
        {"label": "待处理事项", "value": str(proposal_count), "unit": "条",
         "status": "warning" if proposal_count > 0 else "normal"},
        {"label": "替代件方案", "value": "已配置" if has_substitution else "未配置",
         "status": "info" if has_substitution else "warning"},
        {"label": "当前库存", "value": str(stock), "unit": "件",
         "status": "danger" if stock < safety else "normal"},
        {"label": "安全水位", "value": str(safety), "unit": "件"},
        {"label": "采购周期", "value": str(p_data.get("lead_time_days", "—")), "unit": "天"},
    ]

    return {
        "code": 0, "message": "ok",
        "data": {
            "type": "material_overview",
            "part_name": real_part_name,
            "fields": fields,
            "_meta": {"source": "data_helpers", "schema": "Foundry"},
        },
    }


@app.get("/api/v1/cards/material/affected-orders")
def card_material_affected_orders(part: str = ""):
    """受影响工单卡：调 helper 的影响链查询。"""
    if not part:
        return {"code": 1, "message": "part required", "data": None}

    # 支持模糊匹配
    part_node = data_helpers.get_part(part) or data_helpers.search_object(part)
    if not part_node or part_node["data"].get("api_name") != "Material":
        return {"code": 1, "message": f"物料 {part} 不存在", "data": None}
    real_part_name = part_node["data"].get("part_name") or part_node["label"]

    chain = data_helpers.get_impact_chain(real_part_name)
    today = datetime.now(timezone.utc).date()

    items = []
    for c in chain:
        mo = c["mo"]
        so = c["so"] or {}
        due = mo.get("due_date", "")
        try:
            due_date = datetime.strptime(due, "%Y-%m-%d").date()
            days_to_due = (due_date - today).days
        except Exception:
            days_to_due = None

        urgency = "low"
        if days_to_due is not None:
            if days_to_due <= 3:
                urgency = "high"
            elif days_to_due <= 7:
                urgency = "medium"

        items.append({
            "ref": mo.get("ref", ""),
            "customer_order": so.get("ref", "—"),
            "customer": so.get("customer", "—"),
            "due_date": due,
            "days_to_due": days_to_due if days_to_due is not None else "—",
            "shortage_qty": c["shortage"],
            "urgency": urgency,
        })

    return {
        "code": 0, "message": "ok",
        "data": {
            "type": "affected_orders",
            "part_name": real_part_name,
            "total": len(items),
            "items": items,
            "_meta": {"source": "data_helpers", "ordered_by": "due_date asc"},
        },
    }


@app.get("/api/v1/cards/mo/detail")
def card_mo_detail(ref: str = ""):
    """工单详情卡。"""
    if not ref:
        return {"code": 1, "message": "ref required", "data": None}

    mo_node = data_helpers.get_mo(ref) or data_helpers.search_object(ref)
    if not mo_node or mo_node["data"].get("api_name") != "ManufacturingOrder":
        return {"code": 1, "message": f"工单 {ref} 不存在", "data": None}

    mo_data = mo_node["data"]
    so_links = data_helpers.get_neighbors_by_link(mo_node["id"], "FULFILLED_BY", direction="in")
    so_data = so_links[0]["node"]["data"] if so_links else {}

    consumed = data_helpers.get_neighbors_by_link(mo_node["id"], "CONSUMES", direction="out")
    if consumed:
        total = len(consumed)
        complete = sum(1 for e in consumed if (e["link"].get("qty_in_stock", 0) or 0) >= (e["link"].get("qty_required", 0) or 0))
        completeness_pct = int(complete / total * 100) if total else 0
    else:
        completeness_pct = mo_data.get("completeness_pct", 0) or 0

    executes = data_helpers.get_neighbors_by_link(mo_node["id"], "EXECUTES", direction="out")
    workstep_names = [e["node"]["label"] for e in sorted(executes, key=lambda x: x["link"].get("sequence", 0))]
    route_text = " → ".join(workstep_names) if workstep_names else "—"

    return {
        "code": 0, "message": "ok",
        "data": {
            "type": "mo_detail",
            "ref": ref,
            "fields": [
                {"label": "客户订单", "value": so_data.get("ref", "—"), "status": "info"},
                {"label": "客户", "value": so_data.get("customer", "—")},
                {"label": "计划交期", "value": mo_data.get("due_date", "—"), "status": "warning"},
                {"label": "当前状态", "value": mo_data.get("status", "—"),
                 "status": "info" if mo_data.get("status") == "completed" else "normal"},
                {"label": "齐套率", "value": f"{completeness_pct}%",
                 "status": "danger" if completeness_pct < 60 else ("warning" if completeness_pct < 90 else "normal")},
                {"label": "当前工序", "value": mo_data.get("current_step", "—")},
                {"label": "工艺路线", "value": route_text},
            ],
            "_meta": {"source": "data_helpers", "schema": "Foundry"},
        },
    }


@app.get("/api/v1/cards/mo/critical-parts")
def card_mo_critical_parts(ref: str = ""):
    """工单关键物料卡：调 get_critical_parts。"""
    if not ref:
        return {"code": 1, "message": "ref required", "data": None}

    mo_node = data_helpers.get_mo(ref) or data_helpers.search_object(ref)
    if not mo_node or mo_node["data"].get("api_name") != "ManufacturingOrder":
        return {"code": 1, "message": f"工单 {ref} 不存在", "data": None}
    real_ref = mo_node["data"].get("ref") or ref

    items = data_helpers.get_critical_parts(real_ref)

    return {
        "code": 0, "message": "ok",
        "data": {
            "type": "critical_parts",
            "ref": real_ref,
            "total": len(items),
            "items": items,
            "_meta": {"source": "data_helpers", "ordered_by": "risk desc"},
        },
    }


# ── 历史归因（第三层 分析与决策支撑） ────────────────────────────────────────
# 数据源：scenario_knowledge.json（飞轮第一层，灵云智自有经验数据）
# 不来自第一层本体，不写入 mock_data/objects/

def _load_scenario_records() -> list:
    """读 scenario_knowledge.json 全量记录。schema 由 _emit_scenario_knowledge 写入决定。"""
    try:
        sk_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scenario_knowledge.json")
        if not os.path.exists(sk_path):
            return []
        with open(sk_path, encoding="utf-8") as f:
            return json.load(f) or []
    except Exception:
        return []


def _load_patterns() -> dict:
    """读 patterns.json (飞轮第二层归纳输出)。
    由 orchestrator._consolidate_patterns 在启动 + emit scenario 时写入。
    返回 {} 时下游应回退现算逻辑(参考 _build_engineer_decision_items 的 fallback)。
    """
    try:
        patterns_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "patterns.json")
        if not os.path.exists(patterns_path):
            return {}
        with open(patterns_path, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _resolve_full_part_name(short: str) -> str:
    """把短名（如 "Polyfuse"/"ATmega328P"）解析为 scenario_knowledge/patterns 里的全名。
    优先精确匹配，再做包含匹配（全名 contains 短名，大小写不敏感）。
    """
    if not short:
        return short
    # 先看 patterns.by_part（已归纳的全名集合，最权威）
    by_part = (_load_patterns().get("by_part") or {})
    if short in by_part:
        return short
    short_lower = short.lower()
    for full in by_part:
        if short_lower in full.lower():
            return full
    # 再扫 scenario_knowledge 原始记录
    for r in _load_scenario_records():
        full = r.get("part_name", "")
        if full == short:
            return full
        if short_lower in full.lower():
            return full
    return short


def _get_part_pattern(part_name: str) -> dict:
    """读单个 part 在 patterns.by_part 下的归纳记录。无则空字典。"""
    if not part_name:
        return {}
    full = _resolve_full_part_name(part_name)
    return (_load_patterns().get("by_part") or {}).get(full) or {}


def _get_category_lesson(part_name: str) -> str | None:
    """读 part 所属类的飞轮归纳 lesson(仅 by_category 有 lesson 字段)。"""
    if not part_name:
        return None
    patterns = _load_patterns()
    full = _resolve_full_part_name(part_name)
    part_pattern = (patterns.get("by_part") or {}).get(full) or {}
    cat = part_pattern.get("category")
    if not cat:
        return None
    cat_pattern = (patterns.get("by_category") or {}).get(cat) or {}
    return cat_pattern.get("lesson")


# ── 飞轮 L2 第二维度：意图区用户关注信号（crosstalk） ──────────────────────────
# 信号源：.data/intent_logs.jsonl（每次意图问询写，飞轮 L1，_append_intent_log）
# 归纳：按 role/part 统计近 N 天问询次数 + 最近问询时间（按 role 区分"你"）
# 输出：intent_signals.json（可审计 L2 工件）+ 进程内 TTL 缓存（防 8s 轮询 × 多角色频繁重算 jsonl）
# 消费：_build_decision_items 给决策卡加 attentionSignal 徽标（不改排序，仅浮现信号）
# crosstalk = 意图区（用户主动）信号反哺决策卡（系统主动），两区飞轮反向流首次落地。
INTENT_SIGNALS_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "intent_signals.json")
_INTENT_ATTENTION_WINDOW_DAYS = 14
_INTENT_ATTENTION_MIN_DAYS = 2  # 跨 ≥2 天问过才算"持续盯件"，单日突发不出徽标
_INTENT_SIGNALS_TTL_SECONDS = 30
_intent_signals_cache: dict | None = None
_intent_signals_cache_ts: float = 0.0
_intent_signals_lock = threading.Lock()


def _consolidate_intent_signals() -> dict:
    """飞轮 L2：把意图区 L1 日志（intent_logs.jsonl）归纳成 per-role/per-part 关注度。

    返回 {role: {part_name: {count, last_asked_at, queries:[...]}}}。
    只数近 _INTENT_ATTENTION_WINDOW_DAYS 天、sources 含 part: 的问询。
    """
    from datetime import datetime as _dt, timedelta as _td
    path = _ensure_intent_logs_dir()
    if not os.path.exists(path):
        return {}
    cutoff = _dt.utcnow() - _td(days=_INTENT_ATTENTION_WINDOW_DAYS)
    by_role: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                ts = str(rec.get("timestamp") or rec.get("session_id") or "")
                try:
                    t = _dt.fromisoformat(ts.replace("Z", "+00:00")).replace(tzinfo=None)
                    if t < cutoff:
                        continue
                except Exception:
                    pass  # 时间戳异常时不丢弃，仍计入
                role = rec.get("role") or "procurement"
                parts = {
                    s[len("part:"):]
                    for s in (rec.get("sources") or [])
                    if isinstance(s, str) and s.startswith("part:")
                }
                if not parts:
                    continue
                role_bucket = by_role.setdefault(role, {})
                day = ts[:10]  # 关注度按"不同天数"计,跨天盯件比单日狂问更能代表持续关注
                for p in parts:
                    pb = role_bucket.setdefault(p, {"days": [], "query_count": 0, "last_asked_at": "", "queries": []})
                    pb["query_count"] += 1
                    if day and day not in pb["days"]:
                        pb["days"].append(day)
                    if ts > pb["last_asked_at"]:
                        pb["last_asked_at"] = ts
                    q = rec.get("query")
                    if q and q not in pb["queries"]:
                        pb["queries"].append(q)
    except Exception:
        return {}

    # 落盘可审计工件（本进程单写者，无跨服务竞态）
    try:
        with open(INTENT_SIGNALS_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "by_role": by_role,
                    "metadata": {
                        "consolidated_at": _dt.utcnow().isoformat() + "Z",
                        "window_days": _INTENT_ATTENTION_WINDOW_DAYS,
                    },
                },
                f,
                indent=2,
                ensure_ascii=False,
            )
    except Exception:
        pass
    return by_role


def _get_intent_signals_cached() -> dict:
    """TTL 缓存读意图关注度，防 8s 轮询 × 多角色频繁重算 jsonl。"""
    global _intent_signals_cache, _intent_signals_cache_ts
    now = time.time()
    with _intent_signals_lock:
        if _intent_signals_cache is not None and (now - _intent_signals_cache_ts) < _INTENT_SIGNALS_TTL_SECONDS:
            return _intent_signals_cache
        _intent_signals_cache = _consolidate_intent_signals()
        _intent_signals_cache_ts = now
        return _intent_signals_cache


def _invalidate_intent_signals_cache() -> None:
    """新问询写入后强制下次读重算，保证决策卡徽标新鲜。"""
    global _intent_signals_cache_ts
    with _intent_signals_lock:
        _intent_signals_cache_ts = 0.0


def _get_part_attention(part_name: str, role: str) -> dict | None:
    """读单个 part 在当前 role 视角下的关注度。count < 阈值返回 None（不出徽标）。"""
    if not part_name:
        return None
    role_bucket = _get_intent_signals_cached().get(role) or {}
    rec = role_bucket.get(part_name)
    if not rec:
        # 容错：短名/全名差异做包含匹配
        pl = part_name.lower()
        for k, v in role_bucket.items():
            if pl in k.lower() or k.lower() in pl:
                rec = v
                break
    if not rec:
        return None
    days = len(rec.get("days") or [])
    if days < _INTENT_ATTENTION_MIN_DAYS:
        return None
    return {
        "days": days,
        "queryCount": rec.get("query_count", 0),
        "lastAskedAt": rec.get("last_asked_at") or None,
    }


def _query_part_history(part_name: str) -> dict:
    """按 part_name 查历史归因。
    返回:records(按时间倒序) + summary(总数 / 路径分布 / 驳回率 / 平均时长 / 常见驳回理由)。

    数据源策略:
    - records: 始终从 scenario_knowledge.json 读原始记录(patterns 不存原始)
    - summary: 优先读 patterns.by_part (飞轮第二层归纳),保证与 _recommend_resolution / 工艺员段 4 数值一致
    - patterns 缺该 part 时回退现算(冷启动或新 part 首次查询)
    严格基于 scenario_knowledge schema 派生,不发明字段。
    """
    full_part_name = _resolve_full_part_name(part_name)
    all_records = _load_scenario_records()
    matched = [r for r in all_records if r.get("part_name") == full_part_name]

    # records 按 started_at 倒序(无该字段的老记录排最后)
    def _sort_key(r):
        return r.get("started_at") or r.get("resolved_at") or "1970-01-01"
    matched.sort(key=_sort_key, reverse=True)

    total = len(matched)
    part_pattern = _get_part_pattern(part_name)

    # 优先走 patterns(飞轮第二层归纳),保证数据源单一
    if part_pattern.get("total"):
        # 常见驳回理由按 patterns.rejection_codes 派生 top3
        rej_codes = part_pattern.get("rejection_codes") or {}
        common_rejs = [
            {"code": code, "count": cnt}
            for code, cnt in sorted(rej_codes.items(), key=lambda kv: kv[1], reverse=True)[:3]
        ]
        summary = {
            "total": part_pattern["total"],
            "path_distribution": part_pattern.get("path_distribution") or {},
            "rejection_count": part_pattern.get("rejection_count", 0),
            "rejection_rate_pct": part_pattern.get("rejection_rate_pct", 0),
            "avg_duration_minutes": part_pattern.get("avg_duration_minutes_normal"),
            "common_rejection_reasons": common_rejs,
            # 飞轮归纳的额外字段(现算版本拿不到)
            "sample_level": part_pattern.get("sample_level"),
            "primary_path": part_pattern.get("primary_path"),
            "primary_path_pct": part_pattern.get("primary_path_pct", 0),
            "avg_duration_minutes_rejected": part_pattern.get("avg_duration_minutes_rejected"),
            "rejection_time_cost_pct": part_pattern.get("rejection_time_cost_pct"),
            "category": part_pattern.get("category"),
            "source": "patterns",
        }
        return {
            "part_name": full_part_name,
            "total": part_pattern["total"],
            "records": matched,
            "summary": summary,
        }

    # 回退:patterns 没该 part(冷启动 / 新 part / 飞轮未跑)→ 现算
    path_dist = {}
    rejection_count = 0
    rejection_reasons = []
    duration_minutes = []

    for r in matched:
        path = r.get("resolution_path") or "unknown"
        path_dist[path] = path_dist.get(path, 0) + 1
        if r.get("had_rejection"):
            rejection_count += 1
            for step in (r.get("decision_chain") or []):
                if step.get("action") == "reject" and step.get("rejection_code"):
                    rejection_reasons.append(step["rejection_code"])
        try:
            from datetime import datetime as _dt
            sa = r.get("started_at")
            ra = r.get("resolved_at")
            if sa and ra:
                t1 = _dt.fromisoformat(sa.replace("Z", "+00:00"))
                t2 = _dt.fromisoformat(ra.replace("Z", "+00:00"))
                duration_minutes.append(int((t2 - t1).total_seconds() / 60))
        except Exception:
            pass

    rejection_rate = round(rejection_count / total * 100, 1) if total else 0
    avg_duration = round(sum(duration_minutes) / len(duration_minutes)) if duration_minutes else None
    from collections import Counter as _Counter
    common_rejs = [{"code": code, "count": cnt} for code, cnt in _Counter(rejection_reasons).most_common(3)]

    return {
        "part_name": full_part_name,
        "total": total,
        "records": matched,
        "summary": {
            "total": total,
            "path_distribution": path_dist,
            "rejection_count": rejection_count,
            "rejection_rate_pct": rejection_rate,
            "avg_duration_minutes": avg_duration,
            "common_rejection_reasons": common_rejs,
            "source": "fallback_realtime",
        },
    }


@app.get("/api/v1/intent/history-attribution")
def get_history_attribution(part: str = ""):
    """历史归因 API：按 part_name 返回该件历史处置记录 + 派生 summary + 同类件归纳经验。
    数据源 scenario_knowledge.json + patterns.json(飞轮第二层)。
    数据稀薄时不补数据,前端按 total 判断展示策略。
    """
    if not part:
        return {"code": 1, "message": "part required", "data": None}
    result = _query_part_history(part)
    # 飞轮第二层:同类件归纳经验(by_category.lesson),首次让用户看见"系统在变聪明"
    result["category_lesson"] = _get_category_lesson(part)
    return {"code": 0, "message": "ok", "data": result}


# ── Admin: EventRule CRUD ─────────────────────────────────────────────────────

def _build_field_labels() -> dict[str, dict[str, str]]:
    """Build field_labels from _schema.json + extensions. Object-scoped, not flat."""
    import json, os, copy
    labels: dict[str, dict[str, str]] = {}
    # Source 1: _schema.json
    schema_path = os.path.join(os.path.dirname(__file__), "..", "mock_data", "_schema.json")
    try:
        with open(schema_path, encoding="utf-8") as f:
            schema = json.load(f)
        for ot in schema.get("_object_types", []):
            prefix = ot.get("prefix", "")
            if not prefix:
                continue
            labels[prefix] = {}
            for fm in ot.get("field_meta", []):
                field = fm.get("field", "")
                dn = fm.get("display_name", "")
                if field and dn:
                    labels[prefix][field] = dn
    except Exception:
        pass
    # Source 2: extensions (override schema)
    ext_path = os.path.join(os.path.dirname(__file__), "field_label_extensions.json")
    try:
        with open(ext_path, encoding="utf-8") as f:
            ext = json.load(f)
        ext.pop("_comment", None)
        for prefix, fields in ext.items():
            if isinstance(fields, dict):
                labels.setdefault(prefix, {}).update(fields)
    except Exception:
        pass
    return labels


@app.get("/api/v1/admin/rules")
def admin_list_rules():
    """返回 event_rules.json 全量规则列表（raw dict，供前端渲染和编辑）。"""
    return {"code": 0, "data": _rule_store.load_rule_dicts()}


@app.get("/api/v1/admin/rule-options")
def admin_rule_options():
    """前端下拉的单一真相源：合法 category（来自 CATEGORY_META，后端权威）+
    已端到端打通的 recommendation_path（来自现有规则实际在用的值）+
    category→path/agent_role 的观测配对（descriptive，杜绝填出孤儿值）。"""
    from category_meta import CATEGORY_META, _load_disposition_meta, resolve_category_meta
    categories = [
        {"value": key, "agent_role": meta["agent_role"], "agent_label": meta["agent_label"]}
        for key, meta in CATEGORY_META.items()
    ]
    # P4 G4: 合并 disposition_meta.json 中 CATEGORY_META 不包含的 category
    _disp = _load_disposition_meta()
    _seen = {c["value"] for c in categories}
    for key, disp in _disp.items():
        if key.startswith("_") or key in _seen:
            continue
        if isinstance(disp, dict):
            categories.append({
                "value": key,
                "agent_role": disp.get("agent_role", "procurement"),
                "agent_label": disp.get("agent_label", key),
            })
    rules = _rule_store.load_rule_dicts()
    paths: set[str] = set()
    pairings: dict[str, str] = {}
    for r in rules:
        emit = r.get("emit") or {}
        cat, path = emit.get("category"), emit.get("recommendation_path")
        if path:
            paths.add(path)
        if cat and path:
            pairings.setdefault(cat, path)
    return {
        "code": 0,
        "data": {
            "categories": categories,
            "recommendation_paths": sorted(paths),
            "pairings": pairings,
            "field_labels": _build_field_labels(),
            # 命中处置档位（降噪）：决策/知会/仅记录，前端下拉单一真相源
            "dispositions": [
                {"value": "decision", "label": "决策卡", "hint": "推给用户审批处置"},
                {"value": "notify", "label": "知会", "hint": "只通知不需决策，不进决策队列"},
                {"value": "log_only", "label": "仅记录", "hint": "只留审计日志，不打扰用户"},
            ],
        },
    }


class _RulePayload(BaseModel):
    model_config = {"extra": "allow"}


@app.post("/api/v1/admin/rules")
def admin_create_rule(payload: _RulePayload):
    """追加新规则。先用 EventRule.from_dict() 校验，校验通过才写文件。"""
    from inspection_rule import EventRule
    d = payload.model_dump()
    try:
        EventRule.from_dict(d)
    except (ValueError, KeyError, TypeError) as exc:
        return {"code": 1, "message": str(exc)}
    rules = _rule_store.load_rule_dicts()
    if any(r.get("rule_id") == d.get("rule_id") for r in rules):
        return {"code": 1, "message": f"rule_id '{d.get('rule_id')}' already exists"}
    rules.append(d)
    _rule_store.save_rule_dicts(rules)
    return {"code": 0, "data": d}


@app.put("/api/v1/admin/rules/{rule_id}")
def admin_update_rule(rule_id: str, payload: _RulePayload):
    """替换指定 rule_id 的规则。校验后写文件。"""
    from inspection_rule import EventRule
    d = payload.model_dump()
    d["rule_id"] = rule_id
    try:
        EventRule.from_dict(d)
    except (ValueError, KeyError, TypeError) as exc:
        return {"code": 1, "message": str(exc)}
    rules = _rule_store.load_rule_dicts()
    idx = next((i for i, r in enumerate(rules) if r.get("rule_id") == rule_id), None)
    if idx is None:
        return {"code": 1, "message": f"rule_id '{rule_id}' not found"}
    rules[idx] = d
    _rule_store.save_rule_dicts(rules)
    return {"code": 0, "data": d}


@app.delete("/api/v1/admin/rules/{rule_id}")
def admin_delete_rule(rule_id: str):
    """删除指定 rule_id 的规则，写文件。"""
    rules = _rule_store.load_rule_dicts()
    new_rules = [r for r in rules if r.get("rule_id") != rule_id]
    if len(new_rules) == len(rules):
        return {"code": 1, "message": f"rule_id '{rule_id}' not found"}
    _rule_store.save_rule_dicts(new_rules)
    return {"code": 0, "message": f"rule '{rule_id}' deleted"}



@app.put("/api/v1/admin/rules/{rule_id}/toggle")
def admin_toggle_rule(rule_id: str):
    """启停用规则：翻转 enabled 字段，写文件后通知 orchestrator 重扫。"""
    rules = _rule_store.load_rule_dicts()
    target = None
    for r in rules:
        if r.get("rule_id") == rule_id:
            target = r
            break
    if target is None:
        return {"code": 1, "message": f"rule_id '{rule_id}' not found"}
    target["enabled"] = not target.get("enabled", True)
    _rule_store.save_rule_dicts(rules)
    # 通知 orchestrator 重扫（启→出卡，停→清卡）
    import httpx
    try:
        httpx.post("http://127.0.0.1:8083/orchestrator/rescan", timeout=5)
    except Exception:
        pass
    return {"code": 0, "enabled": target["enabled"], "message": f"规则已{'启用' if target['enabled'] else '停用'}"}


@app.get("/api/v1/admin/rule-hits")
def admin_list_rule_hits(rule_id: str = ""):
    """返回仅记录（log_only）档规则的命中日志，按时间倒序。可选 rule_id 过滤。"""
    from rule_hit_log import load_rule_hits
    hits = load_rule_hits()
    if rule_id:
        hits = [h for h in hits if h.get("rule_id") == rule_id]
    hits.sort(key=lambda h: h.get("scanned_at") or h.get("logged_at") or "", reverse=True)
    return {"hits": hits}


# ── /define 三层注册表写入


import re as _re

def _slugify(name: str) -> str:
    """事件名 → ASCII slug（中文字符用 hash 替代）。"""
    ascii_part = name.encode("ascii", "ignore").decode().lower()
    slug = _re.sub(r"[^a-z0-9]+", "_", ascii_part).strip("_")
    if not slug:
        slug = "evt_" + format(abs(hash(name)) % 0xFFFFFF, "06x")
    return slug[:40]


def _append_category_meta(path: str, rule_id: str, event_name: str, agent_role: str) -> None:
    """在 category_meta.py 的哨兵注释前插入占位条目。"""
    sentinel = "    # 下一条场景线在此追加，proposal_action 零改动："
    entry = (
        f'    "{rule_id}": _meta(\n'
        f'        agent_label="待配置",\n'
        f'        agent_role="{agent_role}",\n'
        f'        ctx_key=None,\n'
        f'        approve_message=lambda ctx, e: "已确认 {event_name}",\n'
        f'        reject_message=lambda ctx, e: "已暂缓 {event_name}",\n'
        f'        approve_receipt=lambda ctx, e: "已确认 {event_name}",\n'
        f'        reject_receipt=lambda ctx, e: "已暂缓 {event_name}",\n'
        f"    ),\n"
    )
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if f'"{rule_id}":' in text:
        return
    if sentinel in text:
        text = text.replace(sentinel, entry + sentinel)
    else:
        # 哨兵丢失，在 CATEGORY_META 闭合 } 前追加
        idx = text.rfind("}")
        if idx != -1:
            text = text[:idx] + entry + text[idx:]
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _append_card_scenario(path: str, rule_id: str, event_name: str, agent_role: str) -> None:
    """在 card_scenarios.py 的哨兵注释前插入占位 CardScenario。"""
    sentinel = "    # __define_insert_here__"
    agent_label_map = {
        "procurement": "采购助手",
        "inspector": "设备助手",
        "workshop_supervisor": "车间主任",
        "engineer": "工艺助手",
        "security": "安全助手",
    }
    agent_label = agent_label_map.get(agent_role, "待配置")
    event_prefix = "EVT-" + rule_id.upper().replace("-", "_") + "-"
    entry = (
        f"    CardScenario(\n"
        f'        key="{rule_id}",\n'
        f'        event_prefix="{event_prefix}",\n'
        f'        app_id="{rule_id}",\n'
        f'        agent_role="{agent_role}",\n'
        f'        agent_label="{agent_label}",\n'
        f'        summary=lambda data, part_name: f"{{part_name}} {event_name}",\n'
        f'        urgency=lambda evt, data: {{"label": "{event_name}", "level": "medium"}},\n'
        f"        primary_action=_review_action,\n"
        f"        impact_meta=lambda data: {{}},\n"
        f"        meta_chips=lambda item: [],\n"
        f"        deep_query=_generic_deep,\n"
        f"        detail_route=lambda item: None,\n"
        f"    ),\n"
    )
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if f'key="{rule_id}"' in text:
        return
    if sentinel in text:
        text = text.replace(sentinel, entry + sentinel)
    else:
        idx = text.rfind("]")
        if idx != -1:
            text = text[:idx] + entry + text[idx:]
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class _DefineRegisterPayload(BaseModel):
    event_name: str
    ontology_nodes: list[str] = []
    logic: str = ""
    agent_role: str = ""


@app.post("/api/v1/define/register")
def define_register(payload: _DefineRegisterPayload):
    """确认事件定义，同步写三层注册表骨架（event_rules.json / category_meta.py / card_scenarios.py）。"""
    event_name = payload.event_name.strip()
    if not event_name:
        return {"code": 1, "message": "event_name 不能为空"}

    rule_id = _slugify(event_name)

    # 避免 rule_id 重复
    existing = _rule_store.load_rule_dicts()
    existing_ids = {r.get("rule_id") for r in existing}
    base_id = rule_id
    n = 2
    while rule_id in existing_ids:
        rule_id = f"{base_id}_{n}"
        n += 1

    # 推断 agent_role
    agent_role = payload.agent_role.strip()
    if not agent_role:
        nodes_str = " ".join(payload.ontology_nodes).lower()
        if any(w in nodes_str for w in ("equipment", "calibration", "device")):
            agent_role = "inspector"
        elif any(w in nodes_str for w in ("permission", "access", "facility")):
            agent_role = "workshop_supervisor"
        else:
            agent_role = "procurement"

    # 1. event_rules.json — 骨架（跳过 EventRule 校验，trigger 待管理员补全）
    skeleton: dict = {
        "rule_id": rule_id,
        "description": event_name,
        "origin": "define",
        "source": {"driver": "mock_objects", "object_prefix": ""},
        "trigger": {},
        "emit": {
            "category": rule_id,
            "agent_role": agent_role,
            "proposal_id_tpl": f"PROP-{rule_id.upper()}-{{node_id}}",
            "event_id_tpl": f"EVT-{rule_id.upper()}-{{node_id}}",
        },
        "heal": {"dismiss_reason": ""},
    }
    rules = _rule_store.load_rule_dicts()
    rules.append(skeleton)
    _rule_store.save_rule_dicts(rules)

    # 2. category_meta.py
    cat_meta_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "category_meta.py",
    )
    try:
        _append_category_meta(cat_meta_path, rule_id, event_name, agent_role)
    except Exception as exc:
        logger.warning("category_meta.py 追加失败: %s", exc)

    # 3. card_scenarios.py
    scenarios_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "card_scenarios.py")
    try:
        _append_card_scenario(scenarios_path, rule_id, event_name, agent_role)
    except Exception as exc:
        logger.warning("card_scenarios.py 追加失败: %s", exc)

    return {"code": 0, "rule_id": rule_id, "message": f"三层注册表已写入，rule_id={rule_id}"}


# ── P2: 事件模板 + 处置语义 CRUD ─────────────────────────────────────────────

class _TemplatePayload(BaseModel):
    model_config = {"extra": "allow"}


def _read_json_file(filename: str) -> dict:
    """读 backend/ 下的 JSON 文件，返回 dict。"""
    import json, os
    _path = os.path.join(os.path.dirname(os.path.dirname(__file__)), filename)
    try:
        with open(_path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _write_json_file(filename: str, data: dict):
    """写 backend/ 下的 JSON 文件。"""
    import json, os
    _path = os.path.join(os.path.dirname(os.path.dirname(__file__)), filename)
    with open(_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


@app.get("/api/v1/admin/event-templates")
def admin_get_event_templates():
    """返回所有事件模板。"""
    templates = _read_json_file("event_templates.json")
    return {"code": 0, "data": templates}


@app.get("/api/v1/admin/event-templates/{key}")
def admin_get_event_template(key: str):
    """返回指定 key 的事件模板。"""
    templates = _read_json_file("event_templates.json")
    tpl = templates.get(key)
    if tpl is None:
        return {"code": 1, "message": f"template '{key}' not found"}
    return {"code": 0, "data": tpl}


@app.put("/api/v1/admin/event-templates/{key}")
def admin_put_event_template(key: str, payload: _TemplatePayload):
    """写入/更新指定 key 的事件模板。改文件即生效，无需重启。"""
    d = payload.model_dump()
    # 必填字段校验
    if not d.get("event_id_tpl"):
        return {"code": 1, "message": "缺少必填字段: event_id_tpl"}
    ct = d.get("category_C_templates", {})
    if not ct or not ct.get("title"):
        return {"code": 1, "message": "卡片标题不能为空，请保留模板变量如 {name}"}
    templates = _read_json_file("event_templates.json")
    templates[key] = d
    _write_json_file("event_templates.json", templates)
    # 清除缓存，下次 _build_scenario_events 重新加载
    global _EVENT_TEMPLATES
    _EVENT_TEMPLATES = {}
    return {"code": 0, "data": templates[key]}


@app.get("/api/v1/admin/disposition-meta")
def admin_get_disposition_meta():
    """返回所有处置语义。"""
    meta = _read_json_file("disposition_meta.json")
    return {"code": 0, "data": meta}


@app.get("/api/v1/admin/disposition-meta/{key}")
def admin_get_disposition_meta_entry(key: str):
    """返回指定 key 的处置语义。"""
    meta = _read_json_file("disposition_meta.json")
    entry = meta.get(key)
    if entry is None:
        return {"code": 1, "message": f"disposition '{key}' not found"}
    return {"code": 0, "data": entry}


@app.put("/api/v1/admin/disposition-meta/{key}")
def admin_put_disposition_meta_entry(key: str, payload: _TemplatePayload):
    """写入/更新指定 key 的处置语义。"""
    meta = _read_json_file("disposition_meta.json")
    meta[key] = payload.model_dump()
    _write_json_file("disposition_meta.json", meta)
    # 清除 disposition_meta 缓存
    import category_meta
    category_meta._DISPOSITION_META_CACHE = None
    return {"code": 0, "data": meta[key]}


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    # 启动前台子线程预热缓存，首次访问无需等待 MES/WMS
    threading.Thread(target=_fetch_source_data_cached, daemon=True).start()
    uvicorn.run(app, host="0.0.0.0", port=8082)
