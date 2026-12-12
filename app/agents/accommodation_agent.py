import logging

from app.schemas.trip import TripPreferences
from app.services.travel_adapters import TravelDataAdapter

logger = logging.getLogger(__name__)


async def accommodation_agent(state: dict) -> dict:
    """Searches accommodations and ranks options for the traveler profile."""
    try:
        trip = TripPreferences.model_validate(state["trip"])
        adapter = TravelDataAdapter()
        accommodations = await adapter.search_accommodations(
            trip.destination,
            trip.start_date,
            trip.end_date,
            trip.travelers,
            trip.accommodation_preference,
            trip.currency,
        )
        accommodations.sort(
            key=lambda item: (
                -(item.rating if item.rating is not None else -1),
                item.price_per_night,
            )
        )

        return {
            "accommodations": [hotel.model_dump(mode="json") for hotel in accommodations],
            "agent_status": [{
                "agent": "accommodation",
                "status": "completed",
                "message": (
                    f"Found {len(accommodations)} accommodation options"
                    if accommodations
                    else "Hotel search completed; the provider returned no available offers for these dates."
                ),
            }],
        }
    except Exception as exc:
        logger.exception("Accommodation agent failed")
        return {
            "accommodations": [],
            "agent_status": [{"agent": "accommodation", "status": "failed", "message": str(exc)}],
        }
