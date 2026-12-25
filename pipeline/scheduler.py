
import logging
import os
import time

from datetime import datetime, timezone, timedelta

from sqlalchemy import select

from database.connection import SessionLocal
from database.models import PipelineRun

from pipeline.runner import execute_pipeline


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PIPELINE_INTERVAL_SECONDS = int(
    os.getenv("PIPELINE_INTERVAL_SECONDS", "7200")
)

POLL_INTERVAL_SECONDS = 5


# --------------------------------------------------
# LOGGING
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# CREATE PIPELINE REQUEST
# --------------------------------------------------

def create_pipeline_run(trigger_type):

    db = SessionLocal()

    try:

        active_run = db.execute(
            select(PipelineRun.id)
            .where(
                PipelineRun.status.in_(["QUEUED", "RUNNING"])
            )
            .limit(1)
        ).first()

        if active_run is not None:
            return None

        pipeline_run = PipelineRun(
            trigger_type=trigger_type,
            status="QUEUED"
        )

        db.add(pipeline_run)
        db.commit()
        db.refresh(pipeline_run)

        logger.info(
            "Created %s run: %s",
            trigger_type,
            pipeline_run.id
        )

        return pipeline_run.id

    except Exception:

        db.rollback()
        logger.exception("Could not create pipeline run.")
        raise

    finally:
        db.close()


# --------------------------------------------------
# CHECK ACTIVE RUNS
# --------------------------------------------------

def has_active_run():

    db = SessionLocal()

    try:

        result = db.execute(
            select(PipelineRun.id)
            .where(
                PipelineRun.status.in_(["QUEUED", "RUNNING"])
            )
            .limit(1)
        ).first()

        return result is not None

    finally:
        db.close()


# --------------------------------------------------
# CHECK AUTOMATIC SCHEDULE
# --------------------------------------------------

def is_scheduled_run_due():

    db = SessionLocal()

    try:

        latest = db.execute(
            select(PipelineRun)
            .where(
                PipelineRun.trigger_type == "SCHEDULED"
            )
            .order_by(PipelineRun.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()

        if latest is None:
            return True

        last_created = latest.created_at

        if last_created.tzinfo is None:
            last_created = last_created.replace(
                tzinfo=timezone.utc
            )

        next_run = last_created + timedelta(
            seconds=PIPELINE_INTERVAL_SECONDS
        )

        return datetime.now(timezone.utc) >= next_run

    finally:
        db.close()


# --------------------------------------------------
# ATOMICALLY CLAIM QUEUED RUN
# --------------------------------------------------

def claim_next_run():

    db = SessionLocal()

    try:

        pipeline_run = db.execute(
            select(PipelineRun)
            .where(
                PipelineRun.status == "QUEUED"
            )
            .order_by(PipelineRun.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        ).scalar_one_or_none()

        if pipeline_run is None:
            db.commit()
            return None

        pipeline_run.status = "RUNNING"

        pipeline_run.started_at = datetime.now(timezone.utc)

        run_id = pipeline_run.id

        db.commit()

        logger.info(
            "Successfully claimed pipeline run %s",
            run_id
        )

        return run_id

    except Exception:

        db.rollback()
        logger.exception("Could not claim pipeline run.")
        raise

    finally:
        db.close()


# --------------------------------------------------
# RECOVER INTERRUPTED RUNS
# --------------------------------------------------

def recover_interrupted_runs():

    db = SessionLocal()

    try:

        interrupted_runs = (
            db.query(PipelineRun)
            .filter(
                PipelineRun.status == "RUNNING"
            )
            .all()
        )

        recovered_count = 0

        for run in interrupted_runs:

            run.status = "FAILED"

            run.finished_at = datetime.now(timezone.utc)

            run.error_message = (
                "Pipeline interrupted by scheduler shutdown "
                "or unexpected container termination."
            )

            recovered_count += 1

        db.commit()

        logger.info(
            "Recovered %s interrupted pipeline runs.",
            recovered_count
        )

        return recovered_count

    except Exception:

        db.rollback()

        logger.exception(
            "Could not recover interrupted pipeline runs."
        )

        raise

    finally:
        db.close()

# --------------------------------------------------
# MAIN SCHEDULER
# --------------------------------------------------

def run_scheduler():

    if PIPELINE_INTERVAL_SECONDS <= 0:
        raise ValueError(
            "PIPELINE_INTERVAL_SECONDS must be positive."
        )

    logger.info("========================================")
    logger.info("CYBERSENTINEL SCHEDULER STARTED")
    logger.info(
        "Automatic interval: %.2f hours",
        PIPELINE_INTERVAL_SECONDS / 3600
    )
    logger.info("========================================")
    recover_interrupted_runs()

    while True:

        try:

            if (
                not has_active_run()
                and is_scheduled_run_due()
            ):

                create_pipeline_run("SCHEDULED")

            run_id = claim_next_run()

            if run_id is not None:

                logger.info(
                    "Executing pipeline run %s",
                    run_id
                )

                try:
                    execute_pipeline(run_id)

                except Exception:
                    logger.exception(
                        "Pipeline run %s failed.",
                        run_id
                    )

            else:

                time.sleep(POLL_INTERVAL_SECONDS)

        except KeyboardInterrupt:

            logger.info("Scheduler stopped.")
            break

        except Exception:

            logger.exception(
                "Unexpected scheduler error."
            )

            time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":

    run_scheduler()
