import logging
from decimal import Decimal

from app.schemas.trip import BudgetBreakdown, TripPreferences

logger = logging.getLogger(__name__)


async def budget_agent(state: dict) -> dict:
    """Uses deterministic Decimal arithmetic to validate and optimize the trip budget."""
    try:
        trip = TripPreferences.model_validate(state["trip"])
        flights = state.get("flights", [])
        accommodations = state.get("accommodations", [])
        activities = state.get("activity_plan", [])

        flights_total = Decimal(str(flights[0]["price"])) if flights else Decimal("0")

        nights = max(1, (trip.end_date - trip.start_date).days)
        hotel_rate = Decimal(str(accommodations[0]["price_per_night"])) if accommodations else Decimal("0")
        accommodation_total = hotel_rate * nights

        activities_total = sum(
            (Decimal(str(item["estimated_cost"])) for item in activities),
            Decimal("0"),
        )

        days = max(1, (trip.end_date - trip.start_date).days + 1)
        food_per_person_per_day = Decimal("900")
        food_total = food_per_person_per_day * trip.travelers * days

        local_transport = Decimal("500") * trip.travelers * days
        subtotal = flights_total + accommodation_total + food_total + activities_total + local_transport
        taxes_and_buffer = subtotal * Decimal("0.08")
        total = subtotal + taxes_and_buffer

        remaining = trip.total_budget - total
        within_budget = remaining >= 0
        recommendations: list[str] = []

        if not flights:
            recommendations.append(
                "No flight offer was returned; flight costs are excluded from this budget estimate."
            )
        if not accommodations:
            recommendations.append(
                "No accommodation offer was returned; accommodation costs are excluded from this budget estimate."
            )
        if not within_budget:
            recommendations.append("Choose the lowest-priced flight and accommodation option shown in the recommendations.")
            recommendations.append("Reduce paid activities or replace premium meals with local budget options.")
            recommendations.append("Shorten the trip by one day only if it fits the travel dates and cancellations.")

        breakdown = BudgetBreakdown(
            flights=flights_total,
            accommodation=accommodation_total,
            food=food_total,
            activities=activities_total,
            local_transport=local_transport,
            taxes_and_buffer=taxes_and_buffer,
            total=total,
            currency=trip.currency,
            within_budget=within_budget,
            remaining_budget=remaining,
            recommendations=recommendations,
        )

        return {
            "budget": breakdown.model_dump(mode="json"),
            "agent_status": [{"agent": "budget", "status": "completed", "message": "Budget validated against the requested total"}],
        }
    except Exception as exc:
        logger.exception("Budget agent failed")
        return {
            "budget": {},
            "agent_status": [{"agent": "budget", "status": "failed", "message": str(exc)}],
        }
