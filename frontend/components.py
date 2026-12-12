from datetime import timedelta
from decimal import Decimal, InvalidOperation

import httpx
import pandas as pd
import streamlit as st


AGENT_META = {
    "orchestrator": ("Orchestrator Agent", "account_tree", "Coordinates the request and workflow"),
    "flight": ("Flight Search Agent", "flight", "Compares routes, fares and timing"),
    "accommodation": ("Accommodation Agent", "hotel", "Ranks stays and facilities"),
    "activity": ("Activity Research Agent", "explore", "Builds destination activities"),
    "budget": ("Budget Validation Agent", "savings", "Validates deterministic totals"),
    "itinerary": ("Itinerary Generator", "auto_awesome", "Creates the final day-wise plan"),
}


def format_amount(value: object) -> str:
    try:
        return f"{Decimal(str(value)):,.2f}"
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def load_css(path: str) -> None:
    with open(path, "r", encoding="utf-8"):
        pass
    css = open(path, "r", encoding="utf-8").read()
    st.html(f"<style>{css}</style>")


def render_navigation() -> bool:
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown('<span class="brand-mark"><span class="brand-dot">M</span>Myra Travel</span>', unsafe_allow_html=True)
        st.badge("AI trip planner", icon=":material/auto_awesome:", color="blue")
        spacer = st.container(horizontal_alignment="right", width="stretch")
        with spacer:
            st.button("Explore", icon=":material/explore:", key="nav_explore")
            saved_trips = st.button("Saved trips", icon=":material/bookmark:", key="nav_saved")

    return saved_trips


def render_hero() -> None:
    st.html("""
    <section class="hero-shell">
      <div class="hero-copy">
        <div style="font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:1.2px;">AI-powered trip planning</div>
        <h1>Your Next Adventure Starts Here.</h1>
        <p>Plan flights, stays and experiences around your dates, interests and budget, with every recommendation tracked and explained.</p>
        <span class="feature-chip">Smart itinerary design</span>
        <span class="feature-chip">Budget-aware planning</span>
        <span class="feature-chip">Source-labeled results</span>
      </div>
    </section>
    """)
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.button("Plan my trip", icon=":material/auto_awesome:", type="primary", key="hero_plan")


def render_planner_form() -> dict | None:
    st.subheader("Where would you like to go?")
    st.caption("Share the essentials. The planning workflow will turn them into a personalized trip.")

    with st.form("trip-planner-form", border=True):
        row1 = st.columns(2)
        with row1[0]:
            starting_location = st.text_input("Starting location", value="Delhi", placeholder="City or airport")
        with row1[1]:
            destination = st.text_input("Destination", value="Jaipur", placeholder="City or region")

        row2 = st.columns(2)
        with row2[0]:
            start_date = st.date_input("Start date")
        with row2[1]:
            end_date = st.date_input("End date", value=start_date + timedelta(days=1))

        row3 = st.columns(4)
        with row3[0]:
            travelers = st.number_input("Travellers", min_value=1, max_value=20, value=2)
        with row3[1]:
            budget = st.number_input("Total budget", min_value=1000, value=60000, step=1000)
        with row3[2]:
            currency = st.selectbox("Currency", ["INR", "USD", "EUR"])
        with row3[3]:
            transport = st.selectbox("Local transport", ["public transport", "taxi", "rental car", "mixed"])

        row4 = st.columns(3)
        with row4[0]:
            travel_style = st.segmented_control("Travel style", ["budget", "balanced", "luxury"], default="balanced")
        with row4[1]:
            accommodation = st.selectbox("Accommodation", ["budget hotel", "hotel", "luxury hotel", "hostel"])
        with row4[2]:
            food = st.selectbox("Food preference", ["mixed", "vegetarian", "vegan", "local cuisine"])

        activities = st.pills(
            "Preferred activities",
            ["sightseeing", "culture", "adventure", "food", "shopping", "nature"],
            selection_mode="multi",
            default=["sightseeing", "culture"],
        )

        submitted = st.form_submit_button("Plan my trip", icon=":material/auto_awesome:", width="stretch", type="primary")

    if not submitted:
        return None

    if end_date <= start_date:
        st.error("End date must be after the start date.")
        return None

    return {
        "starting_location": starting_location,
        "destination": destination,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "travelers": travelers,
        "total_budget": budget,
        "currency": currency,
        "travel_style": travel_style,
        "accommodation_preference": accommodation,
        "food_preference": food,
        "preferred_activities": activities,
        "transportation_preference": transport,
    }


