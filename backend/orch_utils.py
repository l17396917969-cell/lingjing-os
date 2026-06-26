"""共享工具函数 — 供 orchestrator / scan_engine / chat_scene 共用。

只含无副作用的小工具和 HTTP 客户端帮手；不含业务逻辑。
"""
import os
from datetime import datetime, timezone

import httpx
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# ── ARK / DeepSeek 配置 ─────────────────────────────────────────────────────
ARK_BASE_URL = "https://api.deepseek.com"
ARK_API_KEY  = os.getenv("DEEPSEEK_API_KEY", "")
ARK_MODEL    = "deepseek-chat"

ark = OpenAI(api_key=ARK_API_KEY, base_url=ARK_BASE_URL)

# ── InvenTree / Dolibarr 配置 ───────────────────────────────────────────────
INVENTREE_URL   = os.getenv("INVENTREE_URL",   "http://43.142.255.191:8000")
INVENTREE_TOKEN = os.getenv("INVENTREE_TOKEN", "")
DOLIBARR_URL    = os.getenv("DOLIBARR_URL",    "http://43.142.255.191:8081")
DOLIBARR_API_KEY = os.getenv("DOLIBARR_API_KEY", "")


# ── 时间工具 ────────────────────────────────────────────────────────────────
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_zulu(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


# ── 本机 HTTP 帮手（trust_env=False 绕过 Windows 代理）──────────────────────
def _local_get(url: str, **kwargs):
    return httpx.get(url, trust_env=False, **kwargs)


def _local_post(url: str, **kwargs):
    return httpx.post(url, trust_env=False, **kwargs)
