from pathlib import Path
import re
import shutil
import sys
import subprocess

files = {
    "models": Path("database/models.py"),
    "worker": Path("workers/worker.py"),
    "routes": Path("api/routes.py"),
}

original = {name: path.read_text(encoding="utf-8-sig")
            for name, path in files.items()}

models = original["models"]
worker = original["worker"]
routes = original["routes"]

# --------------------------------------------------
# MODELS: ADD HEARTBEAT COLUMN
# --------------------------------------------------

model_anchor = """    last_processed_at = Column(
        DateTime(timezone=True)
    )"""

model_replacement = model_anchor + """

    heartbeat_at = Column(
        DateTime(timezone=True),
        nullable=True
    )"""

if "heartbeat_at = Column(" not in models:
    if model_anchor not in models:
        raise RuntimeError("Could not locate WorkerStat model anchor.")
    models = models.replace(model_anchor, model_replacement, 1)

# --------------------------------------------------
# WORKER: ADD THREADING IMPORT
# --------------------------------------------------

if "import threading" not in worker:
    worker = worker.replace(
        "import uuid",
        "import uuid\nimport threading",
        1
    )

# --------------------------------------------------
# WORKER: ADD HEARTBEAT FUNCTIONS
# --------------------------------------------------

heartbeat_code = '''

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

'''

if "def update_heartbeat():" not in worker:
    worker_anchor = 'WORKER_ID = os.getenv("WORKER_ID", "worker-local")'
    if worker_anchor not in worker:
        raise RuntimeError("Could not locate WORKER_ID in worker.py.")

    worker = worker.replace(
        worker_anchor,
        worker_anchor + heartbeat_code,
        1
    )

# --------------------------------------------------
# WORKER: REPLACE STARTUP FUNCTION
# --------------------------------------------------

new_start_worker = '''def start_worker():

    connection = None
    stop_event = threading.Event()
    heartbeat_thread = None

    try:
        logger.info(f"Starting {WORKER_ID}...")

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
'''

pattern = (
    r'def start_worker\(\):[\s\S]*?'
    r'if __name__ == ["\']__main__["\']:\s*'
    r'start_worker\(\)\s*'
)

worker, replacements = re.subn(
    pattern,
    lambda match: new_start_worker,
    worker,
    count=1
)

if replacements != 1:
    raise RuntimeError("Could not safely replace start_worker().")

# --------------------------------------------------
# API: IMPORT TIMEDELTA
# --------------------------------------------------

if "from datetime import datetime, timezone, timedelta" not in routes:
    routes = routes.replace(
        "from datetime import datetime, timezone",
        "from datetime import datetime, timezone, timedelta",
        1
    )

# --------------------------------------------------
# API: COUNT ONLY RECENTLY ACTIVE WORKERS
# --------------------------------------------------

old_count = '''    total_workers = (
        db.query(func.count(WorkerStat.id)).scalar() or 0
    )'''

new_count = '''    active_since = (
        datetime.now(timezone.utc) - timedelta(seconds=30)
    )

    total_workers = (
        db.query(func.count(WorkerStat.id))
        .filter(WorkerStat.heartbeat_at >= active_since)
        .scalar() or 0
    )'''

if new_count not in routes:
    if old_count not in routes:
        raise RuntimeError("Could not locate total_workers calculation.")
    routes = routes.replace(old_count, new_count, 1)

# --------------------------------------------------
# VALIDATE BEFORE WRITING ANY FILE
# --------------------------------------------------

updated = {
    "models": models,
    "worker": worker,
    "routes": routes,
}

for name, content in updated.items():
    compile(content, str(files[name]), "exec")

# --------------------------------------------------
# BACKUP AND SAVE
# --------------------------------------------------

for name, path in files.items():
    backup = path.with_name(path.name + ".before_heartbeat.bak")
    shutil.copy2(path, backup)
    path.write_text(updated[name], encoding="utf-8")

print("Updated database/models.py")
print("Updated workers/worker.py")
print("Updated api/routes.py")
print("Created backups for all three files.")

# --------------------------------------------------
# PYTHON SYNTAX CHECK
# --------------------------------------------------

for path in files.values():
    subprocess.run(
        [sys.executable, "-m", "py_compile", str(path)],
        check=True
    )

print("\nPython syntax checks passed.")

