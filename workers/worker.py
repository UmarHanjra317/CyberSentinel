
import json
import os
import logging
import time
import uuid
import threading

from datetime import datetime, timezone
from sqlalchemy.dialects.postgresql import insert
from prometheus_client import Counter, Histogram, start_http_server

from database.connection import SessionLocal
from database.models import WorkerStat, MessageEvent

from messaging.rabbitmq import (
    get_connection,
    declare_queue,
    QUEUE_NAME
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)

WORKER_ID = os.getenv("WORKER_ID", "worker-local")

# Prometheus metrics for this worker
MESSAGES_PROCESSED = Counter(
    "cybersentinel_worker_messages_total",
    "Total messages processed by worker",
    ["worker_id", "status"]
)

MESSAGE_PROCESSING_TIME = Histogram(
    "cybersentinel_worker_processing_seconds",
    "Message processing duration in seconds",
    ["worker_id"]
)

def update_heartbeat():
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        stmt = insert(WorkerStat).values(
            worker_id=WORKER_ID,
            heartbeat_at=now
        )

        stmt = stmt.on_conflict_do_update(
            index_elements=["worker_id"],
            set_={"heartbeat_at": now}
        )

        db.execute(stmt)
        db.commit()

    except Exception:
        db.rollback()
        logger.exception(
            f"Heartbeat update failed for {WORKER_ID}"
        )

    finally:
        db.close()


def heartbeat_loop(stop_event):
    while not stop_event.is_set():
        update_heartbeat()
        stop_event.wait(10)




def calculate_risk(severity, confidence):

    severity_scores = {
        "CRITICAL": 100,
        "HIGH": 75,
        "MEDIUM": 50,
        "LOW": 25
    }

    confidence_factors = {
        "HIGH": 1.0,
        "MEDIUM": 0.75,
        "LOW": 0.5
    }

    base_score = severity_scores.get(
        str(severity).upper(), 25
    )

    confidence_factor = confidence_factors.get(
        str(confidence).upper(), 0.5
    )

    return round(base_score * confidence_factor, 2)


def record_message_event(
    message_id,
    event_type,
    message=None,
    details=None
):

    db = SessionLocal()

    try:
        message = message or {}

        pipeline_run_id = message.get("pipeline_run_id")
        indicator_id = message.get("indicator_id")

        event = MessageEvent(
            message_id=str(message_id),
            pipeline_run_id=pipeline_run_id,
            indicator_id=indicator_id,
            worker_id=WORKER_ID,
            event_type=event_type,
            details=details
        )

        db.add(event)
        db.commit()

    except Exception:
        db.rollback()
        logger.exception(
            "Unable to record message event: %s",
            event_type
        )

    finally:
        db.close()


def update_statistics(success, processing_ms):

    db = SessionLocal()

    try:
        stmt = insert(WorkerStat).values(
            worker_id=WORKER_ID,
            total_processed=1,
            successful=1 if success else 0,
            failed=0 if success else 1,
            total_processing_ms=processing_ms,
            last_processed_at=datetime.now(timezone.utc)
        )

        stmt = stmt.on_conflict_do_update(
            index_elements=["worker_id"],
            set_={
                "total_processed": WorkerStat.total_processed + 1,
                "successful": (
                    WorkerStat.successful + (1 if success else 0)
                ),
                "failed": (
                    WorkerStat.failed + (0 if success else 1)
                ),
                "total_processing_ms": (
                    WorkerStat.total_processing_ms + processing_ms
                ),
                "last_processed_at": datetime.now(timezone.utc)
            }
        )

        db.execute(stmt)
        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Unable to update worker statistics.")

    finally:
        db.close()


def process_message(message):

    time.sleep(0.05)

    required_fields = [
        "message_id",
        "indicator_id",
        "indicator",
        "indicator_type",
        "severity",
        "confidence"
    ]

    for field in required_fields:
        if field not in message:
            raise ValueError(f"Missing required field: {field}")

    risk_score = calculate_risk(
        message["severity"],
        message["confidence"]
    )

    logger.info(
        f"Worker: {WORKER_ID} | "
        f"Indicator ID: {message['indicator_id']} | "
        f"Type: {message['indicator_type']} | "
        f"Severity: {message['severity']} | "
        f"Risk Score: {risk_score}"
    )


def callback(channel, method, properties, body):

    start_time = time.perf_counter()
    success = False
    message = {}

    message_id = (
        getattr(properties, "message_id", None)
        or str(uuid.uuid4())
    )

    try:
        message = json.loads(body.decode("utf-8"))

        if not isinstance(message, dict):
            raise ValueError("Message must contain a JSON object.")

        message_id = message.get("message_id") or message_id

        record_message_event(
            message_id,
            "RECEIVED",
            message,
            "Worker received message from RabbitMQ."
        )

        process_message(message)

        success = True

    except Exception as error:

        logger.error(
            f"Worker {WORKER_ID} failed to process message: {error}"
        )

    processing_ms = round(
        (time.perf_counter() - start_time) * 1000
    )

    update_statistics(success, processing_ms)

    # Record real processing metrics
    MESSAGES_PROCESSED.labels(
        worker_id=WORKER_ID,
        status="success" if success else "failed"
    ).inc()

    MESSAGE_PROCESSING_TIME.labels(
        worker_id=WORKER_ID
    ).observe(processing_ms / 1000)

    if success:

        channel.basic_ack(
            delivery_tag=method.delivery_tag
        )

        record_message_event(
            message_id,
            "ACKNOWLEDGED",
            message,
            "Message processed successfully and acknowledged."
        )

    else:

        channel.basic_nack(
            delivery_tag=method.delivery_tag,
            requeue=False
        )

        record_message_event(
            message_id,
            "FAILED",
            message,
            "Message processing failed and was rejected."
        )


def start_worker():

    connection = None
    stop_event = threading.Event()
    heartbeat_thread = None

    try:
        logger.info(f"Starting {WORKER_ID}...")

        # Expose metrics inside the Docker network
        start_http_server(9101)
        logger.info(f"{WORKER_ID} metrics available on port 9101")

        connection = get_connection()
        channel = connection.channel()

        declare_queue(channel)

        channel.basic_qos(prefetch_count=1)

        channel.basic_consume(
            queue=QUEUE_NAME,
            on_message_callback=callback,
            auto_ack=False
        )

        heartbeat_thread = threading.Thread(
            target=heartbeat_loop,
            args=(stop_event,),
            daemon=True
        )

        heartbeat_thread.start()

        logger.info(f"{WORKER_ID} is waiting for messages...")
        logger.info(f"Listening to queue: {QUEUE_NAME}")

        channel.start_consuming()

    except KeyboardInterrupt:
        logger.info(f"Stopping {WORKER_ID}...")

    finally:
        stop_event.set()

        if heartbeat_thread is not None:
            heartbeat_thread.join(timeout=2)

        if connection and connection.is_open:
            connection.close()


if __name__ == "__main__":
    start_worker()
