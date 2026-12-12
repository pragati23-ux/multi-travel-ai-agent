import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import orchestrate_request
from app.config import get_settings
from app.database.connection import get_db
from app.database.models import SavedItinerary
from app.graph.workflow import travel_planner_workflow
from app.schemas.common import HealthResponse
from app.schemas.trip import ItineraryResponse, TripPreferences

router = APIRouter()
WORKFLOW_NODES = {"flight", "accommodation", "activity", "budget", "itinerary"}


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    database_label = "postgresql" if settings.database_url.startswith("postgresql") else "sqlite-development"
    return HealthResponse(status="healthy", environment=settings.app_env, database=database_label)


@router.post("/plan-trip", response_model=ItineraryResponse)
async def plan_trip(preferences: TripPreferences, db: AsyncSession = Depends(get_db)) -> ItineraryResponse:
    initial_state = orchestrate_request(preferences)
    final_state = await travel_planner_workflow.ainvoke(initial_state)

    trip_id = str(uuid.uuid4())
    response = ItineraryResponse(
        trip_id=trip_id,
        preferences=preferences,
        flights=final_state.get("flights", []),
        accommodations=final_state.get("accommodations", []),
        activity_plan=final_state.get("activity_plan", []),
        budget=final_state.get("budget", {}),
        summary=final_state.get("summary", "Itinerary generated using available planning data."),
        assumptions=final_state.get("assumptions", []),
        agent_status=final_state.get("agent_status", []),
    )

    saved = SavedItinerary(
        id=trip_id,
        starting_location=preferences.starting_location,
        destination=preferences.destination,
        total_budget=str(preferences.total_budget),
        currency=preferences.currency,
        response_json=response.model_dump(mode="json"),
    )
    db.add(saved)
    await db.commit()
    return response


@router.post("/plan-trip/stream")
async def plan_trip_stream(preferences: TripPreferences, db: AsyncSession = Depends(get_db)):
    initial_state = orchestrate_request(preferences)

    async def event_stream():
        final_state = dict(initial_state)
        async for event in travel_planner_workflow.astream_events(initial_state, version="v2"):
            node_name = event.get("metadata", {}).get("langgraph_node")
            if node_name not in WORKFLOW_NODES:
                continue

            if event["event"] == "on_chain_start":
                yield f"data: {json.dumps({'type': 'node_running', 'node': node_name})}\n\n"
            elif event["event"] == "on_chain_end":
                node_output = event.get("data", {}).get("output", {})
                if isinstance(node_output, dict):
                    for key, value in node_output.items():
                        if key == "agent_status" and isinstance(value, list):
                            final_state.setdefault("agent_status", []).extend(value)
                        else:
                            final_state[key] = value

                    status = next(
                        (
                            item for item in node_output.get("agent_status", [])
                            if item.get("agent") == node_name
                        ),
                        {"status": "completed", "message": ""},
                    )
                    event_type = (
                        "node_failed" if status.get("status") == "failed" else "node_completed"
                    )
                    yield f"data: {json.dumps({
                        'type': event_type,
                        'node': node_name,
                        'status': status.get('status', 'completed'),
                        'output': node_output,
                    })}\n\n"
            elif event["event"] == "on_chain_error":
                yield f"data: {json.dumps({
                    'type': 'node_failed',
                    'node': node_name,
                    'status': 'failed',
                    'output': {},
                })}\n\n"

        trip_id = str(uuid.uuid4())
        response = ItineraryResponse(
            trip_id=trip_id,
            preferences=preferences,
            flights=final_state.get("flights", []),
            accommodations=final_state.get("accommodations", []),
            activity_plan=final_state.get("activity_plan", []),
            budget=final_state.get("budget", {}),
            summary=final_state.get("summary", "Itinerary generated using available planning data."),
            assumptions=final_state.get("assumptions", []),
            agent_status=final_state.get("agent_status", []),
        )

        saved = SavedItinerary(
            id=trip_id,
            starting_location=preferences.starting_location,
            destination=preferences.destination,
            total_budget=str(preferences.total_budget),
            currency=preferences.currency,
            response_json=response.model_dump(mode="json"),
        )
        db.add(saved)
        await db.commit()
        yield f"data: {json.dumps({'type': 'final', 'response': response.model_dump(mode='json')})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/itineraries", response_model=list[dict])
async def list_itineraries(db: AsyncSession = Depends(get_db)) -> list[dict]:
    result = await db.execute(select(SavedItinerary).order_by(SavedItinerary.created_at.desc()).limit(50))
    rows = result.scalars().all()
    return [{
        "id": row.id,
        "starting_location": row.starting_location,
        "destination": row.destination,
        "total_budget": row.total_budget,
        "currency": row.currency,
        "created_at": row.created_at.isoformat(),
    } for row in rows]


@router.get("/itineraries/{trip_id}", response_model=dict)
async def get_itinerary(trip_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    result = await db.execute(select(SavedItinerary).where(SavedItinerary.id == trip_id))
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Itinerary not found")
    return row.response_json
