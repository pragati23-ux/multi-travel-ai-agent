import operator
from typing import Annotated, Any, TypedDict


class TravelPlannerState(TypedDict, total=False):
    trip: dict[str, Any]
    flights: list[dict[str, Any]]
    accommodations: list[dict[str, Any]]
    activity_plan: list[dict[str, Any]]
    budget: dict[str, Any]
    summary: str
    assumptions: list[str]
    agent_status: Annotated[list[dict[str, Any]], operator.add]
