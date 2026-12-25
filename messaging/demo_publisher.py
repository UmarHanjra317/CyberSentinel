import json
import sys
import uuid
import argparse

from datetime import datetime, timezone

import pika

from messaging.rabbitmq import (
    get_connection,
    declare_queue,
    QUEUE_NAME
)


def publish_demo_messages(count=12):

    connection = None
    published = 0

    samples = [
        {
            "indicator": "demo-malware-01.example.invalid",
            "indicator_type": "DOMAIN",
            "severity": "HIGH",
            "confidence": "HIGH"
        },
        {
            "indicator": "demo-phishing-02.example.invalid",
            "indicator_type": "DOMAIN",
            "severity": "MEDIUM",
            "confidence": "HIGH"
        },
        {
            "indicator": "203.0.113.10",
            "indicator_type": "IP",
            "severity": "CRITICAL",
            "confidence": "HIGH"
        },
        {
            "indicator": "198.51.100.25",
            "indicator_type": "IP",
            "severity": "HIGH",
            "confidence": "MEDIUM"
        }
    ]

    try:
        connection = get_connection()
        channel = connection.channel()

        declare_queue(channel)
        channel.confirm_delivery()

        print("\n======================================")
        print(" CYBERSENTINEL DEMO MESSAGE PUBLISHER")
        print("======================================")
        print(f"Queue: {QUEUE_NAME}")
        print(f"Messages requested: {count}")
        print("Mode: SYNTHETIC TEST DATA")
        print("--------------------------------------")

        for index in range(count):

            sample = samples[index % len(samples)]
            message_id = str(uuid.uuid4())

            message = {
                "message_id": message_id,
                "pipeline_run_id": None,
                "indicator_id": None,
                "indicator": sample["indicator"],
                "indicator_type": sample["indicator_type"],
                "severity": sample["severity"],
                "confidence": sample["confidence"],
                "age_days": 0,
                "published_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "source": "CYBERSENTINEL_DEMO",
                "is_demo": True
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
                    f"Message {message_id} was not confirmed."
                )

            published += 1

            print(
                f"Published {published}/{count}: "
                f"{sample['indicator']} "
                f"[DEMO]"
            )

        print("--------------------------------------")
        print(f"Successfully published: {published}")
        print("======================================")

        return published

    except Exception as error:
        print(f"\nDEMO PUBLISHING FAILED: {error}")
        raise

    finally:
        if connection is not None and connection.is_open:
            connection.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Publish synthetic CyberSentinel demo messages."
    )

    parser.add_argument(
        "--count",
        type=int,
        default=12,
        help="Number of synthetic messages to publish."
    )

    args = parser.parse_args()

    if args.count < 1 or args.count > 100:
        print("Message count must be between 1 and 100.")
        sys.exit(1)

    publish_demo_messages(args.count)
