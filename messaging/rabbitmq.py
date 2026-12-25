
import os

import pika
from dotenv import load_dotenv

from config.settings import ROOT_DIR

load_dotenv(ROOT_DIR / ".env")

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "127.0.0.1")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))

RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD", "guest")

QUEUE_NAME = "cybersentinel.indicators"


def get_connection():

    credentials = pika.PlainCredentials(
        RABBITMQ_USER,
        RABBITMQ_PASSWORD
    )

    parameters = pika.ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
        heartbeat=60,
        blocked_connection_timeout=30
    )

    return pika.BlockingConnection(parameters)


def declare_queue(channel):

    channel.queue_declare(
        queue=QUEUE_NAME,
        durable=True
    )
