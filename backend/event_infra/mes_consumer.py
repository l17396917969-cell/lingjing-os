#!/usr/bin/env python3
"""
MES Event Consumer
Subscribes to aps.schedule.completed events from RabbitMQ
and creates manufacturing orders in Dolibarr.

Features:
- Idempotency via event_id tracking (SQLite)
- Dead Letter Queue for failed messages
- Structured logging
"""

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pika
from cloudevents.conversion import to_structured
from cloudevents.http import CloudEvent

# ── Configuration ─────────────────────────────────────────────────────────────

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "lingjing")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "lingjing_mq_2026")

EXCHANGE_NAME = "lingjing.events"
EXCHANGE_TYPE = "topic"
QUEUE_NAME = "mes.schedule.completed"
ROUTING_KEY = "aps.schedule.completed"
DLQ_NAME = "mes.schedule.completed.dlq"

DOLIBARR_URL = os.getenv("DOLIBARR_URL", "http://localhost:8081")
DOLIBARR_API_KEY = os.getenv("DOLIBARR_API_KEY", "devkey")

# Idempotency DB path
IDEMPOTENCY_DB = Path(os.getenv("IDEMPOTENCY_DB", "/home/ubuntu/event_infra/mes_idempotency.db"))

# ── Logging (simple, no external deps) ────────────────────────────────────────

def log(level: str, msg: str, **kwargs):
    ts = datetime.now(timezone.utc).isoformat()
    extra = " ".join(f"{k}={v}" for k, v in kwargs.items())
    print(f"[{ts}] [{level}] {msg} {extra}", file=sys.stderr, flush=True)

def log_info(msg: str, **kwargs): log("INFO", msg, **kwargs)
def log_error(msg: str, **kwargs): log("ERROR", msg, **kwargs)
def log_warn(msg: str, **kwargs): log("WARN", msg, **kwargs)

# ── Idempotency (SQLite) ───────────────────────────────────────────────────────

