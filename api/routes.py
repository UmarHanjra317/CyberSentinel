
from datetime import datetime, timezone, timedelta

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query
)

from sqlalchemy import func
from sqlalchemy.orm import Session

from database.connection import get_db

from database.models import (
    Pulse,
    Indicator,
    WorkerStat,
    PipelineRun,
    MessageEvent
)

from api.schemas import (
    IndicatorResponse,
    PulseResponse,
    WorkerResponse,
    StatisticsResponse
)


router = APIRouter()


# ==========================================================
# 1. INDICATOR ENDPOINTS
# ==========================================================

@router.get("/indicators", response_model=list[IndicatorResponse])
def get_indicators(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    return (
        db.query(Indicator)
        .order_by(Indicator.id)
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/indicators/{indicator_id}", response_model=IndicatorResponse)
def get_indicator(
    indicator_id: int,
    db: Session = Depends(get_db)
):
    indicator = db.query(Indicator).filter(
        Indicator.id == indicator_id
    ).first()

    if indicator is None:
        raise HTTPException(
            status_code=404,
            detail="Indicator not found"
        )

    return indicator


# ==========================================================
# 2. PULSE ENDPOINT
# ==========================================================

@router.get("/pulses", response_model=list[PulseResponse])
def get_pulses(
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    return (
        db.query(Pulse)
        .order_by(Pulse.id)
        .limit(limit)
        .all()
    )


# ==========================================================
# 3. WORKER ENDPOINT
# ==========================================================

@router.get("/workers", response_model=list[WorkerResponse])
def get_workers(db: Session = Depends(get_db)):
    return (
        db.query(WorkerStat)
        .order_by(WorkerStat.worker_id)
        .all()
    )


# ==========================================================
# 4. STATISTICS ENDPOINT
# ==========================================================

@router.get("/statistics")
def get_statistics(db: Session = Depends(get_db)):

    total_indicators = (
        db.query(func.count(Indicator.id)).scalar() or 0
    )

    total_pulses = (
        db.query(func.count(Pulse.id)).scalar() or 0
    )

    active_since = (
        datetime.now(timezone.utc) - timedelta(seconds=30)
    )

    total_workers = (
        db.query(func.count(WorkerStat.id))
        .filter(WorkerStat.heartbeat_at >= active_since)
        .scalar() or 0
    )

    total_processed = (
        db.query(
            func.coalesce(func.sum(WorkerStat.total_processed), 0)
        ).scalar()
    )

    successful = (
        db.query(
            func.coalesce(func.sum(WorkerStat.successful), 0)
        ).scalar()
    )

    failed = (
        db.query(
            func.coalesce(func.sum(WorkerStat.failed), 0)
        ).scalar()
    )

    severity_rows = (
        db.query(Indicator.severity, func.count(Indicator.id))
        .group_by(Indicator.severity)
        .all()
    )

    type_rows = (
        db.query(Indicator.indicator_type, func.count(Indicator.id))
        .group_by(Indicator.indicator_type)
        .all()
    )

    return {
        "total_indicators": total_indicators,
        "total_pulses": total_pulses,
        "total_workers": total_workers,
        "total_processed": total_processed,
        "successful": successful,
        "failed": failed,
        "severity_distribution": {
            severity: count
            for severity, count in severity_rows
        },
        "indicator_type_distribution": {
            indicator_type: count
            for indicator_type, count in type_rows
        }
    }


# ==========================================================
# 5. MANUAL PIPELINE REFRESH
# ==========================================================

@router.post("/pipeline/refresh", status_code=202)
def request_pipeline_refresh(
    db: Session = Depends(get_db)
):

    active_run = (
        db.query(PipelineRun)
        .filter(
            PipelineRun.status.in_(["QUEUED", "RUNNING"])
        )
        .order_by(PipelineRun.created_at.desc())
        .first()
    )

    if active_run is not None:

        raise HTTPException(
            status_code=409,
            detail={
                "message": "A pipeline run is already active.",
                "run_id": active_run.id,
                "status": active_run.status
            }
        )

    new_run = PipelineRun(
        trigger_type="MANUAL",
        status="QUEUED",
        created_at=datetime.now(timezone.utc)
    )

    db.add(new_run)
    db.commit()
    db.refresh(new_run)

    return {
        "message": "Manual pipeline request queued successfully.",
        "run_id": new_run.id,
        "trigger_type": new_run.trigger_type,
        "status": new_run.status,
        "created_at": new_run.created_at
    }


# ==========================================================
# 6. LATEST PIPELINE STATUS
# ==========================================================

@router.get("/pipeline/status")
def get_pipeline_status(
    db: Session = Depends(get_db)
):

    latest_run = (
        db.query(PipelineRun)
        .order_by(PipelineRun.created_at.desc())
        .first()
    )

    if latest_run is None:
        return {
            "message": "No pipeline runs found.",
            "status": "NOT_STARTED"
        }

    return {
        "run_id": latest_run.id,
        "trigger_type": latest_run.trigger_type,
        "status": latest_run.status,
        "created_at": latest_run.created_at,
        "started_at": latest_run.started_at,
        "finished_at": latest_run.finished_at,
        "pulses_fetched": latest_run.pulses_fetched,
        "extracted": latest_run.extracted,
        "valid": latest_run.valid,
        "invalid": latest_run.invalid,
        "duplicates_removed": latest_run.duplicates_removed,
        "new_indicators": latest_run.new_indicators,
        "updated_indicators": latest_run.updated_indicators,
        "published_count": latest_run.published_count,
        "error_message": latest_run.error_message
    }


# ==========================================================
# 7. PIPELINE EXECUTION HISTORY
# ==========================================================

@router.get("/pipeline/runs")
def get_pipeline_runs(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):

    runs = (
        db.query(PipelineRun)
        .order_by(PipelineRun.created_at.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "run_id": run.id,
            "trigger_type": run.trigger_type,
            "status": run.status,
            "created_at": run.created_at,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "pulses_fetched": run.pulses_fetched,
            "extracted": run.extracted,
            "valid": run.valid,
            "invalid": run.invalid,
            "duplicates_removed": run.duplicates_removed,
            "new_indicators": run.new_indicators,
            "updated_indicators": run.updated_indicators,
            "published_count": run.published_count,
            "error_message": run.error_message
        }
        for run in runs
    ]


# ==========================================================
# 8. RABBITMQ MESSAGE EVENT HISTORY
# ==========================================================

@router.get("/message-events")
def get_message_events(
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db)
):

    events = (
        db.query(MessageEvent)
        .order_by(MessageEvent.created_at.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "id": event.id,
            "message_id": event.message_id,
            "pipeline_run_id": event.pipeline_run_id,
            "indicator_id": event.indicator_id,
            "worker_id": event.worker_id,
            "event_type": event.event_type,
            "created_at": event.created_at,
            "details": event.details
        }
        for event in events
    ]

