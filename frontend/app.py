import json
from pathlib import Path

import httpx
import streamlit as st

from frontend.components import (
    format_amount,
    load_css,
    render_agent_workflow,
    render_budget,
    render_flights,
    render_hero,
    render_hotels,
    render_itinerary,
    render_map,
    render_navigation,
    render_planner_form,
)

API_URL = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="Myra AI Travel Planner",
    page_icon=":material/flight_takeoff:",
    layout="wide",
)

load_css(str(Path(__file__).with_name("theme.css")))

if "result" not in st.session_state:
    st.session_state.result = None
if "statuses" not in st.session_state:
    st.session_state.statuses = {}
if "status_messages" not in st.session_state:
    st.session_state.status_messages = {}

saved_trips_requested = render_navigation()
render_hero()

if saved_trips_requested:
    try:
        saved_response = httpx.get(f"{API_URL}/itineraries", timeout=10)
        saved_response.raise_for_status()
        saved_trips = saved_response.json()
        if saved_trips:
            with st.expander("Saved trips", expanded=True):
                for trip in saved_trips:
                    st.markdown(
                        f"**{trip['starting_location']} to {trip['destination']}**\n"
                        f"{trip['currency']} {trip['total_budget']} - {trip['created_at']}"
                    )
        else:
            st.info("No saved itineraries yet.")
    except httpx.HTTPError as exc:
        st.error(f"Could not load saved itineraries: {exc}")

st.space("medium")
payload = render_planner_form()

if payload:
    st.session_state.statuses = {
        "orchestrator": "completed",
        "flight": "pending",
        "accommodation": "pending",
        "activity": "pending",
        "budget": "pending",
        "itinerary": "pending",
    }
    st.session_state.status_messages = {
        "orchestrator": "Validated request and initialized the workflow",
        "flight": "Waiting for the flight search node",
        "accommodation": "Waiting for the accommodation search node",
        "activity": "Waiting for the activity planning node",
        "budget": "Waiting for provider results",
        "itinerary": "Waiting for budget validation",
    }

    workflow_placeholder = st.empty()
    with workflow_placeholder.container():
        render_agent_workflow(st.session_state.statuses, st.session_state.status_messages)
        st.progress(0.12, text="Starting LangGraph workflow")

    result = None
    try:
        with httpx.stream("POST", f"{API_URL}/plan-trip/stream", json=payload, timeout=60) as response:
            if response.status_code == 404:
                raise httpx.HTTPStatusError("Streaming endpoint unavailable", request=response.request, response=response)
            response.raise_for_status()

            progress = 0.12
            for line in response.iter_lines():
                if not line or not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])

                if event["type"] == "node_running":
                    node = event["node"]
                    if node in st.session_state.statuses:
                        st.session_state.statuses[node] = "running"
                        st.session_state.status_messages[node] = {
                            "flight": "Searching flights with the configured provider",
                            "accommodation": "Searching stays with the configured provider",
                            "activity": "Building destination activities",
                            "budget": "Validating the available prices",
                            "itinerary": "Generating the day-wise itinerary",
                        }.get(node, "Workflow node is running")

                elif event["type"] == "node_completed":
                    node = event["node"]
                    if node in st.session_state.statuses:
                        st.session_state.statuses[node] = event.get("status", "completed")
                    output = event.get("output", {})
                    for status in output.get("agent_status", []):
                        agent = status.get("agent")
                        if agent:
                            st.session_state.statuses[agent] = status.get("status", "completed")
                            st.session_state.status_messages[agent] = status.get("message", "")
                    progress = min(progress + 0.17, 0.97)

                elif event["type"] == "node_failed":
                    node = event["node"]
                    if node in st.session_state.statuses:
                        st.session_state.statuses[node] = "failed"
                    output = event.get("output", {})
                    for status in output.get("agent_status", []):
                        agent = status.get("agent")
                        if agent:
                            st.session_state.statuses[agent] = "failed"
                            st.session_state.status_messages[agent] = status.get(
                                "message", "The workflow node failed."
                            )
                    progress = min(progress + 0.17, 0.97)

                elif event["type"] == "final":
                    result = event["response"]
                    progress = 1.0

                with workflow_placeholder.container():
                    render_agent_workflow(st.session_state.statuses, st.session_state.status_messages)
                    progress_text = "Planning complete" if progress == 1.0 else "Agents are completing the travel plan"
                    st.progress(progress, text=progress_text)

        if result:
            for status in result.get("agent_status", []):
                agent = status.get("agent")
                if agent:
                    st.session_state.statuses[agent] = status.get("status", "completed")
                    st.session_state.status_messages[agent] = status.get("message", "")

    except httpx.HTTPError:
        try:
            fallback = httpx.post(f"{API_URL}/plan-trip", json=payload, timeout=60)
            fallback.raise_for_status()
            result = fallback.json()
        except httpx.HTTPError as exc:
            st.error(f"The travel planning service is unavailable: {exc}")
            st.stop()

    if result:
        st.session_state.result = result
        st.session_state.statuses.setdefault("orchestrator", "completed")
        st.session_state.statuses.setdefault("itinerary", "completed")

        with workflow_placeholder.container():
            render_agent_workflow(st.session_state.statuses, st.session_state.status_messages)
            st.success("Itinerary ready")

result = st.session_state.result

if result:
    st.space("medium")
    budget_data = result["budget"]

    st.subheader(result["preferences"]["destination"])
    st.caption(result["summary"])

    metric_grid = st.columns(2)
    with metric_grid[0]:
        st.metric(
            "Estimated spend",
            f"{budget_data['currency']} {format_amount(budget_data['total'])}",
            border=True,
        )
    with metric_grid[1]:
        budget_status = "Within Budget" if budget_data["within_budget"] else "Over Budget"
        st.metric("Budget status", budget_status, border=True)

    tabs = st.tabs(["Overview", "Flights", "Stays", "Itinerary", "Budget", "Map"])

    with tabs[0]:
        st.subheader("Trip summary")
        st.write(result["summary"])
        if result["assumptions"]:
            st.caption("Planning assumptions")
            for assumption in result["assumptions"]:
                st.markdown("- " + assumption)
        st.download_button(
            "Download itinerary JSON",
            data=json.dumps(result, indent=2),
            file_name=f"{result['preferences']['destination']}-itinerary.json",
            mime="application/json",
            icon=":material/download:",
            width="content",
        )

    with tabs[1]:
        render_flights(result["flights"])

    with tabs[2]:
        render_hotels(result["accommodations"])

    with tabs[3]:
        render_itinerary(result["activity_plan"])

    with tabs[4]:
        render_budget(result["budget"], result["preferences"])

    with tabs[5]:
        render_map(
            result["preferences"]["destination"],
            result["accommodations"],
            result["activity_plan"],
        )
