from datetime import timedelta

from app.schemas.trip import ActivityOption, DayItinerary, TripPreferences
from app.services.llm_service import LLMService


async def itinerary_agent(state: dict) -> dict:
    trip = TripPreferences.model_validate(state["trip"])
    days: list[dict] = []

    activities = state.get("activity_plan", [])
    for activity in activities:
        day_number = int(activity["day"])
        day_date = trip.start_date + timedelta(days=day_number - 1)
        matching = [activity] if activity["day"] == day_number else []
        activity_model = ActivityOption.model_validate(activity)
        days.append(DayItinerary(
            day=day_number,
            date=day_date,
            title=f"Day {day_number} in {trip.destination}",
            activities=[activity_model],
            meals=[f"{trip.food_preference.title()} breakfast", f"Local {trip.food_preference.lower()} dinner"],
            local_transport=trip.transportation_preference,
        ).model_dump(mode="json"))

    # Replace placeholder ActivityOption objects with validated serialized values.
    for day, activity in zip(days, activities):
        day["activities"] = [activity]

    assumptions = [
        "Mock or estimated travel data is used unless real API credentials are configured.",
        "Opening hours, taxes, booking availability and visa requirements must be verified before booking.",
        "Budget calculations use a reserve buffer and deterministic Python Decimal arithmetic.",
    ]
    statuses = state.get("agent_status", [])
    for agent_name, label, results in (
        ("flight", "Flight", state.get("flights", [])),
        ("accommodation", "Accommodation", state.get("accommodations", [])),
    ):
        agent_status = next(
            (
                status for status in reversed(statuses)
                if status.get("agent") == agent_name
            ),
            None,
        )
        if agent_status and agent_status.get("status") == "failed":
            assumptions.append(
                f"{label} search failed: {agent_status.get('message', 'Provider unavailable')}. "
                "No live results were used."
            )
        if not results:
            assumptions.append(
                f"No {label.lower()} offers are included; related costs may be excluded from the budget estimate."
            )

    llm = LLMService()
    prompt = f"Trip from {trip.starting_location} to {trip.destination}, {len(days)} days, budget {trip.total_budget} {trip.currency}."
    summary = await llm.generate_text(
        "Write a concise 3-sentence travel itinerary summary. Do not add unverified live prices.",
        prompt,
    )

    return {
        "activity_plan": days,
        "summary": summary,
        "assumptions": assumptions,
        "agent_status": [{"agent": "itinerary", "status": "completed", "message": "Generated the final day-wise itinerary"}],
    }
