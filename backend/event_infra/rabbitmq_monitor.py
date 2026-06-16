#!/usr/bin/env python3
"""
RabbitMQ Monitor — Check queue health and consumer status via Management API
Sends alerts when: queue depth too high, consumers missing, DLQ has messages
"""

import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timezone

import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("rabbitmq-monitor")

CONFIG = {
    "mq_host": os.getenv("MQ_HOST", "127.0.0.1"),
    "mq_port": int(os.getenv("MQ_MANAGEMENT_PORT", "15672")),
    "mq_user": os.getenv("MQ_USER", "lingjing"),
    "mq_password": os.getenv("MQ_PASSWORD", "lingjing_mq_2026"),
    "vhost": os.getenv("MQ_VHOST", "/"),
    "check_interval": int(os.getenv("CHECK_INTERVAL", "60")),
    "queue_depth_warning": int(os.getenv("QUEUE_DEPTH_WARNING", "100")),
    "queue_depth_critical": int(os.getenv("QUEUE_DEPTH_CRITICAL", "1000")),
    "alert_db": os.getenv("ALERT_DB", "/home/ubuntu/event_infra/rabbitmq_alerts.db"),
}

EXPECTED_QUEUES = {
    "mes.schedule.completed": {"min_consumers": 1},
    "wms.schedule.completed": {"min_consumers": 1},
    "tms.schedule.completed": {"min_consumers": 1},
    "aps.workorder.feedback": {"min_consumers": 0},  # blocked by SG
    "aps.inventory.feedback": {"min_consumers": 0},  # blocked by SG
}


def init_alert_db():
    conn = sqlite3.connect(CONFIG["alert_db"])
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_type TEXT NOT NULL,
            queue_name TEXT,
            severity TEXT NOT NULL,
            message TEXT,
            details TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            acknowledged INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def record_alert(alert_type, queue_name, severity, message, details=""):
    conn = sqlite3.connect(CONFIG["alert_db"])
    c = conn.cursor()
    # Avoid duplicate alerts within 5 minutes
    c.execute(
        """SELECT id FROM alerts WHERE alert_type=? AND queue_name=? AND severity=? AND acknowledged=0 AND created_at > datetime('now', '-5 minutes')""",
        (alert_type, queue_name, severity),
    )
    if c.fetchone():
        conn.close()
        return
    c.execute(
        "INSERT INTO alerts (alert_type, queue_name, severity, message, details) VALUES (?,?,?,?,?)",
        (alert_type, queue_name, severity, message, details),
    )
    conn.commit()
    conn.close()
    logger.warning("ALERT [%s] %s: %s (queue=%s)", severity, alert_type, message, queue_name)


def check_queues():
    try:
        with httpx.Client(
            base_url=f"http://{CONFIG['mq_host']}:{CONFIG['mq_port']}",
            auth=(CONFIG["mq_user"], CONFIG["mq_password"]),
            timeout=10,
        ) as client:
            resp = client.get(f"/api/queues/{CONFIG['vhost'].strip('/')}")
            resp.raise_for_status()
            queues = resp.json()

            now = datetime.now(timezone.utc).isoformat()
            alerts = []
            all_ok = True

            for q in queues:
                name = q.get("name", "")
                messages = q.get("messages", 0)
                consumers = q.get("consumers", 0)
                message_stats = q.get("message_stats", {})
                publish_details = message_stats.get("publish_details", {})
                deliver_details = message_stats.get("deliver_get", 0)

                # Check queue depth
                if messages > CONFIG["queue_depth_critical"]:
                    record_alert("queue_depth", name, "CRITICAL", f"Queue has {messages} messages (critical)")
                    all_ok = False
                elif messages > CONFIG["queue_depth_warning"]:
                    record_alert("queue_depth", name, "WARNING", f"Queue has {messages} messages")
                    all_ok = False

                # Check DLQ
                if name.endswith(".dlq") and messages > 0:
                    record_alert("dead_letter", name, "WARNING", f"DLQ has {messages} dead messages")
                    all_ok = False

                # Check consumer count for expected queues
                if name in EXPECTED_QUEUES:
                    min_c = EXPECTED_QUEUES[name]["min_consumers"]
                    if consumers < min_c:
                        record_alert("missing_consumer", name, "WARNING", f"Expected >= {min_c} consumers, got {consumers}")
                        all_ok = False

            logger.info("Queue check complete: %d queues, status=%s", len(queues), "OK" if all_ok else "ALERTS")
            return True

    except Exception as e:
        logger.error("Failed to check queues: %s", e)
        record_alert("monitor_error", "", "CRITICAL", f"Monitor failed: {e}")
        return False


def main():
    logger.info("RabbitMQ Monitor started (interval=%ds)", CONFIG["check_interval"])
    init_alert_db()

    import signal
    running = True
    def stop(signum, frame):
        nonlocal running
        logger.info("Shutting down...")
        running = False
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    while running:
        check_queues()
        # Sleep in small increments for graceful shutdown
        for _ in range(CONFIG["check_interval"]):
            if not running:
                break
            time.sleep(1)

    logger.info("RabbitMQ Monitor stopped")


if __name__ == "__main__":
    main()
