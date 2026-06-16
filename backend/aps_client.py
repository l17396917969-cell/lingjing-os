"""APS API 客户端 — 从 APS 服务器读取工艺路线和工序数据."""

import os
import httpx
import logging

logger = logging.getLogger(__name__)

# APS 服务器地址(走 env,默认值是项目内部测试服)
APS_BASE = os.getenv("APS_BASE", "http://124.221.61.215:8000")


def get_process_routes() -> list[dict]:
    """获取所有工艺路线列表."""
    try:
        resp = httpx.get(f"{APS_BASE}/api/process-routes", timeout=10)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning(f"Failed to fetch process routes from APS: {e}")
        return []


def get_process_route(route_id: str) -> dict | None:
    """获取路线详情（含 operations[] 数组）."""
    try:
        resp = httpx.get(f"{APS_BASE}/api/process-routes/{route_id}", timeout=10)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning(f"Failed to fetch route {route_id} from APS: {e}")
        return None


def get_machines() -> list[dict]:
    """获取设备台账列表."""
    try:
        resp = httpx.get(f"{APS_BASE}/api/machines", timeout=10)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning(f"Failed to fetch machines from APS: {e}")
        return []


def match_route_by_product_type(product_type: str, routes: list[dict]) -> dict | None:
    """根据 product_type 匹配工艺路线（精确匹配）."""
    for r in routes:
        if r.get("product_type") == product_type:
            return r
    # Fallback: 按 product_type 前缀匹配（兼容 "2L" -> "2L*")
    for r in routes:
        pt = r.get("product_type") or ""
        if pt.startswith(product_type):
            return r
    return None


def get_route_for_product(product_type: str) -> dict | None:
    """根据 product_type 获取匹配的工艺路线（含完整工序）."""
    routes = get_process_routes()
    route = match_route_by_product_type(product_type, routes)
    if route:
        return get_process_route(route["id"])
    return None
