"""Schemas for the serilog SWE-Sharp-Bench suite."""

from pydantic import BaseModel


class SerilogTaskConfig(BaseModel):
    """Pinned identity of one SWE-Sharp-Bench instance."""

    task_id: str
    instance_id: str
    base_commit: str
    sdk: str


class SerilogCalibration(BaseModel):
    """Per-task scoring parameters."""

    task_id: str
    max_score: float = 1.0