def init_idempotency_db():
    """Initialize SQLite DB for tracking processed events."""
    conn = sqlite3.connect(IDEMPOTENCY_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS processed_events (
            event_id TEXT PRIMARY KEY,
            processed_at TEXT NOT NULL,
            schedule_id TEXT,
            work_orders_created INTEGER DEFAULT 0
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_processed_at ON processed_events(processed_at)")
    conn.commit()
    conn.close()
    log_info("Idempotency DB initialized", path=str(IDEMPOTENCY_DB))

def is_event_processed(event_id: str) -> bool:
    """Check if event was already processed."""
    conn = sqlite3.connect(IDEMPOTENCY_DB)
    cur = conn.execute("SELECT 1 FROM processed_events WHERE event_id = ?", (event_id,))
    exists = cur.fetchone() is not None
    conn.close()
    return exists

def mark_event_processed(event_id: str, schedule_id: str = None, work_orders_created: int = 0):
    """Mark event as processed."""
    conn = sqlite3.connect(IDEMPOTENCY_DB)
    conn.execute(
        "INSERT OR REPLACE INTO processed_events (event_id, processed_at, schedule_id, work_orders_created) VALUES (?, ?, ?, ?)",
        (event_id, datetime.now(timezone.utc).isoformat(), schedule_id, work_orders_created)
    )
    conn.commit()
    conn.close()

# ── Dolibarr API Client ───────────────────────────────────────────────────────

def create_work_order(product_id: int, qty: int, bom_id: int = 0,
                      plan_date_start: str = "", plan_date_end: str = "",
                      ref: str = "", notes: str = "") -> dict:
    """Create a manufacturing order in Dolibarr."""
    with httpx.Client(
        base_url=DOLIBARR_URL,
        headers={"DOLAPIKEY": DOLIBARR_API_KEY, "Accept-Encoding": "identity"},
        timeout=15
    ) as c:
        payload = {
            "fk_product": str(product_id),
            "qty": str(qty),
            "status": "0",  # Draft
            "note_public": notes,
        }
        if bom_id:
            payload["fk_bom"] = str(bom_id)
        if ref:
            payload["ref"] = ref
        if plan_date_start:
            payload["plan_date_start"] = plan_date_start
        if plan_date_end:
            payload["plan_date_end"] = plan_date_end

        resp = c.post("/api/index.php/mos", json=payload)
        resp.raise_for_status()
        mo_id = resp.json()

        # Fetch created MO details
        detail = c.get(f"/api/index.php/mos/{mo_id}")
        if detail.status_code == 200:
            mo = detail.json()
            return {
                "id": mo.get("id"),
                "ref": mo.get("ref"),
                "product_id": product_id,
                "qty": qty,
                "bom_id": bom_id or None,
                "plan_date_start": mo.get("plan_date_start"),
                "plan_date_end": mo.get("plan_date_end"),
                "status": "Draft",
            }
        return {"id": mo_id, "status": "Created"}

# ── Event Handler ─────────────────────────────────────────────────────────────

def handle_schedule_completed(event_data: dict) -> int:
    """
    Handle aps.schedule.completed event.
    Creates manufacturing orders in Dolibarr.
    Returns number of work orders created.
    """
    payload = event_data.get("data", {})
    schedule_id = payload.get("schedule_id", "unknown")
    work_orders = payload.get("work_orders", [])

    if not work_orders:
        log_warn("No work orders in event", schedule_id=schedule_id)
        return 0

    created_count = 0
    for wo in work_orders:
        try:
            result = create_work_order(
                product_id=wo.get("product_id"),
                qty=wo.get("qty"),
                bom_id=wo.get("bom_id", 0),
                plan_date_start=wo.get("plan_date_start", ""),
                plan_date_end=wo.get("plan_date_end", ""),
                notes=f"Created from APS schedule {schedule_id}"
            )
            created_count += 1
            log_info(
                "Work order created",
                mo_id=result.get("id"),
                ref=result.get("ref"),
                product_id=wo.get("product_id"),
                qty=wo.get("qty")
            )
        except Exception as e:
            log_error(
                "Failed to create work order",
                product_id=wo.get("product_id"),
                error=str(e)
            )
            # Continue with other work orders

    return created_count

# ── RabbitMQ Consumer ─────────────────────────────────────────────────────────

def setup_rabbitmq(channel):
    """Setup exchange, queues, and bindings."""
    # Declare exchange
    channel.exchange_declare(
        exchange=EXCHANGE_NAME,
        exchange_type=EXCHANGE_TYPE,
        durable=True
    )

    # Declare DLQ first
    channel.queue_declare(
        queue=DLQ_NAME,
        durable=True
    )

    # Declare main queue with DLX
    channel.queue_declare(
        queue=QUEUE_NAME,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": DLQ_NAME
        }
    )

    # Bind queue to exchange
    channel.queue_bind(
        queue=QUEUE_NAME,
        exchange=EXCHANGE_NAME,
        routing_key=ROUTING_KEY
    )

    log_info(
        "RabbitMQ setup complete",
        exchange=EXCHANGE_NAME,
        queue=QUEUE_NAME,
        routing_key=ROUTING_KEY,
        dlq=DLQ_NAME
    )

def on_message(ch, method, properties, body):
    """Process incoming message."""
    try:
        # Parse CloudEvent
        event_data = json.loads(body.decode("utf-8"))

        # Extract event_id (use message ID or generate one)
        event_id = (
            properties.message_id or
            event_data.get("id") or
            event_data.get("event_id") or
            f"{event_data.get('type','unknown')}-{datetime.now(timezone.utc).isoformat()}"
        )

        log_info(
            "Message received",
            event_id=event_id,
            event_type=event_data.get("type"),
            routing_key=method.routing_key
        )

        # Idempotency check
        if is_event_processed(event_id):
            log_warn("Event already processed, skipping", event_id=event_id)
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        # Process event
        event_type = event_data.get("type", "")
        if event_type == "aps.schedule.completed":
            schedule_id = event_data.get("data", {}).get("schedule_id")
            work_orders_created = handle_schedule_completed(event_data)
            mark_event_processed(event_id, schedule_id, work_orders_created)
            log_info(
                "Event processed successfully",
                event_id=event_id,
                schedule_id=schedule_id,
                work_orders_created=work_orders_created
            )
        else:
            log_warn("Unknown event type, skipping", event_type=event_type)
            mark_event_processed(event_id)

        # Acknowledge message
        ch.basic_ack(delivery_tag=method.delivery_tag)

    except json.JSONDecodeError as e:
        log_error("Failed to parse message", error=str(e))
        # Reject and send to DLQ
        ch.basic_reject(delivery_tag=method.delivery_tag, requeue=False)

    except Exception as e:
        log_error("Failed to process message", error=str(e), exc_type=type(e).__name__)
        # Reject and send to DLQ
        ch.basic_reject(delivery_tag=method.delivery_tag, requeue=False)

def main():
    """Main entry point."""
    log_info("MES Consumer starting...")
    log_info("Configuration",
             rabbitmq_host=RABBITMQ_HOST,
             rabbitmq_port=RABBITMQ_PORT,
             dolibarr_url=DOLIBARR_URL,
             queue=QUEUE_NAME)

    # Initialize idempotency DB
    init_idempotency_db()

    # Connect to RabbitMQ
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    parameters = pika.ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
        heartbeat=60
    )

    connection = pika.BlockingConnection(parameters)
    channel = connection.channel()

    # Setup exchange and queues
    setup_rabbitmq(channel)

    # Start consuming
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=QUEUE_NAME, on_message_callback=on_message)

    log_info("MES Consumer ready, waiting for messages...")
    print("MES Consumer running. Press CTRL+C to exit.", flush=True)

    try:
        channel.start_consuming()
    except KeyboardInterrupt:
        log_info("Shutting down...")
        channel.stop_consuming()
        connection.close()
        log_info("Shutdown complete")

if __name__ == "__main__":
    main()
