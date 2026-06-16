#!/usr/bin/env python3
"""
MES Event Publisher — 轮询 Dolibarr MO，发布工单完成事件到 RabbitMQ

环境变量:
    DOLIBARR_URL     Dolibarr API URL (默认 http://127.0.0.1:8081)
    DOLIBARR_API_KEY API Key (默认 devkey)
    MQ_HOST          RabbitMQ 主机 (默认 localhost)
    MQ_PORT          RabbitMQ 端口 (默认 5672)
    MQ_USER          RabbitMQ 用户 (默认 lingjing)
    MQ_PASSWORD      RabbitMQ 密码 (默认 lingjing_mq_2026)
    MQ_VHOST         RabbitMQ vhost (默认 /)
    EXCHANGE_NAME    Exchange 名称 (默认 lingjing.events)
    POLL_INTERVAL    轮询间隔秒数 (默认 10)
    STATE_DB         状态数据库路径 (默认 /home/ubuntu/event_infra/mes_publisher_state.db)
"""

import json
import logging
import os
import signal
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone

import httpx
import pika

# ── 配置 ──────────────────────────────────────────────
CONFIG = {
    "dolibarr_url": os.getenv("DOLIBARR_URL", "http://127.0.0.1:8081"),
    "dolibarr_api_key": os.getenv("DOLIBARR_API_KEY", "devkey"),
    "mq_host": os.getenv("MQ_HOST", "localhost"),
    "mq_port": int(os.getenv("MQ_PORT", "5672")),
    "mq_user": os.getenv("MQ_USER", "lingjing"),
    "mq_password": os.getenv("MQ_PASSWORD", "lingjing_mq_2026"),
    "mq_vhost": os.getenv("MQ_VHOST", "/"),
    "exchange_name": os.getenv("EXCHANGE_NAME", "lingjing.events"),
    "poll_interval": int(os.getenv("POLL_INTERVAL", "10")),
    "state_db": os.getenv("STATE_DB", "/home/ubuntu/event_infra/mes_publisher_state.db"),
}

# ── 日志配置 ──────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("mes-publisher")

# ── 全局变量 ──────────────────────────────────────────────
running = True
connection = None
channel = None

