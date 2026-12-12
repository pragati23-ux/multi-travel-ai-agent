import logging

from app.schemas.trip import TripPreferences

logger = logging.getLogger(__name__)


def orchestrate_request(preferences: TripPreferences) -> dict:
    """Converts validated user preferences into the initial LangGraph state."""
    return {
        "trip": preferences.model_dump(mode="json"),
        "assumptions": [],
        "agent_status": [{"agent": "orchestrator", "status": "completed", "message": "Validated request and initialized the workflow"}],
    }
