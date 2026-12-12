import asyncio
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.agents.flight_agent import flight_agent
from app.database.connection import init_database
from app.main import app
from app.services.travel_adapters import TravelProviderError

asyncio.run(init_database())
client = TestClient(app)


@pytest.fixture(autouse=True)
def mock_llm_summary(monkeypatch):
    async def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        _ = (self, system_prompt, user_prompt)
        return "Deterministic test itinerary summary."

    monkeypatch.setattr(
        "app.agents.itinerary_agent.LLMService.generate_text",
        generate_text,
    )


def trip_payload() -> dict:
    start_date = date.today()
    return {
        "starting_location": "Delhi",
        "destination": "Jaipur",
        "start_date": start_date.isoformat(),
        "end_date": (start_date + timedelta(days=2)).isoformat(),
        "travelers": 1,
        "total_budget": "50000",
        "currency": "INR",
    }


@pytest.mark.asyncio
async def test_flight_agent_marks_provider_errors_as_failed(monkeypatch):
    class FailingAdapter:
        async def search_flights(self, *_args, **_kwargs):
            _ = (_args, _kwargs)
            raise TravelProviderError("Amadeus flight search failed (HTTP 503).")

    monkeypatch.setattr("app.agents.flight_agent.TravelDataAdapter", FailingAdapter)
    state = {
        "trip": {
            **trip_payload(),
            "travel_style": "balanced",
        },
    }

    result = await flight_agent(state)

    assert result["flights"] == []
    assert result["agent_status"] == [{
        "agent": "flight",
        "status": "failed",
        "message": "Amadeus flight search failed (HTTP 503).",
    }]


def test_stream_does_not_emit_completed_for_failed_flight_node(monkeypatch):
    class FailingAdapter:
        async def search_flights(self, *_args, **_kwargs):
            _ = (_args, _kwargs)
            raise TravelProviderError("Amadeus authentication failed (HTTP 401).")

    monkeypatch.setattr("app.agents.flight_agent.TravelDataAdapter", FailingAdapter)
    response = client.post("/plan-trip/stream", json=trip_payload())

    assert response.status_code == 200
    events = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    flight_terminal_events = [
        event for event in events
        if event.get("node") == "flight"
        and event.get("type") in {"node_completed", "node_failed"}
    ]

    assert len(flight_terminal_events) == 1
    assert flight_terminal_events[0]["type"] == "node_failed"
    assert flight_terminal_events[0]["status"] == "failed"
    final = next(event["response"] for event in events if event["type"] == "final")
    flight_status = next(
        status for status in final["agent_status"] if status["agent"] == "flight"
    )
    assert flight_status["status"] == "failed"