# ── 状态数据库 ──────────────────────────────────────────────
def init_state_db():
    """初始化状态数据库"""
    conn = sqlite3.connect(CONFIG["state_db"])
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS published_mo_events (
            mo_id INTEGER PRIMARY KEY,
            event_id TEXT NOT NULL,
            published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status INTEGER NOT NULL
        )
    """)
    conn.commit()
    conn.close()
    logger.info(f"State DB initialized: {CONFIG[\"state_db\"]}")

def is_mo_published(mo_id: int) -> bool:
    """检查 MO 是否已发布事件"""
    conn = sqlite3.connect(CONFIG["state_db"])
    c = conn.cursor()
    c.execute("SELECT 1 FROM published_mo_events WHERE mo_id = ?", (mo_id,))
    result = c.fetchone() is not None
    conn.close()
    return result

def mark_mo_published(mo_id: int, event_id: str, status: int):
    """标记 MO 已发布事件"""
    conn = sqlite3.connect(CONFIG["state_db"])
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO published_mo_events (mo_id, event_id, status) VALUES (?, ?, ?)",
        (mo_id, event_id, status)
    )
    conn.commit()
    conn.close()

# ── Dolibarr API ──────────────────────────────────────────────
def get_completed_mos() -> list[dict]:
    """从 Dolibarr 获取已完成的 MO (status=3)"""
    try:
        headers = {}
        if CONFIG["dolibarr_api_key"]:
            headers["DOLAPIKEY"] = CONFIG["dolibarr_api_key"]
        
        with httpx.Client(base_url=CONFIG["dolibarr_url"], headers=headers, timeout=10) as client:
            # 获取所有 MO，然后过滤 status=3
            resp = client.get("/api/index.php/mos", params={"limit": 100})
            resp.raise_for_status()
            all_mos = resp.json()
            
            # 过滤 status=3 (Produced)
            completed = [m for m in all_mos if str(m.get("status", "0")) == "3"]
            return completed
    except Exception as e:
        logger.error(f"Failed to fetch MOs from Dolibarr: {e}")
        return []

# ── RabbitMQ 连接 ──────────────────────────────────────────────
def connect_mq():
    """连接 RabbitMQ"""
    global connection, channel
    
    credentials = pika.PlainCredentials(CONFIG["mq_user"], CONFIG["mq_password"])
    parameters = pika.ConnectionParameters(
        host=CONFIG["mq_host"],
        port=CONFIG["mq_port"],
        virtual_host=CONFIG["mq_vhost"],
        credentials=credentials,
        connection_attempts=5,
        retry_delay=5,
        heartbeat=60,
    )
    
    connection = pika.BlockingConnection(parameters)
    channel = connection.channel()
    
    # 确保 Exchange 存在
    channel.exchange_declare(
        exchange=CONFIG["exchange_name"],
        exchange_type="topic",
        durable=True
    )
    
    logger.info(f"Connected to RabbitMQ at {CONFIG[\"mq_host\"]}:{CONFIG[\"mq_port\"]}")
    return channel

def publish_event(mo: dict) -> bool:
    """发布 MES 工单完成事件"""
    global channel
    
    event_id = str(uuid.uuid4())
    event_type = "mes.workorder.completed"
    routing_key = "mes.workorder.completed"
    
    # CloudEvents v1.0 格式
    event = {
        "id": event_id,
        "source": "/mes/dolibarr",
        "specversion": "1.0",
        "type": event_type,
        "time": datetime.now(timezone.utc).isoformat(),
        "data": {
            "mo_id": int(mo.get("id", 0)),
            "mo_ref": mo.get("ref", ""),
            "product_id": int(mo.get("fk_product", 0)),
            "bom_id": mo.get("fk_bom"),
            "qty": float(mo.get("qty", 0)),
            "status": int(mo.get("status", 0)),
            "note_public": mo.get("note_public", ""),
            "plan_date_start": mo.get("plan_date_start"),
            "plan_date_end": mo.get("plan_date_end"),
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
    }
    
    try:
        channel.basic_publish(
            exchange=CONFIG["exchange_name"],
            routing_key=routing_key,
            body=json.dumps(event, default=str),
            properties=pika.BasicProperties(
                delivery_mode=2,  # persistent
                content_type="application/json",
            )
        )
        logger.info(f"Published {event_type}: mo_id={mo.get(\"id\")}, event_id={event_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to publish event: {e}")
        return False

# ── 主循环 ──────────────────────────────────────────────
def signal_handler(signum, frame):
    """信号处理器"""
    global running
    logger.info(f"Received signal {signum}, shutting down...")
    running = False

def main():
    global running, connection, channel
    
    # 注册信号处理器
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # 初始化状态数据库
    init_state_db()
    
    # 连接 RabbitMQ
    retry_count = 0
    max_retries = 10
    retry_delay = 5
    
    while running and retry_count < max_retries:
        try:
            connect_mq()
            retry_count = 0
            
            logger.info("MES Event Publisher started, polling Dolibarr for completed MOs...")
            
            while running:
                try:
                    # 查询已完成的 MO
                    completed_mos = get_completed_mos()
                    
                    if completed_mos:
                        logger.info(f"Found {len(completed_mos)} completed MOs")
                    
                    for mo in completed_mos:
                        mo_id = int(mo.get("id", 0))
                        
                        # 检查是否已发布
                        if is_mo_published(mo_id):
                            logger.debug(f"MO {mo_id} already published, skipping")
                            continue
                        
                        # 发布事件
                        event_id = str(uuid.uuid4())
                        if publish_event(mo):
                            mark_mo_published(mo_id, event_id, int(mo.get("status", 0)))
                        else:
                            logger.warning(f"Failed to publish MO {mo_id}, will retry")
                    
                    # 等待下一次轮询
                    time.sleep(CONFIG["poll_interval"])
                    
                except pika.exceptions.ConnectionClosedByBroker:
                    logger.warning("Connection closed by broker, reconnecting...")
                    break
                except pika.exceptions.AMQPConnectionError:
                    logger.warning("AMQP connection error, reconnecting...")
                    break
                except Exception as e:
                    logger.error(f"Error in poll loop: {e}")
                    time.sleep(CONFIG["poll_interval"])
                    
        except pika.exceptions.AMQPConnectionError as e:
            retry_count += 1
            logger.error(f"MQ connection failed (attempt {retry_count}/{max_retries}): {e}")
            if retry_count < max_retries:
                time.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, 60)
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            if retry_count < max_retries:
                time.sleep(retry_delay)
    
    # 清理
    if connection and connection.is_open:
        connection.close()
        logger.info("Connection closed")
    
    logger.info("MES Event Publisher stopped")

if __name__ == "__main__":
    main()