def render_agent_workflow(statuses: dict[str, str], messages: dict[str, str] | None = None) -> None:
    st.subheader("AI planning workflow")
    st.caption("Live node state from LangGraph execution and returned agent status.")

    with st.grid(3, min_column_width=220, gap="medium"):
        for agent_key, (title, icon, description) in AGENT_META.items():
            status = statuses.get(agent_key, "pending")
            message = (messages or {}).get(agent_key, description)
            with st.container(border=True, height=170):
                st.markdown(f"### :material/{icon}: {title}")
                if status == "completed":
                    st.badge("Completed", icon=":material/check_circle:", color="green")
                elif status == "running":
                    st.badge("Running", icon=":material/schedule:", color="blue")
                elif status == "failed":
                    st.badge("Failed", icon=":material/error:", color="red")
                else:
                    st.badge("Pending", icon=":material/pending:", color="gray")
                st.caption(message)


def render_flights(flights: list[dict]) -> None:
    st.subheader("Flight recommendations")
    if not flights:
        st.info("No flight recommendation was returned by the Flight Search Agent.")
        return

    lowest_price = min((Decimal(str(f["price"])) for f in flights), default=None)
    for index, flight in enumerate(flights):
        with st.container(border=True):
            cols = st.columns([1.2, 3, 2, 1.4])
            initials = "".join(word[0] for word in flight["airline"].split()[:2]).upper()
            with cols[0]:
                st.markdown(f"### {initials}")
                st.caption(f"{flight['airline']} {flight['flight_number']}")
            with cols[1]:
                st.markdown(f"**{flight['departure_time']}**  →  **{flight['arrival_time']}**")
                st.caption(f"Duration: {flight['duration']}  •  Stops: {flight['stops']}")
            with cols[2]:
                st.markdown(f"### {flight['currency']} {format_amount(flight['price'])}")
                st.caption(f"Source: {flight['source_type'].title()}")
            with cols[3]:
                if Decimal(str(flight["price"])) == lowest_price:
                    st.badge("Best value", icon=":material/verified:", color="green")
                else:
                    st.caption("Alternative")


def hotel_image(index: int) -> str:
    urls = [
        "https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=900&q=82",
        "https://images.unsplash.com/photo-1540518614846-7eded433c457?auto=format&fit=crop&w=900&q=82",
        "https://images.unsplash.com/photo-1551887373-6edba6dacbb1?auto=format&fit=crop&w=900&q=82",
    ]
    return urls[index % len(urls)]


def render_hotels(accommodations: list[dict]) -> None:
    st.subheader("Places to stay")
    if not accommodations:
        st.info("No accommodation recommendation was returned by the Accommodation Agent.")
        return

    for index, hotel in enumerate(accommodations):
        with st.container(border=True):
            is_live = hotel["source_type"] == "live"
            cols = st.columns([1.15, 2.1]) if not is_live else [st.container()]
            if not is_live:
                with cols[0]:
                    st.image(hotel_image(index), width="stretch", alt="Decorative hotel interior")
            with cols[-1]:
                if index == 0:
                    st.badge("Recommended", icon=":material/verified:", color="green")
                st.markdown(f"### {hotel['name']}")
                rating = hotel.get("rating")
                rating_text = f"Rating {rating:.1f}/5" if rating is not None else "Rating not provided"
                st.caption(f"{hotel['location']}  •  {rating_text}")
                st.markdown(f"**{hotel['currency']} {format_amount(hotel['price_per_night'])}** / night")
                st.caption("Facilities: " + (", ".join(hotel.get("facilities", [])) or "Not provided"))
                st.caption(f"Source: {hotel['source_type'].title()}")
                if hotel.get("availability") == "available_at_search":
                    if hotel["source_type"] == "sandbox":
                        st.caption("Sandbox offer only; no real availability is implied.")
                    else:
                        st.caption("An offer was returned at search time; recheck availability before booking.")


def render_itinerary(days: list[dict]) -> None:
    st.subheader("Day-wise itinerary")
    if not days:
        st.info("No day-wise itinerary was returned by the Itinerary Generator.")
        return

    for day in days:
        with st.container(border=True):
            cols = st.columns([1, 4])
            with cols[0]:
                st.markdown(f"### Day {day['day']}")
                st.caption(day["date"])
            with cols[1]:
                st.markdown(f"**{day['title']}**")
                activities = day.get("activities", [])
                afternoon = activities[0]["name"] if activities else "Flexible local exploration"
                estimated = format_amount(activities[0]["estimated_cost"]) if activities else "0.00"
                currency = activities[0]["currency"] if activities else ""
                meals = day.get("meals", [])
                breakfast = meals[0] if meals else "Breakfast — self-arranged"
                dinner = meals[-1] if meals else "Dinner — local recommendation"

                st.markdown("<div class='timeline-node'><b>Morning</b><br>" + breakfast + "</div>", unsafe_allow_html=True)
                st.markdown("<div class='timeline-node'><b>Afternoon</b><br>" + afternoon + "<br><small>Estimated: " + currency + " " + estimated + "</small></div>", unsafe_allow_html=True)
                st.markdown("<div class='timeline-node'><b>Evening</b><br>" + dinner + "</div>", unsafe_allow_html=True)


