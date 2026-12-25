
import json
import uuid

from datetime import datetime, timezone

import pika
from sqlalchemy import select

from database.connection import SessionLocal
from database.models import Indicator, MessageEvent
from messaging.rabbitmq import (
    get_connection,
    declare_queue,
    QUEUE_NAME
)


def publish_indicators(indicator_ids=None, pipeline_run_id=None):

    if not indicator_ids:
        print("No new or updated indicators to publish.")
        return 0

    db = SessionLocal()
    connection = None
    published_count = 0

    try:
        # Remove duplicate IDs while preserving order.
        indicator_ids = list(dict.fromkeys(indicator_ids))

        indicators = db.execute(
            select(Indicator).where(
                Indicator.id.in_(indicator_ids)
            )
        ).scalars().all()

        if not indicators:
            print("No matching indicators found in database.")
            return 0

        connection = get_connection()
        channel = connection.channel()

        declare_queue(channel)
        channel.confirm_delivery()

        for indicator in indicators:

            message_id = str(uuid.uuid4())

            message = {
                "message_id": message_id,
                "pipeline_run_id": pipeline_run_id,
                "indicator_id": indicator.id,
                "indicator": indicator.indicator_value,
                "indicator_type": indicator.indicator_type,
                "severity": indicator.severity,
                "confidence": indicator.confidence,
                "age_days": indicator.age_days,
                "published_at": datetime.now(
                    timezone.utc
                ).isoformat()
            }

            confirmed = channel.basic_publish(
                exchange="",
                routing_key=QUEUE_NAME,
                body=json.dumps(message),
                properties=pika.BasicProperties(
                    delivery_mode=2,
                    content_type="application/json",
                    message_id=message_id
                ),
                mandatory=True
            )

            if confirmed is False:
                raise RuntimeError(
                    f"RabbitMQ did not confirm message {message_id}"
                )

            # Record successful publication in PostgreSQL.
            event = MessageEvent(
                message_id=message_id,
                pipeline_run_id=pipeline_run_id,
                indicator_id=indicator.id,
                worker_id=None,
                event_type="PUBLISHED",
                details="Indicator successfully published to RabbitMQ."
            )

            db.add(event)
            db.commit()

            published_count += 1

            print(
                f"Published {published_count}: "
                f"{indicator.indicator_value}"
            )

        print("\n========== RABBITMQ PUBLISH REPORT ==========")
        print(f"Queue: {QUEUE_NAME}")
        print(f"Indicators selected: {len(indicators)}")
        print(f"Messages published: {published_count}")
        print("Status: SUCCESS")
        print("=============================================")

        return published_count

    except Exception:
        db.rollback()
        print("RabbitMQ publishing failed.")
        raise

    finally:
        if connection is not None and connection.is_open:
            connection.close()

        db.close()


if __name__ == "__main__":
    print(
        "Run the publisher through the pipeline with "
        "specific indicator IDs."
    )

