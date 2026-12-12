import logging

from app.schemas.trip import TripPreferences
from app.services.travel_adapters import TravelDataAdapter

logger = logging.getLogger(__name__)


async def flight_agent(state: dict) -> dict:
    """Searches flights and returns a ranked, source-labeled result list."""
    try:
        trip = TripPreferences.model_validate(state["trip"])
        adapter = TravelDataAdapter()
        flights = await adapter.search_flights(
            trip.starting_location,
            trip.destination,
            trip.start_date,
            trip.end_date,
            trip.travelers,
            trip.currency,
        )
        sorted_flights = sorted(flights, key=lambda item: item.price)

        return {
            "flights": [flight.model_dump(mode="json") for flight in sorted_flights],
            "agent_status": [{
                "agent": "flight",
                "status": "completed",
                "message": (
                    f"Found {len(sorted_flights)} flight options"
                    if sorted_flights
                    else "Flight search completed; the provider returned no offers for these dates."
                ),
            }],
        }
    except Exception as exc:
        logger.exception("Flight agent failed")
        return {
            "flights": [],
            "agent_status": [{"agent": "flight", "status": "failed", "message": str(exc)}],
        }
