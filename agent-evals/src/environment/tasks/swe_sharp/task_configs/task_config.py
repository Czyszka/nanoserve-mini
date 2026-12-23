"""Schemas for the multi-repo SWE-Sharp-Bench suite."""

from pydantic import BaseModel


class SweSharpTaskConfig(BaseModel):
    """Pinned identity of one SWE-Sharp-Bench instance."""

    task_id: str
    instance_id: str
    repo: str
    slug: str
    base_commit: str
    sdk: str


class SweSharpCalibration(BaseModel):
    """Per-task scoring parameters."""

    task_id: str
    max_score: float = 1.0
