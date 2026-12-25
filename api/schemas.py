
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class IndicatorResponse(BaseModel):
    id: int
    indicator_value: str
    indicator_type: str
    severity: str
    confidence: Optional[str] = None
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None
    age_days: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class PulseResponse(BaseModel):
    id: int
    otx_id: str
    name: str
    description: Optional[str] = None
    author_name: Optional[str] = None
    created_at: Optional[datetime] = None
    modified_at: Optional[datetime] = None
    tags: Optional[str] = None
    adversary: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class WorkerResponse(BaseModel):
    worker_id: str
    total_processed: int
    successful: int
    failed: int
    total_processing_ms: int
    last_processed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class StatisticsResponse(BaseModel):
    total_indicators: int
    total_pulses: int
    total_workers: int
    total_processed: int
    successful: int
    failed: int
    severity_distribution: dict
    indicator_type_distribution: dict
