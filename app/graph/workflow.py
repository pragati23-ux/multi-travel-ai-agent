from langgraph.graph import END, START, StateGraph

from app.agents.accommodation_agent import accommodation_agent
from app.agents.activity_agent import activity_agent
from app.agents.budget_agent import budget_agent
from app.agents.flight_agent import flight_agent
from app.agents.itinerary_agent import itinerary_agent
from app.graph.state import TravelPlannerState


def build_workflow():
    graph = StateGraph(TravelPlannerState)

    graph.add_node("flight", flight_agent)
    graph.add_node("accommodation", accommodation_agent)
    graph.add_node("activity", activity_agent)
    graph.add_node("budget", budget_agent)
    graph.add_node("itinerary", itinerary_agent)

    graph.add_edge(START, "flight")
    graph.add_edge(START, "accommodation")
    graph.add_edge(START, "activity")

    graph.add_edge("flight", "budget")
    graph.add_edge("accommodation", "budget")
    graph.add_edge("activity", "budget")

    graph.add_edge("budget", "itinerary")
    graph.add_edge("itinerary", END)

    return graph.compile()


travel_planner_workflow = build_workflow()
