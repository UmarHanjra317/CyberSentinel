
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Index
)

from sqlalchemy.orm import relationship

from database.connection import Base


# ==========================================================
# 1. PULSE MODEL
# ==========================================================

class Pulse(Base):
    __tablename__ = "pulses"

    id = Column(Integer, primary_key=True)

    otx_id = Column(
        String(100),
        unique=True,
        nullable=False
    )

    name = Column(String(500), nullable=False)
    description = Column(Text)
    author_name = Column(String(255))
    created_at = Column(DateTime(timezone=True))
    modified_at = Column(DateTime(timezone=True))
    tags = Column(Text)
    adversary = Column(String(255))

    inserted_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    pulse_indicators = relationship(
        "PulseIndicator",
        back_populates="pulse",
        cascade="all, delete-orphan"
    )


# ==========================================================
# 2. INDICATOR MODEL
# ==========================================================

class Indicator(Base):
    __tablename__ = "indicators"

    id = Column(Integer, primary_key=True)

    indicator_value = Column(
        String(2048),
        unique=True,
        nullable=False
    )

    indicator_type = Column(String(30), nullable=False)
    severity = Column(String(20), nullable=False)
    confidence = Column(String(20))

    first_seen = Column(DateTime(timezone=True))
    last_seen = Column(DateTime(timezone=True))
    age_days = Column(Integer)

    inserted_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    pulse_indicators = relationship(
        "PulseIndicator",
        back_populates="indicator",
        cascade="all, delete-orphan"
    )


# ==========================================================
# 3. PULSE-INDICATOR RELATIONSHIP MODEL
# ==========================================================

class PulseIndicator(Base):
    __tablename__ = "pulse_indicators"

    id = Column(Integer, primary_key=True)

    pulse_id = Column(
        Integer,
        ForeignKey("pulses.id", ondelete="CASCADE"),
        nullable=False
    )

    indicator_id = Column(
        Integer,
        ForeignKey("indicators.id", ondelete="CASCADE"),
        nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "pulse_id",
            "indicator_id",
            name="uq_pulse_indicator"
        ),

        Index(
            "idx_pulse_indicator",
            "pulse_id",
            "indicator_id"
        )
    )

    pulse = relationship(
        "Pulse",
        back_populates="pulse_indicators"
    )

    indicator = relationship(
        "Indicator",
        back_populates="pulse_indicators"
    )


# ==========================================================
# 4. WORKER STATISTICS MODEL
# ==========================================================

class WorkerStat(Base):
    __tablename__ = "worker_stats"

    id = Column(Integer, primary_key=True)

    worker_id = Column(
        String(100),
        unique=True,
        nullable=False
    )

    total_processed = Column(
        Integer,
        default=0,
        nullable=False
    )

    successful = Column(
        Integer,
        default=0,
        nullable=False
    )

    failed = Column(
        Integer,
        default=0,
        nullable=False
    )

    total_processing_ms = Column(
        Integer,
        default=0,
        nullable=False
    )

    last_processed_at = Column(
        DateTime(timezone=True)
    )

    heartbeat_at = Column(
        DateTime(timezone=True),
        nullable=True
    )


# ==========================================================
# 5. PIPELINE EXECUTION MODEL
# ==========================================================

class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    id = Column(Integer, primary_key=True)

    trigger_type = Column(
        String(20),
        nullable=False
    )

    status = Column(
        String(20),
        nullable=False,
        default="QUEUED"
    )

    started_at = Column(DateTime(timezone=True))
    finished_at = Column(DateTime(timezone=True))

    pulses_fetched = Column(
        Integer,
        default=0,
        nullable=False
    )

    extracted = Column(
        Integer,
        default=0,
        nullable=False
    )

    valid = Column(
        Integer,
        default=0,
        nullable=False
    )

    invalid = Column(
        Integer,
        default=0,
        nullable=False
    )

    duplicates_removed = Column(
        Integer,
        default=0,
        nullable=False
    )

    new_indicators = Column(
        Integer,
        default=0,
        nullable=False
    )

    updated_indicators = Column(
        Integer,
        default=0,
        nullable=False
    )

    published_count = Column(
        Integer,
        default=0,
        nullable=False
    )

    error_message = Column(Text)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )


# ==========================================================
# 6. MESSAGE EVENT TRACKING MODEL
# ==========================================================

class MessageEvent(Base):
    __tablename__ = "message_events"

    id = Column(Integer, primary_key=True)

    message_id = Column(
        String(100),
        nullable=False
    )

    pipeline_run_id = Column(
        Integer,
        ForeignKey(
            "pipeline_runs.id",
            ondelete="SET NULL"
        )
    )

    indicator_id = Column(
        Integer,
        ForeignKey(
            "indicators.id",
            ondelete="SET NULL"
        )
    )

    worker_id = Column(String(100))

    event_type = Column(
        String(30),
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    details = Column(Text)

    __table_args__ = (
        Index(
            "idx_message_event_message",
            "message_id"
        ),

        Index(
            "idx_message_event_created",
            "created_at"
        ),

        Index(
            "idx_message_event_type",
            "event_type"
        )
    )
