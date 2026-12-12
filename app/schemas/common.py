from typing import Any

from pydantic import BaseModel, Field


class APIError(BaseModel):
    detail: str
    code: str = "internal_error"


class HealthResponse(BaseModel):
    status: str
    environment: str
    database: str


class TripPlanRequest(BaseModel):
    request_id: str | None = None
