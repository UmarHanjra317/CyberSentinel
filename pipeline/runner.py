
import logging

from datetime import datetime, timezone

from sqlalchemy import select

from database.connection import SessionLocal

from database.models import PipelineRun

from publisher.main import run_once as fetch_otx

from etl.transform import run_etl

from database.loader import load_data

from messaging.publisher import publish_indicators


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


def update_pipeline_run(run_id, **values):

    db = SessionLocal()

    try:

        pipeline_run = db.execute(
            select(PipelineRun).where(
                PipelineRun.id == run_id
            )
        ).scalar_one()

        for key, value in values.items():
            setattr(pipeline_run, key, value)

        db.commit()

    except Exception:

        db.rollback()
        raise

    finally:
        db.close()


def execute_pipeline(run_id):

    logger.info(
        "Starting CyberSentinel pipeline run: %s",
        run_id
    )

    try:

        # --------------------------------------------------
        # 1. MARK PIPELINE AS RUNNING
        # --------------------------------------------------

        update_pipeline_run(
            run_id,
            status="RUNNING",
            started_at=datetime.now(timezone.utc),
            error_message=None
        )

        # --------------------------------------------------
        # 2. FETCH DATA FROM OTX
        # --------------------------------------------------

        logger.info("STEP 1: Fetching OTX intelligence...")

        fetch_result = fetch_otx()

        raw_file = fetch_result["raw_file"]

        pulse_count = fetch_result["pulse_count"]

        logger.info(
            "Fetched %s pulses.",
            pulse_count
        )

        # --------------------------------------------------
        # 3. RUN ETL
        # --------------------------------------------------

        logger.info("STEP 2: Running ETL...")

        df, report = run_etl(
            raw_file=raw_file
        )

        statistics = report["statistics"]

        logger.info(
            "ETL completed. Final indicators: %s",
            statistics["final"]
        )

        # --------------------------------------------------
        # 4. LOAD DATA INTO POSTGRESQL
        # --------------------------------------------------

        logger.info(
            "STEP 3: Loading indicators into PostgreSQL..."
        )

        csv_file = report["csv_file"]

        load_report = load_data(
            csv_file=csv_file
        )

        new_ids = load_report.get(
            "new_indicator_ids", []
        )

        updated_ids = load_report.get(
            "updated_indicator_ids", []
        )

        indicator_ids = list(
            dict.fromkeys(new_ids + updated_ids)
        )

        logger.info(
            "New indicators: %s",
            load_report["new_indicators"]
        )

        logger.info(
            "Updated indicators: %s",
            load_report["updated_indicators"]
        )

        # --------------------------------------------------
        # 5. PUBLISH TO RABBITMQ
        # --------------------------------------------------

        logger.info(
            "STEP 4: Publishing indicators to RabbitMQ..."
        )

        published_count = publish_indicators(
            indicator_ids=indicator_ids,
            pipeline_run_id=run_id
        )

        # --------------------------------------------------
        # 6. SAVE SUCCESSFUL PIPELINE STATISTICS
        # --------------------------------------------------

        update_pipeline_run(

            run_id,

            status="SUCCESS",

            finished_at=datetime.now(timezone.utc),

            pulses_fetched=pulse_count,

            extracted=statistics["extracted"],

            valid=statistics["valid"],

            invalid=statistics["invalid"],

            duplicates_removed=statistics["duplicates"],

            new_indicators=load_report["new_indicators"],

            updated_indicators=load_report["updated_indicators"],

            published_count=published_count,

            error_message=None

        )

        logger.info(
            "=========================================="
        )

        logger.info(
            "PIPELINE COMPLETED SUCCESSFULLY"
        )

        logger.info(
            "Run ID: %s",
            run_id
        )

        logger.info(
            "Pulses fetched: %s",
            pulse_count
        )

        logger.info(
            "Indicators published: %s",
            published_count
        )

        logger.info(
            "=========================================="
        )

        return {
            "run_id": run_id,
            "status": "SUCCESS",
            "pulses_fetched": pulse_count,
            "extracted": statistics["extracted"],
            "valid": statistics["valid"],
            "invalid": statistics["invalid"],
            "duplicates": statistics["duplicates"],
            "new_indicators": load_report["new_indicators"],
            "updated_indicators": load_report["updated_indicators"],
            "published_count": published_count
        }

    except Exception as error:

        logger.exception(
            "Pipeline run %s failed.",
            run_id
        )

        try:

            update_pipeline_run(
                run_id,
                status="FAILED",
                finished_at=datetime.now(timezone.utc),
                error_message=str(error)[:5000]
            )

        except Exception:

            logger.exception(
                "Unable to save pipeline failure status."
            )

        raise


if __name__ == "__main__":

    print(
        "Pipeline runner imported successfully. "
        "A queued PipelineRun ID is required for execution."
    )
