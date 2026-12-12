import logging
from datetime import timedelta
from decimal import Decimal

from app.schemas.trip import ActivityOption, TripPreferences

logger = logging.getLogger(__name__)


async def activity_agent(state: dict) -> dict:
    """Creates a deterministic day-wise activity list with clearly estimated costs."""
    try:
        trip = TripPreferences.model_validate(state["trip"])
        nights = max(1, (trip.end_date - trip.start_date).days)
        days = nights + 1
        interests = trip.preferred_activities or ["sightseeing", "culture", "local food"]
        plan: list[ActivityOption] = []

        for day_index in range(days):
            interest = interests[day_index % len(interests)]
            estimated = Decimal("350") if trip.travel_style.value == "budget" else Decimal("650")
            plan.append(ActivityOption(
                day=day_index + 1,
                name=f"Explore {trip.destination}: {interest.title()}",
                category=interest,
                estimated_cost=estimated * trip.travelers,
                currency=trip.currency,
                source_type="estimated",
                notes="Estimated local activity; verify opening hours and live ticket prices.",
            ))

        return {
            "activity_plan": [item.model_dump(mode="json") for item in plan],
            "agent_status": [{"agent": "activity", "status": "completed", "message": f"Created {days}-day activity plan"}],
        }
    except Exception as exc:
        logger.exception("Activity agent failed")
        return {
            "activity_plan": [],
            "agent_status": [{"agent": "activity", "status": "failed", "message": str(exc)}],
        }
