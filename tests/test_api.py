from datetime import date, timedelta
from decimal import Decimal

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.database.connection import init_database
from app.main import app
from app.schemas.trip import AccommodationOption, FlightOption

asyncio.run(init_database())
client = TestClient(app)


@pytest.fixture(autouse=True)
def mock_travel_searches(monkeypatch):
    class MockTravelDataAdapter:
        async def search_flights(self, *_args, **_kwargs):
            return [FlightOption(
                provider="test",
                airline="Test Air",
                flight_number="TA123",
                departure_time="2026-01-01T09:00:00",
                arrival_time="2026-01-01T11:00:00",
                duration="PT2H",
                price=Decimal("10000"),
                currency="INR",
                source_type="mock",
            )]

        async def search_accommodations(self, *_args, **_kwargs):
            return [AccommodationOption(
                name="Test Hotel",
                location="Jaipur",
                rating=4.0,
                price_per_night=Decimal("5000"),
                currency="INR",
                source_type="mock",
                availability="available",
            )]

    monkeypatch.setattr(
        "app.agents.flight_agent.TravelDataAdapter",
        MockTravelDataAdapter,
    )
    monkeypatch.setattr(
        "app.agents.accommodation_agent.TravelDataAdapter",
        MockTravelDataAdapter,
    )


@pytest.fixture(autouse=True)
def mock_llm_summary(monkeypatch):
    async def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        _ = (self, system_prompt, user_prompt)
        return "Deterministic test itinerary summary."

    monkeypatch.setattr(
        "app.agents.itinerary_agent.LLMService.generate_text",
        generate_text,
    )


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_stream_endpoint():
    today = date.today()
    response = client.post("/plan-trip/stream", json={
        "starting_location": "Delhi",
        "destination": "Jaipur",
        "start_date": today.isoformat(),
        "end_date": (today + timedelta(days=2)).isoformat(),
        "travelers": 1,
        "total_budget": "50000",
        "currency": "INR",
        "travel_style": "balanced",
        "accommodation_preference": "hotel",
        "food_preference": "mixed",
        "preferred_activities": ["culture"],
        "transportation_preference": "public transport",
    })

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "node_completed" in response.text
    assert '"type": "final"' in response.text


def test_plan_trip_endpoint():
    today = date.today()
    response = client.post("/plan-trip", json={
        "starting_location": "Delhi",
        "destination": "Jaipur",
        "start_date": today.isoformat(),
        "end_date": (today + timedelta(days=3)).isoformat(),
        "travelers": 2,
        "total_budget": "100000",
        "currency": "INR",
        "travel_style": "balanced",
        "accommodation_preference": "hotel",
        "food_preference": "mixed",
        "preferred_activities": ["culture", "food"],
        "transportation_preference": "public transport",
    })

    assert response.status_code == 200
    body = response.json()
    assert body["trip_id"]
    assert len(body["flights"]) >= 1
    assert len(body["accommodations"]) >= 1
    assert Decimal(str(body["budget"]["total"])) > 0
