#!/usr/bin/env python3
"""
WMS Event Publisher — Poll InvenTree stock changes, publish inventory.updated events to RabbitMQ
"""

import json
import logging
import os
import signal
import sqlite3
import time
import uuid
from datetime import datetime, timezone

import httpx
import pika

CONFIG = {
    "wms_url": os.getenv("WMS_URL", "http://127.0.0.1:8000"),
    "wms_token": os.getenv("WMS_TOKEN", ""),
    "mq_host": os.getenv("MQ_HOST", "localhost"),
    "mq_port": int(os.getenv("MQ_PORT", "5672")),
    "mq_user": os.getenv("MQ_USER", "lingjing"),
    "mq_password": os.getenv("MQ_PASSWORD", "lingjing_mq_2026"),
    "mq_vhost": os.getenv("MQ_VHOST", "/"),
    "exchange_name": os.getenv("EXCHANGE_NAME", "lingjing.events"),
    "poll_interval": int(os.getenv("POLL_INTERVAL", "30")),
    "state_db": os.getenv("STATE_DB", "/home/ubuntu/event_infra/wms_publisher_state.db"),
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("wms-publisher")

running = True
connection = None
channel = None


def init_state_db():
    conn = sqlite3.connect(CONFIG["state_db"])
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS part_stock_snapshot (
            part_id INTEGER PRIMARY KEY,
            part_name TEXT,
            in_stock REAL NOT NULL,
            minimum_stock REAL DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS published_stock_events (
            event_id TEXT PRIMARY KEY,
            part_id INTEGER NOT NULL,
            old_stock REAL,
            new_stock REAL,
            delta REAL,
            published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
    logger.info("State DB initialized: %s", CONFIG["state_db"])


def get_stock_snapshots():
    conn = sqlite3.connect(CONFIG["state_db"])
    c = conn.cursor()
    c.execute("SELECT part_id, in_stock, minimum_stock, part_name FROM part_stock_snapshot")
    rows = {}
    for r in c.fetchall():
        rows[r[0]] = (r[1], r[2], r[3])
    conn.close()
    return rows


def save_snapshot(part_id, in_stock, minimum_stock, name):
    conn = sqlite3.connect(CONFIG["state_db"])
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO part_stock_snapshot (part_id, part_name, in_stock, minimum_stock, updated_at) VALUES (?,?,?,?,?)",
        (part_id, name, in_stock, minimum_stock, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    conn.close()


def record_event(event_id, part_id, old_stock, new_stock, delta):
    conn = sqlite3.connect(CONFIG["state_db"])
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO published_stock_events (event_id, part_id, old_stock, new_stock, delta) VALUES (?,?,?,?,?)",
        (event_id, part_id, old_stock, new_stock, delta),
    )
    conn.commit()
    conn.close()


def fetch_all_parts():
    try:
        headers = {}
        if CONFIG["wms_token"]:
            headers["Authorization"] = "Token " + CONFIG["wms_token"]
        with httpx.Client(base_url=CONFIG["wms_url"], headers=headers, timeout=15) as client:
            all_parts = []
            offset = 0
            limit = 100
            while True:
                resp = client.get("/api/part/", params={"limit": limit, "offset": offset})
                resp.raise_for_status()
                data = resp.json()
                results = data.get("results", data) if isinstance(data, dict) else data
                all_parts.extend(results)
                if isinstance(data, dict) and data.get("next"):
                    offset += limit
                else:
                    break
            return all_parts
    except Exception as e:
        logger.error("Failed to fetch parts from InvenTree: %s", e)
        return []


def connect_mq():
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
    channel.exchange_declare(
        exchange=CONFIG["exchange_name"],
        exchange_type="topic",
        durable=True,
    )
    logger.info("Connected to RabbitMQ at %s:%s", CONFIG["mq_host"], CONFIG["mq_port"])


def publish_inventory_event(part, old_stock, new_stock):
    global channel
    event_id = str(uuid.uuid4())
    delta = new_stock - old_stock
    event = {
        "id": event_id,
        "source": "/wms/inventree",
        "specversion": "1.0",
        "type": "wms.inventory.updated",
        "time": datetime.now(timezone.utc).isoformat(),
        "data": {
            "part_id": part.get("pk"),
            "part_name": part.get("name", ""),
            "part_description": part.get("description", ""),
            "category": part.get("category_name", ""),
            "old_stock": old_stock,
            "new_stock": new_stock,
            "delta": delta,
            "minimum_stock": part.get("minimum_stock", 0),
            "below_minimum": new_stock < (part.get("minimum_stock", 0) or 0),
            "changed_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    try:
        channel.basic_publish(
            exchange=CONFIG["exchange_name"],
            routing_key="wms.inventory.updated",
            body=json.dumps(event, default=str),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
            ),
        )
        logger.info("Published wms.inventory.updated: part=%s old=%.1f new=%.1f delta=%+.1f",
                     part.get("name", "?"), old_stock, new_stock, delta)
        record_event(event_id, part.get("pk", 0), old_stock, new_stock, delta)
        return True
    except Exception as e:
        logger.error("Failed to publish inventory event: %s", e)
        return False


def signal_handler(signum, frame):
    global running
    logger.info("Received signal %s, shutting down...", signum)
    running = False


def main():
    global running, connection, channel

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    init_state_db()

    retry_count = 0
    max_retries = 10
    retry_delay = 5

    while running and retry_count < max_retries:
        try:
            connect_mq()
            retry_count = 0
            logger.info("WMS Event Publisher started, polling InvenTree for stock changes...")

            # First run: build snapshot without publishing events
            snapshots = get_stock_snapshots()
            first_run = len(snapshots) == 0
            if first_run:
                logger.info("First run - building initial stock snapshot...")
                parts = fetch_all_parts()
                for p in parts:
                    pk = p.get("pk")
                    if pk is None:
                        continue
                    save_snapshot(pk, float(p.get("in_stock", 0)), float(p.get("minimum_stock", 0)), p.get("name", ""))
                logger.info("Initial snapshot: %d parts", len(parts))

            while running:
                try:
                    parts = fetch_all_parts()
                    snapshots = get_stock_snapshots()

                    for p in parts:
                        pk = p.get("pk")
                        if pk is None:
                            continue
                        new_stock = float(p.get("in_stock", 0))
                        min_stock = float(p.get("minimum_stock", 0))
                        name = p.get("name", "")

                        if pk in snapshots:
                            old_stock = snapshots[pk][0]
                            if new_stock != old_stock:
                                publish_inventory_event(p, old_stock, new_stock)
                                save_snapshot(pk, new_stock, min_stock, name)
                        else:
                            save_snapshot(pk, new_stock, min_stock, name)

                    time.sleep(CONFIG["poll_interval"])

                except pika.exceptions.ConnectionClosedByBroker:
                    logger.warning("Connection closed by broker, reconnecting...")
                    break
                except pika.exceptions.AMQPConnectionError:
                    logger.warning("AMQP connection error, reconnecting...")
                    break
                except Exception as e:
                    logger.error("Error in poll loop: %s", e)
                    time.sleep(CONFIG["poll_interval"])

        except pika.exceptions.AMQPConnectionError as e:
            retry_count += 1
            logger.error("MQ connection failed (attempt %d/%d): %s", retry_count, max_retries, e)
            if retry_count < max_retries:
                time.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, 60)
        except Exception as e:
            logger.error("Unexpected error: %s", e)
            if retry_count < max_retries:
                time.sleep(retry_delay)

    if connection and connection.is_open:
        connection.close()
    logger.info("WMS Event Publisher stopped")


if __name__ == "__main__":
    main()