def render_budget(budget: dict, preferences: dict) -> None:
    st.subheader("Budget overview")
    if not budget:
        st.info("Budget validation did not return a breakdown.")
        return

    currency = budget["currency"]
    total_budget = Decimal(str(preferences["total_budget"]))
    estimated = Decimal(str(budget["total"]))
    utilization = min(float((estimated / total_budget) * 100), 100) if total_budget else 0

    metric_row = st.columns(3)
    metric_row[0].metric("Total budget", f"{currency} {format_amount(total_budget)}", border=True)
    metric_row[1].metric("Estimated spend", f"{currency} {format_amount(estimated)}", border=True)
    metric_row[2].metric("Remaining", f"{currency} {format_amount(budget['remaining_budget'])}", border=True)

    st.progress(utilization / 100, text=f"Budget utilization: {utilization:.1f}%")

    breakdown = {
        "category": ["Flights", "Accommodation", "Food", "Activities", "Local transport", "Buffer"],
        "amount": [
            float(Decimal(str(budget["flights"]))),
            float(Decimal(str(budget["accommodation"]))),
            float(Decimal(str(budget["food"]))),
            float(Decimal(str(budget["activities"]))),
            float(Decimal(str(budget["local_transport"]))),
            float(Decimal(str(budget["taxes_and_buffer"]))),
        ],
    }

    chart_data = pd.DataFrame(breakdown)
    st.echarts_chart(
        {
            "tooltip": {"trigger": "item"},
            "legend": {"bottom": 0},
            "series": [{
                "type": "pie",
                "radius": ["42%", "70%"],
                "avoidLabelOverlap": True,
                "itemStyle": {"borderRadius": 8, "borderColor": "#f5faf5", "borderWidth": 3},
                "label": {"formatter": "{b}: {d}%"},
                "data": [{"name": row.category, "value": row.amount} for row in chart_data.itertuples()],
            }],
        },
        height=380,
        alt="Budget breakdown by flights, accommodation, food, activities, transport and reserve",
    )

    recommendations = budget.get("recommendations", [])
    if recommendations:
        st.warning("Budget notes")
        for recommendation in recommendations:
            st.markdown("- " + recommendation)


@st.cache_data(ttl="24h")
def geocode_destination(destination: str) -> tuple[float, float] | None:
    try:
        response = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": destination, "format": "json", "limit": 1},
            headers={"User-Agent": "Myra-Travel-Planner-Demo/1.0"},
            timeout=8,
        )
        response.raise_for_status()
        rows = response.json()
        if rows:
            return float(rows[0]["lat"]), float(rows[0]["lon"])
    except httpx.HTTPError:
        return None
    return None


def render_map(destination: str, accommodations: list[dict], activities: list[dict]) -> None:
    st.subheader("Trip map")
    center = geocode_destination(destination)
    if center is None:
        st.info("The destination could not be geocoded. The itinerary details remain available below.")
        return

    lat, lon = center
    rows = [{"lat": lat, "lon": lon, "place": destination, "category": "Destination"}]

    hotel = accommodations[0] if accommodations else None
    if hotel:
        geocoded = geocode_destination(f"{hotel['name']} {destination}")
        if geocoded:
            rows.append({"lat": geocoded[0], "lon": geocoded[1], "place": hotel["name"], "category": "Accommodation"})

    activity = activities[0]["activities"][0] if activities and activities[0].get("activities") else None
    if activity:
        geocoded = geocode_destination(f"{activity['name']} {destination}")
        if geocoded:
            rows.append({"lat": geocoded[0], "lon": geocoded[1], "place": activity["name"], "category": "Activity"})

    map_data = pd.DataFrame(rows)
    st.map(map_data, latitude="lat", longitude="lon", zoom=11, height=420, color="#347a50", alt=f"Map showing resolved destination locations for {destination}")
    st.caption("Destinations shown only when real geocoding results are available. Mock hotel and activity names may not resolve.")
