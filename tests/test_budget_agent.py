import asyncio
from datetime import date, timedelta
from decimal import Decimal

from app.agents.budget_agent import budget_agent


def test_budget_agent_calculates_total():
    state = {
        "trip": {
            "starting_location": "Delhi",
            "destination": "Jaipur",
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=3)).isoformat(),
            "travelers": 2,
            "total_budget": "100000",
            "currency": "INR",
            "travel_style": "balanced",
            "accommodation_preference": "hotel",
            "food_preference": "mixed",
            "preferred_activities": ["culture"],
            "transportation_preference": "public transport",
        },
        "flights": [{"price": "10000"}],
        "accommodations": [{"price_per_night": "2400"}],
        "activity_plan": [{"estimated_cost": "1300"}] * 4,
    }

    result = asyncio.run(budget_agent(state))
    budget = result["budget"]

    assert Decimal(str(budget["total"])) > 0
    assert budget["within_budget"] is True
    assert budget["currency"] == "INR"
