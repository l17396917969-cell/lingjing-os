#!/usr/bin/env python3
"""
WMS Consumer — 订阅 aps.schedule.completed 事件，调用 InvenTree API 检查物料库存

使用方式:
    python3 wms_consumer.py

环境变量:
    MQ_HOST          RabbitMQ 主机 (默认 localhost)
    MQ_PORT          RabbitMQ 端口 (默认 5672)
    MQ_USER          RabbitMQ 用户 (默认 lingjing)
    MQ_PASSWORD      RabbitMQ 密码 (默认 lingjing_mq_2026)
    MQ_VHOST         RabbitMQ vhost (默认 /)
    EXCHANGE_NAME    Exchange 名称 (默认 lingjing.events)
    QUEUE_NAME       队列名称 (默认 wms.schedule.completed)
    ROUTING_KEY      Routing key (默认 aps.schedule.completed)
    DLQ_NAME         死信队列名称 (默认 wms.schedule.completed.dlq)
    INVENTREE_URL    InvenTree API 地址 (默认 http://127.0.0.1:8000)
    IDEMPOTENCY_DB   幂等性数据库路径 (默认 /home/ubuntu/event_infra/wms_idempotency.db)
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
    "mq_host": os.getenv("MQ_HOST", "localhost"),
    "mq_port": int(os.getenv("MQ_PORT", "5672")),
    "mq_user": os.getenv("MQ_USER", "lingjing"),
    "mq_password": os.getenv("MQ_PASSWORD", "lingjing_mq_2026"),
    "mq_vhost": os.getenv("MQ_VHOST", "/"),
    "exchange_name": os.getenv("EXCHANGE_NAME", "lingjing.events"),
    "queue_name": os.getenv("QUEUE_NAME", "wms.schedule.completed"),
    "routing_key": os.getenv("ROUTING_KEY", "aps.schedule.completed"),
    "dlq_name": os.getenv("DLQ_NAME", "wms.schedule.completed.dlq"),
    "inventree_url": os.getenv("INVENTREE_URL", "http://127.0.0.1:8000"),
    "idempotency_db": os.getenv(
        "IDEMPOTENCY_DB", "/home/ubuntu/event_infra/wms_idempotency.db"
    ),
}

# ── 日志配置 ──────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("wms-consumer")

# ── 全局变量 ──────────────────────────────────────────────
running = True
connection = None
channel = None

# ── 幂等性数据库 ──────────────────────────────────────────────
def init_idempotency_db():
    """初始化幂等性数据库"""
    conn = sqlite3.connect(CONFIG["idempotency_db"])
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS processed_events (
            event_id TEXT PRIMARY KEY,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            schedule_id TEXT,
            work_orders_processed INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()
    logger.info(f"Idempotency DB initialized: {CONFIG["idempotency_db"]}")

def is_event_processed(event_id: str) -> bool:
    """检查事件是否已处理"""
    conn = sqlite3.connect(CONFIG["idempotency_db"])
    c = conn.cursor()
    c.execute("SELECT 1 FROM processed_events WHERE event_id = ?", (event_id,))
    result = c.fetchone() is not None
    conn.close()
    return result

def mark_event_processed(event_id: str, schedule_id: str, work_orders_count: int):
    """标记事件已处理"""
    conn = sqlite3.connect(CONFIG["idempotency_db"])
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO processed_events (event_id, schedule_id, work_orders_processed) VALUES (?, ?, ?)",
        (event_id, schedule_id, work_orders_count)
    )
    conn.commit()
    conn.close()

# ── InvenTree API 客户端 ──────────────────────────────────────────────
def get_inventree_client():
    """获取 InvenTree HTTP 客户端"""
    return httpx.Client(base_url=CONFIG["inventree_url"], timeout=30.0)

def find_part_by_name(client: httpx.Client, product_code: str) -> dict | None:
    """根据产品代码查找 InvenTree 零件"""
    try:
        resp = client.get("/api/part/", params={"search": product_code, "limit": 5, "active": True})
        if resp.status_code == 200:
            data = resp.json()
            parts = data if isinstance(data, list) else data.get("results", [])
            if parts:
                return parts[0]  # 返回第一个匹配
    except Exception as e:
        logger.error(f"Error finding part {product_code}: {e}")
    return None

def get_part_stock(client: httpx.Client, part_id: int) -> dict:
    """获取零件库存信息"""
    try:
        resp = client.get(f"/api/part/{part_id}/")
        if resp.status_code == 200:
            part = resp.json()
            return {
                "part_id": part_id,
                "name": part.get("name", "?"),
                "in_stock": float(part.get("in_stock") or 0),
                "minimum_stock": float(part.get("minimum_stock") or 0),
            }
    except Exception as e:
        logger.error(f"Error getting stock for part {part_id}: {e}")
    return {"part_id": part_id, "name": "?", "in_stock": 0, "minimum_stock": 0}

def add_stock_note(client: httpx.Client, part_id: int, note: str) -> bool:
    """为零件添加库存备注"""
    try:
        resp = client.patch(f"/api/part/{part_id}/", json={"notes": note})
        if resp.status_code in (200, 201, 204):
            return True
        else:
            logger.warning(f"Failed to add note to part {part_id}: HTTP {resp.status_code}")
    except Exception as e:
        logger.error(f"Error adding note to part {part_id}: {e}")
    return False

# ── 事件处理逻辑 ──────────────────────────────────────────────
def process_work_orders(payload: dict) -> int:
    """处理排程中的工单，检查物料库存并添加备注
    
    Returns: 处理的工单数量
    """
    work_orders = payload.get("work_orders", [])
    schedule_id = payload.get("schedule_id", "unknown")
    processed_count = 0
    
    client = get_inventree_client()
    try:
        for wo in work_orders:
            product_code = wo.get("product_code", "")
            quantity = wo.get("quantity", 0)
            wo_no = wo.get("wo_no", "?")
            
            if not product_code:
                continue
            
            # 查找 InvenTree 零件
            part = find_part_by_name(client, product_code)
            if not part:
                logger.warning(f"Part not found for product_code: {product_code}")
                continue
            
            part_id = part["pk"]
            stock_info = get_part_stock(client, part_id)
            
            in_stock = stock_info["in_stock"]
            min_stock = stock_info["minimum_stock"]
            part_name = stock_info["name"]
            
            # 检查库存状态
            status = "OK"
            if in_stock == 0:
                status = "CRITICAL"
            elif in_stock < min_stock:
                status = "LOW"
            elif in_stock < quantity:
                status = "WARNING"
            
            # 如果库存不足，添加备注
            if status != "OK":
                note = (
                    f"[EVENT-DRIVEN] Schedule {schedule_id} | WO {wo_no} | "
                    f"Requires {quantity} units of {product_code}. "
                    f"Current stock: {in_stock} (min: {min_stock}). "
                    f"Status: {status}. Auto-alert at {datetime.now(timezone.utc).isoformat()}"
                )
                if add_stock_note(client, part_id, note):
                    logger.info(f"Added stock note for {part_name} (part_id={part_id}): {status}")
                else:
                    logger.warning(f"Failed to add note for {part_name}")
            else:
                logger.info(f"Stock OK for {part_name}: {in_stock} >= {quantity}")
            
            processed_count += 1
    finally:
        client.close()
    
    return processed_count

def handle_event(ch, method, properties, body):
    """处理 RabbitMQ 消息"""
    try:
        # 解析 CloudEvent
        event_data = json.loads(body.decode("utf-8"))
        
        # CloudEvents v1.0 格式
        event_id = event_data.get("id") or str(uuid.uuid4())
        event_type = event_data.get("type", "unknown")
        
        # 获取 payload
        payload = event_data.get("data", event_data)
        schedule_id = payload.get("schedule_id", "unknown")
        
        logger.info(f"Received event: {event_type}, event_id={event_id}, schedule_id={schedule_id}")
        
        # 幂等性检查
        if is_event_processed(event_id):
            logger.info(f"Event {event_id} already processed, skipping")
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return
        
        # 处理工单
        processed_count = process_work_orders(payload)
        
        # 标记已处理
        mark_event_processed(event_id, schedule_id, processed_count)
        
        logger.info(f"Event {event_id} processed: {processed_count} work orders checked")
        ch.basic_ack(delivery_tag=method.delivery_tag)
        
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse event JSON: {e}")
        # 拒绝消息，不重新入队（进入 DLQ）
        ch.basic_reject(delivery_tag=method.delivery_tag, requeue=False)
    except Exception as e:
        logger.error(f"Error processing event: {e}", exc_info=True)
        # 拒绝消息，重新入队重试
        ch.basic_reject(delivery_tag=method.delivery_tag, requeue=True)

# ── RabbitMQ 连接 ──────────────────────────────────────────────
def setup_queue_and_exchange(ch):
    """设置队列和 Exchange"""
    # 声明 Exchange
    ch.exchange_declare(
        exchange=CONFIG["exchange_name"],
        exchange_type="topic",
        durable=True
    )
    
    # 声明 DLQ
    ch.queue_declare(
        queue=CONFIG["dlq_name"],
        durable=True
    )
    
    # 声明主队列（带 DLX）
    queue_args = {
        "x-dead-letter-exchange": "",
        "x-dead-letter-routing-key": CONFIG["dlq_name"],
    }
    ch.queue_declare(
        queue=CONFIG["queue_name"],
        durable=True,
        arguments=queue_args
    )
    
    # 绑定队列到 Exchange
    ch.queue_bind(
        queue=CONFIG["queue_name"],
        exchange=CONFIG["exchange_name"],
        routing_key=CONFIG["routing_key"]
    )
    
    logger.info(f"Queue {CONFIG["queue_name"]} bound to {CONFIG["exchange_name"]} with key {CONFIG["routing_key"]}")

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
    
    setup_queue_and_exchange(channel)
    
    # 设置 QoS
    channel.basic_qos(prefetch_count=1)
    
    # 设置消费者
    channel.basic_consume(
        queue=CONFIG["queue_name"],
        on_message_callback=handle_event,
        auto_ack=False
    )
    
    logger.info(f"Connected to RabbitMQ at {CONFIG["mq_host"]}:{CONFIG["mq_port"]}")
    return channel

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
    
    # 初始化幂等性数据库
    init_idempotency_db()
    
    # 连接 RabbitMQ（带重试）
    retry_count = 0
    max_retries = 10
    retry_delay = 5
    
    while running and retry_count < max_retries:
        try:
            connect_mq()
            retry_count = 0  # 重置重试计数
            
            logger.info("WMS Consumer started, waiting for events...")
            
            while running:
                try:
                    connection.process_data_events(time_limit=1)
                except pika.exceptions.ConnectionClosedByBroker:
                    logger.warning("Connection closed by broker, reconnecting...")
                    break
                except pika.exceptions.AMQPConnectionError:
                    logger.warning("AMQP connection error, reconnecting...")
                    break
                except Exception as e:
                    logger.error(f"Error in event loop: {e}")
                    break
                    
        except pika.exceptions.AMQPConnectionError as e:
            retry_count += 1
            logger.error(f"MQ connection failed (attempt {retry_count}/{max_retries}): {e}")
            if retry_count < max_retries:
                time.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, 60)  # 指数退避
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            if retry_count < max_retries:
                time.sleep(retry_delay)
    
    # 清理
    if connection and connection.is_open:
        connection.close()
        logger.info("Connection closed")
    
    logger.info("WMS Consumer stopped")

if __name__ == "__main__":
    main()
