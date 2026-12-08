"""Schemas of background indexing jobs (Milestone 07)."""

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.chunk import IndexResponse


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class JobError(BaseModel):
    """Why a job failed, with the HTTP status the synchronous endpoint would have returned."""

    status_code: int = Field(..., description="HTTP status POST /documents/index would have returned")
    detail: str = Field(..., description="Error message")


class IndexJobResponse(BaseModel):
    """State of one background indexing job."""

    job_id: str = Field(..., description="Job identifier")
    filename: str = Field(..., description="Uploaded filename")
    status: JobStatus = Field(..., description="queued, running, succeeded or failed")
    stage: Optional[str] = Field(
        default=None,
        description="Current step while running (parsing, chunking, embedding, storing); 'done' when finished",
    )
    queue_position: Optional[int] = Field(
        default=None, description="Jobs ahead of this one while queued (0 = next), otherwise null"
    )
    created_at: datetime = Field(..., description="When the job was queued (UTC)")
    started_at: Optional[datetime] = Field(default=None, description="When a worker started it (UTC)")
    finished_at: Optional[datetime] = Field(default=None, description="When it succeeded or failed (UTC)")
    result: Optional[IndexResponse] = Field(default=None, description="Indexing result when succeeded")
    error: Optional[JobError] = Field(default=None, description="Failure details when failed")


class IndexJobListResponse(BaseModel):
    """Recent background indexing jobs, newest first."""

    jobs: List[IndexJobResponse] = Field(default_factory=list, description="Jobs, newest first")
    pending: int = Field(..., ge=0, description="Jobs queued or running")
